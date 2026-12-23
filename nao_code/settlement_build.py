"""Settlement plan (from the LLM planner) -> a datapack that builds every building
at its real coordinates, plus the roads.

    python settlement_build.py ../settlements/settlement_001.json ../datapack_settlement
           [--theme howl] [--plans-dir ../plans/settlement_001] [--write-requests ../requests/settlement_001]

For each building in "buildings":
  1. a building PLAN (the same short JSON the LLM writes, see plan_check.py):
       - if <plans-dir>/<id>.json exists (e.g. written by llm_plan.py), that one is used;
       - otherwise one is made by rules from the planner's numbers
         (size, floors, facing, entrance) -> windows spaced along every wall.
  2. plan_check.py checks it (size must fit the planner's envelope, door on the entrance wall).
  3. plan_to_roles.py turns it into a role blueprint, using the theme's SHAPE tokens.
     The roof overhang is set to 0 so nothing sticks out of the planner's envelope.
  4. the theme's STYLE tokens turn roles into blocks.
  5. the building is placed so its door sits exactly on the planner's "entrance".

In Minecraft:  /reload,  /function settlement:go  (teleports you above the settlement
so its chunks load),  then  /function settlement:build.
/function settlement:<id> builds one building, /function settlement:roads the roads,
/function settlement:clear removes all buildings (air down to their floor level).

A report (report.md) next to the datapack lists, for every building, what was built,
what the planner asked for that is not built yet (features, palette), and any
building that goes past its envelope (too tall, outside the footprint).

--write-requests DIR writes one llm_plan.py request per building, so an LLM can
write the plans instead of the rules:
    python llm_plan.py DIR/b001.json --provider ...    (then copy the plan into --plans-dir)
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from plan_check import check_plan, LIMITS
from plan_to_roles import plan_to_blueprint, wall_cells
from build import build
import variety

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES = os.path.join(HERE, "..", "styles")

# planner "theme" / "biome" words -> our theme files (styles/themes/<name>.json)
THEME_WORDS = [
    ("howl", "howl"), ("alsace", "howl"), ("arendelle", "arendelle"), ("frozen", "elsa"),
    ("elsa", "elsa"), ("ice", "elsa"), ("agrabah", "agrabah"), ("aladdin", "agrabah"),
    ("zootopia", "zootopia"), ("elven", "elven"), ("elf", "elven"), ("rivendell", "elven"),
    ("lothlorien", "elven"), ("lake", "laketown"), ("radiator", "radiator"), ("cars", "radiator"),
]
BIOME_THEMES = {"temperate": "howl", "plains": "howl", "taiga": "arendelle", "snowy": "elsa",
                "cold": "arendelle", "desert": "radiator", "badlands": "radiator",
                "forest": "elven", "jungle": "elven", "swamp": "laketown", "river": "laketown",
                "savanna": "radiator"}

ROOMS = {  # building type word -> rooms per floor (ground first)
    "hall": [["meeting hall"], ["council room", "clock room"]],
    "bakery": [["bakery shop", "oven room"], ["baker's home"]],
    "workshop": [["workshop"], ["storage"]],
    "garden": [["potting shed", "seed store"], ["drying loft"]],
    "cottage": [["kitchen", "living room"], ["bedroom"]],
    "mill": [["mill room", "kitchen"], ["bedrooms"]],
    "house": [["kitchen", "living room"], ["bedroom"]],
}

FACING_TO_WALL = {"north": "north", "south": "south", "east": "east", "west": "west"}


def pick_theme(settlement, forced=None):
    if forced:
        return forced
    words = f"{settlement.get('theme', '')} {settlement.get('identity', {}).get('reference', '')}".lower()
    for w, th in THEME_WORDS:
        if w in words:
            return th
    return BIOME_THEMES.get(str(settlement.get("biome", "")).lower(), "howl")


def load_theme(name):
    with open(os.path.join(STYLES, "themes", name + ".json")) as stream:
        th=json.load(stream)
    tok_path = os.path.join(STYLES, th["tokens"])
    if not os.path.exists(tok_path):
        sys.exit(f"theme {name}: style tokens {th['tokens']} do not exist yet - pick another --theme")
    shape = json.loads(json.dumps(th.get("shape", {})))
    shape.setdefault("roof", {})["overhang"] = 0          # stay inside the planner's envelope
    with open(tok_path) as stream:
        return th, shape, json.load(stream)["roles"]


def envelope(b):
    (x0, y0, z0), (x1, y1, z1) = b["origin"], b["max_corner"]
    return x0, y0, z0, x1, y1, z1


def door_from_entrance(b, w, d):
    """Which wall and position the planner's entrance block is on."""
    x0, y0, z0, x1, y1, z1 = envelope(b)
    ex, _, ez = b["entrance"]
    if ez == z0:
        return "north", ex - x0
    if ez == z1:
        return "south", ex - x0
    if ex == x0:
        return "west", ez - z0
    if ex == x1:
        return "east", ez - z0
    # entrance not on the edge: use the facing and the nearest position
    wall = FACING_TO_WALL.get(b.get("facing"), "south")
    return wall, (ex - x0) if wall in ("north", "south") else (ez - z0)


