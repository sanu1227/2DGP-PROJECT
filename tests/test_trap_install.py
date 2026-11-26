"""1번 방에서 실제 부품을 끼워야 기존 함정이 설치되는지 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.trap_install_view import PART_HOME, SOCKET, TrapInstallView


class TrapInstallTests(unittest.TestCase):
    def test_work_view_only_replaces_room_one_installation(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertEqual([level.id for level in levels if level.first_person_trap_install], ["stage_01"])
        game = Game(levels[0])
        trap = next(iter(game.level.traps))
        self.assertIsNone(game.trap_install_target())
        game.state.player = trap
        self.assertFalse(game.install_trap(trap))
        game.state.carrying = "part"
        self.assertEqual(game.trap_install_target(), trap)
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
        self.assertFalse(work.grab(SOCKET))
        self.assertIsNone(work.release(SOCKET))
        self.assertTrue(work.grab((home_x + 35, home_y + 20)))
        self.assertEqual(work.part_position(0), PART_HOME)
        self.assertFalse(work.release((slot_x + 140, slot_y + 20)))
        self.assertEqual(work.part_position(0), PART_HOME)
        self.assertTrue(work.grab((home_x + 35, home_y + 20)))
        self.assertTrue(work.release((slot_x + 55, slot_y + 20)))
        work.seated_at = 0
        self.assertEqual(work.part_position(0), (slot_x + 20, slot_y))
        self.assertEqual(work.part_position(1), SOCKET)
