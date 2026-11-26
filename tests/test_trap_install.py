"""1번 방에서 실제 부품을 끼워야 기존 함정이 설치되는지 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.trap_work_view import FULL_FORCE_SECONDS, LOCK_PIN, PART_HOME, SAFE_FORCE, SOCKET, TrapInstallView, TrapLeverView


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

    def test_drag_preserves_grip_and_only_snaps_near_socket(self):
        work = TrapInstallView((2, 4))
        home_x, home_y = PART_HOME
        slot_x, slot_y = SOCKET
        left, bottom, right, top = LOCK_PIN.bounds
        lock = ((left + right) // 2, (bottom + top) // 2)
        self.assertFalse(work.grab(SOCKET))
        self.assertIsNone(work.release(SOCKET, 0))
        self.assertFalse(work.can_lock(lock))
        self.assertTrue(work.grab((home_x + 35, home_y + 20)))
        self.assertEqual(work.part_position(0), PART_HOME)
        self.assertFalse(work.release((slot_x + 140, slot_y + 20), 0))
        self.assertEqual(work.part_position(0), PART_HOME)
        self.assertTrue(work.grab((home_x + 35, home_y + 20)))
        self.assertTrue(work.release((slot_x + 55, slot_y + 20), 0))
        self.assertTrue(work.can_lock(lock))
        self.assertEqual(work.part_position(0), (slot_x + 20, slot_y))
        self.assertEqual(work.part_position(1), SOCKET)

    def test_lever_accepts_only_a_release_in_the_force_band(self):
        lever = TrapLeverView((6, 5))
        began = 10
        self.assertIsNone(lever.release_space(began))
        lever.press_space(began)
        self.assertFalse(lever.release_space(began + .2))
        self.assertIn("약해요", lever.notice)
        lever.press_space(began)
        self.assertFalse(lever.release_space(began + FULL_FORCE_SECONDS))
        self.assertIn("너무", lever.notice)
        lever.press_space(began)
        lever.press_space(began + .2)
        self.assertTrue(lever.release_space(began + FULL_FORCE_SECONDS * sum(SAFE_FORCE) / 2))
        self.assertIsNone(lever.release_space(began + 3))
