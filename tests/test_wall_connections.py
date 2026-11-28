"""본편 벽면 장식이 현재 지도에 맞는지 검사한다."""

import unittest

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.themes import scene_for
from game.topdown import ROOM_SPRITES, WORKSHOP_SPRITES, TopDownArt, room_props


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

if __name__ == "__main__":
    unittest.main()
