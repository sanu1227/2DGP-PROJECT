import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.spike_repair_view import (
    FRONT_FLOOR_HEIGHT, FRONT_RIM_DEPTH, HANDLE_TRAVEL, JAMMED_ROW, RELEASE_THRESHOLD, ROWS,
    STONE_BACK_EDGE, STONE_BOTTOM, SUPPORT_LIFT, TEST_LIFT, TEST_SECONDS, SpikeRepairView,
    handle_contact, plate_contact,
)


class SpikeRepairTests(unittest.TestCase):
    def setUp(self):
        self.room = Game(blueprint_rooms(load_levels())[0])
        trap = next(iter(self.room.level.traps))
        self.room.state.player = trap
        self.room.state.carrying = "part"
        self.work = SpikeRepairView(trap)
        self.stone = self.work.jams[0]

    def diagnose(self):
        self.assertEqual(self.work.press(plate_contact(), 0.), "plate")
        self.assertFalse(self.work.advance(TEST_SECONDS))
        self.assertTrue(self.work.diagnosed)

    def support_tray(self):
        self.assertEqual(self.work.press(handle_contact(JAMMED_ROW), 2.), "handle")
        self.assertTrue(self.work.release(handle_contact(JAMMED_ROW, HANDLE_TRAVEL), 2.5))

    def test_plate_reveals_stalled_row_before_handles_can_be_used(self):
        handle = handle_contact(JAMMED_ROW)
        self.assertIsNone(self.work.press(handle, 0.))
        self.assertEqual(self.work.press(plate_contact(), 0.), "plate")
        self.assertIsNone(self.work.press(handle, .5))
        lifts = [self.work.row_lift(row, .5) for row in range(len(ROWS))]
        good = [lift for row, lift in enumerate(lifts) if row != JAMMED_ROW]
        self.assertEqual(good[0], good[1])
        self.assertLess(lifts[JAMMED_ROW], good[0] / 4.)
        self.assertFalse(self.work.advance(TEST_SECONDS))
        self.assertEqual(self.work.row_lift(JAMMED_ROW, 2.), 0.)
        self.assertEqual(self.work.press(handle, 2.), "handle")

    def test_wrong_handle_and_incomplete_push_leave_the_jam_in_place(self):
        self.diagnose()
        for row in range(len(ROWS)):
            if row == JAMMED_ROW:
                travel = HANDLE_TRAVEL * .5
            else:
                travel = HANDLE_TRAVEL
            with self.subTest(row=row):
                self.assertEqual(self.work.press(handle_contact(row), 2.), "handle")
                self.assertFalse(self.work.release(handle_contact(row, travel), 2.5))
                self.assertEqual(self.work.handle_slide(row, 3.), 0.)
                self.assertIsNone(self.work.supported_row)
        self.assertEqual(self.work.press(plate_contact(), 4.), "plate")
        self.assertFalse(self.work.advance(4. + TEST_SECONDS + .01))

    def test_stone_releases_only_after_support_and_a_full_pull(self):
        self.diagnose()
        self.assertIsNone(self.work.press(self.stone.contact(), 1.5))
        self.support_tray()
        self.assertEqual(self.work.row_lift(JAMMED_ROW, 2.6), SUPPORT_LIFT)
        self.assertIsNone(self.work.press(plate_contact(), 2.7))
        self.assertEqual(self.work.press(self.stone.contact(), 3.), "stone")
        x, y = self.stone.contact()
        self.work.pointer = x + 300, y
        self.assertEqual(self.work.stone_progress(JAMMED_ROW, 3.1), 0.)
        self.assertFalse(self.work.release((x, y - 70), 3.2))
        self.assertFalse(self.work.repaired)
        self.assertEqual(self.work.stone_progress(JAMMED_ROW, 3.5), 0.)
        self.assertEqual(self.work.row_lift(JAMMED_ROW, 3.5), SUPPORT_LIFT)
        self.assertEqual(self.work.press(self.stone.contact(), 3.6), "stone")
        self.assertTrue(self.work.release(self.stone.contact(1.), 3.8))
        self.assertIsNone(self.work.supported_row)
        self.assertEqual(self.work.row_lift(JAMMED_ROW, 4.1), 0.)

    def test_repair_requires_a_retest_before_installing_the_trap(self):
        self.diagnose()
        self.support_tray()
        self.assertEqual(self.work.press(self.stone.contact(), 2.8), "stone")
        self.assertTrue(self.work.release(self.stone.contact(1.), 3.))
        self.assertFalse(self.work.advance(3.3))
        self.assertFalse(self.room.state.installed)
        self.assertEqual(self.room.state.carrying, "part")
        self.assertEqual(self.work.press(plate_contact(), 4.), "plate")
        self.assertEqual([self.work.row_lift(row, 4.5) for row in range(len(ROWS))], [TEST_LIFT] * len(ROWS))
        self.assertFalse(self.work.advance(4.5))
        self.assertTrue(self.work.advance(4. + TEST_SECONDS + .01))
        self.assertTrue(self.room.install_trap(self.work.target))
        self.assertEqual(self.room.state.installed, {self.work.target})
        self.assertFalse(self.room.state.active)
        self.assertIsNone(self.room.state.carrying)
        self.assertEqual(self.room.state.moves, 1)
        self.assertFalse(self.work.advance(6.))

    def test_stone_clears_the_rim_and_rests_outside_the_trap(self):
        _, start, _ = self.stone.position(0.)
        _, rest, top = self.stone.position(1.)
        rim_crossing = (start - FRONT_RIM_DEPTH) / (start - rest)
        self.assertGreater(self.stone.position(rim_crossing)[2] - STONE_BOTTOM, FRONT_FLOOR_HEIGHT)
        self.assertLess(self.stone.position(RELEASE_THRESHOLD)[1] + STONE_BACK_EDGE, FRONT_RIM_DEPTH)
        self.assertAlmostEqual(top - STONE_BOTTOM, FRONT_FLOOR_HEIGHT)
