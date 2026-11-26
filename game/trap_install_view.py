"""정비실 바닥 함정에 구동 부품을 끼우는 1인칭 작업."""

from dataclasses import dataclass
from functools import cache
from math import hypot

from PIL import Image, ImageFilter
import pico2d.pico2d as p

from game.field_art import ROOT
from game.front_end import bevel
from game.inspection_controls import HEADINGS
from game.inspection_view import Camera, FOCAL, GOLD, INK, PANEL, RETURN_BUTTON, TEAL, draw_button
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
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


@dataclass
class TrapInstallView:
    target: Pos
    pointer: tuple[int, int] | None = None
    grab_offset: tuple[int, int] | None = None
    seated_from: tuple[int, int] = SOCKET
    seated_at: float | None = None

    def grab(self, point):
        self.pointer = point
        dx, dy = point[0] - PART_HOME[0], point[1] - PART_HOME[1]
        if self.seated_at is not None or not (-105 <= dx <= 105 and -104 <= dy <= 76):
            return False
        self.grab_offset = (dx, dy)
        return True

    def held_position(self, point):
        return point[0] - self.grab_offset[0], point[1] - self.grab_offset[1]

    def release(self, point):
        self.pointer = point
        if self.grab_offset is None:
            return None
        self.seated_from = self.held_position(point)
        self.grab_offset = None
        return self.fits(self.seated_from)

    @staticmethod
    def fits(position):
        return hypot(position[0] - SOCKET[0], position[1] - SOCKET[1]) <= SNAP_RADIUS

    def part_position(self, now):
        if self.seated_at is None:
            return self.held_position(self.pointer) if self.grab_offset is not None else PART_HOME
        progress = smooth((now - self.seated_at) / SETTLE_SECONDS)
        return tuple(start + (end - start) * progress for start, end in zip(self.seated_from, SOCKET))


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

    bevel((36, HEIGHT - 116, 353, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "함정 부품 설치", 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if session.seated_at is not None:
        view.text(58, 74, "설치 완료. 레버를 당겨 함정을 가동하세요.", 22, TEAL)
    else:
        view.text(58, 74, "오른쪽 부품을 잡아 함정의 빈 홈에 끼우세요.", 22, INK)
    draw_button(view, RETURN_BUTTON, session.pointer)
