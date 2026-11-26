"""Scenery remains deterministic and cannot leak atlas tint into game objects."""

from ctypes import POINTER, c_ubyte, cast
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

from game.device_outline import GLOW_RADIUS, glow_pixels
from game.scenery import texture_tint


class SceneryTests(unittest.TestCase):
    def test_device_glow_follows_the_silhouette_and_falls_off_outward(self):
        alpha = bytes((0, 0, 0, 0, 255, 0, 0, 255, 255))
        pixels = glow_pixels(alpha, 3, (0, 0, 3, 3), 3, 3)
        stride = 3 + 2 * GLOW_RADIUS

        def glow_at(x, y):
            return pixels[4 * ((y + GLOW_RADIUS) * stride + x + GLOW_RADIUS) + 3]

        self.assertEqual(glow_at(1, 1), 0)
        self.assertGreater(glow_at(1, 0), glow_at(2, 0))
        self.assertGreater(glow_at(1, 0), glow_at(1, -5))
        self.assertGreater(glow_at(1, -17), 0)
        self.assertGreater(glow_at(1, -5), glow_at(1, 1 - GLOW_RADIUS))
        self.assertEqual(glow_at(1, 1 - GLOW_RADIUS), 0)

    def test_shared_atlas_tint_is_restored_after_draw_and_failure(self):
        fake = ModuleType("pico2d.pico2d")
        package = ModuleType("pico2d")
        package.pico2d = fake
        texture = object()
        original = (219, 201, 187)
        color = list(original)
        observed = []

        def get_color(actual, red, green, blue):
            self.assertIs(actual, texture)
            for pointer, value in zip((red, green, blue), color):
                cast(pointer, POINTER(c_ubyte)).contents.value = value
            return 0

        def set_color(actual, red, green, blue):
            self.assertIs(actual, texture)
            color[:] = (red, green, blue)
            return 0

        fake.SDL_GetTextureColorMod = get_color
        fake.SDL_SetTextureColorMod = set_color
        with patch.dict(sys.modules, {"pico2d": package, "pico2d.pico2d": fake}):
            for fail in (False, True):
                with self.subTest(draw_fails=fail):
                    def draw():
                        observed.append(tuple(color))
                        if fail:
                            raise ValueError("draw failed")

                    if fail:
                        with self.assertRaisesRegex(ValueError, "draw failed"):
                            with texture_tint(texture, (170, 160, 150)):
                                draw()
                    else:
                        with texture_tint(texture, (170, 160, 150)):
                            draw()
                    self.assertEqual(tuple(color), original)
                    self.assertEqual(observed[-1], (170, 160, 150))


if __name__ == "__main__":
    unittest.main()
