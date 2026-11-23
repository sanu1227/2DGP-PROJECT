"""실제 SDL로 첫 실행 화면 전환을 검사한다. --capture-dir로 화면도 저장한다."""

import argparse
from collections import deque
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pico2d.pico2d as p

from game import practice_room, view
from game.blueprint_rooms import blueprint_rooms
from game.front_end import FrontEnd
from game.comic import dialogue_bounds, DIALOGUE_SIZE
from game.story import STORY
from game.levels import load_levels
from game.model import Game
from game.practice_room import GUIDE_BOUNDS, PRACTICE_ID, PRACTICE_ROOM, START_BUTTON
from game.progress import Progress
from game.tutorial import device_introductions
from tests.test_game import SOLUTIONS


def capture(path):
    surface = p.SDL_CreateRGBSurfaceWithFormat(0, view.WIDTH, view.HEIGHT, 32, p.SDL_PIXELFORMAT_RGBA32)
    if not surface:
        raise RuntimeError("SDL surface 생성 실패")
    try:
        assert p.SDL_RenderReadPixels(p.renderer, None, surface.contents.format.contents.format,
                                     surface.contents.pixels, surface.contents.pitch) == 0
        path.parent.mkdir(parents=True, exist_ok=True)
        assert p.IMG_SavePNG(surface, str(path).encode("utf-8")) == 0
    finally:
        p.SDL_FreeSurface(surface)


def check_tutorial_timing(levels):
    p.open_canvas(view.WIDTH, view.HEIGHT, sync=True)
    display = None
    try:
        display = view.View()
        display.top_down = True
        game = Game(levels[0])

        def draw(now, step, visible):
            with patch.object(view, "perf_counter", return_value=now), patch.object(display, "text", wraps=display.text) as labels:
                display.draw(game, 0, len(levels))
            assert display.tutorial.step == step
            assert display.tutorial_visible == visible
            assert any(call.args[2] == "첫 근무 안내" for call in labels.call_args_list) == visible

        draw(10, 1, True)
        target_region = display.hit_regions[-1]
        with patch.object(view, "perf_counter", return_value=11):
            display.pause()
        draw(30, 1, True)
        with patch.object(view, "perf_counter", return_value=30):
            display.resume()
        draw(29 + view.TUTORIAL_SECONDS, 1, False)
        assert target_region not in display.hit_regions
        target = display.tutorial.target
        assert display.pick_cell(game, *display.projection(game.level).screen(target)) == target

        assert game.act("right")
        draw(40, 2, True)
        draw(40 + view.TUTORIAL_SECONDS, 2, False)
        assert display.play_context(game)[0] == game.context_action()
        assert game.act("interact")
        draw(50, 3, True)
        assert game.act("down")
        draw(50 + view.TUTORIAL_SECONDS, 3, False)
        assert game.undo()
        draw(55, 3, False)
        assert game.undo()
        draw(56, 2, True)

        for action in SOLUTIONS[game.level.id][1:8]:
            assert game.act(action)
        draw(57, 4, True)
        target, (left, bottom, right, top) = display.hit_regions[-1]
        assert target == display.tutorial.target
        assert display.pick_cell(game, (left + right) / 2, (bottom + top) / 2) == target
    finally:
        if display:
            display.close()
        p.close_canvas()


