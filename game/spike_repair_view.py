"""발판을 눌러 가시판의 움직임을 시험하는 1인칭 수리 작업."""

from dataclasses import dataclass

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


def handle_contact(row, slide=0.):
    return project(HANDLE_X - slide, ROWS[row], HANDLE_TOP)


def handle_hit(row, point):
    if point is None:
        return False
    x, y = handle_contact(row)
    return abs(point[0] - x) <= 34 and abs(point[1] - y) <= 19


@dataclass
class SpikeRepairView:
    target: Pos
    pointer: tuple[float, float] | None = None
    completed_at: float | None = None
    test_at: float | None = None
    diagnosed: bool = False
    repaired: bool = False
    held_row: int | None = None
    grabbed_x: float = 0.
    grabbed_at: float = 0.
    released: tuple[int, float, float] | None = None

    def press(self, point, now):
        self.pointer = point
        if self.test_at is not None or self.held_row is not None or self.completed_at is not None:
            return None
        if plate_hit(point):
            self.test_at = now
            return "plate"
        if self.diagnosed and not self.repaired:
            for row in range(len(ROWS)):
                if handle_hit(row, point):
                    self.held_row = row
                    self.grabbed_x, self.grabbed_at = point[0], now
                    self.released = None
                    return "handle"
        return None

    def drag_slide(self):
        start = handle_contact(self.held_row)[0]
        end = handle_contact(self.held_row, HANDLE_TRAVEL)[0]
        progress = max(0., min(1., (self.grabbed_x - self.pointer[0]) / (start - end)))
        travel = HANDLE_TRAVEL if self.held_row == JAMMED_ROW else .055
        return travel * progress

    def release(self, point, now):
        if self.held_row is None:
            return None
        self.pointer = point
        row, slide = self.held_row, self.drag_slide()
        self.held_row = None
        self.released = row, slide, now
        self.repaired = row == JAMMED_ROW and slide >= HANDLE_TRAVEL * .88
        return self.repaired

    def handle_slide(self, row, now):
        if row == self.held_row:
            return self.drag_slide()
        resting = HANDLE_TRAVEL if self.repaired and row == JAMMED_ROW else 0.
        if self.released is not None and self.released[0] == row:
            _, slide, released_at = self.released
            return slide + (resting - slide) * smooth((now - released_at) / .20)
        return resting

    def test_stroke(self, now):
        if self.test_at is None:
            return 0.
        age = now - self.test_at
        return smooth((age - .10) / .23) * (1. - smooth((age - TEST_HOLD_END) / .22))

    def row_lift(self, row, now):
        return self.test_stroke(now) * (.014 if row == JAMMED_ROW and not self.repaired else TEST_LIFT)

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


def draw_tray(z, lift):
    block((-1.07, z - .14, .44, z + .14), .025 + lift, .11 + lift, STEEL)
    for x in (-.85, -.36, .13):
        block((x - .107, z - .094, x + .107, z + .094), .11 + lift, .13 + lift, (45, 52, 49))
        draw_spike(x, z, .13 + lift)


def draw_handle(session, row, now):
    z = ROWS[row]
    slide = session.handle_slide(row, now)
    x = HANDLE_X - slide
    block((x - .045, z - .03, .86, z + .03), .244, .29, BRONZE)
    active = row == session.held_row or (session.diagnosed and not session.repaired
                                       and session.test_at is None and handle_hit(row, session.pointer))
    color = GOLD if active else BRONZE
    block((x - .087, z - .066, x + .087, z + .066), .28, HANDLE_TOP, color)
    for offset in (-.045, 0., .045):
        p.draw_line(*project(x + offset, z - .048, HANDLE_TOP + .001),
                    *project(x + offset, z + .048, HANDLE_TOP + .001), 90, 64, 41)


