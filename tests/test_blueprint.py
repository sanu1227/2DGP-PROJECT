"""도면 입력과 일부 수정, 적용 후 문 작동과 본편 완주를 검증한다."""

import unittest
from collections import deque
from contextlib import nullcontext
from types import SimpleNamespace
from dataclasses import replace
from unittest.mock import Mock, patch

import pico2d.pico2d as p
from game.blueprint_editor import BUTTONS, BlueprintEditor, PAPER_BOUNDS, PracticeBlueprintEditor, TAKE_OUT_SECONDS, TOOLS
from game.blueprint_rooms import blueprint_rooms
from game.circuit_art import CircuitFeedback
from game.front_end import FrontEnd
from game.gate_art import LIGHT_GATE, PRESSURE_GATE, WIRE_GATE, WORKER_GATE, gate_art
from game.layout import HEIGHT
from game.levels import DIRECTIONS, Wire, load_levels
from game.mechanics import fixed_devices, trace_magic, wire_obstructions
from game.model import Game
from game.navigation import TopDownBoard, find_path
from game.play_menu import PlayMenu
from game.inspection_controls import HEADINGS, RoomLook
from game.inspection_view import room_inspection_target
from game.worker_view import pressed_worker_seals
from game.tutorial import device_lessons, first_room_hint
from game.topdown import TopDownArt, device_entries
from tests.solutions import SOLUTIONS
from tools.solve_levels import key


WORKSHOP_EXIT = ((5, 3), (4, 3), (3, 3), (2, 3), (2, 4), (2, 5), (3, 5), (4, 5))
WORKSHOP_BYPASS = ((5, 3), (4, 3), (4, 4), (4, 5))
WORKSHOP_ACTIVATION = 20
STORAGE = ((2, 2), (2, 3), (3, 3), (4, 3), (5, 3))
OSSUARY_EXIT = ((2, 2), (2, 3), (2, 4), (2, 5), (2, 6))
LOWER_SUPPLIES = ((2, 4), (2, 5), (3, 5), (4, 5), (5, 5))
UPPER_SUPPLIES = ((2, 4), (1, 4), (1, 3), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2))
LOWER_BYPASS = ((2, 4), (2, 5), (2, 6), (3, 6), (4, 6), (4, 5), (5, 5))
CRYPT_ACTIVATION = 79
POWER_EXIT = ((2, 2), (2, 3), (1, 3), (1, 4), (1, 5), (2, 5), (2, 6), (2, 7), (2, 8))
SEWER_ENTRY = ((1, 5), (2, 5), (3, 5), (3, 6))
SEWER_SUPPLIES = ((6, 9), (5, 9), (5, 8), (5, 7), (6, 7))
SEWER_SEND = "interact interact right right right up up right interact down down interact".split()
SEWER_RETURN = ("left left left left interact interact left left left up interact interact interact "
                "left right down down").split()
SEWER_PRESS_ENTRY = ["left", "right"]
SEWER_WEIGHT = "down down down down right right up".split()
SEWER_ENTRY_TURN = len(SEWER_SEND) + len(SEWER_RETURN) + len(SEWER_PRESS_ENTRY) + 1
SEWER_SUPPLIES_TURN = SEWER_ENTRY_TURN + len(SEWER_WEIGHT)
SEWER_ASSEMBLY = ("up right right interact right right up interact down right down interact "
                  "up interact").split()
SEWER_ACTIONS = [*SEWER_SEND, *SEWER_RETURN, *SEWER_PRESS_ENTRY, *SEWER_WEIGHT, *SEWER_ASSEMBLY,
                 *("left left left left left left left up up up up left up up interact down down right down "
                   "down down down down left left down").split()]
PALACE_ENTRY = ((7, 8), (7, 7), (6, 7))
PALACE_RETURN = ((3, 6), (4, 6), (5, 6), (5, 7), (6, 7))
PALACE_EXIT = ((3, 6), (3, 7), (3, 8), (3, 9))
PALACE_OPENING = "up right right right down down left up right up left interact down right right right right up".split()
PALACE_RECORDING = "down down right right left up left left down right left down".split()
PALACE_BALLAST = "down right right right interact left left left down down interact".split()
PALACE_RUBBLE = "up left left down left up right up left".split()
PALACE_REPAIR = ("right down right right down interact up left left down left left left left interact "
                 "up interact right down right").split()
PALACE_ENTRY_TURN = len(PALACE_OPENING + PALACE_RECORDING + PALACE_BALLAST) + 1
PALACE_RETURN_TURN = PALACE_ENTRY_TURN + len(PALACE_RUBBLE)
PALACE_EXIT_TURN = PALACE_RETURN_TURN + len(PALACE_REPAIR)
VAULT_LOCKER = ((2, 4), (3, 4), (4, 4), (4, 5), (4, 6), (3, 6))
VAULT_EXIT = ((7, 2), (7, 3), (7, 4), (7, 5), (8, 5), (9, 5), (9, 6))

WIRING_TURNS = {
    "stage_01": {WORKSHOP_ACTIVATION: (WORKSHOP_BYPASS,)},
    "stage_02": {16: (STORAGE,), 41: (OSSUARY_EXIT,)},
    "stage_03": {12: (LOWER_SUPPLIES,), 45: (UPPER_SUPPLIES,)},
    "stage_04": {
        16: (((3, 5), (4, 5), (5, 5)),),
        35: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5), (6, 5), (7, 5), (8, 5)),),
        47: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5)),),
    },
    "stage_05": {SEWER_ENTRY_TURN: (SEWER_ENTRY,), SEWER_SUPPLIES_TURN: (SEWER_ENTRY, SEWER_SUPPLIES)},
    "stage_06": {33: (((6, 3), (7, 3), (7, 2), (8, 2), (9, 2)),), 110: (POWER_EXIT,)},
    "stage_07": {18: (VAULT_LOCKER,), 61: (VAULT_LOCKER, VAULT_EXIT)},
    "stage_08": {PALACE_ENTRY_TURN: (PALACE_ENTRY,), PALACE_RETURN_TURN: (PALACE_RETURN,),
                 PALACE_EXIT_TURN: (PALACE_EXIT,)},
}

