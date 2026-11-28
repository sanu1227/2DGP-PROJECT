"""본편 8개 방 입장, 첫 이동, 재입장과 재시작을 SDL 게임 루프에서 검사한다."""

import ctypes
from contextlib import ExitStack
from math import dist
from unittest.mock import patch

import pico2d.pico2d as p

from game import topdown, view
from game.blueprint_rooms import blueprint_rooms
from game.entry_camera import EntryFog, FOG_SECONDS, SKIP_FOG_SECONDS, ZOOM_HALF_SECONDS
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS, load_levels
from game.room_atmosphere import RoomAtmosphere
from tests.smoke_play_menu import pixels


def exercise(levels, *, skip):
    now = 10.
    game = display = None
    draw = view.View.draw
    get_events = p.get_events
    draw_fog = EntryFog.draw
    draw_prop = RoomAtmosphere.draw
    opacities = []
    prop_focus = {}

    def check_prop(atmosphere, kind, x, y, size, time, cell, *, gust=0, focus=0):
        prop_focus[kind, cell] = focus
        draw_prop(atmosphere, kind, x, y, size, time, cell, gust=gust, focus=focus)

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
                poses = []
                for landmark, stop in enumerate(camera.times[1:-1]):
                    now = camera.started + stop
                    yield None
                    board = terrain.call_args.args[1]
                    poses.append(board.origin)
                    assert board.cell_size > opening.cell_size
                    samples = (stop - ZOOM_HALF_SECONDS, stop - ZOOM_HALF_SECONDS / 2,
                               stop, stop + ZOOM_HALF_SECONDS / 2, stop + ZOOM_HALF_SECONDS)
                    zoomed_sizes = [camera.board(t).cell_size for t in samples]
                    with patch.object(camera, "zooms", ()):
                        normal_sizes = [camera.board(t).cell_size for t in samples]
                    zoom = [close / normal for close, normal in zip(zoomed_sizes, normal_sizes)]
                    expected = 1.33 if level.id == "stage_08" and landmark == 1 else 1.26
                    assert abs(zoom[2] - expected) < 1e-6
                    assert zoom[0] == zoom[4] == 1
                    assert 1 < zoom[1] < zoom[2] and 1 < zoom[3] < zoom[2]
                    # 감속 중에도 경유점 양쪽에서 카메라 속도가 부드럽게 이어진다.
                    before = camera.board(stop - .004).origin
                    after = camera.board(stop + .004).origin
                    assert dist(before, board.origin) > .02
                    assert dist(after, tuple(2 * pos - prev for pos, prev in zip(board.origin, before))) < .15
                    with patch.object(camera, "speeds", (1.,) * len(camera.times)):
                        regular_travel = dist(camera.board(stop - .004).origin, camera.board(stop + .004).origin)
                    relative_speed = dist(before, after) / regular_travel
                    if level.id == "stage_08" and landmark == 1:
                        assert .40 < relative_speed < .50
                    else:
                        assert .55 < relative_speed < .70
                    if level.id == "stage_01" and landmark == 0:
                        assert prop_focus["tool_rack", (4, 2.41)] > .95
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
            assert not any(prop_focus.values())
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
        terrain = stack.enter_context(patch.object(topdown, "draw_terrain", wraps=topdown.draw_terrain))
        stack.enter_context(patch.object(p, "get_events", events))
        stack.enter_context(patch.object(view.View, "draw", observe))
        stack.enter_context(patch.object(view, "perf_counter", lambda: now))
        view.run(levels, show_title=False, developer_mode=True)


if __name__ == "__main__":
    campaign = blueprint_rooms(load_levels())
    exercise(campaign, skip=False)
    exercise(campaign, skip=True)
    print("8 rooms: continuous tour, landmark zoom, fog, same-frame WASD/arrows and revisit OK")
