"""본편 8개 방 입장, 첫 이동, 재입장과 재시작을 SDL 게임 루프에서 검사한다."""

import ctypes
from contextlib import ExitStack
from math import dist, isclose
from unittest.mock import patch

import pico2d.pico2d as p

from game import topdown, view
from game.blueprint_rooms import blueprint_rooms
from game.entry_camera import EntryFog, FOG_SECONDS, SKIP_FOG_SECONDS
from game.layout import BOARD_BOTTOM, HEIGHT, WIDTH
from game.levels import DIRECTIONS, load_levels
from game.room_atmosphere import RoomAtmosphere
from tests.smoke_play_menu import pixels


def exercise(levels, *, skip):
    now = 10.
    game = display = None
    draw = view.View.draw
    draw_text = view.View.centered
    get_events = p.get_events
    draw_fog = EntryFog.draw
    draw_prop = RoomAtmosphere.draw
    opacities = []
    prop_focus = {}

    def check_prop(atmosphere, kind, x, y, size, time, cell, *, gust=0, focus=0):
        prop_focus[kind, cell] = focus
        draw_prop(atmosphere, kind, x, y, size, time, cell, gust=gust, focus=focus)

    def check_text(display, x, y, value, *style, **options):
        if display.entry_camera:
            assert y >= BOARD_BOTTOM, value
        draw_text(display, x, y, value, *style, **options)

    def check_fog(layer, opacity, draw_explored):
        opacities.append(opacity)
        if not .05 < opacity < .95:
            return draw_fog(layer, opacity, draw_explored)
        full = pixels()
        explored = None

        def capture_explored():
            nonlocal explored
            draw_explored()
            explored = pixels()

        draw_fog(layer, opacity, capture_explored)
        blended = pixels()
        # 실제로 어두워지는 픽셀에서 중간 프레임이 두 시야를 같은 비율로 섞는지 확인한다.
        samples = [i for i in range(0, len(full), 4 * 313) if full[i] - explored[i] > 30]
        assert samples
        assert all(abs(blended[i] - (full[i] * (1 - opacity) + explored[i] * opacity)) < 4 for i in samples)

    def observe(self, room, index, total):
        nonlocal display, game
        display, game = self, room
        prop_focus.clear()
        draw(self, room, index, total)

    def steps():
        nonlocal now
        for index, level in enumerate(levels):
            yield p.SDLK_1 + index if index else None
            camera = display.entry_camera
            assert game.level == level and camera is not None
            assert camera.duration == (5.8 if camera.section else 3.8)
            start = game.state.player
            visited = set(game.visited_cells)
            assert terrain.call_args.kwargs["section"] is None
            opening = terrain.call_args.args[1]
            left, top, right, bottom = opening.bounds
            for corner in ((left - .5, top - .5), (right + .5, bottom + .5)):
                x, y = opening.screen(corner)
                assert 0 < x < WIDTH and 0 < y < HEIGHT
            assert not any(prop_focus.values())
            now += .62
            yield None
            assert terrain.call_args.kwargs["section"] is None
            assert game.state.moves == 0 and game.visited_cells == visited
            if not skip:
                first_stop, last_stop = camera.times[1], camera.times[-2]
                close_size = camera.board(first_stop).cell_size
                assert close_size > 2 * opening.cell_size
                approach = [camera.board(first_stop * step / 12).cell_size for step in range(13)]
                handoff = [camera.board(last_stop + (camera.duration - last_stop) * step / 12).cell_size
                           for step in range(13)]
                assert approach == sorted(approach)
                assert handoff == sorted(handoff, reverse=True)
                for step in range(25):
                    sample = first_stop + (last_stop - first_stop) * step / 24
                    size = camera.board(sample).cell_size
                    assert isclose(size, close_size)
                    assert isclose(camera.scenery_focus(size), 1)
                poses = []
                for landmark, stop in enumerate(camera.times[1:-1]):
                    now = camera.started + stop
                    yield None
                    board = terrain.call_args.args[1]
                    poses.append(board.origin)
                    assert isclose(board.cell_size, close_size)
                    # 경유점에서 별도 감속 없이 앞뒤 구간의 이동이 이어진다.
                    before = camera.board(stop - .004).origin
                    after = camera.board(stop + .004).origin
                    assert dist(before, board.origin) > .02
                    assert dist(after, tuple(2 * pos - prev for pos, prev in zip(board.origin, before))) < .15
                    left, right = landmark, landmark + 2
                    regular_travel = (dist(camera.centers[left], camera.centers[right]) * close_size
                                      * .008 / (camera.times[right] - camera.times[left]))
                    assert isclose(dist(before, after), regular_travel, rel_tol=.02)
                    step = .0005
                    earlier, near_before, near_after, later = (
                        camera.board(stop + offset * step).origin for offset in (-2, -1, 1, 2))
                    arrival = tuple((end - 2 * mid + start) / step ** 2
                                    for start, mid, end in zip(earlier, near_before, board.origin))
                    departure = tuple((end - 2 * mid + start) / step ** 2
                                      for start, mid, end in zip(board.origin, near_after, later))
                    assert dist(arrival, departure) < 80
                    if level.id == "stage_01" and landmark == 0:
                        assert prop_focus["tool_rack", (4, 2.41)] > .95
                        assert prop_focus["tool_rack", (5.59, 1)] > .95
                        assert board.screen((5.59, 1))[1] < 680
                    if level.id == "stage_01" and landmark == 1:
                        assert prop_focus["anvil", (5, 5.59)] > .95
                    if level.id == "stage_03" and landmark == 1:
                        assert prop_focus["archive_banner", (2, 7.59)] > .65
                        assert board.screen((2, 7.59))[0] > 200
                    if level.id == "stage_04" and landmark == 2:
                        assert prop_focus["candle_sconce", (3, 10.59)] > .95
                        assert board.screen((3, 10.59))[1] > 170
                    if level.id == "stage_08" and landmark == 1:
                        assert prop_focus["crypt_banner", (8, 5.41)] > .95
                        assert prop_focus["crypt_banner", (10, 5.41)] > .95
                assert all(dist(first, second) > 90 for first, second in zip(poses, poses[1:]))
            opacities.clear()
            if camera.section and (not skip or index % 2 and level.id != "stage_08"):
                for fraction in (.25, .50, .75):
                    now = camera.started + camera.duration - FOG_SECONDS * (1 - fraction)
                    yield None
                assert 0 < opacities[-3] < opacities[-2] < opacities[-1] < 1
            if not skip:
                now = camera.started + camera.duration + .001
                yield None
                assert display.entry_camera is None and game.state.player == start
                assert terrain.call_args.kwargs["section"] == display.work_section(game)
                assert game.visited_cells == visited
                assert prop_focus and min(prop_focus.values()) >= .65
                final = camera.board(camera.duration)
                gameplay = display.play_projection(game)
                assert (final.origin, final.cell_size) == (gameplay.origin, gameplay.cell_size)
                continue
            if not opacities:
                stop = 2 if level.id == "stage_08" else 1
                now = camera.started + camera.times[stop]
                yield None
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
            assert prop_focus and min(prop_focus.values()) >= .65
            if camera.section:
                remaining = display.skip_fog_until - display.now()
                assert 0 < remaining <= SKIP_FOG_SECONDS + 1e-8
                initial = opacities[-1]
                now += remaining / 2
                yield None
                assert initial < opacities[-1] < 1
                now += remaining
                yield None
                assert display.skip_fog_until is None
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
        stack.enter_context(patch.object(EntryFog, "draw", check_fog))
        stack.enter_context(patch.object(RoomAtmosphere, "draw", check_prop))
        stack.enter_context(patch.object(view.View, "centered", check_text))
        terrain = stack.enter_context(patch.object(topdown, "draw_terrain", wraps=topdown.draw_terrain))
        stack.enter_context(patch.object(p, "get_events", events))
        stack.enter_context(patch.object(view.View, "draw", observe))
        stack.enter_context(patch.object(view, "perf_counter", lambda: now))
        view.run(levels, show_title=False, developer_mode=True)


if __name__ == "__main__":
    campaign = blueprint_rooms(load_levels())
    exercise(campaign, skip=False)
    exercise(campaign, skip=True)
    print("8 rooms: constant close-up pan, fog, same-frame WASD/arrows and revisit OK")