PUSH_TO_PLATE = {
    "stage_01": ("right", "down", "down", "right", "right"),
    "stage_02": ("down", "down", "down", "right", "up"),
    "stage_03": ("down", "down", "down", "down", "down", "down", "right", "up", "up"),
}

RELAY_OPENING = [*"right down down down right right right up".split(), *SOLUTIONS["stage_06"][8:12]]


def blueprint_actions(room_id):
    actions = SOLUTIONS[room_id]
    if room_id == "stage_08":
        actions = [*PALACE_OPENING, *PALACE_RECORDING, *PALACE_BALLAST, *PALACE_RUBBLE, *PALACE_REPAIR, "down", "down"]
    elif room_id == "stage_01":
        actions = [*PUSH_TO_PLATE[room_id],
                   *("left left up up right right interact left left down down down interact "
                     "down interact right right right right").split()]
    elif room_id == "stage_02":
        actions = [*PUSH_TO_PLATE[room_id], "left", "down", *actions[3:]]
        actions[16:17] = ["right", "right", "interact", "left", "left"]
        actions[27:] = "up up up interact down down down left down down left down".split()
        actions[26:27] = ["down", "interact", "up"]
        actions[10:11] = ["down", "interact", "up"]
    elif room_id == "stage_03":
        actions = [*PUSH_TO_PLATE[room_id],
                   *("right right right right right interact left left left left interact "
                     "right right right right down down interact up up left left left left "
                     "left left up up up right right down interact up right "
                     "right right right interact left left left left interact "
                     "right right right right up right interact left down left left left left down interact "
                     "up left left down interact down down down right right interact left left down").split()]
    elif room_id == "stage_04":
        actions = ["right", "down", "down", *actions[3:37], "down", "right", "interact", "left", "up",
                   *actions[38:48],
                   *("down right interact left up left left interact right right down right "
                     "interact right interact left left up up right interact left down left down "
                     "down interact down right right interact left left down").split()]
        actions[22:24] = ["left", "down"]
    elif room_id == "stage_05":
        actions = SEWER_ACTIONS
    elif room_id == "stage_06":
        actions = actions[:-2] + ["right", "down", "down", "left", "down"]
        actions[89:92] = ["interact", "left", "left"]
        actions[74:75] = ["right", "interact", "left"]
        actions[41:42] = ["right", "interact", "left"]
        actions[34:35] = ["right", "down", "interact", "up", "left"]
        actions[86:88] = ["down", "left", "left", "up"]
        actions[67:69] = ["down", "left", "left", "up"]
        actions[:12] = RELAY_OPENING
        actions[96:] = ("left up up up right up interact down left "
                        "down down down down down down down").split()
    elif room_id == "stage_07":
        actions = [*actions[:9],
                   *("right interact left left left interact right down "
                     "down down down interact up up up interact "
                     "up left interact right down").split(), *actions[24:39],
                   "right", "down", "down", "interact", "up", "up", "left",
                   *actions[42:49], "down", "right", "interact", "down", "right",
                   "interact", "left", "left", "down", "left"]
        actions[19:22] = "down left interact right up".split()
    return actions


def play_action(game, action):
    """탑다운의 작업 키와 1인칭 작업 확인을 같은 테스트 동선에서 재생한다."""
    if action != "interact":
        return game.act(action)
    if work := game.trap_work_target():
        operation, cell = work
        return game.install_trap(cell) if operation == "install" else game.activate_traps(cell)
    if cell := game.workbench_target():
        if not game.act_at_workbench(cell):
            return False
        return game.state.bench_bones.get(cell) != 2 or game.act_at_workbench(cell)
    if game.level.inspection_mirrors:
        for direction in HEADINGS:
            target = room_inspection_target(game, RoomLook(direction))
            if target and target.action == "mirror" and target.ready:
                return game.rotate_inspection_mirror(target.cell)
    return game.act(action)


