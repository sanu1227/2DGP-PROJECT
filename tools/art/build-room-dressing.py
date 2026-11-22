"""방별 벽면과 장치 받침을 한 장의 아틀라스로 만든다."""

from math import cos, pi, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[2]
CELL = 128
# 정비실, 납골당, 서고, 감옥, 배수로, 중계실, 보물창고, 왕좌실
MATERIALS = (
    ((92, 66, 49), (178, 119, 70), "rivets"),
    ((83, 76, 96), (165, 150, 171), "ossuary"),
    ((53, 76, 100), (132, 163, 181), "archive"),
    ((61, 66, 73), (145, 151, 158), "bars"),
    ((50, 79, 67), (103, 147, 117), "drain"),
    ((51, 78, 90), (97, 167, 178), "relay"),
    ((91, 70, 38), (194, 150, 75), "vault"),
    ((91, 47, 53), (177, 108, 93), "crown"),
)


def shade(color, amount, alpha=255):
    return tuple(max(0, min(255, round(ch * amount))) for ch in color) + (alpha,)


def octagon(x, y, half, cut):
    return [(x - half + cut, y - half), (x + half - cut, y - half),
            (x + half, y - half + cut), (x + half, y + half - cut),
            (x + half - cut, y + half), (x - half + cut, y + half),
            (x - half, y + half - cut), (x - half, y - half + cut)]


def motif(draw, name, x, y, radius, color, width):
    def line(points):
        draw.line([(x + dx * radius, y + dy * radius) for dx, dy in points],
                  fill=color, width=width, joint="curve")

    def ellipse(dx, dy, r):
        draw.ellipse((x + (dx - r) * radius, y + (dy - r) * radius,
                      x + (dx + r) * radius, y + (dy + r) * radius), outline=color, width=width)

    if name == "rivets":
        ellipse(0, 0, .82)
        ellipse(0, 0, .47)
        for index in range(8):
            angle = index * pi / 4
            line([(.60 * cos(angle), .60 * sin(angle)), (cos(angle), sin(angle))])
    elif name == "ossuary":
        for dx, dy in ((-.37, 0), (.37, 0), (0, -.37), (0, .37)):
            ellipse(dx, dy, .41)
        ellipse(0, 0, .15)
    elif name == "archive":
        line([(-.86, .66), (-.86, -.64), (-.22, -.64), (0, -.44), (.22, -.64),
              (.86, -.64), (.86, .66), (.22, .66), (0, .83), (-.22, .66), (-.86, .66)])
        line([(0, -.44), (0, .83)])
        for dx in (-.64, .25):
            for dy in (-.27, .01, .29):
                line([(dx, dy), (dx + .39, dy)])
    elif name in ("bars", "drain"):
        line([(-.83, -.75), (.83, -.75), (.83, .75), (-.83, .75), (-.83, -.75)])
        for offset in (-.45, 0, .45):
            if name == "bars":
                line([(offset, .75), (offset, -.75)])
            else:
                line([(-.76, offset), (.76, offset)])
    elif name == "relay":
        line([(0, -1), (.82, -.46), (.82, .46), (0, 1), (-.82, .46), (-.82, -.46), (0, -1)])
        line([(-.82, .46), (0, -.08), (.82, .46)])
        line([(0, -.08), (0, -1)])
        ellipse(0, -.08, .23)
    elif name == "vault":
        line([(0, -1), (.90, 0), (0, 1), (-.90, 0), (0, -1)])
        line([(0, -.60), (.54, 0), (0, .60), (-.54, 0), (0, -.60)])
    else:
        line([(-.9, -.56), (-.49, -.12), (0, -.74), (.49, -.12), (.9, -.56),
              (.64, .53), (-.64, .53), (-.9, -.56)])
        line([(-.59, .73), (.59, .73)])


def bracket(base, edge, name):
    tile = Image.new("RGBA", (CELL, CELL))
    draw = ImageDraw.Draw(tile)
    cut = {"rivets": 11, "ossuary": 24, "archive": 18, "bars": 6, "drain": 18,
           "relay": 28, "vault": 17, "crown": 22}[name]
    draw.polygon(octagon(64, 67, 61, cut), fill=(9, 11, 13, 155))
    draw.polygon(octagon(64, 62, 60, cut), fill=shade(base, .79))
    lip = octagon(64, 62, 58, cut)
    draw.line(lip + lip[:1], fill=shade(edge, .58), width=2)
    draw.line(lip[:4], fill=shade(edge, .80), width=2)
    draw.polygon(octagon(64, 62, 43, max(3, cut - 6)), fill=shade(base, .53))
    for x, y in ((64, 10), (64, 112), (12, 62), (116, 62)):
        motif(draw, name, x, y, 5, shade(edge, .94), 1)
    for x, y in ((30, 18), (98, 18), (30, 106), (98, 106)):
        draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=shade(edge, .63))
    return tile


def relief(base, edge, name):
    tile = Image.new("RGBA", (CELL, CELL))
    draw = ImageDraw.Draw(tile)
    contour = [(9, 117), (9, 48), (20, 25), (39, 10), (64, 4),
               (89, 10), (108, 25), (119, 48), (119, 117)]
    draw.polygon(contour, fill=shade(base, .66, 104))
    grain = Random(name)
    for _ in range(3200):
        x, y = grain.randrange(CELL), grain.randrange(CELL)
        if tile.getpixel((x, y))[3]:
            draw.point((x, y), fill=shade(base, grain.uniform(.46, .82), grain.randrange(78, 122)))
    inset = [(x, y + 1) for x, y in contour]
    draw.line(inset, fill=shade(base, .32, 162), width=4, joint="curve")
    draw.line(contour, fill=shade(edge, .88, 120), width=2, joint="curve")
    draw.line([(15, 116), (15, 50), (25, 29), (42, 16), (64, 11),
               (86, 16), (103, 29), (113, 50), (113, 116)],
              fill=shade(edge, .65, 78), width=1, joint="curve")
    for y, depth in ((83, 0), (99, 7), (115, 12)):
        draw.line([(9 + depth, y), (119 - depth, y)], fill=shade(edge, .61, 106), width=1)
    motif(draw, name, 64, 53, 28, shade(base, .24, 220), 4)
    motif(draw, name, 64, 51, 28, shade(edge, .83, 142), 2)
    return tile


def main():
    atlas = Image.new("RGBA", (CELL * len(MATERIALS), CELL * 2))
    for index, materials in enumerate(MATERIALS):
        atlas.paste(bracket(*materials), (index * CELL, 0))
        atlas.paste(relief(*materials), (index * CELL, CELL))
    target = ROOT / "assets" / "fieldwork_v1" / "room_dressing.png"
    atlas.save(target, optimize=True)


if __name__ == "__main__":
    main()
