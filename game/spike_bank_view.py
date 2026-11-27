"""가시 발판의 복귀 고리, 연결쇠, 방향 손잡이, 캠 수리."""

from dataclasses import dataclass, field
from math import cos, hypot, sin

import pico2d.pico2d as p

from game.inspection_view import GOLD, TEAL, polygon
from game.levels import Pos
from game.spike_repair_view import (
    BRONZE, RELEASE_THRESHOLD, ROWS, TEST_LIFT, TEST_SECONDS, SpikeRepairView,
    block, draw_drag_guide, draw_spike_front, draw_spike_repair_view, draw_spike_scene, draw_tray,
    draw_work_hand, plate_contact, plate_hit, project, test_plate_stroke,
)
from game.trap_work_view import draw_work_frame
from game.worker_animation import smooth


RING, LINK, DIRECTION, CAM = "ring", "link", "direction", "cam"
CAM_WINDOW = (.44, .62)
RELEASE_SECONDS = .24
LINK_HOME = (1.08, 1.08, .24)


@dataclass(frozen=True)
class BankLayout:
    controls: tuple[str, str, str]
    faults: tuple[int, ...]
    interlock: tuple[int, int] | None = None


BANK_LAYOUTS = {
    "stage_02": (BankLayout((RING, RING, RING), (2,)),),
    "stage_03": (BankLayout((LINK, LINK, LINK), (0,)), BankLayout((DIRECTION, DIRECTION, DIRECTION), (1,))),
    "stage_04": (BankLayout((RING, RING, RING), (0, 2), interlock=(0, 2)),),
    "stage_06": (BankLayout((CAM, CAM, CAM), (1,)),),
    "stage_07": (BankLayout((LINK, RING, LINK), (0, 1)),),
    "stage_08": (BankLayout((CAM, DIRECTION, RING), (0, 1, 2), interlock=(0, 2)),),
}
STONE_BANKS = {"stage_05": (2, 1)}


def open_spike_repair(level, target):
    if layouts := BANK_LAYOUTS.get(level.id):
        index = sorted(level.traps).index(target)
        return SpikeBankView(target, layouts[index % len(layouts)])
    if level.id in STONE_BANKS:
        jam, support = STONE_BANKS[level.id]
        return SpikeRepairView(target, jammed_row=jam, support_row=support)
    return SpikeRepairView(target)


def control_position(kind, row, progress=0.):
    z = ROWS[row]
    if kind == RING:
        return .70, z, .44 - .30 * progress
    if kind == DIRECTION:
        return .67 + .32 * progress, z, .38
    if kind == CAM:
        return .73 + .29 * progress, z, .275
    return .66, z, .22


def control_contact(kind, row, progress=0.):
    return project(*control_position(kind, row, progress))


def control_track(kind, row):
    return control_contact(kind, row), control_contact(kind, row, 1.)


def near_point(point, center, width=32, height=22):
    return point is not None and abs(point[0] - center[0]) <= width and abs(point[1] - center[1]) <= height


