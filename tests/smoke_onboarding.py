"""실제 SDL로 첫 실행 화면 전환을 검사한다. --capture-dir로 화면도 저장한다."""

import argparse
from collections import deque
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pico2d.pico2d as p

from game import practice_room, view
from game.blueprint_editor import PracticeBlueprintEditor
from game.blueprint_rooms import blueprint_rooms
from game.front_end import FrontEnd
from game.comic import dialogue_bounds, DIALOGUE_SIZE
from game.story import STORY
from game.levels import load_levels
from game.model import Game
from game.practice_room import GUIDE_BOUNDS, PRACTICE_ID, PRACTICE_ROOM, START_BUTTON, PracticeGame, PracticeStep
from game.progress import Progress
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
        game = Game(levels[0])

        def draw(now, step, visible):
            with patch.object(view, "perf_counter", return_value=now), patch.object(display, "text", wraps=display.text) as labels:
                display.draw(game, 0, len(levels))
            assert display.tutorial.step == step
            assert display.tutorial_visible == visible
            card_shown = any(call.args[2] == "첫 근무 안내" for call in labels.call_args_list)
            assert card_shown == (visible and step >= 3)
            if visible and step in (1, 2):
                assert any(call.args[2] == "함정 부품" for call in labels.call_args_list)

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
        game = PracticeGame()
        keyboard = (ctypes.c_uint8 * p.SDL_NUM_SCANCODES)()
        w = p.SDL_GetScancodeFromKey(p.SDLK_w)
        right = p.SDL_GetScancodeFromKey(p.SDLK_RIGHT)

        def pressures(now):
            with patch.object(view, "perf_counter", return_value=now), \
                    patch.object(practice_room, "draw_keycap", wraps=practice_room.draw_keycap) as keycaps:
                display.draw(game, 0, 8)
            return dict(call.args[-2:] for call in keycaps.call_args_list)

        with patch.object(p, "SDL_GetKeyboardState", return_value=keyboard):
            idle = dict.fromkeys("↑←↓→WASD", 0)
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
            assert {label for label, amount in pressures(1).items() if amount == 1} == {"W", "→"}
            keyboard[w] = 0
            pressures(1.1)
            released = pressures(1.14)
            assert 0 < released["W"] < 1 and released["→"] == 1
            keyboard[right] = 0
            pressures(1.2)
            assert pressures(1.3) == idle
        assert game.state.moves == 0
    finally:
        if display:
            display.close()
        p.close_canvas()


