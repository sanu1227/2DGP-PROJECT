"""첫 근무 때만 전체 구도에서 입구로 돌아오는 탑다운 카메라."""

from dataclasses import replace
from math import pi, sin

from game.layout import WIDTH, BOARD_BOTTOM, BOARD_TOP
from game.navigation import TopDownBoard
from game.play_effects import alpha_blend, ring
from game.topdown_terrain import materials_for, radial_layer
from game.worker_animation import smooth


# 모두 입구에서 볼 수 있는 장치다. 왕좌만 안개 속 장식으로 따로 보여 준다.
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
        self.gameplay = gameplay
        self.section = section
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
        self.throne = None
        self.hidden_tiles = []
        if section:
            landmark = LANDMARKS[level.id]
            self.focus = frame(landmark, gameplay.cell_size * .97)
            materials = materials_for(int(level.id[-2:]))
            for y in range(level.height):
                for x in range(level.width):
                    cell = x, y
                    if cell in section.painted_floor or cell in section.walls:
                        continue
                    if cell not in level.walls:
                        self.hidden_tiles.append((cell, materials.floor, .46))
                    elif any((x + dx, y + dy) not in level.walls
                             for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0))
                             if 0 <= x + dx < level.width and 0 <= y + dy < level.height):
                        self.hidden_tiles.append((cell, materials.rocks[0], .29))
            if level.id == "stage_08":
                self.throne = next(((cell, scale) for sprite, cell, scale in props if sprite == "throne"), None)
                if self.throne:
                    self.opening = frame(self.throne[0], gameplay.cell_size * 1.10)

    def board(self, elapsed):
        if not self.section:
            pose = blend(self.wide, self.end, (elapsed - .74) / (self.duration - .74))
        elif elapsed < .48:
            pose = blend(self.opening, self.wide, elapsed / .48)
        elif elapsed < 1.20:
            pose = blend(self.wide, self.focus, (elapsed - .48) / .72)
        else:
            pose = blend(self.focus, self.end, (elapsed - 1.42) / (self.duration - 1.42))
        return replace(self.gameplay, camera_pose=pose)

    def draw_accents(self, art, board, player, elapsed):
        # 미탐색 석실은 어두운 석재만 그려 도선·단자·거울 방향을 숨긴다.
        opacity = 1 - smooth((elapsed - .78) / .76)
        if self.hidden_tiles and opacity > 0:
            for cell, tile, strength in self.hidden_tiles:
                art.draw(tile, *board.screen(cell), board.cell_size, tint=(126, 139, 158),
                         opacity=strength * opacity)
            if self.throne:
                cell, scale = self.throne
                x, y = board.screen(cell)
                size = board.cell_size
                with alpha_blend():
                    radial_layer(x, y, size * 1.24, size * .86, (171, 102, 70), round(94 * opacity))
                art.draw("throne", x, y, size * scale, tint=(178, 161, 149), opacity=opacity)
        arrival = (elapsed - self.duration + .50) / .50
        if 0 < arrival < 1:
            ring(*board.screen(player), board.cell_size * (.43 + .14 * arrival),
                 (145, 224, 196), 160 * sin(pi * arrival))
