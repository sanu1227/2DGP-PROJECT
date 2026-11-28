from unittest import TestCase

from game.blueprint_rooms import blueprint_rooms
from game.gate_art import gate_axis
from game.levels import load_levels, neighbors
from game.model import Game
from game.room_sections import CAMERA_SECONDS, REVEAL_SECONDS, RoomCamera, explored_room, room_section, sections
from game.topdown_terrain import doorway_shadow


class RoomSectionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = blueprint_rooms(load_levels())
        cls.palace = cls.levels[-1]
        cls.rooms = cls.sections_for(cls.palace)

    @staticmethod
    def sections_for(level):
        return sections(level.id, level.width, level.height, level.walls, frozenset(level.gates))

    def test_campaign_gates_have_masonry_along_their_axis(self):
        for level in self.levels:
            for x, y in level.gates:
                with self.subTest(room=level.id, gate=(x, y)):
                    dx, dy = gate_axis(level, (x, y))
                    self.assertEqual(level.rows[y][x], "G")
                    self.assertTrue({(x - dx, y - dy), (x + dx, y + dy)} & level.walls)

    def test_every_floor_has_a_room_and_rooms_share_only_real_doorways(self):
        expected = (
            (4, {(4, 3), (5, 5), (8, 5)}),
            (5, {(7, 4), (5, 4), (3, 6), (6, 7)}),
            (4, {(7, 2), (8, 7), (2, 8)}),
            (4, {(4, 3), (3, 6), (8, 5)}),
            (4, {(6, 3), (7, 5), (6, 7)}),
        )
        for level, (count, thresholds) in zip(self.levels[3:], expected):
            with self.subTest(stage=level.id):
                rooms = self.sections_for(level)
                floor = {(x, y) for y in range(level.height) for x in range(level.width)} - level.walls
                self.assertEqual(rooms.keys(), floor)
                groups = set(rooms.values())
                self.assertEqual(len(groups), count)
                shared = {pos for pos in floor if sum(pos in room.floor for room in groups) > 1}
                self.assertEqual(shared, thresholds)
                self.assertLessEqual(shared, level.gates.keys())
                for room in groups:
                    for pos in room.floor:
                        if any(cell in floor - room.floor for cell in neighbors(pos)):
                            self.assertIn(pos, thresholds)

    def test_each_room_shows_its_own_devices_and_real_walls(self):
        rooms = {room.name: room for room in self.rooms.values()}
        devices = (self.palace.mirrors | self.palace.receivers | self.palace.jobs | self.palace.traps
                   | self.palace.plates | self.palace.levers | set(self.palace.replay_workers.values()))
        expected = {
            "광로 전실": {(4, 3), (3, 4)},
            "인부 기록실": {(7, 1), (8, 2), (8, 3)},
            "왕좌 수리실": {(7, 8)},
            "복귀 회랑": {(3, 6), (1, 6), (1, 8)},
        }
        for name, visible in expected.items():
            room = rooms[name]
            self.assertEqual(room.floor & devices, visible)
            self.assertLessEqual(room.walls, self.palace.walls)
            self.assertTrue(room.walls.isdisjoint(room.floor))
        self.assertIsNone(room_section(self.levels[2], self.levels[2].start))

    def test_next_puzzle_devices_stay_outside_the_current_area(self):
        checks = (
            (self.levels[3], (1, 1), {(2, 4), (3, 4), (4, 3), (4, 8)}, {(5, 2), (11, 6)}),
            (self.levels[3], (3, 6), {(3, 5), (5, 5), (4, 8)}, {(5, 2), (6, 6), (11, 6)}),
            (self.levels[4], (6, 4), {(5, 3), (5, 4), (6, 3), (6, 5), (7, 3), (7, 4)},
             {(3, 2), (2, 1), (2, 5), (11, 4), (7, 6), (10, 6)}),
            (self.levels[4], (3, 3), {(3, 2), (2, 1), (2, 5)}, {(6, 3), (7, 3), (11, 4)}),
            (self.levels[5], (1, 3), {(4, 4), (4, 5), (4, 6), (5, 4), (5, 5), (9, 4), (7, 2)},
             {(8, 1), (10, 7), (2, 10)}),
            (self.levels[6], (2, 1), {(1, 2), (3, 2), (4, 3)}, {(5, 4), (4, 6), (10, 7)}),
            (self.levels[6], (5, 5), {(4, 6), (6, 5), (7, 2)}, {(1, 2), (10, 7)}),
        )
        for level, pos, local, remote in checks:
            with self.subTest(stage=level.id, pos=pos):
                section = room_section(level, pos)
                self.assertLessEqual(local, section.floor)
                self.assertTrue(remote.isdisjoint(section.floor))

    def test_section_camera_maintains_the_same_tile_size(self):
        for level in self.levels[3:]:
            groups = set(self.sections_for(level).values())
            self.assertEqual(len({room.board.cell_size for room in groups}), 1)
            for room in groups:
                left, top, right, bottom = room.board.bounds
                self.assertTrue(all(left <= x <= right and top <= y <= bottom for x, y in room.floor))

    def test_explored_sections_stay_visible_across_thresholds_and_undo(self):
        level = self.levels[3]
        game = Game(level)
        entrance = explored_room(game)
        storage = room_section(level, (5, 3))
        workshop = room_section(level, (3, 5))
        self.assertIn(((4, 3), (5, 3)), entrance.doorways)
        for action in ("right", "down", "down", "right", "right"):
            self.assertTrue(game.act(action), game.message)
        self.assertIs(explored_room(game), entrance)
        self.assertTrue(game.act("right"))
        pair = explored_room(game)
        self.assertEqual(pair.floor, entrance.floor | storage.floor)
        self.assertNotIn(((4, 3), (5, 3)), pair.doorways)
        self.assertEqual(workshop, entrance)
        self.assertIn((3, 5), pair.floor)
        self.assertTrue(game.undo())
        self.assertIs(explored_room(game), pair)
        for action in ("left", "down", "down"):
            self.assertTrue(game.act(action), game.message)
        explored = explored_room(game)
        self.assertEqual(explored.floor, pair.floor | workshop.floor)
        self.assertNotIn((11, 6), explored.floor)
        left, top, right, bottom = explored.board.bounds
        self.assertTrue(all(left <= x <= right and top <= y <= bottom for x, y in explored.floor))
        game.restart()
        self.assertIs(explored_room(game), entrance)

    def test_camera_eases_to_the_new_frame_and_continues_through_a_second_reveal(self):
        game = Game(self.levels[3])
        camera = RoomCamera()
        start, reveals = camera.update(game, explored_room(game), 0.0)
        self.assertEqual(reveals, ())
        game.visited_cells.add((5, 3))
        second = explored_room(game)
        entered, reveals = camera.update(game, second, 1.0)
        self.assertEqual(entered.origin, start.origin)
        self.assertEqual(entered.cell_size, start.cell_size)
        self.assertEqual(reveals[0][2], 1)
        elapsed = REVEAL_SECONDS / 2
        mid, reveals = camera.update(game, second, 1 + elapsed)
        self.assertNotEqual(mid.origin, entered.origin)
        self.assertAlmostEqual(reveals[0][2], .5)
        for cell in second.floor:
            self.assertEqual(mid.pick(*mid.screen(cell)), cell)

        game.visited_cells.add((6, 5))
        third = explored_room(game)
        interrupted, reveals = camera.update(game, third, 1 + elapsed)
        self.assertEqual((interrupted.origin, interrupted.cell_size), (mid.origin, mid.cell_size))
        self.assertEqual(len(reveals), 2)
        final, reveals = camera.update(game, third, 1 + elapsed + CAMERA_SECONDS + .01)
        self.assertIs(final, third.board)
        self.assertEqual(reveals, ())

        game.restart()
        reset, reveals = camera.update(game, explored_room(game), 2.0)
        self.assertIs(reset, start)
        self.assertEqual(reveals, ())

    def test_palace_camera_waits_for_footfall_before_large_reveal(self):
        game = Game(self.palace)
        camera = RoomCamera()
        start, _ = camera.update(game, explored_room(game), 0)
        game.visited_cells.add((7, 3))
        room = explored_room(game)
        camera.update(game, room, 1, footfall=1.2)
        board, reveals = camera.update(game, room, 1.19)
        self.assertEqual(board.origin, start.origin)
        self.assertEqual(reveals[0][2], 1)
        moving, reveals = camera.update(game, room, 1.35)
        self.assertNotEqual(moving.origin, board.origin)
        self.assertLess(reveals[0][2], 1)
        self.assertIs(camera.update(game, room, 2)[0], room.board)

    def test_doorway_extends_terrain_through_the_tile_edge(self):
        room = self.rooms[self.palace.start]
        self.assertEqual(room.doorways, (((6, 3), (7, 3)),))
        self.assertEqual(room.doorway_masonry, {(7, 2), (7, 4)})
        extension = room.doorway_masonry | {(7, 3)}
        self.assertLessEqual(extension, room.terrain)
        self.assertTrue(extension.isdisjoint(room.floor | room.walls))

        shadows = [doorway_shadow(x, 3, room.doorways) for x in (6, 6.5, 7, 7.25)]
        self.assertEqual(shadows[0], 0)
        self.assertEqual(shadows[-1], 1)
        self.assertTrue(all(near < far for near, far in zip(shadows, shadows[1:])))
        self.assertEqual(doorway_shadow(7, 5, room.doorways), 0)

    def test_beam_ends_at_the_room_wall_and_keeps_its_direction(self):
        room = self.rooms[self.palace.start]
        self.assertEqual(list(room.beam_segments((((3, 2), (3, 8)),))),
                         [((3, 2), (3, 4.5))])
        self.assertEqual(list(room.beam_segments((((3, 2), (6, 5)),))),
                         [((3, 2), (5.5, 4.5))])
