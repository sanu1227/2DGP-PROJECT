"""왕좌실의 교차 가능한 문턱과 구역별 탑다운 화면 범위."""

from dataclasses import dataclass
from functools import cached_property, lru_cache

from game.levels import Pos, neighbors
from game.navigation import TopDownBoard
from game.optics import box_hit


# 지도 좌표와 같은 눈금이다. 문턱의 숫자는 그 칸에 섰을 때 보일 구역이다.
SECTION_MAP = (
    "#############",
    "#11111122#55#",
    "#11111#22#55#",
    "#1111###4445#",
    "###01###444##",
    "#0000#####4##",
    "#000000006###",
    "##3#3###6666#",
    "#333333#6666#",
    "#333333######",
    "#############",
)
SECTION_NAMES = (
    "중앙 광로", "첫 기록실", "상층 배선 통로", "하층 정비실",
    "둘째 기록실", "상층 부품 창고", "하층 보급·복귀실",
)
PALACE_WALLS = frozenset((x, y) for y, row in enumerate(SECTION_MAP)
                         for x, mark in enumerate(row) if mark == "#")
PASSAGE_WALL_DEPTH = .27


@dataclass(frozen=True)
class PalaceSection:
    name: str
    floor: frozenset[Pos]
    devices: frozenset[Pos]
    passages: tuple[tuple[Pos, Pos], ...]

    @cached_property
    def board(self):
        xs, ys = zip(*self.floor)
        return TopDownBoard(len(SECTION_MAP[0]), len(SECTION_MAP),
                            floor_bounds=(min(xs), min(ys), max(xs), max(ys)))

    @cached_property
    def walls(self):
        nearby = {(x, y) for x, y in PALACE_WALLS
                  if any(abs(x - fx) + abs(y - fy) <= 2 for fx, fy in self.floor)}
        # 양쪽 석벽이 만나는 바깥 모서리의 틈에도 같은 벽을 이어 그린다.
        corners = {(x + dx, y + dy) for x, y in self.floor for dx in (-1, 1) for dy in (-1, 1)
                   if (x + dx, y) in nearby and (x, y + dy) in nearby
                   and (x + dx, y + dy) not in self.floor}
        return frozenset(nearby | corners)

    @cached_property
    def entrances(self):
        return frozenset(end for _, end in self.passages if end not in self.devices)

    def opening_directions(self, solid_devices):
        return {end: (end[0] - start[0], end[1] - start[1]) for start, end in self.passages
                if end in self.entrances and start not in solid_devices}

    def beam_segments(self, segments, openings=None):
        """광선을 보이는 통로의 가장자리에서 끊는다."""
        openings = openings or {}
        for start, end in segments:
            x0, y0 = start
            dx, dy = end[0] - x0, end[1] - y0
            spans = []
            for x, y in self.floor:
                tx, ty = openings.get((x, y), (0, 0))
                depth = PASSAGE_WALL_DEPTH
                tile = (x - .5 + max(0, -tx) * depth, y - .5 + max(0, -ty) * depth,
                        x + .5 - max(0, tx) * depth, y + .5 - max(0, ty) * depth)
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


@lru_cache(maxsize=1)
def sections():
    owners = {(x, y): int(mark) for y, row in enumerate(SECTION_MAP)
              for x, mark in enumerate(row) if mark != "#"}
    doors = {(3, 4), (6, 6), (8, 6), (6, 1), (8, 2), (10, 3)}
    zones = []
    for number, name in enumerate(SECTION_NAMES):
        inside = {pos for pos, owner in owners.items() if owner == number}
        passages = tuple((cell, pos) for cell in sorted(inside) for pos in neighbors(cell)
                         if pos in owners and pos not in inside)
        thresholds = {pos for _, pos in passages}
        # 둘째 인부는 배선문 바로 밖에서 출발해도 기록실에서 함께 보인다.
        alcove = {(7, 2)} if number == 4 else set()
        zones.append(PalaceSection(name, frozenset(inside | thresholds | alcove),
                                   frozenset(inside | (thresholds & doors) | alcove), passages))
    return {pos: zones[owner] for pos, owner in owners.items()}


def palace_section(level, cell):
    if level.id == "stage_08" and level.paint_gates:
        return sections().get(cell)
