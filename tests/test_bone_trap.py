"""2번 방 함정의 타이밍과 뼈 수령을 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.bone_trap_view import CYCLE, SAFE_BEGIN, SAFE_END, BoneTrapView
from game.levels import load_levels
from game.model import Game


class BoneTrapTests(unittest.TestCase):
    def test_only_room_two_guards_a_bone_with_the_first_person_trap(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertEqual([level.id for level in levels if level.bone_trap is not None], ["stage_02"])
        game = Game(levels[1])
        target = game.level.bone_trap
        self.assertFalse(game.take_trapped_bone(target))
        game.state.player = target
        self.assertEqual(game.bone_trap_target(), target)
        self.assertFalse(game.act("interact"))
        self.assertEqual(game.state.items[target], "bone")
        self.assertEqual(game.state.moves, 0)

        self.assertTrue(game.take_trapped_bone(target))
        self.assertTrue(game.state.bone_trap_disabled)
        self.assertEqual(game.state.carrying, "bone")
        self.assertEqual(game.state.moves, 1)
        self.assertFalse(game.take_trapped_bone(target))
        self.assertTrue(game.undo())
        self.assertFalse(game.state.bone_trap_disabled)
        self.assertEqual(game.bone_trap_target(), target)

    def test_only_fully_retracted_spikes_can_be_locked(self):
        began = 10
        trap = BoneTrapView((8, 2), began)
        self.assertEqual(trap.spike_height(began), 1)
        self.assertFalse(trap.lock(began + SAFE_BEGIN - .02))
        self.assertFalse(trap.lock(began + SAFE_END + .02))
        self.assertFalse(trap.disabled)
        self.assertTrue(trap.lock(began + CYCLE + (SAFE_BEGIN + SAFE_END) / 2))
        self.assertTrue(trap.disabled)
        self.assertEqual(trap.spike_height(began + 2 * CYCLE), 0)
