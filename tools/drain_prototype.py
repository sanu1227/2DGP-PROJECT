"""탑다운 수문 조작과 1인칭 배수구 수리 시제품."""

from math import atan2, cos, degrees, dist, radians, sin
from pathlib import Path

import pico2d.pico2d as p


WIDTH, HEIGHT = 800, 490
CENTER = (350, 251)
START, JAM, CLEARANCE, END = -126, -20, -60, 109
SHARD = (480, 295)
STONE = (62, 75, 81)
DARK = (16, 24, 29)
STEEL = (133, 155, 160)
BRASS = (205, 163, 102)
RED = (226, 123, 94)
WATER = (78, 195, 193)
INK = (230, 238, 236)


def on_arc(angle, radius):
    angle = radians(angle)
    return CENTER[0] + radius * cos(angle), CENTER[1] - radius * sin(angle)


def box(x1, y1, x2, y2, color):
    p.draw_rectangle(x1, y1, x2, y2, *color, filled=True)


def line(start, end, color):
    p.draw_line(*start, *end, *color)


class Drain:
    def __init__(self):
        self.position = 0
        self.valve_closed = False
        self.inspecting = False
        self.angle = START
        self.hit_jam = False
        self.shard_offset = 0
        self.shard_removed = False
        self.dragging = None
        self.last_pointer = (0, 0)
        self.done = False

    @property
    def shard_loose(self):
        return self.valve_closed and self.hit_jam and self.angle <= CLEARANCE

    def handle(self, event):
        if event.type == p.SDL_KEYDOWN:
            if event.key == p.SDLK_f and self.position == 4:
                self.inspecting = not self.inspecting
                self.cancel_drag()
            elif not self.inspecting:
                if event.key in (p.SDLK_a, p.SDLK_LEFT):
                    self.position = max(0, self.position - 1)
                elif event.key in (p.SDLK_d, p.SDLK_RIGHT):
                    self.position = min(4, self.position + 1)
                elif event.key == p.SDLK_e and self.position == 1:
                    self.valve_closed = True
            return

        if not self.inspecting or self.done:
            return
        if event.type not in (p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP, p.SDL_MOUSEMOTION):
            return
        point = (event.x, HEIGHT - 1 - event.y)
        if event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
            if dist(point, on_arc(self.angle, 101)) <= 23:
                self.dragging = "handle"
            elif self.shard_loose and not self.shard_removed and dist(point, SHARD) <= 28:
                self.dragging = "shard"
            self.last_pointer = point
        elif event.type == p.SDL_MOUSEMOTION and self.dragging:
            if self.dragging == "handle":
                self.rotate(point)
            elif self.dragging == "shard":
                offset = self.shard_offset + point[0] - self.last_pointer[0]
                self.shard_offset = max(0, min(75, offset))
                if self.shard_offset == 75:
                    self.shard_removed = True
                    self.dragging = None
            self.last_pointer = point
        elif event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT:
            self.cancel_drag()

    def rotate(self, point):
        if dist(point, CENTER) < 26:
            return
        if dist(self.last_pointer, CENTER) < 26:
            return
        before = degrees(atan2(CENTER[1] - self.last_pointer[1], self.last_pointer[0] - CENTER[0]))
        after = degrees(atan2(CENTER[1] - point[1], point[0] - CENTER[0]))
        angle = self.angle + (after - before + 180) % 360 - 180
        limit = END if self.shard_removed else JAM
        self.angle = max(START, min(limit, angle))
        self.hit_jam |= not self.shard_removed and self.angle == JAM
        if self.angle == END:
            self.done = True
            self.cancel_drag()

    def cancel_drag(self):
        self.dragging = None
        if not self.shard_removed:
            self.shard_offset = 0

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
        box(70, 253, 730, 332, (33, 94, 105) if self.valve_closed else (49, 141, 156))
        for x in range(86, 719, 34):
            line((x, 298), (x + (8 if self.valve_closed else 21), 298), WATER)
        for index in range(5):
            x = 130 + index * 135
            box(x - 64, 159, x + 63, 248, (35, 46, 52))
            if index == self.position:
                box(x - 15, 187, x + 15, 217, INK)
        box(253, 252, 277, 332, BRASS if not self.valve_closed else WATER)
        box(644, 252, 697, 332, (7, 15, 19))
        for x in range(653, 698, 10):
            line((x, 260), (x, 323), WATER if self.done else STEEL)
        font.draw(221, 366, "수문 · " + ("닫힘" if self.valve_closed else "열림"), INK)
        font.draw(615, 366, "배수구 · " + ("수리 완료" if self.done else "막힘"), INK)
        instruction = {
            1: "E  수문을 닫아 물살 줄이기" if not self.valve_closed else "오른쪽 배수구로 이동",
            4: "F  배수구 들여다보기",
        }.get(self.position, "A / D  이동")
        font.draw(36, 60, instruction, INK)

    def draw_mechanism(self, font):
        box(97, 93, 705, 399, STONE)
        box(115, 112, 686, 383, (24, 35, 40))
        box(155, 231, 650, 271, (47, 96, 105) if not self.done else WATER)
        if not self.valve_closed or self.done:
            for x in range(162, 641, 40):
                line((x, 262), (x + 28, 262), WATER if not self.done else INK)
        for angle in range(START, END + 1, 6):
            x, y = on_arc(angle, 123)
            color = RED if abs(angle - JAM) < 6 and not self.shard_removed else STEEL
            box(x - 2, y - 2, x + 2, y + 2, color)

        if not self.shard_removed:
            x, y = SHARD[0] + self.shard_offset, SHARD[1]
            color = BRASS if self.shard_loose else RED
            for offset in range(-10, 12):
                line((x - 20 + abs(offset) / 2, y + offset), (x + 19 - offset / 2, y + offset), color)
        tip_x, tip_y = on_arc(self.angle, 101)
        color = WATER if self.done else BRASS
        for offset in range(-4, 5):
            line((CENTER[0], CENTER[1] + offset), (tip_x, tip_y + offset), color)
        box(337, 239, 363, 263, STEEL)
        box(tip_x - 13, tip_y - 13, tip_x + 13, tip_y + 13, color)
        box(tip_x - 8, tip_y - 8, tip_x + 8, tip_y + 8, (106, 82, 54) if not self.done else (26, 121, 125))
        font.draw(603, 443, "F  돌아가기", STEEL)

        if self.done:
            instruction = "배수 완료. 물이 흐른다."
        elif self.shard_removed:
            instruction = "파편 제거 완료. 손잡이를 끝까지 돌려."
        elif not self.valve_closed:
            instruction = "물살이 세다. 탑다운에서 수문을 먼저 닫아."
        elif self.shard_loose:
            instruction = "틈이 생겼다. 파편을 오른쪽으로 끌어 빼."
        elif self.hit_jam:
            instruction = "파편에 걸렸다. 손잡이를 조금 되돌려."
        else:
            instruction = "손잡이를 잡고 점선을 따라 돌려."
        font.draw(36, 60, instruction, WATER if self.done else INK)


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
