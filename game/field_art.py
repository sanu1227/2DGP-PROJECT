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

    def paper(self, left, bottom, right, top):
        self.image("fieldwork_v1/paper.png").draw((left + right) / 2, (bottom + top) / 2,
                                                  right - left, top - bottom)

    def flame(self, frame, x, y, width, height):
        self.image(f"title_motion_v1/sprites/flame_{frame}.png").draw(x, y, width, height)

    def close(self):
        for image in self.images.values():
            p.SDL_DestroyTexture(image.texture)
            image.texture = None
        self.images.clear()