class BlueprintGuideTests(unittest.TestCase):
    def test_opening_reaches_practice_and_room_one_explains_wiring(self):
        front = FrontEnd(audio=Mock())
        front.activate("story")
        enter = SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_RETURN)
        while front.comic.advance():
            pass
        self.assertEqual(front.buttons[0].label, "조작 연습")
        self.assertEqual(front.handle(enter), "practice")
        self.assertEqual(front.screen, "playing")

        level = blueprint_rooms(load_levels())[0]
        lesson = next(lesson for lesson in device_lessons(level)
                      if lesson.kind == "routed_wiring")
        self.assertIn("B로 도면을 열고", lesson.instruction)
        self.assertIn("Space", lesson.instruction)

    def test_pause_menu_reopens_the_skill_screen_and_returns_to_menu(self):
        menu = PlayMenu()
        game = Game(blueprint_rooms(load_levels())[-1])
        display = Mock()
        display.work_section.return_value = None
        display.play_projection.return_value.screen.return_value = (800, 480)
        menu.offer(game)
        menu.open(display)
        button = next(button for button in menu.buttons if button.action == "blueprint_guide")
        left, bottom, right, top = button.bounds
        event = SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN, button=p.SDL_BUTTON_LEFT,
                                x=(left + right) // 2, y=HEIGHT - 1 - (bottom + top) // 2)

        menu.handle(event)
        self.assertEqual(menu.mode, "blueprint_guide")
        menu.handle(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_ESCAPE))
        self.assertEqual(menu.mode, "pause")
        self.assertEqual(menu.buttons[menu.selected], button)
        display.resume.assert_not_called()


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        self.levels = blueprint_rooms(load_levels())

    def explored_sewer(self):
        game = Game(self.levels[4])
        game.visited_cells.update((SEWER_ENTRY[0], SEWER_SUPPLIES[0]))
        return game

    def test_basic_wiring_prompts_belong_to_the_practice_editor(self):
        game = self.explored_sewer()
        campaign, practice = BlueprintEditor(game), PracticeBlueprintEditor(game)
        for editor in (campaign, practice):
            teaching = editor is practice
            self.assertEqual(bool(editor.drawing_hint(game)), teaching)
            editor.stroke.append(SEWER_SUPPLIES[0])
            self.assertEqual(bool(editor.drawing_hint(game)), teaching)
            editor.cancel_stroke()
            editor.change((Wire(SEWER_SUPPLIES),))
            self.assertEqual(bool(editor.drawing_hint(game)), teaching)
        game.state.wires = campaign.wires
        self.assertIn("경로", campaign.drawing_hint(game))

    def test_every_gate_type_keeps_its_frame_and_uses_its_own_panels(self):
        art = TopDownArt()
        cases = (
            (3, (4, 3), PRESSURE_GATE, "device_gates"),
            (5, (7, 2), LIGHT_GATE, "device_light_gates"),
            (5, (9, 2), WIRE_GATE, "device_wire_gates"),
            (7, (7, 5), WORKER_GATE, "device_worker_gates"),
        )
        for index, gate, design, atlas in cases:
            game = Game(self.levels[index])
            self.assertIs(gate_art(game.level, gate), design)
            self.assertEqual(art.sprites[design.frame][0], atlas)
            self.assertEqual(art.sprites[design.panel][0], atlas)
            for opening, status in ((0., "closed"), (.5, "held"), (1., "open")):
                entries = device_entries(game, {gate: status}, set(), False)
                self.assertTrue(entries[gate][1].startswith(design.label))
                with patch.object(art, "draw") as draws:
                    art.draw_gate(0, 0, 90, opening, design=design)
                self.assertEqual([call.args[0] for call in draws.call_args_list],
                                 [design.panel] * {0.: 1, .5: 2, 1.: 0}[opening] + [design.frame])

    def mouse(self, editor, game, cell, kind, button=p.SDL_BUTTON_LEFT):
        return self.pointer_at(editor, game, editor.paper.screen(cell), kind, button)

    def pointer_at(self, editor, game, point, kind, button=p.SDL_BUTTON_LEFT):
        x, y = point
        event = SimpleNamespace(type=kind, x=round(x), y=HEIGHT - 1 - round(y), button=button)
        return editor.handle(game, event)

    def draw(self, editor, game, route):
        self.mouse(editor, game, route[0], p.SDL_MOUSEBUTTONDOWN)
        for cell in route[1:-1]:
            self.mouse(editor, game, cell, p.SDL_MOUSEMOTION)
        self.mouse(editor, game, route[-1], p.SDL_MOUSEBUTTONUP)

    def apply(self, editor, game):
        event = SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_SPACE)
        self.assertEqual(editor.handle(game, event), "apply", editor.notice)
        return game.apply_wiring(editor.wires)

    def connect(self, game, *routes):
        editor = BlueprintEditor(game)
        for wire in editor.wires:
            self.mouse(editor, game, wire.plate, p.SDL_MOUSEBUTTONDOWN, p.SDL_BUTTON_RIGHT)
        for route in routes:
            self.draw(editor, game, route)
        self.apply(editor, game)

    def test_board_undo_reverts_only_last_wiring_once(self):
        game = Game(self.levels[1], keep_history=False)
        self.connect(game, STORAGE)
        self.connect(game, OSSUARY_EXIT)
        self.assertTrue(game.act("down"))
        position, moves = game.state.player, game.state.moves
        self.assertTrue(game.undo_wiring())
        self.assertEqual((game.state.player, game.state.moves), (position, moves))
        self.assertEqual(game.state.wires, (Wire(STORAGE),))
        self.assertFalse(game.undo_wiring())
        game.restart()
        self.assertFalse(game.undo_wiring())

    def test_reopen_retains_draft_and_unfinished_stroke_without_powering_gate(self):
        game = Game(self.levels[1])
        editor = BlueprintEditor(game)
        self.draw(editor, game, STORAGE)
        self.draw(editor, game, OSSUARY_EXIT[1:3])
        game.wiring_draft = editor.draft(game)
        reopened = BlueprintEditor(game)
        self.assertEqual(reopened.wires, (Wire(STORAGE),))
        self.assertEqual(reopened.stroke, list(OSSUARY_EXIT[1:3]))
        self.assertFalse(game.state.wires)
        self.draw(reopened, game, OSSUARY_EXIT[2:])
        self.assertTrue(self.apply(reopened, game))
        self.assertEqual(game.state.wires, (Wire(OSSUARY_EXIT),))
        game.restart()
        self.assertIsNone(game.wiring_draft)

    def test_close_mid_opening_reverses_the_visible_pose(self):
        game = Game(self.levels[0])
        editor = BlueprintEditor(game)
        opened = TAKE_OUT_SECONDS / 2
        display = Mock()
        with patch("game.blueprint_editor.perf_counter", return_value=editor.opened_at + opened):
            editor.begin_close("cancel")
            with patch.object(editor, "draw_opening") as draw:
                editor.draw(display, game)
            self.assertIsNone(editor.closing_result())
        self.assertIsNone(editor.closing.sheet)
        self.assertAlmostEqual(draw.call_args.args[2], opened)
        self.assertLess(editor.closing.duration, opened)

    def test_close_after_first_stroke_starts_from_full_sheet_and_locks_input(self):
        game = Game(self.levels[0])
        for action in PUSH_TO_PLATE[game.level.id]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertTrue(game.discover_conduit("down"))
        editor = BlueprintEditor(game)
        self.draw(editor, game, WORKSHOP_BYPASS)
        for key in (p.SDLK_RETURN, p.SDLK_KP_ENTER):
            self.assertIsNone(editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=key)))
            self.assertIsNone(editor.closing)
        result = editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_SPACE))
        self.assertEqual(result, "apply")
        editor.begin_close(result)
        closing = editor.closing
        self.assertEqual(closing.sheet, PAPER_BOUNDS)
        self.mouse(editor, game, WORKSHOP_BYPASS[0], p.SDL_MOUSEBUTTONDOWN, p.SDL_BUTTON_RIGHT)
        self.assertEqual(editor.wires, (Wire(WORKSHOP_BYPASS),))
        with patch("game.blueprint_editor.perf_counter", return_value=closing.began + closing.duration / 2):
            self.assertIsNone(editor.closing_result())
        with patch("game.blueprint_editor.perf_counter", return_value=closing.began + closing.duration):
            self.assertEqual(editor.closing_result(), "apply")

    def test_tab_shows_the_room_only_while_held_and_keeps_the_draft(self):
        game = self.explored_sewer()
        self.connect(game, SEWER_SUPPLIES)
        editor = BlueprintEditor(game)
        self.mouse(editor, game, SEWER_ENTRY[0], p.SDL_MOUSEBUTTONDOWN)
        self.mouse(editor, game, SEWER_ENTRY[1], p.SDL_MOUSEMOTION)
        draft = tuple(editor.stroke), tuple(tuple(points) for points in editor.ink), editor.wires
        editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_TAB))
        display = Mock()
        with patch.object(editor, "draw_room_reference") as room, patch.object(editor, "draw_editor") as paper:
            editor.draw(display, game)
            room.assert_called_once_with(display, game)
            paper.assert_not_called()
            self.mouse(editor, game, SEWER_ENTRY[2], p.SDL_MOUSEMOTION)
            self.mouse(editor, game, SEWER_ENTRY[-1], p.SDL_MOUSEBUTTONUP)
            self.mouse(editor, game, SEWER_SUPPLIES[0], p.SDL_MOUSEBUTTONDOWN, p.SDL_BUTTON_RIGHT)
            self.assertIsNone(editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_SPACE)))
            editor.handle(game, SimpleNamespace(type=p.SDL_KEYUP, key=p.SDLK_TAB))
            editor.draw(display, game)
            paper.assert_called_once_with(display, game)
        self.assertEqual((tuple(editor.stroke), tuple(tuple(points) for points in editor.ink), editor.wires), draft)
        self.draw(editor, game, SEWER_ENTRY[1:])
        self.assertTrue(self.apply(editor, game))
        self.assertEqual(game.state.wires, (Wire(SEWER_SUPPLIES), Wire(SEWER_ENTRY)))

    def test_blueprint_reveals_visited_sections_and_blocks_hidden_editing(self):
        game = Game(self.levels[4])
        editor = BlueprintEditor(game)
        opening_section = editor.section
        self.assertEqual(editor.visible, opening_section.floor | opening_section.walls)
        self.assertTrue(editor.visible.isdisjoint(SEWER_SUPPLIES))
        self.draw(editor, game, SEWER_SUPPLIES)
        self.assertEqual(editor.wires, ())
        self.assertIn("먼저 이 구역", editor.notice)
        self.assertTrue(set(SEWER_SUPPLIES) <= BlueprintEditor(game, limit_to_discovered=False).visible)

        for action in (*SEWER_SEND, *SEWER_RETURN, *SEWER_PRESS_ENTRY):
            self.assertTrue(play_action(game, action), game.message)
        editor = BlueprintEditor(game)
        self.assertTrue(opening_section.floor <= editor.visible)
        self.assertTrue(editor.visible.isdisjoint(SEWER_SUPPLIES))
        self.connect(game, SEWER_ENTRY)
        self.assertTrue(game.act("down"), game.message)
        self.assertTrue(game.act("down"), game.message)
        editor = BlueprintEditor(game)
        self.assertTrue(set(SEWER_SUPPLIES) <= editor.section.floor)
        self.assertTrue(set(SEWER_ENTRY) <= editor.visible)
        self.assertFalse(set(SEWER_ENTRY) <= editor.section.floor)
        self.assertTrue(game.undo())
        self.assertTrue(set(SEWER_SUPPLIES) <= BlueprintEditor(game).visible)
        game.restart()
        self.assertEqual(BlueprintEditor(game).visible, opening_section.floor | opening_section.walls)

    def test_the_same_pressure_plate_can_switch_doors(self):
        game = Game(self.levels[1])
        for action in PUSH_TO_PLATE[game.level.id]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.connect(game, STORAGE[::-1])  # 문에서 발판으로 그려도 된다.
        self.assertEqual(game.state.wires, (Wire(STORAGE),))
        self.assertEqual(game.gate_status(STORAGE[-1]), "open")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "closed")

        for action in ("left", "up", "right", "left"):
            self.assertTrue(play_action(game, action), game.message)
        self.assertFalse(game.plate_pressed(STORAGE[0]))
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.assertTrue(game.act("right"))
        self.assertTrue(game.plate_pressed(STORAGE[0]))
        editor = BlueprintEditor(game)
        self.draw(editor, game, OSSUARY_EXIT[1:])
        self.apply(editor, game)
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "open")
        self.assertTrue(game.undo())
        self.assertEqual(game.gate_status(STORAGE[-1]), "open")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "closed")

    def test_partial_edit_replaces_only_the_dragged_section(self):
        game = Game(self.levels[1])
        self.connect(game, STORAGE)
        editor = BlueprintEditor(game)
        section = ((3, 3), (3, 2), (2, 2))
        self.mouse(editor, game, section[0], p.SDL_MOUSEBUTTONDOWN)
        for cell in section[1:]:
            self.mouse(editor, game, cell, p.SDL_MOUSEMOTION)
        self.assertEqual(editor.preview_wire_length(game), 4)
        self.mouse(editor, game, section[-1], p.SDL_MOUSEBUTTONUP)
        revised = (Wire(section[::-1] + STORAGE[3:]),)
        self.assertEqual(editor.wires, revised)
        self.assertEqual(game.state.wires, (Wire(STORAGE),))
        editor.undo()
        self.assertEqual(editor.wires, (Wire(STORAGE),))
        self.draw(editor, game, section[::-1])
        self.assertTrue(self.apply(editor, game))
        self.assertEqual(game.state.wires, revised)
        self.assertEqual(game.state.moves, 0)

    def test_pencil_follows_mouse_inside_the_cell_and_crosses_edges_in_order(self):
        game = Game(self.levels[1])
        editor = BlueprintEditor(game)
        start = STORAGE[0]
        self.mouse(editor, game, start, p.SDL_MOUSEBUTTONDOWN)
        x, y = editor.paper.screen(start)
        point = round(x + 5), round(y - editor.paper.half_width + 4)
        self.pointer_at(editor, game, point, p.SDL_MOUSEMOTION)
        self.assertEqual(editor.ink_tip, point)
        self.assertEqual(editor.stroke, [start])

        self.mouse(editor, game, (3, 3), p.SDL_MOUSEMOTION)
        self.assertEqual(editor.stroke, [start, (2, 3), (3, 3)])
        self.assertEqual(editor.preview_wire_length(game), 2)
        self.mouse(editor, game, (2, 3), p.SDL_MOUSEMOTION)
        self.assertEqual(editor.stroke, [start, (2, 3)])
        self.assertEqual(editor.preview_wire_length(game), 1)
        self.assertEqual(len(editor.ink), len(editor.stroke))

    def test_eraser_button_removes_one_draft_wire_and_undo_restores_it(self):
        game = self.explored_sewer()
        self.connect(game, SEWER_ENTRY, SEWER_SUPPLIES)
        editor = BlueprintEditor(game)
        original = editor.wires
        left, bottom, right, top = next(button.bounds for button in TOOLS if button.action == "eraser")
        self.pointer_at(editor, game, ((left + right) / 2, (bottom + top) / 2), p.SDL_MOUSEBUTTONDOWN)
        self.assertEqual(editor.tool, "eraser")
        self.mouse(editor, game, SEWER_ENTRY[1], p.SDL_MOUSEBUTTONDOWN)
        self.mouse(editor, game, SEWER_ENTRY[1], p.SDL_MOUSEBUTTONUP)
        self.assertEqual(editor.wires, (Wire(SEWER_SUPPLIES),))
        self.assertEqual(game.state.wires, original)
        editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_z))
        self.assertEqual(editor.wires, (Wire(SEWER_SUPPLIES),))
        left, bottom, right, top = next(button.bounds for button in BUTTONS if button.action == "undo")
        self.pointer_at(editor, game, ((left + right) / 2, (bottom + top) / 2), p.SDL_MOUSEBUTTONDOWN)
        self.assertEqual(editor.wires, original)

    def test_wall_and_incomplete_stroke_leave_applied_route_alone(self):
        game = Game(self.levels[1])
        self.connect(game, STORAGE)
        editor = BlueprintEditor(game)
        self.draw(editor, game, ((2, 2), (3, 2), (4, 2)))
        self.assertIn("회색 칸", editor.notice)
        self.assertEqual(editor.wires, (Wire(STORAGE),))
        self.assertIsNone(editor.activate("apply"))
        self.assertEqual(editor.activate("cancel"), "cancel")
        self.assertEqual(game.state.wires, (Wire(STORAGE),))

    def test_early_rooms_require_both_a_rubble_push_and_applied_wiring(self):
        for level, route in zip(self.levels[:3], (WORKSHOP_BYPASS, STORAGE, LOWER_SUPPLIES), strict=True):
            with self.subTest(room=level.id):
                game = Game(level)
                plate, gate = route[0], route[-1]
                self.assertFalse(game.state.rubble.intersection(level.paint_plates))
                self.assertFalse(game.plate_pressed(plate))
                self.assertFalse(game.walkable(gate))
                if level.id == "stage_01":
                    self.assertEqual(first_room_hint(game).title, "잔해로 발판 누르기")
                for action in PUSH_TO_PLATE[level.id]:
                    self.assertTrue(play_action(game, action), game.message)
                if level.id == "stage_01":
                    self.assertTrue(game.discover_conduit("down"))
                self.assertIn(plate, game.state.rubble)
                self.assertTrue(game.plate_pressed(plate))
                self.assertTrue(all(game.gate_status(pos) == "closed" for pos in level.paint_gates))
                self.connect(game, route)
                self.assertTrue(game.walkable(gate))
                self.assertTrue(all(game.gate_status(pos) == "closed" for pos in level.paint_gates - {gate}))
                self.connect(game)
                self.assertEqual(game.state.wires, ())
                self.assertTrue(game.plate_pressed(plate))
                self.assertFalse(game.walkable(gate))

    def test_first_room_only_accepts_safe_return_wire_before_activation(self):
        game = Game(self.levels[0], keep_history=False)
        actions = blueprint_actions(game.level.id)
        for action in actions[:WORKSHOP_ACTIVATION - 1]:
            self.assertTrue(play_action(game, action), game.message)
            if game.conduit_at():
                hidden = BlueprintEditor(game)
                self.draw(hidden, game, WORKSHOP_BYPASS)
                self.assertEqual(hidden.wires, ())
                self.assertIn((4, 4), hidden.walls)
                with self.assertRaises(ValueError):
                    game.validate_wiring((Wire(WORKSHOP_BYPASS),))
                self.assertIsNone(room_inspection_target(game, RoomLook("up")))
                self.assertFalse(game.discover_conduit("up"))
                self.assertTrue(room_inspection_target(game, RoomLook("down")).ready)
                moves = game.state.moves
                self.assertTrue(game.discover_conduit("down"))
                self.assertEqual(game.state.moves, moves)
                self.assertNotIn((4, 4), BlueprintEditor(game).walls)
        lever, = game.level.levers
        self.assertFalse(game.act("interact"))
        self.assertIn("출구 문을 먼저", game.message)
        editor = BlueprintEditor(game)
        self.draw(editor, game, WORKSHOP_EXIT)
        self.assertIn("도선 7/3칸", editor.notice)
        self.assertEqual(editor.wires, ())

        self.connect(game, WORKSHOP_BYPASS)
        gate = WORKSHOP_EXIT[-1]
        self.assertEqual(game.gate_status(gate), "open")
        self.assertFalse(game.walkable((4, 4)))
        self.assertTrue(game.activate_traps(lever), game.message)
        self.assertTrue(game.state.active)
        self.assertEqual(game.gate_status(gate), "open")
        for action in actions[WORKSHOP_ACTIVATION:]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertTrue(game.state.cleared)
        game.restart()
        self.assertIn((4, 4), BlueprintEditor(game).walls)

    def test_activated_trap_cuts_existing_wire_and_editor_can_route_around_it(self):
        level = self.levels[2]
        game = Game(level)
        actions = blueprint_actions(level.id)
        for turn, action in enumerate(actions[:CRYPT_ACTIVATION - 1], 1):
            if port := game.conduit_at():
                self.assertTrue(game.discover_conduit(port[1]))
            if routes := WIRING_TURNS[level.id].get(turn):
                self.connect(game, *routes)
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.state.installed, level.traps)
        gate = UPPER_SUPPLIES[-1]
        trap, = level.traps.intersection(UPPER_SUPPLIES)
        self.assertEqual(game.gate_status(gate), "open")
        before = game.state
        self.assertTrue(game.act("interact"))
        self.assertIn("배선을 끊었습니다", game.message)
        self.assertEqual(game.state.wires, before.wires)
        self.assertEqual(wire_obstructions(level, game.state, before.wires[0]), ((trap, "가동된 함정"),))
        self.assertEqual(game.gate_status(gate), "closed")
        feedback = CircuitFeedback()
        feedback.changed(game, before, 1.0)
        self.assertEqual(feedback.blocked_at, {trap: 1.0})

        editor = BlueprintEditor(game)
        self.draw(editor, game, (UPPER_SUPPLIES[4], trap))
        self.assertIn("가동된 함정", editor.notice)
        self.assertEqual(editor.wires, before.wires)
        self.connect(game, LOWER_BYPASS)
        self.assertEqual(game.gate_status(LOWER_BYPASS[-1]), "open")
        for action in actions[CRYPT_ACTIVATION:]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertTrue(game.state.cleared)

    def test_archive_wire_crosses_both_visible_conduit_mouths(self):
        game = Game(self.levels[2])
        game.state.player = (3, 6)
        game.state.rubble = {(2, 4)}
        self.assertTrue(game.discover_conduit("right"))
        self.assertTrue(game.apply_wiring((Wire(LOWER_BYPASS),)))
        self.assertEqual(game.gate_status((5, 5)), "open")
        board = TopDownBoard.fit(game.level.width, game.level.height, game.level.walls)
        with (patch("game.circuit_art.alpha_blend", return_value=nullcontext()),
              patch("game.circuit_art.cable") as cables,
              patch("game.circuit_art.socket"), patch.object(p, "draw_line")):
            CircuitFeedback().draw(game, board, Mock(), 0.)
        west_x, west_y = board.screen((3.345, 6))
        north_x, north_y = board.screen((4, 5.345))
        segments = [call.args[:2] for call in cables.call_args_list]
        self.assertTrue(any(y == ny == west_y and min(x, nx) <= west_x <= max(x, nx)
                            for (x, y), (nx, ny) in segments))
        self.assertTrue(any(x == nx == north_x and min(y, ny) <= north_y <= max(y, ny)
                            for (x, y), (nx, ny) in segments))
        self.assertEqual(sum(board.screen((4, 6)) in edge for edge in segments), 2)

    def test_relay_block_switches_between_the_two_storage_doors(self):
        game = Game(self.levels[5])
        north, south = (7, 2), (8, 7)
        self.assertEqual((game.gate_status(north), game.gate_status(south)), ("open", "closed"))
        for action in RELAY_OPENING:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual((game.gate_status(north), game.gate_status(south)), ("closed", "open"))

    def test_sewer_rubble_moves_off_wire_and_onto_the_plate(self):
        game = self.explored_sewer()
        self.connect(game, SEWER_ENTRY, SEWER_SUPPLIES)
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), ((SEWER_ENTRY[1], "잔해"),))
        self.assertEqual(game.gate_status(SEWER_ENTRY[-1]), "closed")
        for action in [*SEWER_SEND, *SEWER_RETURN, "left"]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertIn(SEWER_ENTRY[0], game.state.rubble)
        self.assertEqual(game.state.wires, (Wire(SEWER_ENTRY), Wire(SEWER_SUPPLIES)))
        self.assertEqual(game.gate_status(SEWER_ENTRY[-1]), "open")

    def test_sewer_chute_delivers_across_the_wall_and_supplies_require_the_lower_plate(self):
        game = self.explored_sewer()
        inlet, outlet = next(iter(game.level.chutes.items()))
        self.assertEqual((inlet, outlet), ((11, 4), (7, 6)))
        self.assertNotIn(outlet, game.level.plates)
        self.connect(game, SEWER_ENTRY, SEWER_SUPPLIES)
        for action in SEWER_SEND:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.state.items[outlet], "bone")
        self.assertFalse(game.plate_pressed(SEWER_SUPPLIES[0]))
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "closed")
        for action in [*SEWER_RETURN, *SEWER_PRESS_ENTRY, *SEWER_WEIGHT]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertIn(SEWER_SUPPLIES[0], game.state.rubble)
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "open")
        self.assertTrue(game.apply_wiring((Wire(SEWER_ENTRY),)))
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "closed")
        self.assertIsNone(find_path(game, outlet))

    def test_sewer_paired_doors_trap_a_bone_left_on_the_doorway(self):
        game = Game(self.levels[4])
        for action in [*SEWER_SEND[:-1], *SEWER_RETURN[:4]]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual((game.state.player, game.state.carrying), ((6, 4), "bone"))
        self.assertEqual((game.gate_status((5, 4)), game.gate_status((7, 4))), ("closed", "open"))
        self.assertFalse(game.act("interact"))
        self.assertFalse(game.act("drop"))
        self.assertFalse(game.act("left"))
        for action in ("right", "drop", "left", "interact", "interact"):
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.state.items[(7, 4)], "bone")
        self.assertEqual((game.gate_status((5, 4)), game.gate_status((7, 4))), ("open", "held"))
        self.assertFalse(game.act("right"))
        self.assertIsNone(find_path(game, (7, 4)))

    def test_sewer_upper_bone_cannot_reach_the_bench_without_the_chute(self):
        level = self.levels[4]
        pair = {gate: level.gates[gate] for gate in ((5, 4), (7, 4))}
        mirror, = level.mirrors - level.movable_mirrors
        state = Game(level).state
        floor = {(x, y) for y in range(level.height) for x in range(level.width)} - level.walls
        fixtures = fixed_devices(level, state) | level.gates.keys() | level.plates | set(level.chutes.values())
        mirror_cells = (floor - fixtures) | level.movable_mirrors
        # 다른 거울을 어떤 허용 칸과 각도에 놓아도 두 문에 별도 전원을 줄 수 없다.
        for rotation, expected in enumerate(({pair[(7, 4)]}, set(), {pair[(5, 4)]}, set())):
            state.movable_mirrors = set()
            state.mirror_rotations = {mirror: rotation}
            self.assertEqual(trace_magic(level, state)[1].intersection(pair.values()), expected)
            for cell in mirror_cells:
                state.movable_mirrors = {cell}
                for other_rotation in range(4):
                    state.mirror_rotations = {mirror: rotation, cell: other_rotation}
                    self.assertLessEqual(trace_magic(level, state)[1].intersection(pair.values()), expected)

        # 다른 문을 모두 열고 가변 장애물을 치운 상태에서도 상단 뼈의 납품이 불가능해야 한다.
        upper_bone, = (pos for pos in level.initial_items if pos[1] < 5)
        relaxed = replace(level, gates=pair, paint_plates=frozenset(), rubble=frozenset(),
                          mirrors=frozenset({mirror}), movable_mirrors=frozenset(),
                          initial_items={upper_bone: "bone"})
        game = Game(relaxed)
        queue = deque([game.state])
        seen = {key(game.state)}
        while queue:
            state = queue.popleft()
            self.assertFalse(state.bench_bones)
            for action in (*DIRECTIONS, "interact", "drop"):
                game.state, game.history = state, []
                if action == "interact" and game._interaction(state)[0] == "send_bone":
                    continue
                if game.act(action) and (token := key(game.state)) not in seen:
                    seen.add(token)
                    queue.append(game.state)

    def test_combined_budget_rejects_an_extra_detour(self):
        game = self.explored_sewer()
        long_exit = ((1, 5), (1, 4), (2, 4), (2, 5), *SEWER_ENTRY[2:])
        editor = BlueprintEditor(game)
        self.draw(editor, game, SEWER_SUPPLIES)
        self.assertEqual(editor.preview_wire_length(game), 4)
        self.draw(editor, game, long_exit)
        self.assertIn("도선 9/7칸", editor.notice)
        self.assertEqual(editor.preview_wire_length(game), 9)
        self.assertEqual(editor.wires, (Wire(SEWER_SUPPLIES),))
        self.assertEqual(game.state.wires, ())

    def test_expanded_workspaces_keep_materials_and_exits_behind_their_doors(self):
        checks = ((0, (4, 5), (6, 5)), (1, (5, 3), (8, 2)), (1, (2, 6), (1, 7)),
                  (2, (5, 2), (8, 1)), (2, (5, 5), (7, 7)),
                  (3, (4, 3), (5, 2)), (3, (5, 5), (6, 6)), (3, (8, 5), (11, 6)),
                  (4, (5, 4), (2, 1)), (4, (7, 4), (10, 2)),
                  (4, (6, 7), (7, 7)), (4, (3, 6), (1, 9)), (4, (2, 8), (1, 9)),
                  (5, (7, 2), (11, 1)), (5, (9, 2), (11, 1)), (5, (8, 7), (9, 8)),
                  (5, (2, 8), (2, 10)),
                  (6, (4, 3), (2, 4)), (6, (3, 6), (2, 8)), (6, (9, 6), (8, 9)),
                  (7, (6, 3), (8, 1)), (7, (7, 5), (10, 6)), (7, (7, 6), (10, 6)),
                  (7, (6, 7), (1, 8)), (7, (3, 9), (3, 10)))
        for index, gate, goal in checks:
            with self.subTest(room=index + 1, gate=gate, goal=goal):
                game = Game(self.levels[index])
                game.state.rubble.clear()
                game.state.movable_mirrors.clear()
                with patch.object(game, "gate_status", return_value="open"):
                    self.assertIsNotNone(find_path(game, goal))
                with patch.object(game, "gate_status", side_effect=lambda pos, _: "closed" if pos == gate else "open"):
                    self.assertIsNone(find_path(game, goal))

    def test_wall_partitions_leave_work_areas_accessible_through_their_passages(self):
        passages = ((0, (4, 1), (4, 3), (2, 2)), (1, (8, 3), (7, 5), (8, 4)),
                    (3, (3, 6), (4, 7), (3, 7)), (5, (3, 6), (5, 6), (4, 6)),
                    (6, (6, 6), (6, 8), (6, 7)))
        for index, start, goal, passage in passages:
            with self.subTest(room=index + 1, passage=passage):
                game = Game(self.levels[index])
                game.state.player = start
                game.state.rubble.clear()
                self.assertIsNotNone(find_path(game, goal))
                game.level = replace(game.level, walls=game.level.walls | {passage})
                self.assertIsNone(find_path(game, goal))

    def test_palace_worker_leaving_the_mark_closes_the_recording_gate(self):
        game = Game(self.levels[-1])
        for action in PALACE_OPENING + "down down right right up left left left".split():
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.gate_status((7, 5)), "open")
        self.assertTrue(game.act("down"))
        self.assertEqual(game.gate_status((7, 5)), "closed")
        self.assertFalse(game.act("down"))
        for action in "right up up".split():
            self.assertTrue(game.act(action), game.message)
        self.assertTrue(game.reset_worker_recording())
        self.assertTrue(game.act("interact"))
        for action in PALACE_RECORDING:
            self.assertTrue(game.act(action), game.message)
        self.assertTrue(game.act("down"))

    def test_palace_worker_holds_the_passage_for_return_trips_before_repair(self):
        game = Game(self.levels[-1])
        outer, inner, seal = (7, 5), (7, 6), (8, 3)
        game.state.player = (3, 3)
        self.assertFalse(game.act("right"))
        self.assertEqual(game.state.movable_mirrors, {(4, 3)})
        game.restart()
        for action in PALACE_OPENING + PALACE_RECORDING[:-1]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertFalse(game.state.echo.remaining)
        self.assertIn(seal, pressed_worker_seals(game))
        for action in "down down down up up up".split():
            self.assertTrue(game.act(action), game.message)
            self.assertEqual(game.gate_status(outer), "open")
            self.assertEqual(game.gate_status(inner), "open")
        self.assertTrue(game.act(PALACE_RECORDING[-1]))
        for action in PALACE_BALLAST:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.state.items[(7, 8)], "part")
        self.connect(game, PALACE_ENTRY)
        for action in PALACE_RUBBLE:
            self.assertTrue(play_action(game, action), game.message)
        self.assertIn((3, 6), game.state.rubble)
        for action in PALACE_REPAIR[:7]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertEqual(game.state.carrying, "part")
        self.assertEqual(game.gate_status((6, 7)), "closed")
        self.connect(game, PALACE_RETURN)
        self.assertEqual(game.gate_status((6, 7)), "open")
        for action in PALACE_REPAIR[7:]:
            self.assertTrue(play_action(game, action), game.message)
        self.assertTrue(game.state.active)
        self.assertEqual(game.conduit_at(), ((3, 7), "up"))
        self.assertFalse(game.discover_conduit("down"))
        with self.assertRaisesRegex(ValueError, "회색 칸"):
            game.validate_wiring((Wire(PALACE_EXIT),))
        detour = ((3, 6), (4, 6), (5, 6), (5, 7), (5, 8), (4, 8), (3, 8), (3, 9))
        with self.assertRaisesRegex(ValueError, "7/5"):
            game.validate_wiring((Wire(detour),))
        self.assertTrue(game.discover_conduit("up"))
        self.connect(game, PALACE_EXIT)
        self.assertEqual(game.gate_status((3, 9)), "open")
        self.assertTrue(game.act("down"))
        self.assertTrue(game.act("down"))
        self.assertTrue(game.state.cleared)
