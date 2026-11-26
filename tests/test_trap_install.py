"""1번 방에서 실제 부품을 끼워야 기존 함정이 설치되는지 검사한다."""

import unittest
from math import dist, hypot

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.pulley_hands import FOREARM_LENGTH, UPPER_ARM_LENGTH, arm_joints
from game.pulley_install_view import (
    DEFAULT_LAYOUT, NARROW, SNAP_RADIUS, WIDE, TrapInstallView, camera_space, traced_sections,
)
from game.trap_work_view import BALANCE_SECONDS, FORCE_FALL, FORCE_RISE, LATCH_ANIMATION_SECONDS, SAFE_FORCE, TrapLeverView


PART_HOME, SLOTS = DEFAULT_LAYOUT.part_home, DEFAULT_LAYOUT.slots
PULL, PULL_PIXELS = DEFAULT_LAYOUT.pull, DEFAULT_LAYOUT.pull_pixels
SLOT_AXLES, SOLUTION = DEFAULT_LAYOUT.axles, DEFAULT_LAYOUT.solution


class TrapInstallTests(unittest.TestCase):
    def test_arm_segments_keep_their_lengths_as_the_grip_moves(self):
        for shoulder, direction in ((480, -1), (1120, 1)):
            for wrist in ((420, 590), (740, 350), (1230, 500), (1450, 160)):
                with self.subTest(shoulder=shoulder, wrist=wrist):
                    root, elbow = arm_joints(wrist, shoulder, direction)
                    self.assertAlmostEqual(dist(root, elbow), UPPER_ARM_LENGTH)
                    self.assertAlmostEqual(dist(elbow, wrist), FOREARM_LENGTH)

    def test_work_view_replaces_installation_in_all_top_down_rooms(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertTrue(all(level.traps and level.first_person_traps for level in levels))
        self.assertEqual([level.id for level in levels if level.first_person_levers], ["stage_01"])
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
        left, bottom, right, top = PULL.bounds
        handle = (left + right) // 2, (bottom + top) // 2
        pulled = handle[0], handle[1] - round(PULL_PIXELS) - 4
        x, y = PART_HOME[NARROW]
        self.assertFalse(work.grab_handle(handle, 0))
        self.assertFalse(work.grab(upper, 0))
        self.assertTrue(work.grab((x + 12, y + 8), 0))
        self.assertEqual(work.position(NARROW), (x + 12, y + 8))
        self.assertFalse(work.place((100, 100), 0))
        self.assertEqual(work.held, NARROW)
        self.assertTrue(work.cancel_grab())
        self.assertTrue(work.grab(PART_HOME[NARROW], 0))
        self.assertFalse(work.place(lower, .1))
        self.assertEqual(work.misaligned, "lower")
        self.assertFalse(work.placed)
        self.assertEqual(work.held, NARROW)
        work.turn(1, .3)
        self.assertTrue(work.place(lower, .4))
        self.assertFalse(work.grab_handle(handle, .7))
        self.assertTrue(work.grab(PART_HOME[WIDE], 0))
        self.assertTrue(work.place(upper, .5))

        self.assertTrue(work.grab_handle(handle, 1))
        work.pointer = pulled
        self.assertGreater(work.lift(1.1), 0.)
        self.assertLess(work.lift(1.1), .2)
        self.assertFalse(work.grab(upper, 1.1))
        self.assertFalse(work.release_handle(pulled, 1.3))
        self.assertEqual(work.load_issue(), "blocked")
        self.assertFalse(work.advance(2))
        self.assertEqual(work.lift(2), 0.)
        self.assertTrue(work.grab(upper, 2))
        work.turn(-1, 2.1)
        self.assertTrue(work.place(lower, 2.32))
        self.assertEqual(work.placed, SOLUTION)

        front = work.seated_axle(WIDE, SLOT_AXLES["lower"], 2.32)
        self.assertLess(camera_space(front)[2], camera_space(SLOT_AXLES["lower"])[2])
        self.assertEqual(work.seated_axle(WIDE, SLOT_AXLES["lower"], 2.6), SLOT_AXLES["lower"])
        self.assertFalse(work.grab_handle(handle, 2.4))
        self.assertTrue(work.grab_handle(handle, 2.6))
        self.assertIsNone(work.release_handle(handle, 2.7))
        self.assertFalse(work.advance(3.))
        self.assertTrue(work.grab_handle(handle, 3.1))
        halfway = handle[0], handle[1] - round(PULL_PIXELS * .5)
        self.assertFalse(work.release_handle(halfway, 3.3))
        self.assertAlmostEqual(work.handle_released_stroke, .5, places=2)
        self.assertGreater(work.lift(3.3), 0.)
        self.assertEqual(work.lift(3.6), 0.)
        self.assertTrue(work.grab_handle(handle, 3.7))
        work.pointer = pulled
        self.assertEqual(work.lift(4.), 1.)
        self.assertFalse(work.advance(4.))
        self.assertTrue(work.release_handle(pulled, 4.))
        self.assertFalse(work.advance(4.1))
        self.assertTrue(work.advance(4.3))
        work.completed_at = 4.3
        self.assertFalse(work.advance(5.))

    def test_lever_loses_progress_when_marker_stays_outside_the_green_band(self):
        lever = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        middle = sum(SAFE_FORCE) / 2
        self.assertFalse(lever.advance(middle / FORCE_RISE))
        self.assertGreater(lever.stable_seconds, 0.)
        self.assertFalse(lever.advance(2.))
        self.assertEqual(lever.force, 1.)
        self.assertEqual(lever.stable_seconds, 0.)
        lever.holding_space = False
        self.assertFalse(lever.advance(4.))
        self.assertEqual(lever.force, 0.)
        self.assertEqual(lever.stable_seconds, 0.)

    def test_lever_keeps_progress_after_a_brief_overshoot(self):
        high = SAFE_FORCE[1]
        lever = TrapLeverView((6, 5), holding_space=True, force=high, stable_seconds=.45, updated_at=0.)
        self.assertFalse(lever.advance(.05))
        self.assertGreater(lever.force, high)
        self.assertGreater(lever.stable_seconds, .3)
        self.assertLess(lever.stable_seconds, .45)
        lever.holding_space = False
        self.assertFalse(lever.advance(.22))
        self.assertLess(lever.force, high)
        self.assertGreater(lever.stable_seconds, .2)

    def test_fixed_wall_guide_never_replaces_a_moving_connection(self):
        for arrangement, issue in (
            ({"upper": NARROW, "wall": WIDE}, "missing_lid"),
            ({"wall": NARROW, "lower": WIDE}, "missing_upper"),
        ):
            with self.subTest(arrangement=arrangement):
                work = TrapInstallView((2, 4), placed=arrangement)
                x0, y0, x1, y1 = PULL.bounds
                handle = ((x0 + x1) // 2, (y0 + y1) // 2)
                pulled = (handle[0], handle[1] - round(PULL_PIXELS) - 4)
                self.assertTrue(work.grab_handle(handle, 1.))
                self.assertEqual(work.load_issue(), issue)
                self.assertFalse(work.release_handle(pulled, 1.2))
                self.assertEqual(work.lift(1.2), 0.)
                self.assertFalse(work.advance(2.))
        self.assertEqual({DEFAULT_LAYOUT.mount_at(pos) for pos in SLOTS.values()}, set(SLOTS))

    def test_each_layout_uses_its_own_pickup_mounts_and_handle(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        work_views = [(level.id, TrapInstallView.open(level, trap)) for level in levels for trap in sorted(level.traps)]
        self.assertEqual(len({work.layout for _, work in work_views}), len(work_views))
        self.assertEqual(len(work_views), 9)
        for room, work in work_views:
            with self.subTest(room=room, trap=work.target):
                layout = work.layout
                for index, (slot, part) in enumerate(layout.solution.items()):
                    now = 2. * index
                    self.assertTrue(work.grab(layout.part_home[part], now))
                    self.assertEqual(work.held, part)
                    work.pointer = layout.slots[slot]
                    self.assertEqual(work.hovered_slot(), slot)
                    work.turn(layout.slot_turns[slot] - work.held_turn, now + .3)
                    self.assertTrue(work.place(work.pointer, now + .6))
                self.assertEqual(work.placed, layout.solution)
                left, bottom, right, top = layout.pull.bounds
                handle = ((left + right) // 2, (bottom + top) // 2)
                self.assertTrue(all(hypot(handle[0] - x, handle[1] - y) > SNAP_RADIUS for x, y in layout.slots.values()))
                self.assertTrue(work.grab_handle(handle, 3.))
                self.assertTrue(work.release_handle((handle[0], handle[1] - round(layout.pull_pixels)), 3.3))
                self.assertTrue(work.advance(3.6))

    def test_trace_follows_the_connections_from_the_hovered_mount(self):
        side_route = {"wall": NARROW, "lower": WIDE}
        for focus, pulling, placed, held, expected in (
            (None, False, SOLUTION, None, (False, False, False)),
            ("upper", False, {}, None, (True, True, False)),
            ("lower", False, {}, None, (False, False, True)),
            ("wall", False, SOLUTION, None, (False, False, False)),
            ("wall", False, side_route, None, (True, False, False)),
            ("lower", False, side_route, None, (False, True, True)),
            ("lower", False, SOLUTION, None, (True, True, True)),
            ("lower", False, SOLUTION, WIDE, (False, False, True)),
            (None, True, side_route, None, (True, False, False)),
        ):
            with self.subTest(focus=focus, pulling=pulling, placed=placed, held=held):
                self.assertEqual(traced_sections(focus, pulling, placed, held), expected)

    def test_wall_lever_settles_from_current_force_into_latched_position(self):
        lever = TrapLeverView((4, 10), force=.5)
        self.assertEqual(lever.wall_force(5.), .5)
        lever.completed_at = 5.
        self.assertEqual(lever.wall_force(5.), .5)
        self.assertAlmostEqual(lever.wall_force(5. + LATCH_ANIMATION_SECONDS / 2), .75)
        self.assertEqual(lever.wall_force(6.), 1.)
        self.assertEqual(lever.force, .5)

    def test_lever_balance_uses_elapsed_time_across_hold_and_release(self):
        smooth_frames = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        coarse_frames = TrapLeverView((6, 5), holding_space=True, updated_at=0.)
        low, high = SAFE_FORCE[0] + .014, SAFE_FORCE[1] - .014
        first = high / FORCE_RISE
        for lever in (smooth_frames, coarse_frames):
            self.assertFalse(lever.advance(first))
        now = first
        for swing in range(8):
            rising = swing % 2 == 1
            duration = (high - low) / (FORCE_RISE if rising else FORCE_FALL)
            smooth_frames.holding_space = coarse_frames.holding_space = rising
            midpoint = smooth_frames.advance(now + duration / 2)
            now += duration
            finished = coarse_frames.advance(now)
            self.assertEqual(midpoint or smooth_frames.advance(now), finished)
            if finished:
                self.assertGreaterEqual(swing, 1)
                break
        else:
            self.fail("Repeated hold and release should finish the balance")
        for lever in (smooth_frames, coarse_frames):
            self.assertEqual(lever.stable_seconds, BALANCE_SECONDS)
            self.assertLessEqual(SAFE_FORCE[0], lever.force)
            self.assertLessEqual(lever.force, SAFE_FORCE[1])
        self.assertAlmostEqual(smooth_frames.force, coarse_frames.force)
