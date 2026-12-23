"""Quick isometric preview of a blueprint built with tokens (for checking, not exact textures).

Usage: python render_iso.py roles.json tokens.json out.png [title]
Draws two views side by side: from the south-east and from the north-west.
"""
import json, sys, os
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(__file__))
from build import build
from blockstr import parse

COLORS = [  # first match wins
    ("glass_pane", (170, 210, 235)), ("lantern", (250, 200, 80)), ("ladder", (160, 120, 60)),
    ("mossy", (95, 120, 80)), ("cobble", (120, 120, 120)), ("deepslate", (70, 70, 75)),
    ("stone_brick", (135, 135, 135)), ("andesite", (150, 150, 150)),
    ("calcite", (225, 225, 220)), ("white_terracotta", (210, 180, 165)),
    ("yellow_terracotta", (190, 140, 40)), ("red_terracotta", (145, 65, 50)),
    ("brick", (150, 75, 60)), ("mud_brick", (140, 105, 80)),
    ("stripped_oak", (180, 145, 90)), ("stripped_spruce", (120, 90, 55)),
    ("dark_oak", (65, 45, 25)), ("oak_log", (95, 75, 45)), ("oak", (165, 130, 80)),
    ("spruce", (110, 80, 50)), ("copper", (80, 160, 140)), ("grass", (100, 160, 70)),
    ("dirt", (130, 95, 60)),
]


def color(block):
    name = parse(block)[0].replace("minecraft:", "")
    for key, c in COLORS:
        if key in name:
            return c
    return (200, 0, 200)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def draw_view(blocks, flip, s=14):
    pts = {}
    for (x, y, z), b in blocks.items():
        if flip:
            x, z = -x, -z
        pts[(x, y, z)] = b
    cx, sx = 0.866 * s, 0.5 * s
    proj = lambda x, y, z: ((x - z) * cx, (x + z) * sx - y * s)
    xs = [proj(*k) for k in pts]
    minx = min(p[0] for p in xs) - 2 * s; maxx = max(p[0] for p in xs) + 2 * s
    miny = min(p[1] for p in xs) - 2 * s; maxy = max(p[1] for p in xs) + 2 * s
    img = Image.new("RGB", (int(maxx - minx), int(maxy - miny)), "white")
    dr = ImageDraw.Draw(img, "RGBA")
    for (x, y, z) in sorted(pts, key=lambda k: (k[0] + k[2], k[1])):
        b = pts[(x, y, z)]
        name = parse(b)[0]
        c = color(b)
        alpha = 110 if "glass" in name else 255
        h = 0.5 if ("slab" in name and "type=bottom" in b) else 1.0

        def P(dx, dy, dz):
            px, py = proj(x + dx, y + dy, z + dz)
            return (px - minx, py - miny)
        top = [P(0, h, 0), P(1, h, 0), P(1, h, 1), P(0, h, 1)]
        east = [P(1, 0, 0), P(1, h, 0), P(1, h, 1), P(1, 0, 1)]
        south = [P(0, 0, 1), P(1, 0, 1), P(1, h, 1), P(0, h, 1)]
        for face, f in ((top, 1.15), (east, 0.8), (south, 0.65)):
            dr.polygon(face, fill=shade(c, f) + (alpha,), outline=(0, 0, 0, 40))
    return img


def main(roles, tokens, out, title=None):
    tok = json.load(open(tokens))
    rebuilt = build(json.load(open(roles)), tok["roles"])
    blocks = {k: v for k, (s, v) in rebuilt.items()}
    a, b = draw_view(blocks, False), draw_view(blocks, True)
    pad = 40
    W, H = a.width + b.width + 3 * 20, max(a.height, b.height) + pad + 30
    img = Image.new("RGB", (W, H), "white")
    img.paste(a, (20, pad)); img.paste(b, (40 + a.width, pad))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
        small = ImageFont.truetype("DejaVuSans.ttf", 13)
    except OSError:
        font = small = ImageFont.load_default()
    d.text((20, 10), title or f"{os.path.basename(roles)} + {tok['style']}", fill="black", font=font)
    d.text((20, H - 24), "from south-east", fill="gray", font=small)
    d.text((40 + a.width, H - 24), "from north-west", fill="gray", font=small)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:])
