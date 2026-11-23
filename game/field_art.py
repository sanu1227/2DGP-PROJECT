"""플레이와 도면에서 공유하는 소형 텍스처를 한 번씩 올린다."""

from pathlib import Path

import pico2d.pico2d as p

ROOT = Path(__file__).resolve().parents[1] / "assets"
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

    def room_bracket(self, stage, x, y, size, angle=0, *, opacity=1):
        atlas = self.image("fieldwork_v1/room_dressing.png")
        if opacity != 1:
            atlas.opacify(opacity)
        try:
            atlas.clip_composite_draw((stage - 1) * 128, 128, 128, 128,
                                      angle, "", x, y, size, size)
        finally:
            if opacity != 1:
                atlas.opacify(1)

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
