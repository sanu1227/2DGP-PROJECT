"""발판을 눌러 가시판의 움직임을 시험하는 1인칭 수리 작업."""

from dataclasses import dataclass, field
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
STONE_BOTTOM, STONE_BACK_EDGE = .064, .095
STONE_SETTLE_SECONDS = .20
PLATE_BOUNDS = (1.03, 1.43, 1.53, 1.95)
PLATE_TOP = .31
HANDLE_X, HANDLE_TOP = .69, .36
STEEL = (130, 145, 143)
BRONZE = (151, 108, 65)


@dataclass(frozen=True)
class StoneJam:
    row: int
    handle: int
    x: float
    front: float

    def position(self, progress, carried_height=0.):
        start_depth = ROWS[self.row] - self.front
        rest_depth = (.76, .68, .72)[self.row]
        depth = start_depth + (rest_depth - start_depth) * progress
        rest_height = FRONT_FLOOR_HEIGHT + STONE_BOTTOM
        base = .181 + (rest_height - .181) * progress
        # Raise the rock clear of nearer rows before carrying it over the rim.
        lift = (.13, .30, .34)[self.row] * smooth(progress / .26) * (1. - smooth((progress - .74) / .26))
        x = self.x + .05 * smooth((progress - .52) / .48)
        return x, depth, base + lift + carried_height

    def contact(self, progress=0., carried_height=0.):
        return project(*self.position(progress, carried_height))

    def hit(self, point):
        if point is None:
            return False
        x, z, height = self.position(0.)
        sx, sy = project(x, z, height)
        right, _ = project(x + .115, z, height)
        return abs(point[0] - sx) <= right - sx and -29 <= point[1] - sy <= 21


LOCAL_STONE = (StoneJam(JAMMED_ROW, JAMMED_ROW, -.06, .21),)
STONE_LAYOUTS = {
    "stage_02": ((StoneJam(2, 2, -.72, .20),),),
    "stage_03": ((StoneJam(0, 1, .29, .14),),
                 (StoneJam(1, 1, -.63, .225), StoneJam(2, 1, .30, .195))),
    "stage_04": ((StoneJam(0, 0, -.81, .128), StoneJam(2, 2, .25, .237)),),
    "stage_05": ((StoneJam(2, 1, -.15, .225),),),
    "stage_06": ((StoneJam(0, 2, .18, .151), StoneJam(1, 2, -.42, .247)),),
    "stage_07": ((StoneJam(0, 1, -.27, .118), StoneJam(2, 2, -.87, .22)),),
    "stage_08": ((StoneJam(0, 1, .33, .131), StoneJam(1, 2, -.17, .23), StoneJam(2, 1, -.49, .205)),),
}


def open_spike_repair(level, target, *, cleared_rows=None):
    layouts = STONE_LAYOUTS.get(level.id, (LOCAL_STONE,))
    index = sorted(level.traps).index(target)
    jams = layouts[index % len(layouts)]
    removed = {jam.row for jam in jams if cleared_rows is not None and jam.row in cleared_rows}
    return SpikeRepairView(target, jams, diagnosed=cleared_rows is not None, removed=removed)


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


