"""도면 위 마우스 획과 격자 경계가 만나는 지점을 계산하고 그린다."""

from math import hypot, inf

import pico2d.pico2d as p


def crossings(board, cell, start, target, end):
    """한 마우스 이동이 가로·세로 경계를 통과한 순서대로 칸을 돌려준다."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    while cell != target:
        x, y = cell
        px, py = board.screen(cell)
        col_step = (target[0] > x) - (target[0] < x)
        row_step = (target[1] > y) - (target[1] < y)
        tx = (px + col_step * board.half_width - start[0]) / dx if dx else 0
        ty = (py - row_step * board.half_height - start[1]) / dy if dy else 0
        if (tx if col_step else inf) <= (ty if row_step else inf):
            cell, t = (x + col_step, y), tx
        else:
            cell, t = (x, y + row_step), ty
        yield cell, (start[0] + dx * t, start[1] + dy * t)


def draw_ink(points, color, radius):
    """비스듬한 구간에도 같은 굵기를 유지하고 마우스를 뗀 끝을 둥글게 그린다."""
    for (x, y), (nx, ny) in zip(points, points[1:]):
        dx, dy = nx - x, ny - y
        length = hypot(dx, dy)
        if not length:
            continue
        for offset in range(-radius, radius + 1):
            ox, oy = -dy * offset / length, dx * offset / length
            p.draw_line(x + ox, y + oy, nx + ox, ny + oy, *color)
    for x, y in points:
        p.draw_circle(x, y, radius, *color, filled=True)


def draw_tool(tool, x, y):
    """커서 끝에 맞춘 연필과 지우개 표시."""
    if tool == "eraser":
        p.draw_rectangle(x, y, x + 19, y + 12, 48, 49, 40, filled=True)
        p.draw_rectangle(x + 2, y + 2, x + 9, y + 10, 204, 147, 124, filled=True)
        p.draw_rectangle(x + 10, y + 2, x + 17, y + 10, 231, 213, 179, filled=True)
        return
    p.draw_line(x, y, x + 9, y + 11, 65, 66, 48)
    for offset in range(-3, 4):
        color = (73, 63, 43) if abs(offset) == 3 else (217, 165, 81)
        p.draw_line(x + 6 - offset, y + 9 + offset, x + 16 - offset, y + 20 + offset, *color)
    p.draw_line(x + 6, y + 10, x + 15, y + 20, 251, 212, 129)
