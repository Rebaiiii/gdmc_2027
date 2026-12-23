"""Make a datapack that builds role blueprints where you stand, in any style.

Usage:
  python build_here.py OUT_DIR --plans ../plans/home.json ... --themes ../styles/themes/howl.json ...
      (plan x theme: the theme gives the shape tokens and names its style tokens;
       themes whose style tokens file does not exist yet are skipped)
  python build_here.py OUT_DIR --blueprints a_roles.json b_roles.json ... --tokens t1.json t2.json ...
      (the old way: ready-made role blueprints x style tokens)

In Minecraft:
  /function houses:set_origin            put the marker where you stand
  /function houses:<building>_<style>    build it just NORTH of the marker
  /function houses:view_<building>       camera south of the building
  /function houses:clear_<building>      remove it (air above ground, grass on top)

The building's south wall is 3 blocks north of the marker, centred on it.
Only one building stands at the marker at a time; building another one there
first clears the area of the larger of the two footprints you just asked for.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from build import build

AT = "execute at @e[type=minecraft:marker,tag=bh_origin,limit=1] run "


def say(text, color):
    return f'tellraw @s {{"text":"{text}","color":"{color}"}}'


def rel(v):
    return "~" if v == 0 else f"~{v}"


def footprint(bp):
    p = bp["plan"]
    return p["size"]["width"], p["size"]["depth"]


def to_rel(bp):
    w, d = footprint(bp)
    ox, oz = w // 2, d - 1 + 3          # local point that sits on the marker
    return lambda x, y, z: (x - ox, y - 1, z - oz)


def bbox(bp):
    w, d = footprint(bp)
    xs = [c["x"] for c in bp.get("cells", [])] + [-2, w + 1]
    zs = [c["z"] for c in bp.get("cells", [])] + [-2, d + 1]
    return min(xs), max(xs), min(zs), max(zs)


def clear_lines(bp, height):
    """Air from walking level up, over everything the building uses (+ margin), plus dirt fill below."""
    w, d = footprint(bp)
    t = to_rel(bp)
    x0, x1, z0, z1 = bbox(bp)
    a, b = t(x0, 1, z0), t(x1, height + 2, z1)
    f1, f2 = t(0, -6, 0), t(w - 1, -1, d - 1)
    return [f"fill {rel(a[0])} {rel(a[1])} {rel(a[2])} {rel(b[0])} {rel(b[1])} {rel(b[2])} minecraft:air",
            f"fill {rel(f1[0])} {rel(f1[1])} {rel(f1[2])} {rel(f2[0])} {rel(f2[1])} {rel(f2[2])} "
            f"minecraft:dirt replace minecraft:air"]


def body(bp, tokens):
    t = to_rel(bp)
    rebuilt = build(bp, tokens)
    top = max(k[1] for k in rebuilt)
    lines = clear_lines(bp, top)
    for (x, y, z), (seq, b) in sorted(rebuilt.items(), key=lambda kv: kv[1][0]):
        rx, ry, rz = t(x, y, z)
        lines.append(f"setblock {rel(rx)} {rel(ry)} {rel(rz)} {b}")
    return lines, top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--blueprints", nargs="+", default=[])
    ap.add_argument("--tokens", nargs="+", default=[])
    ap.add_argument("--plans", nargs="+", default=[])
    ap.add_argument("--themes", nargs="+", default=[])
    a = ap.parse_args()
    if not ((a.blueprints and a.tokens) or (a.plans and a.themes)):
        ap.error("give --plans + --themes, or --blueprints + --tokens")

    # jobs: building name -> list of (blueprint, tokens dict, suffix)
    jobs = {}
    for path in a.blueprints:
        bp = json.load(open(path))
        for tok_path in a.tokens:
            tok = json.load(open(tok_path))
            jobs.setdefault(bp["building_id"], []).append((bp, tok["roles"], tok["style"]))
    if a.plans:
        from plan_to_roles import plan_to_blueprint
        for th_path in a.themes:
            th = json.load(open(th_path))
            tok_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(th_path))), th["tokens"])
            if not os.path.exists(tok_path):
                print(f"  skip theme {th['theme']}: no style tokens yet ({th['tokens']})")
                continue
            tok = json.load(open(tok_path))
            for plan_path in a.plans:
                plan = json.load(open(plan_path))
                bp = plan_to_blueprint(plan, th.get("shape"), th["theme"])
                jobs.setdefault(bp["building_id"], []).append((bp, tok["roles"], th["theme"]))

    fn = os.path.join(a.out_dir, "data", "houses", "function")
    os.makedirs(fn, exist_ok=True)
    json.dump({"pack": {"description": "Buildings from plans - /function houses:set_origin",
                        "min_format": [94, 1], "max_format": 94}},  # Minecraft 1.21.11
              open(os.path.join(a.out_dir, "pack.mcmeta"), "w"), indent=2)

    def write(name, lines):
        open(os.path.join(fn, name + ".mcfunction"), "w").write("\n".join(lines) + "\n")

    write("set_origin", [
        "kill @e[type=minecraft:marker,tag=bh_origin]",
        'execute align xyz run summon minecraft:marker ~ ~ ~ {Tags:["bh_origin"]}',
        say("Origin set here. Buildings go just NORTH of this spot.", "yellow"),
    ])
    made = []
    for name, items in jobs.items():
        top = 0
        for bp, roles, suffix in items:
            lines, t_top = body(bp, roles)
            top = max(top, t_top)
            fname = f"{name}_{suffix}"
            write("_" + fname, lines)
            write(fname, [
                "execute unless entity @e[type=minecraft:marker,tag=bh_origin] run "
                + say("First run /function houses:set_origin", "red"),
                say(f"{name} ({suffix}): building...", "gold"),
                AT + f"function houses:_{fname}",
                say(f"{name} ({suffix}): done!", "green"),
            ])
            made.append(fname)
        # the clear function must cover the biggest version (stilt steps, overhangs)
        bp = max(items, key=lambda it: (bbox(it[0])[1] - bbox(it[0])[0] + 1) * (bbox(it[0])[3] - bbox(it[0])[2] + 1))[0]
        w, d = footprint(bp)
        # clear: air over the area, grass back on the ground layer
        t = to_rel(bp)
        c = clear_lines(bp, top)[:1]
        g1, g2 = t(-1, 0, -1), t(w, 0, d)
        c.append(f"fill {rel(g1[0])} {rel(g1[1])} {rel(g1[2])} {rel(g2[0])} {rel(g2[1])} {rel(g2[2])} minecraft:grass_block")
        f1, f2 = t(0, -2, 0), t(w - 1, -1, d - 1)
        c.append(f"fill {rel(f1[0])} {rel(f1[1])} {rel(f1[2])} {rel(f2[0])} {rel(f2[1])} {rel(f2[2])} minecraft:dirt")
        write("_clear_" + name, c)
        write("clear_" + name, [AT + f"function houses:_clear_{name}", say(f"{name}: cleared", "gray")])
        # camera: south of the building, far enough to see all of it
        dist = max(w, top) + 6
        cx, cy, cz = t(w // 2, top // 2 + 3, d - 1 + dist)
        write("view_" + name, [AT + f"tp @p {rel(cx)} {rel(cy)} {rel(cz)} 180 15"])
    print("datapack ->", a.out_dir)
    for m in made:
        print("  /function houses:" + m)


if __name__ == "__main__":
    main()
