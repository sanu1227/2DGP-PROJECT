"""해골 병사가 바닥 조립으로 바로 이어지는 흐름을 검사한다."""

import unittest

from PIL import Image

from game.blueprint_rooms import blueprint_rooms
from game.field_art import ROOT as ART_ROOT
from game.levels import load_levels
from game.model import Game
from game.play_effects import WorkFeedback
from game.seals import inspection_rooms
from game.workbench_view import (
    ASSEMBLY_BACKDROPS, ASSEMBLE_BUTTON, GESTURE_SECONDS, SNAP_MARGIN, SNAP_SECONDS,
    WorkbenchView, assembly_design, socket_at,
)


def center(button):
    left, bottom, right, top = button.bounds
    return (left + right) // 2, (bottom + top) // 2


PART_COUNTS = {"stage_02": 10, "stage_03": 7, "stage_04": 8, "stage_05": 9, "stage_06": 11}


def pickup_point(session, index):
    design = session.design
    if not design.bone_pile:
        return center(design.parts[index].tray)
    bone = next(bone for bone in design.bone_pile if bone.index == index)
    x, y = bone.center
    for distance in range(0, 81, 3):
        for dx, dy in ((0, -distance), (0, distance), (-distance, 0), (distance, 0),
                       (-distance, -distance), (distance, -distance), (distance, distance), (-distance, distance)):
            point = (x + dx, y + dy)
            if point[1] <= 119:
                continue
            top = next((entry.index for entry in reversed(design.bone_pile)
                        if entry.contains(design.parts[entry.index], point)), None)
            if top == index:
                return point
    raise AssertionError(f"바닥에서 조각 {index}을 집을 수 없습니다.")


class FirstPersonWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(inspection_rooms(blueprint_rooms(load_levels()))[1])
        self.game.state.player = (3, 5)
        self.game.state.carrying = "bone"
        self.bench = (4, 5)
        self.design = assembly_design(self.game.level.id)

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
        guards = set()
        for level in inspection_rooms(blueprint_rooms(load_levels())):
            if not level.first_person_assembly:
                continue
            with self.subTest(level=level.id):
                self.assertTrue((ART_ROOT / ASSEMBLY_BACKDROPS / f"{level.id}.jpg").is_file(), level.id)
                design = assembly_design(level.id)
                self.assertTrue((ART_ROOT / design.art).is_file(), design.art)
                self.assertNotIn(design.art, guards)
                guards.add(design.art)
                session = WorkbenchView((0, 0), design)
                blocked = design.gesture.blocks if design.gesture else None
                order = sorted(range(len(design.parts)), key=lambda index: index == blocked)
                for index in order:
                    if index == blocked:
                        self.assertTrue(session.complete_gesture(1))
                    part = design.parts[index]
                    self.assertTrue((ART_ROOT / part.image_path).is_file(), part.image_path)
                    self.assertTrue(session.grab_part(pickup_point(session, index)))
                    self.assertTrue(session.drop_part(part.anchor))
                if design.gesture and session.gesture_done is None:
                    self.assertTrue(session.complete_gesture(1))
                self.assertTrue(session.assembly_ready)

    def test_room_gestures_require_their_bones_and_the_correct_motion(self):
        for room in range(3, 7):
            with self.subTest(room=room):
                design = assembly_design(f"stage_0{room}")
                session = WorkbenchView(self.bench, design)
                gesture = design.gesture
                x, y = (round(value) for value in gesture.handle)
                dx, dy = gesture.travel
                self.assertFalse(session.begin_gesture((x, y), 1))
                if gesture.blocks is not None:
                    self.assertFalse(session.grab_part(pickup_point(session, gesture.blocks)))
                for index in gesture.requires:
                    part = design.parts[index]
                    self.assertTrue(session.grab_part(pickup_point(session, index)))
                    self.assertTrue(session.drop_part(part.anchor))
                self.assertTrue(session.begin_gesture((x, y), 1))
                wrong = (x - dx, y - dy) if gesture.travel != (0, 0) else (x + 81, y)
                self.assertFalse(session.release_gesture(wrong, 1))
                self.assertTrue(session.begin_gesture((x, y), 2))
                self.assertTrue(session.release_gesture((x + dx, y + dy), 2))
                self.assertEqual(session.gesture_amount(2 + GESTURE_SECONDS + .01), 1)
                if gesture.blocks is not None:
                    self.assertTrue(session.grab_part(pickup_point(session, gesture.blocks)))

    def test_every_assembly_has_its_own_fragment_count(self):
        levels = inspection_rooms(blueprint_rooms(load_levels()))
        stages = {level.id: assembly_design(level.id) for level in levels if level.first_person_assembly}
        self.assertEqual({key: len(design.parts) for key, design in stages.items()}, PART_COUNTS)
        for stage, design in stages.items():
            with self.subTest(stage=stage):
                self.assertTrue(design.solid_silhouette)
                self.assertEqual({bone.index for bone in design.bone_pile}, set(range(len(design.parts))))
                self.assertGreater(sum(part.bitmap is not None for part in design.parts), 5)
                self.assertEqual(len(design.eyes), 2)

    def test_first_assembly_has_separately_pickable_fragments(self):
        session = WorkbenchView(self.bench, self.design)
        self.assertEqual(len(self.design.parts), 10)
        self.assertTrue(all(part.bitmap is not None for part in self.design.parts))

        def alpha_total(mask):
            return sum(value * count for value, count in enumerate(mask.histogram()))

        with Image.open(ART_ROOT / self.design.art) as image:
            self.assertEqual(sum(alpha_total(part.alpha_mask) for part in self.design.parts),
                             alpha_total(image.getchannel("A")))
        for index in range(len(self.design.parts)):
            self.assertEqual(session.pile_bone_at(pickup_point(session, index)), index)
        self.assertFalse(session.grab_part((180, 180)))
        source = pickup_point(session, 3)
        self.assertTrue(session.grab_part(source))
        self.assertEqual(session.dragging, 3)
        self.assertIsNone(session.drop_part(source))
        self.assertEqual(session.pile_bone_at(source), 3)

    def test_only_matching_slot_accepts_a_dragged_part(self):
        parts = self.design.parts
        view = WorkbenchView(self.bench, self.design)
        self.assertIsNone(view.drop_part(parts[0].anchor))
        for index, part in reversed(tuple(enumerate(parts))):
            with self.subTest(part=part.tray.action):
                source = pickup_point(view, index)
                for other in parts:
                    if other is part:
                        continue
                    self.assertTrue(view.grab_part(source))
                    self.assertFalse(view.fit_selected())
                    self.assertFalse(view.drop_part(other.anchor))
                    self.assertTrue(view.missed_slot)
                    self.assertNotIn(index, view.fitted)
                self.assertTrue(view.grab_part(source))
                self.assertTrue(view.drop_part(part.anchor))
                self.assertEqual(view.fitted, set(range(index, len(parts))))
                self.assertFalse(view.missed_slot)
                self.assertNotEqual(view.pile_bone_at(source), index)

    def test_assembly_button_unlocks_after_all_body_parts_are_fitted(self):
        game = self.game
        self.assertTrue(game.act_at_workbench(self.bench))
        game.state.carrying = "bone"
        view = WorkbenchView.open(game, self.bench)
        self.assertTrue(view.can_fit(game, 0))

        button = center(ASSEMBLE_BUTTON)
        self.assertFalse(view.clicked_action(button))
        last_part = len(view.design.parts) - 1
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
        parts = self.design.parts
        part = parts[0]
        x, y = part.anchor
        y = round(y + part.socket_mask.height / 2)
        near = (x, y + SNAP_MARGIN // 2)
        far = (x, y + SNAP_MARGIN + 1)
        self.assertEqual(socket_at(near, parts)[0], 0)
        self.assertGreater(socket_at(near, parts)[1], 0)
        self.assertIsNone(socket_at(far, parts)[0])

        game = self.game
        game.state.bench_bones[self.bench] = 2
        game.state.carrying = None
        view = WorkbenchView.open(game, self.bench)
        view.fitted.update(range(1, len(parts)))
        self.assertTrue(view.grab_part(pickup_point(view, 0)))
        self.assertTrue(view.drop_part(near, 1))
        snap = view.snaps[0]
        self.assertNotEqual(snap.point, part.anchor)
        self.assertEqual(snap.point, near)
        self.assertEqual(snap.pose(part.anchor, 1 + SNAP_SECONDS + .01), (part.anchor, 0))
        self.assertFalse(view.can_confirm(game, 1 + SNAP_SECONDS / 2))
        self.assertTrue(view.can_confirm(game, 1 + SNAP_SECONDS))
