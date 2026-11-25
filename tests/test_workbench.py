"""해골 병사가 바닥 조립으로 바로 이어지는 흐름을 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.field_art import ROOT as ART_ROOT
from game.levels import load_levels
from game.model import Game
from game.play_effects import WorkFeedback
from game.seals import inspection_rooms
from game.workbench_view import (
    ASSEMBLY_BACKDROPS, ASSEMBLE_BUTTON, PARTS, SNAP_MARGIN, SNAP_SECONDS,
    WorkbenchView, socket_at,
)


def center(button):
    left, bottom, right, top = button.bounds
    return (left + right) // 2, (bottom + top) // 2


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

    def test_second_delivery_opens_assembly_directly(self):
        game = self.game
        self.assertIsNone(WorkbenchView.open(game, (6, 5)))
        self.assertIsNone(WorkbenchView.open(game, self.bench))
        self.assertEqual((game.state.bench_bones, game.state.carrying, game.state.moves),
                         ({self.bench: 1}, None, 1))
        game.state.carrying = "bone"
        view = WorkbenchView.open(game, self.bench)
        self.assertEqual((game.state.bench_bones, game.state.carrying, game.state.moves),
                         ({self.bench: 2}, None, 2))
        self.assertTrue(view.can_fit(game, 0))
        self.assertFalse(view.clicked_action(center(ASSEMBLE_BUTTON)))
        reopened = WorkbenchView.open(game, self.bench)
        self.assertTrue(reopened.can_fit(game, 0))
        self.assertEqual(game.state.moves, 2)

    def test_every_assembly_stage_and_part_has_an_image(self):
        for level in inspection_rooms(blueprint_rooms(load_levels())):
            if level.first_person_assembly:
                self.assertTrue((ART_ROOT / ASSEMBLY_BACKDROPS / f"{level.id}.jpg").is_file(), level.id)
        for part in PARTS:
            self.assertTrue((ART_ROOT / part.image_path).is_file(), part.image_path)

    def test_only_matching_slot_accepts_a_dragged_part(self):
        view = WorkbenchView(self.bench)
        self.assertIsNone(view.drop_part(PARTS[0].anchor))
        for index, part in reversed(tuple(enumerate(PARTS))):
            with self.subTest(part=part.tray.action):
                source = center(part.tray)
                for other in PARTS:
                    if other is part:
                        continue
                    self.assertTrue(view.grab_part(source))
                    self.assertFalse(view.fit_selected())
                    self.assertFalse(view.drop_part(other.anchor))
                    self.assertTrue(view.missed_slot)
                    self.assertNotIn(index, view.fitted)
                self.assertTrue(view.grab_part(source))
                self.assertTrue(view.drop_part(part.anchor))
                self.assertEqual(view.fitted, set(range(index, len(PARTS))))
                self.assertFalse(view.missed_slot)
                self.assertFalse(view.grab_part(source))

    def test_assembly_button_unlocks_after_all_body_parts_are_fitted(self):
        game = self.game
        self.assertTrue(game.act_at_workbench(self.bench))
        game.state.carrying = "bone"
        view = WorkbenchView.open(game, self.bench)
        self.assertTrue(view.can_fit(game, 0))

        button = center(ASSEMBLE_BUTTON)
        self.assertFalse(view.clicked_action(button))
        last_part = len(PARTS) - 1
        view.step_part(-1)
        self.assertEqual(view.selected, last_part)
        self.assertTrue(view.fit_selected())
        self.assertEqual(view.fitted, {last_part})
        self.assertEqual(view.selected, 0)
        view.step_part(-1)
        self.assertEqual(view.selected, last_part - 1)
        for _ in range(last_part):
            self.assertFalse(view.clicked_action(button))
            self.assertTrue(view.fit_selected())
        self.assertFalse(view.fit_selected())
        self.assertTrue(view.clicked_action(button))
        self.assertEqual((game.state.moves, game.state.carrying, game.state.bench_bones),
                         (2, None, {self.bench: 2}))

    def test_drop_snaps_from_outside_the_outline_and_settles_at_the_joint(self):
        part = PARTS[0]
        x, y = max(part.contours[0], key=lambda vertex: vertex[1])
        near = (x, y + SNAP_MARGIN // 2)
        far = (x, y + SNAP_MARGIN + 1)
        self.assertEqual(socket_at(near)[0], 0)
        self.assertGreater(socket_at(near)[1], 0)
        self.assertIsNone(socket_at(far)[0])

        game = self.game
        game.state.bench_bones[self.bench] = 2
        game.state.carrying = None
        view = WorkbenchView.open(game, self.bench)
        view.fitted.update(range(1, len(PARTS)))
        self.assertTrue(view.grab_part(center(part.tray)))
        self.assertTrue(view.drop_part(near, 1))
        snap = view.snaps[0]
        self.assertNotEqual(snap.point, near)
        self.assertNotEqual(snap.point, part.anchor)
        self.assertEqual(snap.pose(part.anchor, 1 + SNAP_SECONDS + .01), (part.anchor, 0))
        self.assertFalse(view.can_confirm(game, 1 + SNAP_SECONDS / 2))
        self.assertTrue(view.can_confirm(game, 1 + SNAP_SECONDS))
