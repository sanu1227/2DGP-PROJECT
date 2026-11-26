"""보물창고의 추 재사용과 왕좌실의 최종 봉쇄 순서를 검사한다."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from game.device_links import device_links
from game.levels import load_levels
from game.model import Game
from game.navigation import IsoBoard
from game.themes import scene_for, themed_floor
from game.worker_view import draw_worker_status
from tests.solutions import SOLUTIONS


class LateRoomTests(unittest.TestCase):
    def play(self, game, *directions):
        for action in directions:
            self.assertTrue(game.act(action), game.message)

    def test_link_marks_display_the_chute_pair_and_follow_worker_connections(self):
        levels = load_levels()
        sewer = levels[4]
        inlet, outlet = next(iter(sewer.chutes.items()))
        shared = [link for link in device_links(sewer) if outlet in link.cells]
        self.assertEqual([link.cells for link in shared], [(inlet, outlet)])

        throne_room = levels[7]
        routes = {link.cells for link in device_links(throne_room)}
        for station, (seals, _) in throne_room.echo_links.items():
            for gate, seal in seals.items():
                self.assertIn((station, seal, gate), routes)

    def test_second_worker_needs_a_weight_on_the_other_plate(self):
        level = load_levels()[6]
        gate = next(pos for pos in level.gates if level.device_labels[pos] == "J2")
        station = next(pos for pos, (seals, _) in level.echo_links.items() if gate in seals)
        plate = level.gates[gate]
        self.assertIn(plate, level.plates)
        weight_plate = next(pos for pos in level.plates if level.device_labels[pos] == "P2")
        weight_gate = next(pos for pos, control in level.gates.items() if control == weight_plate)
        for weighted in (False, True):
            with self.subTest(weighted=weighted):
                game = Game(level)
                game.state.player = (5, 6)
                if weighted:
                    game.state.items[weight_plate] = game.state.items.pop((2, 4))
                self.play(game, "left", "right", "up", "up", "up")
                self.assertEqual(game.state.replay_workers[station], level.replay_workers[station])
                self.play(game, "down", "up", "down")
                self.assertEqual(game.gate_status(gate), "closed")
                self.play(game, "up")
                self.assertEqual(game.plate_pressed(plate), weighted)
                self.assertEqual(game.gate_status(gate), "open" if weighted else "closed")
                game.state.items.pop(weight_plate, None)
                self.assertEqual(game.gate_status(weight_gate), "closed")
                self.assertEqual(game.gate_status(gate), "open" if weighted else "closed")

    def test_recording_is_single_use_and_successful_interaction_advances_worker(self):
        level = load_levels()[6]
        game = Game(level)
        station = min(level.replay_workers)
        game.state.player = (2, 2)
        part = next(pos for pos, kind in game.state.items.items() if kind == "part")
        game.state.carrying = game.state.items.pop(part)
        self.play(game, "right", "up", "down", "up")
        self.assertEqual(game.state.recorded_stations, {station})
        self.assertTrue(game.undo())
        self.assertEqual(game.state.recording.inputs, ("up", "down"))
        self.assertFalse(game.state.recorded_stations)
        self.play(game, "up", "interact")
        self.assertEqual(game.state.player, (3, 1))
        self.assertEqual(game.state.replay_workers[station], (1, 1))
        self.play(game, "down", "up", "down")
        self.assertEqual(game.state.player, station)
        self.assertIsNone(game.state.recording)
        self.assertFalse(game.can_interact())
        game.restart()
        self.assertFalse(game.state.recorded_stations)

    def test_reset_recording_restores_only_the_selected_worker_and_allows_another_take(self):
        level = load_levels()[6]
        game = Game(level)
        first, second = sorted(level.replay_workers)
        game.state.player = (2, 2)
        game.state.replay_workers[first] = (1, 3)
        game.state.replay_workers[second] = (5, 5)
        game.state.recorded_stations.add(second)
        self.play(game, "right", "up", "down", "up", "down", "up", "down")
        self.assertEqual(game.state.player, first)
        self.assertNotEqual(game.state.replay_workers[first], (1, 3))
        self.assertFalse(game.state.echo.remaining)
        before = deepcopy(game.state)
        visited = game.visited_cells.copy()

        self.assertTrue(game.reset_worker_recording())
        expected = deepcopy(before)
        expected.echo = None
        expected.recorded_stations.remove(first)
        expected.replay_workers[first] = expected.worker_recording_starts.pop(first)
        self.assertEqual(game.state, expected)
        self.assertEqual(game.visited_cells, visited)
        self.assertTrue(game.undo())
        self.assertEqual(game.state, before)
        self.assertTrue(game.reset_worker_recording())
        self.assertTrue(game.reset_worker_recording())
        self.assertEqual(game.state, expected)

        self.play(game, "interact", "up")
        self.assertEqual(game.state.recording.origin, first)
        self.assertEqual(game.state.recording.inputs, ("up",))
        self.assertTrue(game.reset_worker_recording())
        self.assertIsNone(game.state.recording)
        self.assertEqual(game.state.player, (3, 1))
        self.assertEqual(game.state.replay_workers[first], (1, 3))
        self.assertFalse(game.reset_worker_recording())

    def test_palace_worker_opens_the_repair_room_after_reaching_its_seal(self):
        level = load_levels()[7]
        game = Game(level)
        station, = level.replay_workers
        (gate, seal), = level.echo_links[station][0].items()
        receiver, = level.receivers
        gate_to_recording = next(gate for gate, control in level.gates.items() if control == receiver)
        self.assertEqual(game.gate_status(gate_to_recording), "closed")
        self.assertEqual(game.gate_status(gate), "closed")

        route = SOLUTIONS[level.id]
        self.play(game, *route[:13])
        self.assertEqual(game.gate_status(gate_to_recording), "open")
        self.assertEqual(game.state.echo.remaining, ("down", "down", "right", "right"))
        self.play(game, *route[13:16])
        self.assertEqual(game.gate_status(gate), "closed")
        self.play(game, route[16])
        self.assertEqual(game.state.replay_workers[station], seal)
        self.assertEqual(game.gate_status(gate), "open")
        self.play(game, *route[17:])
        self.assertTrue(game.state.active)
        self.assertTrue(game.state.cleared)

    def test_worker_status_shows_recording_order_and_open_doors(self):
        level = load_levels()[7]
        game = Game(level)
        route = SOLUTIONS[level.id]
        self.play(game, *route[:9])

        def hud():
            view = Mock()
            with (patch("game.worker_view.p.draw_rectangle"),
                  patch("game.worker_view.draw_direction_arrow") as arrow):
                self.assertTrue(draw_worker_status(view, game, "", (0, 0, 0)))
            directions = [call.args[2] for call in arrow.call_args_list]
            labels = {call.args[2] for calls in (view.text, view.centered) for call in calls.call_args_list}
            return directions, labels

        self.play(game, *route[9:12])
        directions, labels = hud()
        self.assertEqual(directions, ["down", "down", "right"])
        self.assertIn("발걸음 기록 3/4", labels)

        self.play(game, route[12])
        directions, labels = hud()
        self.assertEqual(directions, ["down", "down", "right", "right"])
        self.assertTrue({"인부 재생 0/4", "J1 닫힘"} <= labels)
        self.play(game, *route[13:17])
        self.assertTrue({"재생 완료 4/4", "J1 통과"} <= hud()[1])
        self.assertTrue(game.undo())
        self.assertTrue({"인부 재생 3/4", "J1 닫힘"} <= hud()[1])

    def test_new_themes_and_twelve_cell_boards_resolve_real_assets(self):
        root = Path(__file__).resolve().parents[1]
        for level in load_levels()[6:]:
            scene = scene_for(level)
            pack = scene["packs"][0]
            manifest = json.loads((root / "assets/map_pack_v1" / pack / "manifest.json").read_text(encoding="utf-8"))
            validation = json.loads((root / "assets/map_pack_v1" / pack / "validation.json").read_text(encoding="utf-8"))
            self.assertEqual(validation["count"], 16)
            self.assertTrue(validation["source_cells_unclipped"] and validation["output_padding"])
            for decoration in scene["decorations"]:
                self.assertIn(decoration["sprite"], manifest["sprites"])
            projection = IsoBoard(level.width, level.height)
            for y in range(level.height):
                for x in range(level.width):
                    pos = (x, y)
                    self.assertEqual(projection.pick(*projection.screen(pos)), pos)
                    self.assertIn(themed_floor(scene, pos)[0], manifest["sprites"])


if __name__ == "__main__":
    unittest.main()
