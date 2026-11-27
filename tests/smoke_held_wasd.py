"""실제 게임 루프에서 WASD 유지, 키 해제, 잔해 속도, 메뉴 입력 차단을 검사한다."""

from collections import deque
import os
from types import SimpleNamespace
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["SDL_RENDER_DRIVER"] = "software"

import pico2d.pico2d as p

from game import view
from game.levels import Level


def main():
    rows = (
        "##########",
        "#@..R....#",
        "#........#",
        "#.......E#",
        "##########",
    )
    empty = frozenset()
    level = Level("held_wasd", "이동 검사", "", rows, len(rows[0]), len(rows), (1, 1), (8, 3),
                  frozenset((x, y) for y, row in enumerate(rows) for x, tile in enumerate(row) if tile == "#"),
                  empty, empty, empty, empty, {}, rubble=frozenset({(4, 1)}))
    down, up = p.SDL_KEYDOWN, p.SDL_KEYUP
    d, s, w, escape = p.SDLK_d, p.SDLK_s, p.SDLK_w, p.SDLK_ESCAPE
    steps = deque([
        (1.00, ((down, d),), (2, 1), (4, 1)),
        (1.08, (), (2, 1), (4, 1)),
        (1.19, (), (3, 1), (4, 1)),
        (1.38, (), (4, 1), (5, 1)),
        (1.68, (), (4, 1), (5, 1)),
        (1.91, (), (4, 1), (5, 1)),
        (1.93, (), (5, 1), (6, 1)),
        (1.95, ((up, d),), (5, 1), (6, 1)),
        (2.51, (), (5, 1), (6, 1)),
        (2.52, ((down, s),), (5, 2), (6, 1)),
        (2.71, (), (5, 3), (6, 1)),
        (2.74, ((down, d),), (6, 3), (6, 1)),
        (2.93, (), (7, 3), (6, 1)),
        (2.95, ((up, d),), (7, 3), (6, 1)),
        (3.12, (), (7, 3), (6, 1)),
        (3.14, ((up, s), (down, w)), (7, 2), (6, 1)),
        (3.19, ((down, escape),), (7, 2), (6, 1)),
        (3.43, ((up, escape), (down, escape)), (7, 2), (6, 1)),
        (3.91, (), (7, 2), (6, 1)),
        (3.92, ((up, w),), (7, 2), (6, 1)),
    ])
    now = 1.0
    expected = None
    pressed = (p.ctypes.c_uint8 * 512)()
    draw = view.View.draw

    def events():
        nonlocal now, expected
        if not steps:
            return [SimpleNamespace(type=p.SDL_QUIT)]
        now, commands, player, rubble = steps.popleft()
        expected = (player, rubble)
        for kind, key in commands:
            pressed[p.SDL_GetScancodeFromKey(key)] = kind == down
        return [SimpleNamespace(type=kind, key=key) for kind, key in commands]

    def check_frame(display, game, index, total):
        player, rubble = expected
        assert (game.state.player, game.state.rubble) == (player, {rubble}), (now, game.state.player, game.state.rubble)
        draw(display, game, index, total)

    with (patch.object(p, "get_events", events), patch.object(p, "SDL_GetKeyboardState", return_value=pressed),
          patch.object(view, "perf_counter", side_effect=lambda: now), patch.object(view.View, "draw", check_frame)):
        view.run([level], show_title=False)
    print("Held WASD OK: walking, rubble pace, release, direction priority, pause and SDL shutdown.")


if __name__ == "__main__":
    main()
