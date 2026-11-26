"""일시정지 메뉴에서 여는 마력 배선 안내 화면."""

import pico2d.pico2d as p

from game.comic import rounded
from game.field_art import PAPER_EDGE, PAPER_GRID, PAPER_INK, PAPER_WALL
from game.gate_art import WIRE_GATE
from game.layout import WIDTH, HEIGHT
from game.play_effects import alpha_blend
from game.topdown import TopDownArt


INK = (244, 235, 211)
MUTED = (171, 195, 188)
GOLD = (239, 193, 103)
TEAL = (126, 224, 201)


def box(bounds, color, *, filled=True):
    p.draw_rectangle(*bounds, *color, filled=filled)


def keycap(view, key, x, width):
    rounded((x, 682, x + width, 730), 8, (64, 98, 87))
    rounded((x + 1, 686, x + width - 1, 729), 7, (33, 59, 54))
    view.centered(x + width / 2, 707, key, 22, TEAL)


def draw_paper(view):
    paper = (246, 231, 194)
    rounded((168, 344, 688, 632), 9, PAPER_EDGE)
    view.field_art.paper(172, 348, 684, 628)
    with alpha_blend():
        for row in range(3):
            y = 560 - row * 76
            view.centered(184, y, str(row + 1), 16, PAPER_INK)
            for col in range(6):
                x = 238 + col * 76
                bounds = (x - 38, y - 38, x + 38, y + 38)
                if row == 1 and col in (2, 3):
                    box(bounds, PAPER_WALL)
                else:
                    p.draw_circle(x, y, 4, *PAPER_GRID, filled=True)
                box(bounds, PAPER_GRID, filled=False)
    for col in range(6):
        view.centered(238 + col * 76, 614, str(col + 1), 16, PAPER_INK)

    # 도면의 발판과 문 기호 가운데에 선을 맞춘다.
    box((218, 476, 258, 492), paper)
    box((218, 476, 258, 492), PAPER_INK, filled=False)
    p.draw_line(215, 470, 261, 470, *PAPER_INK)
    box((604, 465, 632, 503), paper)
    box((604, 465, 632, 503), PAPER_INK, filled=False)
    for x in (612, 624):
        p.draw_line(x, 465, x, 503, *PAPER_INK)
    pen = (15, 85, 77)
    for bounds in ((235, 484, 241, 560), (238, 557, 618, 563), (615, 484, 621, 560)):
        box(bounds, pen)
    for x, y in ((238, 484), (238, 560), (618, 560), (618, 484)):
        p.draw_circle(x, y, 3, *pen, filled=True)
    view.centered(238, 310, "발판", 22, INK)
    view.centered(618, 310, "문", 22, INK)


def draw_result(view):
    rounded((907, 344, 1437, 632), 9, (16, 28, 30))
    if view.topdown_art is None:
        view.topdown_art = TopDownArt()
    art = view.topdown_art
    for row, y in enumerate((566, 498, 430)):
        for col in range(6):
            x = 1002 + col * 68
            tile = "wall_1" if row == 1 and col in (2, 3) else "floor_1"
            art.draw(tile, x, y, 66)
    for half, color in ((6, (45, 106, 94)), (2, TEAL)):
        box((1002 - half, 498, 1002 + half, 566 + half), color)
        box((1002, 566 - half, 1342, 566 + half), color)
        box((1342 - half, 498, 1342 + half, 566 + half), color)
    art.draw("depth_plate_down", 1002, 498, 66)
    art.draw("depth_rubble", 1002, 503, 50)
    art.draw_gate(1342, 498, 78, 1, design=WIRE_GATE)
    view.centered(1002, 374, "발판 눌림", 22, TEAL)
    view.centered(1342, 374, "연결한 문 열림", 22, TEAL)
    view.centered(1172, 310, "발판을 밟거나 잔해를 올려 두세요.", 22, INK)


def draw_blueprint_guide(view):
    box((0, 0, WIDTH - 1, HEIGHT - 1), (13, 22, 25))
    view.centered(800, 913, "수리공 스킬", 22, GOLD)
    view.centered(800, 850, "마력 배선", 64, INK)
    view.centered(800, 788, "내가 연결한 발판이 어느 문을 열지 정해요.", 26, MUTED)
    for left, right in ((80, 776), (824, 1520)):
        rounded((left, 268, right, 754), 14, (62, 94, 87))
        rounded((left + 1, 269, right - 1, 753), 13, (26, 43, 45))

    keycap(view, "B", 124, 53)
    view.text(195, 707, "전체 화면 도면", 32, INK)
    view.text(124, 654, "연필을 눌러 발판에서 문까지 선을 그으세요.", 22, MUTED)
    draw_paper(view)

    p.draw_line(788, 499, 811, 499, *TEAL)
    p.draw_line(803, 507, 811, 499, *TEAL)
    p.draw_line(803, 491, 811, 499, *TEAL)
    keycap(view, "Space", 868, 99)
    view.text(985, 707, "배선 적용", 32, INK)
    view.text(868, 654, "발판이 눌린 동안 배선으로 연결된 문만 열려요.", 22, MUTED)
    draw_result(view)

    rounded((80, 126, 1520, 235), 10, (28, 40, 42))
    view.text(116, 181, "방 확인과 수정", 22, GOLD)
    view.text(292, 207, "Tab을 누르는 동안 방을 보고, 떼면 그리던 도면으로 돌아와요.", 22, INK)
    view.text(292, 176, "기존 선에서 드래그해 같은 선에 다시 붙이면 그 구간만 바뀌어요.", 22, INK)
    view.text(292, 145, "장치에 막힌 칸은 배선을 적용한 뒤 게임 화면에 빨간 X로 표시돼요.", 22, MUTED)
    view.centered(800, 28, "클릭 / Enter 선택     Esc 돌아가기", 16, MUTED)
