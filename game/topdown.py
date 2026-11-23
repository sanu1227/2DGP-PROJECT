"""탑다운 격자에 퍼즐 상태와 전용 스프라이트를 표시한다."""

import json
from math import cos, hypot, pi, sin
from pathlib import Path

import pico2d.pico2d as p

from game.device_links import device_links, device_lighting, draw_device_links
from game.device_outline import DeviceOutlines, OUTLINE_COLOR
from game.hinged_gate import draw_hinged_gate
from game.layout import HEIGHT
from game.levels import DIRECTIONS
from game.magic import mirror_output
from game.mechanics import mirror_cells
from game.play_effects import alpha_blend, beam_contacts, trap_motion
from game.scenery import draw_rubble_track, texture_tint
from game.themes import room_background, scene_for
from game.topdown_terrain import Light, draw_shadows, draw_terrain, materials_for
from game.worker_animation import blueprint_pose
from game.worker_view import ECHO_COLOR, draw_echo_trail, draw_echo_turn, draw_skeleton_worker, pressed_worker_seals


ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "topdown_v2"
INK = (239, 237, 219)
TEAL = (112, 216, 190)
GOLD = (231, 190, 108)
RED = (232, 119, 105)
VIOLET = (184, 103, 242)
ITEMS = {"part": "part", "bone": "bone", "soldier": "soldier_carried"}
FACINGS = {"ne": "up", "se": "right", "sw": "down", "nw": "left"}
SOURCE_ANGLES = {"up": 0, "right": -pi / 2, "down": pi, "left": pi / 2}
DECOR = {
    "forge_anvil": "anvil", "crypt_sarcophagus": "sarcophagus", "crypt_candles": "candles",
    "archive_book_pile": "books", "sewer_hand_pump": "hand_pump", "sewer_pipe_elbow": "elbow_pipe",
    "sewer_water_barrel": "water_barrel", "treasury_locked_coffer": "treasure",
    "treasury_treasure_banner": "treasure_banner", "boss_throne": "throne", "boss_brazier": "brazier",
    "forge_mount_lamp": "lantern", "forge_mount_tools": "tool_rack", "forge_mount_vent": "air_vent",
    "crypt_mount_sconce": "candle_sconce", "crypt_mount_banner": "crypt_banner", "crypt_mount_crest": "crest",
    "archive_mount_sconce": "crystal_sconce", "archive_mount_banner": "archive_banner",
    "sewer_mount_lamp": "lantern", "sewer_mount_pipes": "wall_pipes",
}
STAGE_THEMES = {f"stage_{stage:02d}": stage for stage in range(1, 9)}
WORKSHOP_SPRITES = {name: f"workshop_{name}" for name in (
    "trap_broken", "trap_installed", "trap_active", "exit_closed", "exit_ready",
    "lever_off", "lever_on", "part", "anvil", "lantern", "candle_sconce", "tool_rack",
)}
ROOM_SPRITES = WORKSHOP_SPRITES | {name: f"depth_{name}" for name in (
    "bone", "soldier_carried", "soldier_deployed", "post_empty",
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
}
RAISED_DEVICES = frozenset({
    "lever_off", "lever_on", "bench_empty", "bench_bone", "soldier_deployed",
    "chute_inlet", "source", "mirror_base", "receiver", "receiver_powered", "winch", "helper",
})
MOUNTED_DEVICES = RAISED_DEVICES | {"plate_up", "plate_down", "trap_broken", "trap_installed", "trap_active",
                                  "recording_plate", "recording_plate_active", "worker_plate_down", "post_empty"}
ACTIVE_DEVICES = frozenset({
    "exit_ready", "plate_down", "worker_plate_down", "receiver_powered", "recording_plate_active", "helper",
})
COMPACT_DEVICE_SCALES = {5: .62, 6: .60, 7: .64, 8: .62}
SMALL_DEVICES = frozenset({"plate_up", "plate_down", "source", "receiver", "receiver_powered"})
FEATURE_DEVICES = frozenset({"mirror_base", "recording_plate", "recording_plate_active"})


def outline_strength(lighting, *, emphasized=False):
    resting = .68 if emphasized else .24
    return resting + (1 - resting) * (lighting.strength if lighting else 0)


def gate_angle(walls, pos):
    x, y = pos
    across_x = sum(cell in walls for cell in ((x - 1, y), (x + 1, y)))
    across_y = sum(cell in walls for cell in ((x, y - 1), (x, y + 1)))
    return 0 if across_x > across_y else pi / 2


class TopDownArt:
    def __init__(self):
        self.atlases = {}
        self.outlines = DeviceOutlines()
        manifest = json.loads((ASSET_ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.sprites = manifest["sprites"]
        self.files = manifest["atlases"]

    def close(self):
        self.outlines.close()
        for atlas in self.atlases.values():
            p.SDL_DestroyTexture(atlas.texture)
            atlas.texture = None
        self.atlases.clear()

    def draw(self, name, x, y, size, *, angle=0, opacity=1, height_scale=1, outline=0,
             inset=(0, 0), rows=None, section=None, lighting=None, tint=None):
        atlas_name, left, top, width, height = self.sprites[name]
        atlas = self.atlases.get(atlas_name)
        if atlas is None:
            atlas = self.atlases[atlas_name] = p.load_image(str(ASSET_ROOT / self.files[atlas_name]))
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
            self.outlines.draw(ASSET_ROOT / self.files[atlas_name], (left, top, width, height), rect, angle, outline,
                               color, glow=glow)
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

    def draw_gate(self, x, y, size, opening, angle=0, *, lighting=None, frame_depth=1, opacity=1):
        panel_size = size * .61
        if opening == 0:
            self.draw("depth_gate_panel", x, y, panel_size, angle=angle,
                      height_scale=1.24, lighting=lighting, opacity=opacity)
        elif opening < 1:
            # 문짝 양 끝을 문기둥 안에서 잘라내며 가운데 통로를 연다.
            inset = opening / 2
            offset = panel_size * (1 + opening) / 4
            dx, dy = offset * cos(angle), offset * sin(angle)
            self.draw("depth_gate_panel", x - dx, y - dy, panel_size, angle=angle,
                      height_scale=1.24, section=(inset, .5), lighting=lighting, opacity=opacity)
            self.draw("depth_gate_panel", x + dx, y + dy, panel_size, angle=angle,
                      height_scale=1.24, section=(.5, 1 - inset), lighting=lighting, opacity=opacity)
        self.draw("depth_gate_open", x, y, size, angle=angle, height_scale=frame_depth,
                  outline=outline_strength(lighting, emphasized=opening > 0) * opacity,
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
    for pos in level.levers:
        entries[pos] = ("lever_on", "레버 · 가동", TEAL) if state.active else ("lever_off", "레버", GOLD)
    for pos in level.benches:
        count = state.bench_bones.get(pos, 0)
        entries[pos] = ("bench_bone" if count else "bench_empty"), f"작업대 · 뼈 {count}/2", GOLD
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
        entries[pos] = "gate_open", f"연결문 · {label}", color
    for pos in level.sources:
        entries[pos] = "source", "광원", GOLD
    for pos in mirror_cells(level, state):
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
    """실내 쪽 벽면을 기준으로 소품과 조명, 벽감의 위치를 맞춘다."""
    props, lights, recesses = [], [], {}
    if scene is None:
        return props, lights, recesses
    for mounted, entries in ((True, scene.get("wall_mounts", ())), (False, scene["decorations"])):
        for entry in entries:
            x, y = entry["cell"]
            dx, dy = DIRECTIONS[entry["facing"]]
            if visible_floor is not None and (x + dx, y + dy) not in visible_floor:
                continue
            key = entry["sprite"]
            sprite = DECOR[key.rsplit("_", 1)[0] if mounted else key]
            if not mounted:
                recesses[(x, y)] = (dx, dy)
            offset = .41 if mounted else .05
            props.append((sprite, (x + dx * offset, y + dy * offset), .38 if mounted else entry["scale"]))
            if sprite in PROP_LIGHTS:
                lights.append(Light((x + dx * .73, y + dy * .73), *PROP_LIGHTS[sprite]))
    return props, lights, recesses


def room_lights(level, lights, powered, exit_ready):
    lights.extend(Light(pos, 1.25, 1.12, (178, 94, 240), 60) for pos in level.sources)
    lights.extend(Light(pos, 1.48, 1.30, (192, 125, 250), 104) for pos in sorted(powered))
    if exit_ready:
        lights.append(Light(level.exit, 1.34, 1.15, (64, 202, 151), 103))
    return tuple(lights)


def draw_board(view, game, board, now, beam_segments, powered, rotations, mirror_positions,
               gate_statuses, gate_openings, rubble_contacts, *, preview=False, blueprint_gesture=None, section=None):
    level, state = game.level, game.state
    art = view.topdown_art
    size, half = board.cell_size, board.half_width
    stage = STAGE_THEMES.get(level.id, 1)
    scene = scene_for(level)
    ready = game.ready_to_exit
    entries = device_entries(game, gate_statuses, powered, ready)
    if section:
        entries = {pos: entry for pos, entry in entries.items() if pos in section.devices}
        mirror_positions = {pos: shown for pos, shown in mirror_positions.items() if pos in section.devices}
        beam_segments = section.beam_segments(beam_segments)
        rubble_contacts = [(start, end) for start, end in rubble_contacts
                           if tuple(map(round, end)) in section.floor]
        powered = powered & section.devices
    compact_scale = COMPACT_DEVICE_SCALES.get(stage)
    worker_destinations = {seal for station, (seals, _) in level.echo_links.items()
                           if station in level.replay_workers for seal in seals.values()}
    device_scales = {}
    if compact_scale:
        for pos, (sprite, _, _) in entries.items():
            if pos in worker_destinations:
                device_scales[pos] = .60
            elif sprite in SMALL_DEVICES:
                device_scales[pos] = compact_scale
            elif sprite in FEATURE_DEVICES:
                device_scales[pos] = .72
    outlets = level.chutes.values()
    workshop = stage == 1
    sprites = WORKSHOP_SPRITES if workshop else ROOM_SPRITES
    props, prop_lights, recesses = room_props(scene, visible_floor=section.floor if section else None)
    lights = room_lights(level, prop_lights, powered, ready)
    if section:
        lights = tuple(light for light in lights if tuple(map(round, light.position)) in section.floor)
    player = view.player_position(state.player, now)
    rubble = {pos: view.rubble_pose(game, pos, now) for pos in sorted(state.rubble)}
    items = state.items
    if section:
        rubble = {pos: pose for pos, pose in rubble.items() if pos in section.floor}
        items = {pos: kind for pos, kind in items.items() if pos in section.devices}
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
    if section and pinned not in section.devices:
        pinned = None
    focused = {link for link in links if hovered in link.cells or pinned in link.cells}
    lighting = device_lighting(view, game, links, focused, entries, hovered, now)
    interaction = game.interaction_target()
    focused_cells = {pos for link in focused for pos in link.cells}
    revealed = focused_cells | {hovered, pinned, interaction}
    device_opacity = {}
    if compact_scale and not preview and not section:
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
    view.hit_masks.clear()
    view.gate_hit_masks.clear()
    view.gate_inlets.clear()
    view.plate_hit_masks.clear()
    view.action_badge_bounds = None

    background = room_background(scene)
    materials = materials_for(stage)
    passage = view.field_art.image("topdown_v2/palace-passage.png") if section else None
    draw_terrain(art, board, level, materials, lights, background, now, recesses,
                 section=section, passage=passage)
    if not section:
        view.device_reactions.draw(board, level, now)
    draw_rubble_track(board, level.rubble_track)
    if not section:
        draw_echo_trail(game, board)
    gate_angles = {pos: gate_angle(level.walls, pos) for pos in level.gates if pos not in level.hinged_gates}
    for pos, (sprite, _, _) in entries.items():
        if pos in level.hinged_gates:
            continue
        if pos in level.gates:
            if compact_scale:
                continue
        elif sprite not in MOUNTED_DEVICES or pos in outlets:
            continue
        if compact_scale and pos in worker_destinations:
            continue
        sx, sy = board.screen(mirror_positions.get(pos, pos))
        bracket_scale = device_scales.get(pos, .85) + .13
        view.field_art.room_bracket(stage, sx, sy, size * bracket_scale, gate_angles.get(pos, 0),
                                    opacity=device_opacity.get(pos, 1))
    raised = [mirror_positions.get(pos, pos) for pos, (sprite, _, _) in entries.items() if sprite in RAISED_DEVICES]
    draw_shadows(board, player, [*raised, *items, *(pos for pos, _ in rubble.values())])

    for sprite, pos, scale in props:
        x, y = board.screen(pos)
        prop_size = size * scale
        if sprite == "throne":
            view.room_atmosphere.throne_shadow(x, y, prop_size, now)
        plinth = {"anvil": "workshop_plinth", "throne": "room_08_plinth"}.get(sprite)
        if plinth:
            art.draw(plinth, x, y, size * (.83 if workshop else .85))
            y += size * .06
        gust = view.device_reactions.gust(pos, now)
        sway = view.room_atmosphere.banner(now, gust) if sprite == "treasure_banner" else 0
        art.draw(sprites.get(sprite, sprite), x + prop_size * .45 * sin(sway), y, prop_size, angle=sway)
        view.room_atmosphere.draw(sprite, x, y, prop_size, now, top_down=True, gust=gust)

    view.room_debris.draw(board, now)
    if section:
        view.device_reactions.draw(board, level, now, visible=section.floor)
        draw_echo_trail(game, board, visible=section.floor)
    for pos, (sprite, _, color) in entries.items():
        sx, sy = board.screen(mirror_positions.get(pos, pos))
        asset = sprites.get(sprite, sprite)
        light = lighting.get(pos)
        opacity = device_opacity.get(pos, 1)
        outline = outline_strength(light, emphasized=pos == interaction or sprite in ACTIVE_DEVICES)
        style = {"outline": outline * opacity, "lighting": light, "opacity": opacity}
        device_size = size * device_scales.get(pos, .82)
        if pos in level.gates:
            if direction := level.hinged_gates.get(pos):
                wood = view.field_art.image("fieldwork_v1/door_wood.png")
                draw_hinged_gate(art, wood, sx, sy, size, gate_openings[pos], direction, materials)
            else:
                art.draw_gate(sx, sy, size * .96, gate_openings[pos], gate_angles[pos], lighting=light,
                              frame_depth=.76 if compact_scale else 1, opacity=opacity)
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
            if compact_scale and pos in worker_destinations and pressure == 0:
                sprite = "replay_seal"
            art.draw(sprites.get(sprite, sprite), sx, sy, device_size, **style)
            if 0 < pressure < 1:
                art.draw(sprites.get("plate_up", "plate_up"), sx, sy - size * .054 * pressure,
                         device_size, opacity=opacity * (1 - pressure), inset=(.17, .17), lighting=light)
            view.draw_plate_contact(board, pos, now)
        elif pos in level.sources:
            art.draw(asset, sx, sy, device_size, angle=SOURCE_ANGLES[level.sources[pos]], **style)
        elif pos in state.soldiers:
            art.draw(sprites.get("post_empty", "post_empty"), sx, sy, size * .79, **style)
            if view.work_feedback.contacted(pos, "deploy", now):
                art.draw(asset, sx, sy, size * .72, height_scale=view.work_feedback.soldier_height(pos, now),
                         lighting=light, opacity=opacity)
        elif sprite == "lever_on":
            progress = view.work_feedback.progress(pos, "lever", now)
            lever = asset if view.work_feedback.contacted(pos, "lever", now) else sprites["lever_off"]
            art.draw(lever, sx, sy, size * .82, height_scale=1 - .11 * sin(pi * progress), **style)
        elif pos in outlets:
            art.draw("depth_chute_outlet", sx + size * .09, sy, size * .70,
                     angle=-pi / 2, **style)
        else:
            if pos in level.benches:
                asset = sprites["bench_bone" if view.bench_shows_bones(game, pos, now) else "bench_empty"]
            elif sprite in ("trap_installed", "trap_active") and not view.work_feedback.contacted(pos, "install", now):
                asset = sprites["trap_broken"]
            elif sprite == "trap_active" and not view.work_feedback.contacted(pos, "trap", now):
                asset = sprites["trap_installed"]
            art.draw(asset, sx, sy, device_size, **style)
        if sprite == "trap_active" and view.work_feedback.contacted(pos, "trap", now):
            trap_motion(sx, sy + size * .35, half, now)
        if sprite == "replay_seal" and color == TEAL:
            p.draw_circle(sx, sy, round(size * .42), *TEAL, filled=False)

    for origin, pos in state.replay_workers.items():
        if section and pos not in section.devices:
            continue
        if state.echo is None or state.echo.origin != origin:
            sx, sy = board.screen(pos)
            draw_skeleton_worker(art, game, origin, view.echo_motion, sx, sy + size * .04, size * .75, now)

    echo_pose = view.echo_motion.pose(game, now)
    if echo_pose and (not section or state.echo.position in section.devices):
        position, direction = echo_pose
        sx, sy = board.screen(position)
        p.draw_circle(sx, sy, round(size * .33), *ECHO_COLOR)
        if state.echo.origin in state.replay_workers:
            draw_skeleton_worker(art, game, state.echo.origin, view.echo_motion, sx, sy + size * .04, size * .75, now,
                                 sprite=view.echo_motion.skeleton_sprite(now))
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
    for pos, (position, height) in rubble.items():
        sx, sy = board.screen(position)
        view.draw_rubble_scrape(board, pos, position, now)
        art.draw(sprites.get("rubble", "rubble"), sx, sy + min(height, 24) * size / 256,
                 size * .74, outline=outline_strength(None, emphasized=pos == hovered))

    px, py = board.screen(player)
    p.draw_circle(px, py, round(size * .38), *TEAL)
    view.draw_foot_contact(board, now)
    dx, dy = view.worker_foot_offset(board, now)
    px, py = px + dx, py + dy
    facing = FACINGS[view.facing]
    body_size = size * .75
    tired = view.fatigue(game)
    feet = px, py - body_size / 2
    paper = None
    if blueprint_gesture is not None:
        facing = "down"
        pose, bounds, opacity = blueprint_pose(blueprint_gesture, body_size, feet, top_down=True)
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
    for part, dx, dy, rows in pose.layers(True):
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

    view.chute_feedback.draw(board, now, top_down=True)
    view.work_feedback.draw(board, now)
    draw_echo_turn(game, board, view.echo_motion, now, visible=section.floor if section else None)
    for start, end in beam_segments:
        x1, y1 = board.screen(start)
        x2, y2 = board.screen(end)
        length = max(1, hypot(x2 - x1, y2 - y1))
        nx, ny = (y1 - y2) / length, (x2 - x1) / length
        for offset, color in ((-1, VIOLET), (0, (247, 202, 255)), (1, VIOLET)):
            p.draw_line(x1 + nx * offset, y1 + ny * offset, x2 + nx * offset, y2 + ny * offset, *color)
    beam_contacts(board, rubble_contacts, now)
    for pos, position in mirror_positions.items():
        draw_mirror(*board.screen(position), size, rotations[pos], span=.36 if compact_scale else .41,
                    opacity=device_opacity.get(pos, 1))
        view.draw_mirror_stop(board, pos, board.screen(position), now)
    for pos in powered:
        progress = view.receiver_feedback.progress(game, pos, now)
        sx, sy = board.screen(pos)
        if progress < 1:
            p.draw_circle(sx, sy, max(2, round(size * (.26 + progress * .16))), *VIOLET, filled=False)

    if preview or paper is not None:
        return paper
    if level.paint_plates:
        if section:
            view.circuit_feedback.draw(game, board, view.field_art, now, visible=section.floor)
        else:
            view.draw_circuits(game, board)
    details = {pos: (label, color) for pos, (_, label, color) in entries.items()}
    if level.sources:
        details.update({pos: ("차광 블록", GOLD) for pos in rubble})
    visible_markers = None
    if compact_scale:
        x, y = state.player
        visible_markers = revealed | {(x + dx, y + dy) for dx in range(-2, 3)
                                       for dy in range(-2, 3) if abs(dx) + abs(dy) <= 2}
    if section:
        visible_markers &= section.devices
    view.interaction_markers(game, board, visible=visible_markers)
    draw_device_links(board, links, focused, hovered, show_resting=not compact_scale,
                      visible=section.devices if section else None)
    if view.show_coordinates:
        view.coordinate_overlay(level, board, visible=section.floor if section else None)
    tooltip_avoid = [(x - half, y - half, x + half, y + half)
                     for x, y in (board.screen(pos) for pos in focused_cells)]
    view.hover_device_hint(game, details, avoid=tooltip_avoid, visible=section.floor if section else None)
    view.action_badge(game)
