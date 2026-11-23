"""왕좌실의 교차 가능한 문턱과 구역별 탑다운 화면 범위."""

from dataclasses import dataclass
from functools import cached_property, lru_cache

from game.levels import Pos, neighbors
from game.navigation import TopDownBoard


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


@dataclass(frozen=True)
class PalaceSection:
    name: str
    floor: frozenset[Pos]
    devices: frozenset[Pos]

    @cached_property
    def board(self):
        xs, ys = zip(*self.floor)
        return TopDownBoard(len(SECTION_MAP[0]), len(SECTION_MAP),
                            floor_bounds=(min(xs), min(ys), max(xs), max(ys)))

    @cached_property
    def walls(self):
        return frozenset(pos for cell in self.devices for pos in neighbors(cell)
                         if pos not in sections())

    @cached_property
    def hidden_floor(self):
        return frozenset(sections()) - self.floor

    @cached_property
    def openings(self):
        return tuple((cell, (x - cell[0], y - cell[1])) for cell in sorted(self.floor)
                     for x, y in neighbors(cell) if (x, y) in self.hidden_floor)


@lru_cache(maxsize=1)
def sections():
    owners = {(x, y): int(mark) for y, row in enumerate(SECTION_MAP)
              for x, mark in enumerate(row) if mark != "#"}
    doors = {(3, 4), (6, 6), (8, 6), (6, 1), (8, 2), (10, 3)}
    zones = []
    for number, name in enumerate(SECTION_NAMES):
        inside = {pos for pos, owner in owners.items() if owner == number}
        thresholds = {pos for cell in inside for pos in neighbors(cell)
                      if pos in owners and pos not in inside}
        # 둘째 인부는 배선문 바로 밖에서 출발해도 기록실에서 함께 보인다.
        alcove = {(7, 2)} if number == 4 else set()
        zones.append(PalaceSection(name, frozenset(inside | thresholds | alcove),
                                   frozenset(inside | (thresholds & doors) | alcove)))
    return {pos: zones[owner] for pos, owner in owners.items()}


def palace_section(level, cell):
    if level.id == "stage_08" and level.paint_gates:
        return sections().get(cell)
