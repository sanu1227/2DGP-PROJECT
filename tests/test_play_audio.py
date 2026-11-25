import unittest
from dataclasses import replace

from game.blueprint_rooms import blueprint_rooms
from game.levels import Wire, load_levels
from game.model import Game
from game.play_audio import PlayAudio
from tests.test_blueprint import PUSH_TO_PLATE, WORKSHOP_EXIT


class Recorder:
    def __init__(self):
        self.played = []

    def play(self, name, **settings):
        self.played.append(name)

    def pause(self):
        pass

    def resume(self):
        pass

    def stop(self):
        pass


class PlayAudioTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(blueprint_rooms(load_levels())[0])
        self.world = Recorder()
        self.audio = PlayAudio(self.world, Recorder(), Recorder())

    def changed(self, previous, now):
        self.audio.changed(self.game, previous, now, contact=lambda _: now + .12,
                           optical_delay=0, stride=.18)

    def tick(self, now):
        self.audio.tick(now, self.game.state.player, lambda pos: pos)

    def test_blocked_circuit_waits_for_weight_and_clear_path(self):
        wire = Wire(WORKSHOP_EXIT)
        game = self.game = Game(replace(self.game.level, wire_limit=wire.length))
        previous = game.state
        self.assertTrue(game.apply_wiring((wire,)))
        self.changed(previous, 1)
        self.tick(1.18)
        self.assertEqual(self.world.played, ["wire_break"])

        for action in PUSH_TO_PLATE[game.level.id][:-1]:
            self.assertTrue(game.act(action), game.message)
        previous = game.state
        self.assertTrue(game.act("right"), game.message)
        self.changed(previous, 2)
        self.tick(2.10)
        self.assertEqual(self.world.played, ["wire_break"])
        self.tick(2.14)
        self.assertEqual(self.world.played, ["wire_break", "plate_down"])
        self.tick(2.22)
        self.assertEqual(self.world.played, ["wire_break", "plate_down", "wire_live", "gate_open"])
        self.changed(game.state, 3)
        self.tick(3.1)
        self.assertEqual(len(self.world.played), 4)

    def test_pause_does_not_flush_pending_and_reset_cancels_it(self):
        self.audio.cue("wire_break", 1.1)
        self.audio.pause()
        self.tick(1.12)
        self.assertEqual(self.world.played, [])
        self.audio.resume()
        self.tick(1.12)
        self.assertEqual(self.world.played, ["wire_break"])
        self.audio.cue("gate_close", 1.2)
        self.audio.reset()
        self.tick(1.2)
        self.assertEqual(self.world.played, ["wire_break"])


if __name__ == "__main__":
    unittest.main()
