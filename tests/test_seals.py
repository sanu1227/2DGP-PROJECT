"""본편 인장을 실제 장치 상태와 전체 복구 동선에서 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import Wire, load_levels
from game.model import Game
from game.seal_controls import HEADINGS, MAX_PITCH, SealLook, angle_delta
from game.seal_view import NEAR, Camera, anchor, clip_near
from game.seals import inspection_rooms, inspection_status
from tests.test_blueprint import WIRING_TURNS, blueprint_actions


PRISON_INNER_WIRE = ((3, 5), (4, 5), (5, 5))
PRISON_OUTER_WIRE = ((1, 6), (2, 6), (2, 7), (3, 7), (4, 7), (5, 7),
                     (6, 7), (6, 6), (6, 5), (7, 5), (8, 5))


class SealTests(unittest.TestCase):
    def setUp(self):
        self.levels = inspection_rooms(blueprint_rooms(load_levels()))

    def test_only_aligned_view_restores_and_undo_restores_the_lock(self):
        game = Game(self.levels[0])
        game.state.player = (2, 4)
        self.assertFalse(game.restore_seal("down"))
        self.assertIn("함정을 설치", game.message)
        game.state.installed.add((2, 4))
        self.assertFalse(game.restore_seal("up"))
        self.assertEqual(game.state.moves, 0)
        self.assertTrue(game.restore_seal("down"))
        self.assertEqual(game.state.player, (2, 4))
        self.assertEqual(game.state.moves, 1)
        self.assertFalse(game.restore_seal("down"))
        self.assertTrue(game.undo())
        self.assertFalse(game.state.seal_restored)
        self.assertEqual(game.state.moves, 0)
        game.state.player = (2, 6)
        self.assertFalse(game.act("interact"))
        self.assertIn("인장을 먼저", game.message)

    def test_fragments_meet_from_found_view_and_separate_from_the_alternative(self):
        line = self.levels[1].seal.sightlines[0]
        first, second = [anchor(line, depth, 0, .21) for depth in line.depths]
        correct = Camera(line.cell, HEADINGS[line.direction])
        wrong = Camera((8, 3), HEADINGS["up"])
        self.assertAlmostEqual(correct.screen(correct.space(first))[0], correct.screen(correct.space(second))[0])
        self.assertAlmostEqual(correct.screen(correct.space(first))[1], correct.screen(correct.space(second))[1])
        self.assertGreater(abs(wrong.screen(wrong.space(first))[0] - wrong.screen(wrong.space(second))[0]), 150)

    def test_smooth_turn_and_buffer_use_time_not_frame_count(self):
        steady = SealLook("up", 0)
        quick = SealLook("up", 0)
        for look in (steady, quick):
            look.face("right")
            look.buffer_restore(0)
        for time in (.02, .04, .06, .08, .10):
            steady.advance(time)
        quick.advance(.10)
        self.assertAlmostEqual(steady.yaw, quick.yaw)
        self.assertEqual(quick.direction, "right")
        self.assertIsNotNone(quick.pending_until)
        quick.advance(.25)
        self.assertIsNone(quick.pending_until)

    def test_mouse_drag_turns_only_while_held_and_keyboard_recenters(self):
        look = SealLook("up", 0)
        look.begin_drag((300, 300))
        look.move_pointer((380, 550))
        self.assertEqual(look.target_pitch, MAX_PITCH)
        self.assertGreater(angle_delta(look.target_yaw, 0), 0)
        look.end_drag((380, 550))
        target_yaw = look.target_yaw
        look.move_pointer((880, 330))
        self.assertEqual(look.target_yaw, target_yaw)
        look.face("left")
        look.advance(.40)
        self.assertEqual(look.direction, "left")
        self.assertAlmostEqual(look.pitch, 0, places=3)

    def test_near_plane_interpolates_texture_coordinates_at_the_cut(self):
        points = [(0, 0, 0, 0, 0), (2, 0, 2 * NEAR, 1, 0), (2, 2, 2 * NEAR, 1, 1)]
        clipped = clip_near(points)
        self.assertEqual(clipped[0], (1, 0, NEAR, .5, 0))
        self.assertEqual(clipped[-1], (1, 1, NEAR, .5, .5))

    def test_library_has_a_reachable_alternate_after_deployment(self):
        game = Game(self.levels[2])
        game.state.player = (1, 2)
        game.state.soldiers.add((1, 3))
        self.assertFalse(game.restore_seal("down"))
        self.assertIn("병사가 시야를", game.message)
        game.state.player = (1, 3)
        for direction in ("down", "down", "right"):
            self.assertTrue(game.act(direction), game.message)
        self.assertTrue(game.restore_seal("up"))

    def test_campaign_rooms_clear_with_their_real_wires_and_devices(self):
        for level in self.levels:
            with self.subTest(room=level.id):
                game = Game(level)
                fix_at = None
                for turn, action in enumerate(blueprint_actions(level.id), 1):
                    if port := game.conduit_at():
                        self.assertTrue(game.discover_conduit(port[1]))
                    routes = WIRING_TURNS[level.id].get(turn)
                    if level.id == "stage_04" and turn in (32, 35):
                        routes = (PRISON_INNER_WIRE, PRISON_OUTER_WIRE)
                    if routes:
                        wires = tuple(Wire(path) for path in routes)
                        if wires != game.state.wires:
                            self.assertTrue(game.apply_wiring(wires), (turn, game.message))
                    if level.id == "stage_05" and turn == 9:
                        self.assertEqual(game.state.player, (9, 3))
                        self.assertTrue(game.act("right"), game.message)
                        self.assertIn((11, 3), game.state.rubble)
                        self.assertTrue(game.act("left"), game.message)
                    if level.id == "stage_05" and turn == 13:
                        self.assertEqual(game.state.player, (11, 2))
                        for step in ("left", "down", "down", "right"):
                            self.assertTrue(game.act(step), game.message)
                        continue
                    if level.id == "stage_05" and turn == 14:
                        continue
                    if not game.state.seal_restored:
                        for line in level.seal.sightlines:
                            if inspection_status(game, line.direction)[0]:
                                self.assertTrue(game.restore_seal(line.direction))
                                fix_at = game.state.player
                                break
                    if action == "interact" and (target := game.workbench_target()):
                        self.assertTrue(game.act_at_workbench(target), (turn, game.state.player, game.message))
                        if game.state.bench_bones.get(target) == 2:
                            self.assertTrue(game.act_at_workbench(target), (turn, game.state.player, game.message))
                    else:
                        self.assertTrue(game.act(action), (turn, game.state.player, game.message))
                self.assertIsNotNone(fix_at)
                self.assertTrue(game.state.seal_restored)
                self.assertTrue(game.state.cleared)
