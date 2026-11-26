"""정비실 함정 덮개를 들어 올리는 도르래 배치 작업."""

from dataclasses import dataclass, field
from functools import cache
from math import cos, hypot, pi, sin

from PIL import Image
import pico2d.pico2d as p

from game.field_art import ROOT
from game.front_end import Button, bevel
from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, FOCAL, GOLD, TEAL, polygon
from game.levels import Pos
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer
from game.trap_work_view import SPRITES, draw_work_frame
from game.worker_animation import smooth


NARROW, WIDE = "narrow", "wide"
PARTS = (NARROW, WIDE)
PART_HOME = {NARROW: (1250, 630), WIDE: (1250, 362)}
SLOTS = {"upper": (730, 605), "lower": (600, 465)}
SOLUTION = {"upper": NARROW, "lower": WIDE}
RADII = {NARROW: 34, WIDE: 49}
FIXED = (866, 750)
BEAM_Y = 822
PULL = Button("test_pull", "", (875, 411, 940, 495))
SNAP_RADIUS = 65
PULL_SECONDS = .64
PLATE_CENTER = (600, 418)
PLATE_SIZE = 630
COVER_BOX = (21, 117, 235, 210)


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
            if hypot(point[0] - x, point[1] - y) <= RADII[part] + 14:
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
            if origin and point[0] >= 1110:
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


def draw_trap_install_view(view, game, session):
    now = view.now()
    lift = session.lift(now)
    x, y = session.target
    camera = Camera((x, y + .74), HEADINGS["up"], pitch=-.51, focal=FOCAL * .64)
    view.inspection_backdrop.draw(camera, view, game)
    with alpha_blend():
        radial_layer(600, 238, 420, 99, (15, 11, 12), 229)

    bevel((427, BEAM_Y - 12, 963, BEAM_Y + 19), (61, 48, 40), (151, 114, 73))
    for bolt_x in (447, 942):
        p.draw_circle(bolt_x, BEAM_Y + 3, 5, 188, 149, 94, filled=True)

    plate = view.field_art.image(f"{SPRITES}/td_trap_broken.png")
    plate.draw(*PLATE_CENTER, PLATE_SIZE, PLATE_SIZE)
    lid = view.field_art.rgba_image("pulley_lid", lid_bitmap())
    scale = PLATE_SIZE / 256
    lid_y = PLATE_CENTER[1] + (128 - (COVER_BOX[1] + COVER_BOX[3]) / 2) * scale + 78 * lift
    lid.draw(PLATE_CENTER[0], lid_y, lid.w * scale, lid.h * scale)

    centers = {
        "upper": (SLOTS["upper"][0], SLOTS["upper"][1] + 38 * lift),
        "lower": (SLOTS["lower"][0], SLOTS["lower"][1] + 78 * lift),
    }
    draw_rigging(session, centers, lift, lid_y)
    selected = session.hovered_slot()
    for slot, (sx, sy) in centers.items():
        if session.placed.get(slot) is None or session.placed[slot] == session.held or slot == selected:
            draw_hanger(sx, sy, slot == "lower", slot == selected)
    draw_pulley(*FIXED, 39, (144, 114, 74), lift * -2.)

    for part in PARTS:
        draw_shelf(*PART_HOME[part], RADII[part])
    for part in sorted(PARTS, key=lambda part: part == session.held):
        slot = session.slot_of(part)
        x, y = centers[slot] if slot and part != session.held else session.position(part)
        tint = (159, 115, 68) if part == NARROW else (104, 128, 137)
        draw_pulley(x, y, RADII[part], tint, lift * (1.5 if slot == "lower" else 2.5) if slot else 0.)

    if session.completed_at is not None:
        hint = "덮개가 열렸어요. 건너편 레버에서 함정을 가동하세요."
    elif session.pulled_at is not None and session.test_passed:
        hint = "덮개가 올라가고 있어요."
    elif session.pulled_at is not None:
        hint = "덮개 쪽 고리가 버티지 못해요. 도르래 자리를 바꿔 보세요."
    elif session.ready_to_pull(now):
        hint = "오른쪽 줄 손잡이를 클릭하거나 E를 눌러 당겨 보세요."
    else:
        hint = "오른쪽 도르래를 위쪽 연결부와 덮개 고리에 하나씩 걸어 보세요."
    draw_work_frame(view, session, "함정 도르래 설치", hint)