def practice_sequence(*, capture_frames=False, apply_on_plate=False):
    def frame(inputs, moves, step, name=None):
        return inputs, "playing", moves, name if capture_frames else None, PRACTICE_ID, step

    moving, pickup, drop, inspect, wiring, verifying, exit_step = PracticeStep
    wire_moves = 14 if apply_on_plate else 11
    approach_exit = [p.SDLK_w, p.SDLK_d, p.SDLK_w] if apply_on_plate else [p.SDLK_a, p.SDLK_w]
    approach_moves = wire_moves + (2 if apply_on_plate else 1)
    return [
        frame([("floor", 3, 2), p.SDLK_s, p.SDLK_b, p.SDLK_e], 0, moving),
        frame([p.SDLK_UP], 1, moving),
        frame([p.SDLK_w], 2, moving),
        frame([p.SDLK_w], 2, moving),
        frame([p.SDLK_LEFT, p.SDLK_DOWN], 4, moving),
        frame([p.SDLK_d], 5, pickup, "practice-bone-fall"),
        frame([p.SDLK_e], 5, pickup),
        frame([], 5, pickup, "practice-pick-up"),
        frame([p.SDLK_UP, p.SDLK_e], 7, drop, "practice-drop"),
        frame([p.SDLK_RIGHT, p.SDLK_SPACE], 9, inspect),
        frame([p.SDLK_b], 9, inspect),
        frame([p.SDLK_RIGHT], 10, inspect),
        frame([p.SDLK_f], 10, inspect),
        frame([p.SDLK_e], 10, inspect),
        frame([p.SDLK_ESCAPE], 10, inspect),
        frame([("left", 800, 25)], 10, inspect),
        frame([p.SDLK_LEFT], 10, inspect),
        frame([], 10, inspect),
        frame([p.SDLK_e], 10, inspect, "practice-mark-pipe"),
        frame([p.SDLK_f], 10, wiring),
        frame([p.SDLK_LEFT], 11, wiring, "practice-b"),
        *([frame([p.SDLK_a, p.SDLK_a, p.SDLK_s], wire_moves, wiring)] if apply_on_plate else []),
        frame([p.SDLK_b, p.SDLK_d], wire_moves, "editor", "practice-split"),
        frame([p.SDLK_SPACE, p.SDLK_TAB], wire_moves, "editor"),
        frame([p.SDLK_ESCAPE], wire_moves, "editor"),
        frame([], wire_moves, wiring),
        frame([p.SDLK_b], wire_moves, "editor"),
        frame([("room-plate", 2, 3)], wire_moves, "editor"),
        frame([("draw-down", 2, 3), ("draw-motion", 4, 3), ("draw-up", 4, 3)], wire_moves, "wired", "practice-wired"),
        frame([p.SDLK_SPACE, p.SDLK_w], wire_moves, "wired"),
        frame([], wire_moves, verifying, "practice-check-plate"),
        frame([], wire_moves, verifying),
        frame([], wire_moves, verifying),
        frame(approach_exit, approach_moves, verifying),
        frame([p.SDLK_a, p.SDLK_s], approach_moves + 2, verifying),
        frame([], approach_moves + 2, verifying),
        frame([p.SDLK_w], approach_moves + 3, verifying),
        frame([p.SDLK_s], approach_moves + 4, verifying),
        frame([], approach_moves + 4, verifying),
        frame([], approach_moves + 4, exit_step),
        frame([], approach_moves + 4, exit_step, "practice-open-exit"),
        frame([("floor", 3, 1)], approach_moves + 4, exit_step),
        frame([p.SDLK_w, p.SDLK_d, p.SDLK_w, p.SDLK_SPACE], approach_moves + 7, exit_step),
        frame([], approach_moves + 7, exit_step, "practice-return"),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path)
    args = parser.parse_args()
    games, menus, play_menus, displays, editors = [], [], [], [], []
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

    class ObservedPracticeGame(PracticeGame):
        def __init__(self):
            super().__init__()
            games.append(self)

    class ObservedPracticeEditor(PracticeBlueprintEditor):
        def __init__(self, game):
            super().__init__(game)
            editors.append(self)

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
        ([p.SDLK_r], "playing", 2, None, PRACTICE_ID),
        *([([], "playing", 2, None, PRACTICE_ID)] * 3),
        (["release-r"], "playing", 0, None, PRACTICE_ID),
        *practice_sequence(capture_frames=True),
        ([p.SDLK_SPACE, p.SDLK_d], "playing", 0, None),
        ([], "playing", 0, None),
        ([p.SDLK_d], "playing", 1, None),
        ([p.SDLK_r], "playing", 1, None),
        (["release-r"], "playing", 1, None),
        ([p.SDLK_r], "playing", 1, None),
        *([([], "playing", 1, None)] * 3),
        ([], "playing", 0, None),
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
        ([p.SDLK_SPACE], "playing", 0, None, "stage_02"),
        ([p.SDLK_1], "playing", 0, None),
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
            elif value == "release-r":
                event.type, event.key.keysym.sym = p.SDL_KEYUP, p.SDLK_r
                event.key.windowID = window
            elif isinstance(value, int):
                event.type = p.SDL_KEYDOWN
                event.key.windowID, event.key.state = window, p.SDL_PRESSED
                event.key.repeat, event.key.keysym.sym = 0, value
            else:
                kind, x, y = value
                if kind == "floor":
                    display, game = displays[-1], games[-1]
                    x, y = display.projection(game.level).screen((x, y))
                elif kind == "room-plate":
                    x, y = editors[-1].room.screen((x, y))
                elif kind.startswith("draw-"):
                    x, y = editors[-1].paper.screen((x, y))
                mouse_x, mouse_y = round(x), view.HEIGHT - 1 - round(y)
                if kind == "draw-motion":
                    event.type, event.motion.windowID = p.SDL_MOUSEMOTION, window
                    event.motion.x, event.motion.y = mouse_x, mouse_y
                else:
                    event.type = p.SDL_MOUSEBUTTONUP if kind == "draw-up" else p.SDL_MOUSEBUTTONDOWN
                    event.button.windowID = window
                    event.button.state = p.SDL_RELEASED if kind == "draw-up" else p.SDL_PRESSED
                    event.button.button = p.SDL_BUTTON_RIGHT if kind == "right" else p.SDL_BUTTON_LEFT
                    event.button.x, event.button.y = mouse_x, mouse_y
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
        if game.level.id == PRACTICE_ID:
            assert not game.history
        else:
            assert len(game.history) == moves
        if menu.progress:
            assert PRACTICE_ID not in menu.progress.completed
        if menu.screen == "playing":
            display = displays[-1]
            if display.tutorial_hidden:
                assert not display.tutorial_visible
            if game.level.id == PRACTICE_ID:
                assert game.level.action_limit is None and not game.level.traps
                assert game.state.cleared == (game.state.player == game.level.exit)
                assert game.ready_to_exit == (game.step is PracticeStep.EXIT)
                if len(room) > 1:
                    expected = room[1]
                    if expected is PracticeStep.MOVE:
                        if current[0] == [p.SDLK_UP]:
                            assert game.movement_keys == 0
                        elif current[0] == [p.SDLK_w]:
                            assert game.movement_keys == 1
                    if expected in ("editor", "wired"):
                        editor = editors[-1]
                        assert game.step is PracticeStep.WIRE
                        assert (5, 1) in editor.conduits and (5, 1) in editor.visible
                        assert display.clock.frozen is not None
                        assert editor.room.screen(game.state.player)[0] < 800 < editor.paper.screen(game.state.player)[0]
                        assert not editor.viewing_room
                        assert bool(editor.wires) == (expected == "wired")
                        if current[0] == [p.SDLK_SPACE, p.SDLK_TAB]:
                            assert "먼저 이으세요" in editor.notice
                    else:
                        assert game.step is expected, (current[0], game.step, expected)
                        assert display.clock.frozen is not None if screen == "playing:pause" else display.clock.frozen is None
                if game.step is PracticeStep.MOVE:
                    assert not game.state.items and not game.level.gates
                    assert not game.walkable(game.level.exit)
                    if moves == 2 and current[0] == [p.SDLK_w]:
                        assert game.moved_directions == {"up"}
                elif game.step is PracticeStep.PICK_UP:
                    assert game.state.items == {game.bone_spawn: "bone"}
                    if filename == "practice-bone-fall":
                        assert display.practice_bone_lift(game.bone_spawn, display.now()) > 0
                elif game.step is PracticeStep.DROP:
                    assert game.state.carrying == "bone" and not game.state.items
                elif game.step is PracticeStep.INSPECT:
                    assert not game.state.wires and game.blueprint_blocker()
                    if filename == "practice-mark-pipe":
                        assert game.known_conduits == {(5, 1)}
                elif game.step is PracticeStep.WIRE:
                    assert game.known_conduits == {(5, 1)}
                    assert game.state.items == {(4, 2): "bone"} and not game.state.wires
                elif game.step is PracticeStep.VERIFY_WIRE:
                    wire, = game.state.wires
                    assert not game.walkable(game.level.exit)
                    expected_gate = "open" if game.state.player == wire.plate else "closed"
                    assert game.gate_status(wire.gate) == expected_gate
                    if current[0] == [p.SDLK_s]:
                        assert game.stepped_on_plate
                else:
                    assert len(game.state.wires) == 1
                if moves == 0:
                    assert game.state.player == PRACTICE_ROOM.start
                elif game.step is PracticeStep.MOVE and current[0] == [p.SDLK_LEFT]:
                    assert game.state.player == (2, 4)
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
            patch.object(view, "PracticeGame", ObservedPracticeGame), \
            patch.object(view, "PracticeBlueprintEditor", ObservedPracticeEditor), \
            patch.object(view, "PlayMenu", ObservedPlayMenu), \
            patch.object(view, "perf_counter", side_effect=lambda: now), \
            patch.object(view.View, "__init__", initialize), patch.object(p, "get_events", events), \
            patch.object(view.View, "text", checked_text), patch.object(p, "update_canvas", update):
        levels = load_levels()
        progress = Progress(Path(folder) / "progress.json", levels)
        view.run(levels, progress=progress, developer_mode=True)
        assert not steps
        assert progress.records == {"stage_01": len(first_route)}
        assert Progress(progress.path, levels).visited_rooms == {"stage_01", "stage_02"}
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
            *practice_sequence(apply_on_plate=True),
            ([("left", (left + right) // 2, (bottom + top) // 2), p.SDLK_d], "playing", 0, None),
            (["close"], "playing", 0, None),
        ])
        view.run(blueprint_rooms(levels))
        assert not steps
        assert play_menus[-1].room.level.paint_plates
        assert any(lesson.kind == "routed_wiring" for lesson in play_menus[-1].lessons)

        current = None
        skip_logos()
        steps.extend([
            ([p.SDLK_8], "playing", 0, None, "stage_08"),
            ([p.SDLK_1], "playing", 0, None, "stage_01"),
            (["close"], "playing", 0, None, "stage_01"),
        ])
        saved = progress.path.read_bytes()
        view.run(levels, progress=progress)
        assert not steps
        assert progress.path.read_bytes() == saved
        for index, level in enumerate(levels):
            current = None
            skip_logos()
            steps.extend([
                ([p.SDLK_0, p.SDLK_9], "title", 0, None),
                ([p.SDLK_1 + index, p.SDLK_d, p.SDLK_SPACE], "playing", 0, None, level.id),
                (["close"], "playing", 0, None, level.id),
            ])
            view.run(levels)
            assert not steps
            assert games[-1].state == Game(level).state and not games[-1].history
        # A shortcut for a room absent from the supplied level list must be ignored.
        current = None
        skip_logos()
        steps.extend([
            ([p.SDLK_6], "title", 0, None),
            ([p.SDLK_2, "close"], "playing", 0, None, "stage_02"),
        ])
        view.run(levels[:2], developer_mode=True)
        assert not steps
    assert all(not menu.images for menu in menus)
    check_tutorial_timing(load_levels())
    check_practice_keycaps(args.capture_dir)
    print("Native onboarding smoke OK: four comic panels, keyboard movement and bone pickup/drop, "
          "first-person inspection and return, split-screen wiring, gate verification, restart, room entry and saved progress.")


if __name__ == "__main__":
    main()