@dataclass
class SpikeBankView:
    target: Pos
    layout: BankLayout
    pointer: tuple[float, float] | None = None
    completed_at: float | None = None
    test_at: float | None = None
    diagnosed: bool = False
    fixed: set[int] = field(default_factory=set)
    held_row: int | None = None
    link_held: bool = False
    grabbed_at: float = 0.
    grab_point: tuple[float, float] = (0., 0.)
    released: tuple[int, float, float] | None = None
    notice: str = ""

    @property
    def repaired(self):
        return len(self.fixed) == len(self.layout.faults)

    def needs_link(self):
        return any(row not in self.fixed and self.layout.controls[row] == LINK for row in self.layout.faults)

    def row_at(self, *, link=False):
        return next((row for row, kind in enumerate(self.layout.controls)
                     if (kind == LINK) == link and near_point(self.pointer, control_contact(kind, row))), None)

    def blocked(self, row):
        return (self.layout.interlock is not None and self.layout.interlock[0] == row
                and self.layout.interlock[1] not in self.fixed)

    def press(self, point, now):
        self.pointer = point
        if self.test_at is not None or self.held_row is not None or self.link_held or self.completed_at is not None:
            return None
        if plate_hit(point):
            self.test_at, self.notice = now, ""
            return "plate"
        if not self.diagnosed or self.repaired:
            return None
        if self.needs_link() and near_point(point, project(*LINK_HOME), 38, 29):
            self.link_held, self.grabbed_at, self.notice = True, now, ""
            return "handle"
        row = self.row_at()
        if row is None or row in self.fixed:
            return None
        self.held_row, self.grab_point, self.grabbed_at = row, point, now
        self.released, self.notice = None, ""
        return "handle"

    def drag_progress(self):
        row = self.held_row
        start, end = control_track(self.layout.controls[row], row)
        dx, dy = end[0] - start[0], end[1] - start[1]
        x, y = self.pointer
        px, py = self.grab_point
        progress = max(0., min(1., ((x - px) * dx + (y - py) * dy) / (dx * dx + dy * dy)))
        return min(.23, progress) if row not in self.layout.faults or self.blocked(row) else progress

    def in_position(self, row, progress):
        if self.layout.controls[row] == CAM:
            return CAM_WINDOW[0] <= progress <= CAM_WINDOW[1]
        return progress >= RELEASE_THRESHOLD

    def release(self, point, now):
        self.pointer = point
        if self.link_held:
            self.link_held = False
            row = self.row_at(link=True)
            if row in self.layout.faults and row not in self.fixed:
                self.fixed.add(row)
                self.notice = "연결쇠가 맞물렸어요."
                return True
            self.notice = "연결쇠가 물리지 않아요. 발판을 눌러 움직이지 않는 줄을 확인하세요."
            return False
        if self.held_row is None:
            return None
        row, progress = self.held_row, self.drag_progress()
        self.held_row = None
        self.released = row, progress, now
        if self.blocked(row):
            self.notice = "연동 막대에 걸렸어요. 막대 반대쪽 고리부터 당기세요."
        elif row not in self.layout.faults:
            self.notice = "이 줄은 이미 움직여요. 시험 발판으로 다른 줄을 확인하세요."
        elif self.in_position(row, progress):
            self.fixed.add(row)
            self.notice = {RING: "복귀 고리가 풀렸어요.", DIRECTION: "방향 손잡이가 맞물렸어요.",
                           CAM: "캠 표시가 맞았어요."}[self.layout.controls[row]]
            return True
        elif self.layout.controls[row] == CAM:
            self.notice = "캠 바늘을 흰 눈금에 맞추고 놓으세요."
        return False

    def control_progress(self, row, now):
        if row == self.held_row:
            return self.drag_progress()
        if row in self.fixed and self.layout.controls[row] == CAM:
            return sum(CAM_WINDOW) * .5
        if row in self.fixed and self.layout.controls[row] == DIRECTION:
            return 1.
        if self.released is not None and self.released[0] == row:
            _, progress, released_at = self.released
            return progress * (1. - smooth((now - released_at) / RELEASE_SECONDS))
        return 0.

    def row_lift(self, row, now):
        stroke = test_plate_stroke(self.test_at, now)
        kind = self.layout.controls[row]
        if row in self.fixed or row not in self.layout.faults:
            if (kind == RING and row in self.fixed and self.released is not None
                    and self.released[0] == row and self.test_at is None):
                return self.control_progress(row, now) * TEST_LIFT
            return stroke * TEST_LIFT
        if kind == RING:
            reached_top = self.diagnosed or (self.test_at is not None and now - self.test_at >= .33)
            return TEST_LIFT if reached_top else stroke * TEST_LIFT
        if kind == DIRECTION:
            return stroke * -.09
        return stroke * (.075 if kind == CAM else .0)

    def advance(self, now):
        if self.test_at is None or now - self.test_at < TEST_SECONDS:
            return False
        self.test_at, self.diagnosed = None, True
        return self.repaired and self.completed_at is None


