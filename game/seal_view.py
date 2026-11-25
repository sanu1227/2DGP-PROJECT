"""수리공이 선 칸에서 돌을 바라보는 원근 투영과 인장 점검 화면."""

from contextlib import ExitStack
from ctypes import byref, c_float, c_int
from dataclasses import dataclass
from functools import cached_property, lru_cache
from math import cos, hypot, sin, tau

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.drain_view import draw_mechanism
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS
from game.play_effects import alpha_blend
from game.scenery import texture_tint
from game.seal_controls import HEADINGS, nearest_heading
from game.seals import inspection_prompt, scene_condition
from game.topdown import STAGE_THEMES, TopDownArt
from game.topdown_terrain import materials_for, radial_layer


EYE = 1.19
WORKBENCH_TOP = .86
NEAR = .13
HORIZON = HEIGHT * .53
FOCAL = HEIGHT * .82
INK = (235, 235, 218)
GOLD = (238, 188, 112)
TEAL = (128, 223, 185)
MUTED = (164, 183, 173)
PANEL = (23, 34, 37)
STONE = {
    "stage_01": (125, 104, 84),
    "stage_02": (110, 96, 134),
    "stage_03": (82, 109, 129),
    "stage_04": (103, 117, 124),
    "stage_05": (94, 124, 96),
    "stage_06": (82, 115, 134),
    "stage_07": (80, 125, 116),
    "stage_08": (125, 86, 84),
}
LIGHT = {
    "stage_01": (236, 165, 97),
    "stage_02": (202, 157, 204),
    "stage_03": (121, 187, 222),
    "stage_04": (177, 203, 213),
    "stage_05": (163, 206, 139),
    "stage_06": (132, 193, 224),
    "stage_07": (154, 215, 188),
    "stage_08": (233, 132, 89),
}
LOOK_NAMES = {"up": "북", "down": "남", "left": "서", "right": "동"}
ENTER_BUTTON = Button("inspect", "F  1인칭 점검", (679, 5, 921, 45))
DRAIN_ENTER = Button("repair", "F  배수구 살펴보기", ENTER_BUTTON.bounds)
CONDUIT_ENTER = Button("inspect", "F  벽 살펴보기", ENTER_BUTTON.bounds)
RESTORE_BUTTON = Button("restore", "E  인장 복구", (1140, 48, 1334, 99))
CONDUIT_MARK = Button("discover", "E  도면에 표시", RESTORE_BUTTON.bounds)
RETURN_BUTTON = Button("return", "F  탑다운", (1350, 48, 1538, 99))
TURN_BUTTONS = (
    (Button("turn_left", "왼쪽", (24, HEIGHT // 2 - 52, 100, HEIGHT // 2 + 52)), -1),
    (Button("turn_right", "오른쪽", (WIDTH - 100, HEIGHT // 2 - 52, WIDTH - 24, HEIGHT // 2 + 52)), 1),
)
DRAIN_ORIGIN = (188, 100)
DRAIN_SCALE = 1.7
BRASS = (185, 126, 63)
BRASS_RIM = (235, 178, 95)
PIPE_MOUTH = (42, 34, 26)
TWO_PARTS = (
    ((0, .21), (-.154, .111), (-.163, -.068), (0, -.21)),
    ((0, .21), (.154, .111), (.163, -.068), (0, -.21)),
)
THREE_PARTS = (
    ((-.062, .169), (-.178, .092), (-.174, -.092), (-.062, -.174)),
    ((-.062, .169), (0, .228), (.062, .169), None, (-.062, -.174), (0, -.227), (.062, -.174)),
    ((.062, .169), (.178, .092), (.174, -.092), (.062, -.174)),
)
ENGRAVINGS = {
    "stage_01": (((-.081, .042), (0, .113), (0, -.082)),
                 ((.081, .042), (0, .113), None, (0, -.082), (.049, -.082))),
    "stage_02": (((0, .096), (-.069, .023), (0, -.102)),
                 ((0, .096), (.069, .023), (0, -.102), None, (.086, .012), (.099, -.022))),
    "stage_03": (((-.085, .053), (-.029, .034), (0, .005), (0, -.086), (-.085, -.066), (-.085, .053)),
                 ((.085, .053), (.029, .034), (0, .005), None, (0, -.086), (.085, -.066), (.085, .053))),
    "stage_04": (((-.073, .089), (-.073, -.074), None, (-.104, -.034), (0, -.034)),
                 ((.073, .089), (.073, -.074), None, (0, -.034), (.104, -.034))),
    "stage_05": (((-.105, .015), (-.057, .069), (0, .020), None, (-.094, -.064), (0, -.093)),
                 ((0, .020), (.052, -.026), (.103, .034), None, (0, -.093), (.095, -.065))),
    "stage_06": (((0, .128), (-.062, .013), (0, .013), None, (0, -.048), (-.036, -.135)),
                 ((0, .013), (.06, .013), (0, -.048))),
    "stage_07": (((0, .09), (-.074, .044), (-.05, -.001), (0, -.024), (0, -.112)),
                 ((0, .09), (.074, .044), (.05, -.001), (0, -.024), None, (0, -.109), (.055, -.109))),
    "stage_08": (((-.062, -.030), (-.091, .057), (-.062, .029)),
                 ((-.062, .029), (-.028, .008), (0, .089), (.028, .008), (.062, .029),
                  None, (-.062, -.030), (.062, -.030)),
                 ((.062, .029), (.091, .057), (.062, -.030))),
}
UV_QUAD = ((0, 1), (1, 1), (1, 0), (0, 0))


@dataclass(frozen=True)
class Camera:
    position: tuple[int, int]
    yaw: float
    pitch: float = 0
    focal: float = FOCAL

    @cached_property
    def basis(self):
        return cos(self.yaw), sin(self.yaw), cos(self.pitch), sin(self.pitch)

    def space(self, point):
        x, y, h = point
        x -= self.position[0]
        y -= self.position[1]
        yaw_cos, yaw_sin, pitch_cos, pitch_sin = self.basis
        lateral, forward = yaw_cos * x + yaw_sin * y, yaw_sin * x - yaw_cos * y
        eye_height = h - EYE
        return (lateral, pitch_cos * eye_height - pitch_sin * forward,
                pitch_sin * eye_height + pitch_cos * forward)

    def screen(self, point):
        x, h, z = point[:3]
        return WIDTH / 2 + self.focal * x / z, HORIZON + self.focal * h / z


def clip_near(points):
    visible = []
    for first, second in zip(points, points[1:] + points[:1]):
        a, b = first[2], second[2]
        if a >= NEAR:
            visible.append(first)
        if (a >= NEAR) != (b >= NEAR):
            t = (NEAR - a) / (b - a)
            visible.append(tuple(NEAR if i == 2 else value + t * (end - value)
                                 for i, (value, end) in enumerate(zip(first, second))))
    return visible


def tint(color, scale):
    return tuple(round(component * scale) for component in color)


@lru_cache(maxsize=10)
def triangle_fan(count):
    indices = [vertex for index in range(1, count - 1) for vertex in (0, index, index + 1)]
    return (c_int * len(indices))(*indices)


def polygon(points, color, texture=None, uv=None, *, alpha=255):
    shade = p.SDL_Color(*color, alpha)
    mesh = (p.SDL_Vertex * len(points))()
    for index, (x, y) in enumerate(points):
        coord = p.SDL_FPoint(*uv[index]) if uv else p.SDL_FPoint()
        mesh[index] = p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - 1 - y), shade, coord)
    indices = triangle_fan(len(points))
    p.SDL_RenderGeometry(p.renderer, texture, mesh, len(mesh), indices, len(indices))


@dataclass(frozen=True)
class Face:
    depth: float
    points: list
    color: tuple
    material: str | None
    uv: tuple
    piece: tuple | None


def surface(camera, points, color, *, material=None, uv=UV_QUAD, piece=None):
    current = clip_near([(*camera.space(point), *texel) for point, texel in zip(points, uv)]
                        if material else [camera.space(point) for point in points])
    if len(current) < 3:
        return None
    projected = [camera.screen(point) for point in current]
    xs, ys = zip(*projected)
    if max(xs) < 0 or min(xs) >= WIDTH or max(ys) < 0 or min(ys) >= HEIGHT:
        return None
    depth = sum(point[2] for point in current) / len(current)
    return Face(depth, projected, color, material,
                tuple(point[3:] for point in current) if material else (), piece)


def rectangle(left, top, right, bottom, h):
    return [(left, top, h), (right, top, h), (right, bottom, h), (left, bottom, h)]


def wall_face(a, b, low, high):
    return [(*a, low), (*b, low), (*b, high), (*a, high)]


def prism(camera, bounds, top, color, *, bottom=0):
    x0, y0, x1, y1 = bounds
    x, y = camera.position
    if x < x0:
        yield wall_face((x0, y0), (x0, y1), bottom, top), tint(color, .76)
    if x > x1:
        yield wall_face((x1, y0), (x1, y1), bottom, top), tint(color, .82)
    if y < y0:
        yield wall_face((x0, y0), (x1, y0), bottom, top), tint(color, .88)
    if y > y1:
        yield wall_face((x0, y1), (x1, y1), bottom, top), tint(color, .92)
    if EYE > top:
        yield rectangle(x0, y0, x1, y1, top), color
    if EYE < bottom:
        yield rectangle(x0, y0, x1, y1, bottom), tint(color, .64)


def masonry(camera, x, y, walls):
    px, py = camera.position
    for dx, dy in DIRECTIONS.values():
        if (x + dx, y + dy) in walls or (px - x) * dx + (py - y) * dy <= .5:
            continue
        # 원근 왜곡이 큰 벽면은 세로·가로로 나눠 색과 텍스처 좌표를 함께 보간한다.
        cx, cy = x + dx * .5, y + dy * .5
        shade = (217, 216, 215) if dx else (241, 237, 231)
        for i in range(2):
            u0, u1 = i / 2, (i + 1) / 2
            a = cx + (u0 - .5) * dy, cy - (u0 - .5) * dx
            b = cx + (u1 - .5) * dy, cy - (u1 - .5) * dx
            for j in range(4):
                v0, v1 = j / 4, (j + 1) / 4
                uv = ((u0, 1 - v0), (u1, 1 - v0), (u1, 1 - v1), (u0, 1 - v1))
                face = surface(camera, wall_face(a, b, 2.48 * v0, 2.48 * v1), shade, material="wall", uv=uv)
                if face:
                    yield face


def material_at(level, state):
    for x, y in state.rubble:
        yield (x - .32, y - .32, x + .32, y + .32), .97, (112, 115, 103)
    for x, y in set(state.soldiers) | set(state.replay_workers.values()):
        yield (x - .19, y - .16, x + .19, y + .16), 1.33, (139, 142, 117)
        yield (x - .13, y - .13, x + .13, y + .13), 1.64, (186, 177, 148)
    for x, y in level.sources.keys() | level.receivers | level.mirrors:
        yield (x - .21, y - .21, x + .21, y + .21), .72, (98, 129, 130)
    for x, y in level.benches:
        yield (x - .30, y - .30, x + .30, y + .30), .72, (79, 62, 48)
        yield (x - .39, y - .39, x + .39, y + .39), WORKBENCH_TOP, (135, 101, 70), .70
    if level.id == "stage_02" and (8, 2) in state.items:
        # 석관은 문양 아래에서 두 원근 평면의 높이를 비교할 기준이 된다.
        yield (7.60, 1.66, 8.30, 2.34), .66, (116, 102, 128)
        yield (7.57, 1.62, 8.34, 2.38), .84, (146, 129, 157)
    elif level.id == "stage_08":
        # 등받이는 중앙 조각 뒤에 두고, 뒤쪽 벽을 향한 시야를 양옆에 남긴다.
        yield (8.66, 6.63, 9.34, 7.05), .52, (123, 82, 75)
        yield (8.93, 6.62, 9.07, 6.79), 1.93, (161, 106, 83)
        yield (8.66, 6.64, 8.77, 7.03), .78, (145, 100, 82)
        yield (9.23, 6.64, 9.34, 7.03), .78, (145, 100, 82)


def gate_material(game):
    for (x, y) in game.level.gates:
        horizontal = (x - 1, y) in game.level.walls and (x + 1, y) in game.level.walls
        opened = game.gate_status((x, y)) == "open"
        color = (96, 113, 113)
        offsets = (-.43, .43) if opened else (-.43, -.285, .285, .43)
        for offset in offsets:
            if horizontal:
                bounds = (x + offset - .032, y - .075, x + offset + .032, y + .075)
            else:
                bounds = (x - .075, y + offset - .032, x + .075, y + offset + .032)
            yield bounds, 2.38, color
        if horizontal:
            bounds = (x - .46, y - .095, x + .46, y + .095)
        else:
            bounds = (x - .095, y - .46, x + .095, y + .46)
        yield bounds, 2.42, color, 2.23 if opened else 2.06
        if not opened:
            yield bounds, .54, color, .46


def conduit_bounds(port, wall, near, far, half_width):
    x, y = port
    dx, dy = wall[0] - x, wall[1] - y
    a, b = (x + near * dx, y + near * dy), (x + far * dx, y + far * dy)
    return (min(a[0], b[0]) - abs(dy) * half_width,
            min(a[1], b[1]) - abs(dx) * half_width,
            max(a[0], b[0]) + abs(dy) * half_width,
            max(a[1], b[1]) + abs(dx) * half_width)


def conduit_parts(port, wall):
    yield conduit_bounds(port, wall, .38, .52, .115), 1.16, BRASS, .93
    yield conduit_bounds(port, wall, .34, .40, .145), 1.19, BRASS_RIM, .90
    yield conduit_bounds(port, wall, .334, .35, .096), 1.14, PIPE_MOUTH, .95


def conduit_faces(camera, port, wall):
    x, y = port
    dx, dy = wall[0] - x, wall[1] - y
    angles = [index * tau / 12 for index in range(12)]

    def ring(depth, radius):
        return [(x + depth * dx - radius * dy * cos(angle),
                 y + depth * dy + radius * dx * cos(angle),
                 1.10 + radius * sin(angle)) for angle in angles]

    base, rim = ring(.502, .14), ring(.36, .117)
    for index, angle in enumerate(angles):
        next_index = (index + 1) % len(angles)
        face = surface(camera, (base[index], base[next_index], rim[next_index], rim[index]),
                       tint(BRASS, .76 + .20 * sin(angle)))
        if face:
            yield face
    for depth, radius, color in ((.35, .135, BRASS_RIM), (.345, .091, BRASS), (.34, .076, PIPE_MOUTH)):
        if face := surface(camera, ring(depth, radius), color):
            yield face


def world_faces(camera, game):
    level, state = game.level, game.state
    for y in range(level.height):
        for x in range(level.width):
            if abs(x - state.player[0]) > 6 or abs(y - state.player[1]) > 6:
                continue
            bounds = (x - .5, y - .5, x + .5, y + .5)
            if (x, y) in level.walls:
                yield from masonry(camera, x, y, level.walls)
            else:
                shade = 177 if (x + y) % 2 else 188
                if face := surface(camera, rectangle(*bounds, 0), (shade, shade, shade), material="floor"):
                    yield face
                if face := surface(camera, rectangle(*bounds, 2.48), (91, 91, 90), material="floor"):
                    yield face
    furniture = (*material_at(level, state), *gate_material(game))
    for bounds, top, color, *bottom in furniture:
        for points, shade in prism(camera, bounds, top, color, bottom=bottom[0] if bottom else 0):
            if face := surface(camera, points, shade):
                yield face
    for port, wall in level.conduit_ports.items():
        yield from conduit_faces(camera, port, wall)


def anchor(line, depth, u, v, offset=(0, 0)):
    dx, dy = DIRECTIONS[line.direction]
    px, py = line.cell
    return (px + depth * (dx - u * dy) + offset[0],
            py + depth * (dy + u * dx) + offset[1],
            EYE + depth * v)


def engraving_stroke(a, b, half_width, color):
    x, y = a
    u, v = b
    length = hypot(u - x, v - y)
    if length < .1:
        return
    nx = (v - y) * half_width / length
    ny = (x - u) * half_width / length
    polygon([(x - nx, y - ny), (u - nx, v - ny), (u + nx, v + ny), (x + nx, y + ny)], color)


def draw_piece(camera, sightline, depth, path, color, offset):
    for first, second in zip(path, path[1:]):
        if first is None or second is None:
            continue
        a, b = (camera.space(anchor(sightline, depth, *point, offset)) for point in (first, second))
        if min(a[2], b[2]) < NEAR:
            continue
        start, end = camera.screen(a), camera.screen(b)
        engraving_stroke(start, end, 4.1, tint(color, .37))
        engraving_stroke(start, end, 2.0, color)


def fragment_faces(camera, game, ready):
    seal, state = game.level.seal, game.state
    for sightline in seal.sightlines:
        if len(sightline.depths) == 3:
            shapes = THREE_PARTS
        else:
            shapes = TWO_PARTS
        problem = scene_condition(game, sightline)
        for index, (depth, path) in enumerate(zip(sightline.depths, shapes)):
            if any(game.gate_status(door) != "open" for door in seal.doors[:index + 1]):
                continue
            scale = seal.glyph_scale
            details = ENGRAVINGS[game.level.id]
            if len(details) == len(shapes):
                path += (None,) + details[index]
            path = tuple((point[0] * scale, point[1] * scale) if point else None for point in path)
            offset = (0, 0)
            if index == 0 and seal.slab and seal.slab not in state.rubble:
                offset = (-1, 0)
            if seal.worker and index != 0 and len(shapes) == 2:
                station, destination = seal.worker
                x, y = state.replay_workers[station]
                offset = (x - destination[0], y - destination[1])
            points = [point for point in path if point is not None]
            left = min(point[0] for point in points) - (.035 if not index else .004) * scale
            right = max(point[0] for point in points) + (.035 if index == len(shapes) - 1 else .004) * scale
            bottom = min(point[1] for point in points) - .041 * scale
            top = max(point[1] for point in points) + .041 * scale
            cut = .013 * scale
            frame = [(left + cut, bottom), (right - cut, bottom), (right, bottom + cut), (right, top - cut),
                     (right - cut, top), (left + cut, top), (left, top - cut), (left, bottom + cut)]
            color = TEAL if ready and sightline.cell == state.player else GOLD
            if problem and index:
                color = tint(GOLD, .44)
            if face := surface(camera, [anchor(sightline, depth, *point, offset) for point in frame],
                               (52, 55, 53), piece=(sightline, depth, path, color, offset)):
                yield face


def draw_marks(view, game):
    projection = view.play_projection(game)
    section = view.work_section(game)
    for port, wall in game.level.conduit_ports.items():
        if section and port not in section.floor:
            continue
        for (left, top, right, bottom), _, color, _ in conduit_parts(port, wall):
            polygon([projection.screen(point) for point in
                     ((left, top), (right, top), (right, bottom), (left, bottom))], color)
    seal = game.level.seal
    if not seal or game.state.seal_restored:
        return
    for cell in seal.marks:
        if section and cell not in section.painted_floor:
            continue
        x, y = projection.screen(cell)
        y -= projection.half_height * .58
        size = min(15, projection.half_width * .26)
        points = [(x - size, y), (x, y + size * .56), (x + size, y), (x, y - size * .56)]
        active = game.state.player == cell
        polygon(points, PANEL)
        for a, b in zip(points, points[1:] + points[:1]):
            p.draw_line(*a, *b, *(TEAL if active else GOLD))
        if active:
            view.centered(x, y, "F", 16, TEAL)


def draw_button(view, button, pointer, *, active=True):
    hovered = active and pointer is not None and button.contains(pointer)
    fill = (52, 83, 75) if hovered else (33, 51, 53)
    edge = TEAL if active else (62, 77, 76)
    bevel(button.bounds, fill if active else PANEL, edge)
    left, bottom, right, top = button.bounds
    view.centered((left + right) / 2, (bottom + top) / 2, button.label, 18, INK if active else MUTED)


def draw_ready_frame(camera, sightline, scale):
    rectangle = ((-.213, -.24), (-.213, .24), (.213, .24), (.213, -.24))
    corners = [camera.screen(camera.space(anchor(sightline, sightline.depths[0], u * scale, v * scale)))
               for u, v in rectangle]
    for index, (x, y) in enumerate(corners):
        for neighbor in (corners[index - 1], corners[(index + 1) % len(corners)]):
            p.draw_line(x, y, x + (neighbor[0] - x) * .10, y + (neighbor[1] - y) * .10, *TEAL)


def texture_regions(view, stage):
    if view.topdown_art is None:
        view.topdown_art = TopDownArt()
    materials = materials_for(STAGE_THEMES[stage])
    regions = {}
    for name, sprite in (("floor", materials.floor), ("wall", materials.face)):
        atlas, (x, y, w, h) = view.topdown_art.region(sprite)
        # 샘플이 이웃 타일까지 번지지 않도록 텍셀 가장자리를 안쪽으로 당긴다.
        regions[name] = (atlas.texture, (x + 1) / atlas.w, (y + 1) / atlas.h,
                         (w - 2) / atlas.w, (h - 2) / atlas.h)
    return regions


def draw_surfaces(camera, view, game, ready, *, show_seals):
    regions = texture_regions(view, game.level.id)
    faces = list(world_faces(camera, game))
    if show_seals:
        faces.extend(fragment_faces(camera, game, ready))
    with ExitStack() as stack:
        for texture in {id(region[0]): region[0] for region in regions.values()}.values():
            stack.enter_context(texture_tint(texture, (255, 255, 255)))
        for face in sorted(faces, key=lambda item: -item.depth):
            fog = max(.42, 1 - face.depth * .089)
            if face.material:
                texture, left, top, width, height = regions[face.material]
                uv = [(left + u * width, top + v * height) for u, v in face.uv]
                polygon(face.points, tint(face.color, fog), texture, uv)
            else:
                polygon(face.points, tint(face.color, fog))
                for a, b in zip(face.points, face.points[1:] + face.points[:1]):
                    p.draw_line(*a, *b, *tint((155, 129, 93) if face.piece else face.color, fog * .73))
            if face.piece:
                draw_piece(camera, *face.piece)


def light_scene(stage):
    with alpha_blend():
        radial_layer(WIDTH / 2, HORIZON, WIDTH * .64, HEIGHT * .74, LIGHT[stage], 34)
        for x in (0, WIDTH):
            for y in (0, HEIGHT):
                radial_layer(x, y, WIDTH * .53, HEIGHT * .57, (8, 17, 21), 174)


class SealBackdrop:
    """고정된 시야를 재사용하고 소프트웨어에서는 배경만 축소 렌더링한다."""

    def __init__(self):
        self.texture = None
        self.initialized = False
        self.scale = 1
        self.state = None
        self.pose = None

    def close(self):
        if self.texture:
            p.SDL_DestroyTexture(self.texture)
            self.texture = None
        self.state = None
        self.pose = None

    def draw(self, camera, view, game, ready, *, show_seals=True):
        if not self.initialized:
            self.initialize()
        if not self.texture:
            self.paint(camera, view, game, ready, show_seals)
            return
        pose = (game.level.id, camera.position, round(camera.yaw, 4), round(camera.pitch, 4),
                camera.focal, ready, show_seals)
        if self.state is not game.state or self.pose != pose:
            previous = p.SDL_GetRenderTarget(p.renderer)
            sx, sy = c_float(), c_float()
            p.SDL_RenderGetScale(p.renderer, byref(sx), byref(sy))
            if p.SDL_SetRenderTarget(p.renderer, self.texture) < 0:
                self.close()
                self.paint(camera, view, game, ready, show_seals)
                return
            try:
                p.SDL_RenderSetScale(p.renderer, self.scale, self.scale)
                self.paint(camera, view, game, ready, show_seals)
            finally:
                p.SDL_SetRenderTarget(p.renderer, previous)
                p.SDL_RenderSetScale(p.renderer, sx.value, sy.value)
            self.state, self.pose = game.state, pose
        p.SDL_RenderCopy(p.renderer, self.texture, None, None)

    def initialize(self):
        self.initialized = True
        renderer = p.SDL_RendererInfo()
        if p.SDL_GetRendererInfo(p.renderer, byref(renderer)) == 0 and renderer.flags & p.SDL_RENDERER_SOFTWARE:
            self.scale = .5
        self.texture = p.SDL_CreateTexture(p.renderer, p.SDL_PIXELFORMAT_RGBA8888, p.SDL_TEXTUREACCESS_TARGET,
                                           round(WIDTH * self.scale), round(HEIGHT * self.scale))
        if self.texture:
            p.SDL_SetTextureScaleMode(self.texture, p.SDL_ScaleModeLinear)

    @staticmethod
    def paint(camera, view, game, ready, show_seals):
        stone = STONE[game.level.id]
        p.draw_rectangle(0, 0, WIDTH - 1, HEIGHT - 1, 18, 27, 31, filled=True)
        p.draw_rectangle(0, 0, WIDTH - 1, HORIZON, *tint(stone, .32), filled=True)
        draw_surfaces(camera, view, game, ready, show_seals=show_seals)
        light_scene(game.level.id)


def draw_seal_view(view, game, look):
    conduit = game.conduit_at()
    camera = Camera(game.state.player, look.yaw, focal=FOCAL * .57 if conduit else FOCAL)
    ready, notice = inspection_prompt(game, look.direction)
    view.seal_backdrop.draw(camera, view, game, ready, show_seals=conduit is None)

    p.draw_rectangle(36, HEIGHT - 105, 435, HEIGHT - 30, *PANEL, filled=True)
    view.text(56, HEIGHT - 51, f"1인칭 점검   ·   {LOOK_NAMES[nearest_heading(look.yaw)]}쪽", 18, GOLD)
    view.text(56, HEIGHT - 82, "황동 배선관" if conduit else f"{game.level.seal.name} 인장", 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(56, 87, "화면 양옆 화살표  90° 회전", 18, MUTED)
    view.text(56, 51, "시선이 맞으면 확인할게요." if look.pending_until is not None else notice,
              22, TEAL if ready else INK)
    draw_button(view, CONDUIT_MARK if conduit else RESTORE_BUTTON, look.pointer, active=ready)
    draw_button(view, RETURN_BUTTON, look.pointer)
    for button, step in TURN_BUTTONS:
        left, bottom, right, top = button.bounds
        x, y = (left + right) / 2, (bottom + top) / 2
        hovered = look.pointer and button.contains(look.pointer)
        tip = (x + 13 * step, y)
        base_top = (x - 10 * step, y + 17)
        base_bottom = (x - 10 * step, y - 17)
        polygon((tip, base_top, base_bottom), TEAL if hovered else PANEL)
        for start, end in ((tip, base_top), (base_top, base_bottom), (base_bottom, tip)):
            p.draw_line(*start, *end, *(TEAL if hovered else INK))
    if ready and not conduit:
        sightline = next(line for line in game.level.seal.sightlines if line.cell == game.state.player)
        draw_ready_frame(camera, sightline, game.level.seal.glyph_scale)


def drain_pointer(point):
    return ((point[0] - DRAIN_ORIGIN[0]) / DRAIN_SCALE,
            (point[1] - DRAIN_ORIGIN[1]) / DRAIN_SCALE)


def draw_drain_repair(view, game, repair, blocker):
    line = game.level.seal.sightlines[0]
    camera = Camera(game.state.player, HEADINGS[line.direction])
    view.seal_backdrop.draw(camera, view, game, False, show_seals=False)
    draw_mechanism(repair, origin=DRAIN_ORIGIN, scale=DRAIN_SCALE)
    p.draw_rectangle(36, HEIGHT - 103, 410, HEIGHT - 30, *PANEL, filled=True)
    view.text(56, HEIGHT - 67, "배수구 내부", 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(56, 70, repair.notice(blocker), 22, TEAL if repair.done else INK)
    draw_button(view, RETURN_BUTTON, view.mouse_position)
