"""PNG 저장부터 동작하는 문과 본편 완주까지 검증한다."""

import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from game.blueprint_editor import BlueprintEditor, paper_point
from game.blueprint_rooms import blueprint_rooms
from game.levels import Wire, load_levels
from game.model import Game
from game.tutorial import device_introductions
from tests.solutions import SOLUTIONS


STORAGE = ((2, 2), (2, 3), (3, 3), (4, 3), (5, 3))
OSSUARY_EXIT = ((2, 2), (2, 3), (2, 4), (2, 5), (2, 6))
POWER_EXIT = ((2, 2), (2, 3), (2, 4), (2, 5), (2, 6), (2, 7), (2, 8))
PALACE_EXIT = ((3, 7), (3, 6), (4, 6), (5, 6), (5, 5), (6, 5), (7, 5), (7, 6), (8, 6))
PALACE_STORAGE = ((3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (7, 2), (8, 2))
VAULT_LOCKER = ((2, 5), (3, 5), (3, 6))
VAULT_EXIT = ((7, 2), (7, 3), (7, 4), (7, 5), (8, 5), (9, 5))

WIRING_TURNS = {
    "stage_01": {6: (((3, 2), (2, 2), (2, 3), (2, 4)),)},
    "stage_02": {10: (STORAGE,), 27: (OSSUARY_EXIT,)},
    "stage_03": {
        8: (((2, 1), (2, 2), (1, 2), (1, 3), (1, 4), (1, 5), (2, 5), (3, 5), (4, 5), (5, 5)),),
        29: (((2, 1), (2, 2), (3, 2), (4, 2), (5, 2)),),
    },
    "stage_04": {
        16: (((3, 5), (4, 5), (5, 5)),),
        35: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5), (6, 5), (7, 5), (8, 5)),),
        43: (((1, 6), (2, 6), (3, 6), (3, 5), (4, 5), (5, 5)),),
    },
    "stage_05": {27: (((1, 5), (2, 5), (2, 6), (2, 7), (3, 7)), ((5, 6), (5, 7)))},
    "stage_06": {33: (((6, 3), (7, 3), (7, 2), (8, 2), (9, 2)),), 100: (POWER_EXIT,)},
    "stage_07": {16: (VAULT_LOCKER,), 48: (VAULT_LOCKER, VAULT_EXIT)},
    "stage_08": {9: (PALACE_EXIT,), 39: (PALACE_EXIT, PALACE_STORAGE)},
}


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        self.levels = blueprint_rooms(load_levels())
        self.editor = BlueprintEditor()
        self.addCleanup(self.editor.close)
        self.now = 0

    def open(self, game):
        self.editor.reset()
        with patch("game.blueprint_editor.launch_paint") as launch:
            self.editor.open(game)
            launch.assert_called_once_with(self.editor.path)
        with Image.open(self.editor.path) as original:
            self.blank = original.convert("RGB")

    def save(self, game, *routes):
        paper = self.blank.copy()
        draw = ImageDraw.Draw(paper)
        for route in routes:
            draw.line(tuple(map(paper_point, route)), fill="black", width=5, joint="curve")
        paper.save(self.editor.path)
        self.now += 1
        self.editor.update(game, self.now)
        self.editor.update(game, self.now + .25)

    def test_the_same_pressure_plate_can_switch_doors(self):
        game = Game(self.levels[1])
        self.open(game)
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.save(game, STORAGE[::-1])  # 그림판에서는 문에서 발판으로 그려도 된다.
        self.assertEqual(game.state.wires, (Wire(STORAGE),))
        self.assertEqual(game.gate_status(STORAGE[-1]), "open")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "closed")

        for action in ("down", "right", "left"):
            self.assertTrue(game.act(action), game.message)
        self.assertFalse(game.plate_pressed(STORAGE[0]))
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.assertTrue(game.act("right"))
        self.assertTrue(game.plate_pressed(STORAGE[0]))
        self.save(game, OSSUARY_EXIT)
        self.assertEqual(game.gate_status(STORAGE[-1]), "closed")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "open")
        self.assertTrue(game.undo())
        self.assertEqual(game.gate_status(STORAGE[-1]), "open")
        self.assertEqual(game.gate_status(OSSUARY_EXIT[-1]), "closed")

    def test_invalid_drawings_keep_the_previous_door_connected(self):
        game = Game(self.levels[1])
        self.open(game)
        self.save(game, STORAGE)
        cases = [((STORAGE, OSSUARY_EXIT), "가지"),
                 (((*STORAGE[::-1][:-1], *OSSUARY_EXIT[2:]),), "발판 하나와 문 하나"),
                 ((((2, 2), (3, 2), (4, 2), (5, 2), (5, 3)),), "회색 칸")]
        for routes, notice in cases:
            with self.subTest(notice=notice):
                self.save(game, *routes)
                self.assertIn(notice, self.editor.notice)
                self.assertEqual(game.state.wires, (Wire(STORAGE),))
                self.assertEqual(game.gate_status(STORAGE[-1]), "open")

    def test_moving_a_real_obstacle_restores_a_saved_wire(self):
        game = Game(self.levels[5])
        detour = ((2, 2), (3, 2), (3, 3), (3, 4), (3, 5), (4, 5), (5, 5),
                  (5, 6), (4, 6), (3, 6), (2, 6), (2, 7), (2, 8))
        self.open(game)
        self.save(game, detour)
        self.assertEqual(game.state.wires, (Wire(detour),))
        self.assertEqual(game.gate_status(detour[-1]), "closed")
        for action in SOLUTIONS[game.level.id][:12]:
            self.assertTrue(game.act(action), game.message)
        self.assertEqual(game.state.wires, (Wire(detour),))
        self.assertEqual(game.gate_status(detour[-1]), "open")

    def test_each_room_requires_a_painted_door_and_can_be_completed(self):
        briefings = device_introductions(self.levels)
        for level in self.levels:
            with self.subTest(room=level.id):
                game = Game(level)
                self.assertTrue(level.paint_plates and level.paint_gates)
                self.assertTrue(any(lesson.kind == "routed_wiring" for lesson in briefings[level.id]))
                self.open(game)
                actions = SOLUTIONS[level.id]
                if level.id == "stage_06":
                    actions = actions[:-2] + ["right", "down", "down", "left"]
                for turn, action in enumerate(actions, 1):
                    if routes := WIRING_TURNS[level.id].get(turn):
                        self.assertFalse(game.act(action))
                        self.assertIn("B로", game.message)
                        workers, echo = game.state.replay_workers.copy(), game.state.echo
                        self.save(game, *routes)
                        expected = tuple(Wire(path) for path in sorted(routes))
                        self.assertEqual(game.state.wires, expected, self.editor.notice)
                        self.assertEqual(game.state.moves, turn - 1)
                        self.assertEqual((game.state.replay_workers, game.state.echo), (workers, echo))
                    self.assertTrue(game.act(action), (turn, game.state.player, game.message))
                self.assertTrue(game.state.cleared)
