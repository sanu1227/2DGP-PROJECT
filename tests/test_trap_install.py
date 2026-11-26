"""1번 방에서 실제 부품을 끼워야 기존 함정이 설치되는지 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.pulley_install_view import (
    NARROW, PART_HOME, PULL_SECONDS, SLOT_AXLES, SLOTS, SOLUTION, WIDE, TrapInstallView, camera_space,
)
from game.trap_work_view import BALANCE_SECONDS, SAFE_FORCE, TrapLeverView


class TrapInstallTests(unittest.TestCase):
    def test_work_view_only_replaces_room_one_installation(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertEqual([level.id for level in levels if level.first_person_traps], ["stage_01"])
        game = Game(levels[0])
        trap = next(iter(game.level.traps))
        self.assertIsNone(game.trap_work_target())
        game.state.player = trap
        self.assertFalse(game.install_trap(trap))
        game.state.carrying = "part"
        self.assertEqual(game.trap_work_target(), ("install", trap))
        self.assertFalse(game.act("interact"))
        self.assertEqual(game.state.moves, 0)
        self.assertEqual(game.state.carrying, "part")
        self.assertTrue(game.install_trap(trap))
        self.assertEqual(game.state.installed, {trap})
        self.assertEqual(game.state.moves, 1)
        self.assertIsNone(game.state.carrying)
        self.assertFalse(game.state.active)
        self.assertFalse(game.install_trap(trap))

    def test_incomplete_and_reversed_rigging_can_be_corrected(self):
        work = TrapInstallView((2, 4))
        upper, lower = SLOTS["upper"], SLOTS["lower"]
        x, y = PART_HOME[NARROW]
        self.assertIsNone(work.pull(0))
        self.assertFalse(work.grab(upper, 0))
        self.assertTrue(work.grab((x + 12, y + 8), 0))
        self.assertEqual(work.position(NARROW), PART_HOME[NARROW])
        self.assertFalse(work.release((100, 100), 0))
        self.assertTrue(work.grab(PART_HOME[NARROW], 0))
        self.assertFalse(work.release(lower, .1))
        self.assertEqual(work.misaligned, "lower")
        self.assertFalse(work.placed)
        self.assertTrue(work.grab(PART_HOME[NARROW], .2))
        work.turn(1, .3)
        self.assertTrue(work.release(lower, .4))
        self.assertIsNone(work.pull(0))
        self.assertTrue(work.grab(PART_HOME[WIDE], 0))
        self.assertTrue(work.release(upper, .5))

        self.assertFalse(work.pull(1))
        self.assertGreater(work.lift(1 + PULL_SECONDS / 2), 0.)
        self.assertFalse(work.grab(upper, 1.1))
        self.assertFalse(work.advance(2))
        self.assertEqual(work.lift(2), 0.)
        self.assertTrue(work.grab(upper, 2))
        work.turn(-1, 2.1)
        self.assertTrue(work.release(lower, 2.2))
        self.assertEqual(work.placed, SOLUTION)

        front = work.seated_axle(WIDE, SLOT_AXLES["lower"], 2.2)
        self.assertLess(camera_space(front)[2], camera_space(SLOT_AXLES["lower"])[2])
        self.assertEqual(work.seated_axle(WIDE, SLOT_AXLES["lower"], 2.5), SLOT_AXLES["lower"])
        self.assertIsNone(work.pull(2.3))
        self.assertTrue(work.pull(2.5))
        self.assertFalse(work.advance(2.7))
        self.assertTrue(work.advance(3.2))
        work.completed_at = 3.2
        self.assertFalse(work.advance(4))

    def test_lever_resets_progress_when_marker_leaves_the_green_band(self):
        lever = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        self.assertFalse(lever.advance(.8))
        self.assertGreater(lever.stable_seconds, 0.)
        self.assertFalse(lever.advance(2.))
        self.assertEqual(lever.force, 1.)
        self.assertEqual(lever.stable_seconds, 0.)
        lever.holding_space = False
        self.assertFalse(lever.advance(4.))
        self.assertEqual(lever.force, 0.)
        self.assertEqual(lever.stable_seconds, 0.)

    def test_lever_balance_uses_elapsed_time_across_hold_and_release(self):
        smooth_frames = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        coarse_frames = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        self.assertFalse(smooth_frames.advance(.4))
        for lever in (smooth_frames, coarse_frames):
            self.assertFalse(lever.advance(.8))
            lever.holding_space = False
        self.assertFalse(smooth_frames.advance(.94))
        for lever in (smooth_frames, coarse_frames):
            self.assertFalse(lever.advance(1.08))
            lever.holding_space = True
            self.assertTrue(lever.advance(1.25))
            self.assertEqual(lever.stable_seconds, BALANCE_SECONDS)
            self.assertLessEqual(SAFE_FORCE[0], lever.force)
            self.assertLessEqual(lever.force, SAFE_FORCE[1])
        self.assertAlmostEqual(smooth_frames.force, coarse_frames.force)
