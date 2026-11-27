"""문의 실제 개방 방식에 맞는 문틀과 문짝."""

from dataclasses import dataclass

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


PRESSURE_GATE = GateArt("발판문", "depth_gate_open", "depth_gate_panel",
                        .61, 1.24, (69, 63, 57), (154, 128, 93), "pressure")
LIGHT_GATE = GateArt("광선문", "depth_light_gate_open", "depth_light_gate_panel",
                     .66, 1.35, (50, 83, 89), (102, 181, 169), "light")
WIRE_GATE = GateArt("배선문", "depth_wire_gate_open", "depth_wire_gate_panel",
                    .63, 1.26, (69, 54, 44), (203, 130, 68), "wire")
WORKER_GATE = GateArt("인부문", "depth_worker_gate_open", "depth_worker_gate_panel",
                      .64, 1.26, (59, 48, 56), (166, 145, 118), "worker")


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
