"""1인칭 점검 카메라와 본편 복구 동선을 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.gate_art import gate_axis, gate_jambs
from game.inspection_controls import HEADINGS, ROOM_TURN_SECONDS, InspectionLook, RoomLook
from game.inspection_view import Camera, NEAR, aimed_wall_lever, clip_near, room_camera, room_inspection_target, wall_lever_faces
from game.levels import Wire, load_levels
from game.model import Game
from game.topdown import device_entries
from game.wall_lever import rotating_handle
from tests.test_blueprint import WIRING_TURNS, blueprint_actions


PRISON_INNER_WIRE = ((3, 5), (4, 5), (5, 5))
PRISON_OUTER_WIRE = ((1, 6), (2, 6), (2, 7), (3, 7), (4, 7), (5, 7),
                     (6, 7), (6, 6), (6, 5), (7, 5), (8, 5))
TRAP_STATION_DETOURS = {
    ("stage_02", 38): ("interact", "right", "interact", "left", "down", "down", "interact", "up", "up"),
    ("stage_05", 75): ("interact", "right", "interact", "left"),
    ("stage_05", 76): ("interact",),
}
CAMPAIGN_INSPECTIONS = {
    ("stage_02", 38, (3, 6)): "right",
    **{("stage_05", turn, (6, 4)): "up" for turn in (1, 2, 17, 18)},
    ("stage_06", 103, (3, 2)): "up",
    ("stage_07", 67, (11, 8)): "down",
}


class WallInspectionTests(unittest.TestCase):
    def test_gate_jambs_only_overlap_solid_neighbors(self):
        for level in blueprint_rooms(load_levels()):
            for pos in level.gates:
                with self.subTest(stage=level.id, gate=pos):
                    dx, dy = axis = gate_axis(level, pos)
                    x, y = pos
                    (left, inner_left), (inner_right, right) = gate_jambs(level, pos, axis)
                    self.assertEqual(left < -.50, (x - dx, y - dy) in level.walls)
                    self.assertEqual(right > .50, (x + dx, y + dy) in level.walls)
                    self.assertLess(inner_left, 0)
                    self.assertGreater(inner_right, 0)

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

    def test_room_clicks_turn_exactly_one_quarter_from_the_same_cell(self):
        game = Game(blueprint_rooms(load_levels(), top_down=True)[3])
        look = RoomLook("up")
        now = 0.
        for direction in ("right", "down", "left", "up"):
            look.turn(1, now)
            now += ROOM_TURN_SECONDS
            look.advance(now)
            camera = room_camera(game, look)
            self.assertEqual(camera.yaw, HEADINGS[direction])
            self.assertEqual(camera.position, game.level.start)
        look.turn(-1, now)
        look.advance(now + ROOM_TURN_SECONDS)
        self.assertEqual(look.direction, "left")

    def test_room_turn_eases_and_keeps_each_queued_click(self):
        look = RoomLook("up")
        look.turn(1, 0.)
        look.advance(ROOM_TURN_SECONDS / 4)
        self.assertGreater(look.yaw, 0.)
        self.assertLess(look.yaw, HEADINGS["right"] / 4)
        look.turn(1, ROOM_TURN_SECONDS / 4)
        look.advance(ROOM_TURN_SECONDS / 2)
        self.assertAlmostEqual(look.yaw, HEADINGS["right"] / 2)
        look.advance(ROOM_TURN_SECONDS)
        self.assertTrue(look.turning)
        self.assertEqual(look.yaw, HEADINGS["right"])
        look.advance(2 * ROOM_TURN_SECONDS)
        self.assertEqual(look.yaw, HEADINGS["down"])
        self.assertFalse(look.turning)

    def test_prison_lever_is_only_usable_from_its_wall_in_first_person(self):
        level = blueprint_rooms(load_levels(), top_down=True)[3]
        lever, wall = next(iter(level.wall_levers.items()))
        self.assertIn(wall, level.walls)
        self.assertNotIn(lever, device_entries(Game(level), dict.fromkeys(level.gates, "closed"), set(), False))
        game = Game(level)
        game.state.installed.update(level.traps)
        self.assertFalse(game.activate_traps(lever))
        game.state.player = (2, 9)
        distant = room_camera(game, RoomLook("right"))
        x_values = [x for face in wall_lever_faces(distant, lever, wall) for x, _ in face.points]
        self.assertGreater(max(x_values) - min(x_values), 115)
        self.assertIsNone(aimed_wall_lever(game, distant))
        game.state.player = (4, 9)
        self.assertIsNone(aimed_wall_lever(game, room_camera(game, RoomLook("down"))))
        game.state.player = (3, 10)
        self.assertEqual(aimed_wall_lever(game, room_camera(game, RoomLook("right"))), lever)
        game.state.player = lever
        self.assertIsNone(game.trap_work_target())
        self.assertFalse(game.act("interact"))
        self.assertIsNone(aimed_wall_lever(game, Camera(lever, HEADINGS["left"])))
        self.assertEqual(aimed_wall_lever(game, Camera(lever, HEADINGS["right"])), lever)
        self.assertTrue(game.activate_traps(lever))
        self.assertTrue(game.state.active)

    def test_wall_lever_has_depth_and_rotates_around_fixed_axle(self):
        level = blueprint_rooms(load_levels(), top_down=True)[3]
        lever, wall = next(iter(level.wall_levers.items()))
        camera = Camera((3, 10), HEADINGS["right"])
        faces = tuple(wall_lever_faces(camera, lever, wall))
        depths = [face.depth for face in faces]
        self.assertGreater(max(depths) - min(depths), .20)
        self.assertTrue(any(len(set(face.vertex_colors)) > 1 for face in faces))
        idle = tuple(rotating_handle(0.))
        pulled = tuple(rotating_handle(1.))
        self.assertLess(min(x for face in idle for x, _, _ in face.points), -.21)
        self.assertGreater(max(x for face in pulled for x, _, _ in face.points), .18)
        self.assertEqual(idle[-18:], pulled[-18:])

    def test_inspection_devices_keep_their_existing_cells_and_require_facing(self):
        levels = blueprint_rooms(load_levels(), top_down=True)
        self.assertTrue(all(level.has_inspection_devices for level in levels))
        for level in levels:
            with self.subTest(room=level.id):
                self.assertTrue(level.wall_levers.keys() <= level.levers)
                self.assertTrue(set(level.wall_levers.values()) <= level.walls)
                self.assertTrue(level.inspection_mirrors <= level.mirrors - level.movable_mirrors)
        game = Game(levels[4])
        game.state.player = (6, 4)
        mirror = next(iter(game.level.inspection_mirrors))
        self.assertFalse(game.act("interact"))
        self.assertIsNone(room_inspection_target(game, RoomLook("down")))
        target = room_inspection_target(game, RoomLook("up"))
        self.assertEqual((target.action, target.cell, target.ready), ("mirror", mirror, True))
        self.assertTrue(game.rotate_inspection_mirror(mirror))
        game = Game(levels[7])
        game.state.player = (3, 3)
        self.assertIsNone(room_inspection_target(game, RoomLook("right")))
        self.assertTrue(game.act("interact"))
        game.state.player = (5, 8)
        self.assertIsNone(room_inspection_target(game, RoomLook("down")))
        target = room_inspection_target(game, RoomLook("right"))
        self.assertEqual((target.action, target.cell), ("conduit", (6, 8)))
        game = Game(levels[0])
        game.state.player = (4, 3)
        self.assertIsNone(room_inspection_target(game, RoomLook("up")))
        target = room_inspection_target(game, RoomLook("down"))
        self.assertEqual((target.action, target.cell), ("conduit", (4, 4)))
        self.assertTrue(game.discover_conduit("down"))
        self.assertIsNone(room_inspection_target(game, RoomLook("down")))

    def test_campaign_rooms_clear_with_their_real_wires_and_devices(self):
        for level in blueprint_rooms(load_levels(), top_down=True):
            with self.subTest(room=level.id):
                game = Game(level)
                for turn, action in enumerate(blueprint_actions(level.id), 1):
                    if level.wiring_required_for_exit and (port := game.conduit_at()):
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
                            self.assertTrue(game.act("left"))
                            self.assertTrue(game.act("down"))
                            lever = aimed_wall_lever(game, room_camera(game, RoomLook("right")))
                            self.assertIn(lever, level.wall_levers)
                            self.assertTrue(game.activate_traps(lever))
                            self.assertTrue(game.act("up"))
                            self.assertTrue(game.act("right"))
                        elif step == "interact" and (direction := CAMPAIGN_INSPECTIONS.get((level.id, turn, game.state.player))):
                            target = room_inspection_target(game, RoomLook(direction))
                            self.assertIsNotNone(target, (level.id, turn, game.state.player))
                            self.assertTrue(target.ready, (level.id, turn, target.hint))
                            complete = game.activate_traps if target.action == "activate" else game.rotate_inspection_mirror
                            self.assertTrue(complete(target.cell), (level.id, turn, game.message))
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
                if level.id == "stage_03":
                    self.assertFalse(game.state.discovered_conduits)
                    self.assertFalse(game.blueprint_complete(game.state))
                    self.assertTrue(all(game.gate_status(gate) == "closed" for gate in level.paint_gates))
