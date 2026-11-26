"""1인칭 점검 카메라와 본편 복구 동선을 검사한다."""

import unittest
from math import atan2

from game.blueprint_rooms import blueprint_rooms
from game.inspection_controls import HEADINGS, InspectionLook, RoomLook
from game.inspection_view import Camera, NEAR, aimed_wall_lever, clip_near, wall_lever_point
from game.levels import Wire, load_levels
from game.model import Game
from game.topdown import device_entries
from tests.test_blueprint import WIRING_TURNS, blueprint_actions


PRISON_INNER_WIRE = ((3, 5), (4, 5), (5, 5))
PRISON_OUTER_WIRE = ((1, 6), (2, 6), (2, 7), (3, 7), (4, 7), (5, 7),
                     (6, 7), (6, 6), (6, 5), (7, 5), (8, 5))
TRAP_STATION_DETOURS = {
    ("stage_02", 38): ("interact", "right", "interact", "left", "down", "down", "interact", "up", "up"),
    ("stage_05", 75): ("interact", "right", "interact", "left"),
    ("stage_05", 76): ("interact",),
}


class WallInspectionTests(unittest.TestCase):
    def test_smooth_turn_and_buffer_use_time_not_frame_count(self):
        steady = InspectionLook("up", 0)
        quick = InspectionLook("up", 0)
        for look in (steady, quick):
            look.turn(1)
            look.buffer_confirm(0)
        for time in (.02, .04, .06, .08, .10):
            steady.advance(time)
        quick.advance(.10)
        self.assertAlmostEqual(steady.yaw, quick.yaw)
        self.assertEqual(quick.direction, "right")
        self.assertIsNotNone(quick.pending_until)
        quick.advance(.25)
        self.assertIsNone(quick.pending_until)

    def test_quarter_turns_wrap_and_keep_the_chosen_rotation_direction(self):
        look = InspectionLook("up", 0)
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

    def test_room_mouse_look_and_grid_movement(self):
        look = RoomLook("up")
        look.turn(393, 2000)
        self.assertLess(look.pitch, -.8)
        look.press("w", 0)
        self.assertEqual(look.movement(1.), "right")
        self.assertIsNone(look.movement(1.05))
        look.release("w")
        look.press("a", -1)
        look.release("a")
        self.assertEqual(look.movement(1.3), "up")
        self.assertIsNone(look.movement(1.6))
        look.stride = (2, 3), 2.
        self.assertEqual(look.camera_position((3, 3), 2.), (2, 3))
        self.assertEqual(look.camera_position((3, 3), 2.2), (3, 3))

    def test_prison_lever_is_only_usable_from_its_wall_in_first_person(self):
        level = blueprint_rooms(load_levels(), top_down=True)[3]
        lever, wall = next(iter(level.wall_levers.items()))
        self.assertIn(wall, level.walls)
        self.assertNotIn(lever, device_entries(Game(level), dict.fromkeys(level.gates, "closed"), set(), False))
        game = Game(level)
        game.state.installed.update(level.traps)
        self.assertFalse(game.activate_traps(lever))
        game.state.player = lever
        self.assertIsNone(game.trap_work_target())
        self.assertFalse(game.act("interact"))
        self.assertIsNone(aimed_wall_lever(game, Camera(lever, HEADINGS["left"])))
        self.assertEqual(aimed_wall_lever(game, Camera(lever, HEADINGS["right"])), lever)
        self.assertTrue(game.activate_traps(lever))
        self.assertTrue(game.state.active)

    def test_campaign_rooms_clear_with_their_real_wires_and_devices(self):
        for level in blueprint_rooms(load_levels(), top_down=True):
            with self.subTest(room=level.id):
                game = Game(level)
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
                    for step in (action, *TRAP_STATION_DETOURS.get((level.id, turn), ())):
                        if level.id == "stage_04" and turn == 83:
                            self.assertEqual(step, "interact")
                            lever, wall = next(iter(level.wall_levers.items()))
                            x, y, _ = wall_lever_point(lever, wall)
                            px, py = game.state.player
                            camera = Camera(game.state.player, atan2(x - px, py - y))
                            self.assertEqual(aimed_wall_lever(game, camera), lever)
                            self.assertTrue(game.activate_traps(lever))
                        elif step == "interact" and (work := game.trap_work_target()):
                            operation, target = work
                            self.assertFalse(game.act(step), (turn, game.state.player))
                            complete = game.install_trap if operation == "install" else game.activate_traps
                            self.assertTrue(complete(target), (turn, game.state.player, game.message))
                        elif step == "interact" and (target := game.workbench_target()):
                            self.assertTrue(game.act_at_workbench(target), (turn, game.state.player, game.message))
                            if game.state.bench_bones.get(target) == 2:
                                self.assertTrue(game.act_at_workbench(target), (turn, game.state.player, game.message))
                        else:
                            self.assertTrue(game.act(step), (turn, game.state.player, game.message))
                self.assertTrue(game.state.cleared)
