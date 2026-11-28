"""첫 근무 때만 전체 구도에서 입구로 돌아오는 탑다운 카메라."""

from dataclasses import replace
from math import pi, sin

from game.layout import WIDTH, BOARD_BOTTOM, BOARD_TOP
from game.navigation import TopDownBoard
from game.play_effects import ring
from game.worker_animation import smooth


# 전경에서 입구로 돌아오는 길에 짚어 줄 장치 위치.
LANDMARKS = {"stage_04": (4, 3), "stage_05": (6, 3), "stage_06": (4, 4),
             "stage_07": (3, 2), "stage_08": (1, 2)}


def blend(start, end, progress):
    weight = smooth(progress)
    return tuple(a + (b - a) * weight for a, b in zip(start, end))


class EntryCamera:
    def __init__(self, game, gameplay, section, props, now):
        level = game.level
        wide = TopDownBoard.fit(level.width, level.height, level.walls)
        self.started = now
        self.full_board = wide
        self.has_sections = bool(section)
        self.duration = 2.3 if section else 1.55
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
        if not self.has_sections:
            pose = blend(self.wide, self.end, (elapsed - .74) / (self.duration - .74))
        elif elapsed < .48:
            pose = blend(self.opening, self.wide, elapsed / .48)
        elif elapsed < 1.20:
            pose = blend(self.wide, self.focus, (elapsed - .48) / .72)
        else:
            pose = blend(self.focus, self.end, (elapsed - 1.42) / (self.duration - 1.42))
        return replace(self.full_board, camera_pose=pose)

    def draw_arrival(self, board, player, elapsed):
        arrival = (elapsed - self.duration + .50) / .50
        if 0 < arrival < 1:
            ring(*board.screen(player), board.cell_size * (.43 + .14 * arrival),
                 (145, 224, 196), 160 * sin(pi * arrival))