@dataclass
class SpikeRepairView:
    target: Pos
    jams: tuple[StoneJam, ...] = LOCAL_STONE
    pointer: tuple[float, float] | None = None
    completed_at: float | None = None
    test_at: float | None = None
    diagnosed: bool = False
    removed: set[int] = field(default_factory=set)
    held_row: int | None = None
    grabbed_x: float = 0.
    grabbed_at: float = 0.
    released: tuple[int, float, float] | None = None
    supported_row: int | None = None
    stone_grab: tuple[int, float, float] | None = None
    stone_return: tuple[int, float, float] | None = None

    @property
    def repaired(self):
        return len(self.removed) == len(self.jams)

    def jam_at(self, row):
        return next((jam for jam in self.jams if jam.row == row), None)

    def stones_for(self, support):
        return tuple(jam.row for jam in self.jams if jam.handle == support and jam.row not in self.removed)

    def hovered_stone(self):
        return next((row for row in self.stones_for(self.supported_row) if self.jam_at(row).hit(self.pointer)), None)

    def hovered_handle(self):
        if not self.diagnosed or self.repaired or self.supported_row is not None or self.test_at is not None:
            return None
        return next((row for row in range(len(ROWS)) if handle_hit(row, self.pointer)), None)

    def press(self, point, now):
        self.pointer = point
        if (self.test_at is not None or self.held_row is not None or self.stone_grab is not None
                or self.completed_at is not None):
            return None
        if self.supported_row is not None:
            returning = self.stone_return is not None and now - self.stone_return[2] < STONE_SETTLE_SECONDS
            row = self.hovered_stone()
            if not returning and row is not None:
                self.stone_grab = row, point[1], now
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
        travel = HANDLE_TRAVEL if self.stones_for(self.held_row) else .055
        return travel * progress

    def release(self, point, now):
        self.pointer = point
        if self.stone_grab is not None:
            row, _, _ = self.stone_grab
            progress = self.stone_progress(row, now)
            self.stone_grab = None
            self.stone_return = row, progress, now
            if progress < RELEASE_THRESHOLD:
                return False
            self.removed.add(row)
            if not self.stones_for(self.supported_row):
                self.released = self.supported_row, HANDLE_TRAVEL, now
                self.supported_row = None
            return True
        if self.held_row is None:
            return None
        row, slide = self.held_row, self.drag_slide()
        self.held_row = None
        self.released = row, slide, now
        if self.stones_for(row) and slide >= HANDLE_TRAVEL * RELEASE_THRESHOLD:
            self.supported_row = row
            return True
        return False

    def handle_slide(self, row, now):
        if row == self.held_row:
            return self.drag_slide()
        resting = HANDLE_TRAVEL if row == self.supported_row else 0.
        if self.released is not None and self.released[0] == row:
            _, slide, released_at = self.released
            return slide + (resting - slide) * smooth((now - released_at) / .20)
        return resting

    def stone_progress(self, row, now):
        if self.stone_grab is not None and self.stone_grab[0] == row:
            _, grab_y, _ = self.stone_grab
            jam = self.jam_at(row)
            travel = jam.contact()[1] - jam.contact(1.)[1]
            return max(0., min(1., (grab_y - self.pointer[1]) / travel))
        resting = float(row in self.removed)
        if self.stone_return is not None and self.stone_return[0] == row:
            _, progress, released_at = self.stone_return
            return progress + (resting - progress) * smooth((now - released_at) / STONE_SETTLE_SECONDS)
        return resting

    def stone_carried_height(self, row, progress, now):
        if self.stone_grab is not None and self.stone_grab[0] == row:
            return .065 * smooth((progress - .72) / .28)
        if row in self.removed and self.stone_return is not None and self.stone_return[0] == row:
            _, progress, released_at = self.stone_return
            lower = smooth((now - released_at) / STONE_SETTLE_SECONDS)
            return .065 * smooth((progress - .72) / .28) * (1. - lower)
        return 0.

    def row_lift(self, row, now):
        stroke = test_plate_stroke(self.test_at, now)
        jam = self.jam_at(row)
        if jam is None:
            return stroke * TEST_LIFT
        support = smooth((self.handle_slide(jam.handle, now) / HANDLE_TRAVEL - .25) / .70)
        return max(SUPPORT_LIFT * support, stroke * (TEST_LIFT if row in self.removed else .014))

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


def draw_jammed_stone(jam, progress, carried_height, available, highlighted):
    x, z, top = jam.position(progress, carried_height)
    width = (.91, 1.04, .87)[jam.row]
    crest = (-.015, -.02, .027)[jam.row]

    def face_point(dx, dz, height):
        return project(x + dx * width, z + dz, top + height)

    a = face_point(-.105, -.043, -.044)
    b = face_point(-.026, -.079, -STONE_BOTTOM)
    c = face_point(.104, -.035, -.050)
    d = face_point(.084, .057, -.025)
    e = face_point(-.014, STONE_BACK_EDGE, -.017)
    f = face_point(-.103, .025, -.025)
    ridge = face_point(crest, -.011, .017)
    polygon((a, b, c, ridge), (130, 102, 73) if available else (93, 78, 60))
    polygon((ridge, c, d, e), (170, 143, 109) if available else (116, 98, 78))
    polygon((a, ridge, e, f), (206, 177, 128) if available else (150, 126, 98))
    if highlighted:
        outline = (a, b, c, d, e, f, a)
        for start, end in zip(outline, outline[1:]):
            p.draw_line(*start, *end, *GOLD)


def draw_stone_landing(jam, progress, supported):
    x, z, _ = jam.position(progress)
    floor = FRONT_FLOOR_HEIGHT + .001
    if supported:
        rest_x, rest_z, _ = jam.position(1.)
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


def draw_drag_guide(start, end, progress):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    direction = dx / length, dy / length
    normal = -direction[1], direction[0]
    color = TEAL if progress >= RELEASE_THRESHOLD else GOLD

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


def draw_support_links(session, active_handle):
    if not session.diagnosed:
        return
    for jam in session.jams:
        row, handle = jam.row, jam.handle
        if row == handle:
            continue
        z, control_z = ROWS[row], ROWS[handle]
        near, far = sorted((z, control_z))
        x = .859 + .046 * handle
        color = GOLD if handle == active_handle and row not in session.removed else BRONZE
        block((x, near, x + .028, far), .265, .300, color)
        block((.42, z - .030, x + .028, z + .030), .246, .281, color)
        block((.805, control_z - .023, x + .027, control_z + .023), .248, .282, color)


