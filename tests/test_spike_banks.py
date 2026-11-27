import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.spike_repair_view import (
    FRONT_RIM_DEPTH, HANDLE_TRAVEL, RELEASE_THRESHOLD, ROWS, STONE_BACK_EDGE, TEST_LIFT, TEST_SECONDS,
    SpikeRepairView, handle_contact, open_spike_repair, plate_contact, stone_contact, stone_position,
)


class SpikeBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = blueprint_rooms(load_levels())

    def work_for(self, stage, index=0):
        level = self.levels[stage - 1]
        return open_spike_repair(level, sorted(level.traps)[index])

    def diagnose(self, work):
        self.assertEqual(work.press(plate_contact(), 0.), "plate")
        self.assertFalse(work.advance(TEST_SECONDS))
        self.assertTrue(work.diagnosed)

    def support(self, work, handle, now):
        self.assertEqual(work.press(handle_contact(handle), now), "handle")
        return work.release(handle_contact(handle, HANDLE_TRAVEL), now + .3)

    def extract(self, work, row, now):
        self.assertEqual(work.press(stone_contact(row=row), now), "stone")
        self.assertTrue(work.release(stone_contact(1., row=row), now + .25))

    def test_all_nine_sites_remove_stones_before_a_final_test(self):
        layouts = set()
        for level in self.levels:
            for target in sorted(level.traps):
                with self.subTest(level=level.id, target=target):
                    game = Game(level)
                    game.state.player, game.state.carrying = target, "part"
                    self.assertEqual(game.trap_work_target(), ("install", target))
                    work = open_spike_repair(level, target)
                    self.assertIsInstance(work, SpikeRepairView)
                    self.assertEqual(work.stones_for(work.supported_row), ())
                    layouts.add(work.supports)
                    self.diagnose(work)
                    now = 2.
                    for handle in dict.fromkeys(handle for _, handle in work.supports):
                        self.assertTrue(self.support(work, handle, now))
                        self.assertEqual(work.supported_row, handle)
                        now += .5
                        for row in work.stones_for(handle):
                            self.extract(work, row, now)
                            now += .6
                        self.assertIsNone(work.supported_row)
                        self.assertEqual(work.stones_for(handle), ())
                    self.assertTrue(work.repaired)
                    self.assertFalse(work.advance(now))
                    self.assertFalse(game.state.installed)
                    self.assertEqual(work.press(plate_contact(), now), "plate")
                    self.assertEqual([work.row_lift(row, now + .6) for row in range(len(ROWS))],
                                     [TEST_LIFT] * len(ROWS))
                    self.assertTrue(work.advance(now + TEST_SECONDS + .01))
                    self.assertTrue(game.install_trap(target))
                    self.assertEqual(game.state.installed, {target})
                    self.assertEqual(game.state.moves, 1)
        self.assertEqual(len(layouts), 9)

    def test_linked_support_uses_another_rows_handle(self):
        work = self.work_for(5)
        self.diagnose(work)
        ((jam, handle),) = work.supports
        self.assertNotEqual(jam, handle)
        self.assertFalse(self.support(work, jam, 2.))
        self.assertIsNone(work.press(stone_contact(row=jam), 2.5))
        self.assertTrue(self.support(work, handle, 3.))
        self.assertEqual(work.stones_for(handle), (jam,))
        self.extract(work, jam, 3.6)

    def test_shared_handle_stays_up_while_its_second_stone_remains(self):
        work = self.work_for(6)
        self.diagnose(work)
        handle = work.supports[0][1]
        self.assertTrue(self.support(work, handle, 2.))
        first, second = work.stones_for(handle)
        self.extract(work, first, 2.6)
        self.assertFalse(work.repaired)
        self.assertEqual(work.supported_row, handle)
        self.assertEqual(work.stones_for(handle), (second,))
        self.assertEqual(work.stone_progress(first, 3.1), 1.)
        self.assertIsNone(work.press(plate_contact(), 3.2))
        self.extract(work, second, 3.3)
        self.assertTrue(work.repaired)

    def test_each_stone_clears_the_rim_and_has_its_own_landing_spot(self):
        landings = set()
        for row in range(len(ROWS)):
            _, depth, _ = stone_position(RELEASE_THRESHOLD, row=row)
            self.assertLess(depth + STONE_BACK_EDGE, FRONT_RIM_DEPTH)
            landings.add(stone_position(1., row=row))
        self.assertEqual(len(landings), len(ROWS))
