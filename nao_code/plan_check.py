"""Building plan: the short JSON the LLM writes, and the checks it must pass.

A plan (example):
{
  "name": "weaver_house",
  "purpose": "home",
  "size": {"width": 7, "depth": 9},
  "floors": [
    {"height": 4, "rooms": ["kitchen", "living room"]},
    {"height": 3, "rooms": ["bedroom"]}
  ],
  "door": {"wall": "south", "position": 3},
  "windows": [
    {"wall": "east", "floor": 1, "position": 4},
    {"wall": "south", "floor": 2, "position": 2}
  ],
  "roof": "gable"
}

Meaning
- width = blocks along x (west -> east), depth = blocks along z (north -> south),
  walls included.
- floors: from the ground up. height = blocks of free space above the floor (3-6).
- door / windows: "wall" is north, south, east or west. "position" counts blocks
  along that wall from its west end (north/south walls) or north end (east/west
  walls), starting at 0 at the corner. Corners (0 and the last) are posts, so a
  door or window must be at 1 .. length-2.
- roof: "gable" (ridge along the longer side) or "flat".
- A ladder joins the floors. It stands against the north wall at position 1, so
  nothing else may use north-wall position 1 when there is more than one floor.

check_plan(plan, site) returns a list of error strings (empty = OK). The strings
are written so they can be sent back to the LLM as they are.
"""

WALLS = ("north", "south", "east", "west")
ROOFS = ("gable", "flat")
LIMITS = {"min_side": 5, "max_side": 15, "max_floors": 3, "min_height": 3, "max_height": 6}


def wall_length(plan, wall):
    s = plan["size"]
    return s["width"] if wall in ("north", "south") else s["depth"]


def check_plan(plan, site=None):
    """site (optional, from the planner): {"max_width", "max_depth", "entrance": wall}."""
    e = []
    if not isinstance(plan, dict):
        return ["The plan must be one JSON object."]
    for key in ("purpose", "size", "floors", "door"):
        if key not in plan:
            e.append(f'Missing key "{key}".')
    if e:
        return e

    s = plan["size"]
    w, d = s.get("width"), s.get("depth")
    if not (isinstance(w, int) and isinstance(d, int)):
        return ['"size" needs whole numbers "width" and "depth".']
    for name, v in (("width", w), ("depth", d)):
        if not LIMITS["min_side"] <= v <= LIMITS["max_side"]:
            e.append(f'size.{name} is {v}; it must be {LIMITS["min_side"]}-{LIMITS["max_side"]}.')
    if site:
        if w > site.get("max_width", 99):
            e.append(f'size.width is {w}, but the plot allows at most {site["max_width"]}.')
        if d > site.get("max_depth", 99):
            e.append(f'size.depth is {d}, but the plot allows at most {site["max_depth"]}.')

    floors = plan["floors"]
    if not isinstance(floors, list) or not floors:
        e.append('"floors" must be a list with at least one floor.')
        floors = []
    if len(floors) > LIMITS["max_floors"]:
        e.append(f'There are {len(floors)} floors; at most {LIMITS["max_floors"]} are allowed.')
    for i, f in enumerate(floors, 1):
        h = f.get("height") if isinstance(f, dict) else None
        if not isinstance(h, int) or not LIMITS["min_height"] <= h <= LIMITS["max_height"]:
            e.append(f'floors[{i}] height is {h}; it must be a whole number '
                     f'{LIMITS["min_height"]}-{LIMITS["max_height"]}.')

    if "roof" in plan and plan["roof"] not in ROOFS:   # optional: the theme's shape decides
        e.append(f'roof is "{plan["roof"]}"; it must be one of {", ".join(ROOFS)}.')

    used = {}   # (wall, floor, position) -> what
    ladder = len(floors) > 1

    def check_opening(kind, o, floor_default=None):
        wall, pos = o.get("wall"), o.get("position")
        fl = o.get("floor", floor_default)
        if wall not in WALLS:
            e.append(f'{kind} wall is "{wall}"; it must be north, south, east or west.')
            return
        n = wall_length(plan, wall)
        if not isinstance(pos, int) or not 1 <= pos <= n - 2:
            e.append(f'{kind} on the {wall} wall has position {pos}; '
                     f'it must be 1-{n - 2} (0 and {n - 1} are corner posts).')
            return
        if not isinstance(fl, int) or not 1 <= fl <= max(len(floors), 1):
            e.append(f'{kind} floor is {fl}; it must be 1-{len(floors)}.')
            return
        if ladder and wall == "north" and pos == 1:
            e.append(f'{kind} on the north wall at position 1 (floor {fl}) is where the '
                     f'ladder stands; use another position.')
        key = (wall, fl, pos)
        if key in used:
            e.append(f'{kind} on the {wall} wall, floor {fl}, position {pos} '
                     f'overlaps the {used[key]}.')
        used[key] = kind

    door = plan["door"]
    if not isinstance(door, dict):
        e.append('"door" must be an object with "wall" and "position".')
    else:
        if door.get("floor", 1) != 1:
            e.append("The door must be on floor 1 (the ground floor).")
        check_opening("door", door, floor_default=1)
        if site and site.get("entrance") and door.get("wall") != site["entrance"]:
            e.append(f'The door is on the {door.get("wall")} wall, but the path reaches '
                     f'the plot from the {site["entrance"]}; put the door on the {site["entrance"]} wall.')

    for i, wdw in enumerate(plan.get("windows", []), 1):
        if not isinstance(wdw, dict):
            e.append(f"windows[{i}] must be an object.")
            continue
        check_opening(f"window {i}", wdw)
    if not plan.get("windows"):
        e.append("Add at least one window.")
    return e


if __name__ == "__main__":
    import json, sys
    plan = json.load(open(sys.argv[1]))
    site = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
    errs = check_plan(plan, site)
    print("OK" if not errs else "\n".join("- " + x for x in errs))
