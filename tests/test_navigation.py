"""Board picking and path checks use the same grid as keyboard movement."""

from copy import deepcopy
from dataclasses import replace
import unittest

from game.layout import BOARD_BOTTOM, BOARD_TOP, TUTORIAL_PANEL, WIDTH
from game.levels import load_levels
from game.model import Game
from game.navigation import IsoBoard, TopDownBoard, find_path
from tests.test_devices import load_stage, plate_stage
from tests.test_game import make_level


class NavigationTests(unittest.TestCase):
    def test_topdown_centers_and_clicks_share_square_boundaries(self):
        for width, height, tutorial in ((6, 6, True), (7, 10, False), (10, 7, False), (12, 12, False)):
            with self.subTest(size=(width, height), tutorial=tutorial):
                board = TopDownBoard(width, height, tutorial)
                x, y = board.screen((0, 0))
                self.assertEqual(board.screen((1, 1)), (x + board.cell_size, y - board.cell_size))
                for row in range(height):
                    for col in range(width):
                        self.assertEqual(board.pick(*board.screen((col, row))), (col, row))
                self.assertIsNone(board.pick(*board.screen((-.51, 0))))
                self.assertIsNone(board.pick(*board.screen((0, height - .49))))
                self.assertEqual(board.pick(*board.screen((.51, .49))), (1, 0))

    def test_isometric_pick_roundtrip_and_outer_boundaries_for_supported_sizes(self):
        for width in range(6, 13):
            for height in range(6, 13):
                with self.subTest(size=(width, height)):
                    board = IsoBoard(width, height)
                    for y in range(height):
                        for x in range(width):
                            self.assertEqual(board.pick(*board.screen((x, y))), (x, y))
                    self.assertEqual(board.pick(*board.screen((-0.49, 0))), (0, 0))
                    self.assertEqual(board.pick(*board.screen((width - 0.51, height - 1))), (width - 1, height - 1))
                    for outside in ((-0.51, 0), (width - 0.49, 0),
                                    (0, -0.51), (0, height - 0.49)):
                        self.assertIsNone(board.pick(*board.screen(outside)))
                    self.assertEqual(board.pick(*board.screen((2.49, 3.49))), (2, 3))
                    self.assertEqual(board.pick(*board.screen((2.51, 3.49))), (3, 3))

    def test_topdown_fit_enlarges_the_floor_and_keeps_playable_tiles_in_view(self):
        for level in load_levels():
            tutorial = level.id == "stage_01"
            board = TopDownBoard.fit(level.width, level.height, level.walls, tutorial)
            with self.subTest(stage=level.id):
                self.assertGreater(board.cell_size, TopDownBoard(level.width, level.height, tutorial).cell_size)
                for row in range(level.height):
                    for col in range(level.width):
                        if (col, row) in level.walls:
                            continue
                        x, y = board.screen((col, row))
                        self.assertEqual(board.pick(x, y), (col, row))
                        self.assertGreaterEqual(x - board.half_width, TUTORIAL_PANEL[2] if tutorial else 0)
                        self.assertLessEqual(x + board.half_width, WIDTH)
                        self.assertGreaterEqual(y - board.half_height, BOARD_BOTTOM)
                        self.assertLessEqual(y + board.half_height, BOARD_TOP)

    def test_path_is_shortest_avoids_walls_and_reports_unreachable_targets(self):
        game = Game(make_level([
            "########", "#@.#..E#", "#..#...#", "#..#...#",
            "#......#", "#PT..L.#", "#......#", "########",
        ]))
        before = deepcopy(game.state)
        path = find_path(game, (5, 1))
        self.assertEqual(len(path), 10)  # Four horizontal and six vertical steps around the wall.
        self.assertEqual(path[-1], (5, 1))
        self.assertNotIn(game.state.player, path)
        previous = game.state.player
        for position in path:
            self.assertEqual(sum(abs(a - b) for a, b in zip(previous, position)), 1)
            self.assertTrue(game.walkable(position))
            previous = position
        self.assertEqual(find_path(game, game.state.player), [])
        self.assertIsNone(find_path(game, (3, 1)))
        self.assertIsNone(find_path(game, (-1, 1)))
        game.level = replace(game.level, walls=game.level.walls | {(3, 4), (3, 5), (3, 6)})
        self.assertIsNone(find_path(game, (5, 1)))
        self.assertEqual(game.state, before)
        self.assertEqual(game.history, [])

    def test_solid_devices_block_walking_and_allow_interaction_from_adjacent_cells(self):
        bench, mirror = (3, 3), (4, 3)
        level = replace(make_level(), mirrors=frozenset({mirror}))
        for target, carrying, change in (
            (bench, "bone", "bench_bones"),
            (mirror, None, "mirror_rotations"),
        ):
            with self.subTest(target=target):
                game = Game(level)
                game.state.carrying = carrying
                self.assertIsNone(find_path(game, target))
                route = ["right", "right", "down"]
                if target == mirror:
                    route.append("right")
                for action in route:
                    self.assertTrue(game.act(action))
                before = deepcopy(game.state)
                self.assertFalse(game.act("down"))
                self.assertEqual(game.state, before)
                self.assertTrue(game.act("interact"))
                self.assertEqual(game.state.player, before.player)
                self.assertEqual(getattr(game.state, change), {target: 1})
                self.assertTrue(game.undo())
                self.assertEqual(game.state, before)

    def test_held_gate_allows_a_path_out_of_the_occupied_start(self):
        game = Game(load_stage(plate_stage(adjacent=True)))
        self.assertTrue(game.act("right"))
        self.assertTrue(game.act("right"))
        self.assertEqual(game.gate_status((3, 1)), "held")
        self.assertFalse(game.walkable(game.state.player))
        self.assertEqual(find_path(game, (4, 1)), [(4, 1)])
        self.assertTrue(game.act("right"))
        self.assertEqual(game.gate_status((3, 1)), "closed")

    def test_protruding_devices_block_movement_and_pathfinding(self):
        target = (3, 2)
        level = replace(make_level(), start=(2, 2))
        for device in (
            {"sources": {target: "right"}},
            {"receivers": frozenset({target})},
            {"levers": frozenset({target})},
            {"chutes": {target: (6, 4)}},
            {"chutes": {(6, 4): target}},
            {"jobs": frozenset({target})},
        ):
            with self.subTest(device=device):
                game = Game(replace(level, **device))
                before = deepcopy(game.state)
                self.assertIsNone(find_path(game, target))
                path = find_path(game, (4, 2))
                self.assertIsNotNone(path)
                self.assertNotIn(target, path)
                self.assertFalse(game.act("right"))
                self.assertEqual(game.state, before)
                self.assertFalse(game.history)

    def test_path_probe_reflects_gate_closed_by_leaving_the_plate(self):
        game = Game(load_stage(plate_stage()))
        self.assertTrue(game.act("right"))
        self.assertEqual(find_path(game, (5, 1)), [(3, 1), (4, 1), (5, 1)])
        self.assertTrue(game.act("right"))
        self.assertEqual(game.gate_status((4, 1)), "closed")
        stopped, history = deepcopy(game.state), deepcopy(game.history)
        self.assertEqual(find_path(game, (5, 1)), [(3, 2), (4, 2), (5, 2), (5, 1)])
        self.assertFalse(game.act("right"))
        self.assertEqual(game.state, stopped)
        self.assertEqual(game.history, history)


if __name__ == "__main__":
    unittest.main()
