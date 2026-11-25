"""1인칭 조합대의 두 받침과 탑다운으로 복귀할 때의 상태를 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.play_effects import WorkFeedback
from game.seals import inspection_rooms
from game.workbench_view import WorkbenchView, pads


class FirstPersonWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(inspection_rooms(blueprint_rooms(load_levels()))[1])
        self.game.state.player = (3, 5)
        self.game.state.carrying = "bone"
        self.bench = (4, 5)

    def test_two_bundles_remain_at_the_table_until_assembly(self):
        game = self.game
        self.assertEqual(game.workbench_target(), self.bench)
        self.assertFalse(game.act("interact"))
        self.assertFalse(game.act_at_workbench((6, 5)))
        self.assertEqual((game.state.moves, game.state.carrying), (0, "bone"))
        self.assertTrue(game.act_at_workbench(self.bench))
        self.assertEqual(game.state.bench_bones, {self.bench: 1})
        self.assertIsNone(game.workbench_target())

        game.state.carrying = "bone"
        before = game.state
        self.assertTrue(game.act_at_workbench(self.bench))
        self.assertEqual(game.state.bench_bones, {self.bench: 2})
        self.assertEqual(WorkFeedback().changed(game, before, 0), ("deliver", self.bench))
        self.assertIsNone(game.state.carrying)
        self.assertEqual(game.workbench_target(), self.bench)
        self.assertFalse(game.act("interact"))

        self.assertTrue(game.act_at_workbench(self.bench))
        self.assertEqual((game.state.carrying, game.state.player, game.state.moves), ("soldier", (3, 5), 3))
        self.assertFalse(game.state.bench_bones)
        self.assertTrue(game.undo())
        self.assertEqual((game.state.bench_bones, game.state.carrying), ({self.bench: 2}, None))

    def test_only_the_empty_pad_accepts_a_bone_from_the_view(self):
        game = self.game
        view = WorkbenchView.open(game.state.player, self.bench)
        positions = [tuple(sum(points) / len(points) for points in zip(*pad))
                     for pad in pads(view, view.camera(game.state.player))]
        self.assertTrue(view.clicked_action(game, positions[0]))
        self.assertFalse(view.clicked_action(game, positions[1]))
        game.state.bench_bones[self.bench] = 1
        self.assertFalse(view.clicked_action(game, positions[0]))
        self.assertTrue(view.clicked_action(game, positions[1]))
