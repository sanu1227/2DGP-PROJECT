"""탑다운에서 벽에 고정된 경첩과 회전하는 두 문짝을 그린다."""

from math import atan2, cos, pi, sin

import pico2d.pico2d as p

from game.levels import DIRECTIONS
from game.scenery import texture_tint


def draw_hinged_gate(art, wood, x, y, size, opening, direction, materials):
    # 지도 방향을 화면 좌표로 바꾼다. 문턱은 통과 방향과 수직이다.
    nx, row = DIRECTIONS[direction]
    ny = -row
    ax, ay = -ny, nx
    angle = pi / 2 * opening

    def point(along, forward):
        depth = forward * .72
        return x + size * (along * ax + depth * nx), y + size * (along * ay + depth * ny)

    def fill(left, bottom, right, top, color):
        x1, y1 = point(left, bottom)
        x2, y2 = point(right, top)
        p.draw_rectangle(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2), *color, filled=True)

    def stone(sprite, left, bottom, right, top):
        x1, y1 = point(left, bottom)
        x2, y2 = point(right, top)
        width, height = abs(x2 - x1), abs(y2 - y1)
        _, _, _, source_w, source_h = art.sprites[sprite]
        art.draw(sprite, (x1 + x2) / 2, (y1 + y2) / 2, width * max(source_w, source_h) / source_w,
                 height_scale=height * source_w / (width * source_h))

    for side in (-1, 1):
        left, right = sorted((side * .415, side * .638))
        fill(left, -.175, right, .175, (24, 24, 26))
        stone(materials.face, left + .012, -.156, right - .012, .154)
        left, right = sorted((side * .490, side * .610))
        stone(materials.cap, left, -.161, right, .161)

    fill(-.447, -.074, .447, .071, (50, 47, 45))
    for margin, color in ((-.055, (104, 89, 71)), (.052, (138, 123, 105))):
        p.draw_line(*point(-.410, margin), *point(.410, margin), *color)

    length, depth = size * .408, size * .133
    for side in (-1, 1):
        hinge_x, hinge_y = point(side * .424, 0)
        dx = -side * ax * cos(angle) + nx * sin(angle)
        dy = -side * ay * cos(angle) + ny * sin(angle)
        cx, cy = hinge_x + dx * length / 2, hinge_y + dy * length / 2
        facing = atan2(dy, dx)

        with texture_tint(wood.texture, (61, 42, 31)):
            wood.composite_draw(facing, "", cx + 1, cy - 2, length + 2, depth + 2)
        with texture_tint(wood.texture, (243, 221, 194)):
            wood.composite_draw(facing, "", cx, cy, length, depth)

        def leaf(along, across):
            return (hinge_x + dx * length * along - dy * depth * across,
                    hinge_y + dy * length * along + dx * depth * across)

        for edge in (-.44, .44):
            p.draw_line(*leaf(.035, edge), *leaf(.98, edge), 130, 101, 77)
        for joint in (.16, .62, .94):
            p.draw_line(*leaf(joint, -.44), *leaf(joint, .44), 48, 46, 46)
            p.draw_line(*leaf(joint + .031, -.42), *leaf(joint + .031, .42), 155, 130, 93)
        p.draw_circle(*leaf(.815, 0), max(2, round(size * .045)), 61, 45, 41, filled=True)
        p.draw_circle(*leaf(.815, .04), max(1, round(size * .027)), 229, 181, 104, filled=True)
        p.draw_circle(hinge_x, hinge_y, max(2, round(size * .054)), 39, 39, 43, filled=True)
        p.draw_circle(hinge_x, hinge_y, max(1, round(size * .032)), 177, 147, 100, filled=True)
