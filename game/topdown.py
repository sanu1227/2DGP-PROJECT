"""탑다운 격자에 퍼즐 상태와 전용 스프라이트를 표시한다."""

from contextlib import contextmanager
from ctypes import byref, c_int
import json
from math import ceil, cos, floor, hypot, pi, sin
from pathlib import Path

import pico2d.pico2d as p

from game.device_links import device_links, device_lighting, draw_device_links
from game.device_outline import DeviceOutlines, OUTLINE_COLOR
from game.gate_art import PRESSURE_GATE, gate_art, gate_axis, uses_stone_gateways
from game.hinged_gate import draw_hinged_gate
from game.stage_feedback import palace_pulse
from game.layout import BOARD_BOTTOM, BOARD_TOP, HEIGHT, WIDTH
from game.levels import DIRECTIONS
from game.magic import mirror_output
from game.mechanics import mirror_cells
from game.play_effects import alpha_blend, beam_contacts, trap_motion
from game.room_atmosphere import BANNER_PROPS
from game.scenery_motion import MOVING_SCENERY
from game.scenery import draw_mirror_mounts, draw_rubble_track, texture_tint
from game.themes import room_background, scene_for
from game.topdown_terrain import (
    Light, TourTerrain, doorway_shadow, draw_room_reveals, draw_shadows, draw_terrain, materials_for, radial_layer,
)
from game.worker_animation import blueprint_pose, smooth
from game.worker_view import ECHO_COLOR, draw_echo_trail, draw_echo_turn, draw_skeleton_worker, pressed_worker_seals


ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "topdown_v2"
INK = (239, 237, 219)
TEAL = (112, 216, 190)
GOLD = (231, 190, 108)
RED = (232, 119, 105)
VIOLET = (184, 103, 242)
ITEMS = {"part": "part", "bone": "bone", "soldier": "soldier_carried"}
SOURCE_ANGLES = {"up": 0, "right": -pi / 2, "down": pi, "left": pi / 2}
DECOR = {
    "forge_anvil": "anvil", "crypt_sarcophagus": "sarcophagus", "crypt_candles": "candles",
    "archive_book_pile": "books", "sewer_hand_pump": "hand_pump", "sewer_pipe_elbow": "elbow_pipe",
    "sewer_water_barrel": "water_barrel", "treasury_locked_coffer": "treasure",
    "treasury_treasure_banner": "treasure_banner", "boss_throne": "throne", "boss_brazier": "brazier",
    "forge_mount_lamp": "lantern", "forge_mount_tools": "tool_rack", "forge_mount_vent": "air_vent",
    "crypt_mount_sconce": "candle_sconce", "crypt_mount_banner": "crypt_banner", "crypt_mount_crest": "crest",
    "crypt_mount_candles": "candles", "treasury_mount_banner": "treasure_banner",
    "boss_mount_brazier": "brazier",
    "forge_hammer_crate": "forge_hammer_crate", "crypt_urn": "crypt_urn",
    "archive_lectern": "archive_lectern", "prison_mount_shackles": "prison_shackles",
    "sewer_filter": "sewer_filter", "relay_mount_flywheel": "relay_flywheel",
    "treasury_regalia": "treasury_regalia", "palace_dragon_bust": "palace_dragon_bust",
    "forge_mount_anvil": "anvil", "forge_mount_barrel": "water_barrel", "crypt_mount_sarcophagus": "sarcophagus",
    "archive_mount_books": "books", "sewer_mount_barrel": "water_barrel",
    "treasury_mount_coffer": "treasure",
    "archive_mount_sconce": "crystal_sconce", "archive_mount_banner": "archive_banner",
    "sewer_mount_lamp": "lantern", "sewer_mount_pipes": "wall_pipes",
}
STAGE_THEMES = {f"stage_{stage:02d}": stage for stage in range(1, 9)}
WORKSHOP_SPRITES = {name: f"workshop_{name}" for name in (
    "trap_broken", "trap_installed", "trap_active", "exit_closed", "exit_ready",
    "lever_off", "lever_on", "part", "anvil", "lantern", "candle_sconce", "tool_rack",
)}
ROOM_SPRITES = WORKSHOP_SPRITES | {name: f"depth_{name}" for name in (
    "bone", "soldier_carried", "post_empty",
    "bench_empty", "bench_bone", "plate_up", "plate_down", "rubble",
    "chute_outlet", "chute_inlet", "source", "receiver", "receiver_powered", "mirror_base", "winch", "helper",
    "crystal_sconce", "lantern", "candle_sconce", "air_vent", "wall_pipes", "crest",
    "sarcophagus", "candles", "books", "throne", "hand_pump", "elbow_pipe", "water_barrel",
    "brazier", "treasure", "treasure_banner", "crypt_banner", "archive_banner",
)}
PROP_LIGHTS = {
    "candle_sconce": (2.06, 1.78, (249, 169, 99), 119, .24),
    "candles": (1.75, 1.54, (250, 177, 104), 104, .23),
    "lantern": (2.42, 2.05, (248, 164, 80), 132, .24),
    "brazier": (2.56, 2.20, (253, 128, 73), 143, .27),
    "crystal_sconce": (2.26, 1.92, (115, 192, 247), 120, .20),
    "forge_oil_burner": (2.35, 2.02, (244, 163, 82), 125, .23),
    "crypt_censer": (1.40, 1.18, (223, 139, 93), 50, .13),
    "archive_armillary": (2.05, 1.76, (133, 195, 245), 109, .17),
    "palace_horn_torch": (2.44, 2.08, (252, 131, 75), 139, .24),
    "forge_amber_signal": (2.34, 2.02, (249, 174, 90), 125, .19),
    "forge_ash_crucible": (2.29, 1.97, (249, 153, 76), 126, .23),
    "crypt_alabaster_lamp": (1.86, 1.58, (245, 177, 113), 108, .23),
    "archive_star_prism": (2.20, 1.88, (172, 162, 243), 119, .18),
    "prison_guard_lamp": (2.02, 1.76, (248, 167, 100), 117, .23),
    "relay_glass_coil": (2.21, 1.90, (126, 197, 224), 113, .19),
    "treasury_pearl_lamp": (2.31, 1.96, (248, 179, 94), 125, .21),
    "palace_obsidian_lamp": (2.51, 2.14, (248, 136, 73), 139, .24),
}
GROUNDED_PROPS = frozenset({
    "anvil", "books", "sarcophagus", "water_barrel", "hand_pump", "treasure", "brazier",
    "forge_hammer_crate", "crypt_urn", "archive_lectern", "archive_scroll_case",
    "archive_document_basket", "sewer_boot_scraper", "sewer_filter", "treasury_regalia", "palace_dragon_bust",
})
BANNER_ROWS = 9
_BANNER_INDICES = tuple(index for row in range(BANNER_ROWS) for index in
                        (2 * row, 2 * row + 1, 2 * row + 2, 2 * row + 1, 2 * row + 3, 2 * row + 2))
