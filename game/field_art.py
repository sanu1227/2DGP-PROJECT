"""플레이와 도면에서 공유하는 소형 텍스처를 한 번씩 올린다."""

from pathlib import Path
from ctypes import c_int, create_string_buffer

import pico2d.pico2d as p

from game.layout import HEIGHT

ROOT = Path(__file__).resolve().parents[1] / "assets"
PAPER_EDGE = (128, 99, 61)
PAPER_GRID = (171, 156, 124)
PAPER_INK = (67, 75, 67)
PAPER_WALL = (105, 114, 105, 80)
RELIEF_TRIANGLES = (c_int * 6)(0, 1, 2, 0, 2, 3)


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

    def wall_relief(self, stage, x, y, width, height, *, shear=0, tint=(255, 255, 255)):
        """부조를 벽면의 평면에 맞춰 그린다. 사선 화면에서는 양쪽 끝의 높이가 다르다."""
        atlas = self.image("fieldwork_v1/wall_reliefs.png")
        row, column = divmod(stage - 1, 4)
        u, v = column / 4, row / 2
        left, right = x - width / 2, x + width / 2
        top, bottom = HEIGHT - y - height / 2, HEIGHT - y + height / 2
        shade = p.SDL_Color(*tint, 255)
        vertices = (p.SDL_Vertex * 4)(
            p.SDL_Vertex(p.SDL_FPoint(left, top - shear), shade, p.SDL_FPoint(u, v)),
            p.SDL_Vertex(p.SDL_FPoint(right, top + shear), shade, p.SDL_FPoint(u + .25, v)),
            p.SDL_Vertex(p.SDL_FPoint(right, bottom + shear), shade, p.SDL_FPoint(u + .25, v + .5)),
            p.SDL_Vertex(p.SDL_FPoint(left, bottom - shear), shade, p.SDL_FPoint(u, v + .5)),
        )
        p.SDL_RenderGeometry(p.renderer, atlas.texture, vertices, len(vertices),
                             RELIEF_TRIANGLES, len(RELIEF_TRIANGLES))

    def flame(self, frame, x, y, width, height):
        self.image(f"title_motion_v1/sprites/flame_{frame}.png").draw(x, y, width, height)

    def close(self):
        for image in self.images.values():
            p.SDL_DestroyTexture(image.texture)
            image.texture = None
        self.images.clear()