def draw_rigging(session, centers, lift, lid_y):
    fx, fy = FIXED
    ux, uy = centers["upper"]
    lx, ly = centers["lower"]
    grip = (fx + 40, 458 - 49 * lift)
    draw_rope(((fx, BEAM_Y - 9), (fx, fy)), False)
    upper = session.placed.get("upper")
    lower = session.placed.get("lower")
    if upper and upper != session.held:
        radius = RADII[upper] + 2
        wrap_rope(ux, uy, radius, (ux - radius - 10, BEAM_Y - 9), (fx - 39, fy))
    else:
        draw_rope(((fx - 39, fy), (ux + 23, uy + 71)), False)
    wrap_rope(fx, fy, 40, (fx - 40, fy), grip, below=False)
    if lower and lower != session.held:
        radius = RADII[lower] + 2
        wrap_rope(lx, ly, radius, (lx - radius - 16, BEAM_Y - 9), (ux, uy))
    strain = session.pulled_at is not None and not session.test_passed and lift > 0
    draw_rope(((lx, ly - 13), (lx, lid_y + 45)), False)
    p.draw_circle(lx, lid_y + 45, 14, *((209, 113, 76) if strain else (120, 107, 84)), filled=True)
    p.draw_circle(lx, lid_y + 45, 7, 46, 38, 31, filled=True)
    p.draw_circle(*grip, 16, *GOLD, filled=True)
    p.draw_circle(*grip, 10, 66, 45, 29, filled=True)


def draw_rope(points, lit=True):
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        for dx in (-2, -1, 0, 1, 2):
            p.draw_line(x1 + dx, y1, x2 + dx, y2, 47, 32, 24)
        p.draw_line(x1 - 1, y1, x2 - 1, y2, *((196, 150, 96) if lit else (151, 114, 78)))


def wrap_rope(x, y, radius, start, end, *, below=True):
    arc = tuple((x - radius * cos(pi * step / 12),
                 y + (-1 if below else 1) * radius * sin(pi * step / 12))
                for step in range(13))
    draw_rope((start, *arc, end))


def draw_shelf(x, y, radius):
    shelf_y = y - radius - 4
    bevel((x - 104, shelf_y - 16, x + 104, shelf_y), (69, 48, 37), (144, 106, 68))
    for dx in (-86, 86):
        p.draw_circle(x + dx, shelf_y - 7, 3, 183, 144, 94, filled=True)


def draw_hanger(x, y, reinforced, hover):
    y = round(y)
    width = 62 if reinforced else 32
    rim = TEAL if hover else (166, 136, 97)
    bevel((x - width // 2, y - 21, x + width // 2, y + 23), (49, 42, 39), rim)
    p.draw_circle(x, y, 9, *rim, filled=True)
    p.draw_circle(x, y, 5, 31, 27, 28, filled=True)


def draw_pulley(x, y, radius, color, rotation):
    r = radius
    polygon(((x - r * .48, y + r * .52), (x - r * .26, y + r * 1.17),
             (x + r * .26, y + r * 1.17), (x + r * .48, y + r * .52)), (76, 66, 58))
    p.draw_circle(x, y, r, 40, 34, 32, filled=True)
    p.draw_circle(x, y, r - 4, *color, filled=True)
    p.draw_circle(x, y, r - 9, 45, 43, 44, filled=True)
    for spoke in range(5):
        angle = rotation + spoke * (2 * pi / 5)
        dx, dy = cos(angle), sin(angle)
        polygon(((x - dy * 5, y + dx * 5), (x + dx * (r - 10) - dy * 4, y + dy * (r - 10) + dx * 4),
                 (x + dx * (r - 10) + dy * 4, y + dy * (r - 10) - dx * 4), (x + dy * 5, y - dx * 5)), color)
    p.draw_circle(x, y, round(r * .31), 39, 33, 30, filled=True)
    p.draw_circle(x, y, round(r * .23), 193, 150, 94, filled=True)
    p.draw_circle(x, y, round(r * .09), 72, 53, 41, filled=True)