_BANNER_TRIANGLES = (c_int * len(_BANNER_INDICES))(*_BANNER_INDICES)
RAISED_DEVICES = frozenset({
    "lever_off", "lever_on", "bench_empty", "bench_bone", "soldier_deployed",
    "chute_inlet", "source", "mirror_base", "receiver", "receiver_powered", "winch", "helper",
})
ACTIVE_DEVICES = frozenset({
    "exit_ready", "plate_down", "worker_plate_down", "receiver_powered", "recording_plate_active", "helper",
})
DEVICE_SCALES = {
    "trap_broken": .66, "trap_installed": .66, "trap_active": .66,
    "exit_closed": .76, "exit_ready": .76,
    "lever_off": .60, "lever_on": .60,
    "bench_empty": .70, "bench_bone": .70,
    "plate_up": .58, "plate_down": .58, "worker_plate_down": .54,
    "post_empty": .68, "soldier_deployed": 1.06,
    "chute_inlet": .70, "chute_outlet": .61,
    "source": .62, "receiver": .63, "receiver_powered": .63, "mirror_base": .67,
    "winch": .65, "helper": .65,
    "recording_plate": .62, "recording_plate_active": .62, "replay_seal": .52,
}


def outline_strength(lighting, *, emphasized=False):
    resting = .68 if emphasized else .24
    return resting + (1 - resting) * (lighting.strength if lighting else 0)


