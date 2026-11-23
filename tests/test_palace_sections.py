from unittest import TestCase

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels, neighbors
from game.palace_sections import palace_section, sections
from game.topdown_terrain import doorway_shadow


class PalaceSectionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = blueprint_rooms(load_levels())
        cls.palace = cls.levels[-1]
        cls.rooms = sections(cls.palace.width, cls.palace.height, cls.palace.walls)

    def test_every_floor_has_a_room_and_rooms_share_only_real_doorways(self):
        floor = {(x, y) for y in range(self.palace.height) for x in range(self.palace.width)}
        self.assertEqual(self.rooms.keys(), floor - self.palace.walls)
        groups = set(self.rooms.values())
        self.assertEqual(len(groups), 4)
        shared = {(6, 3), (7, 5), (6, 7)}
        self.assertEqual({pos for pos in self.rooms if sum(pos in room.floor for room in groups) > 1}, shared)
        for door in shared:
            self.assertEqual(sum(pos in self.rooms for pos in neighbors(door)), 2)

    def test_each_room_shows_its_own_devices_and_real_walls(self):
        rooms = {room.name: room for room in self.rooms.values()}
        devices = (self.palace.mirrors | self.palace.receivers | self.palace.jobs | self.palace.traps
                   | self.palace.plates | self.palace.levers | set(self.palace.replay_workers.values()))
        expected = {
            "광로 전실": {(3, 2), (3, 4)},
            "인부 기록실": {(7, 1), (8, 1)},
            "왕좌 수리실": {(8, 8), (10, 8)},
            "복귀 회랑": {(3, 7)},
        }
        for name, visible in expected.items():
            room = rooms[name]
            self.assertEqual(room.floor & devices, visible)
            self.assertLessEqual(room.walls, self.palace.walls)
            self.assertTrue(room.walls.isdisjoint(room.floor))
        self.assertIsNone(palace_section(self.levels[-2], self.levels[-2].start))

    def test_section_camera_maintains_the_same_tile_size(self):
        groups = set(self.rooms.values())
        self.assertEqual(len({room.board.cell_size for room in groups}), 1)
        for room in groups:
            left, top, right, bottom = room.board.bounds
            self.assertTrue(all(left <= x <= right and top <= y <= bottom for x, y in room.floor))

    def test_return_doorway_extends_terrain_through_the_tile_edge(self):
        room = self.rooms[(5, 7)]
        self.assertEqual(room.doorways, (((6, 7), (7, 7)),))
        self.assertEqual(room.doorway_masonry, {(7, 6), (7, 8)})
        extension = room.doorway_masonry | {(7, 7)}
        self.assertLessEqual(extension, room.terrain)
        self.assertTrue(extension.isdisjoint(room.floor | room.walls))

        shadows = [doorway_shadow(x, 7, room.doorways) for x in (6, 6.5, 7, 7.25)]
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
