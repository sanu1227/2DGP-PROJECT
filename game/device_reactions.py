"""장치가 작동할 때 인접 바닥과 벽에 짧은 반응을 그린다."""

from ctypes import c_int
from math import pi, sin

import pico2d.pico2d as p

from game.layout import HEIGHT
from game.levels import DIRECTIONS
from game.play_effects import alpha_blend
from game.room_debris import draw_chip
from game.worker_animation import smooth


WAVES = {
    "plate": ((124, 228, 199), .40, 1),
    "gate": ((221, 186, 143), .58, 1),
    "work": ((255, 189, 106), .47, 1),
    "trap": ((252, 143, 74), .60, 2),
    "air": ((180, 218, 218), .64, 1),
    "mana": ((204, 139, 255), .50, 1),
}
IMPACTS = {"gate", "trap", "air"}
STEP_DELAY = .09
FLOOR_FAN = (c_int * 12)(0, 1, 4, 1, 2, 4, 2, 3, 4, 3, 0, 4)


class DeviceReactions:
    def __init__(self):
        self.bursts = {}

    def start(self, kind, pos, now):
        self.bursts[kind, pos] = now

    def gust(self, pos, now):
        """가까운 불꽃과 깃발에 전달되는 충격의 크기."""
        if pos is None:
            return 0
        x, y = pos
        gust = 0
        for (kind, (ox, oy)), began in self.bursts.items():
            if kind not in IMPACTS:
                continue
            distance = abs(x - ox) + abs(y - oy)
            age = now - began - distance * .04
            if distance < 2.1 and 0 <= age < .48:
                falloff = (1 - age / .48) * (1 - distance / 2.1)
                gust += sin(age * 21) * falloff
        return max(-1, min(1, gust))

    def draw(self, board, level, now):
        self.bursts = {(kind, pos): began for (kind, pos), began in self.bursts.items()
                       if now - began < WAVES[kind][1] + (WAVES[kind][2] - 1) * STEP_DELAY}
        if not self.bursts:
            return
        with alpha_blend():
            for (kind, (x, y)), began in self.bursts.items():
                color, duration, reach = WAVES[kind]
                for dx, dy in DIRECTIONS.values():
                    for distance in range(1, reach + 1):
                        cell = (x + dx * distance, y + dy * distance)
                        if not (0 <= cell[0] < level.width and 0 <= cell[1] < level.height):
                            break
                        age = now - began - (distance - 1) * STEP_DELAY
                        phase = age / duration
                        if cell in level.walls:
                            if kind in IMPACTS and 0 <= phase < 1:
                                wall_dust(board, cell, (dx, dy), color, phase, steam=kind == "air")
                            break
                        if 0 <= phase < 1:
                            sweep_floor(board, cell, (dx, dy), color, phase, 1 / distance)


def sweep_floor(board, cell, direction, color, phase, strength):
    """반사광이 장치 쪽 가장자리에서 옆 칸을 짧게 훑고 사라진다."""
    x, y = cell
    dx, dy = direction
    travel = -.37 + .74 * smooth(phase)
    center = (x + dx * travel, y + dy * travel)
    alpha = round(126 * sin(pi * phase) ** .75 * strength)
    corners = []
    for along, side in ((-.13, -.46), (.13, -.46), (.13, .46), (-.13, .46)):
        corners.append((center[0] + along * dx - side * dy, center[1] + along * dy + side * dx))
    points = (*corners, center)
    vertices = (p.SDL_Vertex * len(points))()
    for index, tile_point in enumerate(points):
        sx, sy = board.screen(tile_point)
        vertices[index] = p.SDL_Vertex(p.SDL_FPoint(sx, HEIGHT - 1 - sy),
                                       p.SDL_Color(*color, alpha if index == 4 else 0), p.SDL_FPoint())
    p.SDL_RenderGeometry(p.renderer, None, vertices, len(vertices), FLOOR_FAN, len(FLOOR_FAN))


def wall_dust(board, cell, direction, color, phase, *, steam):
    """바로 맞닿은 벽에서만 가루가 떨어지거나 증기가 퍼진다."""
    x, y = cell
    dx, dy = direction
    scale = board.half_width
    for index, offset in enumerate((-.27, -.08, .12, .29)):
        age = phase * 1.22 - index * .07
        if not 0 <= age < 1:
            continue
        slide = .52 + .30 * age
        sx, sy = board.screen((x - dx * slide - dy * offset, y - dy * slide + dx * offset))
        opacity = round(175 * sin(pi * age) ** .7)
        if steam:
            p.draw_circle(sx, sy + age * scale * .46, max(2, round(scale * (.07 + .16 * age))),
                          *color, opacity // 2, filled=True)
        else:
            height = scale * (.27 + .08 * (index % 2)) * (1 - age * age)
            draw_chip(sx, sy + height, max(1.5, scale * .067), index + age * 4, opacity)