def draw_link_piece(point, color):
    x, y = point
    polygon(((x - 29, y + 7), (x + 27, y + 7), (x + 27, y - 9), (x - 29, y - 9)), (66, 56, 45))
    polygon(((x - 29, y + 7), (x - 21, y + 13), (x + 31, y + 13), (x + 27, y + 7)), color)
    for offset in (-22, 20):
        p.draw_circle(x + offset, y + 2, 5, *color, filled=True)


def draw_bank_control(session, row, now, focused):
    kind = session.layout.controls[row]
    progress = session.control_progress(row, now)
    x, z, height = control_position(kind, row, progress)
    color = GOLD if focused else (180, 132, 82)
    if kind == RING:
        block((.66, z - .033, .85, z + .033), .230, .278, BRONZE)
        cx, cy = project(x, z, height)
        radius = 20 if row == 0 else 18
        anchor = project(.78, z, .293)
        p.draw_line(*anchor, cx, cy - radius + 2, 165, 115, 68)
        p.draw_circle(cx, cy, radius + 2, 61, 48, 36, filled=True)
        p.draw_circle(cx, cy, radius, *color, filled=True)
        p.draw_circle(cx, cy, radius - 6, 46, 44, 39, filled=True)
    elif kind == DIRECTION:
        block((.58, z - .06, 1.04, z + .06), .24, .293, (84, 79, 66))
        block((x - .062, z - .084, x + .062, z + .084), .292, height, color)
        p.draw_line(*project(.58, z, .297), *project(1.03, z, .297), 172, 139, 91)
    elif kind == CAM:
        block((.59, z - .056, 1.06, z + .056), .16, .227, (85, 75, 61))
        block((x - .055, z - .048, x + .055, z + .048), .226, height, color)
        block((.46, z - .029, .50, z + .029), .157, .56, BRONZE)
        cx, cy = project(.48, z, .55)
        p.draw_circle(cx, cy, 28, 64, 52, 41, filled=True)
        p.draw_circle(cx, cy, 24, *color, filled=True)
        p.draw_circle(cx, cy, 19, 83, 66, 49, filled=True)
        p.draw_line(cx, cy + 17, cx, cy + 31, 233, 227, 207)
        angle = (progress - sum(CAM_WINDOW) * .5) * 2.5
        needle = (cx + sin(angle) * 18, cy + cos(angle) * 18)
        p.draw_line(cx, cy, *needle, *(TEAL if session.in_position(row, progress) else GOLD))
        p.draw_circle(cx, cy, 4, *color, filled=True)
    else:
        block((x - .12, z - .089, x + .12, z + .089), .065, .174, (82, 74, 61))
        for offset in (-.094, .094):
            block((x + offset - .026, z - .084, x + offset + .026, z + .084), .170, height, color)
        if row in session.fixed:
            draw_link_piece(control_contact(kind, row), TEAL)


def draw_interlock(session):
    if not session.diagnosed or session.layout.interlock is None:
        return
    lower, upper = session.layout.interlock
    near, far = sorted((ROWS[lower], ROWS[upper]))
    color = BRONZE if session.blocked(lower) else (102, 143, 129)
    block((.88, near, .927, far), .265, .31, color)
    for row in (lower, upper):
        z = ROWS[row]
        block((.69, z - .027, .921, z + .027), .255, .296, color)