def rooms_for(btype, n):
    t = btype.lower()
    base = next((r for k, r in ROOMS.items() if k in t), [["main room"], ["upper room"]])
    out = [base[min(i, len(base) - 1)] for i in range(n)]
    return [{"rooms": r} for r in out]


def make_windows(w, d, n_floors, door, timber):
    """Windows every 3 blocks along each wall, kept off corners, timber posts,
    the ladder (north wall pos 1) and the blocks right beside the door."""
    out = []
    for fl in range(1, n_floors + 1):
        for wall in ("north", "south", "east", "west"):
            n = w if wall in ("north", "south") else d
            cands = []
            for p in range(2, n - 2):
                if timber and p % 4 == 0 and p < n - 2:
                    continue
                if fl == 1 and wall == door["wall"] and abs(p - door["position"]) <= 1:
                    continue
                cands.append(p)
            if not cands:
                continue
            # spread: start near the middle, then every 3
            mid = n // 2
            chosen = []
            for p in sorted(cands, key=lambda p: (abs(p - mid), p)):
                if all(abs(p - q) >= 3 for q in chosen):
                    chosen.append(p)
            for p in sorted(chosen):
                out.append({"wall": wall, "floor": fl, "position": p})
    return out


def rule_plan(b, shape, height_budget):
    """Planner entry -> building plan. Floor heights are chosen so the building
    fits the planner's height if it can (ground 4, upper 3; else all 3)."""
    w, d = b["size"][0], b["size"][2]
    n = max(1, min(int(b.get("floors", 1)), LIMITS["max_floors"]))
    wall, pos = door_from_entrance(b, w, d)
    door = {"wall": wall, "position": pos}
    timber = shape.get("walls", "timber") != "solid"
    floors = rooms_for(b.get("type", "house"), n)
    plan = {"name": b["id"].lower(), "purpose": f"{b.get('type', 'building')} - {b.get('purpose', '')}".strip(" -"),
            "size": {"width": w, "depth": d}, "floors": floors, "door": door,
            "windows": make_windows(w, d, n, door, timber)}
    best = None
    for heights in ([4] + [3] * (n - 1), [3] * n):
        for f, h in zip(plan["floors"], heights):
            f["height"] = h
        top = max(c["y"] for c in plan_to_blueprint(plan, shape)["cells"])
        cand = (top > height_budget, top, json.loads(json.dumps(plan)))
        if best is None or cand[:2] < best[:2]:
            best = cand
        if top <= height_budget:
            break
    return best[2]


def place(b, plan, bp):
    """Offset that puts the plan's door on the planner's entrance block."""
    x0, y0, z0, x1, y1, z1 = envelope(b)
    w, d = plan["size"]["width"], plan["size"]["depth"]
    dx, dz = wall_cells(w, d, plan["door"]["wall"])[plan["door"]["position"]]
    ex, ey, ez = b["entrance"]
    return ex - dx, y0, ez - dz


