"""첫 입장 때 방의 주요 구역을 훑고 수리공에게 돌아오는 카메라."""

from dataclasses import replace
from math import cos, pi, sin

import pico2d.pico2d as p

from game.layout import WIDTH, HEIGHT, BOARD_BOTTOM, BOARD_TOP
from game.navigation import TopDownBoard
from game.play_effects import ring
from game.worker_animation import smooth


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


def keyframe_velocities(times, centers):
    # 양 끝에서 서서히 출발하고 멈춘다. 중간 구도는 앞뒤 구도를 잇는 속도로 통과한다.
    velocities = [
        tuple((end - start) / (end_at - start_at) for start, end in zip(before, after))
        for start_at, end_at, before, after in zip(times, times[2:], centers, centers[2:])
    ]
    return [(0., 0.), *velocities, (0., 0.)]


def interpolate_center(progress, span, start, end, incoming, outgoing):
    t = max(0., min(1., progress))
    t2 = t * t
    t3 = t2 * t
    return tuple(
        (2 * t3 - 3 * t2 + 1) * first + (t3 - 2 * t2 + t) * span * first_speed
        + (3 * t2 - 2 * t3) * second + (t3 - t2) * span * second_speed
        for first, second, first_speed, second_speed in zip(start, end, incoming, outgoing)
    )


def tour_progress(progress, start_speed, end_speed):
    """경유점 앞뒤의 진행 속도만 바꾸고 카메라 동선은 유지한다."""
    t = max(0., min(1., progress))
    return t + t * (1 - t) * ((start_speed - 1) * (1 - t) + (1 - end_speed) * t)


class EntryCamera:
    def __init__(self, game, gameplay, section, props, now):
        level = game.level
        wide = TopDownBoard.fit(level.width, level.height, level.walls)
        self.started = now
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
        self.velocities = keyframe_velocities(self.times, self.centers)
        self.overview_size = wide.cell_size * 1.10
        self.tour_size = wide.cell_size * TOUR_SCALE if route else size
        self.return_at = self.times[-2] + .1 if route else self.duration
        landmark_speeds = [LANDMARK_SPEED] * (len(self.centers) - 2)
        if level.id == "stage_08":
            landmark_speeds[1] = THRONE_SPEED
        self.speeds = (1., *landmark_speeds, 1.)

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
            progress = smooth((elapsed - OVERVIEW_HOLD) / (self.times[1] - OVERVIEW_HOLD))
            return self.overview_size + (self.tour_size - self.overview_size) * progress
        if elapsed > self.return_at:
            progress = smooth((elapsed - self.return_at) / (self.duration - self.return_at))
            return self.tour_size + (self.end[2] - self.tour_size) * progress
        return self.tour_size

    def board(self, elapsed):
        if elapsed >= self.duration:
            return replace(self.full_board, camera_pose=self.end)
        x, y = self.centers[-1]
        for index, (start, end) in enumerate(zip(self.times, self.times[1:])):
            if elapsed <= end:
                span = end - start
                progress = tour_progress((elapsed - start) / span, *self.speeds[index:index + 2])
                x, y = interpolate_center(progress, span, *self.centers[index:index + 2],
                                          *self.velocities[index:index + 2])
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


class EntryFog:
    """같은 카메라로 그린 두 방 화면을 섞어 탐색 구역과 수리공은 선명하게 유지한다."""

    def __init__(self):
        self.texture = None

    def close(self):
        if self.texture:
            p.SDL_DestroyTexture(self.texture)
            self.texture = None

    def draw(self, opacity, draw_explored):
        if not self.texture:
            self.texture = p.SDL_CreateTexture(p.renderer, p.SDL_PIXELFORMAT_RGB888,
                                               p.SDL_TEXTUREACCESS_TARGET, WIDTH, HEIGHT)
        previous = p.SDL_GetRenderTarget(p.renderer)
        if not self.texture or p.SDL_SetRenderTarget(p.renderer, self.texture) < 0:
            draw_explored()
            return
        try:
            draw_explored()
        finally:
            p.SDL_SetRenderTarget(p.renderer, previous)
        p.SDL_SetTextureBlendMode(self.texture, p.SDL_BLENDMODE_BLEND)
        p.SDL_SetTextureAlphaMod(self.texture, round(255 * opacity))
        p.SDL_RenderCopy(p.renderer, self.texture, None, None)
