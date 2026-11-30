"""첫 근무 전에 실제 이동을 연습하는 방과 조작 안내."""

from enum import IntEnum

import pico2d.pico2d as p

from game.blueprint_rooms import fit_blueprint
from game.device_links import draw_link_corners
from game.front_end import Button, GOLD, INK, MUTED, TEAL, bevel
from game.layout import WIDTH
from game.levels import DIRECTIONS, Level, neighbors
from game.model import Game


PRACTICE_ID = "practice"
ROOM_MAP = (
    "#######",
    "###E###",
    "#.....#",
    "#.....#",
    "#..@..#",
    "#######",
)
EMPTY = frozenset()
PRACTICE_ROOM = Level(
    id=PRACTICE_ID,
    title="조작 연습방",
    hint="자유롭게 움직여 보세요.",
    rows=ROOM_MAP,
    width=len(ROOM_MAP[0]),
    height=len(ROOM_MAP),
    start=(3, 4),
    exit=(3, 1),
    walls=frozenset((x, y) for y, row in enumerate(ROOM_MAP) for x, tile in enumerate(row) if tile == "#"),
    traps=EMPTY,
    levers=EMPTY,
    benches=EMPTY,
    posts=EMPTY,
    initial_items={},
)

INSPECTION_TILE, INSPECTION_WALL = (5, 2), (5, 1)
BOARD_VIEWPORT = (360, 125, WIDTH - 360, 726)
GUIDE_BOUNDS = (448, 744, WIDTH - 448, 928)
START_BUTTON = Button("next", "1번 방 입장", (664, 774, WIDTH - 664, 830))
KEYCAP_SECONDS = .075
KEY_GROUPS = (
    (545, ((p.SDLK_UP, "↑"), (p.SDLK_LEFT, "←"), (p.SDLK_DOWN, "↓"), (p.SDLK_RIGHT, "→"))),
    (716, ((p.SDLK_w, "W"), (p.SDLK_a, "A"), (p.SDLK_s, "S"), (p.SDLK_d, "D"))),
)


class PracticeStep(IntEnum):
    MOVE = 1
    PICK_UP = 2
    DROP = 3
    INSPECT = 4
    WIRE = 5
    VERIFY_WIRE = 6
    EXIT = 7


class PracticeGame(Game):
    def __init__(self):
        super().__init__(PRACTICE_ROOM, keep_history=False)

    def restart(self):
        self.level = PRACTICE_ROOM
        super().restart()
        self.step = PracticeStep.MOVE
        self.moved_directions = set()
        self.movement_keys = None
        self.bone_spawn = None
        self.stepped_on_plate = False

    def exit_requirements(self, state=None):
        if self.step is not PracticeStep.EXIT:
            return ("조작 연습을 마치세요.",)
        return super().exit_requirements(state)

    def walkable(self, pos, state=None):
        return (pos != self.level.exit or self.ready_to_exit) and super().walkable(pos, state)

    def act(self, action):
        if not super().act(action):
            return False
        if self.step is PracticeStep.MOVE and action in DIRECTIONS:
            self.moved_directions.add(action)
            if len(self.moved_directions) == len(DIRECTIONS):
                self.bone_spawn = next(cell for cell in neighbors(self.state.player) if self.walkable(cell))
                self.state.items[self.bone_spawn] = "bone"
                self.step = PracticeStep.PICK_UP
        elif self.step is PracticeStep.PICK_UP and self.state.carrying == "bone":
            self.step = PracticeStep.DROP
        elif self.step is PracticeStep.DROP and self.state.carrying is None:
            row = 3 if self.state.player[1] == 2 else 2
            self.level = fit_blueprint(PRACTICE_ROOM, ((2, row),), ((4, row),), 5,
                                       ports=((INSPECTION_TILE, INSPECTION_WALL),),
                                       hint="연필로 발판에서 문까지 이으세요.")
            self.step = PracticeStep.INSPECT
        elif self.step is PracticeStep.VERIFY_WIRE and action in DIRECTIONS:
            self.stepped_on_plate = self.state.player in self.level.paint_plates
        return True

    def blueprint_blocker(self):
        if self.step is PracticeStep.INSPECT:
            return "먼저 표시된 칸에서 F로 벽을 살펴보세요."
        return super().blueprint_blocker()

    def finish_inspection(self):
        if self.step is PracticeStep.INSPECT and INSPECTION_WALL in self.known_conduits:
            self.step = PracticeStep.WIRE

    def inspection_hint(self, direction):
        if self.step is not PracticeStep.INSPECT:
            return None
        if INSPECTION_WALL in self.known_conduits:
            return "황동관을 도면에 표시했어요. F로 방으로 돌아가세요."
        if self.state.player != INSPECTION_TILE:
            return "F로 돌아가 표시된 칸에 서세요."
        if direction == self.conduit_at()[1]:
            return "황동관을 찾았어요. E를 눌러 도면에 표시하세요."
        return "좌우 방향키로 돌아서 북쪽 벽의 황동관을 찾으세요."

    def apply_wiring(self, wires):
        if not wires or not super().apply_wiring(wires):
            return False
        if self.step is not PracticeStep.EXIT:
            self.step = PracticeStep.VERIFY_WIRE
            self.stepped_on_plate = False
        return True

    def confirm_gate_open(self, open_gates):
        if self.step is PracticeStep.VERIFY_WIRE and self.stepped_on_plate:
            for wire in self.state.wires:
                if (wire.plate == self.state.player and wire.gate in open_gates
                        and self.gate_status(wire.gate) == "open"):
                    self.step = PracticeStep.EXIT
                    return


