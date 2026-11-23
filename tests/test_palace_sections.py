from unittest import TestCase

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels, neighbors
from game.palace_sections import palace_section, sections


class PalaceSectionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = blueprint_rooms(load_levels())
        cls.palace = cls.levels[-1]

    def test_every_palace_floor_and_door_belongs_to_a_section(self):
        floor = {(x, y) for y in range(self.palace.height) for x in range(self.palace.width)}
        self.assertEqual(sections().keys(), floor - self.palace.walls)
        self.assertEqual(len(set(sections().values())), 7)
        for pos, section in sections().items():
            self.assertIn(pos, section.floor)
            self.assertLessEqual(section.devices, section.floor)
            for neighbor in neighbors(pos):
                if neighbor in sections():
                    self.assertIn(neighbor, section.floor)
                    if neighbor in self.palace.gates:
                        self.assertIn(neighbor, section.devices)

    def test_start_and_recording_rooms_show_only_their_work(self):
        central = palace_section(self.palace, self.palace.start)
        self.assertEqual(central.name, "중앙 광로")
        self.assertIn((3, 4), central.devices)
        self.assertIn((4, 5), central.devices)
        self.assertTrue(central.devices.isdisjoint(self.palace.jobs | self.palace.traps))

        second = palace_section(self.palace, (8, 3))
        self.assertLessEqual({(7, 2), (8, 3), (9, 4), (10, 3)}, second.devices)
        self.assertNotIn((11, 2), second.floor)
        self.assertNotIn((2, 3), second.floor)
        self.assertIsNone(palace_section(self.levels[-2], self.levels[-2].start))

    def test_section_camera_fits_the_existing_walkable_area(self):
        for section in set(sections().values()):
            xs, ys = zip(*section.floor)
            self.assertEqual(section.board.bounds, (min(xs), min(ys), max(xs), max(ys)))

    def test_entrances_join_the_brick_perimeter_without_covering_puzzle_tiles(self):
        for section in set(sections().values()):
            self.assertTrue(section.floor.isdisjoint(section.walls))
            self.assertTrue(section.devices.isdisjoint(section.entrances))
            self.assertLessEqual(section.entrances, section.floor)
            for start, end in section.passages:
                self.assertIn(start, section.floor)
                self.assertIn(end, section.floor)
                self.assertNotIn(end, self.palace.walls)

    def test_beams_show_only_the_local_span_without_straightening(self):
        central = palace_section(self.palace, self.palace.start)
        self.assertEqual(list(central.beam_segments((((4, 5), (4, 9)),))),
                         [((4, 5), (4, 7.5))])
        self.assertEqual(list(central.beam_segments((((3, 5), (6, 8)),))),
                         [((3, 5), (4.5, 6.5))])
        openings = central.opening_directions(self.palace.solid_devices)
        [(start, end)] = central.beam_segments((((4, 5), (4, 9)),), openings)
        self.assertEqual(start, (4, 5))
        self.assertAlmostEqual(end[1], 7.23)
