"""벽과 소품 주위에서만 움직이는 방별 환경 효과."""

from math import cos, pi, sin

import pico2d.pico2d as p

from game.play_effects import alpha_blend

LIGHT_PROPS = frozenset({"lantern", "candle_sconce", "candles", "brazier", "crystal_sconce"})
BANNER_PROPS = frozenset({"treasure_banner", "crypt_banner", "archive_banner"})
SCENERY_PROPS = LIGHT_PROPS | {
    "sarcophagus", "books", "tool_rack", "crest", "air_vent", "wall_pipes", "elbow_pipe", "treasure",
}


class RoomAtmosphere:
    def __init__(self, level, now, art):
        self.stage = level.id
        self.began = now
        self.art = art

    def banner(self, now, cell, gust=0, *, focus=0.):
        x, y = cell
        return (.085 + .13 * focus) * sin((now - self.began) * 2.1 + x * .76 + y * .48) + .23 * gust

    def draw(self, kind, x, y, size, now, cell, *, gust=0, focus=0.):
        if kind not in SCENERY_PROPS:
            return
        age = max(0, now - self.began)
        phase = (cell[0] * .89 + cell[1] * 1.37) % (2 * pi)
        moment = (age + phase) % 4.6
        rare = moment / 1.55
        with alpha_blend():
            if kind in LIGHT_PROPS:
                self.light(kind, x, y, size, age, phase, rare, gust)
            elif kind == "sarcophagus" and self.stage == "stage_02":
                for i in range(3):
                    dx = (sin(age * .64 + i) * .26 + i * .13) * size
                    p.draw_circle(x + dx, y - size * .12, 4 + i, 168, 177, 198, 42, filled=True)
            elif kind == "books" and self.stage == "stage_03" and rare < .56:
                lift = sin(pi * rare / .56)
                p.draw_line(x - size * .16, y, x + size * .11,
                            y + size * .19 * lift, 211, 191, 149, round(155 * lift))
            elif kind == "tool_rack":
                pivot_x = x + size * .21
                pivot_y = y + size * .032
                swing = (.28 + .33 * focus) * sin(age * 2.8 + phase)
                tip_x = pivot_x + size * .30 * sin(swing)
                tip_y = pivot_y - size * .30 * cos(swing)
                p.draw_line(pivot_x + 1, pivot_y, tip_x + 1, tip_y, 36, 30, 30, 234)
                p.draw_line(pivot_x, pivot_y, tip_x, tip_y, 189, 177, 143, 229)
                p.draw_circle(tip_x, tip_y, max(2, round(size * .043)), 200, 188, 155, 225)
            elif kind == "crest" and self.stage == "stage_04":
                for side in (-1, 1):
                    base_x = x + side * size * .16
                    for link in range(5):
                        t = (link + 1) / 5
                        sway = sin(age * 2.25 + phase + side * .6) * t * size * (.07 + .045 * focus)
                        p.draw_circle(base_x + sway, y - size * (.16 + t * .25),
                                      max(2, round(size * .034)), 120, 121, 126, 179)
            elif self.stage == "stage_04" and kind == "air_vent" and rare < 1:
                self.drip(x + size * .14, y - size * .25, size, rare)
            elif self.stage == "stage_05" and kind in ("wall_pipes", "elbow_pipe"):
                flow = (age * .8 + phase) % 1
                px = x + (flow - .5) * size * .52
                p.draw_line(px - 4, y - size * .26, px + 3, y - size * .27, 125, 155, 163,
                            round(85 * sin(pi * flow)))
                if rare < 1:
                    self.drip(x + size * .14, y - size * .26, size, rare)
                if kind == "wall_pipes":
                    drop = (age * .83 + phase) % 1
                    self.drip(x + size * .24, y - size * .61, size, drop)
            elif self.stage == "stage_06" and kind == "air_vent":
                radius = size * .16
                for i in range(3):
                    angle = age * 4 + i * 2 * pi / 3
                    p.draw_line(x, y, x + cos(angle) * radius, y + sin(angle) * radius,
                                172, 189, 187, 181)
                    p.draw_line(x, y, x + cos(angle + .28) * radius, y + sin(angle + .28) * radius,
                                135, 155, 153, 125)
            elif self.stage == "stage_06" and kind == "elbow_pipe" and rare < 1:
                self.steam(x + size * .12, y, size, rare)
            elif self.stage == "stage_07" and kind == "treasure" and rare < .55:
                progress = rare / .55
                light_x = x + (progress - .5) * size * .48
                alpha = round(182 * sin(pi * progress))
                p.draw_line(light_x - 3, y + 2, light_x + 3, y + 2, 251, 213, 142, alpha)
                p.draw_line(light_x, y - 1, light_x, y + 5, 251, 213, 142, alpha)

    def throne_shadow(self, x, y, size, now):
        if self.stage != "stage_08":
            return
        drift = sin((now - self.began) * 1.2)
        with alpha_blend():
            for i in range(3):
                p.draw_circle(x + size * (.09 * drift + .083 * (i - 1)), y + size * .22,
                              max(3, round(size * (.17 + .05 * i))), 24, 13, 18, 27, filled=True)

    def light(self, kind, x, y, size, age, phase, rare, gust):
        flicker = .72 + .18 * sin(age * 7 + phase) + .1 * sin(age * 11 + phase * 2)
        if kind == "crystal_sconce":
            p.draw_circle(x, y, max(2, round(size * .095)), 139, 198, 236,
                          round(63 * flicker), filled=True)
            if self.stage == "stage_03":
                for i in range(3):
                    rise = (age * .58 + phase + i / 3) % 1
                    px = x + size * .21 * sin(rise * 3.6 + i * 2)
                    py = y + size * (.08 + rise * .47)
                    p.draw_circle(px, py, max(1, round(size * .035)), 169, 218, 251,
                                  round(193 * sin(pi * rise)), filled=True)
            return
        if self.stage == "stage_02" and kind in ("candle_sconce", "candles") and rare < .65:
            flicker *= .55 + .45 * cos(pi * rare / .65) ** 2
        length = max(5, round(size * .20))
        lean = sin(age * 6 + phase) * length * .46
        p.draw_circle(x + lean * .5 + length * .42 * gust, y + length * .35, max(2, round(length * .5)),
                      237, 115, 55, round(82 * flicker), filled=True)
        frame = int(age * 9 + phase * 1.4) % 8
        flame_size = size * (.58 if kind == "brazier" else .44)
        self.art.flame(frame, x + lean * .12 + length * .43 * gust, y + flame_size * .28, flame_size,
                       flame_size * (.91 + .13 * flicker - .24 * abs(gust)))
        if self.stage == "stage_01":
            for i in range(4):
                t = (age * .31 + phase + i * .31) % 1
                px = x + sin(t * 4 + i * 2) * size * .44
                p.draw_circle(px, y - t * size * .70, 1 + (i % 2), 228, 188, 136,
                              round(145 * sin(pi * t)), filled=True)
        if kind == "brazier" and rare < 1:
            for i in range(3):
                t = rare - i * .16
                if 0 < t < .68:
                    px = x + sin(t * 8 + i) * size * .18
                    py = y + size * (.13 + t * .56)
                    p.draw_circle(px, py, 1 + (i % 2), 249, 149, 67,
                                  round(190 * sin(pi * t / .68)), filled=True)

    @staticmethod
    def drip(x, y, size, progress):
        if progress < .54:
            travel = (progress / .54) ** 2
            py = y + (1 - travel) * size * .5
            p.draw_line(x, py, x, py + 5, 153, 204, 211, 212)
        else:
            spread = (progress - .54) / .46
            opacity = round(158 * (1 - spread))
            width = 1 + spread * max(6, size * .28)
            p.draw_line(x - width, y, x + width, y, 148, 182, 187, opacity)
            p.draw_line(x - width * .7, y + 2, x + width * .7, y + 2, 148, 182, 187, opacity)

    @staticmethod
    def steam(x, y, size, progress):
        for i in range(4):
            offset = progress - .13 * i
            if 0 < offset < .64:
                px = x + size * (.34 * offset + .05 * i)
                py = y + size * (.85 * offset)
                p.draw_circle(px, py, max(3, round(size * (.09 + offset * .23))), 197, 210, 211,
                              round(108 * sin(pi * offset / .64)), filled=True)
