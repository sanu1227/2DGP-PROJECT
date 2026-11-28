"""석벽과 문턱에 맞춘 본편 후반 방의 탑다운 시야."""

from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from math import dist

from game.levels import Pos, neighbors
from game.navigation import TopDownBoard
from game.optics import box_hit
from game.worker_animation import smooth


CAMERA_SECONDS = .46
REVEAL_SECONDS = .37


# 각 구역의 기준 바닥과 구역 사이에서 양쪽에 보이는 문턱.
SECTION_LAYOUTS = {
    "stage_04": (
        (((1, 1), "감방 입구"), ((6, 2), "뼈 보관실"), ((3, 6), "복구 작업장"),
         ((6, 6), "안쪽 감방"), ((10, 5), "무기고")),
        ((4, 3), (3, 4), (5, 5), (8, 5)),
    ),
    "stage_05": (
        (((6, 4), "거울 작업장"), ((9, 2), "투입구 창고"), ((1, 1), "복귀 광로실"),
         ((3, 7), "하층 배선실"), ((7, 7), "병사 조립실")),
        ((7, 4), (5, 4), (3, 6), (6, 7)),
    ),
    "stage_06": (
        (((1, 3), "조작실과 중앙 광로"), ((5, 4), "중앙 광로"), ((8, 2), "북쪽 재료실"),
         ((9, 7), "남쪽 함정실"), ((2, 10), "복귀 회랑")),
        ((4, 6), (7, 2), (8, 7), (2, 8)),
    ),
    "stage_07": (
        (((2, 1), "첫 기록실"), ((4, 4), "인부 작업장"),
         ((2, 8), "병사 창고"), ((10, 7), "금고 수리실")),
        ((4, 3), (3, 6), (8, 5)),
    ),
    "stage_08": (
        (((2, 3), "광로 전실"), ((8, 2), "인부 기록실"),
         ((9, 7), "왕좌 수리실"), ((3, 7), "복귀 회랑")),
        ((6, 3), (7, 5), (6, 7)),
    ),
}


@dataclass(frozen=True)
class RoomSection:
    name: str
    floor: frozenset[Pos]
    walls: frozenset[Pos]
    size: tuple[int, int]
    frame: tuple[int, int]
    doorways: tuple[tuple[Pos, Pos], ...]

    @cached_property
    def terrain(self):
        """석벽 뒤 어둠까지 채워 조명이 닿는 곳에 빈 칸이 드러나지 않게 한다."""
        width, height = self.size
        return frozenset((x, y) for fx, fy in self.floor
                         for y in range(max(0, fy - 2), min(height, fy + 3))
                         for x in range(max(0, fx - 2), min(width, fx + 3)))

    @cached_property
    def doorway_masonry(self):
        """문틀 양옆 석벽의 단면을 어둠 안쪽까지 이어 그릴 좌표."""
        return frozenset((bx + wx - sx, by + wy - sy)
                         for (sx, sy), (bx, by) in self.doorways
                         for wx, wy in neighbors((sx, sy)) if (wx, wy) in self.walls)

    @cached_property
    def painted_floor(self):
        return self.floor | {beyond for _, beyond in self.doorways}

    @cached_property
    def board(self):
        xs, ys = zip(*self.floor)
        left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
        columns = max(self.frame[0], right - left + 1)
        rows = max(self.frame[1], bottom - top + 1)
        left = (left + right - columns + 1) // 2
        top = (top + bottom - rows + 1) // 2
        return TopDownBoard(*self.size, floor_bounds=(
            left, top, left + columns - 1, top + rows - 1))

    def beam_segments(self, segments):
        """광선에서 현재 석실과 그늘진 문턱 뒤를 지나는 부분만 남긴다."""
        for start, end in segments:
            x0, y0 = start
            dx, dy = end[0] - x0, end[1] - y0
            spans = []
            for x, y in self.painted_floor:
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


