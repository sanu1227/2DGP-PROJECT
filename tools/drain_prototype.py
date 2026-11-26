"""탑다운 수문 조작과 1인칭 배수구 수리 시제품."""

from pathlib import Path
import sys

import pico2d.pico2d as p

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.drain_repair import DrainRepair
from tools.drain_view import BRASS, INK, STEEL, STONE, WATER, draw_mechanism


WIDTH, HEIGHT = 800, 490
DARK = (16, 24, 29)


def box(x1, y1, x2, y2, color):
    p.draw_rectangle(x1, y1, x2, y2, *color, filled=True)


def line(start, end, color):
    p.draw_line(*start, *end, *color)


class Drain:
    def __init__(self):
        self.position = 0
        self.inspecting = False
        self.repair = DrainRepair(flow_reduced=False)

    def handle(self, event):
        if event.type == p.SDL_KEYDOWN:
            if event.key == p.SDLK_f and self.position == 4:
                self.inspecting = not self.inspecting
                self.repair.release()
            elif not self.inspecting:
                if event.key in (p.SDLK_a, p.SDLK_LEFT):
                    self.position = max(0, self.position - 1)
                elif event.key in (p.SDLK_d, p.SDLK_RIGHT):
                    self.position = min(4, self.position + 1)
                elif event.key == p.SDLK_e and self.position == 1:
                    self.repair.flow_reduced = True
            return

        if not self.inspecting or self.repair.done:
            return
        if event.type not in (p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP, p.SDL_MOUSEMOTION):
            return
        point = (event.x, HEIGHT - 1 - event.y)
        if event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
            self.repair.grab(point)
        elif event.type == p.SDL_MOUSEMOTION:
            self.repair.drag(point)
        elif event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT:
            self.repair.release()

    def draw(self, title, font):
        box(0, 0, WIDTH - 1, HEIGHT - 1, DARK)
        if self.inspecting:
            title.draw(36, 443, "배수구 내부", INK)
            self.draw_mechanism(font)
        else:
            title.draw(36, 443, "배수로", INK)
            self.draw_map(font)

    def draw_map(self, font):
        box(55, 144, 745, 347, STONE)
        box(70, 253, 730, 332, (33, 94, 105) if self.repair.flow_reduced else (49, 141, 156))
        for x in range(86, 719, 34):
            line((x, 298), (x + (8 if self.repair.flow_reduced else 21), 298), WATER)
        for index in range(5):
            x = 130 + index * 135
            box(x - 64, 159, x + 63, 248, (35, 46, 52))
            if index == self.position:
                box(x - 15, 187, x + 15, 217, INK)
        box(253, 252, 277, 332, BRASS if not self.repair.flow_reduced else WATER)
        box(644, 252, 697, 332, (7, 15, 19))
        for x in range(653, 698, 10):
            line((x, 260), (x, 323), WATER if self.repair.done else STEEL)
        font.draw(221, 366, "수문 · " + ("닫힘" if self.repair.flow_reduced else "열림"), INK)
        font.draw(615, 366, "배수구 · " + ("수리 완료" if self.repair.done else "막힘"), INK)
        instruction = {
            1: "E  수문을 닫아 물살 줄이기" if not self.repair.flow_reduced else "오른쪽 배수구로 이동",
            4: "F  배수구 들여다보기",
        }.get(self.position, "A / D  이동")
        font.draw(36, 60, instruction, INK)

    def draw_mechanism(self, font):
        draw_mechanism(self.repair)
        font.draw(603, 443, "F  돌아가기", STEEL)
        blocker = None if self.repair.flow_reduced else "물살이 세다. 탑다운에서 수문을 먼저 닫아."
        instruction = "배수 완료. 물이 흐른다." if self.repair.done else self.repair.notice(blocker)
        font.draw(36, 60, instruction, WATER if self.repair.done else INK)


def run():
    fonts = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    p.open_canvas(WIDTH, HEIGHT)
    try:
        p.SDL_SetWindowTitle(p.window, "배수로 조작 테스트".encode())
        title = p.load_font(str(fonts / "Jua-Regular.ttf"), 31)
        font = p.load_font(str(fonts / "GowunDodum-Regular.ttf"), 19)
        drain = Drain()
        while True:
            for event in p.get_events():
                if event.type == p.SDL_QUIT or (event.type == p.SDL_KEYDOWN and event.key == p.SDLK_ESCAPE):
                    return
                drain.handle(event)
            drain.draw(title, font)
            p.update_canvas()
            p.delay(0.016)
    finally:
        p.close_canvas()


if __name__ == "__main__":
    run()
