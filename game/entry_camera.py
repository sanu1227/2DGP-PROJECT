"""첫 입장 때 방의 주요 구역을 훑고 수리공에게 돌아오는 카메라."""

from dataclasses import replace
from ctypes import byref, c_float
from math import cos, pi, sin

import pico2d.pico2d as p

from game.layout import WIDTH, HEIGHT, BOARD_BOTTOM, BOARD_TOP
from game.navigation import TopDownBoard
from game.play_effects import ring


# 각 방의 장치와 작업장을 둘러볼 화면 중심 좌표.
TOUR_ROUTES = {
    "stage_01": ((4.7, 2.8), (5, 5)),
    "stage_02": ((7.4, 1.9), (4.6, 5.5)),
    "stage_03": ((7.1, 2.2), (6.2, 5.4)),
    "stage_04": ((5.6, 2.5), (9.7, 5.5), (3.5, 8)),
    "stage_05": ((9.6, 2.2), (9, 7), (4.1, 8)),
    "stage_06": ((8.9, 2.2), (9.5, 6.7), (4.1, 5.4)),
    "stage_07": ((7, 2.1), (9.5, 7.7), (3.4, 7.5)),
    "stage_08": ((8.3, 2.2), (9, 5), (5.1, 7.5)),
}
OVERVIEW_HOLD = .30
LANDMARK_SPEED = .62
THRONE_SPEED = .45
TOUR_SCALE = 2.25
FOCUS_HALF_SECONDS = .58
FRAME_CENTER = (WIDTH / 2, (BOARD_BOTTOM + BOARD_TOP) / 2)
FOG_SECONDS = 1.65
SKIP_FOG_SECONDS = .65


def ease_camera(progress):
    """배율이 바뀌기 시작하고 멈출 때 속도와 가속도를 0으로 맞춘다."""
    t = max(0., min(1., progress))
    return t ** 3 * (10 + t * (-15 + 6 * t))


def camera_axis(times, positions, speeds):
    """각 경유점에서 앞뒤 구간이 속도와 가속도를 공유하는 이동 곡선."""
    spans = [end - start for start, end in zip(times, times[1:])]
    velocities = [0., *((positions[i + 1] - positions[i - 1]) * speeds[i] / (times[i + 1] - times[i - 1])
                       for i in range(1, len(positions) - 1)), 0.]
    arrivals, departures = [], []
    for i, span in enumerate(spans):
        delta = (positions[i + 1] - positions[i]) / span
        start, end = velocities[i:i + 2]
        departures.append((6 * delta - 4 * start - 2 * end) / span)
        arrivals.append((-6 * delta + 2 * start + 4 * end) / span)
    accelerations = [0., *((a + b) / 2 for a, b in zip(arrivals, departures[1:])), 0.]

    curves = []
    for i, span in enumerate(spans):
        position = positions[i]
        velocity = velocities[i] * span
        acceleration = accelerations[i] * span ** 2
        # 정규화한 구간 끝에서 맞춰야 할 위치·속도·가속도 차이.
        dp = positions[i + 1] - position - velocity - acceleration / 2
        dv = velocities[i + 1] * span - velocity - acceleration
        da = accelerations[i + 1] * span ** 2 - acceleration
        curves.append((position, velocity, acceleration / 2,
                       10 * dp - 4 * dv + da / 2, -15 * dp + 7 * dv - da, 6 * dp - 3 * dv + da / 2))
    return curves


def curve_position(curve, t):
    start, speed, acceleration, cubic, quartic, quintic = curve
    return start + t * (speed + t * (acceleration + t * (cubic + t * (quartic + t * quintic))))