def bank_hint(session, now):
    if session.completed_at is not None:
        return "세 줄이 함께 움직여요. 가동 장치에서 함정을 작동시키세요."
    if session.test_at is not None:
        return "가시가 올라오는 높이와 발판을 놓은 뒤 움직임을 확인하세요."
    if session.repaired:
        return "시험 발판을 다시 눌러 세 줄이 함께 오르내리는지 확인하세요."
    if session.link_held:
        return "연결쇠를 움직이지 않은 줄의 홈으로 옮겨 놓으세요."
    if session.held_row is not None:
        row = session.held_row
        if session.in_position(row, session.control_progress(row, now)):
            return "제자리에 맞았어요. 마우스를 놓으세요."
        return {RING: "올라간 채 멈춘 줄의 고리를 아래로 당기세요.",
                DIRECTION: "거꾸로 내려간 줄의 방향 손잡이를 오른쪽으로 미세요.",
                CAM: "오른쪽으로 드래그해 캠 바늘이 흰 눈금에 맞을 때 놓으세요."}[session.layout.controls[row]]
    if session.notice:
        return session.notice
    if not session.diagnosed:
        return "시험 발판을 클릭해 가시판의 움직임을 확인하세요."
    if session.layout.interlock is not None and session.blocked(session.layout.interlock[0]):
        return "연동 막대에 묶인 줄은 뒤쪽 복귀 고리부터 풀어 보세요."
    if session.needs_link():
        return "앞쪽 연결쇠를 집어 움직이지 않은 줄의 홈에 끼우세요."
    return "움직임이 달랐던 줄의 고리나 손잡이를 잡으세요."


def draw_spike_bank_view(view, game, session, *, room_return=False):
    now = view.now()
    stone = draw_spike_scene(view, game, session.target)
    draw_interlock(session)
    active = session.diagnosed and session.test_at is None and not session.repaired
    focus = session.held_row if session.held_row is not None else session.row_at(link=session.link_held)
    for row in reversed(range(len(ROWS))):
        z = ROWS[row]
        block((-1.21, z - .192, .66, z + .192), .01, .038, (64, 58, 48))
        focused = active and row == focus and row not in session.fixed
        draw_tray(z, session.row_lift(row, now), focused)
        draw_bank_control(session, row, now, focused)
    stroke = test_plate_stroke(session.test_at, now)
    draw_spike_front(view, stone, stroke, session.test_at is None and plate_hit(session.pointer))

    if active and session.needs_link():
        home = project(*LINK_HOME)
        if session.link_held:
            point = session.pointer
            draw_work_hand(view, point, 1. - smooth((now - session.grabbed_at) / .13))
            draw_link_piece(point, GOLD)
        else:
            draw_link_piece(home, GOLD)
            view.centered(home[0] + 23, home[1] + 33, "연결쇠", 18, GOLD)
    if session.test_at is not None:
        age = now - session.test_at
        separation = 1. - smooth(age / .15) * (1. - smooth((age - TEST_SECONDS + .15) / .15))
        draw_work_hand(view, plate_contact(stroke), separation)
    elif active and focus is not None and not session.link_held and focus not in session.fixed:
        kind = session.layout.controls[focus]
        progress = session.control_progress(focus, now)
        if session.held_row is not None:
            point = control_contact(kind, focus, progress)
            draw_work_hand(view, point, 1. - smooth((now - session.grabbed_at) / .13), side=0)
        start, end = control_track(kind, focus)
        offset = (44, 12) if kind == RING else (0, 42)
        start, end = tuple(a + b for a, b in zip(start, offset)), tuple(a + b for a, b in zip(end, offset))
        if kind == CAM:
            dx = end[0] - start[0]
            for fraction in CAM_WINDOW:
                x = start[0] + dx * fraction
                p.draw_line(x, start[1] - 7, x, start[1] + 7, 233, 227, 207)
        draw_drag_guide(start, end, progress, ready=session.in_position(focus, progress))

    draw_work_frame(view, session, "가시 발판 수리", bank_hint(session, now), room_return=room_return)


def draw_spike_work(view, game, session, *, room_return=False):
    if isinstance(session, SpikeRepairView):
        draw_spike_repair_view(view, game, session, room_return=room_return)
    else:
        draw_spike_bank_view(view, game, session, room_return=room_return)
