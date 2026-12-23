"""Building plan -> role blueprint (the same cell format as M1_v3_roles.json).

The role version of house_parts.py: instead of block names it places roles
(foundation stone, frame, infill, floor, roof, window, door), so the same plan can
be built with any style tokens.

A theme's SHAPE tokens (styles/themes/<theme>.json, key "shape") decide how the
building is put together; the plan decides only size, floors, rooms, door, windows.
  roof:    {"type": "gable"|"flat", "pitch": 1|2, "overhang": 0|1,
            "parapet": 0..3 (flat only), "crenels": true|false (flat + parapet)}
  walls:   "timber" (dark posts + plaster) | "solid" (one material, stone bands)
  base:    {"type": "plinth"} | {"type": "stilts", "height": 2..6, "spacing": 2..6}
  windows: {"height": "auto"|1|2}
With no shape (shape=None) the result is exactly the old one.

Local coordinates: x = 0..width-1 (west -> east), z = 0..depth-1 (north -> south),
y = 0 is the ground-floor floor, laid on the ground surface; you walk at y = 1.
(On stilts the ground floor is at y = height, and steps lead down to the door.)

Usage: python plan_to_roles.py plan.json roles_out.json [theme.json]
"""
import json, sys

FACING = {"north": "north", "south": "south", "east": "east", "west": "west"}
OUT = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}

DEFAULT_SHAPE = {"roof": {"type": None, "pitch": 1, "overhang": 1, "parapet": 0, "crenels": False},
                 "walls": "timber", "base": {"type": "plinth"}, "windows": {"height": "auto"}}


def full_shape(shape, plan):
    """Fill in defaults. shape=None -> the old behaviour (roof type from the plan)."""
    s = json.loads(json.dumps(DEFAULT_SHAPE))
    for k, v in (shape or {}).items():
        if isinstance(v, dict) and isinstance(s.get(k), dict):
            s[k].update(v)
        else:
            s[k] = v
    if s["roof"]["type"] is None:
        s["roof"]["type"] = plan.get("roof", "gable")
    return s


class Grid:
    def __init__(self):
        self.cells = {}
        self.n = 0          # placing order: later puts are placed later

    def put(self, x, y, z, role=None, shape=None, state=None, fixed=None):
        self.n += 1
        self.cells.pop((x, y, z), None)
        c = {"x": x, "y": y, "z": z, "seq": self.n}
        if fixed:
            c["fixed"] = fixed
        else:
            c["role"], c["shape"] = role, shape
            if state:
                c["state"] = dict(state)
        self.cells[(x, y, z)] = c

    def remove(self, x, y, z):
        self.cells.pop((x, y, z), None)


def wall_cells(w, d, wall):
    """(x, z) of each block of a wall, in 'position' order."""
    if wall == "north":
        return [(x, 0) for x in range(w)]
    if wall == "south":
        return [(x, d - 1) for x in range(w)]
    if wall == "west":
        return [(0, z) for z in range(d)]
    return [(w - 1, z) for z in range(d)]


def along_axis(wall):
    return "x" if wall in ("north", "south") else "z"


def floor_levels(plan, y_base=0):
    ys, y = [], y_base
    for f in plan["floors"]:
        ys.append(y)
        y += f["height"] + 1
    return ys, y          # y = level of the top plate


