from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from game.front_end import FrontEnd
from game.levels import load_levels
from game.progress import Progress


class ProgressTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "progress.json"
        self.levels = load_levels()

    def load(self):
        return Progress(self.path, self.levels)

    def test_reload_backup_and_continue(self):
        progress = self.load()
        self.assertEqual(progress.checkpoint, 0)
        progress.complete("stage_01", 18)
        progress.complete("stage_02", 32)
        self.assertEqual(self.load().checkpoint, 2)

        self.path.write_text("{", encoding="utf-8")
        recovered = self.load()
        self.assertEqual(recovered.completed, {"stage_01"})
        self.assertEqual(recovered.checkpoint, 1)
        recovered.complete("stage_02", 31)
        self.assertEqual(self.load().checkpoint, 2)

    def test_future_version_is_preserved(self):
        future = '{"version": 4, "completed": []}'
        self.path.write_text(future, encoding="utf-8")
        progress = self.load()
        progress.complete("stage_01", 14)
        self.assertTrue(progress.read_only)
        self.assertEqual(self.path.read_text(encoding="utf-8"), future)

    def test_first_visit_survives_reload_without_unlocking_room(self):
        progress = self.load()
        progress.visit("stage_01")
        saved = self.path.read_bytes()
        progress.visit("stage_01")
        self.assertEqual(self.path.read_bytes(), saved)
        restored = self.load()
        self.assertEqual(restored.visited_rooms, {"stage_01"})
        self.assertFalse(restored.completed)
        self.assertEqual(restored.checkpoint, 0)

    def test_palace_continues_on_the_layout_where_it_was_saved(self):
        import json
        from game.blueprint_rooms import blueprint_rooms
        from game.model import Game

        levels = blueprint_rooms(self.levels)
        palace = levels[-1]
        for layout in (palace.previous_layout, palace):
            with self.subTest(revision=layout.layout_revision):
                original = Game(layout)
                self.assertTrue(original.act("up"))
                progress = Progress(self.path, levels)
                self.assertTrue(progress.suspend(original, "up"))
                if layout is palace.previous_layout:
                    payload = json.loads(self.path.read_bytes())
                    del payload["suspended"]["layout_revision"]
                    self.path.write_text(json.dumps(payload), encoding="utf-8")
                snapshot = Progress(self.path, levels).suspended
                resumed = Game(snapshot.saved_layout(palace))
                snapshot.restore(resumed)
                self.assertIs(resumed.level, layout)
                self.assertEqual(resumed.state, original.state)
                self.assertTrue(resumed.act("right"))

    def test_legacy_clear_retains_unlock_and_later_keeps_best_score(self):
        self.path.write_text('{"version": 1, "completed": ["stage_01"]}', encoding="utf-8")
        progress = self.load()
        self.assertIsNone(progress.records["stage_01"])
        self.assertIn("stage_01", progress.visited_rooms)
        self.assertEqual(progress.checkpoint, 1)
        progress.complete("stage_01", 20)
        progress.complete("stage_01", 17)
        progress.complete("stage_01", 22)
        self.assertEqual(self.load().records["stage_01"], 17)

    def test_failed_suspend_keeps_previous_snapshot_and_room(self):
        from unittest.mock import patch
        from game.model import Game

        progress = self.load()
        game = Game(self.levels[0])
        self.assertTrue(progress.suspend(game, "right"))
        self.assertTrue(game.act("right"))
        with patch("game.progress.atomic_write", side_effect=OSError):
            self.assertFalse(progress.suspend(game, "down"))
        self.assertEqual(game.state.moves, 1)
        self.assertEqual(progress.suspended.state.moves, 0)
        self.assertEqual(self.load().suspended.state.moves, 0)

    def test_midroom_save_roundtrip_and_replay_isolation(self):
        from game.blueprint_rooms import blueprint_rooms
        from game.model import Echo, Game, Recording, WiringDraft

        levels = blueprint_rooms(self.levels)
        progress = Progress(self.path, levels)
        game = Game(levels[0])
        self.assertTrue(game.act("right"))
        game.wiring_draft = WiringDraft((), ((5, 3), (4, 3)))
        self.assertTrue(progress.suspend(game, "up"))
        loaded = Progress(self.path, levels)
        self.assertEqual(loaded.checkpoint, 0)
        menu = FrontEnd()
        self.addCleanup(menu.close)
        menu.progress, menu.levels = loaded, levels
        menu.activate("title")
        self.assertEqual([b.action for b in menu.buttons], ["continue", "story", "quit", "settings"])
        resumed = Game(levels[0])
        loaded.suspended.restore(resumed)
        self.assertEqual((resumed.state, resumed.visited_cells, resumed.wiring_draft),
                         (game.state, game.visited_cells, game.wiring_draft))
        self.assertEqual(loaded.suspended.facing, "up")
        loaded.complete(game.level.id, 24, replay=True)
        self.assertIsNotNone(Progress(self.path, levels).suspended)
        loaded.complete(game.level.id, 24)
        self.assertIsNone(Progress(self.path, levels).suspended)

        game = Game(levels[-1])
        station = next(iter(game.level.replay_workers))
        game.state.recording = Recording(station, ("down",))
        game.state.echo = Echo(station, station, ("left",), True)
        game.state.worker_recording_starts[station] = station
        game.state.carrying = "part"
        self.assertTrue(loaded.suspend(game, "left"))
        self.assertEqual(Progress(self.path, levels).suspended.state, game.state)

    def test_suspended_room_keeps_wiring_undo_and_bench_parts(self):
        from game.blueprint_rooms import blueprint_rooms
        from game.levels import Wire
        from game.model import Game
        from tests.test_blueprint import STORAGE, OSSUARY_EXIT

        levels = blueprint_rooms(self.levels)
        progress = Progress(self.path, levels)
        game = Game(levels[1])
        self.assertTrue(game.apply_wiring((Wire(STORAGE),)))
        self.assertTrue(game.apply_wiring((Wire(OSSUARY_EXIT),)))
        bench = next(iter(game.level.benches))
        game.state.bench_bones[bench] = 2
        game.state.fitted_parts[bench] = {0, 3, 7}
        self.assertTrue(progress.suspend(game, "left"))
        resumed = Game(levels[1])
        Progress(self.path, levels).suspended.restore(resumed)
        self.assertEqual(game.state, resumed.state)
        self.assertTrue(resumed.undo_wiring())
        self.assertEqual(resumed.state.wires, (Wire(STORAGE),))
        self.assertEqual(resumed.state.fitted_parts[bench], {0, 3, 7})

    def test_title_exposes_only_cleared_rooms(self):
        menu = FrontEnd()
        self.addCleanup(menu.close)
        menu.levels = self.levels
        menu.progress = self.load()
        menu.activate("title")
        self.assertEqual([button.action for button in menu.buttons], ["story", "quit", "settings"])
        menu.progress.complete("stage_01", 14)
        self.assertEqual(menu.buttons[0].action, "continue")
        menu.activate("rooms")
        self.assertEqual([button.action for button in menu.buttons], ["room:0", "title"])
        self.assertEqual(menu.activate("room:0"), "room:0")
        self.assertEqual(menu.screen, "playing")
