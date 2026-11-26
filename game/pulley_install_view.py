"""정비실 함정 덮개를 들어 올리는 도르래 배치 작업."""

from dataclasses import dataclass, field
from functools import cache
from math import cos, hypot, pi, sin

from PIL import Image, ImageDraw
import pico2d.pico2d as p

from game.field_art import ROOT
from game.front_end import Button
from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, FOCAL, TEAL, UV_QUAD, polygon, texture_regions
from game.levels import Pos
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer
from game.trap_work_view import SPRITES, draw_work_frame
from game.worker_animation import smooth


NARROW, WIDE = "narrow", "wide"
PARTS = (NARROW, WIDE)
SOLUTION = {"upper": NARROW, "lower": WIDE}
RADII = {NARROW: .17, WIDE: .25, "fixed": .19}
PITCH, FOCAL_LENGTH = -.37, FOCAL * .64
PROJECTOR = Camera((0, 0), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
SLOT_AXLES = {"upper": (.02, 2.55, 1.07), "lower": (-.33, 1.98, .72)}
SHELF_AXLES = {NARROW: (1.37, 2.19, .59), WIDE: (1.18, 1.27, .67)}
FIXED = (.43, 3.05, 1.44)
BEAM_HEIGHT = 1.78
PULL_HANDLE = (.43 + RADII["fixed"], 3.05, .67)
SNAP_RADIUS = 58
PULL_SECONDS = .64
COVER_BOX = (34, 125, 222, 200)


def project(point):
    x, z, height = point
    return PROJECTOR.screen(PROJECTOR.space((x, -z, height)))


def pulley_size(point, radius):
    x, z, height = point
    left, right = project((x - radius, z, height))[0], project((x + radius, z, height))[0]
    top, bottom = project((x, z, height + radius))[1], project((x, z, height - radius))[1]
    return right - left, top - bottom


PART_HOME = {part: tuple(map(round, project(point))) for part, point in SHELF_AXLES.items()}
SLOTS = {slot: tuple(map(round, project(point))) for slot, point in SLOT_AXLES.items()}
pull_x, pull_y = map(round, project(PULL_HANDLE))
PULL = Button("test_pull", "", (pull_x - 27, pull_y - 27, pull_x + 27, pull_y + 27))


@dataclass
class TrapInstallView:
    target: Pos
    pointer: tuple[int, int] | None = None
    completed_at: float | None = None
    placed: dict[str, str] = field(default_factory=dict)
    held: str | None = None
    offset: tuple[int, int] = (0, 0)
    pulled_at: float | None = None
    test_passed: bool = False

    def slot_of(self, part):
        return next((slot for slot, installed in self.placed.items() if installed == part), None)

    def position(self, part):
        if part == self.held:
            return self.pointer[0] - self.offset[0], self.pointer[1] - self.offset[1]
        slot = self.slot_of(part)
        return SLOTS[slot] if slot else PART_HOME[part]

    def testing(self, now):
        return self.pulled_at is not None and (self.test_passed or now < self.pulled_at + PULL_SECONDS)

    def grab(self, point, now):
        self.pointer = point
        if self.held is not None or self.testing(now) or self.completed_at is not None:
            return False
        for part in PARTS:
            x, y = self.position(part)
            slot = self.slot_of(part)
            axle = SLOT_AXLES[slot] if slot else SHELF_AXLES[part]
            radius = max(pulley_size(axle, RADII[part])) * .5
            if hypot(point[0] - x, point[1] - y) <= radius + 12:
                self.held, self.offset = part, (point[0] - x, point[1] - y)
                self.pulled_at = None
                return True
        return False

    def hovered_slot(self):
        if self.held is None:
            return None
        x, y = self.position(self.held)
        return next((slot for slot, (sx, sy) in SLOTS.items()
                     if hypot(x - sx, y - sy) <= SNAP_RADIUS), None)

    def release(self, point):
        self.pointer = point
        if self.held is None:
            return None
        part = self.held
        destination = self.hovered_slot()
        origin = self.slot_of(part)
        self.held = None
        if destination == origin:
            return destination is not None
        if destination is None:
            if origin and point[0] >= 1040:
                del self.placed[origin]
                return True
            return False
        displaced = self.placed.get(destination)
        if origin is not None:
            del self.placed[origin]
            if displaced is not None:
                self.placed[origin] = displaced
        self.placed[destination] = part
        return True

    def ready_to_pull(self, now):
        return self.held is None and len(self.placed) == len(SLOTS) and not self.testing(now)

    def pull(self, now):
        if not self.ready_to_pull(now):
            return None
        self.pulled_at = now
        self.test_passed = self.placed == SOLUTION
        return self.test_passed

    def lift(self, now):
        if self.pulled_at is None:
            return 0.
        phase = min(1., max(0., (now - self.pulled_at) / PULL_SECONDS))
        if self.test_passed:
            return smooth(phase)
        return .15 * sin(pi * phase) if phase < 1. else 0.

    def advance(self, now):
        return self.completed_at is None and self.pulled_at is not None and self.test_passed and self.lift(now) == 1.


@cache
def lid_bitmap():
    with Image.open(ROOT / SPRITES / "td_trap_installed.png") as image:
        return image.convert("RGBA").crop(COVER_BOX)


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


def draw_workshop_hardware(view, game, lift):
    stone = material_region(view, game, "wall")
    wood = material_region(view, game, "floor")
    ground = (-1.11, 1.22, .43, 2.77)
    with alpha_blend():
        polygon(tuple(map(project, top_corners((-1.18, 1.15, .52, 2.83), .015))),
                (14, 11, 17), alpha=115)
        radial_layer(*project((-.31, 1.41, .01)), 280, 49, (11, 10, 14), 174)
    draw_box(ground, .02, .17, (136, 126, 114), stone)
    face(top_corners((-.98, 1.34, .30, 2.64), .172), (29, 28, 32))
    with alpha_blend():
        radial_layer(*project((-.33, 1.99, .174)), 138, 32, (216, 132, 58), round(60 * lift))
    for x in (-.97, .30):
        draw_box((x - .025, 1.36, x + .025, 2.60), .16, .20, (121, 102, 78))
    cover = (-1.04, 1.27, .38, 2.71)
    lid_top = .24 + .35 * lift
    draw_box(cover, lid_top - .08, lid_top, (123, 120, 111), stone)
    lid = view.field_art.rgba_image("pulley_lid_face", lid_bitmap())
    face(top_corners((-.96, 1.33, .30, 2.65), lid_top + .002), (222, 207, 184), lid.texture)
    for x in (-.98, .32):
        for z in (1.36, 2.62):
            sx, sy = project((x, z, lid_top + .006))
            p.draw_circle(sx, sy, 4 if z < 2 else 3, 174, 138, 87, filled=True)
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
    return -.33, 1.98, lid_top + .035


def draw_trap_install_view(view, game, session):
    now = view.now()
    lift = session.lift(now)
    x, y = session.target
    camera = Camera((x, y + .74), HEADINGS["up"], pitch=PITCH, focal=FOCAL_LENGTH)
    view.inspection_backdrop.draw(camera, view, game)
    lid_eye = draw_workshop_hardware(view, game, lift)
    axles = {
        "upper": raised(SLOT_AXLES["upper"], .17 * lift),
        "lower": raised(SLOT_AXLES["lower"], .35 * lift),
    }
    draw_rigging(session, axles, lift, lid_eye, now)
    selected = session.hovered_slot()
    draw_pulley(view, "fixed", FIXED, -2.6 * lift)
    for slot, point in axles.items():
        part = session.placed.get(slot)
        if part is not None and part != session.held:
            draw_pulley(view, part, point, lift * (1.7 if slot == "lower" else 3.))
        else:
            draw_eye(point, .095 if slot == "lower" else .063, selected == slot)

    for part in PARTS:
        if part != session.held and session.slot_of(part) is None:
            draw_pulley(view, part, SHELF_AXLES[part], 0.)
    if session.held is not None:
        part = session.held
        origin = session.slot_of(part)
        axle = SLOT_AXLES[origin] if origin is not None else SHELF_AXLES[part]
        drop_axle = SLOT_AXLES[selected] if selected is not None else axle
        draw_pulley(view, part, drop_axle, 0., position=session.position(part))

    if session.completed_at is not None:
        hint = "덮개가 열렸어요. 건너편 레버에서 함정을 가동하세요."
    elif session.pulled_at is not None and session.test_passed:
        hint = "덮개가 올라가고 있어요."
    elif session.pulled_at is not None:
        hint = "덮개 쪽 고리가 버티지 못해요. 도르래 자리를 바꿔 보세요."
    elif session.ready_to_pull(now):
        hint = "줄 손잡이를 클릭하거나 E를 눌러 당겨 보세요."
    else:
        hint = "오른쪽 작업대의 도르래를 빈 고리에 하나씩 걸어 보세요."
    draw_work_frame(view, session, "함정 도르래 설치", hint)


def draw_rigging(session, axles, lift, lid_eye, now):
    fx, fz, fy = FIXED
    ux, uz, uy = axles["upper"]
    lx, lz, ly = axles["lower"]
    fixed_left = (fx - RADII["fixed"], fz, fy)
    grip = raised(PULL_HANDLE, -.23 * lift)
    draw_rope(((fx, 3.02, BEAM_HEIGHT), FIXED), lit=False)
    upper = session.placed.get("upper")
    lower = session.placed.get("lower")
    if upper and upper != session.held:
        radius = RADII[upper]
        wrap_rope(axles["upper"], radius, (ux - radius, 3.02, BEAM_HEIGHT), fixed_left)
    else:
        draw_rope((fixed_left, (ux + .10, uz + .07, uy + .15), axles["upper"]), lit=False)
    wrap_rope(FIXED, RADII["fixed"], fixed_left, grip, below=False)
    if lower and lower != session.held:
        radius = RADII[lower]
        wrap_rope(axles["lower"], radius, (lx - radius, 3.02, BEAM_HEIGHT), axles["upper"])
    else:
        draw_rope((axles["upper"], (lx + .18, lz, ly + .16)), lit=False)
    draw_rope((axles["lower"], lid_eye), lit=False)
    draw_eye(lid_eye, .068, False)
    hovered = session.pointer is not None and PULL.contains(session.pointer) and session.ready_to_pull(now)
    draw_eye(grip, .073, hovered)


def draw_rope(points, *, lit=True):
    for first, second in zip(points, points[1:]):
        x1, y1 = project(first)
        x2, y2 = project(second)
        width = 3 if (first[1] + second[1]) / 2 < 2.4 else 2
        for offset in range(-width, width + 1):
            p.draw_line(x1 + offset, y1, x2 + offset, y2, 44, 29, 23)
        for offset in (-1, 0, 1):
            p.draw_line(x1 + offset, y1, x2 + offset, y2, *((163, 118, 77) if lit else (102, 78, 57)))
        p.draw_line(x1 - 1, y1, x2 - 1, y2, *((222, 173, 105) if lit else (150, 116, 81)))


def wrap_rope(point, radius, start, end, *, below=True):
    x, z, y = point
    radius += .013
    sign = -1 if below else 1
    arc = tuple((x - radius * cos(pi * i / 16), z, y + sign * radius * sin(pi * i / 16))
                for i in range(17))
    draw_rope((start, *arc, end))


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


def draw_pulley(view, part, point, angle, *, position=None):
    radius = RADII[part]
    x, y = position if position is not None else project(point)
    width, height = pulley_size(point, radius)
    sprite = view.field_art.rgba_image(("pulley", part), pulley_bitmap(part))
    p.SDL_SetTextureScaleMode(sprite.texture, p.SDL_ScaleModeLinear)
    sprite.rotate_draw(angle, x, y, width * 1.08, height * 1.08)
