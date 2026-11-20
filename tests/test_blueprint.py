"""방의 실제 풀이 중 외부 PNG 저장과 되돌리기를 검증한다."""

import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from game.blueprint_editor import BlueprintEditor, paper_point
from game.blueprint_rooms import blueprint_rooms
from game.levels import Wire, load_levels
from game.mechanics import trace_magic, wire_obstructions
from game.model import Game
from game.tutorial import device_introductions
from tests.solutions import SOLUTIONS


WAREHOUSE = ((3, 5), (2, 5), (2, 4), (2, 3), (3, 3), (3, 4), (4, 4))
WAREHOUSE_OTHER = WAREHOUSE[:2] + ((1, 5), (1, 4)) + WAREHOUSE[2:]
WAREHOUSE_SHORTCUT = ((3, 5), (3, 4), (3, 3), (4, 3), (4, 4))
EXIT = ((3, 1), (2, 1), (2, 2), (2, 3), (2, 4), (2, 5), (2, 6), (2, 7))
WORKER_ROUTE = ((1, 1), (1, 2), (2, 2), (3, 2), (3, 1), (4, 1), (4, 2), (4, 3))
PALACE_EXIT = ((4, 7), (4, 6), (5, 6), (5, 5), (6, 5), (7, 5), (7, 6))
PALACE_STORAGE = ((9, 4), (8, 4), (8, 3), (8, 2), (8, 1), (9, 1))

