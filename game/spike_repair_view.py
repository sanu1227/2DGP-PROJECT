"""발판을 눌러 가시판의 움직임을 시험하는 1인칭 수리 작업."""

from dataclasses import dataclass
from math import hypot

import pico2d.pico2d as p

from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, FOCAL, GOLD, TEAL, polygon, texture_regions
from game.levels import Pos
from game.pulley_hands import draw_arm
from game.trap_work_view import draw_work_frame
from game.worker_animation import smooth


PITCH, FOCAL_LENGTH = -.50, FOCAL * .78
CAMERA = Camera((0., 0.), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
ROWS = (1.25, 1.92, 2.70)
JAMMED_ROW = 1
TEST_HOLD_END = .87
TEST_SECONDS = 1.20
TEST_LIFT = .18
HANDLE_TRAVEL = .36
SUPPORT_LIFT = .11
RELEASE_THRESHOLD = .88
FRONT_RIM_DEPTH, FRONT_FLOOR_HEIGHT = 1.04, .13
STONE_REST_DEPTH, STONE_BOTTOM, STONE_BACK_EDGE = .70, .064, .095
STONE_SETTLE_SECONDS = .20
PLATE_BOUNDS = (1.03, 1.43, 1.53, 1.95)
PLATE_TOP = .31
HANDLE_X, HANDLE_TOP = .69, .36
STEEL = (130, 145, 143)
BRONZE = (151, 108, 65)


def project(x, z, height):
    return CAMERA.screen(CAMERA.space((x, -z, height)))


def plate_contact(stroke=0.):
    return project(1.28, 1.69, PLATE_TOP - .085 * stroke)


def plate_hit(point):
    if point is None:
        return False
    outline = corners(PLATE_BOUNDS, PLATE_TOP)
    return all((bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax) >= 0
               for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1]))


def test_plate_stroke(test_at, now):
    if test_at is None:
        return 0.
    age = now - test_at
    return smooth((age - .10) / .23) * (1. - smooth((age - TEST_HOLD_END) / .22))


def handle_contact(row, slide=0.):
    return project(HANDLE_X - slide, ROWS[row], HANDLE_TOP)


def handle_hit(row, point):
    if point is None:
        return False
    x, y = handle_contact(row)
    return abs(point[0] - x) <= 34 and abs(point[1] - y) <= 19


def stone_position(progress, carried_height=0., *, row=JAMMED_ROW):
    start_depth = ROWS[row] - .10
    start_x = .50 if row == JAMMED_ROW else .60
    depth = start_depth + (STONE_REST_DEPTH - start_depth) * progress
    rest_height = FRONT_FLOOR_HEIGHT + STONE_BOTTOM
    base_height = .215 + (rest_height - .215) * progress
    lift_over_rim = .125 * smooth(progress / .38) * (1. - smooth((progress - .74) / .26))
    x = start_x + (.56 - start_x) * progress
    return x, depth, base_height + lift_over_rim + carried_height


def stone_contact(progress=0., carried_height=0., *, row=JAMMED_ROW):
    return project(*stone_position(progress, carried_height, row=row))


def stone_hit(point, row):
    if point is None:
        return False
    x, y = stone_contact(row=row)
    return abs(point[0] - x) <= 33 and abs(point[1] - y) <= 21


