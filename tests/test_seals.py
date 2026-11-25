"""본편 인장을 실제 장치 상태와 전체 복구 동선에서 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import Wire, load_levels
from game.model import Game
from game.drain_repair import DrainRepair, JAM, SHARD, START, on_arc
from game.seal_controls import HEADINGS, SealLook
from game.seal_view import NEAR, Camera, anchor, clip_near
from game.seals import drain_repair_blocker, inspection_rooms, inspection_status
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
            look.turn(1)
            look.buffer_restore(0)
        for time in (.02, .04, .06, .08, .10):
            steady.advance(time)
        quick.advance(.10)
        self.assertAlmostEqual(steady.yaw, quick.yaw)
        self.assertEqual(quick.direction, "right")
        self.assertIsNotNone(quick.pending_until)
        quick.advance(.25)
        self.assertIsNone(quick.pending_until)

    def test_quarter_turns_wrap_and_keep_the_chosen_rotation_direction(self):
        look = SealLook("up", 0)
        for heading in ("right", "down", "left"):
            look.turn(1)
            self.assertEqual(look.target_direction, heading)
        self.assertIsNone(look.direction)
        look.advance(.02)
        self.assertGreater(look.yaw, HEADINGS["up"])
        look.advance(.40)
        self.assertEqual(look.direction, "left")
        look.turn(-1)
        look.advance(.80)
        self.assertEqual(look.direction, "down")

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
                    if level.seal.drain_repair and drain_repair_blocker(game) is None:
                        self.assertFalse(game.restore_seal("up"))
                        repair = DrainRepair(flow_reduced=True)
                        self.assertFalse(game.complete_drain_repair(repair))
                        repair.grab(on_arc(START, 101))
                        repair.drag(on_arc(0, 101))
                        self.assertEqual(repair.angle, JAM)
                        repair.drag(on_arc(-70, 101))
                        repair.release()
                        repair.grab(SHARD)
                        repair.drag((SHARD[0] + 75, SHARD[1]))
                        repair.grab(on_arc(repair.angle, 101))
                        for angle in (-20, 40, 120):
                            repair.drag(on_arc(angle, 101))
                        self.assertTrue(game.complete_drain_repair(repair), game.message)
                        fix_at = game.state.player
                    elif not game.state.seal_restored:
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