# 배선 없이는 실패하는 실제 이동 또는 상호작용 바로 전에 그림판 저장을 재생한다.
WIRING_TURNS = {
    "stage_02": {7: ((1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (2, 5), (3, 5))},
    "stage_03": {53: ((4, 2), (3, 2), (2, 2), (1, 2), (1, 3), (1, 4), (1, 5), (2, 5), (3, 5), (4, 5))},
    "stage_04": {35: ((1, 6), (1, 7), (2, 7), (3, 7), (3, 6), (3, 5), (4, 5),
                      (5, 5), (6, 5), (7, 5), (8, 5))},
    "stage_06": {13: ((1, 5), (2, 5), (3, 5), (4, 5), (5, 5), (5, 6), (5, 7), (6, 7), (7, 7), (8, 7))},
    "stage_07": {8: WORKER_ROUTE},
    "stage_08": {8: PALACE_EXIT, 47: PALACE_STORAGE},
}


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        self.levels = blueprint_rooms(load_levels())
        self.editor = BlueprintEditor()
        self.addCleanup(self.editor.close)
        self.now = 0

    def play(self, game, start, end):
        for action in SOLUTIONS[game.level.id][start:end]:
            self.assertTrue(game.act(action), game.message)

    def open(self, game):
        with patch("game.blueprint_editor.launch_paint") as launch:
            self.editor.open(game)
            launch.assert_called_once_with(self.editor.path)

    def save(self, game, edits):
        path = self.editor.path
        with Image.open(path) as original:
            paper = original.convert("RGB")
        for cells, color in edits:
            points = tuple(map(paper_point, cells))
            ImageDraw.Draw(paper).line(points, fill=color, width=5, joint="curve")
        paper.save(path)
        self.now += 1
        self.editor.update(game, self.now)
        self.editor.update(game, self.now + .25)

    def test_workshop_requires_the_wiring_then_the_lever(self):
        game = Game(self.levels[0])
        self.assertIsNotNone(game.blueprint_blocker())
        self.play(game, 0, 9)
        self.assertFalse(game.act("interact"))
        self.open(game)
        gap = game.level.circuits[0].gap
        self.save(game, [(gap, "black")])
        self.assertEqual(game.state.wires, (Wire(1),))
        self.assertFalse(game.state.active)
        self.assertEqual(game.state.moves, 9)
        self.assertTrue(game.undo())
        self.assertFalse(game.act("interact"))
        self.editor.reset()
        self.open(game)
        self.save(game, [(gap, "black")])
        self.play(game, 9, None)
        self.assertTrue(game.state.cleared)

    def test_sewer_keeps_wiring_on_invalid_save_and_reroutes_on_valid_save(self):
        game = Game(self.levels[4])
        warehouse, exit_gate = (circuit.terminals[1] for circuit in game.level.circuits)
        self.play(game, 0, 6)
        self.assertEqual(game.gate_status(warehouse), "closed")
        self.open(game)
        self.save(game, [(WAREHOUSE, "black")])
        self.assertEqual(game.gate_status(warehouse), "open")
        self.assertEqual(game.gate_status(exit_gate), "closed")
        self.save(game, [(EXIT, "black")])
        self.assertEqual(game.state.wires, (Wire(1, WAREHOUSE),))
        self.assertIn("도선은 하나", self.editor.notice)
        self.play(game, 6, 62)
        self.assertEqual(game.gate_status(exit_gate), "closed")
        self.save(game, [(WAREHOUSE, "white"), (EXIT, "black")])
        self.assertEqual(game.gate_status(exit_gate), "open")
        self.assertEqual(game.gate_status(warehouse), "closed")
        self.play(game, 62, None)
        self.assertTrue(game.state.cleared)
        self.assertEqual(game.state.moves, 64)

    def test_sewer_checks_route_constraints_and_undo_restores_the_drawn_path(self):
        game = Game(self.levels[4])
        leaking_shortcut = ((3, 5), (2, 5), (1, 5), (1, 4), (1, 3))
        long_detour = ((3, 5), (3, 6), (2, 6), (2, 5), (1, 5), (1, 4), (2, 4),
                       (2, 3), (2, 2), (3, 2), (3, 3), (3, 4), (4, 4))
        self.open(game)
        self.save(game, [(leaking_shortcut, "black")])
        self.assertIn("붉은 X", self.editor.notice)
        self.assertFalse(game.state.wires)
        self.save(game, [(leaking_shortcut, "white"), (long_detour, "black")])
        self.assertIn("12/11칸", self.editor.notice)
        self.assertFalse(game.state.wires)
        self.save(game, [(long_detour, "white"), (WAREHOUSE, "black")])
        self.assertEqual(game.state.wires, (Wire(1, WAREHOUSE),))
        self.assertIn("6/11칸", self.editor.notice)
        self.save(game, [(WAREHOUSE, "white"), (WAREHOUSE_OTHER, "black")])
        self.assertEqual(game.state.wires, (Wire(1, WAREHOUSE_OTHER),))
        self.assertTrue(game.undo())
        self.assertEqual(game.state.wires, (Wire(1, WAREHOUSE),))
        self.assertEqual(game.state.moves, 0)

    def test_room_objects_interrupt_saved_wires_and_moving_them_restores_the_circuit(self):
        game = Game(self.levels[4])
        receiver, warehouse = game.level.circuits[0].terminals
        self.open(game)
        self.save(game, [(EXIT, "black")])
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), (((2, 2), "거울"),))

        self.save(game, [(EXIT, "white"), (WAREHOUSE, "black")])
        saved = game.state.wires
        self.assertEqual(wire_obstructions(game.level, game.state, saved[0]), (((3, 3), "잔해"),))
        self.assertFalse(game.blueprint_complete(game.state))
        self.play(game, 0, 6)
        self.assertEqual(game.state.wires, saved)
        self.assertTrue(game.blueprint_complete(game.state))
        self.assertEqual(game.gate_status(warehouse), "open")

        self.save(game, [(WAREHOUSE, "white"), (WAREHOUSE_SHORTCUT, "black")])
        self.assertEqual(game.state.wires, (Wire(1, WAREHOUSE_SHORTCUT),))
        self.assertIn(receiver, trace_magic(game.level, game.state)[1])
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), (((4, 3), "잔해"),))
        self.assertEqual(game.gate_status(warehouse), "closed")
        self.assertFalse(game.ready_to_exit)
        self.assertTrue(game.undo())
        self.assertEqual(game.gate_status(warehouse), "open")

        # 고정 광원도 도면에는 찍히지 않지만 실제 배선을 막는다.
        over_source = EXIT[:2] + ((1, 1), (1, 2)) + EXIT[2:]
        self.save(game, [(WAREHOUSE_SHORTCUT, "white"), (over_source, "black")])
        self.assertEqual(game.state.wires, (Wire(2, over_source),))
        self.assertEqual(wire_obstructions(game.level, game.state, game.state.wires[0]), (((1, 2), "광원"),))

    def test_new_rooms_have_briefings_and_require_paint_to_clear(self):
        briefings = device_introductions(self.levels)
        for level in self.levels:
            with self.subTest(room=level.id):
                self.assertTrue(level.circuits)
                self.assertTrue({"blueprint", "routed_wiring"} & {page.kind for page in briefings[level.id]})
                if level.id not in WIRING_TURNS:
                    continue  # 정비실과 배수로는 위에서 별도로 완주한다.
                self.editor.reset()
                game = Game(level)
                changes = WIRING_TURNS[level.id]
                for turn, action in enumerate(SOLUTIONS[level.id], 1):
                    if turn in changes:
                        self.assertFalse(game.act(action))
                        self.assertIn("B로", game.message)
                        if self.editor.path is None:
                            self.open(game)
                        workers, echo = game.state.replay_workers.copy(), game.state.echo
                        previous_count = len(game.state.wires)
                        self.save(game, [(changes[turn], "black")])
                        self.assertEqual(len(game.state.wires), previous_count + 1, self.editor.notice)
                        self.assertEqual(game.state.moves, turn - 1)
                        self.assertEqual(game.state.replay_workers, workers)
                        self.assertEqual(game.state.echo, echo)
                    self.assertTrue(game.act(action), (turn, game.message))
                self.assertTrue(game.state.cleared)

    def test_ordered_relays_and_shared_budget_are_enforced(self):
        game = Game(self.levels[6])
        skip_b = WORKER_ROUTE[:4] + WORKER_ROUTE[-2:]
        self.open(game)
        self.save(game, [(skip_b, "black")])
        self.assertIn("중계점", self.editor.notice)
        self.assertFalse(game.state.wires)

        game = Game(self.levels[7])
        self.play(game, 0, 7)
        self.editor.reset()
        self.open(game)
        long_exit = PALACE_EXIT[:1] + ((3, 7), (3, 6)) + PALACE_EXIT[1:]
        self.save(game, [(long_exit, "black")])
        self.assertEqual(game.state.wires, (Wire(1, long_exit),))
        self.assertFalse(game.blueprint_complete(game.state))
        self.save(game, [(PALACE_STORAGE, "black")])
        self.assertIn("13/11칸", self.editor.notice)
        self.assertEqual(game.state.wires, (Wire(1, long_exit),))
        self.save(game, [(long_exit, "white"), (PALACE_EXIT, "black")])
        self.assertTrue(game.blueprint_complete(game.state))
        self.assertEqual(game.state.wires, (Wire(1, PALACE_EXIT), Wire(2, PALACE_STORAGE)))