def check_practice_keycaps(capture_dir):
    p.open_canvas(view.WIDTH, view.HEIGHT, sync=True)
    display = None
    try:
        display = view.View()
        display.top_down = True
        game = Game(PRACTICE_ROOM)
        keyboard = (ctypes.c_uint8 * p.SDL_NUM_SCANCODES)()
        w = p.SDL_GetScancodeFromKey(p.SDLK_w)
        right = p.SDL_GetScancodeFromKey(p.SDLK_RIGHT)
        left_button, right_button = p.SDL_BUTTON_LEFT, p.SDL_BUTTON_RIGHT
        mouse = 0
        idle = dict.fromkeys((*"↑←↓→WASD", left_button, right_button), 0)

        def pressures(now):
            with patch.object(view, "perf_counter", return_value=now), \
                    patch.object(practice_room, "draw_keycap", wraps=practice_room.draw_keycap) as keycaps, \
                    patch.object(practice_room, "draw_mouse_cap", wraps=practice_room.draw_mouse_cap) as mouse_caps:
                display.draw(game, 0, 8)
            return dict(call.args[-2:] for call in [*keycaps.call_args_list, *mouse_caps.call_args_list])

        with patch.object(p, "SDL_GetKeyboardState", return_value=keyboard), \
                patch.object(p, "SDL_GetMouseState", side_effect=lambda *_: mouse):
            assert pressures(0) == idle
            keyboard[w] = 1
            pressures(.1)
            assert 0 < pressures(.13)["W"] < 1
            assert pressures(.2)["W"] == 1
            assert pressures(.8)["W"] == 1
            if capture_dir:
                capture(capture_dir / "practice-held-w.png")

            keyboard[right] = 1
            pressures(.9)
            held = pressures(1)
            assert {label for label, amount in held.items() if amount == 1} == {"W", "→"}

            keyboard[w] = 0
            pressures(1.1)
            released = pressures(1.14)
            assert 0 < released["W"] < 1 and released["→"] == 1
            assert pressures(1.2)["W"] == 0
            keyboard[right] = 0
            pressures(1.3)
            assert pressures(1.4) == idle

            mouse = p.SDL_BUTTON_LMASK
            pressures(1.5)
            assert 0 < pressures(1.54)[left_button] < 1
            assert pressures(1.7) == {**idle, left_button: 1}
            if capture_dir:
                capture(capture_dir / "practice-held-left-click.png")

            mouse |= p.SDL_BUTTON_RMASK
            pressures(1.8)
            assert pressures(1.9) == {**idle, left_button: 1, right_button: 1}
            mouse = p.SDL_BUTTON_RMASK
            pressures(2)
            assert pressures(2.1) == {**idle, right_button: 1}
            mouse = 0
            pressures(2.2)
            assert pressures(2.3) == idle

            with patch.object(view, "perf_counter", return_value=2.4):
                practice_room.record_click(display, right_button)
            pressures(2.4)
            assert 0 < pressures(2.44)[right_button] < 1
            pressures(2.5)
            assert pressures(2.6) == idle
        assert game.state.moves == 0
    finally:
        if display:
            display.close()
        p.close_canvas()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path)
    args = parser.parse_args()
    games, menus, play_menus, displays = [], [], [], []
    checked_glyphs = set()
    original_initialize, original_text = view.View.__init__, view.View.text

    def initialize(display):
        original_initialize(display)
        displays.append(display)
        # 두 줄 대사가 화면 안뿐 아니라 실제 말풍선의 여백 안에 들어가야 한다.
        for index, page in enumerate(STORY):
            for bounds, words in zip(dialogue_bounds(index), page.dialogue):
                for value in words[1:]:
                    width = ctypes.c_int()
                    p.TTF_SizeUTF8(display.fonts[DIALOGUE_SIZE].font, value.encode("utf-8"),
                                   ctypes.byref(width), None)
                    assert width.value <= bounds[2] - bounds[0] - 24, (value, width.value)

    def checked_text(display, x, y, value, size=18, color=view.INK):
        for character in str(value):
            if character.isprintable() and (size, character) not in checked_glyphs:
                assert p.TTF_GlyphIsProvided(display.fonts[size].font, ord(character)), (size, character, value)
                checked_glyphs.add((size, character))
        if menus and menus[-1].screen != "playing":
            width = ctypes.c_int()
            p.TTF_SizeUTF8(display.fonts[size].font, str(value).encode("utf-8"), ctypes.byref(width), None)
            assert 0 <= x and x + width.value <= view.WIDTH, (value, x, width.value)
            assert size / 2 <= y <= view.HEIGHT - size / 2, (value, y)
        original_text(display, x, y, value, size, color)

    class ObservedGame(Game):
        def __init__(self, level, **options):
            super().__init__(level, **options)
            games.append(self)

    class ObservedFrontEnd(FrontEnd):
        def __init__(self, show_title=True):
            super().__init__(show_title)
            menus.append(self)

    class ObservedPlayMenu(view.PlayMenu):
        def __init__(self):
            super().__init__()
            play_menus.append(self)

    # 각 tuple은 입력 묶음, 표시 화면, 행동 수, 선택적인 캡처 이름이다.
    steps = deque([
        ([], "logo", 0, None),
        ([p.SDLK_SPACE, p.SDLK_RETURN], "logo", 0, None),
        ([p.SDLK_RETURN, p.SDLK_SPACE], "title", 0, None),
        ([], "title", 0, "title"),
        ([p.SDLK_d, p.SDLK_e, p.SDLK_q, p.SDLK_9], "title", 0, None),
        ([("left", 60, 60)], "title", 0, None),
        ([("left", 600, 188)], "title", 0, None),
        ([("right", 800, 227)], "title", 0, None),
        ([("left", 800, 227), ("left", 1390, 72)], "story:0", 0, "story-01"),
        ([p.SDLK_d, p.SDLK_e, p.SDLK_r, p.SDLK_6, p.SDLK_F2], "story:0", 0, None),
        ([p.SDLK_RIGHT], "story:1", 0, "story-02"),
        ([p.SDLK_LEFT], "story:0", 0, None),
        ([("left", 1390, 72)], "story:1", 0, None),
        ([p.SDLK_RETURN], "story:2", 0, "story-03"),
        ([p.SDLK_SPACE], "story:3", 0, "story-04"),
        ([p.SDLK_LEFT], "story:2", 0, None),
        ([p.SDLK_RIGHT], "story:3", 0, None),
        ([p.SDLK_RETURN, p.SDLK_d], "playing", 0, "practice-topdown", PRACTICE_ID),
        ([("left", 820, 800), p.SDLK_e], "playing", 0, None, PRACTICE_ID),
        ([p.SDLK_LEFT], "playing", 1, None, PRACTICE_ID),
        ([p.SDLK_d], "playing", 2, None, PRACTICE_ID),
        ([p.SDLK_ESCAPE, p.SDLK_s], "playing:pause", 2, None, PRACTICE_ID),
        ([p.SDLK_ESCAPE], "playing", 2, None, PRACTICE_ID),
        ([p.SDLK_r, p.SDLK_s], "playing", 0, None, PRACTICE_ID),
        (["exit"], "playing", 1, None, PRACTICE_ID),
        ([("right", 800, 500)], "playing", 1, None, PRACTICE_ID),
        ([], "playing", 1, None, PRACTICE_ID),
        ([p.SDLK_r], "playing", 0, None, PRACTICE_ID),
        (["exit"], "playing", 1, None, PRACTICE_ID),
        ([p.SDLK_z], "playing", 2, None, PRACTICE_ID),
        ([p.SDLK_BACKSPACE], "playing", 3, None, PRACTICE_ID),
        ([], "playing", 3, "practice-exit", PRACTICE_ID),
        ([p.SDLK_SPACE, p.SDLK_d], "playing:device", 0, None),
        ([p.SDLK_ESCAPE], "playing", 0, None),
        ([], "playing", 0, None),
        ([p.SDLK_d], "playing", 1, None),
        ([p.SDLK_r], "playing", 0, None),
        ([("left", 100, 700)], "playing", 0, None),
    ])
    keys = {"up": p.SDLK_w, "down": p.SDLK_s, "left": p.SDLK_a,
            "right": p.SDLK_d, "interact": p.SDLK_e}
    first_route = SOLUTIONS["stage_01"]
    pickup, install, activate = (step for step, action in enumerate(first_route, 1) if action == "interact")
    for moves, action in enumerate(first_route, 1):
        steps.append(([keys[action]], "playing", moves, None))
    steps.extend([
        ([p.SDLK_z, p.SDLK_BACKSPACE], "playing", len(first_route), None),
        ([p.SDLK_SPACE], "playing:device", 0, None, "stage_02"),
        ([p.SDLK_ESCAPE], "playing", 0, None, "stage_02"),
        ([p.SDLK_1], "playing:device", 0, None),
        ([p.SDLK_ESCAPE], "playing", 0, None),
        (["close"], "playing", 0, None),
    ])
    original_events, original_update = p.get_events, p.update_canvas
    current, now = None, 0

    def skip_logos():
        steps.extend([([p.SDLK_SPACE], "logo", 0, None),
                      ([p.SDLK_RETURN], "title", 0, None)])

    def events():
        nonlocal current, now
        # 창을 다시 열 때 발생하는 실제 마우스 이동이 버튼 포커스를 바꾸지 않게 한다.
        original_events()
        current = steps.popleft()
        now += .25
        for value in current[0]:
            event = p.SDL_Event()
            window = p.SDL_GetWindowID(p.window)
            if value == "close":
                event.type = p.SDL_QUIT
            elif isinstance(value, int):
                event.type = p.SDL_KEYDOWN
                event.key.windowID, event.key.state = window, p.SDL_PRESSED
                event.key.repeat, event.key.keysym.sym = 0, value
            else:
                if value == "exit":
                    display, game = displays[-1], games[-1]
                    x, y = map(round, display.projection(game.level).screen(game.level.exit))
                    assert display.pick_cell(game, x, y) == game.level.exit
                    kind = "left"
                else:
                    kind, x, y = value
                event.type = p.SDL_MOUSEBUTTONDOWN
                event.button.windowID, event.button.state = window, p.SDL_PRESSED
                event.button.button = p.SDL_BUTTON_LEFT if kind == "left" else p.SDL_BUTTON_RIGHT
                event.button.x, event.button.y = x, view.HEIGHT - 1 - y
            assert p.SDL_PushEvent(ctypes.byref(event)) == 1
        return original_events()

    def update():
        if current is None:
            original_update()
            return
        _, screen, moves, filename, *room = current
        menu = menus[-1]
        actual = menu.screen
        if actual == "story":
            actual += f":{menu.story_page}"
            assert menu.buttons[0].label == ("조작 연습" if menu.story_page == len(STORY) - 1 else "다음 컷")
        elif actual == "playing" and play_menus[-1].active:
            actual += f":{play_menus[-1].mode}"
        assert actual == screen, (actual, screen, current[0])
        game = games[-1]
        assert game.state.moves == moves, (current[0], game.state.moves, moves)
        assert game.level.id == (room[0] if room else "stage_01")
        assert not game.history
        if menu.progress:
            assert PRACTICE_ID not in menu.progress.completed
        if menu.screen == "playing":
            display = displays[-1]
            assert display.tutorial_hidden == (actual == "playing:device")
            if game.level.id == PRACTICE_ID:
                assert display.top_down
                assert game.level is PRACTICE_ROOM and game.level.action_limit is None
                assert not (game.state.items or game.state.rubble or game.level.gates or game.level.traps)
                assert game.state.cleared == (game.state.player == game.level.exit)
                if current[0] == ["exit"]:
                    assert display.practice_click_until[p.SDL_BUTTON_LEFT] > display.now()
                elif current[0] == [("right", 800, 500)]:
                    assert display.practice_click_until[p.SDL_BUTTON_RIGHT] > display.now()
                if moves == 0:
                    assert game.state.player == PRACTICE_ROOM.start
                elif current[0] == [p.SDLK_LEFT]:
                    assert game.state.player == (2, 4)
                elif current[0] == [p.SDLK_d]:
                    assert game.state.player == PRACTICE_ROOM.start
                left, bottom, right, top = GUIDE_BOUNDS
                assert display.pick_cell(game, (left + right) // 2, (bottom + top) // 2) is None
                assert display.tutorial is None and display.action_badge_bounds is None
            elif game.level.id != "stage_01":
                assert display.tutorial is None
            else:
                expected_step = 1 + sum(moves >= step for step in (1, pickup, install, activate))
                assert display.tutorial.step == expected_step, (moves, display.tutorial)
                assert display.tutorial.complete == (moves == len(SOLUTIONS["stage_01"]))
                assert display.pick_cell(games[-1], 100, 700) is None
                if display.tutorial_visible:
                    target, (left, bottom, right, top) = display.hit_regions[-1]
                    assert target == display.tutorial.target
                    assert display.pick_cell(games[-1], (left + right) / 2, (bottom + top) / 2) == target
        if args.capture_dir and filename:
            capture(args.capture_dir / f"{filename}.png")
        original_update()

    with TemporaryDirectory() as folder, \
            patch.object(view, "Game", ObservedGame), patch.object(view, "FrontEnd", ObservedFrontEnd), \
            patch.object(view, "PlayMenu", ObservedPlayMenu), \
            patch.object(view, "perf_counter", side_effect=lambda: now), \
            patch.object(view.View, "__init__", initialize), patch.object(p, "get_events", events), \
            patch.object(view.View, "text", checked_text), patch.object(p, "update_canvas", update):
        levels = load_levels()
        progress = Progress(Path(folder) / "progress.json", levels)
        view.run(levels, top_down=True, progress=progress)
        assert not steps
        assert progress.records == {"stage_01": len(first_route)}
        # 타이틀 종료 버튼과 키보드 시작, 전환 직후 창 닫기도 실제 루프로 검사한다.
        for scenario in (
            [([p.SDLK_DOWN, p.SDLK_RETURN], "title", 0, None)],
            [([("left", 800, 131)], "title", 0, None)],
            [([p.SDLK_ESCAPE], "title", 0, None)],
            [([p.SDLK_RETURN, "close"], "story:0", 0, None)],
            [([p.SDLK_RETURN], "story:0", 0, None), (["close"], "story:0", 0, None)],
        ):
            current = None
            skip_logos()
            steps.extend(scenario)
            view.run(load_levels())
            assert not steps
        current = None
        skip_logos()
        left, bottom, right, top = START_BUTTON.bounds
        steps.extend([
            ([p.SDLK_RETURN], "story:0", 0, None),
            ([("left", 1460, 900), p.SDLK_e], "playing", 0, None, PRACTICE_ID),
            ([p.SDLK_UP, p.SDLK_UP, p.SDLK_UP, p.SDLK_SPACE], "playing", 3, None, PRACTICE_ID),
            ([("left", (left + right) // 2, (bottom + top) // 2), p.SDLK_d], "playing:device", 0, None),
            (["close"], "playing:device", 0, None),
        ])
        view.run(blueprint_rooms(levels), top_down=True)
        assert not steps
        assert play_menus[-1].room.level.paint_plates
        assert any(lesson.kind == "routed_wiring" for lesson in play_menus[-1].pages)

        current = None
        skip_logos()
        steps.extend([
            ([p.SDLK_RETURN], "playing:device", 0, None, "stage_02"),
            (["close"], "playing:device", 0, None, "stage_02"),
        ])
        view.run(levels, progress=progress)
        assert not steps
        briefings = device_introductions(levels)
        for index, level in enumerate(levels):
            current = None
            skip_logos()
            has_guide = bool(briefings[level.id])
            steps.extend([
                ([p.SDLK_0, p.SDLK_9], "title", 0, None),
                ([p.SDLK_1 + index, p.SDLK_d, p.SDLK_SPACE],
                 "playing:device" if has_guide else "playing", 0, None, level.id),
            ])
            if has_guide:
                steps.append(([p.SDLK_ESCAPE], "playing", 0, None, level.id))
            steps.append((["close"], "playing", 0, None, level.id))
            view.run(levels)
            assert not steps
            assert games[-1].state == Game(level).state and not games[-1].history
        # A shortcut for a room absent from the supplied level list must be ignored.
        current = None
        skip_logos()
        steps.extend([
            ([p.SDLK_6], "title", 0, None),
            ([p.SDLK_2, "close"], "playing:device", 0, None, "stage_02"),
        ])
        view.run(levels[:2])
        assert not steps
    assert all(not menu.images for menu in menus)
    check_tutorial_timing(load_levels())
    check_practice_keycaps(args.capture_dir)
    print("Native onboarding smoke OK: four comic panels, top-down practice, keyboard and click movement, "
          "keyboard and mouse cap press/hold/release, pause and restart, room entry and saved progress.")


if __name__ == "__main__":
    main()
