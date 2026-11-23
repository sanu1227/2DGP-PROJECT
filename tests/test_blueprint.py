"""도면 입력과 일부 수정, 적용 후 문 작동과 본편 완주를 검증한다."""

import unittest
from collections import deque
from types import SimpleNamespace
from dataclasses import replace
from unittest.mock import Mock, patch

import pico2d.pico2d as p
from game.blueprint_editor import BUTTONS, BlueprintEditor, PAPER_BOUNDS, TAKE_OUT_SECONDS, TOOLS
from game.blueprint_rooms import blueprint_rooms
from game.front_end import FrontEnd
from game.layout import HEIGHT
from game.levels import DIRECTIONS, Wire, load_levels
from game.mechanics import fixed_devices, trace_magic, wire_obstructions
from game.model import Game
from game.navigation import find_path
from game.play_menu import PlayMenu
from game.topdown import device_entries
from game.tutorial import device_introductions, first_room_hint
from tests.solutions import SOLUTIONS
from tools.solve_levels import key


WORKSHOP_EXIT = ((5, 3), (4, 3), (3, 3), (2, 3), (2, 4), (2, 5), (3, 5), (4, 5))
STORAGE = ((2, 2), (2, 3), (3, 3), (4, 3), (5, 3))
OSSUARY_EXIT = ((2, 2), (2, 3), (2, 4), (2, 5), (2, 6))
LOWER_SUPPLIES = ((2, 4), (2, 5), (3, 5), (4, 5), (5, 5))
UPPER_SUPPLIES = ((2, 4), (1, 4), (1, 3), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2))
POWER_EXIT = ((2, 2), (2, 3), (3, 3), (3, 4), (3, 5), (2, 5), (2, 6), (2, 7), (2, 8))
SEWER_ENTRY = ((1, 5), (2, 5), (3, 5), (3, 6))
SEWER_SUPPLIES = ((6, 9), (5, 9), (5, 8), (5, 7))
SEWER_SEND = ("down down down right right right right right interact interact right up up right interact "
              "down right down right right interact").split()
SEWER_RETURN = "left left left left left interact interact left left up left interact left right down down".split()
SEWER_PRESS_ENTRY = ["left", "right"]
SEWER_WEIGHT = "down down down down right right up".split()
SEWER_ASSEMBLY = ("up right up interact right down right right interact down interact "
                  "up interact").split()
SEWER_ACTIONS = [*SEWER_SEND, *SEWER_RETURN, *SEWER_PRESS_ENTRY, *SEWER_WEIGHT, *SEWER_ASSEMBLY,
                 *("left left left left left left up up up up left up up interact down down right down "
                   "down down down down left left down").split()]
PALACE_EXIT = ((2, 8), (3, 8), (4, 8), (4, 7), (4, 6), (5, 6), (6, 6), (7, 6), (8, 6))
PALACE_STORAGE = ((3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (7, 2), (8, 2))
PALACE_PREPARE_EXIT = "interact down left down up right right right right right".split()
PALACE_APPROACH = [*PALACE_PREPARE_EXIT,
                   *("right right down down right interact left up up left left left left left down down down "
                     "left left left interact right right up right up up interact interact left up up up left "
                     "up up right right right left right left right right right right").split()]
VAULT_LOCKER = ((2, 4), (3, 4), (4, 4), (4, 5), (4, 6), (3, 6))
VAULT_EXIT = ((7, 2), (7, 3), (7, 4), (7, 5), (8, 5), (9, 5), (9, 6))

WIRING_TURNS = {
    "stage_01": {24: (WORKSHOP_EXIT,)},
    "stage_02": {16: (STORAGE,), 41: (OSSUARY_EXIT,)},
    "stage_03": {12: (LOWER_SUPPLIES,), 45: (UPPER_SUPPLIES,)},
    "stage_04": {
        16: (((3, 5), (4, 5), (5, 5)),),
        35: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5), (6, 5), (7, 5), (8, 5)),),
        47: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5)),),
    },
    "stage_05": {len(SEWER_SEND) + len(SEWER_RETURN) + len(SEWER_PRESS_ENTRY) + 1: (SEWER_ENTRY, SEWER_SUPPLIES)},
    "stage_06": {33: (((6, 3), (7, 3), (7, 2), (8, 2), (9, 2)),), 112: (POWER_EXIT,)},
    "stage_07": {18: (VAULT_LOCKER,), 59: (VAULT_LOCKER, VAULT_EXIT)},
    "stage_08": {len(PALACE_PREPARE_EXIT) + 1: (PALACE_EXIT,),
                 len(PALACE_APPROACH) + 1: (PALACE_EXIT, PALACE_STORAGE)},
}

