"""게임판의 좌표 변환과 출구 경로 탐색."""

from collections import deque
from dataclasses import dataclass
from functools import cached_property, lru_cache
from math import floor

from game.levels import Pos
from game.layout import WIDTH, BOARD_BOTTOM, BOARD_TOP, ACTION_BADGE_BOTTOM_MAX, TUTORIAL_PANEL
from game.levels import neighbors
from game.model import Game


@dataclass(frozen=True)
class IsoBoard:
    width: int
    height: int

    @property
    def half_width(self) -> int:
        # 작은 방은 더 크게 표시하되 2:1 시점과 높은 뒤쪽 벽의 여백을 유지한다.
        return min(int((WIDTH - 80) / (self.width + self.height)),
                   int((BOARD_TOP - BOARD_BOTTOM) / ((self.width + self.height) / 2 + 2.2)))

    @property
    def half_height(self) -> float:
        return self.half_width / 2

    @property
    def origin(self) -> tuple[float, float]:
        # 6×6 입문방은 한 칸 오른쪽에 두어 왼쪽 튜토리얼 패널과 벽을 분리한다.
        tutorial_offset = self.half_width if (self.width, self.height) == (6, 6) else 0
        return (WIDTH / 2 + tutorial_offset - (self.width - self.height) * self.half_width / 2,
                (BOARD_BOTTOM + BOARD_TOP) / 2 + (self.width + self.height - 2) * self.half_height / 2
                - 116 * self.half_width / 112)

    def screen(self, pos: tuple[float, float]) -> tuple[float, float]:
        x, y = pos
        ox, oy = self.origin
        return ox + (x - y) * self.half_width, oy - (x + y) * self.half_height

    def pick(self, sx: float, sy: float) -> Pos | None:
        """마름모 바닥의 칸을 선택한다. 칸 경계는 +0.5 후 내림으로 통일한다."""
        ox, oy = self.origin
        u = (sx - ox) / self.half_width
        v = (oy - sy) / self.half_height
        x, y = floor((u + v) / 2 + 0.5), floor((v - u) / 2 + 0.5)
        if 0 <= x < self.width and 0 <= y < self.height:
            return x, y
        return None


@dataclass(frozen=True)
class TopDownBoard:
    """화면 위에서부터 읽는 정사각 격자. 중심 좌표와 클릭이 같은 경계를 쓴다."""

    width: int
    height: int
    tutorial: bool = False
    floor_bounds: tuple[int, int, int, int] | None = None
    viewport: tuple[int, int, int, int] | None = None
    camera_pose: tuple[float, float, float] | None = None

    @classmethod
    @lru_cache(maxsize=32)
    def fit(cls, width, height, walls, tutorial=False):
        floors = [(x, y) for y in range(height) for x in range(width) if (x, y) not in walls]
        xs, ys = zip(*floors)
        return cls(width, height, tutorial, (min(xs), min(ys), max(xs), max(ys)))

    @cached_property
    def bounds(self):
        return self.floor_bounds or (0, 0, self.width - 1, self.height - 1)

    @cached_property
    def left_margin(self):
        return TUTORIAL_PANEL[2] + 24 if self.tutorial else 40

    @cached_property
    def cell_span(self):
        # 바깥 암석 대신 실제 바닥과 바닥 양쪽 벽면을 화면에 맞춘다.
        left, top, right, bottom = self.bounds
        return right - left + 1 + 1.2, bottom - top + 1 + 1.2

    @cached_property
    def cell_size(self) -> float:
        if self.camera_pose is not None:
            return self.camera_pose[2]
        if self.viewport is not None:
            left, bottom, right, top = self.viewport
            return min((right - left) // self.width, (top - bottom) // self.height)
        columns, rows = self.cell_span
        return int(min(144, (WIDTH - 40 - self.left_margin) / columns,
                       (BOARD_TOP - BOARD_BOTTOM - 32) / rows))

    @property
    def half_width(self) -> float:
        return self.cell_size / 2

    @property
    def half_height(self) -> float:
        return self.cell_size / 2

    @cached_property
    def origin(self) -> tuple[float, float]:
        if self.camera_pose is not None:
            return self.camera_pose[:2]
        size = self.cell_size
        if self.viewport is not None:
            left, bottom, right, top = self.viewport
            return ((left + right - (self.width - 1) * size) / 2,
                    (bottom + top + (self.height - 1) * size) / 2)
        left, top, right, bottom = self.bounds
        center_x = max(WIDTH / 2 + (80 if self.tutorial else 0),
                       self.left_margin + self.cell_span[0] * size / 2)
        # 맨 위 칸에서도 캐릭터 머리 위에 남은 행동 배지를 띄울 공간을 둔다.
        head_offset = ((bottom - top) / 2 + .4) * size
        center_y = min((BOARD_BOTTOM + BOARD_TOP) / 2, ACTION_BADGE_BOTTOM_MAX - 12 - head_offset)
        return center_x - (left + right) * size / 2, center_y + (top + bottom) * size / 2

    def screen(self, pos: tuple[float, float]) -> tuple[float, float]:
        x, y = self.origin
        return x + pos[0] * self.cell_size, y - pos[1] * self.cell_size

    def pick(self, sx: float, sy: float) -> Pos | None:
        ox, oy = self.origin
        x = floor((sx - ox) / self.cell_size + .5)
        y = floor((oy - sy) / self.cell_size + .5)
        return (x, y) if 0 <= x < self.width and 0 <= y < self.height else None


def find_path(game: Game, target: Pos | None) -> list[Pos] | None:
    """현재 진입 가능한 최단 경로를 돌려준다. 시작칸은 결과에서 제외한다."""
    start = game.state.player
    if game.failed or target is None:
        return None
    if start == target:
        return []
    if game.state.cleared or not game.walkable(target):
        return None
    # 닫힘 대기 문 위에서는 시작칸으로 다시 들어올 수 없어도 나갈 수 있다.
    previous: dict[Pos, Pos | None] = {start: None}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in neighbors(current):
            if neighbor in previous or not game.walkable(neighbor):
                continue
            previous[neighbor] = current
            if neighbor == target:
                path = [neighbor]
                while previous[path[-1]] != start:
                    path.append(previous[path[-1]])
                path.reverse()
                return path
            queue.append(neighbor)
    return None
