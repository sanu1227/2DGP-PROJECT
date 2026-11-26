"""탑다운에서 벽에 고정된 경첩과 회전하는 두 문짝을 그린다."""

from math import atan2, cos, pi, sin

import pico2d.pico2d as p

from game.levels import DIRECTIONS
from game.play_effects import alpha_blend


def draw_hinged_gate(art, x, y, size, opening, direction, design, *, lighting=None, opacity=1):
    # 문턱은 통과 방향과 수직이다.
    nx, row = DIRECTIONS[direction]
    ny = -row
    ax, ay = -ny, nx
    angle = pi / 2 * opening

    def point(along, forward):
        depth = forward * .72
        return x + size * (along * ax + depth * nx), y + size * (along * ay + depth * ny)

    alpha = round(255 * opacity)
    x1, y1 = point(-.447, -.074)
    x2, y2 = point(.447, .071)
    with alpha_blend():
        p.draw_rectangle(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2),
                         *design.body, alpha, filled=True)
        shadow = tuple(round(channel * .65) for channel in design.trim)
        for margin, color in ((-.055, shadow), (.052, design.trim)):
            p.draw_line(*point(-.410, margin), *point(.410, margin), *color, alpha)

    length = size * .408
    _, _, _, width, height = art.sprites[design.panel]
    panel_size = 2 * length * max(width, height) / width
    panel_depth = size * .224 * width / (2 * length * height)
    for side in (-1, 1):
        hinge_x, hinge_y = point(side * .424, 0)
        dx = -side * ax * cos(angle) + nx * sin(angle)
        dy = -side * ay * cos(angle) + ny * sin(angle)
        cx, cy = hinge_x + dx * length / 2, hinge_y + dy * length / 2
        art.draw(design.panel, cx, cy, panel_size, angle=atan2(dy, dx),
                 height_scale=panel_depth, section=(0, .5), lighting=lighting, opacity=opacity)

    art.draw(design.frame, x, y, size * 1.22, angle=atan2(ay, ax),
             height_scale=.62, outline=(.60 if opening > 0 else .35) * opacity,
             lighting=lighting, opacity=opacity)