class TopDownArt:
    def __init__(self):
        self.atlases = {}
        self.outlines = DeviceOutlines()
        self.tour_terrain = TourTerrain()
        manifest = json.loads((ASSET_ROOT / "manifest.json").read_text(encoding="utf-8"))
        gates = json.loads((ASSET_ROOT / "stone_gates.json").read_text(encoding="utf-8"))
        scenery = json.loads((ASSET_ROOT / "room_scenery.json").read_text(encoding="utf-8"))
        self.sprites = manifest["sprites"] | gates["sprites"] | scenery["sprites"]
        self.files = manifest["atlases"] | gates["atlases"] | scenery["atlases"]

    def close(self):
        self.outlines.close()
        self.tour_terrain.close()
        for atlas in self.atlases.values():
            p.SDL_DestroyTexture(atlas.texture)
            atlas.texture = None
        self.atlases.clear()

    def region(self, name):
        """아틀라스와 왼쪽 위 원점의 스프라이트 영역을 제공한다."""
        atlas_name, left, top, width, height = self.sprites[name]
        atlas = self.atlases.get(atlas_name)
        if atlas is None:
            atlas = self.atlases[atlas_name] = p.load_image(str(ASSET_ROOT / self.files[atlas_name]))
        return atlas, (left, top, width, height)

    def draw(self, name, x, y, size, *, angle=0, opacity=1, height_scale=1, outline=0,
             inset=(0, 0), rows=None, section=None, lighting=None, tint=None, scalable_outline=False):
        atlas, (left, top, width, height) = self.region(name)
        scale = size / max(width, height)
        margin_x, margin_y = round(width * inset[0]), round(height * inset[1])
        left, top = left + margin_x, top + margin_y
        width, height = width - 2 * margin_x, height - 2 * margin_y
        if section is not None:
            first, last = (round(width * fraction) for fraction in section)
            left, width = left + first, last - first
            if not width:
                return
        if rows:
            first, last = rows
            y += (height / 2 - (first + last) / 2) * scale * height_scale
            top, height = top + first, last - first
        clip = (left, atlas.h - top - height, width, height)
        draw_width, draw_height = width * scale, height * scale * height_scale
        if outline:
            rect = p.to_sdl_rect(x - draw_width / 2, y - draw_height / 2, draw_width, draw_height)
            color = lighting.color if lighting else OUTLINE_COLOR
            glow = lighting.strength if lighting else 0
            self.outlines.draw(ASSET_ROOT / self.files[self.sprites[name][0]], (left, top, width, height), rect, angle, outline,
                               color, glow=glow, scalable=scalable_outline)
        tint = lighting.tint if lighting else tint
        if opacity != 1:
            atlas.opacify(opacity)
        try:
            with texture_tint(atlas.texture, tint):
                if angle:
                    atlas.clip_composite_draw(*clip, angle, "", x, y, draw_width, draw_height)
                else:
                    atlas.clip_draw(*clip, x, y, draw_width, draw_height)
        finally:
            if opacity != 1:
                atlas.opacify(1)

    def draw_banner(self, name, x, y, size, phase, strength):
        atlas, (left, top, width, height) = self.region(name)
        scale = size / max(width, height)
        half_width, half_height = width * scale / 2, height * scale / 2
        mesh = (p.SDL_Vertex * (2 * (BANNER_ROWS + 1)))()
        for row in range(BANNER_ROWS + 1):
            t = row / BANNER_ROWS
            # 윗봉은 붙어 있고 아래로 갈수록 천의 접힌 부분이 늦게 따라온다.
            wave = sin(phase - 3.2 * t)
            shift = size * strength * t ** 1.8 * wave
            half = half_width * (1 - .16 * t * (.5 + .5 * cos(phase - 3.2 * t)))
            sy = HEIGHT - (y + half_height - t * height * scale)
            v = (top + .5 + t * (height - 1)) / atlas.h
            for column, side in enumerate((-1, 1)):
                u = (left + (.5 if side < 0 else width - .5)) / atlas.w
                shade = round(255 - 26 * t * (.5 + .5 * side * wave))
                mesh[2 * row + column] = p.SDL_Vertex(p.SDL_FPoint(x + shift + side * half, sy),
                                                       p.SDL_Color(shade, shade, shade, 255), p.SDL_FPoint(u, v))
        p.SDL_RenderGeometry(p.renderer, atlas.texture, mesh, len(mesh), _BANNER_TRIANGLES, len(_BANNER_TRIANGLES))

    def draw_gate(self, x, y, size, opening, angle=0, *, lighting=None, frame_depth=1, opacity=1, design=PRESSURE_GATE):
        panel_size = size * design.panel_span
        panel_depth = design.panel_depth * frame_depth
        if opening == 0:
            self.draw(design.panel, x, y, panel_size, angle=angle,
                      height_scale=panel_depth, lighting=lighting, opacity=opacity)
        elif opening < 1:
            # 문짝 양 끝을 문기둥 안에서 잘라내며 가운데 통로를 연다.
            inset = opening / 2
            offset = panel_size * (1 + opening) / 4
            dx, dy = offset * cos(angle), offset * sin(angle)
            self.draw(design.panel, x - dx, y - dy, panel_size, angle=angle,
                      height_scale=panel_depth, section=(inset, .5), lighting=lighting, opacity=opacity)
            self.draw(design.panel, x + dx, y + dy, panel_size, angle=angle,
                      height_scale=panel_depth, section=(.5, 1 - inset), lighting=lighting, opacity=opacity)
        self.draw(design.frame, x, y, size, angle=angle, height_scale=frame_depth,
                  outline=outline_strength(lighting) * opacity,
                  lighting=lighting, opacity=opacity)


def device_entries(game, gate_statuses, powered, exit_ready):
    """장치별 그림과 상태 이름을 계산한다."""
    level, state = game.level, game.state
    entries = {}
    for pos in level.traps:
        frame, label = ("active", "가동") if state.active else (
            ("installed", "설치") if pos in state.installed else ("broken", "파손"))
        entries[pos] = f"trap_{frame}", f"함정 · {label}", RED if state.active else GOLD
    for pos in level.posts:
        assigned = pos in state.soldiers
        entries[pos] = ("soldier_deployed", "초소 · 배치 완료", TEAL) if assigned else ("post_empty", "초소", GOLD)
    entries[level.exit] = ("exit_ready", "출구 · 열림", TEAL) if exit_ready else ("exit_closed", "출구 · 잠김", INK)
    for pos in level.floor_levers:
        entries[pos] = ("lever_on", "레버 · 가동", TEAL) if state.active else ("lever_off", "레버", GOLD)
    for pos in level.benches:
        count = state.bench_bones.get(pos, 0)
        name = "조합대" if level.first_person_assembly else "작업대"
        entries[pos] = ("bench_bone" if count else "bench_empty"), f"{name} · 뼈 {count}/2", GOLD
    for pos in level.chutes.values():
        entries[pos] = "chute_outlet", "배출구", TEAL
    for pos in level.chutes:
        entries[pos] = "chute_inlet", "뼈 투입구", GOLD
    for pos in level.plates:
        pressed = game.plate_pressed(pos)
        entries[pos] = ("plate_down", "발판 · 눌림", TEAL) if pressed else ("plate_up", "발판", GOLD)
    for pos, status in gate_statuses.items():
        label, color = {"open": ("열림", TEAL), "held": ("대기", GOLD), "closed": ("닫힘", RED)}[status]
        if status == "open" and level.gates[pos] in level.timed_echoes:
            label = "지금 통과"
        name = gate_art(level, pos).label
        entries[pos] = "gate_open", f"{name} · {label}", color
    for pos in level.sources:
        entries[pos] = "source", "광원", GOLD
    for pos in mirror_cells(level, state):
        if pos in level.inspection_mirrors:
            entries[pos] = "mirror_base", "", INK
            continue
        facing = state.mirror_rotations.get(pos, 0) + 1
        entries[pos] = ("mirror_base", "이동 거울", TEAL) if pos in state.movable_mirrors else (
            "mirror_base", f"거울 {facing}/4", GOLD)
    for pos in level.receivers:
        entries[pos] = (("receiver_powered", "수신기 · 수신 완료", TEAL) if pos in powered else
                        ("receiver", "수신기 · 수신 대기", INK))
    for pos in level.jobs:
        working = pos in state.workers
        if pos in level.echo_links:
            recording = state.recording and state.recording.origin == pos
            _, steps = level.echo_links[pos]
            label = "기록석 · 기록 완료" if pos in state.recorded_stations else f"기록석 · {steps}걸음"
            entries[pos] = (("recording_plate_active", "기록 중", GOLD) if recording else
                            ("recording_plate", label, ECHO_COLOR))
        else:
            entries[pos] = ("helper", "윈치 · 작동 중", TEAL) if working else ("winch", "윈치", GOLD)
    worker_seals = pressed_worker_seals(game)
    for seals, _ in level.echo_links.values():
        for gate, seal in seals.items():
            if seal in worker_seals:
                entries[seal] = "worker_plate_down", "인부 발판 · 눌림", TEAL
            elif seal not in level.plates:
                entries[seal] = ("replay_seal", "인부 문양",
                                 TEAL if game.echo_pressed(gate) else ECHO_COLOR)
    return entries


