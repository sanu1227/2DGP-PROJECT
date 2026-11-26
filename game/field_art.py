"""플레이와 도면에서 공유하는 소형 텍스처를 한 번씩 올린다."""

from pathlib import Path
from ctypes import create_string_buffer

import pico2d.pico2d as p

ROOT = Path(__file__).resolve().parents[1] / "assets"
COFFIN_BASE = "workbench_v1/royal_coffin_base.png"
PAPER_EDGE = (128, 99, 61)
PAPER_GRID = (171, 156, 124)
PAPER_INK = (67, 75, 67)
PAPER_WALL = (105, 114, 105, 80)


class FieldArt:
    def __init__(self):
        self.images = {}

    def image(self, path):
        if path not in self.images:
            self.images[path] = p.load_image(str(ROOT / path))
        return self.images[path]

    def rgba_image(self, key, bitmap):
        if key not in self.images:
            width, height = bitmap.size
            pixels = create_string_buffer(bitmap.tobytes())
            surface = p.SDL_CreateRGBSurfaceWithFormatFrom(
                pixels, width, height, 32, width * 4, p.SDL_PIXELFORMAT_RGBA32)
            if not surface:
                raise RuntimeError("RGBA 이미지를 만들지 못했습니다.")
            try:
                texture = p.SDL_CreateTextureFromSurface(p.renderer, surface)
                if not texture:
                    raise RuntimeError("RGBA 텍스처를 만들지 못했습니다.")
                self.images[key] = p.Image(texture)
            finally:
                p.SDL_FreeSurface(surface)
        return self.images[key]

    def terminal(self, x, y, size):
        self.image("fieldwork_v1/terminal.png").draw(x, y, size, size)

    def paper(self, left, bottom, right, top, *, opacity=1):
        image = self.image("fieldwork_v1/paper.png")
        if opacity != 1:
            image.opacify(opacity)
        try:
            image.draw((left + right) / 2, (bottom + top) / 2, right - left, top - bottom)
        finally:
            if opacity != 1:
                image.opacify(1)

    def room_reliefs(self, stage, gaps, height):
        atlas = self.image("fieldwork_v1/room_dressing.png")
        for left, right in gaps:
            width = min(300, right - left - 40)
            if width < 80:
                continue
            atlas.clip_draw((stage - 1) * 128, 0, 128, 128,
                            (left + right) / 2, height * .51, width, width * 1.38)

    def flame(self, frame, x, y, width, height):
        self.image(f"title_motion_v1/sprites/flame_{frame}.png").draw(x, y, width, height)

    def close(self):
        for image in self.images.values():
            p.SDL_DestroyTexture(image.texture)
            image.texture = None
        self.images.clear()
