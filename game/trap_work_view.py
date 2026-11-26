"""정비실 함정의 부품 고정과 레버 가동을 위한 1인칭 작업."""

from dataclasses import dataclass
from functools import cache
from math import hypot

from PIL import Image, ImageChops, ImageDraw, ImageFilter
import pico2d.pico2d as p

from game.field_art import ROOT
from game.front_end import Button, bevel
from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, FOCAL, GOLD, INK, PANEL, RETURN_BUTTON, TEAL, draw_button, polygon
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS, Pos
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


SPRITES = "topdown_v1/sprites"
PART = f"{SPRITES}/td_part.png"
PART_HOME = (1240, 338)
SOCKET = (798, 527)
PART_SIZE = 240
SNAP_RADIUS = 54
SETTLE_SECONDS = .19
RETURN_SECONDS = .46
LOCK_PIN = Button("lock_pin", "", (874, 381, 959, 455))
FORCE_RISE = .75
FORCE_FALL = .54
SAFE_FORCE = (.39, .64)
BALANCE_SECONDS = .72


@dataclass
class TrapInstallView:
    target: Pos
    pointer: tuple[int, int] | None = None
    grab_offset: tuple[int, int] | None = None
    seated_from: tuple[int, int] = SOCKET
    seated_at: float | None = None
    completed_at: float | None = None

    def grab(self, point):
        self.pointer = point
        dx, dy = point[0] - PART_HOME[0], point[1] - PART_HOME[1]
        if self.seated_at is not None or not (-105 <= dx <= 105 and -104 <= dy <= 76):
            return False
        self.grab_offset = (dx, dy)
        return True

    def held_position(self, point):
        return point[0] - self.grab_offset[0], point[1] - self.grab_offset[1]

    def release(self, point, now):
        self.pointer = point
        if self.grab_offset is None:
            return None
        self.seated_from = self.held_position(point)
        self.grab_offset = None
        if not self.fits(self.seated_from):
            return False
        self.seated_at = now
        return True

    def can_lock(self, point):
        return self.seated_at is not None and self.completed_at is None and LOCK_PIN.contains(point)

    @staticmethod
    def fits(position):
        return hypot(position[0] - SOCKET[0], position[1] - SOCKET[1]) <= SNAP_RADIUS

    def part_position(self, now):
        if self.seated_at is None:
            return self.held_position(self.pointer) if self.grab_offset is not None else PART_HOME
        progress = smooth((now - self.seated_at) / SETTLE_SECONDS)
        return tuple(start + (end - start) * progress for start, end in zip(self.seated_from, SOCKET))


@dataclass
class TrapLeverView:
    target: Pos
    pointer: tuple[int, int] | None = None
    completed_at: float | None = None
    holding_space: bool = False
    force: float = 0.
    stable_seconds: float = 0.
    updated_at: float | None = None

    def advance(self, now):
        """프레임 사이에도 초록 구간을 벗어난 시간을 판정한다."""
        if self.completed_at is not None:
            return False
        previous = self.updated_at
        self.updated_at = now
        if previous is None or now <= previous:
            return False
        elapsed = now - previous
        speed = FORCE_RISE if self.holding_space else -FORCE_FALL
        low, high = SAFE_FORCE
        enter, leave = sorted(((low - self.force) / speed, (high - self.force) / speed))
        inside_start, inside_end = max(0., enter), min(elapsed, leave)
        carried = self.stable_seconds if low <= self.force <= high else 0.
        next_force = max(0., min(1., self.force + speed * elapsed))
        balanced = carried + max(0., inside_end - inside_start)
        if balanced >= BALANCE_SECONDS:
            self.force = max(low, min(high, self.force + speed * (inside_start + BALANCE_SECONDS - carried)))
            self.stable_seconds = BALANCE_SECONDS
            return True
        self.force = next_force
        self.stable_seconds = balanced if low <= next_force <= high else 0.
        return False