def draw_mirror(sx, sy, size, rotation, *, span=.41, opacity=1):
    """거울 화살표를 광선이 방출되는 방향으로 그린다."""
    nx, ny = mirror_output(rotation)
    tx, ty = ny, -nx
    alpha = round(255 * opacity)

    def point(tangent, normal):
        return (sx + size * (tx * tangent + nx * normal),
                sy - size * (ty * tangent + ny * normal))

    def fill(triangles, color):
        vertices = [
            p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - 1 - y), p.SDL_Color(*color, alpha), p.SDL_FPoint())
            for x, y in (point(t, n) for t, n in triangles)
        ]
        mesh = (p.SDL_Vertex * len(vertices))(*vertices)
        with alpha_blend():
            p.SDL_RenderGeometry(p.renderer, None, mesh, len(mesh), None, 0)

    for back, front, color in ((-.034, -.016, (167, 116, 75)),
                               (-.016, .004, (46, 47, 59)),
                               (.004, .027, (188, 236, 251))):
        fill(((-span, back), (span, back), (span, front),
              (-span, back), (span, front), (-span, front)), color)

    # 방출 방향 화살표는 빛과 겹치는 곳에서도 알아볼 수 있게 밝게 그린다.
    fill(((0, .37), (-.11, .24), (.11, .24),
          (-.04, .24), (-.04, .10), (.04, .10),
          (-.04, .24), (.04, .10), (.04, .24)), (137, 252, 225))


def room_props(scene, *, visible_floor=None):
    """소품과 조명은 벽면과 바닥 가장자리에 두고, 벽감은 석벽에만 만든다."""
    props, lights, recesses = [], [], {}
    if scene is None:
        return props, lights, recesses
    for mounted, entries in ((True, scene.get("wall_mounts", ())), (False, scene["decorations"])):
        for entry in entries:
            x, y = entry["cell"]
            dx, dy = DIRECTIONS[entry["facing"]]
            if visible_floor is not None and (x + dx, y + dy) not in visible_floor:
                continue
            key = entry["sprite"].rsplit("_", 1)[0] if mounted else entry["sprite"]
            sprite = DECOR.get(key, key)
            if not mounted:
                recesses[(x, y)] = (dx, dy)
            offset = entry.get("offset", .41) if mounted else .05
            props.append((sprite, (x + dx * offset, y + dy * offset), entry.get("scale", .38)))
            if sprite in PROP_LIGHTS:
                lights.append(Light((x + dx * .73, y + dy * .73), *PROP_LIGHTS[sprite]))
    for entry in scene.get("floor_decorations", ()):
        x, y = entry["cell"]
        if visible_floor is not None and (x, y) not in visible_floor:
            continue
        dx, dy = DIRECTIONS[entry["facing"]]
        key = entry["sprite"]
        sprite = DECOR.get(key, key)
        position = x + dx * .32, y + dy * .32
        props.append((sprite, position, entry["scale"]))
        if sprite in PROP_LIGHTS:
            lights.append(Light(position, *PROP_LIGHTS[sprite]))
    return props, lights, recesses