def draw_spike_repair_view(view, game, session, *, room_return=False):
    now = view.now()
    stone = draw_spike_scene(view, game, session.target)
    support = session.supported_row
    available = session.stones_for(support)
    visible = session.removed.union(available)
    guide_row = session.held_row if session.held_row is not None else session.hovered_handle()
    active_handle = support if support is not None else guide_row
    focused = session.stones_for(active_handle) or (active_handle,)
    draw_support_links(session, active_handle)
    for row in reversed(range(len(ROWS))):
        z = ROWS[row]
        block((-1.21, z - .192, .66, z + .192), .01, .038, (64, 58, 48))
        block((-1.12, z - .256, .48, z - .132), .024, .095, (77, 69, 56))
        draw_tray(z, session.row_lift(row, now), row in focused)
        draw_handle(session, row, now, row == active_handle)
    stroke = test_plate_stroke(session.test_at, now)
    draw_spike_front(view, stone, stroke, support is None and session.test_at is None and plate_hit(session.pointer))

    grabbed_stone = session.stone_grab[0] if session.stone_grab is not None else None
    guide_stone = grabbed_stone
    if guide_stone is None:
        guide_stone = available[0] if len(available) == 1 else session.hovered_stone()
    for row in sorted(visible, reverse=True):
        jam = session.jam_at(row)
        progress = session.stone_progress(row, now)
        height = session.stone_carried_height(row, progress, now)
        draw_stone_landing(jam, progress, guide_stone == row)
        draw_jammed_stone(jam, progress, height, row in available, row in available and grabbed_stone is None)

    if session.test_at is not None:
        age = now - session.test_at
        separation = 1. - smooth(age / .15) * (1. - smooth((age - TEST_SECONDS + .15) / .15))
        draw_work_hand(view, plate_contact(stroke), separation)
    elif session.held_row is not None:
        row = session.held_row
        draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                       1. - smooth((now - session.grabbed_at) / .13))
    elif support is not None:
        draw_work_hand(view, handle_contact(support, session.handle_slide(support, now)), 0.)
    elif session.released is not None:
        row, _, released_at = session.released
        if now - released_at < .19:
            draw_work_hand(view, handle_contact(row, session.handle_slide(row, now)),
                           smooth((now - released_at) / .19))
    if grabbed_stone is not None:
        draw_stone_hand(view, session, grabbed_stone, now, 1. - smooth((now - session.stone_grab[2]) / .13))
    elif session.stone_return is not None and session.test_at is None:
        row, _, released_at = session.stone_return
        if now - released_at < .19:
            draw_stone_hand(view, session, row, now, smooth((now - released_at) / .19))

    if guide_row is not None:
        start_x, y = handle_contact(guide_row)
        end_x, _ = handle_contact(guide_row, HANDLE_TRAVEL)
        progress = session.handle_slide(guide_row, now) / HANDLE_TRAVEL
        draw_drag_guide((start_x - 29, y + 37), (end_x - 29, y + 37), progress)
    elif guide_stone is not None:
        jam = session.jam_at(guide_stone)
        start_x, start_y = jam.contact()
        end_x, end_y = jam.contact(1.)
        draw_drag_guide((start_x + 37, start_y), (end_x + 37, end_y), session.stone_progress(guide_stone, now))

    draw_work_frame(view, session, "가시 발판 수리", repair_hint(session, now, available, grabbed_stone),
                    room_return=room_return)


def draw_stone_hand(view, session, row, now, separation):
    progress = session.stone_progress(row, now)
    height = session.stone_carried_height(row, progress, now)
    draw_work_hand(view, session.jam_at(row).contact(progress, height), separation, side=0)


def repair_hint(session, now, available, grabbed_stone):
    if session.completed_at is not None:
        return "세 줄이 함께 움직여요. 가동 장치에서 함정을 작동시키세요."
    if session.test_at is not None:
        return "발판을 눌렀어요. 세 줄의 움직임을 비교하세요."
    if session.repaired:
        return "돌을 함정 밖에 내려놓았어요. 시험 발판을 다시 눌러 세 줄을 확인하세요."
    if grabbed_stone is not None:
        return ("턱을 넘겼어요. 마우스를 놓아 밖에 내려놓으세요."
                if session.stone_progress(grabbed_stone, now) >= RELEASE_THRESHOLD
                else "돌을 잡은 채 턱 너머 바닥까지 당기세요.")
    if len(available) > 1:
        return "손잡이 하나가 두 줄을 받쳤어요. 드러난 돌을 하나씩 밖으로 당기세요."
    if available:
        return "가시판을 받쳤어요. 느슨해진 돌을 잡아 함정 밖으로 당기세요."
    if session.held_row is not None:
        return ("가시판을 받쳤어요. 마우스를 놓으세요."
                if session.handle_slide(session.held_row, now) >= HANDLE_TRAVEL * RELEASE_THRESHOLD
                else "손잡이를 잡은 채 화살표를 따라 왼쪽으로 미세요.")
    if session.diagnosed:
        if any(jam.row != jam.handle and jam.row not in session.removed for jam in session.jams):
            return "멈춘 줄에서 연결 막대를 따라 받침 손잡이를 찾으세요."
        return "안 올라온 줄의 손잡이를 잡고 왼쪽으로 드래그하세요."
    return "시험 발판을 클릭해 움직임을 확인하세요."


def draw_work_hand(view, point, separation, *, side=1):
    draw_arm(view, side, point, 1.8, separation, gloves=False)
    draw_arm(view, side, point, 1.8, separation, gloves=True)