def check_building(b, plan, bp, off, tokens):
    """Problems a person should look at (not fatal)."""
    x0, y0, z0, x1, y1, z1 = envelope(b)
    ox, oy, oz = off
    warn, fallback = [], []
    cells = [(c["x"] + ox, c["y"] + oy, c["z"] + oz) for c in bp["cells"]]
    outside = [c for c in cells if not (x0 - 1 <= c[0] <= x1 + 1 and z0 - 1 <= c[2] <= z1 + 1)]
    if outside:
        warn.append(f"{len(outside)} blocks outside the planner's footprint (e.g. {outside[0]})")
    top = max(c[1] for c in cells)
    if top > y1:
        warn.append(f"top is y{top}, {top - y1} above the planner's max y{y1}")
    build(bp, tokens, fallback)
    bad = sorted({f for f in fallback if not f.split(".")[1].startswith(("mossy", "cracked"))})
    if bad:
        warn.append("style tokens missing forms: " + ", ".join(bad))
    return warn, top


def fn_lines_for_building(b, bp, off, tokens, top):
    x0, y0, z0, x1, y1, z1 = envelope(b)
    ox, oy, oz = off
    xs = [c["x"] + ox for c in bp["cells"]] + [x0, x1]
    zs = [c["z"] + oz for c in bp["cells"]] + [z0, z1]
    bx0, bx1, bz0, bz1 = min(xs), max(xs), min(zs), max(zs)
    lines = [
        # clear the space above the floor level, then fill holes under it
        f"fill {bx0} {y0 + 1} {bz0} {bx1} {top + 2} {bz1} minecraft:air",
        f"fill {x0} {y0 - 4} {z0} {x1} {y0 - 1} {z1} minecraft:dirt replace minecraft:air",
        f"fill {x0} {y0 - 4} {z0} {x1} {y0 - 1} {z1} minecraft:dirt replace minecraft:water",
    ]
    for (x, y, z), (seq, blk) in sorted(build(bp, tokens).items(), key=lambda kv: kv[1][0]):
        lines.append(f"setblock {x + ox} {y + oy} {z + oz} {blk}")
    return lines, (bx0, bx1, bz0, bz1)