@contextmanager
def clip_scenery(x, y, reach, protected):
    """장식이 장치 쪽으로 뻗는 부분만 장치 타일의 가장자리에서 자른다."""
    left, right = x - reach, x + reach
    bottom, top = y - reach, y + reach
    clipped = False
    for px, py, radius in protected:
        dx, dy = x - px, y - py
        if abs(dx) >= reach + radius or abs(dy) >= reach + radius:
            continue
        clipped = True
        if abs(dx) <= radius and abs(dy) <= radius:
            right, top = left, bottom
            break
        if abs(dx) >= abs(dy):
            if dx < 0:
                right = min(right, px - radius)
            else:
                left = max(left, px + radius)
        elif dy < 0:
            top = min(top, py - radius)
        else:
            bottom = max(bottom, py + radius)
    if not clipped:
        yield
        return

    sx, sy = ceil(left), ceil(HEIGHT - top)
    rect = p.SDL_Rect(sx, sy, max(0, floor(right) - sx), max(0, floor(HEIGHT - bottom) - sy))
    previous = p.SDL_Rect()
    enabled = p.SDL_RenderIsClipEnabled(p.renderer)
    if enabled:
        p.SDL_RenderGetClipRect(p.renderer, byref(previous))
        intersection = p.SDL_Rect()
        p.SDL_IntersectRect(byref(rect), byref(previous), byref(intersection))
        rect = intersection
    p.SDL_RenderSetClipRect(p.renderer, byref(rect))
    try:
        yield
    finally:
        p.SDL_RenderSetClipRect(p.renderer, byref(previous) if enabled else None)


def room_lights(level, lights, powered, exit_ready):
    lights.extend(Light(pos, 1.25, 1.12, (178, 94, 240), 60) for pos in level.sources)
    lights.extend(Light(pos, 1.48, 1.30, (192, 125, 250), 104) for pos in sorted(powered))
    if exit_ready:
        lights.append(Light(level.exit, 1.34, 1.15, (64, 202, 151), 103))
    return tuple(lights)


def draw_beams(board, segments, doorways=()):
    colors = ((-1, VIOLET), (0, (247, 202, 255)), (1, VIOLET))
    for start, end in segments:
        x1, y1 = board.screen(start)
        x2, y2 = board.screen(end)
        length = max(1, hypot(x2 - x1, y2 - y1))
        nx, ny = (y1 - y2) / length, (x2 - x1) / length
        if not doorways:
            for offset, color in colors:
                p.draw_line(x1 + nx * offset, y1 + ny * offset, x2 + nx * offset, y2 + ny * offset, *color)
            continue

        # 광선에도 문턱의 그림자를 적용해 석벽 안쪽으로 이어 보이게 한다.
        count = ceil(length / (board.cell_size * .18))
        dx, dy = end[0] - start[0], end[1] - start[1]
        points = []
        for index in range(count + 1):
            t = index / count
            cell = (start[0] + dx * t, start[1] + dy * t)
            points.append((*board.screen(cell), 1 - doorway_shadow(*cell, doorways)))
        with alpha_blend():
            for (x1, y1, near), (x2, y2, far) in zip(points, points[1:]):
                opacity = round(255 * (near + far) / 2)
                if opacity:
                    for offset, color in colors:
                        p.draw_line(x1 + nx * offset, y1 + ny * offset,
                                    x2 + nx * offset, y2 + ny * offset, *color, opacity)


