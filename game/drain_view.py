"""독립 시제품과 본편에서 사용하는 배수구 조작 그림."""

import pico2d.pico2d as p

from game.drain_repair import END, JAM, SHARD, START, CENTER, on_arc

STONE = (62, 75, 81)
STEEL = (133, 155, 160)
BRASS = (205, 163, 102)
RED = (226, 123, 94)
WATER = (78, 195, 193)
INK = (230, 238, 236)


def draw_mechanism(repair, *, origin=(0, 0), scale=1):
    ox, oy = origin

    def box(x1, y1, x2, y2, color):
        p.draw_rectangle(ox + x1 * scale, oy + y1 * scale,
                         ox + x2 * scale, oy + y2 * scale, *color, filled=True)

    def line(start, end, color):
        p.draw_line(ox + start[0] * scale, oy + start[1] * scale,
                    ox + end[0] * scale, oy + end[1] * scale, *color)

    box(97, 93, 705, 399, STONE)
    box(115, 112, 686, 383, (24, 35, 40))
    box(155, 231, 650, 271, WATER if repair.done else (47, 96, 105))
    if not repair.flow_reduced or repair.done:
        for x in range(162, 641, 40):
            line((x, 262), (x + 28, 262), INK if repair.done else WATER)
    for angle in range(START, END + 1, 6):
        x, y = on_arc(angle, 123)
        color = RED if abs(angle - JAM) < 6 and not repair.shard_removed else STEEL
        box(x - 2, y - 2, x + 2, y + 2, color)

    if not repair.shard_removed:
        x, y = SHARD[0] + repair.shard_offset, SHARD[1]
        color = BRASS if repair.shard_loose else RED
        for offset in range(-10, 12):
            line((x - 20 + abs(offset) / 2, y + offset), (x + 19 - offset / 2, y + offset), color)
    tip_x, tip_y = on_arc(repair.angle, 101)
    color = WATER if repair.done else BRASS
    for offset in range(-4, 5):
        line((CENTER[0], CENTER[1] + offset), (tip_x, tip_y + offset), color)
    box(337, 239, 363, 263, STEEL)
    box(tip_x - 13, tip_y - 13, tip_x + 13, tip_y + 13, color)
    box(tip_x - 8, tip_y - 8, tip_x + 8, tip_y + 8, (26, 121, 125) if repair.done else (106, 82, 54))
