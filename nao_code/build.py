"""Step 4: role blueprint + tokens -> blocks.

Usage:
  python build.py roles.json tokens.json --check blocks.json      # round-trip test
  python build.py roles.json tokens.json --mcfunction out.mcfunction [--dx 20 --dz 0]
"""
import argparse, json
from blockstr import parse, fmt

# block states each form keeps; anything else is dropped when falling back
KEEP = {
    "stairs": {"facing", "half", "shape", "waterlogged"},
    "slab": {"type", "waterlogged"},
    "log": {"axis"},
    "door": {"facing", "half", "hinge", "open", "powered"},
    "fence": {"north", "south", "east", "west", "waterlogged"},
    "trapdoor": {"facing", "half", "open", "powered", "waterlogged"},
    "pane": {"north", "south", "east", "west", "waterlogged"},
}

def build_block(cell, tokens, warn=None):
    if "fixed" in cell:
        return cell["fixed"]
    shapes = tokens[cell["role"]]
    shape = cell["shape"]
    states = dict(cell.get("state", {}))
    name = shapes.get(shape)
    if name is None:                       # this biome has no such form
        # weathered variants -> plain block; other forms -> plain block, states dropped
        fallback = "full" if "full" in shapes else next(iter(shapes))
        name = shapes[fallback]
        states = {k: v for k, v in states.items() if k in KEEP.get(fallback, set())}
        if warn is not None:
            warn.append(f"{cell['role']}.{shape} -> {fallback}")
    return fmt(name, states)

def build(roles_bp, tokens, warn=None):
    out = {}
    for c in roles_bp["cells"]:
        out[(c["x"], c["y"], c["z"])] = (c.get("seq", 0), build_block(c, tokens, warn))
    return out

def check(rebuilt, blocks_path):
    orig = {(b["x"], b["y"], b["z"]): fmt(*parse(b["block"]))
            for b in json.load(open(blocks_path))["blocks"]}
    new = {k: v for k, (_, v) in rebuilt.items()}
    diff = [(k, orig.get(k), new.get(k)) for k in sorted(orig.keys() | new.keys())
            if orig.get(k) != new.get(k)]
    print(f"original {len(orig)} / rebuilt {len(new)} / diff {len(diff)}")
    for d in diff[:30]:
        print("  ", d)
    return len(diff) == 0

def write_mcfunction(rebuilt, path, dx=0, dz=0, title="M1"):
    xs = [k[0] for k in rebuilt]; ys = [k[1] for k in rebuilt]; zs = [k[2] for k in rebuilt]
    lines = [f'tellraw @a {{"text":"{title}: building...","color":"gold"}}',
             f"fill {min(xs)+dx} {min(ys)} {min(zs)+dz} {max(xs)+dx} {max(ys)+2} {max(zs)+dz} minecraft:air"]
    for (x, y, z), (seq, b) in sorted(rebuilt.items(), key=lambda kv: (kv[1][0], kv[0][1], kv[0][2], kv[0][0])):
        lines.append(f"setblock {x+dx} {y} {z+dz} {b}")
    lines.append(f'tellraw @a {{"text":"{title}: done!","color":"green"}}')
    open(path, "w").write("\n".join(lines) + "\n")
    print(f"{len(rebuilt)} blocks -> {path}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("roles"); ap.add_argument("tokens")
    ap.add_argument("--check"); ap.add_argument("--mcfunction")
    ap.add_argument("--dx", type=int, default=0); ap.add_argument("--dz", type=int, default=0)
    a = ap.parse_args()
    tok = json.load(open(a.tokens))
    warn = []
    rebuilt = build(json.load(open(a.roles)), tok["roles"], warn)
    if warn:
        from collections import Counter
        print("fallbacks:", dict(Counter(warn)))
    if a.check:
        ok = check(rebuilt, a.check)
        print("ROUND TRIP OK" if ok else "ROUND TRIP FAILED")
    if a.mcfunction:
        write_mcfunction(rebuilt, a.mcfunction, a.dx, a.dz, title=f"M1 ({tok['style']})")