class EntryCamera:
    def __init__(self, game, gameplay, section, props, now):
        level = game.level
        wide = TopDownBoard.fit(level.width, level.height, level.walls)
        self.started = now
        self.first_frame = True
        self.full_board = wide
        self.section = section
        self.duration = 5.8 if section else 3.8
        left, top, right, bottom = wide.bounds
        center = ((left + right) / 2, (top + bottom) / 2)
        x, y = gameplay.origin
        size = gameplay.cell_size
        self.end = x, y, size
        final_center = (FRAME_CENTER[0] - x) / size, (y - FRAME_CENTER[1]) / size

        route = TOUR_ROUTES.get(level.id, ())
        if level.id == "stage_08":
            throne = next((cell for sprite, cell, _ in props if sprite == "throne"), route[1])
            route = (route[0], throne, route[2])
        stops = (1.60, 2.85, self.duration - FOG_SECONDS) if section else (1.25, 2.45)
        self.times = (OVERVIEW_HOLD, *stops[:len(route)], self.duration)
        self.centers = (center, *route[:len(stops)], final_center)
        self.overview_size = wide.cell_size * 1.10
        self.tour_size = wide.cell_size * TOUR_SCALE if route else size
        self.return_at = self.times[-2] + .1 if route else self.duration
        landmark_speeds = [LANDMARK_SPEED] * (len(self.centers) - 2)
        if level.id == "stage_08":
            landmark_speeds[1] = THRONE_SPEED
        speeds = (1., *landmark_speeds, 1.)
        self.segments = tuple(zip(*(camera_axis(self.times, axis, speeds) for axis in zip(*self.centers))))

    def landmark_focus(self, elapsed):
        """장식을 지날 때에만 움직임을 강조한다."""
        for stop in self.times[1:-1]:
            distance = abs(elapsed - stop) / FOCUS_HALF_SECONDS
            if distance < 1:
                return .5 + .5 * cos(pi * distance)
        return 0.

    def cell_size_at(self, elapsed):
        """전경에서 한 번 가까워진 뒤 수리공에게 돌아갈 때까지 배율을 고정한다."""
        if elapsed <= self.times[1]:
            progress = ease_camera((elapsed - OVERVIEW_HOLD) / (self.times[1] - OVERVIEW_HOLD))
            return self.overview_size + (self.tour_size - self.overview_size) * progress
        if elapsed > self.return_at:
            progress = ease_camera((elapsed - self.return_at) / (self.duration - self.return_at))
            return self.tour_size + (self.end[2] - self.tour_size) * progress
        return self.tour_size

    def board(self, elapsed):
        if elapsed >= self.duration:
            return replace(self.full_board, camera_pose=self.end)
        x, y = self.centers[-1]
        for index, (start, end) in enumerate(zip(self.times, self.times[1:])):
            if elapsed <= end:
                progress = max(0., (elapsed - start) / (end - start))
                x, y = (curve_position(curve, progress) for curve in self.segments[index])
                break
        size = self.cell_size_at(elapsed)
        pose = FRAME_CENTER[0] - x * size, FRAME_CENTER[1] + y * size, size
        return replace(self.full_board, camera_pose=pose)

    def fog_progress(self, elapsed):
        return max(0., min(1., 1 - (self.duration - elapsed) / FOG_SECONDS))

    def draw_arrival(self, board, player, elapsed):
        arrival = (elapsed - self.duration + .50) / .50
        if 0 < arrival < 1:
            ring(*board.screen(player), board.cell_size * (.43 + .14 * arrival),
                 (145, 224, 196), 160 * sin(pi * arrival))


class EntryTarget:
    """카메라 연출에서 크기가 같은 렌더 타깃을 재사용한다."""

    def __init__(self):
        self.textures = {}

    def close(self):
        for texture in self.textures.values():
            p.SDL_DestroyTexture(texture)
        self.textures.clear()

    def render(self, scale, paint):
        if scale not in self.textures:
            texture = p.SDL_CreateTexture(p.renderer, p.SDL_PIXELFORMAT_RGB888, p.SDL_TEXTUREACCESS_TARGET,
                                           round(WIDTH * scale), round(HEIGHT * scale))
            if not texture:
                return None
            p.SDL_SetTextureScaleMode(texture, p.SDL_ScaleModeLinear)
            self.textures[scale] = texture
        texture = self.textures[scale]
        previous = p.SDL_GetRenderTarget(p.renderer)
        sx, sy = c_float(), c_float()
        p.SDL_RenderGetScale(p.renderer, byref(sx), byref(sy))
        if p.SDL_SetRenderTarget(p.renderer, texture) < 0:
            return None
        try:
            p.SDL_RenderSetScale(p.renderer, scale, scale)
            paint()
        finally:
            p.SDL_SetRenderTarget(p.renderer, previous)
            p.SDL_RenderSetScale(p.renderer, sx.value, sy.value)
        return texture


class EntryFog(EntryTarget):
    """같은 카메라로 그린 두 방 화면을 섞어 탐색 구역과 수리공은 선명하게 유지한다."""

    def draw(self, opacity, draw_explored):
        sx, sy = c_float(), c_float()
        p.SDL_RenderGetScale(p.renderer, byref(sx), byref(sy))
        texture = self.render(sx.value, draw_explored)
        if not texture:
            if opacity:
                draw_explored()
            return
        if not opacity:
            return
        p.SDL_SetTextureBlendMode(texture, p.SDL_BLENDMODE_BLEND)
        p.SDL_SetTextureAlphaMod(texture, round(255 * opacity))
        p.SDL_RenderCopy(p.renderer, texture, None, None)
