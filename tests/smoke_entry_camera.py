"""본편 8개 방 입장, 첫 이동, 재입장과 재시작을 SDL 게임 루프에서 검사한다."""

import ctypes
from contextlib import ExitStack
from unittest.mock import patch

import pico2d.pico2d as p

from game import topdown, view
from game.blueprint_rooms import blueprint_rooms
from game.levels import DIRECTIONS, load_levels


def exercise(levels, *, skip):
    now = 10.
    game = display = None
    draw = view.View.draw
    get_events = p.get_events

    def observe(self, room, index, total):
        nonlocal display, game
        display, game = self, room
        draw(self, room, index, total)

    def steps():
        nonlocal now
        for index, level in enumerate(levels):
            yield p.SDLK_1 + index if index else None
            camera = display.entry_camera
            assert game.level == level and camera is not None
            start = game.state.player
            visited = set(game.visited_cells)
            assert terrain.call_args.kwargs["section"] is None
            now += .62
            yield None
            assert terrain.call_args.kwargs["section"] is None
            assert game.state.moves == 0 and game.visited_cells == visited
            if not skip:
                now += camera.duration
                yield None
                assert display.entry_camera is None and game.state.player == start
                assert terrain.call_args.kwargs["section"] == display.work_section(game)
                assert game.visited_cells == visited
                assert camera.board(camera.duration).origin == display.play_projection(game).origin
                continue
            for direction, (dx, dy) in DIRECTIONS.items():
                dest = start[0] + dx, start[1] + dy
                if game.walkable(dest):
                    break
            keys = ({"up": "w", "down": "s", "left": "a", "right": "d"} if index % 2
                    else {name: name.upper() for name in DIRECTIONS})
            yield getattr(p, "SDLK_" + keys[direction])
            assert display.entry_camera is None and game.state.moves == 1
            assert game.state.player == dest
            assert terrain.call_args.kwargs["section"] == display.work_section(game)
        yield p.SDLK_ESCAPE
        yield p.SDLK_DOWN
        yield p.SDLK_RETURN
        yield p.SDLK_DOWN
        yield p.SDLK_RETURN
        assert display.entry_camera is None and game.state.moves == 0
        yield p.SDLK_1
        assert game.level == levels[0] and display.entry_camera is None
        yield "quit"

    sequence = steps()

    def events():
        value = next(sequence)
        if value is not None:
            event = p.SDL_Event()
            event.type = p.SDL_QUIT if value == "quit" else p.SDL_KEYDOWN
            if value != "quit":
                event.key.windowID = p.SDL_GetWindowID(p.window)
                event.key.keysym.sym = value
            assert p.SDL_PushEvent(ctypes.byref(event)) == 1
        return get_events()

    with ExitStack() as stack:
        terrain = stack.enter_context(patch.object(topdown, "draw_terrain", wraps=topdown.draw_terrain))
        stack.enter_context(patch.object(p, "get_events", events))
        stack.enter_context(patch.object(view.View, "draw", observe))
        stack.enter_context(patch.object(view, "perf_counter", lambda: now))
        view.run(levels, show_title=False, developer_mode=True)


if __name__ == "__main__":
    campaign = blueprint_rooms(load_levels())
    exercise(campaign, skip=False)
    exercise(campaign, skip=True)
    print("8 rooms: tour completion, same-frame WASD/arrows, exploration, restart and revisit OK")
