"""수리공이 선 칸에서 돌을 바라보는 원근 투영과 인장 점검 화면."""

from dataclasses import dataclass
from functools import cached_property
from math import cos, sin

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS
from game.seal_controls import nearest_heading
from game.seals import inspection_status, scene_condition


EYE = 1.19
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
LOOK_NAMES = {"up": "북", "down": "남", "left": "서", "right": "동"}
ENTER_BUTTON = Button("inspect", "F  1인칭 점검", (679, 5, 921, 45))
RESTORE_BUTTON = Button("restore", "E  인장 복구", (1140, 48, 1334, 99))
RETURN_BUTTON = Button("return", "F  탑다운", (1350, 48, 1538, 99))
TWO_PARTS = (
    ((0, .21), (-.154, .111), (-.163, -.068), (0, -.21)),
    ((0, .21), (.154, .111), (.163, -.068), (0, -.21)),
)
THREE_PARTS = (
    ((-.062, .169), (-.178, .092), (-.174, -.092), (-.062, -.174)),
    ((-.062, .169), (0, .228), (.062, .169), None, (-.062, -.174), (0, -.227), (.062, -.174)),
    ((.062, .169), (.178, .092), (.174, -.092), (.062, -.174)),
)


@dataclass(frozen=True)
class Camera:
    position: tuple[int, int]
    yaw: float
    pitch: float = 0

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

    @staticmethod
    def screen(point):
        x, h, z = point
        return WIDTH / 2 + FOCAL * x / z, HORIZON + FOCAL * h / z


def clip_near(points):
    visible = []
    for first, second in zip(points, points[1:] + points[:1]):
        a, b = first[2], second[2]
        if a >= NEAR:
            visible.append(first)
        if (a >= NEAR) != (b >= NEAR):
            t = (NEAR - a) / (b - a)
            visible.append((first[0] + t * (second[0] - first[0]),
                            first[1] + t * (second[1] - first[1]), NEAR))
    return visible


def tint(color, scale):
    return tuple(round(component * scale) for component in color)


def polygon(points, color):
    shade = p.SDL_Color(*color, 255)
    mesh = (p.SDL_Vertex * (3 * (len(points) - 2)))()
    for i in range(len(points) - 2):
        for j, (x, y) in enumerate((points[0], points[i + 1], points[i + 2])):
            mesh[3 * i + j] = p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - 1 - y), shade, p.SDL_FPoint())
    p.SDL_RenderGeometry(p.renderer, None, mesh, len(mesh), None, 0)


def surface(camera, points, color):
    current = clip_near([camera.space(point) for point in points])
    if len(current) < 3:
        return None
    depth = sum(point[2] for point in current) / len(current)
    return depth, [camera.screen(point) for point in current], color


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


def masonry(camera, bounds, stone):
    for points, color in prism(camera, bounds, 2.48, stone):
        a, b = (point[:2] for point in points[:2])
        for bottom, top, shade in ((0, .24, .70), (.24, .86, .94), (.86, 1.52, 1),
                                   (1.52, 2.18, .93), (2.18, 2.48, 1.04)):
            yield wall_face(a, b, bottom, top), tint(color, shade)


def material_at(level, state):
    for x, y in state.rubble:
        yield (x - .32, y - .32, x + .32, y + .32), .97, (112, 115, 103)
    for x, y in set(state.soldiers) | set(state.replay_workers.values()):
        yield (x - .19, y - .16, x + .19, y + .16), 1.33, (139, 142, 117)
        yield (x - .13, y - .13, x + .13, y + .13), 1.64, (186, 177, 148)
    for x, y in level.sources.keys() | level.receivers | level.mirrors:
        yield (x - .21, y - .21, x + .21, y + .21), .72, (98, 129, 130)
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


