"""수리공이 선 칸에서 둘러보는 1인칭 벽 점검 화면."""

from contextlib import ExitStack
from ctypes import byref, c_float, c_int
from dataclasses import dataclass
from functools import cached_property, lru_cache
from math import ceil, cos, hypot, sin, tau

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.gate_art import gate_art, gate_axis, gate_jambs, stone_gate_leaves, uses_stone_gateways
from game.layout import HEIGHT, WIDTH
from game.inspection_controls import CONDUIT_RIM_SECONDS
from game.levels import DIRECTIONS
from game.magic import mirror_output
from game.model import ITEM_NAMES
from game.optics import trace_display_magic
from game.play_effects import alpha_blend
from game.scenery import texture_tint
from game.topdown import STAGE_THEMES, TopDownArt
from game.topdown_terrain import materials_for, radial_layer
from game.wall_lever import housing, rotating_handle, visible_faces as visible_lever_faces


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
    "practice": (125, 104, 84),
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
    "practice": (236, 165, 97),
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
LOOK_ENTER = Button("inspect", "F  벽 살펴보기", (679, 5, 921, 45))
LOOK_MIRROR = Button("inspect", "F  거울 살펴보기", LOOK_ENTER.bounds)
RETURN_BUTTON = Button("return", "F  방으로 돌아가기", (1350, 48, 1538, 99))
TURN_BUTTONS = (
    (Button("turn_left", "왼쪽", (24, HEIGHT // 2 - 52, 100, HEIGHT // 2 + 52)), -1),
    (Button("turn_right", "오른쪽", (WIDTH - 100, HEIGHT // 2 - 52, WIDTH - 24, HEIGHT // 2 + 52)), 1),
)
BRASS = (185, 126, 63)
BRASS_RIM = (235, 178, 95)
PIPE_MOUTH = (42, 34, 26)
UV_QUAD = ((0, 1), (1, 1), (1, 0), (0, 0))
INSPECTION_BEAM_HEIGHT = 1.22


@dataclass(frozen=True)
class Camera:
    position: tuple[float, float]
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


def polygon(points, color, texture=None, uv=None, *, alpha=255, vertex_colors=()):
    shade = p.SDL_Color(*color, alpha)
    mesh = (p.SDL_Vertex * len(points))()
    for index, (x, y) in enumerate(points):
        coord = p.SDL_FPoint(*uv[index]) if uv else p.SDL_FPoint()
        vertex_shade = p.SDL_Color(*vertex_colors[index]) if vertex_colors else shade
        mesh[index] = p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - 1 - y), vertex_shade, coord)
    indices = triangle_fan(len(points))
    p.SDL_RenderGeometry(p.renderer, texture, mesh, len(mesh), indices, len(indices))


@dataclass(frozen=True)
class Face:
    depth: float
    points: list
    color: tuple
    material: str | None
    uv: tuple
    outline: bool
    vertex_colors: tuple = ()


def surface(camera, points, color, *, material=None, uv=UV_QUAD, outline=True, vertex_colors=()):
    vertices = [camera.space(point) for point in points]
    if material:
        vertices = [(*point, *texel) for point, texel in zip(vertices, uv)]
    if vertex_colors:
        vertices = [(*point, *rgba) for point, rgba in zip(vertices, vertex_colors)]
    current = clip_near(vertices)
    if len(current) < 3:
        return None
    projected = [camera.screen(point) for point in current]
    xs, ys = zip(*projected)
    if max(xs) < 0 or min(xs) >= WIDTH or max(ys) < 0 or min(ys) >= HEIGHT:
        return None
    depth = sum(point[2] for point in current) / len(current)
    return Face(depth, projected, color, material,
                tuple(point[3:5] for point in current) if material else (), outline,
                tuple(point[-4:] for point in current) if vertex_colors else ())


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
    for x, y in level.sources.keys() | level.receivers | (level.mirrors - level.inspection_mirrors):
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


def inspection_gate_sprites(level, design):
    if uses_stone_gateways(level):
        return design.stone_sprites
    return design.panel, design.frame


def gate_faces(camera, game):
    level = game.level
    articulated = uses_stone_gateways(level)
    for pos in level.gates:
        x, y = pos
        design = gate_art(level, pos)
        panel_sprite, frame_sprite = inspection_gate_sprites(level, design)
        axis = gate_axis(level, pos)
        horizontal = bool(axis[0])
        near = camera.position[1] < y if horizontal else camera.position[0] < x

        def point(across, depth):
            return (x + across, y + depth) if horizontal else (x + depth, y + across)

        def masonry(start, end, depth, low, high):
            bounds = (*point(start, -depth), *point(end, depth))
            for points, shade in prism(camera, bounds, high, (205, 203, 200), bottom=low):
                if face := surface(camera, points, shade, material="wall", outline=False):
                    yield face

        yield from masonry(-.50, .50, .205, 0, .06)
        for start, end in gate_jambs(level, pos, axis):
            yield from masonry(start, end, .158, 0, 2.46)
        yield from masonry(-.50, .50, .19, 2.23, 2.46)

        closed = game.gate_status(pos) == "closed"
        if articulated:
            for leaf in stone_gate_leaves(design, float(not closed)):
                a, ad = leaf.left
                b, bd = leaf.right
                start = point(a * .388, .12 + ad * .365)
                end = point(b * .388, .12 + bd * .365)
                panel = wall_face(start, end, .058 + 2.16 * leaf.bottom, .058 + 2.16 * leaf.top)
                u0, u1 = leaf.columns
                v0, v1 = leaf.rows
                uv = ((u0, v1), (u1, v1), (u1, v0), (u0, v0))
                if face := surface(camera, panel, (232, 229, 222), material=panel_sprite, uv=uv):
                    yield face
        elif closed:
            depth = -.143 if near else .143
            panel = wall_face(point(-.388, depth), point(.388, depth), .058, 2.22)
            if face := surface(camera, panel, (232, 229, 222), material=panel_sprite):
                yield face

        depth = -.167 if near else .167
        frame = wall_face(point(-.482, depth), point(.482, depth), .06, 2.23)
        if face := surface(camera, frame, (244, 240, 231), material=frame_sprite, outline=False):
            yield face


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


def wall_lever_point(lever, wall):
    x, y = lever
    return x + (wall[0] - x) * .39, y + (wall[1] - y) * .39, 1.173


def wall_lever_world_point(lever, wall, point):
    x, y = lever
    dx, dy = wall[0] - x, wall[1] - y
    side, height, depth = point
    return x + dx * (.5 - depth) - dy * side, y + dy * (.5 - depth) + dx * side, height


def wall_lever_shadows(camera, lever, wall):
    x, y = lever
    dx, dy = wall[0] - x, wall[1] - y
    px, py = camera.position[0] - x, camera.position[1] - y
    if .5 <= dx * px + dy * py:
        return
    color = (10, 13, 16)
    for offset, height, width, radius, opacity in ((.047, 1.097, .349, .297, 104),
                                                    (.02, .927, .315, .102, 121),
                                                    (.02, .48, .051, .47, 103)):
        center = wall_lever_world_point(lever, wall, (offset, height, .018))
        rim = tuple(wall_lever_world_point(lever, wall, (offset + width * cos(angle), height + radius * sin(angle), .018))
                    for angle in (tau * index / 16 for index in range(16)))
        shades = ((*color, opacity), (*color, 0), (*color, 0))
        for left, right in zip(rim, rim[1:] + rim[:1]):
            if face := surface(camera, (center, left, right), color, outline=False, vertex_colors=shades):
                yield face


def project_lever_faces(camera, lever, wall, mesh):
    x, y = lever
    dx, dy = wall[0] - x, wall[1] - y
    px, py = camera.position[0] - x, camera.position[1] - y
    eye = -dy * px + dx * py, EYE, .5 - dx * px - dy * py
    if eye[2] <= 0:
        return
    for mesh_face, colors in visible_lever_faces(eye, mesh):
        points = [wall_lever_world_point(lever, wall, point) for point in mesh_face]
        if face := surface(camera, points, colors[0][:3], outline=False, vertex_colors=colors):
            yield face


@lru_cache(maxsize=12)
def wall_lever_housing_faces(camera, lever, wall, active):
    return tuple(project_lever_faces(camera, lever, wall, housing(active)))


def wall_lever_faces(camera, lever, wall, *, force=0., active=False):
    yield from wall_lever_housing_faces(camera, lever, wall, active)
    yield from project_lever_faces(camera, lever, wall, rotating_handle(force))


def draw_wall_lever(camera, lever, wall, force, active):
    for face in sorted(wall_lever_faces(camera, lever, wall, force=force, active=active), key=lambda item: -item.depth):
        draw_untextured(face, max(.42, 1 - face.depth * .089))


def room_camera(game, look):
    return Camera(game.state.player, look.yaw, pitch=-.07, focal=FOCAL * .69)


def aimed_wall_lever(game, camera):
    px, py = game.state.player
    for lever, wall in game.level.wall_levers.items():
        x, y, depth = camera.space(wall_lever_point(lever, wall))
        if (abs(lever[0] - px) + abs(lever[1] - py) <= 1 and NEAR <= depth <= 1.55
                and abs(x) <= depth * .26 and abs(y) <= depth * .24):
            return lever
    return None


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


def inspection_mirror_faces(camera, cell, rotation):
    x, y = cell
    nx, ny = mirror_output(rotation)

    def point(side, height, depth):
        return x + side * ny + depth * nx, y - side * nx + depth * ny, height

    for bounds, high, color, low in (
        ((x - .24, y - .24, x + .24, y + .24), .15, (91, 92, 84), .01),
        ((x - .083, y - .083, x + .083, y + .083), 1.0, (117, 96, 67), .13),
        ((x - .136, y - .136, x + .136, y + .136), .986, (151, 113, 72), .884),
    ):
        for points, shade in prism(camera, bounds, high, color, bottom=low):
            if face := surface(camera, points, shade, outline=False):
                yield face

    def octagon(width, bottom, top, depth):
        cut = .055
        return tuple(point(side, height, depth) for side, height in (
            (-width + cut, bottom), (width - cut, bottom), (width, bottom + cut), (width, top - cut),
            (width - cut, top), (-width + cut, top), (-width, top - cut), (-width, bottom + cut)))

    front = octagon(.293, .946, 1.493, .046)
    back = octagon(.293, .946, 1.493, -.071)
    eye_in_front = (camera.position[0] - x) * nx + (camera.position[1] - y) * ny >= 0
    for index in range(len(front)):
        following = (index + 1) % len(front)
        if face := surface(camera, (front[index], front[following], back[following], back[index]),
                           tint((154, 111, 65), .72 + .11 * (index % 3)), outline=False):
            yield face
    if face := surface(camera, front if eye_in_front else back, (185, 137, 76) if eye_in_front else (120, 90, 57),
                       outline=False):
        yield face
    if eye_in_front:
        glass = octagon(.246, .99, 1.451, .057)
        shades = ((72, 119, 122, 255),) * 3 + ((188, 232, 225, 255),) * 3 + ((114, 175, 170, 255),) * 2
        if face := surface(camera, glass, (116, 182, 176), vertex_colors=shades, outline=False):
            yield face
        colors = ((233, 253, 233, 80), (233, 253, 233, 80), (233, 253, 233, 0), (233, 253, 233, 0))
        glint = (point(-.215, 1.254, .059), point(.207, 1.394, .059),
                 point(.215, 1.424, .059), point(-.215, 1.287, .059))
        if face := surface(camera, glint, (233, 253, 233), vertex_colors=colors, outline=False):
            yield face
    else:
        plate = octagon(.222, 1.004, 1.439, -.078)
        if face := surface(camera, plate, (72, 78, 80), outline=False):
            yield face


def inspection_beam_faces(camera, segments):
    height = INSPECTION_BEAM_HEIGHT
    for (x, y), (end_x, end_y) in segments:
        dx, dy = end_x - x, end_y - y
        length = hypot(dx, dy)
        if length < .002:
            continue
        parts = ceil(length / .65)
        ux, uy = -dy / length, dx / length
        for index in range(parts):
            a = x + dx * index / parts, y + dy * index / parts
            b = x + dx * (index + 1) / parts, y + dy * (index + 1) / parts
            for width, color, opacity in ((.036, (117, 208, 228), 54), (.009, (191, 246, 239), 155)):
                quads = (((*a, height - width), (*b, height - width), (*b, height + width), (*a, height + width)),
                         ((a[0] - ux * width, a[1] - uy * width, height),
                          (b[0] - ux * width, b[1] - uy * width, height),
                          (b[0] + ux * width, b[1] + uy * width, height),
                          (a[0] + ux * width, a[1] + uy * width, height)))
                for quad in quads:
                    if face := surface(camera, quad, color, vertex_colors=((*color, opacity),) * 4, outline=False):
                        yield face


def world_faces(camera, game, *, roaming=False, working_lever=None, rotations=None):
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
    yield from gate_faces(camera, game)
    furniture = list(material_at(level, state))
    if roaming:
        for lever, wall in level.wall_levers.items():
            yield from wall_lever_shadows(camera, lever, wall)
            if lever != working_lever:
                yield from wall_lever_faces(camera, lever, wall, force=float(state.active), active=state.active)
        if level.inspection_mirrors:
            if rotations is None:
                rotations = state.mirror_rotations
            for mirror in level.inspection_mirrors:
                yield from inspection_mirror_faces(camera, mirror, rotations.get(mirror, 0))
            segments, _ = trace_display_magic(level, state, rotations)
            yield from inspection_beam_faces(camera, segments)
        for x, y in level.traps:
            furniture.append(((x - .38, y - .36, x + .38, y + .36), .035,
                              (136, 79, 56) if state.active else (113, 95, 72)))
    for bounds, top, color, *bottom in furniture:
        for points, shade in prism(camera, bounds, top, color, bottom=bottom[0] if bottom else 0):
            if face := surface(camera, points, shade):
                yield face
    for port, wall in level.conduit_ports.items():
        yield from conduit_faces(camera, port, wall)


def draw_conduit_marks(game, projection, *, visible=None):
    level = game.level
    for port, wall in level.conduit_ports.items():
        if level.id == "stage_01" and port in level.paint_gates:
            continue
        if wall not in game.known_conduits:
            continue
        if visible is not None and port not in visible:
            continue
        for (left, top, right, bottom), _, color, _ in conduit_parts(port, wall):
            polygon([projection.screen(point) for point in
                     ((left, top), (right, top), (right, bottom), (left, bottom))], color)


def draw_button(view, button, pointer, *, active=True):
    hovered = active and pointer is not None and button.contains(pointer)
    fill = (52, 83, 75) if hovered else (33, 51, 53)
    edge = TEAL if active else (62, 77, 76)
    bevel(button.bounds, fill if active else PANEL, edge)
    left, bottom, right, top = button.bounds
    view.centered((left + right) / 2, (bottom + top) / 2, button.label, 18, INK if active else MUTED)


def texture_regions(view, stage, *, gate_sprites=()):
    if view.topdown_art is None:
        view.topdown_art = TopDownArt()
    materials = materials_for(STAGE_THEMES.get(stage, 1))
    regions = {}
    for name, sprite in (("floor", materials.floor), ("wall", materials.face),
                         *((sprite, sprite) for sprite in gate_sprites)):
        atlas, (x, y, w, h) = view.topdown_art.region(sprite)
        # 샘플이 이웃 타일까지 번지지 않도록 텍셀 가장자리를 안쪽으로 당긴다.
        regions[name] = (atlas.texture, (x + 1) / atlas.w, (y + 1) / atlas.h,
                         (w - 2) / atlas.w, (h - 2) / atlas.h)
    return regions


def draw_surfaces(camera, view, game, *, roaming=False, working_lever=None, rotations=None):
    designs = dict.fromkeys(gate_art(game.level, pos) for pos in game.level.gates)
    sprites = [sprite for design in designs for sprite in inspection_gate_sprites(game.level, design)]
    regions = texture_regions(view, game.level.id, gate_sprites=sprites)
    with ExitStack() as stack:
        if roaming and (game.level.wall_levers or game.level.inspection_mirrors):
            stack.enter_context(alpha_blend())
        for texture in {id(region[0]): region[0] for region in regions.values()}.values():
            stack.enter_context(texture_tint(texture, (255, 255, 255)))
        for face in sorted(world_faces(camera, game, roaming=roaming, working_lever=working_lever, rotations=rotations),
                           key=lambda item: -item.depth):
            fog = max(.42, 1 - face.depth * .089)
            if face.material:
                texture, left, top, width, height = regions[face.material]
                uv = [(left + u * width, top + v * height) for u, v in face.uv]
                polygon(face.points, tint(face.color, fog), texture, uv)
            else:
                draw_untextured(face, fog)


def draw_untextured(face, fog):
    shades = tuple((*tint(rgba[:3], fog), round(rgba[3])) for rgba in face.vertex_colors)
    polygon(face.points, tint(face.color, fog), vertex_colors=shades)
    if face.outline:
        for start, end in zip(face.points, face.points[1:] + face.points[:1]):
            p.draw_line(*start, *end, *tint(face.color, fog * .73))


def light_scene(stage):
    with alpha_blend():
        radial_layer(WIDTH / 2, HORIZON, WIDTH * .64, HEIGHT * .74, LIGHT[stage], 34)
        for x in (0, WIDTH):
            for y in (0, HEIGHT):
                radial_layer(x, y, WIDTH * .53, HEIGHT * .57, (8, 17, 21), 174)


class InspectionBackdrop:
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

    def draw(self, camera, view, game, *, roaming=False, working_lever=None):
        if not self.initialized:
            self.initialize()
        now = view.now()
        rotations = ({pos: view.mirror_rotation(game, pos, now) for pos in game.level.inspection_mirrors}
                     if roaming else {})
        if not self.texture:
            self.paint(camera, view, game, roaming=roaming, working_lever=working_lever, rotations=rotations)
            return
        pose = (game.level.id, camera.position, round(camera.yaw, 4), round(camera.pitch, 4),
                camera.focal, roaming, working_lever, tuple(rotations.items()))
        if self.state is not game.state or self.pose != pose:
            previous = p.SDL_GetRenderTarget(p.renderer)
            sx, sy = c_float(), c_float()
            p.SDL_RenderGetScale(p.renderer, byref(sx), byref(sy))
            if p.SDL_SetRenderTarget(p.renderer, self.texture) < 0:
                self.close()
                self.paint(camera, view, game, roaming=roaming, working_lever=working_lever, rotations=rotations)
                return
            try:
                p.SDL_RenderSetScale(p.renderer, self.scale, self.scale)
                self.paint(camera, view, game, roaming=roaming, working_lever=working_lever, rotations=rotations)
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
    def paint(camera, view, game, *, roaming=False, working_lever=None, rotations=None):
        stone = STONE[game.level.id]
        p.draw_rectangle(0, 0, WIDTH - 1, HEIGHT - 1, 18, 27, 31, filled=True)
        p.draw_rectangle(0, 0, WIDTH - 1, HORIZON, *tint(stone, .32), filled=True)
        draw_surfaces(camera, view, game, roaming=roaming, working_lever=working_lever, rotations=rotations)
        light_scene(game.level.id)


@dataclass(frozen=True)
class InspectionTarget:
    action: str
    cell: tuple[int, int]
    ready: bool
    hint: str


def room_inspection_target(game, look):
    if look.turning:
        return None
    if (port := game.conduit_at()) and port[1] == look.direction:
        return InspectionTarget("conduit", port[0], True, "E  황동관을 도면에 표시")
    if not game.state.active and (lever := aimed_wall_lever(game, room_camera(game, look))) is not None:
        operation, hint = game.wall_lever_interaction(lever)
        return InspectionTarget("activate", lever, bool(operation), "E  레버 잡기" if operation else hint)
    x, y = game.state.player
    dx, dy = DIRECTIONS[look.direction]
    mirror = x + dx, y + dy
    if mirror in game.level.inspection_mirrors:
        operation, hint = game.inspection_mirror_interaction(mirror)
        return InspectionTarget("mirror", mirror, bool(operation), hint)
    if (work := game.trap_work_target()) and work[0] == "install":
        return InspectionTarget("install", work[1], True, "E  가시 발판 수리")
    return None


def inspection_action_button(view, target):
    width = view.text_width(target.hint, 18) + 34
    return Button("inspect_action", target.hint, ((WIDTH - width) / 2, 49, (WIDTH + width) / 2, 99))


def clicked_inspection_target(view, game, look, point):
    target = room_inspection_target(game, look)
    if target is None or look.turning:
        return False
    if inspection_action_button(view, target).contains(point):
        return True
    camera = room_camera(game, look)
    cell = target.cell
    if target.action == "conduit":
        faces = conduit_faces(camera, game.state.player, cell)
    elif target.action == "activate":
        faces = wall_lever_faces(camera, cell, game.level.wall_levers[cell])
    elif target.action == "mirror":
        faces = inspection_mirror_faces(camera, cell, view.mirror_rotation(game, cell, view.now()))
    else:
        x, y = cell
        faces = (surface(camera, rectangle(x - .38, y - .36, x + .38, y + .36, .035), PANEL),)
    # 투영된 볼록 다각형의 모든 변에서 같은 쪽에 있는지 확인한다.
    px, py = point
    for face in faces:
        if face is None:
            continue
        sides = [(bx - ax) * (py - ay) - (by - ay) * (px - ax)
                 for (ax, ay), (bx, by) in zip(face.points, face.points[1:] + face.points[:1])]
        if min(sides) >= 0 and max(sides) > 0 or max(sides) <= 0 and min(sides) < 0:
            return True
    return False


def draw_room_view(view, game, look, *, guidance=None):
    camera = room_camera(game, look)
    view.inspection_backdrop.draw(camera, view, game, roaming=True)
    if look.conduit_marked_at is not None:
        elapsed = max(0, view.now() - look.conduit_marked_at)
        progress = min(1, elapsed / CONDUIT_RIM_SECONDS)
        x, y = game.state.player
        dx, dy = DIRECTIONS[look.direction]
        last = None
        for step in range(33):
            angle = tau * step / 32
            point = camera.space((x + .34 * dx - .116 * dy * cos(angle),
                                  y + .34 * dy + .116 * dx * cos(angle), 1.10 + .116 * sin(angle)))
            if point[2] < NEAR:
                break
            pixel = camera.screen(point)
            if last:
                p.draw_line(*last, *pixel, *BRASS_RIM)
            if step >= progress * 32:
                p.draw_circle(*pixel, 5, 255, 233, 157, filled=True)
                break
            last = pixel
    if target := room_inspection_target(game, look):
        draw_button(view, inspection_action_button(view, target), look.pointer, active=target.ready)
    controls = f"{LOOK_NAMES[look.direction]}쪽   ·   ← → 회전   ·   장치 클릭 / E"
    if game.state.carrying:
        controls += f"    ·    {ITEM_NAMES[game.state.carrying]} 운반 중"
    controls = guidance or controls
    bevel((32, 28, 65 + view.text_width(controls, 18), 73), PANEL, (98, 104, 95))
    view.text(47, 50, controls, 18, INK)
    draw_button(view, RETURN_BUTTON, look.pointer)
    draw_turn_arrows(look.pointer)


def draw_turn_arrows(pointer):
    for button, step in TURN_BUTTONS:
        left, bottom, right, top = button.bounds
        x, y = (left + right) / 2, (bottom + top) / 2
        hovered = pointer and button.contains(pointer)
        tip = (x + 13 * step, y)
        base_top = (x - 10 * step, y + 17)
        base_bottom = (x - 10 * step, y - 17)
        polygon((tip, base_top, base_bottom), TEAL if hovered else PANEL)
        for start, end in ((tip, base_top), (base_top, base_bottom), (base_bottom, tip)):
            p.draw_line(*start, *end, *(TEAL if hovered else INK))
