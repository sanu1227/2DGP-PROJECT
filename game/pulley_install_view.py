"""정비실 함정 덮개를 들어 올리는 도르래 배치 작업."""

from ctypes import c_int
from dataclasses import dataclass, field, replace
from functools import cache, cached_property
from math import cos, hypot, pi, sin

from PIL import Image, ImageDraw
import pico2d.pico2d as p

from game.front_end import Button
from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, EYE, FOCAL, HORIZON, TEAL, UV_QUAD, polygon, texture_regions
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.pulley_hands import draw_arm, draw_arms
from game.trap_work_view import draw_work_frame
from game.worker_animation import smooth


NARROW, WIDE = "narrow", "wide"
PARTS = (NARROW, WIDE)
RADII = {NARROW: .17, WIDE: .25, "fixed": .19}
PITCH, FOCAL_LENGTH = -.18, FOCAL * .64
PROJECTOR = Camera((0, 0), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
TURN_ANGLE = pi / 4
GRAB_SECONDS, TURN_SECONDS, SEAT_SECONDS = .16, .15, .24
REACH_SECONDS, RELEASE_SECONDS = .13, .22
BEAM_HEIGHT = 1.78
HANDLE_TRAVEL = .43
PULL_THRESHOLD, BLOCKED_STROKE = .93, .46
HANDLE_RETURN_SECONDS, LATCH_SECONDS = .28, .17
SNAP_RADIUS = 58
LID_ART = "workbench_v1/pulley_trap_lid.png"


def camera_space(point):
    x, z, height = point
    return PROJECTOR.space((x, -z, height))


def project(point):
    return PROJECTOR.screen(camera_space(point))


def point_at_depth(screen, depth):
    x, y = screen
    view_height = (y - HORIZON) * depth / FOCAL_LENGTH
    return ((x - WIDTH / 2) * depth / FOCAL_LENGTH,
            depth * cos(PITCH) - view_height * sin(PITCH),
            EYE + view_height * cos(PITCH) + depth * sin(PITCH))


def pulley_size(point, radius):
    x, z, height = point
    left, right = project((x - radius, z, height))[0], project((x + radius, z, height))[0]
    top, bottom = project((x, z, height + radius))[1], project((x, z, height - radius))[1]
    return right - left, top - bottom


ROPE_TRACE = (255, 220, 133)
CHAIN_TRACE = (188, 232, 242)


@dataclass(frozen=True)
class PulleyLayout:
    upper: tuple[float, float, float] = (.02, 2.55, .92)
    lower: tuple[float, float, float] = (-.33, 1.98, .63)
    wall: tuple[float, float, float] = (1.02, 2.58, .94)
    fixed: tuple[float, float, float] = (.43, 3.05, 1.44)
    handle: tuple[float, float, float] = (.68, 1.62, .51)
    turns: tuple[int, int, int] = (1, 0, -1)
    wide_above: bool = False
    wide_at_back: bool = False

    @cached_property
    def axles(self):
        return {"upper": self.upper, "lower": self.lower, "wall": self.wall}

    @cached_property
    def slots(self):
        return {slot: tuple(map(round, project(point))) for slot, point in self.axles.items()}

    @cached_property
    def slot_turns(self):
        return dict(zip(self.axles, self.turns))

    @cached_property
    def shelf(self):
        parts = reversed(PARTS) if self.wide_at_back else PARTS
        return dict(zip(parts, ((1.37, 2.19, .59), (1.18, 1.27, .67))))

    @cached_property
    def part_home(self):
        return {part: tuple(map(round, project(point))) for part, point in self.shelf.items()}

    @cached_property
    def solution(self):
        return {"upper": WIDE, "lower": NARROW} if self.wide_above else {"upper": NARROW, "lower": WIDE}

    @cached_property
    def pull(self):
        x, y = map(round, project(self.handle))
        return Button("pull_handle", "", (x - 27, y - 27, x + 27, y + 27))

    @cached_property
    def pull_pixels(self):
        return project(self.handle)[1] - project(raised(self.handle, -HANDLE_TRAVEL))[1]

    def closest_slot(self, point):
        x, y = point
        return min((hypot(x - sx, y - sy), slot) for slot, (sx, sy) in self.slots.items())

    def mount_at(self, point):
        if point is None:
            return None
        distance, slot = self.closest_slot(point)
        return slot if distance <= SNAP_RADIUS else None


DEFAULT_LAYOUT = PulleyLayout()
SHELF_TURNS = {NARROW: -1, WIDE: 1}
ROOM_LAYOUTS = {
    "stage_02": (replace(DEFAULT_LAYOUT, upper=(.09, 2.58, 1.02), lower=(-.40, 1.98, .57),
                         fixed=(.55, 2.99, 1.48), wall=(.96, 2.68, .76), turns=(-1, 0, 1),
                         wide_above=True, wide_at_back=True),),
    "stage_03": (
        replace(DEFAULT_LAYOUT, upper=(.04, 2.76, 1.12), lower=(-.41, 2.17, .62),
                fixed=(.51, 3.05, 1.51), handle=(.61, 1.55, .59), turns=(0, -1, 1)),
        replace(DEFAULT_LAYOUT, upper=(.16, 2.50, .97), lower=(-.28, 1.84, .50),
                fixed=(.61, 2.93, 1.42), handle=(.76, 1.65, .55), turns=(0, 1, -1),
                wide_above=True, wide_at_back=True),
    ),
    "stage_04": (replace(DEFAULT_LAYOUT, upper=(-.04, 2.42, 1.08), lower=(-.47, 1.87, .67),
                         fixed=(.40, 2.98, 1.48), wall=(1.05, 2.72, 1.13), turns=(-1, 1, 0)),),
    "stage_05": (replace(DEFAULT_LAYOUT, upper=(.20, 2.69, 1.05), lower=(-.23, 2.05, .52),
                         fixed=(.66, 3.08, 1.52), handle=(.77, 1.74, .47), turns=(1, -1, 0),
                         wide_above=True),),
    "stage_06": (replace(DEFAULT_LAYOUT, upper=(.13, 2.61, .88), lower=(-.29, 1.90, .59),
                         fixed=(.57, 2.95, 1.49), handle=(.57, 1.51, .48), turns=(-1, 0, 1),
                         wide_at_back=True),),
    "stage_07": (replace(DEFAULT_LAYOUT, upper=(.01, 2.71, 1.05), lower=(-.43, 2.12, .56),
                         fixed=(.48, 3.10, 1.54), wall=(1.01, 2.56, .75), turns=(0, 1, -1),
                         wide_above=True),),
    "stage_08": (replace(DEFAULT_LAYOUT, upper=(.11, 2.48, 1.13), lower=(-.37, 1.82, .61),
                         fixed=(.62, 3.02, 1.51), wall=(1.06, 2.71, 1.14), handle=(.75, 1.59, .52),
                         turns=(1, -1, 0), wide_at_back=True),),
}


@dataclass
class TrapInstallView:
    target: Pos
    pointer: tuple[int, int] | None = None
    completed_at: float | None = None
    placed: dict[str, str] = field(default_factory=dict)
    held: str | None = None
    held_at: float = 0.
    held_turn: int = 0
    turning_from: float = 0.
    turned_at: float = 0.
    misaligned: str | None = None
    seating: tuple[str, tuple[float, float, float], float] | None = None
    handle_start_y: int | None = None
    handle_grabbed_at: float = 0.
    handle_released_at: float | None = None
    handle_released_stroke: float = 0.
    latched_at: float | None = None
    layout: PulleyLayout = DEFAULT_LAYOUT

    @classmethod
    def open(cls, level, target):
        layouts = ROOM_LAYOUTS.get(level.id, (DEFAULT_LAYOUT,))
        index = sorted(level.traps).index(target)
        return cls(target, layout=layouts[index % len(layouts)])

    def slot_of(self, part):
        return next((slot for slot, installed in self.placed.items() if installed == part), None)

    def position(self, part):
        if part == self.held:
            return self.pointer
        slot = self.slot_of(part)
        return self.layout.slots[slot] if slot else self.layout.part_home[part]

    def handle_busy(self, now):
        return (self.handle_start_y is not None or self.latched_at is not None or
                (self.handle_released_at is not None and now < self.handle_released_at + HANDLE_RETURN_SECONDS))

    def grab(self, point, now):
        self.pointer = point
        if self.held is not None or self.handle_busy(now) or self.completed_at is not None:
            return False
        for part in PARTS:
            x, y = self.position(part)
            slot = self.slot_of(part)
            axle = self.layout.axles[slot] if slot else self.layout.shelf[part]
            radius = max(pulley_size(axle, RADII[part])) * .5
            if hypot(point[0] - x, point[1] - y) <= radius + 12:
                self.held = part
                self.held_at = self.turned_at = now
                self.held_turn = self.layout.slot_turns[slot] if slot else SHELF_TURNS[part]
                self.turning_from = self.held_turn * TURN_ANGLE
                self.misaligned = None
                return True
        return False

    def hovered_slot(self):
        return self.layout.mount_at(self.pointer) if self.held is not None else None

    def fits_axis(self, slot):
        return (self.held_turn - self.layout.slot_turns[slot]) % 4 == 0

    def turn(self, steps, now):
        if self.held is not None and steps:
            self.turning_from = self.held_angle(now)
            self.held_turn += steps
            self.turned_at = now

    def held_angle(self, now):
        mix = smooth((now - self.turned_at) / TURN_SECONDS)
        return self.turning_from + (self.held_turn * TURN_ANGLE - self.turning_from) * mix

    def held_axle(self, now):
        origin = self.slot_of(self.held)
        start = self.layout.axles[origin] if origin else self.layout.shelf[self.held]
        start_depth = camera_space(start)[2]
        pickup = smooth((now - self.held_at - REACH_SECONDS) / GRAB_SECONDS)
        towards_hand = start_depth * (1. - .30 * pickup)
        distance, slot = self.layout.closest_slot(self.position(self.held))
        approach = pickup * smooth(1. - distance / 132)
        insert_depth = camera_space(self.layout.axles[slot])[2] - .23
        depth = towards_hand + (insert_depth - towards_hand) * approach
        screen = tuple(a + (b - a) * pickup for a, b in zip(project(start), self.position(self.held)))
        return point_at_depth(screen, depth)

    def cancel_grab(self):
        if self.held is None:
            return False
        self.held = None
        self.misaligned = None
        return True

    def place(self, point, now):
        self.pointer = point
        if self.held is None:
            return None
        part = self.held
        destination = self.hovered_slot()
        origin = self.slot_of(part)
        if destination is None:
            if point[0] < 1040:
                return False
            if origin is not None:
                del self.placed[origin]
            return self.cancel_grab()
        if not self.fits_axis(destination):
            self.misaligned = destination
            return False
        from_axle = self.held_axle(now)
        self.cancel_grab()
        displaced = self.placed.get(destination)
        if origin is not None:
            del self.placed[origin]
            if displaced is not None:
                self.placed[origin] = displaced
        self.placed[destination] = part
        self.seating = part, from_axle, now
        return True

    def seated_axle(self, part, axle, now):
        if self.seating is None or self.seating[0] != part:
            return axle
        _, origin, started = self.seating
        mix = smooth((now - started) / SEAT_SECONDS)
        return tuple(a + (b - a) * mix for a, b in zip(origin, axle))

    def ready_to_pull(self, now):
        return (self.held is None and len(self.placed) == len(PARTS) and not self.handle_busy(now)
                and (self.seating is None or now >= self.seating[2] + SEAT_SECONDS))

    def load_issue(self):
        if self.placed == self.layout.solution:
            return None
        if "lower" not in self.placed:
            return "missing_lid"
        if "upper" not in self.placed:
            return "missing_upper"
        return "blocked"

    def grab_handle(self, point, now):
        self.pointer = point
        if not self.layout.pull.contains(point) or not self.ready_to_pull(now):
            return False
        self.handle_start_y = point[1]
        self.handle_grabbed_at = now
        self.handle_released_at = None
        return True

    def handle_stroke(self, now):
        if self.handle_start_y is not None:
            limit = 1. if self.load_issue() is None else BLOCKED_STROKE
            return max(0., min(limit, (self.handle_start_y - self.pointer[1]) / self.layout.pull_pixels))
        if self.latched_at is not None:
            return 1.
        if self.handle_released_at is not None:
            backwards = smooth((now - self.handle_released_at) / HANDLE_RETURN_SECONDS)
            return self.handle_released_stroke * (1. - backwards)
        return 0.

    def release_handle(self, point, now):
        if self.handle_start_y is None:
            return None
        self.pointer = point
        stroke = self.handle_stroke(now)
        self.handle_start_y = None
        self.handle_released_at = now
        self.handle_released_stroke = stroke
        if stroke >= PULL_THRESHOLD:
            self.latched_at = now
            return True
        return False if stroke > .025 else None

    def lift(self, now):
        stroke = self.handle_stroke(now)
        issue = self.load_issue()
        if issue is None:
            return min(1., stroke / PULL_THRESHOLD)
        return stroke * .32 if issue == "blocked" else 0.

    def advance(self, now):
        return (self.completed_at is None and self.latched_at is not None
                and now >= self.latched_at + LATCH_SECONDS)


def raised(point, height):
    x, z, y = point
    return x, z, y + height


def face(points, color, texture=None, uv=UV_QUAD):
    polygon(tuple(map(project, points)), color, texture, uv if texture else None)


def top_corners(bounds, height):
    left, near, right, far = bounds
    return ((left, near, height), (right, near, height),
            (right, far, height), (left, far, height))


def draw_box(bounds, bottom, top, color, material=None):
    low, high = top_corners(bounds, bottom), top_corners(bounds, top)
    texture, uv = material if material is not None else (None, UV_QUAD)
    shade = tuple(round(channel * .58) for channel in color)
    if bounds[0] > 0:
        face((low[3], low[0], high[0], high[3]), shade, texture, uv)
    elif bounds[2] < 0:
        face((low[1], low[2], high[2], high[1]), shade, texture, uv)
    face((low[0], low[1], high[1], high[0]), tuple(round(value * .77) for value in color), texture, uv)
    face(high, color, texture, uv)
    for start, end in ((high[0], high[1]), (high[1], high[2]), (high[3], high[0])):
        p.draw_line(*project(start), *project(end), *color)


def material_region(view, game, name):
    atlas, x, y, width, height = texture_regions(view, game.level.id)[name]
    return atlas, tuple((x + width * u, y + height * v) for u, v in UV_QUAD)


def opening_face(points, opening, color, material=None):
    """구멍 아래쪽 면이 바닥 테두리 밖에 그려지지 않도록 자른다."""
    texture, coordinates = material if material is not None else (None, UV_QUAD)
    visible = [(*project(point), *uv) for point, uv in zip(points, coordinates)]
    for (ax, ay), (bx, by) in zip(opening, opening[1:] + opening[:1]):
        if not visible:
            return
        clipped = []
        previous = visible[-1]
        x0, y0 = previous[:2]
        d0 = (bx - ax) * (y0 - ay) - (by - ay) * (x0 - ax)
        for current in visible:
            x1, y1 = current[:2]
            d1 = (bx - ax) * (y1 - ay) - (by - ay) * (x1 - ax)
            if (d0 >= 0) != (d1 >= 0):
                fraction = d0 / (d0 - d1)
                clipped.append(tuple(a + (b - a) * fraction for a, b in zip(previous, current)))
            if d1 >= 0:
                clipped.append(current)
            previous, d0 = current, d1
        visible = clipped
    if len(visible) >= 3:
        polygon([point[:2] for point in visible], color, texture, [point[2:] for point in visible] if texture else None)


def draw_floor_trap(view, lift, stone, lower):
    border = (-.59, 1.31, .48, 2.74)
    opening = (-.49, 1.42, .38, 2.61)
    left, near, right, far = border
    il, iz, ir, ifar = opening
    for bounds in ((left, near, il, far), (ir, near, right, far),
                   (il, near, ir, iz), (il, ifar, ir, far)):
        face(top_corners(bounds, .009), (184, 166, 145), *stone)
    trim = (-.525, 1.385, .415, 2.646)
    face(top_corners(trim, .012), (75, 61, 49))
    top_edge = top_corners(opening, .013)
    silhouette = tuple(map(project, top_edge))
    polygon(silhouette, (34, 30, 28))
    pit_floor = top_corners(opening, -.23)
    opening_face(pit_floor, silhouette, (101, 88, 74), stone)
    for start, end, color in ((3, 2, (136, 119, 102)), (0, 3, (111, 95, 80)), (2, 1, (124, 106, 90))):
        wall = (pit_floor[start], pit_floor[end], top_edge[end], top_edge[start])
        opening_face(wall, silhouette, color, stone)
    for z in (1.74, 2.05, 2.36):
        opening_face(top_corners((-.42, z, .31, z + .037), -.205), silhouette, (113, 91, 65))
    for x in (-.45, .34):
        opening_face(top_corners((x - .02, 1.46, x + .02, 2.57), -.11), silhouette, (121, 99, 73))
    for x in (-.507, .397):
        for z in (1.404, 2.626):
            sx, sy = project((x, z, .013))
            p.draw_circle(sx, sy, 3 if z < 2 else 2, 161, 127, 84, filled=True)

    cover = (-.486, 1.425, .376, 2.604)
    lid_top = .025 + .38 * lift
    lid = view.field_art.image(LID_ART)
    if lift > .08:
        draw_box(cover, lid_top - .055, lid_top, (117, 97, 73))
    else:
        face(top_corners(cover, lid_top), (117, 97, 73))
    draw_mapped_texture(lid.texture, (224, 210, 191),
                        lambda u, v: (-.483 + .858 * u, 2.600 - 1.171 * v, lid_top + .002))
    return lower[0], lower[1], lid_top + .036


def draw_workshop_hardware(view, game, lift, layout):
    stone = material_region(view, game, "wall")
    wood = material_region(view, game, "floor")
    lid_eye = draw_floor_trap(view, lift, stone, layout.lower)
    for x in (.93, 1.44):
        draw_box((x, 1.20, x + .05, 1.29), .02, .40, (118, 92, 69), wood)
    draw_box((.88, 1.15, 1.54, 2.52), .33, .41, (166, 131, 98), wood)
    for x in (-1.16, 1.04):
        draw_box((x, 2.90, x + .12, 3.15), 1.66, 2.13, (113, 99, 83), stone)
    draw_box((-1.18, 2.92, 1.17, 3.13), BEAM_HEIGHT, BEAM_HEIGHT + .13, (147, 123, 97), wood)
    for x in (-1.08, 1.06):
        sx, sy = project((x, 2.915, BEAM_HEIGHT + .057))
        p.draw_circle(sx, sy, 5, 107, 78, 50, filled=True)
        p.draw_circle(sx - 1, sy + 1, 2, 174, 139, 91, filled=True)
    x, z, h = layout.wall
    draw_box((x + .02, z - .07, x + .30, z + .08), h - .045, h + .045, (99, 88, 78))
    draw_box((x + .25, z - .10, x + .35, z + .12), h - .14, h + .14, (116, 96, 73), stone)
    for screw in (-.098, .098):
        sx, sy = project((x + .277, z - .103, h + screw))
        p.draw_circle(sx, sy, 4, 68, 56, 46, filled=True)
        p.draw_circle(sx - 1, sy + 1, 2, 166, 138, 101, filled=True)
    return lid_eye


def draw_trap_install_view(view, game, session, *, room_return=False):
    now = view.now()
    lift = session.lift(now)
    x, y = session.target
    camera = Camera((x, y + .74), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
    view.inspection_backdrop.draw(camera, view, game)
    layout = session.layout
    lid_eye = draw_workshop_hardware(view, game, lift, layout)
    axles = {
        "upper": raised(layout.upper, .17 * lift),
        "lower": raised(layout.lower, .35 * lift),
        "wall": layout.wall,
    }
    selected = session.hovered_slot()
    focus = layout.mount_at(session.pointer) if not session.handle_busy(now) else None
    stroke = session.handle_stroke(now)
    handle, drive, branch = draw_rigging(session, axles, lid_eye, now, stroke)
    grip = gripping_part(session, axles, now)
    handled = grip[0] if grip is not None else None
    draw_pulley(view, "fixed", layout.fixed, 0., -2.6 * lift)
    for slot, point in axles.items():
        part = session.placed.get(slot)
        yaw = layout.slot_turns[slot] * TURN_ANGLE
        if part is not None and part != session.held:
            if part == handled:
                continue
            spin = lift * (1.7 if slot == "lower" else 3.) if slot != "wall" else stroke * 2.8
            draw_pulley(view, part, session.seated_axle(part, point, now), yaw,
                        spin)
        else:
            aligned = selected == slot and session.fits_axis(slot)
            blocked = session.misaligned == slot or (selected == slot and not aligned)
            expected = layout.solution.get(slot)
            draw_mount(point, yaw, expected == WIDE, aligned, blocked,
                       clearance=RADII[expected] if expected and layout is not DEFAULT_LAYOUT else None)

    draw_rigging_trace(session, axles, lid_eye, focus, stroke, drive, branch)
    for part in PARTS:
        if part != session.held and session.slot_of(part) is None:
            draw_pulley(view, part, layout.shelf[part], SHELF_TURNS[part] * TURN_ANGLE)
    if grip is not None:
        part, axle, yaw, separation, spin = grip
        contacts = grip_contacts(axle, RADII[part], yaw)
        if part == NARROW:
            contacts = None, contacts[1]
        depth = camera_space(axle)[2]
        draw_arms(view, contacts, depth, separation, gloves=False)
        draw_pulley(view, part, axle, yaw, spin)
        draw_arms(view, contacts, depth, separation, gloves=True)

    reach = handle_hand_reach(session, now)
    if reach is not None:
        contact, depth = project(handle), camera_space(handle)[2]
        draw_arm(view, 1, contact, depth, reach, gloves=False)
        draw_arm(view, 1, contact, depth, reach, gloves=True)

    if session.completed_at is not None:
        if game.level.traps - game.state.installed:
            hint = "덮개가 열렸어요. 남은 함정도 설치하세요."
        elif game.level.wall_levers:
            hint = "덮개가 열렸어요. 1인칭에서 벽면의 가동 장치를 찾아보세요."
        else:
            hint = "덮개가 열렸어요. 레버에서 함정을 가동하세요."
    elif session.latched_at is not None:
        hint = "덮개 걸쇠가 물렸어요."
    elif session.handle_start_y is not None:
        if stroke >= PULL_THRESHOLD:
            hint = "끝까지 당겼어요. 손을 놓아 덮개를 고정하세요."
        else:
            hint = "손잡이를 잡은 채 아래로 끝까지 당기세요."
    elif session.held is not None:
        hint = "Q/E로 도르래를 돌리고, 클릭해서 끼우세요. 우클릭으로 내려놓을 수 있어요."
    elif len(session.placed) == len(PARTS):
        hint = "줄 손잡이를 마우스로 잡고 아래로 드래그하세요."
    else:
        hint = "오른쪽 작업대의 도르래를 클릭해서 집으세요."
    draw_work_frame(view, session, "함정 도르래 설치", hint, room_return=room_return)


def gripping_part(session, axles, now):
    if handle_hand_reach(session, now) is not None:
        return None
    if session.held is not None:
        reach = 1. - smooth((now - session.held_at) / REACH_SECONDS)
        return session.held, session.held_axle(now), session.held_angle(now), reach, 0.
    if session.seating is None:
        return None
    part, _, started = session.seating
    retreat = smooth((now - started - SEAT_SECONDS * .72) / RELEASE_SECONDS)
    slot = session.slot_of(part)
    if slot is None or retreat >= 1.:
        return None
    axle = session.seated_axle(part, axles[slot], now)
    spin = session.lift(now) * (1.7 if slot == "lower" else 3.)
    return part, axle, session.layout.slot_turns[slot] * TURN_ANGLE, retreat, spin


def handle_hand_reach(session, now):
    if session.handle_start_y is not None:
        return 1. - smooth((now - session.handle_grabbed_at) / REACH_SECONDS)
    if session.handle_released_at is None:
        return None
    retreat = smooth((now - session.handle_released_at) / RELEASE_SECONDS)
    return retreat if retreat < 1. else None


def grip_contacts(axle, radius, yaw):
    x, z, _ = axle
    side = -.23 * max(-1., min(1., (x * sin(yaw) + z * cos(yaw)) / .4))
    turn = .19 * sin(2 * yaw)
    contacts = sorted(project(wheel_point(axle, yaw, radius * cos(angle), radius * sin(angle), offset * radius))
                      for angle in (pi + .22 + turn, 2 * pi - .24 + turn)
                      for offset in (side - .16, side + .16))
    left, right = contacts[0], contacts[-1]
    # 옆면이 보일 때도 양손 높이가 갑자기 뒤바뀌지 않게 한다.
    gap = right[0] - left[0]
    center = (left[1] + right[1]) * .5
    bend = smooth(gap / 39)
    return ((left[0], center + (left[1] - center) * bend),
            (right[0], center + (right[1] - center) * bend))


def draw_rigging(session, axles, lid_eye, now, stroke):
    layout = session.layout
    fx, fz, fy = layout.fixed
    ux, uz, uy = axles["upper"]
    lx, lz, ly = axles["lower"]
    fixed_left = (fx - RADII["fixed"], fz, fy)
    grip = raised(layout.handle, -HANDLE_TRAVEL * stroke)
    draw_rope(((fx, 3.02, BEAM_HEIGHT), layout.fixed), lit=False)
    upper = session.placed.get("upper")
    lower = session.placed.get("lower")
    guide = session.placed.get("wall")
    upper_active = upper is not None and upper != session.held
    lower_active = lower is not None and lower != session.held
    if upper_active:
        radius = RADII[upper]
        drive = pulley_rope(axles["upper"], radius, (ux - radius, 3.02, BEAM_HEIGHT), fixed_left,
                            yaw=layout.slot_turns["upper"] * TURN_ANGLE)
    else:
        drive = ((ux + .08, uz - .04, uy + .09), (ux + .10, uz + .07, uy + .15), fixed_left)
    if guide is not None and guide != session.held:
        wall_axis = axles["wall"]
        angle = layout.slot_turns["wall"] * TURN_ANGLE
        guide_left = wheel_point(wall_axis, angle, -(RADII[guide] + .013), 0., 0.)
        drive += pulley_rope(layout.fixed, RADII["fixed"], fixed_left, guide_left, below=False)[1:]
        drive += pulley_rope(wall_axis, RADII[guide], guide_left, grip, yaw=angle)[1:]
    else:
        drive += pulley_rope(layout.fixed, RADII["fixed"], fixed_left, grip, below=False)[1:]
    if lower_active:
        radius = RADII[lower]
        branch = pulley_rope(axles["lower"], radius, (lx - radius, 3.02, BEAM_HEIGHT), axles["upper"],
                             yaw=layout.slot_turns["lower"] * TURN_ANGLE)
    else:
        branch = ((lx + .18, lz, ly + .16), axles["upper"])
    draw_rope(drive)
    draw_rope(branch, lit=lower_active)
    draw_chain(axles["lower"], lid_eye)
    draw_eye(lid_eye, .068, False)
    hovered = session.pointer is not None and layout.pull.contains(session.pointer) and session.ready_to_pull(now)
    draw_eye(grip, .073, hovered)
    return grip, drive, branch


def traced_sections(focus, pulling, placed, held=None):
    """현재 장착된 도르래를 거쳐 이어지는 줄과 사슬만 표시한다."""
    upper, lower, wall = (placed.get(slot) for slot in ("upper", "lower", "wall"))
    has_upper = upper is not None and upper != held
    has_lower = lower is not None and lower != held
    has_guide = wall is not None and wall != held
    from_handle = pulling or focus == "upper" or (focus == "wall" and has_guide)
    load_route = has_lower and (focus == "lower" or (from_handle and has_upper))
    return from_handle or (load_route and has_upper), focus == "upper" or load_route, focus == "lower" or load_route


def draw_rigging_trace(session, axles, lid_eye, focus, stroke, drive, branch):
    show_drive, show_branch, show_chain = traced_sections(focus, stroke > .03, session.placed, session.held)
    if show_drive:
        draw_trace(drive, ROPE_TRACE)
    if show_branch:
        draw_trace(branch, ROPE_TRACE)
    if show_chain:
        draw_trace((axles["lower"], lid_eye), CHAIN_TRACE)
        draw_chain(axles["lower"], lid_eye, traced=True)
    if focus is not None:
        draw_trace_end(axles[focus], CHAIN_TRACE if focus == "lower" else ROPE_TRACE, radius=9)


def draw_trace(points, color):
    projected = tuple(map(project, points))
    # 화면 위에서 폭을 유지해 멀리 있는 줄도 배경과 분리되게 한다.
    segments = []
    for (x1, y1), (x2, y2) in zip(projected, projected[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = hypot(dx, dy)
        if length > .1:
            segments.append((x1, y1, x2, y2, -dy / length, dx / length))
    for radius, shade in ((5, (37, 28, 25)), (2, color)):
        for x1, y1, x2, y2, nx, ny in segments:
            for offset in range(-radius, radius + 1):
                p.draw_line(x1 + nx * offset, y1 + ny * offset,
                            x2 + nx * offset, y2 + ny * offset, *shade)
        for x, y in projected[1:-1]:
            p.draw_circle(x, y, radius, *shade, filled=True)
    for endpoint in (points[0], points[-1]):
        draw_trace_end(endpoint, color)


def draw_trace_end(point, color, radius=7):
    x, y = project(point)
    p.draw_circle(x, y, radius + 3, 34, 28, 29, filled=True)
    p.draw_circle(x, y, radius, *color, filled=True)
    p.draw_circle(x, y, radius - 3, 50, 40, 34, filled=True)


def draw_chain(start, end, traced=False):
    x1, y1 = project(start)
    x2, y2 = project(end)
    count = max(2, round(hypot(x2 - x1, y2 - y1) / 9))
    link = CHAIN_TRACE if traced else (132, 120, 108)
    for i in range(1 if traced else 0, count if traced else count + 1):
        mix = i / count
        x, y = x1 + (x2 - x1) * mix, y1 + (y2 - y1) * mix
        p.draw_circle(x, y, 5, 39, 32, 29, filled=True)
        if i % 2:
            p.draw_line(x - 1, y - 4, x, y + 5, *link)
        else:
            p.draw_circle(x, y, 4, *link)


def draw_rope(points, *, lit=True):
    base = (163, 118, 77) if lit else (102, 78, 57)
    edge = (222, 173, 105) if lit else (150, 116, 81)
    for first, second in zip(points, points[1:]):
        x1, y1 = project(first)
        x2, y2 = project(second)
        width = 3 if (first[1] + second[1]) / 2 < 2.4 else 2
        for offset in range(-width, width + 1):
            p.draw_line(x1 + offset, y1, x2 + offset, y2, 44, 29, 23)
        for offset in (-1, 0, 1):
            p.draw_line(x1 + offset, y1, x2 + offset, y2, *base)
        p.draw_line(x1 - 1, y1, x2 - 1, y2, *edge)


def pulley_rope(point, radius, start, end, *, below=True, yaw=0.):
    radius += .013
    sign = -1 if below else 1
    arc = tuple(wheel_point(point, yaw, -radius * cos(pi * i / 16), sign * radius * sin(pi * i / 16), 0.)
                for i in range(17))
    return (start, *arc, end)


def draw_eye(point, radius, highlight):
    x, y = project(point)
    w, h = pulley_size(point, radius)
    rim = TEAL if highlight else (176, 135, 85)
    r = max(6, round(min(w, h) / 2))
    p.draw_circle(x + 2, y - 3, r + 3, 31, 25, 24, filled=True)
    p.draw_circle(x, y, r, *rim, filled=True)
    p.draw_circle(x + 1, y - 1, r - 4, 51, 40, 36, filled=True)
    p.draw_line(x - r * .55, y + r * .67, x + r * .23, y + r * .88, 228, 182, 114)


@cache
def pulley_bitmap(part):
    size, center = 192, 96
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    metal = (102, 132, 145) if part == WIDE else (173, 124, 74)
    for inset, color, shift in (
        (8, (28, 25, 26), (4, 4)), (10, (60, 53, 51), (3, 3)),
        (12, metal, (0, 0)), (17, (65, 55, 50), (0, 0)), (22, metal, (0, 0)),
        (27, (49, 48, 51), (0, 0)), (32, (27, 27, 30), (0, 0)),
    ):
        dx, dy = shift
        draw.ellipse((inset + dx, inset + dy, size - inset + dx, size - inset + dy),
                     fill=color + (255,))
    draw.arc((11, 11, size - 11, size - 11), 193, 309, fill=(224, 183, 127, 255), width=3)
    upper = tuple(min(255, color + 52) for color in metal) + (255,)
    for spoke in range(5):
        angle = .32 + spoke * 2 * pi / 5
        dx, dy = cos(angle), sin(angle)
        outer = (center + dx * 66, center + dy * 66)
        points = ((center + dy * 10, center - dx * 10),
                  (outer[0] + dy * 9, outer[1] - dx * 9),
                  (outer[0] - dy * 9, outer[1] + dx * 9),
                  (center - dy * 10, center + dx * 10))
        draw.polygon(points, fill=metal + (255,))
        draw.line(points[:2], fill=upper, width=2)
        draw.line(points[2:], fill=(58, 49, 44, 255), width=4)
    for radius, color in ((26, (44, 34, 31)), (22, (159, 119, 76)), (16, (77, 61, 53)), (9, (203, 161, 104))):
        box = (center - radius, center - radius, center + radius, center + radius)
        draw.ellipse(box, fill=color + (255,))
    draw.arc((75, 75, 117, 117), 180, 320, fill=(231, 187, 124, 255), width=3)
    return image


RIM_STEPS = tuple((cos(i * 2 * pi / 20), sin(i * 2 * pi / 20)) for i in range(21))
FACE_DIVISIONS = 5
FACE_GRID = tuple((x / FACE_DIVISIONS, y / FACE_DIVISIONS)
                  for y in range(FACE_DIVISIONS + 1) for x in range(FACE_DIVISIONS + 1))


@cache
def face_mesh_indices():
    stride = FACE_DIVISIONS + 1
    indices = []
    for y in range(FACE_DIVISIONS):
        for x in range(FACE_DIVISIONS):
            top = y * stride + x
            bottom = top + stride
            indices.extend((top, bottom, top + 1, top + 1, bottom, bottom + 1))
    return (c_int * len(indices))(*indices)


def wheel_point(point, yaw, horizontal, vertical, axle):
    x, z, y = point
    c, s = cos(yaw), sin(yaw)
    return x + c * horizontal + s * axle, z - s * horizontal + c * axle, y + vertical


def wheel_ring(point, yaw, radius, axle):
    return tuple(wheel_point(point, yaw, radius * x, radius * y, axle) for x, y in RIM_STEPS)


def draw_mount(point, yaw, reinforced, aligned, blocked, *, clearance=None):
    color = TEAL if aligned else ((202, 143, 81) if blocked else (157, 119, 79))
    radius = .104 if reinforced else .079
    if clearance is not None:
        # 바퀴 가장자리를 받치는 두 금속 턱의 간격이 맞는 바퀴 크기를 보여 준다.
        for side in (-1, 1):
            inner = side * (clearance + .018)
            outer = inner + side * .032
            face(tuple(wheel_point(point, yaw, x, y, .048)
                       for x, y in ((inner, -.054), (outer, -.054), (outer, .054), (inner, .054))),
                 (150, 118, 85))
    near = wheel_ring(point, yaw, radius, -.083)
    back = wheel_ring(point, yaw, radius * 1.1, .045)
    face(back[:-1], (81, 58, 42))
    for i in range(len(RIM_STEPS) - 1):
        face((near[i], near[i + 1], back[i + 1], back[i]), (101, 75, 53))
    face(near[:-1], color)
    face(wheel_ring(point, yaw, radius * .57, -.084)[:-1], (41, 32, 31))
    pin_back = wheel_point(point, yaw, 0., 0., -.086)
    pin_tip = wheel_point(point, yaw, 0., 0., -.25)
    x1, y1 = project(pin_back)
    x2, y2 = project(pin_tip)
    for offset in range(-3, 4):
        p.draw_line(x1 + offset, y1, x2 + offset, y2, *color)
    face(wheel_ring(point, yaw, .026, -.251)[:-1], (207, 169, 117))


def draw_pulley(view, part, point, yaw, spin=0.):
    radius = RADII[part]
    half = radius * .28
    layers = ((-half, radius), (-half * .55, radius), (-half * .30, radius * .83),
              (half * .30, radius * .83), (half * .55, radius), (half, radius))
    rings = [wheel_ring(point, yaw, r, offset) for offset, r in layers]
    metal = (118, 146, 158) if part == WIDE else (176, 130, 82)
    x, z, y = point
    facing_x, facing_y = -x * cos(yaw) + z * sin(yaw), EYE - y
    sides = []
    for band, (near, far) in enumerate(zip(rings, rings[1:])):
        for i, ((cx, cy), (nx, ny)) in enumerate(zip(RIM_STEPS, RIM_STEPS[1:])):
            # 카메라에 보이는 원통 표면만 그린 뒤 중심 깊이 순으로 합성한다.
            radial_x, radial_y = (cx + nx) * .5, (cy + ny) * .5
            if facing_x * radial_x + facing_y * radial_y <= 0:
                continue
            quad = (near[i], far[i], far[i + 1], near[i + 1])
            light = (.60 if band == 2 else .81) + radial_y * .19 - radial_x * .12
            shade = tuple(round(channel * light) for channel in metal)
            sides.append((sum(camera_space(vertex)[2] for vertex in quad), quad, shade))
    for _, quad, color in sorted(sides, key=lambda entry: -entry[0]):
        face(quad, color)

    side = -half if x * sin(yaw) + z * cos(yaw) >= 0 else half
    sprite = view.field_art.rgba_image(("pulley", part), pulley_bitmap(part))
    draw_wheel_face(sprite.texture, point, yaw, spin, side, radius * 1.14)
    axle_tip = side + (.055 if side > 0 else -.055)
    stem = wheel_ring(point, yaw, radius * .115, side)
    tip = wheel_ring(point, yaw, radius * .115, axle_tip)
    for i in range(len(RIM_STEPS) - 1):
        face((stem[i], tip[i], tip[i + 1], stem[i + 1]), (131, 95, 58))
    face(tip[:-1], (194, 153, 99))


def draw_wheel_face(texture, point, yaw, spin, side, extent):
    c, s = cos(spin), sin(spin)

    def wheel_texel(u, v):
        x, y = (2 * u - 1) * extent, (1 - 2 * v) * extent
        return wheel_point(point, yaw, x * c - y * s, x * s + y * c, side)

    draw_mapped_texture(texture, (253, 250, 241), wheel_texel)


def draw_mapped_texture(texture, tint, world_point):
    # 작은 면으로 나눠, 카메라에 비스듬한 판도 모서리 사이가 휘지 않게 그린다.
    p.SDL_SetTextureScaleMode(texture, p.SDL_ScaleModeLinear)
    shade = p.SDL_Color(*tint, 255)
    mesh = (p.SDL_Vertex * len(FACE_GRID))()
    for index, (u, v) in enumerate(FACE_GRID):
        sx, sy = project(world_point(u, v))
        mesh[index] = p.SDL_Vertex(p.SDL_FPoint(sx, HEIGHT - 1 - sy), shade, p.SDL_FPoint(u, v))
    indices = face_mesh_indices()
    p.SDL_RenderGeometry(p.renderer, texture, mesh, len(mesh), indices, len(indices))
