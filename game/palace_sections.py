"""왕좌실의 석벽과 문턱에 맞춘 구역별 탑다운 시야."""

from dataclasses import dataclass
from functools import cached_property, lru_cache

from game.levels import Pos
from game.navigation import TopDownBoard
from game.optics import box_hit


SECTION_NAMES = ("광로 전실", "인부 기록실", "왕좌 수리실", "복귀 회랑")
# 진행 방향의 다음 방에 발을 들이기 전까지 같은 구역을 유지한다.
THRESHOLDS = {(6, 3): (0, 1), (7, 5): (1, 2), (6, 7): (2, 3)}
VIEW_COLUMNS, VIEW_ROWS = 6, 5


@dataclass(frozen=True)
class PalaceSection:
    name: str
    floor: frozenset[Pos]
    walls: frozenset[Pos]
    size: tuple[int, int]

    @cached_property
    def board(self):
        xs, ys = zip(*self.floor)
        left = (min(xs) + max(xs) - VIEW_COLUMNS + 1) // 2
        top = (min(ys) + max(ys) - VIEW_ROWS + 1) // 2
        return TopDownBoard(*self.size, floor_bounds=(
            left, top, left + VIEW_COLUMNS - 1, top + VIEW_ROWS - 1))

    def beam_segments(self, segments):
        """광선에서 현재 석실의 바닥을 지나는 부분만 남긴다."""
        for start, end in segments:
            x0, y0 = start
            dx, dy = end[0] - x0, end[1] - y0
            spans = []
            for x, y in self.floor:
                tile = (x - .5, y - .5, x + .5, y + .5)
                near = box_hit(start, (dx, dy), *tile)
                far = box_hit(end, (-dx, -dy), *tile)
                if near is not None and far is not None and near < 1 - far:
                    spans.append((near, 1 - far))
            merged = []
            for near, far in sorted(spans):
                if merged and near <= merged[-1][1] + 1e-8:
                    merged[-1][1] = max(far, merged[-1][1])
                else:
                    merged.append([near, far])
            for near, far in merged:
                yield ((x0 + dx * near, y0 + dy * near), (x0 + dx * far, y0 + dy * far))


def room_number(pos):
    x, y = pos
    if pos in THRESHOLDS:
        return THRESHOLDS[pos][0]
    if y < 5:
        return 0 if x < 6 else 1
    return 3 if x < 6 else 2


@lru_cache(maxsize=4)
def sections(width, height, walls):
    floor = {(x, y) for y in range(height) for x in range(width)} - walls
    owners = {pos: room_number(pos) for pos in floor}
    zones = []
    for number, name in enumerate(SECTION_NAMES):
        cells = {pos for pos, owner in owners.items() if owner == number}
        cells.update(pos for pos, rooms in THRESHOLDS.items() if pos in floor and number in rooms)
        perimeter = {pos for pos in walls
                     if any(abs(pos[0] - x) + abs(pos[1] - y) <= 2 for x, y in cells)}
        zones.append(PalaceSection(name, frozenset(cells), frozenset(perimeter), (width, height)))
    return {pos: zones[owner] for pos, owner in owners.items()}


def palace_section(level, cell):
    if level.id == "stage_08" and level.paint_gates:
        return sections(level.width, level.height, level.walls).get(cell)
