"""본편 장식의 배치와 장치 주변 여유를 검사한다."""

import unittest
from math import dist

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.model import Game
from game.themes import scene_for
from game.topdown import ROOM_SPRITES, WORKSHOP_SPRITES, TopDownArt, device_entries, room_props


class WallConnectionTests(unittest.TestCase):
    def test_scenery_fits_every_top_down_layout(self):
        art = TopDownArt()
        base = load_levels()
        campaign = blueprint_rooms(base)
        previous = [level.previous_layout for level in campaign if level.previous_layout is not None]
        for level in [*base, *campaign, *previous]:
            with self.subTest(room=level.id, campaign=bool(level.paint_plates), revision=level.layout_revision):
                scene = scene_for(level)
                self.assertIsNotNone(scene)
                sprites = WORKSHOP_SPRITES if level.id == "stage_01" else ROOM_SPRITES
                for sprite, _, _ in room_props(scene)[0]:
                    self.assertIn(sprites.get(sprite, sprite), art.sprites)

    def test_campaign_decor_keeps_space_around_devices(self):
        for level in blueprint_rooms(load_levels()):
            with self.subTest(room=level.id):
                game = Game(level)
                entries = device_entries(game, dict.fromkeys(level.gates, "closed"), set(), False)
                protected = entries.keys() | level.initial_items.keys() | level.rubble
                scene = scene_for(level)
                self.assertTrue(scene.get("floor_decorations"))
                for entry in scene["floor_decorations"]:
                    self.assertNotIn(tuple(entry["cell"]), protected | {level.start})
                for sprite, position, _ in room_props(scene)[0]:
                    self.assertGreaterEqual(min(dist(position, cell) for cell in protected), 1.,
                                            (sprite, position))


if __name__ == "__main__":
    unittest.main()