@dataclass
class SpikeRepairView:
    target: Pos
    jammed_row: int = JAMMED_ROW
    support_row: int = JAMMED_ROW
    pointer: tuple[float, float] | None = None
    completed_at: float | None = None
    test_at: float | None = None
    diagnosed: bool = False
    repaired: bool = False
    held_row: int | None = None
    grabbed_x: float = 0.
    grabbed_at: float = 0.
    released: tuple[int, float, float] | None = None
    supported_at: float | None = None
    stone_grab: tuple[float, float] | None = None
    stone_return: tuple[float, float] | None = None

    def hovered_handle(self):
        if not self.diagnosed or self.repaired or self.supported_at is not None or self.test_at is not None:
            return None
        return next((row for row in range(len(ROWS)) if handle_hit(row, self.pointer)), None)

    def press(self, point, now):
        self.pointer = point
        if (self.test_at is not None or self.held_row is not None or self.stone_grab is not None
                or self.completed_at is not None):
            return None
        if self.supported_at is not None:
            returning = self.stone_return is not None and now - self.stone_return[1] < STONE_SETTLE_SECONDS
            if not returning and stone_hit(point, self.jammed_row):
                self.stone_grab = point[1], now
                self.stone_return = None
                return "stone"
            return None
        if plate_hit(point):
            self.test_at = now
            return "plate"
        row = self.hovered_handle()
        if row is not None:
            self.held_row = row
            self.grabbed_x, self.grabbed_at = point[0], now
            self.released = None
            return "handle"
        return None

    def drag_slide(self):
        start = handle_contact(self.held_row)[0]
        end = handle_contact(self.held_row, HANDLE_TRAVEL)[0]
        progress = max(0., min(1., (self.grabbed_x - self.pointer[0]) / (start - end)))
        travel = HANDLE_TRAVEL if self.held_row == self.support_row else .055
        return travel * progress

    def release(self, point, now):
        self.pointer = point
        if self.stone_grab is not None:
            progress = self.stone_progress(now)
            self.stone_grab = None
            self.stone_return = progress, now
            if progress >= RELEASE_THRESHOLD:
                self.repaired = True
                self.supported_at = None
                self.released = self.support_row, HANDLE_TRAVEL, now
            return self.repaired
        if self.held_row is None:
            return None
        row, slide = self.held_row, self.drag_slide()
        self.held_row = None
        self.released = row, slide, now
        if row == self.support_row and slide >= HANDLE_TRAVEL * RELEASE_THRESHOLD:
            self.supported_at = now
            return True
        return False

    def handle_slide(self, row, now):
        if row == self.held_row:
            return self.drag_slide()
        resting = HANDLE_TRAVEL if self.supported_at is not None and row == self.support_row else 0.
        if self.released is not None and self.released[0] == row:
            _, slide, released_at = self.released
            return slide + (resting - slide) * smooth((now - released_at) / .20)
        return resting

    def stone_progress(self, now):
        if self.stone_grab is not None:
            grab_y, _ = self.stone_grab
            travel = stone_contact(row=self.jammed_row)[1] - stone_contact(1., row=self.jammed_row)[1]
            return max(0., min(1., (grab_y - self.pointer[1]) / travel))
        resting = float(self.repaired)
        if self.stone_return is not None:
            progress, released_at = self.stone_return
            return progress + (resting - progress) * smooth((now - released_at) / STONE_SETTLE_SECONDS)
        return resting

    def stone_carried_height(self, progress, now):
        lower = 0.
        if self.stone_grab is None:
            if not self.repaired or self.stone_return is None:
                return 0.
            progress, released_at = self.stone_return
            lower = smooth((now - released_at) / STONE_SETTLE_SECONDS)
        return .065 * smooth((progress - .72) / .28) * (1. - lower)

    def row_lift(self, row, now):
        stroke = test_plate_stroke(self.test_at, now)
        if row != self.jammed_row:
            return stroke * TEST_LIFT
        support = smooth((self.handle_slide(self.support_row, now) / HANDLE_TRAVEL - .25) / .70)
        return max(SUPPORT_LIFT * support, stroke * (TEST_LIFT if self.repaired else .014))

    def advance(self, now):
        if self.test_at is None or now - self.test_at < TEST_SECONDS:
            return False
        self.test_at = None
        self.diagnosed = True
        return self.repaired and self.completed_at is None


def corners(bounds, height):
    left, near, right, far = bounds
    return tuple(project(x, z, height) for x, z in ((left, near), (right, near), (right, far), (left, far)))