@lru_cache(maxsize=4)
def sections(stage, width, height, walls, gates):
    rooms, thresholds = SECTION_LAYOUTS[stage]
    thresholds = tuple(cell for cell in thresholds if cell in gates)
    floor = {(x, y) for y in range(height) for x in range(width)} - walls
    unassigned = floor.difference(thresholds)
    cells_by_room = []
    owners = {}
    for anchor, name in rooms:
        if anchor not in unassigned:
            continue
        number = len(cells_by_room)
        cells = set()
        cells_by_room.append((name, cells))
        pending = [anchor]
        while pending:
            cell = pending.pop()
            if cell in unassigned:
                unassigned.remove(cell)
                owners[cell] = number
                cells.add(cell)
                pending.extend(neighbors(cell))

    # 공용 문턱은 진행 순서상 앞쪽 구역에 속한다.
    shared = {sill: {owners[cell] for cell in neighbors(sill) if cell in owners} for sill in thresholds}
    for sill, numbers in shared.items():
        owners[sill] = min(numbers)
        for number in numbers:
            cells_by_room[number][1].add(sill)

    bounds = []
    for _, cells in cells_by_room:
        xs, ys = zip(*cells)
        bounds.append((max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    frame = tuple(map(max, zip(*bounds)))
    zones = []
    for name, cells in cells_by_room:
        hidden = floor - cells
        perimeter = {pos for pos in walls
                     if any(abs(pos[0] - x) + abs(pos[1] - y) <= 2 for x, y in cells)}
        doorways = tuple((sill, beyond) for sill in thresholds if sill in cells
                         for beyond in neighbors(sill) if beyond in hidden)
        zones.append(RoomSection(name, frozenset(cells), frozenset(perimeter), (width, height), frame, doorways))
    return {pos: zones[owner] for pos, owner in owners.items()}


def room_section(level, cell):
    if level.id in SECTION_LAYOUTS and level.paint_gates:
        return sections(level.id, level.width, level.height, level.walls, frozenset(level.gates)).get(cell)


@lru_cache(maxsize=64)
def _merge_sections(rooms: frozenset[RoomSection]) -> RoomSection:
    first = next(iter(rooms))
    if len(rooms) == 1:
        return first
    floor = frozenset(cell for room in rooms for cell in room.floor)
    walls = frozenset(cell for room in rooms for cell in room.walls)
    doorways = {(sill, beyond) for room in rooms for sill, beyond in room.doorways if beyond not in floor}
    return RoomSection("", floor, walls, first.size, first.frame, tuple(sorted(doorways)))


def explored_room(game) -> RoomSection | None:
    """탐험한 구역을 같은 격자로 묶고 아직 탐험하지 않은 문턱에만 그늘을 남긴다."""
    level = game.level
    current = room_section(level, game.state.player)
    if current is None:
        return None
    by_cell = sections(level.id, level.width, level.height, level.walls, frozenset(level.gates))
    rooms = {by_cell[cell] for cell in game.visited_cells if cell in by_cell}
    rooms.add(current)
    return _merge_sections(frozenset(rooms))


class RoomCamera:
    """탐험 범위가 커질 때 현재 화면 좌표에서 새 구도로 이동한다."""

    def __init__(self):
        self.game = None
        self.section = None
        self.board = None
        self.start = None
        self.began = 0.0
        self.duration = CAMERA_SECONDS
        self.reveals = []

    def _projection(self, now):
        target = self.section.board
        if self.start is None:
            return target
        t = smooth((now - self.began) / self.duration)
        if t == 1:
            self.start = None
            return target
        start_pose = (*self.start.origin, self.start.cell_size)
        target_pose = (*target.origin, target.cell_size)
        pose = tuple(start + (end - start) * t for start, end in zip(start_pose, target_pose))
        return replace(target, camera_pose=pose)

    def update(self, game, section, now, *, footfall=None):
        if game is not self.game or self.section is None or not self.section.floor <= section.floor:
            self.game = game
            self.start = None
            self.reveals.clear()
        elif self.section.floor < section.floor:
            self.start = self._projection(now)
            self.began = now
            self.duration = CAMERA_SECONDS
            cell = game.state.player
            displacement = dist(self.start.screen(cell), section.board.screen(cell))
            if footfall is not None and displacement > self.start.cell_size * 1.5:
                # 큰 구도 변경은 문턱을 딛는 순간부터 안개와 함께 시작한다.
                self.began = max(now, footfall)
                self.duration = min(.76, max(CAMERA_SECONDS, displacement / 400))
            self.reveals.append((self.section, section, self.began))
        self.section = section
        self.board = self._projection(now)
        self.reveals = [entry for entry in self.reveals if now - entry[2] < REVEAL_SECONDS]
        return self.board, tuple((before, after, 1 - smooth((now - began) / REVEAL_SECONDS))
                                 for before, after, began in self.reveals)
