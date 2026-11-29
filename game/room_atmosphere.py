"""벽과 소품 주위에서만 움직이는 방별 환경 효과."""

from ctypes import c_int
from math import cos, pi, sin

import pico2d.pico2d as p

from game.play_effects import alpha_blend
from game.scenery_motion import HANGING_LIGHTS
from game.topdown_terrain import radial_layer

MOUNTED_FLAMES = {
    "forge_oil_burner": (0., -.03, .36),
    "palace_horn_torch": (0., .13, .48),
    "forge_ash_crucible": (0., .07, .34),
    "crypt_alabaster_lamp": (0., -.02, .35),
    "prison_guard_lamp": (0., -.08, .31),
    "treasury_pearl_lamp": (0., .03, .32),
    "palace_obsidian_lamp": (0., .07, .44),
}
LIGHT_PROPS = MOUNTED_FLAMES.keys() | {"lantern", "candle_sconce", "candles", "brazier", "crystal_sconce"}
BANNER_PROPS = {
    "treasure_banner": 1., "crypt_banner": 1., "archive_banner": 1.,
    "forge_leather_apron": .47, "palace_silk_swag": .38,
}
GLASS_GLOWS = {
    "forge_amber_signal": (*HANGING_LIGHTS["forge_amber_signal"], .15, (249, 178, 84)),
    "archive_star_prism": (*HANGING_LIGHTS["archive_star_prism"], .14, (196, 176, 246)),
    "relay_glass_coil": (0., .00, .16, (155, 215, 230)),
}
REFLECTIVE_PROPS = {
    "forge_hammer_crate": (-.11, .14, .49, (222, 207, 170)),
    "treasury_regalia": (-.16, .17, .40, (221, 227, 212)),
    "palace_dragon_bust": (.08, -.15, .46, (235, 144, 92)),
    "forge_bellows": (0., .17, .48, (218, 178, 129)),
    "crypt_effigy": (0., .11, .56, (193, 190, 177)),
    "relay_insulators": (0., .13, .67, (207, 225, 235)),
    "treasury_balance": (0., .12, .62, (239, 191, 104)),
    "treasury_crown_display": (0., .06, .58, (248, 205, 118)),
    "palace_regal_plaque": (0., .09, .57, (225, 163, 94)),
    "treasury_silver_helm": (.03, .10, .66, (228, 235, 240)),
}
PAPER_PROPS = {
    "archive_scroll_case": (.01, -.17, .54),
    "prison_notice_board": (.05, -.20, .44),
    "archive_document_basket": (-.01, -.02, .74),
}
VAPOR_PROPS = {
    "crypt_censer": (-.12, -.19, .54, (175, 164, 180)),
    "relay_heat_sink": (0., .27, .43, (181, 209, 214)),
}
SCENERY_PROPS = LIGHT_PROPS | GLASS_GLOWS.keys() | REFLECTIVE_PROPS.keys() | PAPER_PROPS.keys() | VAPOR_PROPS.keys() | {
    "anvil", "sarcophagus", "books", "tool_rack", "crest", "air_vent", "wall_pipes", "elbow_pipe", "treasure",
    "water_barrel", "crypt_urn", "archive_lectern", "sewer_filter", "relay_flywheel",
    "archive_armillary", "sewer_frog_spout", "sewer_reservoir",
    "crypt_mourning_wreath", "sewer_stone_runnel", "sewer_boot_scraper", "relay_oil_tray",
    "crypt_bone_reliquary", "archive_seal_collection", "prison_speaking_grille",
}
RIPPLE_LOOP = tuple((cos(i * pi / 6), sin(i * pi / 6)) for i in range(13))
_PAGE_TRIANGLES = (c_int * 6)(0, 1, 2, 0, 2, 3)