def say(text, color):
    return 'tellraw @a '+json.dumps(dict(text=text,color=color),ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("settlement")
    ap.add_argument("out_dir")
    ap.add_argument("--theme", help="theme name in styles/themes (default: from the planner's theme/biome)")
    ap.add_argument("--plans-dir", help="use <dir>/<id>.json plans when they exist (e.g. written by an LLM)")
    ap.add_argument("--write-requests", metavar="DIR", help="write one llm_plan.py request per building")
    a = ap.parse_args()

    S = json.load(open(a.settlement))
    theme_name = pick_theme(S, a.theme)
    th, shape, tokens = load_theme(theme_name)

    fn = os.path.join(a.out_dir, "data", "settlement", "function")
    os.makedirs(fn, exist_ok=True)
    json.dump({"pack": {"description": f"{S.get('name', 'settlement')} - /function settlement:build",
                        "min_format": [94, 1], "max_format": 94}},  # Minecraft 1.21.11
              open(os.path.join(a.out_dir, "pack.mcmeta"), "w"), indent=2)

    def write(name, lines):
        open(os.path.join(fn, name + ".mcfunction"), "w").write("\n".join(lines) + "\n")

    if a.write_requests:
        os.makedirs(a.write_requests, exist_ok=True)

    report = [f"# {S.get('name')} ({S.get('settlement_id')})", "",
              f"Theme: **{theme_name}** (from planner theme \"{S.get('theme')}\", biome \"{S.get('biome')}\"), "
              f"style tokens {th['tokens']}. Roof overhang set to 0 to stay inside the envelopes.", "",
              "The theme's style tokens select the blocks.", "",
              "| id | type | plan from | size | floors | door | top y (max) | notes |",
              "|---|---|---|---|---|---|---|---|"]
    build_calls, clear_lines, boxes, made = [], [], [], 0
    for b in S["buildings"]:
        bid = b["id"].lower()
        x0, y0, z0, x1, y1, z1 = envelope(b)
        w, d = b["size"][0], b["size"][2]
        wall, pos = door_from_entrance(b, w, d)
        site = {"max_width": w, "max_depth": d, "entrance": wall}

        if a.write_requests:
            req = {"name": bid, "purpose": f"{b.get('type')} ({b.get('purpose')})",
                   "biome": S.get("biome"), "max_width": w, "max_depth": d, "entrance": wall,
                   "notes": f"Use exactly width {w} and depth {d}. Put the door at position {pos} "
                            f"on the {wall} wall. {b.get('floors', 1)} floor(s). "
                            f"The building and its roof must stay under {y1 - y0 + 1} blocks tall."}
            json.dump(req, open(os.path.join(a.write_requests, bid + ".json"), "w"), indent=1)

        src = "rules"
        p_path = os.path.join(a.plans_dir, bid + ".json") if a.plans_dir else None
        if p_path and os.path.exists(p_path):
            plan, src = json.load(open(p_path)), "plans-dir"
        else:
            plan = rule_plan(b, shape, y1 - y0)
        errs = check_plan(plan, site)
        if errs:
            report.append(f"| {b['id']} | {b.get('type')} | {src} | {w}x{d} | - | - | - | **NOT BUILT**: {'; '.join(errs)} |")
            print(f"{b['id']}: plan errors -> not built\n  " + "\n  ".join(errs))
            continue
        bp = variety.blueprint(plan, shape, theme_name)
        own = variety.tokens_for(plan, tokens)
        off = place(b, plan, bp)
        warn, top = check_building(b, plan, bp, off, own)
        lines, box = fn_lines_for_building(b, bp, off, own, top)
        boxes.append(box + (y0, top))
        write("_" + bid, lines)
        write(bid, [say(f"{b['id']} {b.get('type')}: building...", "gold"),
                    f"function settlement:_{bid}", say(f"{b['id']}: done", "green")])
        build_calls.append(f"function settlement:_{bid}")
        clear_lines.append(f"fill {box[0]} {y0} {box[2]} {box[1]} {top + 2} {box[3]} minecraft:air")
        feats = b.get("architecture", {}).get("features", [])
        notes = []
        if feats:
            notes.append("not built yet: " + ", ".join(feats))
        roof = b.get("architecture", {}).get("roof")
        if roof:
            notes.append(f"roof asked: {roof} (built: theme {shape['roof'].get('type')})")
        notes += warn
        hs = "+".join(str(f["height"]) for f in plan["floors"])
        report.append(f"| {b['id']} | {b.get('type')} | {src} | {w}x{d} | {len(plan['floors'])} ({hs}) | "
                      f"{plan['door']['wall']} {plan['door']['position']} | {top} ({y1}) | {'; '.join(notes)} |")
        made += 1

    # roads: path -> dirt path, boardwalk -> the theme's floor planks; headroom cleared
    floor_block = tokens["floor"]["full"]
    road_lines = []
    for r in S.get("roads", []):
        x, y, z = r["position"]
        blk = "minecraft:dirt_path" if r.get("kind") == "path" else floor_block
        road_lines += [f"setblock {x} {y} {z} {blk}", f"fill {x} {y + 1} {z} {x} {y + 2} {z} minecraft:air"]
    write("roads", road_lines)

    # go: stand above the middle of the settlement so the chunks are loaded
    cx = (min(bx[0] for bx in boxes) + max(bx[1] for bx in boxes)) // 2
    cz = (min(bx[2] for bx in boxes) + max(bx[3] for bx in boxes)) // 2
    cy = max(bx[5] for bx in boxes) + 25
    write("go", [f"tp @s {cx} {cy} {cz} 0 70", say("Now run /function settlement:build", "yellow")])
    write("build", [say(f"{S.get('name')}: building {made} buildings...", "gold")] + build_calls +
          ["function settlement:roads", say(f"{S.get('name')}: done!", "green")])
    write("clear", clear_lines + [say("settlement cleared (terrain under the floors is not restored)", "gray")])

    open(os.path.join(a.out_dir, "report.md"), "w").write("\n".join(report) + "\n")
    print(f"theme {theme_name}: {made}/{len(S['buildings'])} buildings, {len(S.get('roads', []))} road blocks -> {a.out_dir}")
    print("  /function settlement:go   then   /function settlement:build")


if __name__ == "__main__":
    main()