def build_roles(plan, shape=None):
    S = full_shape(shape, plan)
    timber = S["walls"] != "solid"
    stilts = S["base"].get("type") == "stilts"
    yb = int(S["base"].get("height", 4)) if stilts else 0      # ground-floor floor level

    w, d = plan["size"]["width"], plan["size"]["depth"]
    g = Grid()
    levels, y_top = floor_levels(plan, yb)
    perimeter = set()
    for wall in ("north", "south", "east", "west"):
        perimeter.update(wall_cells(w, d, wall))
    corners = {(0, 0), (w - 1, 0), (0, d - 1), (w - 1, d - 1)}

    # 1. foundation
    if not stilts:
        # two layers of rough stone under the whole footprint
        for y in (-2, -1):
            for x in range(w):
                for z in range(d):
                    g.put(x, y, z, "stone_rough", "full")
    else:
        # posts on stone pads: corners + every `spacing` blocks along each wall
        sp = max(2, int(S["base"].get("spacing", 3)))
        posts = set(corners)
        for wall in ("north", "south", "east", "west"):
            cells = wall_cells(w, d, wall)
            posts.update(cells[p] for p in range(0, len(cells), sp))
        # extra posts inside so long floors are not hanging in the air
        for x in range(0, w, sp):
            for z in range(0, d, sp):
                posts.add((x, z))
        for (x, z) in sorted(posts):
            g.put(x, -1, z, "stone_rough", "full")
            g.put(x, 0, z, "stone_rough", "full")
            for y in range(1, yb):
                g.put(x, y, z, "frame", "log", {"axis": "y"})

    # 2. each storey: floor (edge band), then walls
    for i, (fl, y0) in enumerate(zip(plan["floors"], levels)):
        for x in range(w):
            for z in range(d):
                if (x, z) in perimeter:
                    axis = "x" if z in (0, d - 1) and 0 < x < w - 1 else "z"
                    if not timber:
                        g.put(x, y0, z, "stone_trim", "full")
                    elif (x, z) in corners:
                        g.put(x, y0, z, "frame", "log", {"axis": "y"})
                    else:
                        g.put(x, y0, z, "frame_light", "log", {"axis": axis})
                else:
                    g.put(x, y0, z, "floor", "full")
        for y in range(y0 + 1, y0 + fl["height"] + 1):
            for wall in ("north", "south", "east", "west"):
                cells = wall_cells(w, d, wall)
                n = len(cells)
                for p, (x, z) in enumerate(cells):
                    post = p in (0, n - 1) or (p % 4 == 0 and p < n - 2)
                    if timber and post:
                        g.put(x, y, z, "frame", "log", {"axis": "y"})
                    elif not timber and i == 0 and not stilts and y == y0 + 1:
                        g.put(x, y, z, "stone_dressed", "full")      # stone skirting course
                    else:
                        g.put(x, y, z, "infill", "full")

    # 3. top plate: edge band, attic floor inside
    for x in range(w):
        for z in range(d):
            if (x, z) in perimeter:
                axis = "x" if z in (0, d - 1) else "z"
                if timber:
                    g.put(x, y_top, z, "frame", "log", {"axis": axis})
                else:
                    g.put(x, y_top, z, "stone_trim", "full")
            else:
                g.put(x, y_top, z, "floor", "full")

    # 4. windows: glass pane; height from the shape ("auto" = 2 tall when the storey is 4+)
    wh = S["windows"].get("height", "auto")
    for wdw in plan.get("windows", []):
        fl = wdw["floor"] - 1
        x, z = wall_cells(w, d, wdw["wall"])[wdw["position"]]
        conn = ({"east": "true", "west": "true", "north": "false", "south": "false"}
                if along_axis(wdw["wall"]) == "x"
                else {"north": "true", "south": "true", "east": "false", "west": "false"})
        y0 = levels[fl]
        tall = plan["floors"][fl]["height"] >= 4 if wh == "auto" else int(wh) >= 2
        tall = tall and plan["floors"][fl]["height"] >= 3
        rows = [y0 + 2, y0 + 3] if tall else [y0 + 2]
        for y in rows:
            g.put(x, y, z, "window", "pane", conn)

    # 5. door on the ground floor, facing out of its wall
    door = plan["door"]
    x, z = wall_cells(w, d, door["wall"])[door["position"]]
    for half, y in (("upper", yb + 2), ("lower", yb + 1)):   # upper first, like the v3 datapack
        g.put(x, y, z, "joinery", "door",
              {"facing": FACING[door["wall"]], "half": half, "hinge": "left", "open": "false"})
    if plan["floors"][0]["height"] >= 4:
        if timber:
            g.put(x, yb + 3, z, "frame", "log", {"axis": along_axis(door["wall"])})   # lintel
        else:
            g.put(x, yb + 3, z, "stone_trim", "full")

    # 5b. on stilts: a landing outside the door and steps down to the ground
    if stilts:
        ox, oz = OUT[door["wall"]]
        lx, lz = x + ox, z + oz
        g.put(lx, yb, lz, "joinery", "full")                     # landing, walk on it at yb+1
        for y in range(1, yb):
            g.put(lx, y, lz, "frame", "log", {"axis": "y"})      # post under the landing
        g.put(lx, 0, lz, "stone_rough", "full")
        for k in range(1, yb):                                   # yb-1 steps, last one at y=1
            sx, sz = x + ox * (1 + k), z + oz * (1 + k)
            g.put(sx, yb - k, sz, "joinery", "stairs",
                  {"facing": OPPOSITE[door["wall"]], "half": "bottom", "shape": "straight"})

    # 6. ladder between floors, against the north wall at position 1
    for i in range(len(plan["floors"]) - 1):
        y_from, y_to = levels[i] + 1, levels[i + 1]
        for y in range(y_from, y_to + 1):
            g.put(1, y, 1, fixed="minecraft:ladder[facing=south]")

    # 7. one hanging lantern in the middle of each storey's ceiling
    for fl, y0 in zip(plan["floors"], levels):
        g.put(w // 2, y0 + fl["height"], d // 2, fixed="minecraft:lantern[hanging=true]")

    # 8. roof
    R = S["roof"]
    if R["type"] == "flat":
        flat_roof(g, w, d, y_top, R, timber)
    else:
        gable_roof(g, w, d, y_top, int(R.get("pitch", 1)), int(R.get("overhang", 1)))

    return g


def flat_roof(g, w, d, y_top, R, timber):
    ov = int(R.get("overhang", 1))
    par = int(R.get("parapet", 0))
    if par <= 0:
        for x in range(-ov, w + ov):
            for z in range(-ov, d + ov):
                g.put(x, y_top + 1, z, "roof", "slab", {"type": "bottom"})
        return
    # parapet: a low wall on the outer edge, roof slabs inside it
    x0, x1, z0, z1 = -ov, w - 1 + ov, -ov, d - 1 + ov
    edge = [(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)
            if x in (x0, x1) or z in (z0, z1)]
    for x in range(x0 + 1, x1):
        for z in range(z0 + 1, z1):
            g.put(x, y_top + 1, z, "roof", "slab", {"type": "bottom"})
    for (x, z) in edge:
        if ov and not (0 <= x < w and 0 <= z < d):
            g.put(x, y_top, z, "stone_trim", "full")              # ledge under an overhanging parapet
        for y in range(y_top + 1, y_top + 1 + par):
            top = y == y_top + par
            g.put(x, y, z, "stone_trim" if (top and not R.get("crenels")) else "infill", "full")
    if R.get("crenels"):
        # merlons: every other block on top of the parapet, corners always
        ring = sorted(edge, key=lambda c: (c[0], c[1]))
        for (x, z) in ring:
            corner = x in (x0, x1) and z in (z0, z1)
            if corner or (x + z) % 2 == 0:
                g.put(x, y_top + 1 + par, z, "stone_trim", "full")


def gable_roof(g, w, d, y_top, pitch=1, overhang=1):
    """Ridge along the longer side, gable ends filled.
    pitch 1 = 45 degrees (one stair per layer); pitch 2 = steep (a full block under each stair).
    overhang 1 = eaves stick out one block; 0 = flush with the walls."""
    ridge_along_x = w >= d
    # work in (a, b): a runs along the ridge, b across it (b slopes)
    A, B = (w, d) if ridge_along_x else (d, w)
    up, down = ("south", "north") if ridge_along_x else ("east", "west")

    def put(a, y, b, *args, **kw):
        x, z = (a, b) if ridge_along_x else (b, a)
        g.put(x, y, z, *args, **kw)

    ov = 1 if overhang else 0
    a_range = range(-ov, A + ov)
    lo, hi = -ov, B - 1 + ov
    y = y_top + (0 if ov else 1)          # with no overhang the roof starts on top of the wall plate
    while lo <= hi:
        layers = [y] if pitch < 2 else [y, y + 1]
        for a in a_range:
            if lo == hi:
                for yy in layers:
                    put(a, yy, lo, "roof", "full")
                if pitch >= 2:
                    put(a, layers[-1] + 1, lo, "roof", "slab", {"type": "bottom"})   # ridge cap
            else:
                for yy in layers[:-1]:
                    put(a, yy, lo, "roof", "full")
                    put(a, yy, hi, "roof", "full")
                put(a, layers[-1], lo, "roof", "stairs", {"facing": up, "half": "bottom", "shape": "straight"})
                put(a, layers[-1], hi, "roof", "stairs", {"facing": down, "half": "bottom", "shape": "straight"})
        # gable ends: fill the wall triangle under this layer
        for yy in layers:
            if yy > y_top:
                for a in (0, A - 1):
                    for b in range(lo + 1, hi):
                        put(a, yy, b, "infill", "full")
        lo, hi, y = lo + 1, hi - 1, y + len(layers)


def plan_to_blueprint(plan, shape=None, theme=None):
    g = build_roles(plan, shape)
    cells = sorted(g.cells.values(), key=lambda c: c["seq"])
    for n, c in enumerate(cells):
        c["seq"] = n
    bp = {"building_id": plan.get("name", "building"), "purpose": plan.get("purpose"),
          "plan": plan, "cells": cells}
    if theme:
        bp["theme"] = theme
    return bp


if __name__ == "__main__":
    plan = json.load(open(sys.argv[1]))
    shape = theme = None
    if len(sys.argv) > 3:
        th = json.load(open(sys.argv[3]))
        shape, theme = th.get("shape"), th.get("theme")
    bp = plan_to_blueprint(plan, shape, theme)
    json.dump(bp, open(sys.argv[2], "w"), indent=1)
    print(f"{len(bp['cells'])} cells -> {sys.argv[2]}")
