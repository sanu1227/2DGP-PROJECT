"""문의 실제 개방 방식에 맞는 문틀과 문짝."""

from dataclasses import dataclass
from math import cos, pi, sin

from game.levels import DIRECTIONS


@dataclass(frozen=True)
class GateArt:
    label: str
    frame: str
    panel: str
    panel_span: float
    panel_depth: float
    body: tuple[int, int, int]
    trim: tuple[int, int, int]
    stone_style: str

    @property
    def stone_sprites(self):
        prefix = f"stone_{self.stone_style}"
        return f"{prefix}_panel", f"{prefix}_rails"


@dataclass(frozen=True)
class GateLeaf:
    # 문턱을 따라 -1~1, 문 안팎 방향으로는 문 너비에 비례한 거리.
    left: tuple[float, float]
    right: tuple[float, float]
    bottom: float = 0
    top: float = 1
    columns: tuple[float, float] = (0, 1)
    rows: tuple[float, float] = (0, 1)
    alpha: int = 255


PRESSURE_GATE = GateArt("발판문", "depth_gate_open", "depth_gate_panel",
                        .61, 1.24, (69, 63, 57), (154, 128, 93), "pressure")
LIGHT_GATE = GateArt("광선문", "depth_light_gate_open", "depth_light_gate_panel",
                     .66, 1.35, (50, 83, 89), (102, 181, 169), "light")
WIRE_GATE = GateArt("배선문", "depth_wire_gate_open", "depth_wire_gate_panel",
                    .63, 1.26, (69, 54, 44), (203, 130, 68), "wire")
WORKER_GATE = GateArt("인부문", "depth_worker_gate_open", "depth_worker_gate_panel",
                      .64, 1.26, (59, 48, 56), (166, 145, 118), "worker")


def stone_gate_leaves(design, opening):
    """문턱 안에 실제로 남은 문짝의 위치와 텍스처 범위."""
    if design is WORKER_GATE:
        # 완전히 열린 문짝도 탑뷰에서 모서리가 보이도록 경첩의 정지각을 둔다.
        angle = 5 * pi / 12 * opening
        inward = sin(angle)
        offset = 1 - cos(angle)
        return (GateLeaf((-1, 0), (-offset, inward), columns=(0, .5)),
                GateLeaf((offset, inward), (1, 0), columns=(.5, 1)))
    if opening >= 1:
        return ()
    if design is WIRE_GATE:
        hidden = opening / 2
        return (GateLeaf((-1, 0), (-opening, 0), columns=(hidden, .5)),
                GateLeaf((opening, 0), (1, 0), columns=(.5, 1 - hidden)))
    if design is LIGHT_GATE:
        inset = opening / 2
        return (GateLeaf((-1, 0), (1, 0), inset, 1 - inset,
                         rows=(inset, 1 - inset), alpha=round(255 * (1 - opening))),)
    return (GateLeaf((-1, 0), (1, 0), bottom=opening, rows=(opening, 1)),)


def uses_stone_gateways(level):
    return level.id.startswith("stage_") and bool(level.paint_plates)


def gate_art(level, pos):
    control = level.gates[pos]
    if control is None:
        return WIRE_GATE
    if control in level.receivers:
        return LIGHT_GATE
    if control in level.echo_links or control in level.jobs:
        return WORKER_GATE
    return PRESSURE_GATE


def gate_axis(level, pos):
    """문이 가로지르는 격자 축."""
    if direction := level.hinged_gates.get(pos):
        dx, dy = DIRECTIONS[direction]
        return abs(dy), abs(dx)
    x, y = pos
    across_x = sum(cell in level.walls for cell in ((x - 1, y), (x + 1, y)))
    across_y = sum(cell in level.walls for cell in ((x, y - 1), (x, y + 1)))
    return (1, 0) if across_x > across_y else (0, 1)


def gate_jambs(level, pos, axis):
    """받침을 맞닿은 석벽에만 조금 겹치고, 통로 쪽은 문 칸 안에 둔다."""
    x, y = pos
    dx, dy = axis
    left = .58 if (x - dx, y - dy) in level.walls else .47
    right = .58 if (x + dx, y + dy) in level.walls else .47
    return ((-left, -.28), (.28, right))
