"""왕실 납골당에서 걸쇠를 빼고 석관을 여는 1인칭 작업."""

from dataclasses import dataclass

import pico2d.pico2d as p

from game.field_art import COFFIN_BASE
from game.front_end import Button, bevel
from game.inspection_view import GOLD, INK, PANEL, RETURN_BUTTON, draw_button, polygon
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer


COFFIN_LID = "workbench_v1/royal_coffin_lid.png"
LATCHES = ((552, 507), (1050, 507))
LATCH_TRAVEL = 88
LID_TRAVEL = 475
LID_GRIP = Button("lid", "", (430, 505, 1170, 684))
BONES = Button("bones", "", (544, 500, 763, 606))


@dataclass
class CoffinView:
    target: Pos
    released: int = 0
    lid_open: bool = False
    pointer: tuple[int, int] | None = None
    held: str | None = None
    drag_x: int = 0
    fraction: float = 0
    jammed: bool = False

    def hit(self, point):
        x, y = point
        if self.lid_open:
            return "bones" if BONES.contains(point) else None
        for index in range(self.released, len(LATCHES)):
            lx, ly = LATCHES[index]
            if abs(x - lx) <= 46 and abs(y - ly) <= 26:
                return ("left", "right")[index]
        if LID_GRIP.contains(point):
            return "lid"
        return None

    def begin_drag(self, point):
        self.jammed = False
        part = self.hit(point)
        if part == "right" and self.released == 0 or part == "lid" and self.released < len(LATCHES):
            self.jammed = True
            return False
        if part in ("left", "right", "lid"):
            self.held = part
            self.drag_x = point[0]
            return True
        return None

    def move(self, point):
        self.pointer = point
        if self.held is not None:
            travel = {"left": -LATCH_TRAVEL, "right": LATCH_TRAVEL, "lid": LID_TRAVEL}[self.held]
            self.fraction = max(0, min(1, (point[0] - self.drag_x) / travel))

    def release_drag(self, point):
        self.move(point)
        if self.held is None:
            return None
        finished = self.fraction >= .83
        if finished:
            if self.held == "lid":
                self.lid_open = True
            else:
                self.released += 1
        self.held = None
        self.fraction = 0
        return finished


def draw_coffin_view(view, session):
    backdrop = view.field_art.image("workbench_v1/assembly_backdrops/stage_02.jpg")
    backdrop.draw(WIDTH / 2, HEIGHT / 2, WIDTH, HEIGHT)
    with alpha_blend():
        radial_layer(800, 248, 550, 118, (13, 11, 20), 224)
    base = view.field_art.image(COFFIN_BASE)
    base.draw(800, 418, 940, 940 * base.h / base.w)
    bones = view.field_art.image("workbench_v1/bone_bundle.png")
    bones.draw(656, 550, 180, 180 * bones.h / bones.w)
    lid = view.field_art.image(COFFIN_LID)
    slide = 1 if session.lid_open else session.fraction if session.held == "lid" else 0
    lid.draw(800 + LID_TRAVEL * slide, 620, 945, 945 * lid.h / lid.w)
    hovered = session.hit(session.pointer) if session.pointer is not None else None
    for index, (x, y) in enumerate(LATCHES):
        part = ("left", "right")[index]
        direction = -1 if index == 0 else 1
        if index >= session.released:
            action = hovered == part or session.held == part
            draw_latch(x, y, direction, session.fraction if session.held == part else 0, action)

    bevel((36, HEIGHT - 116, 353, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "왕실 석관", 26, INK)
    if session.lid_open:
        hint = "석관 안의 뼈를 클릭하거나 E를 눌러 집으세요."
    elif session.released == 2:
        hint = "뚜껑을 잡고 오른쪽으로 미세요."
    elif session.released == 1:
        hint = "오른쪽 걸쇠를 바깥쪽으로 밀어 빼세요."
    elif session.jammed:
        hint = "걸쇠가 물려 있어요. 왼쪽 걸쇠를 먼저 빼세요."
    else:
        hint = "왼쪽 걸쇠를 바깥쪽으로 밀어 빼세요."
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(58, 74, hint, 22, INK)
    draw_button(view, RETURN_BUTTON, session.pointer)


def draw_latch(x, y, direction, fraction, highlighted):
    polygon(((x - 55, y - 10), (x + 55, y - 10), (x + 49, y + 14), (x - 49, y + 14)),
            (46, 34, 39))
    p.draw_line(x - 46, y - 10, x + 46, y - 10, 143, 107, 67)
    x += direction * LATCH_TRAVEL * fraction
    color = (192, 153, 92) if highlighted else (130, 95, 59)
    polygon(((x - 32, y - 10), (x + 32, y - 10), (x + 37, y + 1),
             (x + 28, y + 13), (x - 28, y + 13), (x - 37, y + 1)), color)
    p.draw_line(x - 25, y + 10, x + 25, y + 10, 224, 181, 111)
    for offset in (-15, -7, 1, 9, 17):
        p.draw_line(x + offset, y - 6, x + offset - 4, y + 5, 78, 56, 44)
