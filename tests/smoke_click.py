"""SDL 마우스 입력으로 이동 없이 장치를 확인할 수 있는지 검사한다."""

from collections import deque
import ctypes
from unittest.mock import patch

import pico2d.pico2d as p

from game import view
from game.levels import load_levels
from game.model import Game


def main():
    levels = load_levels()
    first, sewer = levels[0], levels[4]
    part = next(pos for pos, kind in first.initial_items.items() if kind == "part")
    receiver = min(sewer.receivers)
    games, displays = [], []
    steps = deque([
        (None, first, first.start, 0, None, None),
        (("left", (1, 2)), first, first.start, 0, None, None),
        (None, first, first.start, 0, None, None),
        (("left", part), first, first.start, 0, None, None),
        (("right", part), first, first.start, 0, None, None),
        (("key", p.SDLK_d), first, part, 1, None, None),
        (("left", part), first, part, 1, None, None),
        (("key", p.SDLK_e), first, part, 2, "part", None),
        (("key", p.SDLK_5), sewer, sewer.start, 0, None, None),
        (("left", receiver), sewer, sewer.start, 0, None, None),
        (("right", receiver), sewer, sewer.start, 0, None, ("receiver", receiver)),
        (("right", receiver), sewer, sewer.start, 0, None, None),
        (("close", None), sewer, sewer.start, 0, None, None),
    ])
    current = None
    get_events, update_canvas = p.get_events, p.update_canvas

    class ObservedGame(Game):
        def __init__(self, level, **options):
            super().__init__(level, **options)
            games.append(self)

    class ObservedView(view.View):
        def __init__(self):
            super().__init__()
            displays.append(self)

    def events():
        nonlocal current
        get_events()
        current = steps.popleft()
        command = current[0]
        if command is None:
            return []
        kind, value = command
        event = p.SDL_Event()
        window = p.SDL_GetWindowID(p.window)
        if kind == "close":
            event.type = p.SDL_QUIT
        elif kind == "key":
            event.type, event.key.windowID = p.SDL_KEYDOWN, window
            event.key.state, event.key.keysym.sym = p.SDL_PRESSED, value
        else:
            display, game = displays[-1], games[-1]
            x, y = display.projection(game.level).screen(value)
            assert display.pick_cell(game, x, y) == value
            event.type, event.button.windowID = p.SDL_MOUSEBUTTONDOWN, window
            event.button.button = p.SDL_BUTTON_LEFT if kind == "left" else p.SDL_BUTTON_RIGHT
            event.button.state = p.SDL_PRESSED
            event.button.x, event.button.y = round(x), view.HEIGHT - 1 - round(y)
        assert p.SDL_PushEvent(ctypes.byref(event)) == 1
        return get_events()

    def update():
        if current is not None:
            command, level, position, moves, carrying, inspected = current
            game = games[-1]
            assert game.level is level
            assert game.state.player == position and game.state.moves == moves, (command, game.state)
            assert game.state.carrying == carrying
            assert displays[-1].inspected == inspected, command
        update_canvas()

    with patch.object(view.PlayMenu, "offer"), patch.object(view, "Game", ObservedGame), \
            patch.object(view, "View", ObservedView), patch.object(p, "get_events", events), \
            patch.object(p, "update_canvas", update):
        view.run(levels, show_title=False, developer_mode=True)
    assert not steps
    print("Native click smoke OK: clicks leave position and turns unchanged, keyboard works, right-click toggles inspection.")


if __name__ == "__main__":
    main()