def draw_keycap(view, x, y, label, pressure, *, completed=False):
    bevel((x - 19, y - 21, x + 19, y + 15), (12, 22, 24), (44, 64, 61))
    y -= round(4 * pressure)
    fill, edge = ((43, 114, 98), TEAL) if pressure >= .3 else ((44, 71, 66), (125, 154, 139))
    bevel((x - 19, y - 17, x + 19, y + 19), fill, edge)
    view.centered(x, y + 1, label, 18, INK)
    if completed:
        p.draw_line(x + 7, y + 8, x + 10, y + 5, *TEAL)
        p.draw_line(x + 10, y + 5, x + 15, y + 11, *TEAL)


def draw_keyboard_step(view, game, now):
    keyboard = p.SDL_GetKeyboardState(None)
    for group, (x, keys) in enumerate(KEY_GROUPS):
        if game.movement_keys is not None:
            if group != game.movement_keys:
                continue
            x = 650
        for (dx, y), (key, label), direction in zip(
                ((0, 852), (-43, 810), (0, 810), (43, 810)), keys, ("up", "left", "down", "right")):
            pressed = float(bool(keyboard[p.SDL_GetScancodeFromKey(key)]))
            pressure = view.device_progress(view.practice_key_motions, key, pressed, now, KEYCAP_SECONDS)
            draw_keycap(view, x + dx, y, label, pressure, completed=direction in game.moved_directions)
    view.text(800, 821, "네 방향으로 한 칸씩 걸어 보세요.", 22, INK)


def draw_action_step(view, step, now):
    if step is PracticeStep.PICK_UP:
        key, title, hint = "E", "뼈 묶음 줍기", "뼈 위에서 E 또는 Space를 누르세요."
        codes = (p.SDLK_e, p.SDLK_SPACE)
    elif step is PracticeStep.DROP:
        key, title, hint = "E", "뼈 묶음 내려놓기", "빈 바닥에서 E 또는 Space를 누르세요."
        codes = (p.SDLK_e, p.SDLK_SPACE)
    else:
        key, title, hint = "B", "마력 도면 열기", "B를 눌러 발판과 문을 이어 보세요."
        codes = (p.SDLK_b,)
    keyboard = p.SDL_GetKeyboardState(None)
    pressed = float(any(keyboard[p.SDL_GetScancodeFromKey(code)] for code in codes))
    pressure = view.device_progress(view.practice_key_motions, key, pressed, now, KEYCAP_SECONDS)
    draw_keycap(view, 612, 817, key, pressure)
    view.text(656, 836, title, 32, INK)
    view.text(656, 790, hint, 22, INK)


def draw_wire_check(view, game):
    board = view.projection(game.level)
    wire = game.state.wires[0]
    view.centered(WIDTH // 2, 833, "배선 작동 확인", 32, INK)
    if game.stepped_on_plate:
        hint = "연결문이 열리는 중이에요. 발판 위에서 기다려 보세요."
    elif game.state.player == wire.plate:
        hint = "발판에서 내려왔다가 다시 밟아 보세요."
    else:
        hint = "발판을 밟아 연결한 문을 열어 보세요."
    view.centered(WIDTH // 2, 789, hint, 22, INK)
    for pos, label in ((wire.plate, "발판"), (wire.gate, "연결문")):
        x, y = map(round, board.screen(pos))
        draw_link_corners(board, pos, GOLD)
        bevel((x - 37, y - 45, x + 37, y - 21), (26, 37, 39), GOLD)
        view.centered(x, y - 33, label, 16, INK)


def draw_guide(view, game):
    center = WIDTH // 2
    now = view.now()
    step = game.step
    bevel(GUIDE_BOUNDS, (19, 29, 33), (116, 137, 124))
    view.centered(center, 899, PRACTICE_ROOM.title, 26, GOLD)
    p.draw_line(center - 84, 880, center + 84, 880, 75, 93, 84)
    if step is not PracticeStep.MOVE:
        view.text(WIDTH - 210, 904, "R 길게   다시 시작", 18, MUTED)
        view.text(WIDTH - 178, 872, "Esc   메뉴", 18, MUTED)
    if game.state.cleared:
        view.centered(center, 855, "E / Space 또는 버튼 클릭", 18, MUTED)
        hovered = view.mouse_position and START_BUTTON.contains(view.mouse_position)
        bevel(START_BUTTON.bounds, (48, 96, 84) if hovered else (36, 73, 67), TEAL)
        view.centered(center, 802, START_BUTTON.label, 26, INK)
        return

    if step is PracticeStep.MOVE:
        draw_keyboard_step(view, game, now)
    elif step is PracticeStep.INSPECT:
        board = view.projection(game.level)
        draw_link_corners(board, INSPECTION_TILE, GOLD)
        view.centered(center, 833, "벽 살펴보기", 32, INK)
        hint = ("F를 눌러 1인칭으로 벽을 살펴보세요." if game.state.player == INSPECTION_TILE
                else "표시된 칸으로 이동하세요.")
        view.centered(center, 789, hint, 22, INK)
    elif step is PracticeStep.VERIFY_WIRE:
        draw_wire_check(view, game)
    elif step is not PracticeStep.EXIT:
        draw_action_step(view, step, now)
        if step is PracticeStep.PICK_UP:
            board = view.projection(game.level)
            x, y = board.screen(game.bone_spawn)
            view.tile_outline(x, y, board.half_width - 6, int(board.half_height) - 6, GOLD)
    else:
        view.centered(center, 833, "출구로 이동", 32, TEAL)
        view.centered(center, 789, "연결문이 열렸어요. 이제 열린 출구로 걸어가세요.", 22, INK)
        x, y = map(round, view.projection(game.level).screen(game.level.exit))
        bevel((x - 32, y - 46, x + 32, y - 22), (19, 37, 38), (84, 124, 111))
        view.centered(x, y - 34, "출구", 16, TEAL)
