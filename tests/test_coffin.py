"""2번 방 석관 작업의 잠금 순서와 뼈 수령을 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.coffin_view import LATCH_TRAVEL, LATCHES, LID_TRAVEL, CoffinView
from game.levels import load_levels
from game.model import Game


class CoffinTests(unittest.TestCase):
    def test_only_room_two_has_a_coffin_and_keyboard_cannot_skip_it(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertEqual([level.id for level in levels if level.coffin is not None], ["stage_02"])
        game = Game(levels[1])
        target = game.level.coffin
        self.assertFalse(game.take_coffin_bone(target))
        game.state.player = target
        self.assertEqual(game.coffin_target(), target)
        self.assertFalse(game.act("interact"))
        self.assertEqual(game.state.items[target], "bone")
        self.assertEqual(game.state.moves, 0)

        self.assertTrue(game.take_coffin_bone(target))
        self.assertTrue(game.state.coffin_open)
        self.assertEqual(game.state.carrying, "bone")
        self.assertEqual(game.state.moves, 1)
        self.assertFalse(game.take_coffin_bone(target))
        self.assertTrue(game.undo())
        self.assertFalse(game.state.coffin_open)
        self.assertEqual(game.coffin_target(), target)

    def test_lid_requires_both_latches_and_incomplete_drags_reset(self):
        closeup = CoffinView((8, 2))
        left, right = LATCHES
        lid = (700, 630)
        self.assertFalse(closeup.begin_drag(right))
        self.assertFalse(closeup.begin_drag(lid))
        self.assertTrue(closeup.begin_drag(left))
        self.assertFalse(closeup.release_drag((left[0] - LATCH_TRAVEL // 2, left[1])))
        self.assertEqual(closeup.released, 0)

        self.assertTrue(closeup.begin_drag(left))
        self.assertTrue(closeup.release_drag((left[0] - LATCH_TRAVEL, left[1])))
        self.assertFalse(closeup.begin_drag(lid))
        self.assertTrue(closeup.begin_drag(right))
        self.assertTrue(closeup.release_drag((right[0] + LATCH_TRAVEL, right[1])))
        self.assertTrue(closeup.begin_drag(lid))
        self.assertTrue(closeup.release_drag((lid[0] + LID_TRAVEL, lid[1])))
        self.assertTrue(closeup.lid_open)
        self.assertEqual(closeup.hit((656, 550)), "bones")
