"""플레이와 도면에서 공유하는 소형 텍스처를 한 번씩 올린다."""

from pathlib import Path

import pico2d.pico2d as p

from game.play_effects import alpha_blend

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

    def held_paper(self, x, y, size, spread, opacity):
        width = size * (.10 + .53 * spread)
        height = size * (.255 - .026 * spread)
        left, right = x - width / 2, x + width / 2
        bottom, top = y - height / 2, y + height / 2
        alpha = round(255 * opacity)
        with alpha_blend():
            p.draw_rectangle(left - 1, bottom - 2, right + 1, top - 1, 45, 33, 22, alpha, filled=True)
            p.draw_rectangle(left, bottom, right, top, 238, 211, 151, alpha, filled=True)
            for edge in (left, right):
                p.draw_line(edge, bottom - 1, edge, top + 1, 255, 236, 183, alpha)
            if spread > .38:
                p.draw_line(x - width * .32, y, x - width * .06, y, 91, 103, 76, alpha)
                p.draw_line(x - width * .06, y, x - width * .06, y + height * .23, 91, 103, 76, alpha)
                p.draw_line(x - width * .06, y + height * .23, x + width * .29,
                            y + height * .23, 91, 103, 76, alpha)

    def room_bracket(self, stage, x, y, size, angle=0):
        atlas = self.image("fieldwork_v1/room_dressing.png")
        atlas.clip_composite_draw((stage - 1) * 128, 128, 128, 128,
                                  angle, "", x, y, size, size)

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