def draw_jammed_stone(slide):
    fall = smooth((slide / HANDLE_TRAVEL - .55) / .33)
    x, z = .49 - .18 * fall, ROWS[JAMMED_ROW] - .095 - .14 * fall
    top = .21 - .16 * fall
    a, b, c = project(x - .069, z, top - .045), project(x + .066, z, top - .043), project(x + .029, z, top)
    d = project(x - .03, z + .11, top - .012)
    polygon((a, b, c), (93, 78, 60))
    polygon((a, c, d), (132, 113, 87))


def draw_test_plate(stroke, hovered):
    stroke_height = PLATE_TOP - .085 * stroke
    block((.97, 1.37, 1.59, 2.01), .015, .16, (100, 80, 59))
    block(PLATE_BOUNDS, .15, stroke_height, GOLD if hovered else BRONZE)
    for shift in (-.10, 0., .10):
        z = 1.69 + shift
        p.draw_line(*project(1.08, z, stroke_height + .002),
                    *project(1.48, z, stroke_height + .002), 101, 71, 45)


def draw_spike_repair_view(view, game, session, *, room_return=False):
    now = view.now()
    x, y = session.target
    camera = Camera((x, y + 1.04), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
    view.inspection_backdrop.draw(camera, view, game)
    stone = stone_texture(view, game)
    block((-1.33, .98, .94, 2.97), -.07, .01, (42, 40, 35))
    block((-1.41, 2.87, .99, 3.06), .01, .14, (173, 153, 125), stone)
    block((-1.41, .97, -1.18, 2.88), .01, .14, (173, 153, 125), stone)
    block((.80, .97, .94, 2.90), .01, .25, (92, 73, 52))
    for row in reversed(range(len(ROWS))):
        z = ROWS[row]
        block((-1.21, z - .192, .66, z + .192), .01, .038, (64, 58, 48))
        draw_tray(z, session.row_lift(row, now))
        if row == JAMMED_ROW:
            draw_jammed_stone(session.handle_slide(row, now))
        draw_handle(session, row, now)
    block((-1.41, .18, .98, 1.04), -.08, .13, (173, 153, 125), stone)
    block((.82, 1.64, 1.04, 1.76), .065, .12, BRONZE)
    stroke = session.test_stroke(now)
    draw_test_plate(stroke, plate_hit(session.pointer) and session.test_at is None)
    plate = plate_contact(stroke)
    label = plate_contact()
    view.centered(label[0] + 24, label[1] + 63, "시험 발판", 18, GOLD)

    if session.test_at is not None:
        age = now - session.test_at
        separation = 1. - smooth(age / .15) * (1. - smooth((age - TEST_SECONDS + .15) / .15))
        draw_work_hand(view, plate, separation)
    elif session.held_row is not None:
        row = session.held_row
        draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                       1. - smooth((now - session.grabbed_at) / .13))
    elif session.released is not None:
        row, _, released_at = session.released
        if now - released_at < .19:
            draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                           smooth((now - released_at) / .19))

    if session.completed_at is not None:
        hint = "세 줄이 함께 움직여요. 건너편 레버로 함정을 가동하세요."
    elif session.test_at is not None:
        hint = "발판을 눌렀어요. 세 줄의 움직임을 비교하세요."
    elif session.repaired:
        hint = "걸림을 풀었어요. 발판을 다시 눌러 세 줄을 확인하세요."
    elif session.held_row is not None:
        hint = "손잡이를 왼쪽으로 밀고 마우스를 놓으세요."
    elif session.diagnosed:
        hint = "안 올라온 줄의 손잡이를 잡고 왼쪽으로 드래그하세요."
    else:
        hint = "시험 발판을 클릭해 움직임을 확인하세요."
    draw_work_frame(view, session, "가시 발판 수리", hint, room_return=room_return)


def draw_work_hand(view, point, separation):
    draw_arm(view, 1, point, 1.8, separation, gloves=False)
    draw_arm(view, 1, point, 1.8, separation, gloves=True)
