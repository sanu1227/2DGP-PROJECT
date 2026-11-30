"""게임 루프에서 WASD 유지, 키 해제, 잔해·거울 밀기와 메뉴 입력 차단을 검사한다."""

from collections import deque
from ctypes import c_uint8
from math import isclose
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
        "#....N...#",
        "#.......E#",
        "#........#",
        "##########",
    )
    empty = frozenset()
    level = Level("held_wasd", "이동 검사", "", rows, len(rows[0]), len(rows), (1, 1), (8, 3),
                  frozenset((x, y) for y, row in enumerate(rows) for x, tile in enumerate(row) if tile == "#"),
                  empty, empty, empty, empty, {}, rubble=frozenset({(4, 1)}),
                  mirrors=frozenset({(5, 2)}), movable_mirrors=frozenset({(5, 2)}))
    down, up = p.SDL_KEYDOWN, p.SDL_KEYUP
    d, s, w, escape = p.SDLK_RIGHT, p.SDLK_s, p.SDLK_UP, p.SDLK_ESCAPE
    steps = deque([
        (1.00, ((down, d),), (2, 1), (4, 1), (5, 2)),
        (1.20, (), (2, 1), (4, 1), (5, 2)),
        (1.25, (), (3, 1), (4, 1), (5, 2)),
        (1.50, (), (4, 1), (5, 1), (5, 2)),
        (2.03, (), (4, 1), (5, 1), (5, 2)),
        (2.05, (), (5, 1), (6, 1), (5, 2)),
        (2.09, ((up, d),), (5, 1), (6, 1), (5, 2)),
        (2.60, (), (5, 1), (6, 1), (5, 2)),
        (2.61, ((down, s),), (5, 2), (6, 1), (5, 3)),
        (2.91, (), (5, 2), (6, 1), (5, 3)),
        (2.95, (), (5, 2), (6, 1), (5, 3)),
        (3.14, (), (5, 2), (6, 1), (5, 3)),
        (3.16, (), (5, 3), (6, 1), (5, 4)),
        (3.22, ((down, d),), (6, 3), (6, 1), (5, 4)),
        (3.47, (), (7, 3), (6, 1), (5, 4)),
        (3.49, ((up, d),), (7, 3), (6, 1), (5, 4)),
        (3.72, (), (7, 4), (6, 1), (5, 4)),
        (3.74, ((up, s), (down, w)), (7, 3), (6, 1), (5, 4)),
        (3.79, ((down, escape),), (7, 3), (6, 1), (5, 4)),
        (4.10, ((up, escape), (down, escape)), (7, 3), (6, 1), (5, 4)),
        (4.59, (), (7, 3), (6, 1), (5, 4)),
        (4.60, ((up, w),), (7, 3), (6, 1), (5, 4)),
    ])
    now = 1.0
    expected = None
    pressed = (c_uint8 * 512)()
    draw = view.View.draw

    def events():
        nonlocal now, expected
        if not steps:
            return [SimpleNamespace(type=p.SDL_QUIT)]
        now, commands, player, rubble, mirror = steps.popleft()
        expected = (player, rubble, mirror)
        for kind, key in commands:
            pressed[p.SDL_GetScancodeFromKey(key)] = kind == down
        return [SimpleNamespace(type=kind, key=key) for kind, key in commands]

    def check_frame(display, game, index, total):
        player, rubble, mirror = expected
        assert (game.state.player, game.state.rubble, game.state.movable_mirrors) == (player, {rubble}, {mirror}), now
        if now in (2.91, 2.95):
            _, mirror_y = display.mirror_position(mirror, now)
            _, player_y = display.player_position(player, now)
            assert isclose(mirror_y, 2.4) and isclose(mirror_y - player_y, 1), now
        draw(display, game, index, total)

    with (patch.object(p, "get_events", events), patch.object(p, "SDL_GetKeyboardState", return_value=pressed),
          patch.object(view, "perf_counter", side_effect=lambda: now), patch.object(view.View, "draw", check_frame)):
        view.run([level], show_title=False)
    print("Held WASD OK: walking pace, rubble and mirror pushes, blocked slide, release, pause and SDL shutdown.")


if __name__ == "__main__":
    main()