PUSH_TO_PLATE = {
    "stage_01": ("right", "down", "down", "right", "right"),
    "stage_02": ("down", "down", "down", "right", "up"),
    "stage_03": ("down", "down", "down", "down", "down", "down", "right", "up", "up"),
}

RELAY_OPENING = ["right", "right", "down", "right", *SOLUTIONS["stage_06"][4:12]]


def palace_actions():
    # 상층 문을 지나 기록실에서 인부를 보내고 오른쪽 보관실 부품을 꺼낸다.
    storage = ("down down right down right down up left up left right right up right interact left "
               "down left left up up left left left down interact up").split()
    # 함정을 복구한 뒤 하층 작업실 레버를 당기고 출구로 돌아간다.
    finish = ("left left left down down right down down down right interact interact down down down right right "
              "interact left left up up up right right right right down right").split()
    return [*PALACE_APPROACH, *storage, *finish]


class BlueprintGuideTests(unittest.TestCase):
    def test_onboarding_opens_the_skill_screen_before_room_one(self):
        front = FrontEnd(audio=Mock())
        front.levels = blueprint_rooms(load_levels())
        front.activate("controls")
        enter = SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_RETURN)
        escape = SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_ESCAPE)

        front.handle(enter)
        self.assertEqual(front.buttons[0].label, "마력 배선 안내")
        self.assertNotEqual(front.handle(enter), "start")
        self.assertEqual(front.screen, "blueprint_guide")
        front.handle(escape)
        self.assertEqual((front.screen, front.guide_page), ("controls", 1))
        front.handle(enter)
        self.assertEqual(front.handle(enter), "start")

    def test_pause_menu_reopens_the_skill_screen_and_returns_to_menu(self):
        menu = PlayMenu()
        game = Game(blueprint_rooms(load_levels())[-1])
        display = Mock()
        menu.offer(game, display)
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
        event = SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_RETURN)
        self.assertEqual(editor.handle(game, event), "apply", editor.notice)
        return game.apply_wiring(editor.wires)

    def connect(self, game, *routes):
        editor = BlueprintEditor(game)
        for wire in editor.wires:
            self.mouse(editor, game, wire.plate, p.SDL_MOUSEBUTTONDOWN, p.SDL_BUTTON_RIGHT)
        for route in routes:
            self.draw(editor, game, route)
        self.apply(editor, game)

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
        editor = BlueprintEditor(game)
        self.draw(editor, game, WORKSHOP_EXIT)
        editor.begin_close("apply")
        closing = editor.closing
        self.assertEqual(closing.sheet, PAPER_BOUNDS)
        self.mouse(editor, game, WORKSHOP_EXIT[0], p.SDL_MOUSEBUTTONDOWN, p.SDL_BUTTON_RIGHT)
        self.assertEqual(editor.wires, (Wire(WORKSHOP_EXIT),))
        with patch("game.blueprint_editor.perf_counter", return_value=closing.began + closing.duration / 2):
            self.assertIsNone(editor.closing_result())
        with patch("game.blueprint_editor.perf_counter", return_value=closing.began + closing.duration):
            self.assertEqual(editor.closing_result(), "apply")

    def test_tab_shows_the_room_only_while_held_and_keeps_the_draft(self):
        game = Game(self.levels[4])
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
            self.assertIsNone(editor.handle(game, SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_RETURN)))
            editor.handle(game, SimpleNamespace(type=p.SDL_KEYUP, key=p.SDLK_TAB))
            editor.draw(display, game)
            paper.assert_called_once_with(display, game)
        self.assertEqual((tuple(editor.stroke), tuple(tuple(points) for points in editor.ink), editor.wires), draft)
        self.draw(editor, game, SEWER_ENTRY[1:])
        self.assertTrue(self.apply(editor, game))
        self.assertEqual(game.state.wires, (Wire(SEWER_SUPPLIES), Wire(SEWER_ENTRY)))

    def test_the_same_pressure_plate_can_switch_doors(self):
        game = Game(self.levels[1])
        for action in PUSH_TO_PLATE[game.level.id]:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.connect(game, STORAGE[::-1])  # 문에서 발판으로 그려도 된다.
        self.assertEqual(game.state.wires, (Wire(STORAGE),))
        self.assertEqual(game.gate_status(STORAGE[-1]), "open")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "closed")

        for action in ("left", "up", "right", "left"):
            self.assertTrue(game.act(action), game.message)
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
        self.draw(editor, game, section)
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
        self.mouse(editor, game, (2, 3), p.SDL_MOUSEMOTION)
        self.assertEqual(editor.stroke, [start, (2, 3)])
        self.assertEqual(len(editor.ink), len(editor.stroke))

    def test_eraser_button_removes_one_draft_wire_and_undo_restores_it(self):
        game = Game(self.levels[4])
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
        for level, route in zip(self.levels[:3], (WORKSHOP_EXIT, STORAGE, LOWER_SUPPLIES), strict=True):
            with self.subTest(room=level.id):
                game = Game(level)
                plate, gate = route[0], route[-1]
                self.assertFalse(game.state.rubble.intersection(level.paint_plates))
                self.assertFalse(game.plate_pressed(plate))
                self.assertFalse(game.walkable(gate))
                if level.id == "stage_01":
                    self.assertEqual(first_room_hint(game).title, "잔해로 발판 누르기")
                for action in PUSH_TO_PLATE[level.id]:
                    self.assertTrue(game.act(action), game.message)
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

    def test_moving_a_real_obstacle_restores_a_saved_wire(self):
        game = Game(self.levels[5])
        detour = ((2, 2), (3, 2), (3, 3), (3, 4), (3, 5), (4, 5), (5, 5),
                  (5, 6), (4, 6), (3, 6), (2, 6), (2, 7), (2, 8))
        self.connect(game, detour)
        self.assertEqual(game.state.wires, (Wire(detour),))
        self.assertEqual(game.gate_status(detour[-1]), "closed")
        for action in RELAY_OPENING:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual(game.state.wires, (Wire(detour),))
        self.assertEqual(game.gate_status(detour[-1]), "open")

    def test_sewer_rubble_moves_off_wire_and_onto_the_plate(self):
        game = Game(self.levels[4])
        self.connect(game, SEWER_ENTRY, SEWER_SUPPLIES)
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), ((SEWER_ENTRY[1], "잔해"),))
        self.assertEqual(game.gate_status(SEWER_ENTRY[-1]), "closed")
        for action in [*SEWER_SEND, *SEWER_RETURN, "left"]:
            self.assertTrue(game.act(action), game.message)
        self.assertIn(SEWER_ENTRY[0], game.state.rubble)
        self.assertEqual(game.state.wires, (Wire(SEWER_ENTRY), Wire(SEWER_SUPPLIES)))
        self.assertEqual(game.gate_status(SEWER_ENTRY[-1]), "open")

    def test_sewer_chute_delivers_across_the_wall_and_supplies_require_the_lower_plate(self):
        game = Game(self.levels[4])
        inlet, outlet = next(iter(game.level.chutes.items()))
        self.assertEqual((inlet, outlet), ((11, 4), (6, 6)))
        self.assertNotIn(outlet, game.level.plates)
        self.connect(game, SEWER_ENTRY, SEWER_SUPPLIES)
        for action in SEWER_SEND:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual(game.state.items[outlet], "bone")
        self.assertFalse(game.plate_pressed(SEWER_SUPPLIES[0]))
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "closed")
        for action in [*SEWER_RETURN, *SEWER_PRESS_ENTRY, *SEWER_WEIGHT]:
            self.assertTrue(game.act(action), game.message)
        self.assertIn(SEWER_SUPPLIES[0], game.state.rubble)
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "open")
        self.assertTrue(game.apply_wiring((Wire(SEWER_ENTRY),)))
        self.assertEqual(game.gate_status(SEWER_SUPPLIES[-1]), "closed")
        self.assertIsNone(find_path(game, outlet))

    def test_sewer_paired_doors_trap_a_bone_left_on_the_doorway(self):
        game = Game(self.levels[4])
        for action in [*SEWER_SEND[:-1], *SEWER_RETURN[:5]]:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual((game.state.player, game.state.carrying), ((6, 4), "bone"))
        self.assertEqual((game.gate_status((5, 4)), game.gate_status((7, 4))), ("closed", "open"))
        self.assertFalse(game.act("interact"))
        self.assertFalse(game.act("drop"))
        self.assertFalse(game.act("left"))
        for action in ("right", "drop", "left", "interact", "interact"):
            self.assertTrue(game.act(action), game.message)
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
        game = Game(self.levels[4])
        long_exit = ((1, 5), (1, 4), (2, 4), (2, 5), *SEWER_ENTRY[2:])
        editor = BlueprintEditor(game)
        self.draw(editor, game, SEWER_SUPPLIES)
        self.draw(editor, game, long_exit)
        self.assertIn("도선 8/7칸", editor.notice)
        self.assertEqual(editor.wires, (Wire(SEWER_SUPPLIES),))
        self.assertEqual(game.state.wires, ())

    def test_expanded_workspaces_keep_materials_and_exits_behind_their_doors(self):
        checks = ((0, (4, 5), (6, 5)), (1, (5, 3), (8, 2)), (1, (2, 6), (1, 7)),
                  (2, (5, 2), (8, 1)), (2, (5, 5), (7, 7)),
                  (3, (4, 3), (5, 2)), (3, (5, 5), (6, 6)), (3, (8, 5), (11, 6)),
                  (4, (5, 4), (8, 2)), (4, (7, 4), (8, 2)),
                  (4, (5, 7), (6, 6)), (4, (3, 6), (1, 9)), (4, (2, 8), (1, 9)),
                  (5, (7, 2), (11, 1)), (5, (9, 2), (11, 1)), (5, (8, 7), (9, 8)),
                  (5, (2, 8), (1, 9)),
                  (6, (4, 3), (2, 4)), (6, (3, 6), (3, 8)), (6, (9, 6), (8, 7)),
                  (7, (3, 4), (11, 2)), (7, (6, 1), (8, 3)), (7, (8, 2), (8, 3)),
                  (7, (10, 3), (11, 2)), (7, (6, 6), (10, 8)), (7, (8, 6), (10, 8)))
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
                    (3, (3, 6), (4, 7), (3, 7)), (4, (6, 6), (9, 7), (8, 7)),
                    (6, (6, 6), (6, 8), (6, 7)), (7, (4, 6), (1, 9), (4, 7)))
        for index, start, goal, passage in passages:
            with self.subTest(room=index + 1, passage=passage):
                game = Game(self.levels[index])
                game.state.player = start
                game.state.rubble.clear()
                # 왕좌실의 작업 구역에는 발판을 누른 뒤 점검 통로로 들어간다.
                if index == 7:
                    game.state.rubble.add((2, 8))
                self.assertIsNotNone(find_path(game, goal))
                game.level = replace(game.level, walls=game.level.walls | {passage})
                self.assertIsNone(find_path(game, goal))

    def test_palace_recorded_doors_only_accept_the_linked_worker(self):
        game = Game(self.levels[7])
        for station, (seals, _) in game.level.echo_links.items():
            for gate, seal in seals.items():
                with self.subTest(gate=gate):
                    other = next(origin for origin in game.level.replay_workers if origin != station)
                    state = game.state
                    for pressure in (
                            replace(state, player=seal),
                            replace(state, items=state.items | {seal: "part"}),
                            replace(state, rubble=state.rubble | {seal}),
                            replace(state, replay_workers=state.replay_workers | {other: seal})):
                        self.assertTrue(game.plate_pressed(seal, pressure))
                        self.assertEqual(game.gate_status(gate, pressure), "closed")
                        game.state = pressure
                        self.assertEqual(device_entries(game, {}, set(), False)[seal][0], "plate_down")
                    linked = replace(state, replay_workers=state.replay_workers | {station: seal})
                    self.assertEqual(game.gate_status(gate, linked), "open")
                    game.state = linked
                    self.assertEqual(device_entries(game, {}, set(), False)[seal][0], "worker_plate_down")
                    game.state = state

    def test_palace_second_worker_needs_the_upper_wire_to_reach_its_seal(self):
        game = Game(self.levels[7])
        for turn, action in enumerate(PALACE_APPROACH, 1):
            if paths := WIRING_TURNS[game.level.id].get(turn):
                self.connect(game, *paths)
            self.assertTrue(game.act(action), game.message)

        station = game.level.gates[(10, 3)]
        self.assertEqual(game.state.player, (8, 1))
        self.assertIsNone(find_path(game, station))
        self.assertFalse(game.act("down"))
        self.assertIn("B로", game.message)
        self.connect(game, PALACE_EXIT, PALACE_STORAGE)
        for action in ("down", "down", "right", "down", "right", "down"):
            self.assertTrue(game.act(action), game.message)
        self.assertIn(station, game.state.recorded_stations)
        self.assertEqual(game.state.echo.remaining, ("right", "down", "right", "down"))
        self.assertTrue(game.act("up"))
        self.assertEqual(game.state.replay_workers[station], PALACE_STORAGE[-1])

    def test_each_room_requires_a_painted_door_and_can_be_completed(self):
        briefings = device_introductions(self.levels)
        for level in self.levels:
            with self.subTest(room=level.id):
                game = Game(level)
                self.assertIsNone(level.action_limit)
                self.assertTrue(level.paint_plates and level.paint_gates)
                self.assertTrue(any(lesson.kind == "routed_wiring" for lesson in briefings[level.id]))
                actions = SOLUTIONS[level.id]
                if level.id == "stage_01":
                    actions = [*PUSH_TO_PLATE[level.id],
                               *("left left up up right right interact left left down down down interact "
                                 "down down interact up right right right right").split()]
                elif level.id == "stage_02":
                    # 이전 한도(43회)를 넘겨도 배선을 그리고 클리어할 수 있다.
                    for action in ("down", "up") * 22:
                        self.assertTrue(game.act(action), game.message)
                    actions = [*PUSH_TO_PLATE[level.id], "left", "down", *actions[3:]]
                    actions[16:17] = ["right", "right", "interact", "left", "left"]
                    actions[27:] = "up up up interact down down down left down down left down".split()
                    actions[26:27] = ["down", "interact", "up"]
                    actions[10:11] = ["down", "interact", "up"]
                elif level.id == "stage_03":
                    actions = [*PUSH_TO_PLATE[level.id],
                               *("right right right right right interact left left left left interact "
                                 "right right right right down down interact up up left left left left "
                                 "left left up up up right right down interact up right "
                                 "right right right interact left left left left interact "
                                 "right right right right up right interact left down left left left left down interact "
                                 "up left left down interact down down down right right down interact left left").split()]
                elif level.id == "stage_04":
                    actions = ["right", "down", "down", *actions[3:37], "down", "right", "interact", "left", "up",
                               *actions[38:48],
                               *("down right interact left up left left interact right right down right "
                                 "interact right interact left left up up right interact left down left down "
                                 "down interact down right right down interact left left").split()]
                    actions[22:24] = ["left", "down"]
                elif level.id == "stage_05":
                    actions = SEWER_ACTIONS
                elif level.id == "stage_06":
                    actions = actions[:-2] + ["right", "down", "down", "left", "down"]
                    actions[89:92] = ["interact", "left", "left"]
                    actions[74:75] = ["right", "interact", "left"]
                    actions[41:42] = ["right", "interact", "left"]
                    actions[34:35] = ["right", "down", "interact", "up", "left"]
                    actions[104:106] = ["right", "down"]
                    actions[86:88] = ["down", "left", "left", "up"]
                    actions[67:69] = ["down", "left", "left", "up"]
                    actions[:12] = RELAY_OPENING
                elif level.id == "stage_07":
                    actions = [*actions[:9],
                               *("right interact left left left interact right down "
                                 "down down down interact up up up interact "
                                 "up left interact right down").split(), *actions[24:39],
                               "right", "down", "down", "interact", "up", "up", "left",
                               *actions[42:49], "down", "right", "interact", "down", "right", "interact",
                               "left", "left", "left", "up"]
                elif level.id == "stage_08":
                    actions = palace_actions()
                initial_moves = game.state.moves
                for turn, action in enumerate(actions, 1):
                    if routes := WIRING_TURNS[level.id].get(turn):
                        self.assertFalse(game.act(action))
                        self.assertIn("B로", game.message)
                        workers, echo = game.state.replay_workers.copy(), game.state.echo
                        self.connect(game, *routes)
                        self.assertEqual(game.state.wires, tuple(Wire(path) for path in routes))
                        self.assertEqual(game.state.moves, initial_moves + turn - 1)
                        self.assertEqual((game.state.replay_workers, game.state.echo), (workers, echo))
                    self.assertTrue(game.act(action), (turn, game.state.player, game.message))
                self.assertTrue(game.state.cleared)
                self.assertEqual(game.state.moves, initial_moves + len(actions))
