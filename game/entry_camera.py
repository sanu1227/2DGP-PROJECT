"""첫 근무 때만 전체 구도에서 입구로 돌아오는 탑다운 카메라."""

from dataclasses import replace
from math import pi, sin

import pico2d.pico2d as p

from game.layout import WIDTH, HEIGHT, BOARD_BOTTOM, BOARD_TOP
from game.navigation import TopDownBoard
from game.play_effects import ring
from game.worker_animation import smooth


# 전경에서 입구로 돌아오는 길에 짚어 줄 장치 위치.
LANDMARKS = {"stage_04": (4, 3), "stage_05": (6, 3), "stage_06": (4, 4),
             "stage_07": (3, 2), "stage_08": (1, 2)}
FOG_SECONDS = 1.65
SKIP_FOG_SECONDS = .65


def blend(start, end, progress):
    weight = smooth(progress)
    return tuple(a + (b - a) * weight for a, b in zip(start, end))


class EntryCamera:
    def __init__(self, game, gameplay, section, props, now):
        level = game.level
        wide = TopDownBoard.fit(level.width, level.height, level.walls)
        self.started = now
        self.full_board = wide
        self.section = section
        self.duration = 5.8 if section else 3.8
        self.end = (*gameplay.origin, gameplay.cell_size)
        left, top, right, bottom = wide.bounds
        center = ((left + right) / 2, (top + bottom) / 2)

        def frame(cell, size):
            return WIDTH / 2 - cell[0] * size, (BOARD_BOTTOM + BOARD_TOP) / 2 + cell[1] * size, size

        self.wide = frame(center, wide.cell_size * (.92 if section else .80))
        # 첫 세 방은 반대편에서 넓게 출발해 수리공 쪽으로 구도를 당긴다.
        if not section:
            sweep_from = tuple(mid + (mid - start) * .35 for mid, start in zip(center, level.start))
            self.wide = frame(sweep_from, wide.cell_size * .80)
        self.opening = self.wide
        self.focus = self.wide
        if section:
            landmark = LANDMARKS[level.id]
            self.focus = frame(landmark, gameplay.cell_size * .97)
            if level.id == "stage_08":
                throne = next((cell for sprite, cell, _ in props if sprite == "throne"), None)
                if throne is not None:
                    self.opening = frame(throne, gameplay.cell_size * 1.10)

    def board(self, elapsed):
        if not self.section:
            pose = blend(self.wide, self.end, (elapsed - 1.85) / (self.duration - 1.85))
        elif elapsed < 1.05:
            pose = blend(self.opening, self.wide, elapsed / 1.05)
        elif elapsed < 3.75:
            # 왕좌에서 물러난 뒤에도 방 전체를 읽을 시간을 준다.
            pose = blend(self.wide, self.focus, (elapsed - 2.5) / 1.25)
        else:
            pose = blend(self.focus, self.end, self.fog_progress(elapsed))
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