def world_faces(camera, game, stone):
    level, state = game.level, game.state
    for y in range(level.height):
        for x in range(level.width):
            if abs(x - state.player[0]) > 6 or abs(y - state.player[1]) > 6:
                continue
            bounds = (x - .5, y - .5, x + .5, y + .5)
            if (x, y) in level.walls:
                yield from masonry(camera, bounds, stone)
            else:
                offset = .50 if (x + y) % 2 else .54
                yield rectangle(*bounds, 0), tint(stone, offset)
    for bounds, top, color in material_at(level, state):
        yield from prism(camera, bounds, top, color)
    for bounds, top, color, *bottom in gate_material(game):
        yield from prism(camera, bounds, top, color, bottom=bottom[0] if bottom else 0)


def anchor(line, depth, u, v, offset=(0, 0)):
    dx, dy = DIRECTIONS[line.direction]
    px, py = line.cell
    return (px + depth * (dx - u * dy) + offset[0],
            py + depth * (dy + u * dx) + offset[1],
            EYE + depth * v)


def draw_piece(camera, sightline, index, depth, path, color, offset):
    for first, second in zip(path, path[1:]):
        if first is None or second is None:
            continue
        a, b = (camera.space(anchor(sightline, depth, *point, offset)) for point in (first, second))
        if min(a[2], b[2]) < NEAR:
            continue
        x, y = camera.screen(a)
        u, v = camera.screen(b)
        for shift in (-2, -1, 0, 1, 2):
            p.draw_line(x + shift, y, u + shift, v, *color)
        if index == 0:
            p.draw_line(x, y - 2, u, v - 2, *color)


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
            frame = [(left, bottom), (right, bottom), (right, top), (left, top)]
            face = surface(camera, [anchor(sightline, depth, *point, offset) for point in frame], (49, 57, 53))
            if face:
                color = TEAL if ready and sightline.cell == state.player else GOLD
                if problem and index:
                    color = tint(GOLD, .44)
                yield (*face, (sightline, index, depth, path, color, offset))


def draw_marks(view, game):
    seal = game.level.seal
    if not seal or game.state.seal_restored:
        return
    projection = view.play_projection(game)
    section = view.work_section(game)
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


def draw_seal_view(view, game, look):
    camera = Camera(game.state.player, look.yaw, look.pitch)
    ready, notice = inspection_status(game, look.direction)
    stone = STONE[game.level.id]
    p.draw_rectangle(0, 0, WIDTH - 1, HEIGHT - 1, 18, 27, 31, filled=True)
    p.draw_rectangle(0, 0, WIDTH - 1, HORIZON, *tint(stone, .32), filled=True)
    faces = [(*painted, None) for points, color in world_faces(camera, game, stone)
             if (painted := surface(camera, points, color))]
    faces.extend(fragment_faces(camera, game, ready))
    for depth, points, color, piece in sorted(faces, key=lambda face: -face[0]):
        fog = max(.43, 1 - depth * .082)
        polygon(points, tint(color, fog))
        for a, b in zip(points, points[1:] + points[:1]):
            p.draw_line(*a, *b, *tint(color, fog * .66))
        if piece:
            draw_piece(camera, *piece)

    p.draw_rectangle(36, HEIGHT - 105, 435, HEIGHT - 30, *PANEL, filled=True)
    view.text(56, HEIGHT - 51, f"1인칭 점검   ·   {LOOK_NAMES[nearest_heading(look.yaw)]}쪽", 18, GOLD)
    view.text(56, HEIGHT - 82, f"{game.level.seal.name} 인장", 26, INK)
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(56, 87, "마우스 드래그 / 방향키 / WASD  둘러보기      Esc  탑다운", 18, MUTED)
    view.text(56, 51, "시선이 맞으면 복구할게요." if look.pending_until is not None else notice,
              22, TEAL if ready else INK)
    draw_button(view, RESTORE_BUTTON, look.pointer, active=ready)
    draw_button(view, RETURN_BUTTON, look.pointer)
    if ready:
        sightline = next(line for line in game.level.seal.sightlines if line.cell == game.state.player)
        draw_ready_frame(camera, sightline, game.level.seal.glyph_scale)