@cache
def socket_bitmap(highlight=False):
    """부품 받침과 손잡이 하단의 외곽을 따라 홈을 만든다."""
    with Image.open(ROOT / PART) as part:
        silhouette = part.convert("RGBA").getchannel("A").point(lambda value: 255 if value >= 95 else 0)
    silhouette.paste(0, (0, 0, silhouette.width, silhouette.height // 2))
    rim = silhouette.filter(ImageFilter.MaxFilter(13))
    image = Image.new("RGBA", silhouette.size, (0, 0, 0, 0))
    image.paste((131, 214, 180, 255) if highlight else (105, 79, 54, 255), mask=rim)
    image.paste((21, 18, 17, 255), mask=silhouette)
    return image


def draw_trap_install_view(view, game, session):
    now = view.now()
    x, y = session.target
    camera = Camera((x, y + .74), HEADINGS["up"], pitch=-.58, focal=FOCAL * .64)
    view.inspection_backdrop.draw(camera, view, game)
    with alpha_blend():
        radial_layer(800, 293, 505, 152, (15, 11, 12), 226)
        radial_layer(PART_HOME[0], 235, 143, 49, (15, 11, 12), 207)
    plate = view.field_art.image(f"{SPRITES}/td_trap_broken.png")
    plate.draw(800, 595, 950, 950)
    position = session.part_position(now)
    nearby = session.grab_offset is not None and session.fits(position)
    socket = view.field_art.rgba_image(("trap_socket", nearby), socket_bitmap(nearby))
    socket.draw(*SOCKET, PART_SIZE, PART_SIZE)
    part = view.field_art.image(PART)
    part.draw(*position, PART_SIZE, PART_SIZE)
    if session.seated_at is not None:
        draw_install_pin(session)
    if session.completed_at is not None:
        hint = "설치 완료. 건너편 레버에서 함정을 가동하세요."
    elif session.seated_at is not None:
        hint = "부품이 들어갔어요. 오른쪽 황동 고정쇠를 눌러 잠그세요."
    else:
        hint = "오른쪽 부품을 잡아 함정의 빈 홈에 끼우세요."
    draw_work_frame(view, session, "함정 부품 설치", hint)


def draw_work_frame(view, session, title, hint):
    bevel((36, HEIGHT - 116, 353, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, title, 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(58, 74, hint, 22, TEAL if session.completed_at is not None else INK)
    draw_button(view, RETURN_BUTTON, session.pointer)


def draw_install_pin(session):
    locked = session.completed_at is not None
    hover = session.pointer is not None and session.can_lock(session.pointer)
    x = 900 if locked else 919
    y = 418
    polygon(((x - 28, y - 12), (x + 27, y - 12), (x + 34, y + 4), (x - 23, y + 13)),
            (152, 108, 57))
    p.draw_line(x - 23, y + 10, x + 30, y + 3, *(TEAL if locked else GOLD))
    p.draw_circle(x + 22, y, 13, *(GOLD if hover else (192, 146, 79)), filled=True)
    p.draw_circle(x + 22, y, 5, *(TEAL if locked else (99, 67, 36)), filled=True)


@cache
def lever_bitmaps():
    """기존 레버에서 손잡이를 떼어 축을 중심으로 회전할 수 있게 한다."""
    with Image.open(ROOT / SPRITES / "td_lever_off.png") as source:
        off = source.convert("RGBA")
    with Image.open(ROOT / SPRITES / "td_lever_on.png") as source:
        on = source.convert("RGBA")
    arm_mask = Image.new("L", off.size)
    draw = ImageDraw.Draw(arm_mask)
    draw.ellipse((29, 102, 67, 141), fill=255)
    draw.polygon(((57, 120), (116, 162), (122, 180), (109, 183), (52, 139)), fill=255)
    arm = off.copy()
    arm.putalpha(ImageChops.multiply(arm.getchannel("A"), arm_mask))
    base = Image.composite(on, off, arm_mask.filter(ImageFilter.MaxFilter(11)))
    handle = Image.new("RGBA", off.size)
    handle.paste(arm, (1, -52))
    return base, handle


def draw_trap_lever_view(view, game, session):
    player = game.state.player
    direction = (session.target[0] - player[0], session.target[1] - player[1])
    facing = next(side for side, offset in DIRECTIONS.items() if offset == direction)
    camera = Camera(player, HEADINGS[facing], pitch=-.17, focal=FOCAL * .59)
    view.inspection_backdrop.draw(camera, view, game)
    with alpha_blend():
        radial_layer(800, 257, 425, 82, (13, 10, 11), 202)
    complete = session.completed_at is not None
    force = session.force
    if complete:
        view.field_art.image(f"{SPRITES}/td_lever_on.png").draw(800, 520, 667, 667)
    else:
        base, handle = lever_bitmaps()
        view.field_art.rgba_image("trap_lever_base", base).draw(800, 520, 667, 667)
        view.field_art.rgba_image("trap_lever_handle", handle).rotate_draw(-force * 1.50, 800, 384, 667, 667)
    draw_force_meter(force, session.stable_seconds / BALANCE_SECONDS)
    hint = ("함정을 가동했어요. 열린 길로 복귀하세요." if complete else
            "스페이스바를 눌렀다 떼며 화살표를 초록 구간에 유지하세요.")
    draw_work_frame(view, session, "함정 가동 레버", hint)


def draw_force_meter(force, progress):
    left, right = 540, 1060
    bottom, top = 748, 766
    width = right - left
    safe_left = left + width * SAFE_FORCE[0]
    safe_right = left + width * SAFE_FORCE[1]
    bevel((left - 7, bottom - 7, right + 7, top + 7), (26, 23, 23), (140, 105, 66))
    p.draw_rectangle(left, bottom, right, top, 82, 47, 48, filled=True)
    p.draw_rectangle(safe_left, bottom, safe_right, top, 71, 159, 117, filled=True)
    for x in (left, safe_left, safe_right, right):
        p.draw_line(x, bottom - 3, x, top + 3, 213, 167, 104)
    if progress:
        filled = safe_left + (safe_right - safe_left) * progress
        p.draw_rectangle(safe_left, bottom, filled, bottom + 4, 198, 244, 193, filled=True)
    marker = left + width * force
    polygon(((marker - 10, top + 24), (marker + 10, top + 24), (marker, top + 10)), (34, 25, 23))
    polygon(((marker - 8, top + 23), (marker + 8, top + 23), (marker, top + 12)), GOLD)
    p.draw_line(marker, bottom - 6, marker, top + 9, 247, 226, 165)