def block(bounds, bottom, top, color, material=None):
    low, high = corners(bounds, bottom), corners(bounds, top)
    dark = tuple(round(channel * .55) for channel in color)
    side = (1, 2) if bounds[2] < 0 else (3, 0)
    a, b = side
    polygon((low[a], low[b], high[b], high[a]), dark)
    polygon((low[0], low[1], high[1], high[0]), tuple(round(channel * .76) for channel in color))
    if material:
        polygon(high, color, *material)
    else:
        polygon(high, color)


def stone_texture(view, game):
    atlas, x, y, width, height = texture_regions(view, game.level.id)["wall"]
    return atlas, ((x, y + height), (x + width, y + height), (x + width, y), (x, y))


def draw_spike(x, z, base):
    left, front, right, back = corners((x - .078, z - .072, x + .078, z + .072), base)
    tip = project(x, z, base + .17)
    polygon((left, front, tip), (155, 171, 173))
    side = (front, right) if x < 0 else (back, left)
    polygon((*side, tip), (83, 104, 108))
    p.draw_line(*left, *tip, 185, 197, 189)


def draw_tray(z, lift, focused):
    block((-1.07, z - .14, .44, z + .14), .025 + lift, .11 + lift, STEEL)
    if focused:
        polygon(corners((-1.00, z - .142, .39, z - .124), .112 + lift), GOLD)
    for x in (-.85, -.36, .13):
        block((x - .107, z - .094, x + .107, z + .094), .11 + lift, .13 + lift, (45, 52, 49))
        draw_spike(x, z, .13 + lift)


def draw_handle(session, row, now, focused):
    z = ROWS[row]
    slide = session.handle_slide(row, now)
    x = HANDLE_X - slide
    block((x - .045, z - .035, .86, z + .035), .242, .286, (102, 91, 68))
    block((x - .105, z - .072, x + .105, z + .072), .273, .302, BRONZE)
    color = GOLD if focused else (184, 138, 87)
    for offset in (-.082, .082):
        block((x + offset - .023, z - .052, x + offset + .023, z + .052), .300, .376, color)
    block((x - .105, z - .055, x + .105, z + .055), .367, .403, color)
    for offset in (-.056, -.028, 0., .028, .056):
        p.draw_line(*project(x + offset, z - .038, .404), *project(x + offset, z + .038, .404), 104, 73, 45)


def draw_stone_socket(row):
    x, z, _ = stone_position(0., row=row)
    block((x - .114, z - .115, x + .114, z + .105), .056, .125, (53, 48, 40))
    for offset in (-.10, .10):
        block((x + offset - .027, z - .08, x + offset + .027, z + .112), .110, .176, (118, 101, 76))


def draw_jammed_stone(row, progress, carried_height, available, highlighted):
    x, z, top = stone_position(progress, carried_height, row=row)
    a = project(x - .105, z - .043, top - .044)
    b = project(x - .026, z - .079, top - STONE_BOTTOM)
    c = project(x + .104, z - .035, top - .050)
    d = project(x + .084, z + .057, top - .025)
    e = project(x - .014, z + STONE_BACK_EDGE, top - .017)
    f = project(x - .103, z + .025, top - .025)
    ridge = project(x - .020, z - .011, top + .017)
    polygon((a, b, c, ridge), (130, 102, 73) if available else (93, 78, 60))
    polygon((ridge, c, d, e), (170, 143, 109) if available else (116, 98, 78))
    polygon((a, ridge, e, f), (206, 177, 128) if available else (150, 126, 98))
    if highlighted:
        outline = (a, b, c, d, e, f, a)
        for start, end in zip(outline, outline[1:]):
            p.draw_line(*start, *end, *GOLD)


