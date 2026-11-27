import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.spike_bank_view import CAM, CAM_WINDOW, LINK, LINK_HOME, RING, control_contact, control_track, open_spike_repair
from game.spike_repair_view import (
    FRONT_RIM_DEPTH, HANDLE_TRAVEL, RELEASE_THRESHOLD, ROWS, STONE_BACK_EDGE, TEST_LIFT, TEST_SECONDS,
    SpikeRepairView, handle_contact, plate_contact, project, stone_contact, stone_position,
)


class SpikeBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = blueprint_rooms(load_levels())

    def diagnose(self, work):
        self.assertEqual(work.press(plate_contact(), 0.), "plate")
        self.assertFalse(work.advance(TEST_SECONDS))
        self.assertTrue(work.diagnosed)

    def move_control(self, work, row, now, progress=1.):
        kind = work.layout.controls[row]
        start, end = control_track(kind, row)
        self.assertEqual(work.press(start, now), "handle")
        point = tuple(a + (b - a) * progress for a, b in zip(start, end))
        return work.release(point, now + .3)

    def install_link(self, work, row, now):
        self.assertEqual(work.press(project(*LINK_HOME), now), "handle")
        return work.release(control_contact(LINK, row), now + .3)

    def work_for(self, stage, index=0):
        level = self.levels[stage - 1]
        return open_spike_repair(level, sorted(level.traps)[index])

    def test_all_nine_sites_have_distinct_repairs_and_require_a_final_test(self):
        layouts = set()
        for level in self.levels:
            for target in sorted(level.traps):
                with self.subTest(level=level.id, target=target):
                    game = Game(level)
                    game.state.player, game.state.carrying = target, "part"
                    self.assertEqual(game.trap_work_target(), ("install", target))
                    work = open_spike_repair(level, target)
                    self.diagnose(work)
                    if isinstance(work, SpikeRepairView):
                        layouts.add((work.jammed_row, work.support_row))
                        self.assertEqual(work.press(handle_contact(work.support_row), 2.), "handle")
                        self.assertTrue(work.release(handle_contact(work.support_row, HANDLE_TRAVEL), 2.3))
                        self.assertEqual(work.press(stone_contact(row=work.jammed_row), 2.7), "stone")
                        self.assertTrue(work.release(stone_contact(1., row=work.jammed_row), 3.0))
                    else:
                        layouts.add(work.layout)
                        pending = sorted(work.layout.faults, key=work.blocked)
                        for index, row in enumerate(pending):
                            now = 2. + index
                            kind = work.layout.controls[row]
                            if kind == LINK:
                                self.assertTrue(self.install_link(work, row, now))
                            else:
                                position = sum(CAM_WINDOW) * .5 if kind == CAM else 1.
                                self.assertTrue(self.move_control(work, row, now, position))
                    self.assertTrue(work.repaired)
                    self.assertFalse(work.advance(6.))
                    self.assertFalse(game.state.installed)
                    self.assertEqual(work.press(plate_contact(), 7.), "plate")
                    self.assertEqual([work.row_lift(row, 7.6) for row in range(len(ROWS))], [TEST_LIFT] * len(ROWS))
                    self.assertTrue(work.advance(7. + TEST_SECONDS + .01))
                    self.assertTrue(game.install_trap(target))
                    self.assertEqual(game.state.installed, {target})
                    self.assertEqual(game.state.moves, 1)
        self.assertEqual(len(layouts), 9)

    def test_each_fault_has_a_distinct_test_response(self):
        for stage, site, row, at_peak, after_test in (
            (2, 0, 2, TEST_LIFT, TEST_LIFT), (3, 0, 0, 0., 0.),
            (3, 1, 1, -.09, 0.), (6, 0, 1, .075, 0.),
        ):
            with self.subTest(stage=stage, site=site):
                work = self.work_for(stage, site)
                self.assertEqual(work.row_lift(row, 0.), 0.)
                self.assertEqual(work.press(plate_contact(), 0.), "plate")
                self.assertEqual(work.row_lift(row, .6), at_peak)
                self.assertFalse(work.advance(TEST_SECONDS))
                self.assertEqual(work.row_lift(row, 2.), after_test)

    def test_an_interlock_releases_only_after_its_other_ring_is_pulled(self):
        for stage in (4, 8):
            work = self.work_for(stage)
            self.diagnose(work)
            blocked, release = work.layout.interlock
            position = sum(CAM_WINDOW) * .5 if work.layout.controls[blocked] == CAM else 1.
            self.assertFalse(self.move_control(work, blocked, 2., position))
            self.assertEqual(work.layout.controls[release], RING)
            self.assertTrue(self.move_control(work, release, 3.))
            self.assertTrue(self.move_control(work, blocked, 4., position))

    def test_link_rejects_a_good_row_and_cam_rejects_an_overshoot(self):
        link = self.work_for(3)
        self.diagnose(link)
        self.assertFalse(self.install_link(link, 1, 2.))
        self.assertTrue(self.install_link(link, 0, 3.))
        cam = self.work_for(6)
        self.diagnose(cam)
        self.assertFalse(self.move_control(cam, 1, 2., 1.))
        self.assertTrue(self.move_control(cam, 1, 3., sum(CAM_WINDOW) * .5))

    def test_drain_stone_uses_the_other_rows_handle_and_clears_the_rim(self):
        work = self.work_for(5)
        self.diagnose(work)
        self.assertNotEqual(work.jammed_row, work.support_row)
        self.assertEqual(work.press(handle_contact(work.jammed_row), 2.), "handle")
        self.assertFalse(work.release(handle_contact(work.jammed_row, HANDLE_TRAVEL), 2.3))
        self.assertEqual(work.press(handle_contact(work.support_row), 3.), "handle")
        self.assertTrue(work.release(handle_contact(work.support_row, HANDLE_TRAVEL), 3.3))
        self.assertEqual(work.press(stone_contact(row=work.jammed_row), 3.6), "stone")
        self.assertLess(stone_position(RELEASE_THRESHOLD, row=work.jammed_row)[1] + STONE_BACK_EDGE, FRONT_RIM_DEPTH)
