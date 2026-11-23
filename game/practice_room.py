"""첫 근무 전에 실제 이동을 연습하는 방과 조작 안내."""

import pico2d.pico2d as p

from game.front_end import Button, GOLD, INK, MUTED, TEAL, bevel
from game.layout import WIDTH
from game.levels import Level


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

BOARD_VIEWPORT = (360, 125, WIDTH - 360, 726)
GUIDE_BOUNDS = (448, 744, WIDTH - 448, 928)
START_BUTTON = Button("next", "1번 방 입장", (664, 774, WIDTH - 664, 830))
KEYCAP_SECONDS = .075
KEY_GROUPS = (
    (545, ((p.SDLK_UP, "↑"), (p.SDLK_LEFT, "←"), (p.SDLK_DOWN, "↓"), (p.SDLK_RIGHT, "→"))),
    (716, ((p.SDLK_w, "W"), (p.SDLK_a, "A"), (p.SDLK_s, "S"), (p.SDLK_d, "D"))),
)


def draw_keycap(view, x, y, label, pressure):
    bevel((x - 19, y - 21, x + 19, y + 15), (12, 22, 24), (44, 64, 61))
    y -= round(4 * pressure)
    fill, edge = ((43, 114, 98), TEAL) if pressure >= .3 else ((44, 71, 66), (125, 154, 139))
    bevel((x - 19, y - 17, x + 19, y + 19), fill, edge)
    view.centered(x, y + 1, label, 18, INK)


def draw_guide(view, game):
    center = WIDTH // 2
    bevel(GUIDE_BOUNDS, (19, 29, 33), (116, 137, 124))
    view.centered(center, 899, PRACTICE_ROOM.title, 26, GOLD)
    p.draw_line(center - 84, 880, center + 84, 880, 75, 93, 84)
    view.text(WIDTH - 178, 904, "R   다시 시작", 18, MUTED)
    view.text(WIDTH - 178, 872, "Esc   메뉴", 18, MUTED)
    if game.state.cleared:
        view.centered(center, 855, "E / Space 또는 버튼 클릭", 18, MUTED)
        hovered = view.mouse_position and START_BUTTON.contains(view.mouse_position)
        bevel(START_BUTTON.bounds, (48, 96, 84) if hovered else (36, 73, 67), TEAL)
        view.centered(center, 802, START_BUTTON.label, 26, INK)
        return

    x, y = map(round, view.projection(game.level).screen(game.level.exit))
    bevel((x - 32, y - 46, x + 32, y - 22), (19, 37, 38), (84, 124, 111))
    view.centered(x, y - 34, "출구", 16, TEAL)

    now = view.now()
    keyboard = p.SDL_GetKeyboardState(None)
    for x, keys in KEY_GROUPS:
        for (dx, y), (key, label) in zip(((0, 852), (-43, 810), (0, 810), (43, 810)), keys):
            pressed = float(bool(keyboard[p.SDL_GetScancodeFromKey(key)]))
            pressure = view.device_progress(view.practice_key_motions, key, pressed, now, KEYCAP_SECONDS)
            draw_keycap(view, x + dx, y, label, pressure)
    view.text(800, 850, "방향키 / WASD로 한 칸씩 이동", 22, INK)
    view.text(800, 818, "좌클릭 자동 이동 · 우클릭 멈추기", 18, MUTED)
    view.text(800, 782, "준비되면 출구로 가세요.", 18, TEAL)