def draw_board(view, game, board, now, beam_segments, powered, rotations, mirror_positions,
               gate_statuses, gate_openings, rubble_contacts, *, preview=False, blueprint_gesture=None, section=None,
               reveals=(), scenery_focus=0.):
    level, state = game.level, game.state
    art = view.topdown_art
    size, half = board.cell_size, board.half_width
    stage = STAGE_THEMES.get(level.id, 1)
    finale_age = (now - view.exit_landed_at if stage == 8 and state.cleared
                  and view.exit_landed_at is not None else -1)
    stone_gateways = uses_stone_gateways(level)
    scene = scene_for(level)
    ready = game.ready_to_exit
    entries = device_entries(game, gate_statuses, powered, ready)
    if section:
        entries = {pos: entry for pos, entry in entries.items() if pos in section.floor}
        mirror_positions = {pos: shown for pos, shown in mirror_positions.items() if pos in section.floor}
        beam_segments = section.beam_segments(beam_segments)
        rubble_contacts = [(start, end) for start, end in rubble_contacts
                           if tuple(map(round, end)) in section.floor]
        powered = powered & section.floor
    late_room = stage >= 5
    worker_destinations = {seal for station, (seals, _) in level.echo_links.items()
                           if station in level.replay_workers for seal in seals.values()}
    outlets = level.chutes.values()
    workshop = stage == 1
    sprites = WORKSHOP_SPRITES if workshop else ROOM_SPRITES
    lit_floor = section.floor if section else None
    props, prop_lights, recesses = room_props(scene, visible_floor=lit_floor)
    lights = room_lights(level, prop_lights, powered, ready)
    if section:
        lights = tuple(light for light in lights if tuple(map(round, light.position)) in section.floor)
    player = view.player_position(state.player, now)
    rubble = {pos: view.rubble_pose(game, pos, now) for pos in sorted(state.rubble)}
    items = state.items
    if section:
        rubble = {pos: pose for pos, pose in rubble.items() if pos in section.floor}
        items = {pos: kind for pos, kind in items.items() if pos in section.floor}
    links = device_links(level)
    hovered = None
    if view.mouse_position:
        if section:
            cell = board.pick(*view.mouse_position)
            hovered = cell if cell in section.floor else None
        else:
            # 같은 방에서는 화면에 그려진 배출구 같은 돌출 장치도 선택한다.
            hovered = (view.pick_cell(game, *view.mouse_position) if view.link_glow_game is game
                       else board.pick(*view.mouse_position))
    pinned = view.inspected[1] if view.inspected else None
    if section and pinned not in section.floor:
        pinned = None
    focused = {link for link in links if hovered in link.cells or pinned in link.cells}
    lighting = device_lighting(view, game, links, focused, entries, hovered, now)
    interaction = game.interaction_target()
    focused_cells = {pos for link in focused for pos in link.cells}
    revealed = focused_cells | {hovered, pinned, interaction}
    device_opacity = {}
    if late_room and not preview and not section:
        for pos, (sprite, _, _) in entries.items():
            x, y = mirror_positions.get(pos, pos)
            distance = abs(x - player[0]) + abs(y - player[1])
            opacity = min(1, max(.54, 1.42 - .19 * distance))
            if pos in revealed:
                opacity = 1
            elif sprite in ACTIVE_DEVICES or pos == level.exit or pos in level.gates:
                opacity = max(opacity, .74)
            device_opacity[pos] = opacity
    view.hit_regions.clear()
    view.action_badge_bounds = None

    background = room_background(scene)
    materials = materials_for(stage)
    tour = preview and view.entry_camera is not None
    draw_terrain(art, board, level, materials, lights, background, now, recesses, gate_openings, section=section,
                 tour=tour)
    if not section:
        view.device_reactions.draw(board, level, now)
    if not section or level.rubble_track <= section.floor:
        draw_rubble_track(board, level.rubble_track)
    if level.mirror_mounts and (not section or level.mirror_mounts <= section.floor):
        draw_mirror_mounts(board, level.mirror_mounts)
    if not section:
        draw_echo_trail(game, board)
    raised = [mirror_positions.get(pos, pos) for pos, (sprite, _, _) in entries.items() if sprite in RAISED_DEVICES]
    draw_shadows(board, player, [*raised, *items, *(pos for pos, _ in rubble.values())])

    playing = blueprint_gesture is None and (not preview or view.skip_fog_until is not None)
    protected = []
    if playing:
        protected = [(*board.screen(mirror_positions.get(pos, pos)), size * (.53 if pos in level.gates else .44))
                     for pos in entries.keys() | items.keys()]
        protected.extend((*board.screen(pos), size * .42) for pos, _ in rubble.values())

    for sprite, pos, scale in props:
        x, y = board.screen(pos)
        prop_size = size * scale
        margin = prop_size * 1.65
        if not (-margin <= x <= WIDTH + margin and -margin <= y <= HEIGHT + margin):
            continue
        distance = hypot(x - WIDTH / 2, y - (BOARD_BOTTOM + BOARD_TOP) / 2) / size
        focus = .68 if playing else scenery_focus * smooth((5.1 - distance) / 3.3)
        gust = view.device_reactions.gust(pos, now)
        asset = sprites.get(sprite, sprite)
        with clip_scenery(x, y, margin, protected):
            if sprite in GROUNDED_PROPS:
                with alpha_blend():
                    radial_layer(x + prop_size * .035, y - prop_size * .29,
                                 prop_size * .47, prop_size * .17, (15, 12, 16), 97)
            if sprite == "throne":
                view.room_atmosphere.throne_shadow(x, y, prop_size, now)
            plinth = {"anvil": "workshop_plinth", "throne": "room_08_plinth"}.get(sprite)
            if plinth:
                art.draw(plinth, x, y, size * (.83 if workshop else .85))
                y += size * .06
            effect_x, effect_y = x, y
            if render_motion := MOVING_SCENERY.get(sprite):
                effect_position = render_motion(
                    art, asset, x, y, prop_size, max(0., now - view.room_atmosphere.began), focus)
                if effect_position is not None:
                    effect_x, effect_y = effect_position
            elif sprite in BANNER_PROPS:
                phase, strength = view.room_atmosphere.banner(now, pos, gust, focus=focus)
                art.draw_banner(asset, x, y, prop_size, phase, strength * BANNER_PROPS[sprite])
            else:
                art.draw(asset, x, y, prop_size)
            view.room_atmosphere.draw(sprite, effect_x, effect_y, prop_size, now, pos, gust=gust, focus=focus)

    visible = section.floor if section else None
    view.room_debris.draw(board, now, visible=visible)
    if section:
        view.device_reactions.draw(board, level, now, visible=section.floor)
        draw_echo_trail(game, board, visible=section.floor)
    for pos, (sprite, _, color) in entries.items():
        sx, sy = board.screen(mirror_positions.get(pos, pos))
        asset = sprites.get(sprite, sprite)
        light = lighting.get(pos)
        opacity = device_opacity.get(pos, 1)
        outline = outline_strength(light, emphasized=pos == interaction or sprite in ACTIVE_DEVICES)
        style = {"outline": outline * opacity, "lighting": light, "opacity": opacity, "scalable_outline": tour}
        device_size = size * DEVICE_SCALES.get(sprite, .68)
        if pos in level.gates:
            if not stone_gateways:
                design = gate_art(level, pos)
                if direction := level.hinged_gates.get(pos):
                    draw_hinged_gate(art, sx, sy, size * .88, gate_openings[pos], direction, design,
                                     lighting=light, opacity=opacity)
                else:
                    angle = 0 if gate_axis(level, pos)[0] else pi / 2
                    art.draw_gate(sx, sy, size * .98, gate_openings[pos], angle, lighting=light,
                                  frame_depth=.66, opacity=opacity, design=design)
            view.draw_gate_dust(board, pos, now)
            if gate_statuses[pos] == "held":
                p.draw_circle(sx, sy, max(2, round(size * .044)), *GOLD, filled=True)
        elif sprite == "worker_plate_down":
            art.draw(asset, sx, sy, device_size, **style)
            if pos in level.plates:
                view.draw_plate_contact(board, pos, now)
        elif pos in level.plates:
            pressure = view.plate_depths[pos]
            sprite = "plate_up" if pressure == 0 else "plate_down"
            if late_room and pos in worker_destinations and pressure == 0:
                sprite = "replay_seal"
            plate_size = size * DEVICE_SCALES[sprite]
            art.draw(sprites.get(sprite, sprite), sx, sy, plate_size, **style)
            if 0 < pressure < 1:
                art.draw(sprites.get("plate_up", "plate_up"), sx, sy - plate_size * .054 * pressure,
                         plate_size, opacity=opacity * (1 - pressure), inset=(.17, .17), lighting=light)
            view.draw_plate_contact(board, pos, now)
        elif pos in level.sources:
            art.draw(asset, sx, sy, device_size, angle=SOURCE_ANGLES[level.sources[pos]], **style)
        elif pos in state.soldiers:
            age = view.work_feedback.deployment_age(pos, now)
            deployed = age is None or age >= 0
            post = "depth_post_occupied" if deployed else sprites.get("post_empty", "post_empty")
            art.draw(post, sx, sy, size * DEVICE_SCALES["post_empty"], **style)
            if deployed:
                height = device_size * view.work_feedback.soldier_height(pos, now)
                view.draw_deployed_guard(level.id, sx, sy - size * .20, height,
                                         opacity=opacity, tint=light.tint if light else None,
                                         age=None if preview else age)
        elif sprite == "lever_on":
            progress = view.work_feedback.progress(pos, "lever", now)
            lever = asset if view.work_feedback.contacted(pos, "lever", now) else sprites["lever_off"]
            art.draw(lever, sx, sy, device_size, height_scale=1 - .11 * sin(pi * progress), **style)
        elif pos in outlets:
            art.draw("depth_chute_outlet", sx + size * .06, sy, device_size,
                     angle=-pi / 2, **style)
        else:
            if pos in level.benches:
                asset = sprites["bench_bone" if view.bench_shows_bones(game, pos, now) else "bench_empty"]
            elif sprite in ("trap_installed", "trap_active") and not view.work_feedback.contacted(pos, "install", now):
                asset = sprites["trap_broken"]
            elif sprite == "trap_active" and not view.work_feedback.contacted(pos, "trap", now):
                asset = sprites["trap_installed"]
            if sprite == "trap_active" and finale_age >= 0:
                style["height_scale"] = 1 + .30 * palace_pulse(finale_age, 0)
            art.draw(asset, sx, sy, device_size, **style)
            if pos in level.benches and state.bench_bones.get(pos) == 2 and view.bench_shows_bones(game, pos, now):
                art.draw(sprites["bone"], sx + device_size * .16, sy + device_size * .05,
                         device_size * .28, opacity=style.get("opacity", 1))
        if sprite == "trap_active" and view.work_feedback.contacted(pos, "trap", now):
            trap_motion(sx, sy + device_size * .35, device_size / 2, now)
        if sprite == "replay_seal" and color == TEAL:
            p.draw_circle(sx, sy, round(device_size * .51), *TEAL, filled=False)

    for origin, pos in state.replay_workers.items():
        if section and pos not in section.floor:
            continue
        if state.echo is None or state.echo.origin != origin:
            sx, sy = board.screen(pos)
            draw_skeleton_worker(art, game, origin, view.echo_motion, sx, sy + size * .04, size * .75, now,
                                 salute=palace_pulse(finale_age, 1))

    echo_pose = view.echo_motion.pose(game, now)
    if echo_pose and (not section or state.echo.position in section.floor):
        position, direction = echo_pose
        sx, sy = board.screen(position)
        p.draw_circle(sx, sy, round(size * .33), *ECHO_COLOR)
        if state.echo.origin in state.replay_workers:
            draw_skeleton_worker(art, game, state.echo.origin, view.echo_motion, sx, sy + size * .04, size * .75, now,
                                 sprite=view.echo_motion.skeleton_sprite(now), salute=palace_pulse(finale_age, 1))
        else:
            art.draw(f"worker_{direction}_idle", sx, sy, size * .75, opacity=.67)

    for pos, kind in items.items():
        if view.item_is_in_hands(game, pos, now):
            continue
        sx, sy = board.screen(pos)
        sprite = ITEMS[kind]
        lift = view.chute_feedback.item_lift(pos, now)
        bounce = view.work_feedback.drop_lift(pos, now) + view.practice_bone_lift(pos, now)
        lateral = size * (-.22 if pos in outlets else .22) if pos in entries else 0
        art.draw(sprites.get(sprite, sprite), sx + lateral * (1 - lift), sy + size * (.04 + .28 * lift + .24 * bounce),
                 size * .54, outline=outline_strength(None, emphasized=pos in (hovered, interaction)))
    for pos, position in mirror_positions.items():
        view.draw_push_scrape(board, pos, position, now)
    for pos, (position, height) in rubble.items():
        sx, sy = board.screen(position)
        view.draw_push_scrape(board, pos, position, now)
        art.draw(sprites.get("rubble", "rubble"), sx, sy + min(height, 24 / 256) * size,
                 size * .74, outline=outline_strength(None, emphasized=pos == hovered))

    px, py = board.screen(player)
    p.draw_circle(px, py, round(size * .38), *TEAL)
    view.draw_foot_contact(board, now)
    dx, dy = view.worker_foot_offset(board, now)
    px, py = px + dx, py + dy
    facing = view.facing
    body_size = size * .75
    tired = view.fatigue(game)
    feet = px, py - body_size / 2
    paper = None
    if blueprint_gesture is not None:
        facing = "down"
        pose, bounds, opacity = blueprint_pose(blueprint_gesture, body_size, feet)
        paper = bounds, opacity
    else:
        pose = view.character_pose(game, board, feet, now, body_size)
    center_y = feet[1] + body_size / 2 * pose.height

    def draw_item():
        if pose.item is None:
            return
        action = view.current_worker_action(game, now)
        target = view.worker_item_target(game, now)
        x, y = board.screen(target)
        if view.work_feedback.progress(target, "pickup", now) < 1 and target in entries:
            x += size * (-.22 if target in outlets else .22)
        if action and action.kind in ("deliver", "assemble"):
            y += .10 * size
        x, y = pose.item_position(feet, (x, y + .04 * size))
        sprite = ITEMS[pose.item]
        swing = .09 if pose.boots == "walk_a" else -.09 if pose.boots == "walk_b" else 0
        art.draw(sprites.get(sprite, sprite), x, y, size * (.32 + .22 * pose.item_floor_scale),
                 angle=swing if pose.item == "bone" else 0)

    if facing == "up":
        draw_item()
    for part, dx, dy, rows in pose.layers():
        art.draw(f"worker_{facing}_{part}", px + dx, center_y + dy, body_size, height_scale=pose.height, rows=rows)
    if facing != "up":
        draw_item()
    head = feet[1] + body_size * pose.height + pose.shift[1]
    badge_x = px
    player_x, player_y = state.player
    above = (player_x, player_y - 1)
    badge_obstacles = level.sources.keys() | level.receivers
    if level.paint_plates:
        badge_obstacles |= state.rubble | level.paint_plates | level.paint_gates
    if above in badge_obstacles:
        badge_x += size * (-1 if (player_x + 1, player_y - 1) in badge_obstacles else 1)
    elif state.echo and state.echo.position == above:
        badge_x -= size * .85
    if not preview and paper is None:
        view.place_action_badge(game, badge_x, head, now)
    view.worker_effort((px - size * .3, py - size * .27, px + size * .3, head), tired, now)

    view.chute_feedback.draw(board, now, visible=visible)
    view.work_feedback.draw(board, now, visible=visible)
    draw_echo_turn(game, board, view.echo_motion, now, visible=visible)
    draw_beams(board, beam_segments, section.doorways if section else ())
    beam_contacts(board, rubble_contacts, now)
    for pos, position in mirror_positions.items():
        if pos in level.inspection_mirrors:
            continue
        draw_mirror(*board.screen(position), size * DEVICE_SCALES["mirror_base"], rotations[pos], span=.51,
                    opacity=device_opacity.get(pos, 1))
        view.draw_mirror_stop(board, pos, board.screen(position), now)
    for pos in powered:
        progress = view.receiver_feedback.progress(game, pos, now)
        sx, sy = board.screen(pos)
        if progress < 1:
            p.draw_circle(sx, sy, max(2, round(size * (.26 + progress * .16))), *VIOLET, filled=False)

    if not preview and paper is None and level.paint_plates:
        if section:
            visible_wires = section.floor | (section.walls & game.known_conduits)
            view.draw_circuits(game, board, visible=visible_wires)
        else:
            view.draw_circuits(game, board)
    if reveals:
        draw_room_reveals(board, background, reveals, player)
    if scene and not preview:
        # 조명과 새 구역의 안개를 그린 뒤에 여백을 합성한다.
        left_column = min(x for x, _ in section.painted_floor) if section else board.bounds[0]
        if reveals:
            before, _, opacity = reveals[0]
            previous_left = min(x for x, _ in before.painted_floor)
            left_column += (previous_left - left_column) * opacity
        floor_left = board.screen((left_column - .5, 0))[0]
        margin = min(388, floor_left - size * .65)
        if margin >= 150:
            view.field_art.margin_relief(stage, margin)
    if preview or paper is not None:
        return paper
    details = {pos: (label, color) for pos, (_, label, color) in entries.items() if label}
    if level.sources:
        details.update({pos: ("차광 블록", GOLD) for pos in rubble})
    visible_markers = visible
    if late_room:
        x, y = state.player
        visible_markers = revealed | {(x + dx, y + dy) for dx in range(-2, 3)
                                       for dy in range(-2, 3) if abs(dx) + abs(dy) <= 2}
        if visible is not None:
            visible_markers &= visible
    for before, after, opacity in reveals:
        if opacity > .60:
            visible_markers -= after.floor - before.floor
    view.interaction_markers(game, board, visible=visible_markers)
    draw_device_links(board, links, focused, hovered, show_resting=not late_room,
                      visible=section.floor if section else None)
    if view.show_coordinates:
        view.coordinate_overlay(level, board, visible=section.floor if section else None)
    tooltip_avoid = [(x - half, y - half, x + half, y + half)
                     for x, y in (board.screen(pos) for pos in focused_cells)]
    view.hover_device_hint(game, details, avoid=tooltip_avoid, visible=section.floor if section else None)
    view.action_badge(game)
