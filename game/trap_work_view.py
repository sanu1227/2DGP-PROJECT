"""정비실의 1인칭 작업 화면과 함정 가동 레버."""

from dataclasses import dataclass
from functools import cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter
import pico2d.pico2d as p

from game.field_art import ROOT
from game.front_end import Button, bevel
from game.inspection_controls import HEADINGS
from game.inspection_view import (
    Camera, FOCAL, GOLD, INK, PANEL, RETURN_BUTTON, TEAL, draw_button, polygon, room_camera, tint, wall_lever_face,
)
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS, Pos
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


SPRITES = "topdown_v1/sprites"
RETURN_SECONDS = .46
FORCE_RISE = .75
FORCE_FALL = .54
SAFE_FORCE = (.43, .58)
BALANCE_SECONDS = 1.10
LATCH_ANIMATION_SECONDS = .24
WALL_LEVER_SWEEP = 1.72
RETURN_TO_ROOM = Button("return", "F  탐색 복귀", RETURN_BUTTON.bounds)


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

    def wall_force(self, now):
        if self.completed_at is None:
            return self.force
        mix = smooth((now - self.completed_at) / LATCH_ANIMATION_SECONDS)
        return self.force + (1. - self.force) * mix


def draw_work_frame(view, session, title, hint, *, room_return=False):
    bevel((36, HEIGHT - 116, 353, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, title, 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(58, 74, hint, 22, TEAL if session.completed_at is not None else INK)
    draw_button(view, RETURN_TO_ROOM if room_return else RETURN_BUTTON, session.pointer)


@cache
def lever_bitmaps(*, wall=False):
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
    if wall:
        # 손잡이 아래에 드러난 표시등 자리에는 꺼진 쪽의 눈금판을 채운다.
        pixels, unlit = base.load(), off.load()
        for y in range(132, 165):
            for x in range(85, 128):
                red, green, _, _ = pixels[x, y]
                if green > red + 7:
                    pixels[x, y] = unlit[255 - x, y]
    handle = Image.new("RGBA", off.size)
    handle.paste(arm, (1, -52))
    return base, arm, handle


def draw_wall_lever_work(view, game, session, look):
    now = view.now()
    camera = room_camera(game, look, now)
    view.inspection_backdrop.draw(camera, view, game, roaming=True, working_lever=session.target)
    wall = game.level.wall_levers[session.target]
    complete = session.completed_at is not None
    force = session.wall_force(now)
    if force <= .002 or (complete and force >= .998):
        frame = "on" if complete else "off"
        layers = ((view.field_art.image(f"{SPRITES}/td_lever_{frame}.png"), None),)
    else:
        base, arm, _ = lever_bitmaps(wall=True)
        layers = ((view.field_art.rgba_image("wall_lever_base", base), None),
                  (view.field_art.rgba_image("wall_lever_arm", arm), force * WALL_LEVER_SWEEP))
    for art, angle in layers:
        if face := wall_lever_face(camera, session.target, wall, handle_angle=angle):
            fog = max(.42, 1 - face.depth * .089)
            polygon(face.points, tint(face.color, fog), art.texture, face.uv)

    if not complete:
        draw_force_meter(session.force, session.stable_seconds / BALANCE_SECONDS, bottom=105)
    hint = "함정 가동 완료" if complete else "Space  힘 조절    F  레버 놓기"
    width = view.text_width(hint, 18) + 34
    left = (WIDTH - width) / 2
    bevel((left, 32, left + width, 74), PANEL, (98, 104, 95))
    view.centered(WIDTH / 2, 52, hint, 18, TEAL if complete else INK)


def draw_trap_lever_view(view, game, session, *, room_look=None):
    if room_look is not None and session.target in game.level.wall_levers:
        draw_wall_lever_work(view, game, session, room_look)
        return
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
        base, _, handle = lever_bitmaps()
        view.field_art.rgba_image("trap_lever_base", base).draw(800, 520, 667, 667)
        view.field_art.rgba_image("trap_lever_handle", handle).rotate_draw(-force * 1.50, 800, 384, 667, 667)
    draw_force_meter(force, session.stable_seconds / BALANCE_SECONDS)
    hint = ("함정을 가동했어요. 열린 길로 복귀하세요." if complete else
            "스페이스바를 눌렀다 떼며 화살표를 초록 구간에 유지하세요.")
    draw_work_frame(view, session, "함정 가동 레버", hint, room_return=room_look is not None)


def draw_force_meter(force, progress, *, bottom=748):
    left, right = 540, 1060
    top = bottom + 18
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