def draw_stone_landing(row, progress, supported):
    x, z, _ = stone_position(progress, row=row)
    floor = FRONT_FLOOR_HEIGHT + .001
    if supported:
        rest_x, rest_z, _ = stone_position(1., row=row)
        outline = corners((rest_x - .13, rest_z - .107, rest_x + .13, rest_z + .109), floor)
        color = TEAL if progress >= RELEASE_THRESHOLD else GOLD
        for start, end in zip(outline, outline[1:] + outline[:1]):
            for a, b in ((start, end), (end, start)):
                tip = tuple(value + (other - value) * .27 for value, other in zip(a, b))
                p.draw_line(*a, *tip, *color)
    if z + STONE_BACK_EDGE < FRONT_RIM_DEPTH:
        footprint = ((-.11, -.031), (-.046, -.067), (.072, -.057),
                     (.111, .014), (.056, .066), (-.063, .065))
        polygon(tuple(project(x + dx, z + dz, floor) for dx, dz in footprint), (52, 42, 34))


def draw_drag_guide(start, end, progress, *, ready=None):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    direction = dx / length, dy / length
    normal = -direction[1], direction[0]
    if ready is None:
        ready = progress >= RELEASE_THRESHOLD
    color = TEAL if ready else GOLD

    def point(distance, side=0.):
        return (start[0] + distance * direction[0] + side * normal[0],
                start[1] + distance * direction[1] + side * normal[1])

    def shaft(stop, width, tint):
        polygon((point(0., width), point(stop, width), point(stop, -width), point(0., -width)), tint)

    shaft(length - 12, 4, (37, 38, 33))
    shaft(length - 12, 2, (153, 129, 92))
    if progress > 0.:
        shaft((length - 12) * progress, 3, color)
    polygon((point(length + 2), point(length - 16, 10), point(length - 16, -10)), (37, 38, 33))
    polygon((end, point(length - 13, 7), point(length - 13, -7)), color)


def draw_test_plate(stroke, hovered):
    stroke_height = PLATE_TOP - .085 * stroke
    block((.97, 1.37, 1.59, 2.01), .015, .16, (100, 80, 59))
    block(PLATE_BOUNDS, .15, stroke_height, GOLD if hovered else BRONZE)
    for shift in (-.10, 0., .10):
        z = 1.69 + shift
        p.draw_line(*project(1.08, z, stroke_height + .002),
                    *project(1.48, z, stroke_height + .002), 101, 71, 45)