class RoomAtmosphere:
    def __init__(self, level, now, art):
        self.stage = level.id
        self.began = now
        self.art = art

    def banner(self, now, cell, gust=0, *, focus=0.):
        x, y = cell
        phase = (now - self.began) * 3.0 + x * .76 + y * .48
        return phase, .27 + .29 * focus + .16 * abs(gust)

    def draw(self, kind, x, y, size, now, cell, *, gust=0, focus=0.):
        if kind not in SCENERY_PROPS:
            return
        age = max(0, now - self.began)
        phase = (cell[0] * .89 + cell[1] * 1.37) % (2 * pi)
        moment = (age + phase) % 4.6
        rare = moment / 1.55
        with alpha_blend():
            if kind in MOUNTED_FLAMES:
                dx, dy, flame = MOUNTED_FLAMES[kind]
                hot_x, hot_y = x + dx * size, y + dy * size
                self.light("lantern", hot_x, hot_y, size * flame / .44, age, phase, rare, gust, focus)
                self.embers(hot_x, hot_y, size * flame, age, phase, gust, focus)
            elif kind in LIGHT_PROPS:
                self.light(kind, x, y, size, age, phase, rare, gust, focus)
            elif kind in GLASS_GLOWS:
                self.glass_light(kind, x, y, size, age, phase, focus)
            elif kind in PAPER_PROPS:
                dx, dy, width = PAPER_PROPS[kind]
                self.turn_pages(x + dx * size, y + dy * size, size * width, age, phase, focus)
            elif kind in VAPOR_PROPS:
                dx, dy, width, color = VAPOR_PROPS[kind]
                self.steam(x + dx * size, y + dy * size, size * width, (age * .69 + phase) % 1,
                           color=color, focus=focus)
            elif kind == "archive_armillary":
                angle = age * 2.6 + phase
                wave = .5 + .5 * sin(angle)
                self.glint(x + size * (.17 * cos(angle) - .05), y + size * (.11 * sin(angle) - .15),
                           size * (.028 + .048 * wave), (174, 221, 246), round(205 * wave))
            elif kind == "sewer_frog_spout":
                self.pipe_water(x, y - size * .07, size * .52, age, phase, focus)
            elif kind == "sewer_stone_runnel":
                for i in range(3):
                    t = (age * 1.27 + phase + i / 3) % 1
                    self.falling_drop(x + size * (.06 * (i - 1)), y - size * .08,
                                      size * .21, t, (141, 204, 208), focus)
                self.barrel_ripple(x, y - size * .28, size * .58, (age * 1.27 + phase) % 1, focus)
            elif kind == "sewer_boot_scraper":
                t = (age * .75 + phase) % 1
                for i in range(4):
                    self.falling_drop(x + size * (.14 * i - .21), y + size * .01,
                                      size * .16, (t + i * .21) % 1, (141, 204, 208), focus)
                self.barrel_ripple(x, y - size * .15, size * .65, t, focus, opacity=.68)
            elif kind == "relay_oil_tray":
                progress = (age * .77 + phase) % 1
                self.barrel_ripple(x, y, size * .69, progress, focus, opacity=.58, color=(188, 149, 91))
                self.falling_drop(x, y + size * .28, size * .27, (progress + .79) % 1, (206, 158, 86), focus)
            elif kind == "crypt_mourning_wreath":
                for i in range(3):
                    t = (age * .43 + phase + i / 3) % 1
                    px = x + size * (.15 * (i - 1) + .10 * sin(t * 5 + i))
                    py = y + size * (.02 - .48 * t)
                    p.draw_line(px, py, px + size * .037, py - size * .022, 201, 178, 121,
                                round((137 + 74 * focus) * sin(pi * t)))
            elif kind == "crypt_bone_reliquary":
                self.reliquary_reflection(x, y, size, (age * .59 + phase) % 1, focus)
            elif kind == "archive_seal_collection":
                for i, (dx, dy) in enumerate(((-.20, .20), (.17, .20), (-.20, -.16), (.17, -.16))):
                    t = (age * .68 + phase - i / 4) % 1
                    shine = sin(pi * t) ** 6
                    self.glint(x + dx * size, y + dy * size, size * (.09 + .05 * focus) * shine,
                               (247, 178, 113), round((172 + 66 * focus) * shine))
            elif kind == "prison_speaking_grille":
                self.grille_draft(x, y, size, age, phase, focus)
            elif kind == "sewer_reservoir":
                for i in range(3):
                    t = (age * .72 + phase + i / 3) % 1
                    px = x + size * .26
                    py = y + size * (.24 * t - .13)
                    p.draw_circle(px, py, max(1, round(size * .022)), 143, 205, 203,
                                  round((156 + 60 * focus) * sin(pi * t)), filled=True)
            elif kind in REFLECTIVE_PROPS:
                dx, dy, sweep, color = REFLECTIVE_PROPS[kind]
                self.metal_sweep(x + dx * size, y + dy * size, size * sweep, (age * .78 + phase) % 1,
                                 color, focus)
                if kind == "forge_hammer_crate":
                    self.drifting_dust(x, y + size * .08, size, age, phase, (218, 183, 131), focus)
                elif kind == "treasury_regalia":
                    self.silk_sheen(x, y, size, (age * .67 + phase) % 1, focus)
                elif kind == "palace_dragon_bust":
                    self.drifting_dust(x + size * .06, y - size * .19, size * .65, age, phase,
                                       (231, 118, 66), focus)
            elif kind == "anvil":
                self.metal_sweep(x, y + size * .23, size, (age * .82 + phase) % 1,
                                 (233, 215, 162), focus)
            elif kind == "sarcophagus" and self.stage == "stage_02":
                self.steam(x, y + size * .05, size * (.90 + .38 * focus), (age * .51 + phase) % 1,
                           color=(181, 190, 213), focus=focus)
            elif kind == "crypt_urn":
                self.steam(x, y + size * .22, size * (.55 + .24 * focus), (age * .54 + phase) % 1,
                           color=(167, 176, 216), focus=focus)
            elif kind == "books" and self.stage == "stage_03":
                self.turn_pages(x, y, size, age, phase, focus)
            elif kind == "archive_lectern":
                self.turn_pages(x + size * .14, y + size * .02, size * .84, age, phase, focus)
            elif kind == "water_barrel":
                t = (age * .79 + phase) % 1
                self.barrel_ripple(x, y + size * .22, size, t, focus)
                if focus:
                    self.barrel_ripple(x, y + size * .22, size, (t + .49) % 1, focus * .58, opacity=focus)
            elif kind == "sewer_filter":
                self.water_through_grate(x, y, size, age, phase, focus)
            elif kind == "relay_flywheel":
                angle = age * 1.85 + phase
                wave = (.5 + .5 * sin(angle + .8)) * (.46 + .54 * focus)
                self.glint(x + size * .23 * cos(angle), y + size * (.17 * sin(angle) - .09),
                           size * (.04 + .057 * wave), (225, 197, 132), round(231 * wave))
            elif kind == "tool_rack":
                self.swing_tools(x, y, size, age, phase, focus)
            elif kind == "crest" and self.stage == "stage_04":
                self.swing_chains(x, y, size, age, phase, focus)
            elif kind == "crest" and self.stage == "stage_08":
                self.metal_sweep(x, y + size * .15, size, (age * .68 + phase) % 1,
                                 (255, 159, 99), focus)
            elif self.stage == "stage_04" and kind == "air_vent":
                self.pipe_water(x + size * .14, y - size * .14, size * .69, age, phase, focus)
            elif self.stage == "stage_05" and kind in ("wall_pipes", "elbow_pipe"):
                flow = (age * .8 + phase) % 1
                px = x + (flow - .5) * size * .52
                p.draw_line(px - 4, y - size * .26, px + 3, y - size * .27, 125, 155, 163,
                            round(85 * sin(pi * flow)))
                if rare < 1:
                    self.drip(x + size * .14, y - size * .26, size, rare)
                if kind == "wall_pipes":
                    for side in (-1, 1):
                        self.pipe_water(x + size * .21 * side, y, size, age, phase + side * .16, focus)
            elif self.stage == "stage_06" and kind == "air_vent":
                radius = size * (.23 + .03 * focus)
                for i in range(3):
                    angle = age * 5.8 + phase + i * 2 * pi / 3
                    for blade in range(5):
                        tip = angle + blade * .095
                        p.draw_line(x, y, x + cos(tip) * radius, y + sin(tip) * radius,
                                    212, 213, 188, round(194 + 49 * focus - blade * 18))
            elif self.stage == "stage_06" and kind == "elbow_pipe":
                self.steam(x + size * .12, y, size, (age * .62 + phase) % 1, focus=focus)
            elif self.stage == "stage_07" and kind == "treasure":
                for i in range(3):
                    t = (age * .70 + i / 3 + phase) % 1
                    light = sin(pi * t)
                    px = x + size * (.7 * t - .35)
                    py = y + size * (.24 - .17 * i)
                    self.glint(px, py, size * (.12 + .10 * focus) * light,
                               (252, 211, 116), round(229 * light))
                    if focus:
                        p.draw_line(px - size * .16, py - size * .035, px, py,
                                    244, 186, 89, round(162 * focus * light))

    @staticmethod
    def embers(x, y, size, age, phase, gust, focus):
        for i in range(4):
            t = (age * .95 + phase + i / 4) % 1
            px = x + size * (sin(t * 4 + i * 2) * t * .28 + gust * t * .37)
            py = y + size * (.28 + t * (.76 + .32 * focus))
            glow = sin(pi * t)
            radius = max(1, round(size * (.035 + (.035 + .025 * focus) * glow)))
            p.draw_circle(px, py, radius, 255, 169, 77, round(230 * glow), filled=True)

    def glass_light(self, kind, x, y, size, age, phase, focus):
        dx, dy, radius, color = GLASS_GLOWS[kind]
        pulse = .68 + .24 * sin(age * 5.2 + phase) + .08 * sin(age * 9.1 + phase)
        extent = size * radius * (.84 + .23 * pulse)
        radial_layer(x + dx * size, y + dy * size, extent, extent * .88,
                     color, round((125 + 70 * focus) * pulse))
        if kind == "relay_glass_coil":
            for i in range(2):
                t = (age * .80 + phase + i / 2) % 1
                px = x + size * (.45 * t - .225)
                py = y + size * (-.058 + .069 * sin(t * 7 * pi))
                self.glint(px, py, size * (.037 + .032 * focus), (172, 231, 237), round(210 * sin(pi * t)))

    @staticmethod
    def falling_drop(x, y, distance, progress, color, focus):
        py = y - distance * progress ** 2
        trail = distance * (.15 + .39 * progress + .16 * focus)
        p.draw_line(x, py, x, min(y, py + trail), *color, round(232 * sin(pi * progress)))

    @staticmethod
    def reliquary_reflection(x, y, size, progress, focus):
        x = x + size * (.56 * progress - .28)
        shine = sin(pi * progress)
        for i in range(3):
            px = x + i * size * .017
            p.draw_line(px - size * .035, y - size * .079, px + size * .040, y + size * .103,
                        188, 218, 225, round((60 + 44 * focus) * shine * (1 - i * .21)))

    @staticmethod
    def grille_draft(x, y, size, age, phase, focus):
        for i in range(4):
            t = (age * .69 + phase + i / 4) % 1
            px = x + size * (.12 * (i - 1.5) + .10 * t)
            py = y - size * (.04 + t * .42)
            reach = size * (.09 + .08 * focus) * t
            p.draw_line(px, py, px - reach * .57, py + reach, 153, 180, 191,
                        round((148 + 64 * focus) * sin(pi * t)))

    def metal_sweep(self, x, y, size, progress, color, focus):
        light = sin(pi * progress)
        px = x + size * (.68 * progress - .34)
        radius = size * (.09 + .10 * focus) * light
        self.glint(px, y, radius, color, round((162 + 82 * focus) * light))
        p.draw_line(px - radius * 1.5, y - size * .045, px + radius * .8, y,
                    *color, round((92 + 92 * focus) * light))

    @staticmethod
    def drifting_dust(x, y, size, age, phase, color, focus):
        for i in range(4):
            t = (age * .68 + phase + i / 4) % 1
            px = x + size * (.32 * sin(t * 4 + i) + t * .18)
            py = y + size * (.06 + t * (.36 + .17 * focus))
            radius = max(1, round(size * (.014 + .013 * focus)))
            p.draw_circle(px, py, radius, *color, round((108 + 74 * focus) * sin(pi * t)), filled=True)

    @staticmethod
    def silk_sheen(x, y, size, progress, focus):
        px = x + size * (.08 + .23 * progress)
        py = y - size * (.06 + .12 * progress)
        fade = sin(pi * progress)
        for offset in (0., .05):
            p.draw_line(px - size * .053, py + size * offset, px + size * .072, py + size * (offset - .025),
                        220, 186, 123, round((107 + 101 * focus) * fade))

    @staticmethod
    def water_through_grate(x, y, size, age, phase, focus):
        for i, column in enumerate((-.30, -.20, -.10, .01, .11, .21, .31)):
            t = (age * 1.16 + phase + i * .16) % 1
            px = x + size * (column + .032 * (t - .5))
            py = y + size * (.12 - t * .09)
            length = size * (.018 + .015 * focus)
            p.draw_line(px - length, py, px + length, py - size * .012,
                        131, 205, 211, round((142 + 94 * focus) * sin(pi * t)))

    @staticmethod
    def turn_pages(x, y, size, age, phase, focus):
        for page in range(2):
            lift = sin(pi * ((age * .92 + phase + page * .20) % 1)) ** 3
            spine_x, spine_y = x - size * .16, y + size * (.14 + page * .052)
            edge_x = spine_x + size * (.37 - .23 * lift)
            edge_y = spine_y + size * (.23 + .29 * focus) * lift
            corners = ((spine_x, spine_y), (edge_x, edge_y),
                       (edge_x - size * .07, edge_y - size * .12), (spine_x - size * .07, spine_y - size * .12))
            color = p.SDL_Color(226, 209, 167, round((173 + 69 * focus) * lift))
            mesh = (p.SDL_Vertex * 4)(*(
                p.SDL_Vertex(p.SDL_FPoint(px, p.canvas_height - py), color, p.SDL_FPoint())
                for px, py in corners
            ))
            p.SDL_RenderGeometry(p.renderer, None, mesh, 4, _PAGE_TRIANGLES, 6)

    @staticmethod
    def swing_tools(x, y, size, age, phase, focus):
        for i, offset in enumerate((-.19, .24)):
            anchor_x, anchor_y = x + size * offset, y + size * .12
            swing = (.53 + .34 * focus) * sin(age * 3.2 + phase + i * 1.5)
            length = size * (.42 + .09 * i)
            tip_x, tip_y = anchor_x + length * sin(swing), anchor_y - length * cos(swing)
            p.draw_line(anchor_x + 2, anchor_y, tip_x + 2, tip_y - 2, 37, 26, 24, 245)
            p.draw_line(anchor_x, anchor_y, tip_x, tip_y, 218, 199, 153, 246)
            crown = max(3, round(size * .059))
            p.draw_circle(tip_x + 2, tip_y - 1, crown, 42, 30, 26, 215, filled=True)
            p.draw_circle(tip_x, tip_y, crown, 221, 207, 167, 241)

    @staticmethod
    def swing_chains(x, y, size, age, phase, focus):
        for side in (-1, 1):
            anchor_x, anchor_y = x + side * size * .24, y - size * .14
            sway = (.24 + .18 * focus) * sin(age * 2.7 + phase + side * .85)
            link_radius = max(2, round(size * .039))
            for link in range(8):
                t = (link + 1) / 8
                px = anchor_x + t * size * sway
                py = anchor_y - size * t * .53 * cos(sway)
                p.draw_circle(px + 2, py - 2, link_radius, 35, 32, 38, 217, filled=True)
                p.draw_circle(px, py, link_radius, 169, 159, 142, 218)

    @staticmethod
    def glint(x, y, radius, color, opacity):
        p.draw_line(x - radius, y, x + radius, y, *color, opacity)
        p.draw_line(x, y - radius, x, y + radius, *color, opacity)

    @staticmethod
    def barrel_ripple(x, y, size, progress, focus, *, opacity=1., color=(147, 208, 224)):
        radius = size * (.04 + .18 * progress)
        points = (p.SDL_FPoint * len(RIPPLE_LOOP))(*(
            p.SDL_FPoint(x + dx * radius, p.canvas_height - y - dy * radius * .52)
            for dx, dy in RIPPLE_LOOP
        ))
        p.SDL_SetRenderDrawColor(p.renderer, *color, round((150 + 101 * focus) * opacity * sin(pi * progress)))
        p.SDL_RenderDrawLinesF(p.renderer, points, len(points))

    def pipe_water(self, x, y, size, age, phase, focus):
        for i in range(3):
            t = (age * 1.15 + phase + i / 3) % 1
            px = x + sin(t * 5 + phase) * size * .08
            py = y - size * (.13 + .58 * t ** 2)
            length = size * (.04 + (.13 + .16 * focus) * t)
            alpha = sin(pi * t)
            p.draw_line(px, py, px, py + length, 154, 207, 217, round(221 * alpha))
            if focus:
                edge = max(1, size * .018)
                p.draw_line(px + edge, py, px + edge, py + length * .84,
                            147, 196, 215, round(176 * alpha * focus))
        self.drip(x, y - size * .73, size * 1.25, (age * 1.15 + phase) % 1)

    def throne_shadow(self, x, y, size, now):
        if self.stage != "stage_08":
            return
        drift = sin((now - self.began) * 1.2)
        with alpha_blend():
            for i in range(3):
                p.draw_circle(x + size * (.09 * drift + .083 * (i - 1)), y + size * .22,
                              max(3, round(size * (.17 + .05 * i))), 24, 13, 18, 27, filled=True)

    def light(self, kind, x, y, size, age, phase, rare, gust, focus):
        flicker = .72 + .18 * sin(age * 7 + phase) + .1 * sin(age * 11 + phase * 2)
        if kind == "crystal_sconce":
            radius = size * (.08 + (.04 + .06 * focus) * flicker)
            p.draw_circle(x, y, max(2, round(radius)), 139, 198, 236,
                          round((63 + 56 * focus) * flicker), filled=True)
            if self.stage == "stage_03":
                for i in range(5):
                    rise = (age * .62 + phase + i / 5) % 1
                    px = x + size * (.17 + .32 * rise) * sin(rise * 5.2 + i * 2.4)
                    py = y + size * (.08 + rise * .78)
                    alpha = sin(pi * rise)
                    self.glint(px, py, size * (.04 + (.07 + .04 * focus) * alpha),
                               (168, 225, 250), round(230 * alpha))
            elif self.stage == "stage_06":
                for i in range(3):
                    angle = age * 4 + phase + i * 2 * pi / 3
                    orbit = size * (.23 + .10 * focus)
                    self.glint(x + orbit * cos(angle), y + size * .16 + orbit * .56 * sin(angle),
                               size * (.037 + .027 * focus), (144, 210, 244), round(154 + 75 * focus))
            return
        if self.stage == "stage_02" and kind in ("candle_sconce", "candles") and rare < .65:
            flicker *= .55 + .45 * cos(pi * rare / .65) ** 2
        length = max(5, round(size * .20))
        lean = sin(age * 6 + phase) * length * (.46 + .30 * focus)
        p.draw_circle(x + lean * .5 + length * .42 * gust, y + length * .35, max(2, round(length * .5)),
                      237, 115, 55, round(82 * flicker), filled=True)
        frame = int(age * 9 + phase * 1.4) % 8
        flame_size = size * ((.80 if kind == "brazier" else .44) + .08 * focus)
        self.art.flame(frame, x + lean * .12 + length * .43 * gust, y + flame_size * .28, flame_size,
                       flame_size * (.91 + .13 * flicker + .16 * focus - .24 * abs(gust)))
        if self.stage == "stage_01":
            for i in range(4):
                t = (age * .31 + phase + i * .31) % 1
                px = x + sin(t * 4 + i * 2) * size * .44
                radius = max(1 + i % 2, round(size * (.019 + .014 * focus)))
                p.draw_circle(px, y - t * size * .70, radius, 228, 188, 136,
                              round((145 + 54 * focus) * sin(pi * t)), filled=True)
        brazier = kind == "brazier"
        if brazier or (kind in ("candle_sconce", "candles") and focus):
            count = 5 if brazier else 3
            strength = 1. if brazier else .82 * focus
            for i in range(count):
                t = (age * .57 + phase + i / 5) % 1
                px = x + sin(t * 7 + i * 2) * size * (.10 + t * .29)
                rise = .85 if brazier else .50
                py = y + size * (.14 + t * (rise + .26 * focus))
                opacity = round(230 * strength * sin(pi * t))
                p.draw_circle(px, py, max(2, round(size * (.015 + .008 * (i % 2)))),
                              249, 154, 74, opacity, filled=True)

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
    def steam(x, y, size, progress, *, color=(191, 209, 211), focus=0.):
        for i in range(5):
            t = (progress + i / 5) % 1
            px = x + size * (.17 + t * .29) * sin(t * 3.5 + i * 2.1)
            py = y + size * t * .94
            radius = size * (.10 + t * .17)
            opacity = round((108 + 52 * focus) * sin(pi * t))
            radial_layer(px, py, radius * 1.65, radius * .68, color, opacity)
