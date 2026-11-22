"""도면 입력과 일부 수정, 적용 후 문 작동과 본편 완주를 검증한다."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import pico2d.pico2d as p
from game.blueprint_editor import BlueprintEditor
from game.blueprint_rooms import blueprint_rooms
from game.front_end import FrontEnd
from game.layout import HEIGHT
from game.levels import Wire, load_levels
from game.mechanics import wire_obstructions
from game.model import Game
from game.play_menu import PlayMenu
from game.tutorial import device_introductions, first_room_hint
from tests.solutions import SOLUTIONS


WORKSHOP_EXIT = ((3, 2), (2, 2), (2, 3), (2, 4))
STORAGE = ((2, 2), (2, 3), (3, 3), (4, 3), (5, 3))
OSSUARY_EXIT = ((2, 2), (2, 3), (2, 4), (2, 5), (2, 6))
LOWER_SUPPLIES = ((2, 4), (2, 5), (3, 5), (4, 5), (5, 5))
UPPER_SUPPLIES = ((2, 4), (1, 4), (1, 3), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2))
POWER_EXIT = ((2, 2), (2, 3), (3, 3), (3, 4), (3, 5), (2, 5), (2, 6), (2, 7), (2, 8))
SEWER_EXIT = ((1, 5), (2, 5), (2, 6), (2, 7), (3, 7))
SEWER_SUPPLIES = ((5, 6), (5, 7))
PALACE_EXIT = ((3, 7), (3, 6), (4, 6), (5, 6), (5, 5), (6, 5), (7, 5), (7, 6), (8, 6))
PALACE_STORAGE = ((3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (7, 2), (8, 2))
VAULT_LOCKER = ((2, 5), (2, 4), (3, 4), (4, 4), (4, 5), (4, 6), (3, 6))
VAULT_EXIT = ((7, 2), (7, 3), (7, 4), (7, 5), (8, 5), (9, 5))

WIRING_TURNS = {
    "stage_01": {8: (WORKSHOP_EXIT,)},
    "stage_02": {14: (STORAGE,), 31: (OSSUARY_EXIT,)},
    "stage_03": {10: (LOWER_SUPPLIES,), 31: (UPPER_SUPPLIES,)},
    "stage_04": {
        16: (((3, 5), (4, 5), (5, 5)),),
        35: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5), (6, 5), (7, 5), (8, 5)),),
        43: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5)),),
    },
    "stage_05": {29: (SEWER_EXIT, SEWER_SUPPLIES)},
    "stage_06": {33: (((6, 3), (7, 3), (7, 2), (8, 2), (9, 2)),), 100: (POWER_EXIT,)},
    "stage_07": {16: (VAULT_LOCKER,), 48: (VAULT_LOCKER, VAULT_EXIT)},
    "stage_08": {11: (PALACE_EXIT,), 41: (PALACE_EXIT, PALACE_STORAGE)},
}

PUSH_TO_PLATE = {
    "stage_01": ("down", "right"),
    "stage_02": ("down", "down", "down", "right", "up"),
    "stage_03": ("down", "down", "down", "down", "down", "right", "up"),
}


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
        x, y = editor.paper.screen(cell)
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
        for action in SOLUTIONS[game.level.id][:12]:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual(game.state.wires, (Wire(detour),))
        self.assertEqual(game.gate_status(detour[-1]), "open")

    def test_sewer_rubble_moves_off_wire_and_onto_the_plate(self):
        game = Game(self.levels[4])
        self.connect(game, SEWER_EXIT, SEWER_SUPPLIES)
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), ((SEWER_EXIT[1], "잔해"),))
        self.assertEqual(game.gate_status(SEWER_EXIT[-1]), "closed")
        for action in [*SOLUTIONS[game.level.id][:25], "left"]:
            self.assertTrue(game.act(action), game.message)
        self.assertIn(SEWER_EXIT[0], game.state.rubble)
        self.assertEqual(game.state.wires, (Wire(SEWER_EXIT), Wire(SEWER_SUPPLIES)))
        self.assertEqual(game.gate_status(SEWER_EXIT[-1]), "open")

    def test_combined_budget_rejects_an_extra_detour(self):
        game = Game(self.levels[4])
        long_exit = ((1, 5), (1, 4), (2, 4), (2, 5), *SEWER_EXIT[2:])
        editor = BlueprintEditor(game)
        self.draw(editor, game, SEWER_SUPPLIES)
        self.draw(editor, game, long_exit)
        self.assertIn("도선 7/5칸", editor.notice)
        self.assertEqual(editor.wires, (Wire(SEWER_SUPPLIES),))
        self.assertEqual(game.state.wires, ())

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
                    actions = [*PUSH_TO_PLATE[level.id], "up", *actions[1:]]
                elif level.id == "stage_02":
                    # 이전 한도(43회)를 넘겨도 배선을 그리고 클리어할 수 있다.
                    for action in ("down", "up") * 22:
                        self.assertTrue(game.act(action), game.message)
                    actions = [*PUSH_TO_PLATE[level.id], "left", "down", *actions[3:]]
                elif level.id == "stage_03":
                    actions = [*PUSH_TO_PLATE[level.id], *actions[5:20], "left", "up", *actions[22:]]
                elif level.id == "stage_05":
                    actions = [*actions[:25], "left", "right", *actions[25:]]
                elif level.id == "stage_06":
                    actions = actions[:-2] + ["right", "down", "down", "left"]
                elif level.id == "stage_08":
                    actions = ["down", "up", *actions]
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