def draw_spike_scene(view, game, target):
    x, y = target
    camera = Camera((x, y + 1.04), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
    view.inspection_backdrop.draw(camera, view, game)
    stone = stone_texture(view, game)
    block((-1.33, .98, .94, 2.97), -.07, .01, (42, 40, 35))
    block((-1.41, 2.87, .99, 3.06), .01, .14, (173, 153, 125), stone)
    block((-1.41, .97, -1.18, 2.88), .01, .14, (173, 153, 125), stone)
    block((.80, .97, .94, 2.90), .01, .25, (92, 73, 52))
    return stone


def draw_spike_front(view, stone, stroke, hovered):
    block((-1.41, .18, .98, FRONT_RIM_DEPTH), -.08, FRONT_FLOOR_HEIGHT, (173, 153, 125), stone)
    block((.82, 1.64, 1.04, 1.76), .065, .12, BRONZE)
    draw_test_plate(stroke, hovered)
    x, y = plate_contact()
    view.centered(x + 24, y + 63, "시험 발판", 18, GOLD)


def draw_spike_repair_view(view, game, session, *, room_return=False):
    now = view.now()
    stone = draw_spike_scene(view, game, session.target)
    supported = session.supported_at is not None
    jam, support = session.jammed_row, session.support_row
    linked = jam != support
    guide_row = session.held_row if session.held_row is not None else session.hovered_handle()
    focused_row = jam if supported or (linked and guide_row == support) else guide_row
    if linked and session.diagnosed:
        near, far = sorted((ROWS[jam], ROWS[support]))
        block((.86, near, .905, far), .259, .293, GOLD if guide_row == support or supported else BRONZE)
        block((.41, far - .034, .88, far + .034), .243, .282, BRONZE)
    for row in reversed(range(len(ROWS))):
        z = ROWS[row]
        block((-1.21, z - .192, .66, z + .192), .01, .038, (64, 58, 48))
        draw_tray(z, session.row_lift(row, now), row == focused_row)
        draw_handle(session, row, now, row == (support if supported else guide_row))
    stone_progress = session.stone_progress(now)
    if supported or session.repaired:
        draw_stone_socket(jam)
    stroke = test_plate_stroke(session.test_at, now)
    draw_spike_front(view, stone, stroke, not supported and session.test_at is None and plate_hit(session.pointer))

    carried_height = session.stone_carried_height(stone_progress, now)
    if supported or session.repaired:
        draw_stone_landing(jam, stone_progress, supported)
        draw_jammed_stone(jam, stone_progress, carried_height, supported, supported and session.stone_grab is None)

    if session.test_at is not None:
        age = now - session.test_at
        separation = 1. - smooth(age / .15) * (1. - smooth((age - TEST_SECONDS + .15) / .15))
        draw_work_hand(view, plate_contact(stroke), separation)
    elif session.held_row is not None:
        row = session.held_row
        draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                       1. - smooth((now - session.grabbed_at) / .13), side=0)
    elif supported:
        draw_work_hand(view, handle_contact(support, session.handle_slide(support, now)), 0., side=0)
    elif session.released is not None:
        row, _, released_at = session.released
        if now - released_at < .19:
            draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                           smooth((now - released_at) / .19), side=0)
    if session.stone_grab is not None:
        draw_work_hand(view, stone_contact(stone_progress, carried_height, row=jam),
                       1. - smooth((now - session.stone_grab[1]) / .13))
    elif session.stone_return is not None and session.test_at is None:
        age = now - session.stone_return[1]
        if age < .19:
            draw_work_hand(view, stone_contact(stone_progress, carried_height, row=jam), smooth(age / .19))

    if guide_row is not None:
        start_x, y = handle_contact(guide_row)
        end_x, _ = handle_contact(guide_row, HANDLE_TRAVEL)
        progress = session.handle_slide(guide_row, now) / HANDLE_TRAVEL
        draw_drag_guide((start_x - 29, y + 37), (end_x - 29, y + 37), progress)
    elif supported:
        start_x, start_y = stone_contact(row=jam)
        end_x, end_y = stone_contact(1., row=jam)
        draw_drag_guide((start_x + 37, start_y), (end_x + 37, end_y), stone_progress)

    if session.completed_at is not None:
        hint = "세 줄이 함께 움직여요. 건너편 레버로 함정을 가동하세요."
    elif session.test_at is not None:
        hint = "발판을 눌렀어요. 세 줄의 움직임을 비교하세요."
    elif session.repaired:
        hint = "돌을 함정 밖에 내려놓았어요. 시험 발판을 다시 눌러 세 줄을 확인하세요."
    elif session.stone_grab is not None:
        hint = ("턱을 넘겼어요. 마우스를 놓아 밖에 내려놓으세요." if stone_progress >= RELEASE_THRESHOLD
                else "돌을 잡은 채 턱 너머 바닥까지 당기세요.")
    elif supported:
        hint = "가시판을 받쳤어요. 느슨해진 돌을 잡아 함정 밖으로 당기세요."
    elif session.held_row is not None:
        hint = ("가시판을 받쳤어요. 마우스를 놓으세요."
                if session.handle_slide(session.held_row, now) >= HANDLE_TRAVEL * RELEASE_THRESHOLD
                else "손잡이를 잡은 채 화살표를 따라 왼쪽으로 미세요.")
    elif session.diagnosed:
        hint = ("멈춘 줄에 이어진 연결 막대를 따라 받침 손잡이를 찾아 미세요." if linked
                else "안 올라온 줄의 손잡이를 잡고 왼쪽으로 드래그하세요.")
    else:
        hint = "시험 발판을 클릭해 움직임을 확인하세요."
    draw_work_frame(view, session, "가시 발판 수리", hint, room_return=room_return)


def draw_work_hand(view, point, separation, *, side=1):
    draw_arm(view, side, point, 1.8, separation, gloves=False)
    draw_arm(view, side, point, 1.8, separation, gloves=True)
