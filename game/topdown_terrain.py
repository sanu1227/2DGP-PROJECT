"""퍼즐 격자 위에 방별 벽 단차와 국소 조명을 그린다."""

from ctypes import byref, c_float, c_int
from dataclasses import dataclass, replace
from functools import lru_cache
from math import ceil, cos, hypot, pi, sin

import pico2d.pico2d as p

from game.gate_art import gate_art, gate_axis, gate_jambs, stone_gate_leaves, uses_stone_gateways
from game.layout import BOARD_BOTTOM, BOARD_TOP, HEIGHT
from game.themes import topdown_finishes


_RING = tuple((cos(index * pi / 8), sin(index * pi / 8)) for index in range(16))
_QUAD_TRIANGLES = (c_int * 6)(0, 1, 2, 0, 2, 3)
LIGHT_SAMPLES_PER_CELL = 4
EXTERIOR_PADDING_SAMPLES = 3 * LIGHT_SAMPLES_PER_CELL
EXTERIOR_LIGHT_STRENGTH = .58
EXTERIOR_RANGE_SCALE = 1.18
LIGHT_PULSE_SECONDS = 4.4
INTERIOR_PULSE_STRENGTH = .65
FLOOR_TINT = (222, 219, 215)
PARTITION_TINT = (143, 145, 149)


# 각 줄은 문틀 폭, 앞쪽 기둥 두께, 윗돌의 (가로 위치, 높이, 돌출량).
STONE_GATE_SHAPES = {
    "pressure": (.39, .27, ((-.46, 1, 0), (-.35, 1.05, .09), (.35, 1.05, .09), (.46, 1, 0))),
    "light": (.33, .19, ((-.46, 1, 0), (-.32, 1.03, .04), (0, 1.37, .14),
                         (.32, 1.03, .04), (.46, 1, 0))),
    "wire": (.36, .23, ((-.46, 1, .04), (-.35, 1.14, .17), (.06, 1.14, .17),
                        (.12, 1.02, .06), (.46, 1.02, .06))),
    "worker": (.32, .23, ((-.46, 1, 0), (-.34, 1.27, .14), (-.20, .96, .03),
                          (.20, .96, .03), (.34, 1.27, .14), (.46, 1, 0))),
}


@dataclass(frozen=True)
class Materials:
    floor: str
    cap: str
    face: str
    corner: str
    rocks: tuple[str, str]


@dataclass(frozen=True)
class Light:
    position: tuple[float, float]
    width: float
    height: float
    color: tuple[int, int, int]
    alpha: int
    range_variation: float = 0.0


WORKSHOP = Materials(
    "workshop_floor_ashlar",
    "workshop_cap", "workshop_face", "workshop_corner", ("workshop_rock", "workshop_rock_chipped"),
)


def materials_for(stage):
    if stage == 1:
        return WORKSHOP
    prefix = f"room_{stage:02d}"
    rock = f"{prefix}_rock"
    return Materials(f"{prefix}_floor", f"{prefix}_cap", f"{prefix}_face",
                     f"{prefix}_corner", (rock, f"{prefix}_rock_alt" if stage == 8 else rock))


def radial_layer(x, y, width, height, color, alpha):
    """중심에서 가장자리로 옅어지는 타원형 빛과 그림자를 같은 방식으로 그린다."""
    vertices = [p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - y), p.SDL_Color(*color, alpha), p.SDL_FPoint())]
    indices = []
    count = len(_RING)
    for ring, (radius, strength) in enumerate(((.35, .74), (.68, .30), (1, 0))):
        start = 1 + ring * count
        tint = p.SDL_Color(*color, round(alpha * strength))
        for index, (dx, dy) in enumerate(_RING):
            vertices.append(p.SDL_Vertex(p.SDL_FPoint(x + width * radius * dx, HEIGHT - y + height * radius * dy),
                                         tint, p.SDL_FPoint()))
            current = start + index
            following = start + (index + 1) % count
            if ring == 0:
                indices.extend((0, current, following))
            else:
                indices.extend((current - count, current, following, current - count, following, following - count))
    mesh = (p.SDL_Vertex * len(vertices))(*vertices)
    triangles = (c_int * len(indices))(*indices)
    p.SDL_RenderGeometry(p.renderer, None, mesh, len(vertices), triangles, len(indices))


def panel(art, name, left, bottom, width, height, *, vertical=False, tint=None):
    x, y = left + width / 2, bottom + height / 2
    if vertical:
        art.draw(name, x, y, height, height_scale=width / height, angle=pi / 2, tint=tint)
    else:
        art.draw(name, x, y, width, height_scale=height / width, tint=tint)


def doorway_floor(art, board, level, pos, materials):
    """문턱과 양쪽 석재 받침을 방의 벽과 같은 질감으로 이어 준다."""
    dx, dy = axis = gate_axis(level, pos)
    x, y = pos
    size = board.cell_size

    def stone(name, start, end, depth, tint):
        middle = (start + end) / 2
        sx, sy = board.screen((x + dx * middle, y + dy * middle))
        length, depth = size * (end - start), size * depth
        width, height = (length, depth) if dx else (depth, length)
        panel(art, name, sx - width / 2, sy - height / 2, width, height, vertical=bool(dy), tint=tint)

    sx, sy = board.screen(pos)
    along, across = size * .56, size * .34
    radial_layer(sx, sy, along if dx else across, across if dx else along, (10, 12, 16), 148)
    stone(materials.face, -.50, .50, .34, (139, 146, 151))
    stone(materials.cap, -.50, .50, .25, (204, 204, 198))
    design = gate_art(level, pos)
    for offset, color in ((-.072, design.body), (.072, tuple(round(c * .66) for c in design.trim))):
        a = board.screen((x - .34 * dx + offset * dy, y - .34 * dy - offset * dx))
        b = board.screen((x + .34 * dx + offset * dy, y + .34 * dy - offset * dx))
        p.draw_line(*a, *b, *color)
    for start, end in gate_jambs(level, pos, axis):
        stone(materials.face, start, end, .65, (143, 148, 150))
        stone(materials.cap, start, end, .54, (196, 198, 194))


def stone_gateway(art, board, level, pos, materials, opening):
    """개폐 중인 문짝과 양옆 벽에 물린 석조 개구부."""
    sx, sy = board.screen(pos)
    size = board.cell_size
    x, y = pos
    horizontal = bool(gate_axis(level, pos)[0])
    workshop = level.id == "stage_01"
    side_rise = .33 if workshop else .42
    start_cell, end_cell = ((x - 1, y), (x + 1, y)) if horizontal else ((x, y + 1), (x, y - 1))
    start = -.80 if start_cell in level.walls else -.49
    end = .83 if end_cell in level.walls else .49
    back, front = -.17, .24
    gap, lintel = .37, .73
    design = gate_art(level, pos)
    if not workshop:
        gap, front, crown = STONE_GATE_SHAPES[design.stone_style]

    def point(depth, along, height):
        if horizontal:
            return sx + size * along, sy + size * (.53 * height - depth)
        return sx + size * (depth - side_rise * height), sy + size * (along + .23 * height)

    def quad(corners, color, material=None, rows=(0, 1), columns=(0, 1), alpha=255):
        texture = None
        coords = ((0, 0), (1, 0), (1, 1), (0, 1))
        if material:
            atlas, (left, top, width, height) = art.region(material)
            texture = atlas.texture
            coords = tuple(((left + .5 + (width - 1) * columns[u]) / atlas.w,
                            (top + .5 + (height - 1) * (rows[0] if v == 0 else rows[1])) / atlas.h)
                           for u, v in coords)
        mesh = (p.SDL_Vertex * 4)(*(
            p.SDL_Vertex(p.SDL_FPoint(x, HEIGHT - y), p.SDL_Color(*color, alpha), p.SDL_FPoint(*uv))
            for (x, y), uv in zip((point(*corner) for corner in corners), coords, strict=True)))
        p.SDL_RenderGeometry(p.renderer, texture, mesh, 4, _QUAD_TRIANGLES, 6)

    def face(depth, start, end, low, high, color, material=None, rows=(0, 1)):
        quad(((depth, start, high), (depth, end, high), (depth, end, low), (depth, start, low)),
             color, material, rows)

    # 문이 올라갔을 때도 안쪽 바닥과 양쪽 석재 단면이 이어져야 통로로 보인다.
    radial_layer(sx, sy, size * .53, size * .48, (13, 12, 14), 140)
    quad(((back, -gap, 0), (back, gap, 0), (front, gap, 0), (front, -gap, 0)),
         (186, 177, 159), materials.floor)
    glow_x, glow_y = point(.23, 0, 0)
    radial_layer(glow_x, glow_y, size * .30, size * .32, (211, 170, 118), 44)
    for along, tint in ((-gap, (153, 148, 138)), (gap, (108, 109, 112))):
        quad(((back, along, lintel), (front, along, lintel), (front, along, 0), (back, along, 0)),
             tint, materials.face, (.32, .99))

    rail_depth = .145
    gate_panel, rails = design.stone_sprites
    for leaf in stone_gate_leaves(design, opening):
        a, ad = leaf.left
        b, bd = leaf.right
        left = rail_depth + ad * gap, a * gap
        right = rail_depth + bd * gap, b * gap
        low, high = lintel * leaf.bottom, lintel * leaf.top
        quad(((*left, high), (*right, high), (*right, low), (*left, low)),
             (239, 234, 227), gate_panel, leaf.rows, leaf.columns, leaf.alpha)
    face(rail_depth + .023, -gap - .068, gap + .068, 0, lintel,
         (216, 212, 205), rails)

    # 기둥과 들보에 같은 석재를 사용하고, 벽이 있는 방향으로 윗돌을 길게 물린다.
    for low, high in ((start, -gap), (gap, end)):
        face(front, low, high, 0, lintel, (179, 175, 167), materials.face, (.30, .98))
    if not workshop:
        draw_gate_crown(quad, point, materials, design.stone_style, crown, start, end, back, front, lintel)
        # 안쪽 모서리에 음영을 남겨 들보와 기둥이 한 덩어리로 보이게 한다.
        for along in (-gap, gap):
            p.draw_line(*point(front, along, .04), *point(front, along, lintel), 34, 32, 30, 139)
        return
    face(front, start, end, lintel, 1, (208, 202, 192), materials.face, (.17, .59))
    quad(((back, start, 1), (back, end, 1), (front, end, 1), (front, start, 1)),
         (217, 212, 201), materials.cap, (0, .39))
    for joint in (-.58, -.20, .21, .61):
        if start < joint < end:
            p.draw_line(*point(back, joint, 1), *point(front, joint, 1), 46, 43, 41, 158)
            p.draw_line(*point(back, joint + .012, 1), *point(front, joint + .012, 1), 175, 163, 143, 100)
    p.draw_line(*point(front, start, 1), *point(front, end, 1), 163, 148, 127, 176)
    p.draw_line(*point(front, -gap, lintel), *point(front, gap, lintel), 30, 29, 28, 219)


def draw_gate_crown(quad, point, materials, style, crown, start, end, back, front, lintel):
    """윗돌의 석재 무늬를 이어 붙이고 튀어나온 모서리와 안쪽 면을 구분한다."""
    sections = ((start, 1, 0), *crown, (end, 1, 0))
    first, last = crown[0][0], crown[-1][0]
    trim = f"stone_{style}_crown"
    for (left, low, left_nose), (right, high, right_nose) in zip(sections, sections[1:]):
        a, b = (front + left_nose, left, low), (front + right_nose, right, high)
        shoulder_a = front + left_nose * .58 - .022, left, low - .065
        shoulder_b = front + right_nose * .58 - .022, right, high - .065
        stone_columns = ((left - start) / (end - start), (right - start) / (end - start))
        slope = max(-1, min(1, (high - low) / (right - left)))
        shade = round(-21 * slope)
        quad((shoulder_a, shoulder_b, (front, right, lintel), (front, left, lintel)),
             (180 + shade, 178 + shade, 174 + shade), materials.face, (.25, .64), stone_columns)
        quad((a, b, shoulder_b, shoulder_a),
             (219 + shade, 211 + shade, 199 + shade), materials.cap, (.25, .53), stone_columns)
        top = ((back - left_nose * .3, left, low), (back - right_nose * .3, right, high), b, a)
        quad(top, (221 + shade, 215 + shade, 205 + shade), materials.cap, (0, .36), stone_columns)
        if first <= left and right <= last:
            columns = ((left - first) / (last - first), (right - first) / (last - first))
            metal_shade = 234 + shade
            quad(top, (metal_shade, metal_shade, metal_shade), trim, columns=columns)
        p.draw_line(*point(*shoulder_a), *point(*shoulder_b), 45, 43, 41, 100)
    p.draw_line(*point(front, start, lintel), *point(front, end, lintel), 30, 29, 28, 154)


def wall_rim(art, board, pos, floors, materials, *, partition=False):
    """바닥과 만나는 면은 밝은 윗돌과 어두운 벽면으로 표시한다."""
    x, y = pos
    size = board.cell_size
    sx, sy = board.screen(pos)
    left, bottom = sx - size / 2, sy - size / 2
    rim = round(size * (.24 if partition else .19))
    face = round(size * (.40 if y == 0 else .35 if partition else .31))
    north, west, east, south = ((x, y - 1) in floors, (x - 1, y) in floors,
                                 (x + 1, y) in floors, (x, y + 1) in floors)
    wrap_ends = partition and north and south
    if wrap_ends and west and east:
        art.draw(materials.corner, sx, sy, size)
        return
    if west and not wrap_ends:
        panel(art, materials.cap, left, bottom, rim, size, vertical=True)
    if east and not wrap_ends:
        panel(art, materials.cap, left + size - rim, bottom, rim, size, vertical=True)
    if north:
        panel(art, materials.face, left, bottom + size - rim - face * .5, size, face * .5)
        panel(art, materials.cap, left, bottom + size - rim, size, rim)
        p.draw_line(left, bottom + size - 1, left + size - 1, bottom + size - 1, 127, 116, 105, 125)
    if south:
        panel(art, materials.face, left, bottom, size, face)
        panel(art, materials.cap, left, bottom + face, size, rim)
        p.draw_line(left, bottom + face, left + size - 1, bottom + face, 201, 178, 143, 110)
    for direction, side in ((-1, west), (1, east)):
        if side:
            continue
        corner = left if direction < 0 else left + size - rim
        if not south and (x + direction, y + 1) in floors:
            panel(art, materials.face, corner, bottom, rim, face)
            panel(art, materials.corner, corner, bottom + face, rim, rim)
        if not north and (x + direction, y - 1) in floors:
            panel(art, materials.corner, corner, bottom + size - rim, rim, rim)

    if wrap_ends and (west or east):
        # 가로 몰딩 위에 끝 단면을 올려 한 타일에서 뚝 끊기는 줄무늬를 감싼다.
        end = left if west else left + size - rim
        side = round(rim * .54)
        panel(art, materials.face, end, bottom, rim, size, vertical=True, tint=(166, 173, 181))
        panel(art, materials.cap, end + (side if west else 0), bottom, rim - side, size, vertical=True)


def floor_shadows(center, size, north, west, east):
    if not (north or west or east):
        return
    sx, sy = center
    left, right, top, bottom = sx - size / 2, sx + size / 2, sy + size / 2, sy - size / 2
    depth = round(size * .16)
    for offset in range(depth):
        alpha = round(106 * (1 - offset / depth) ** 2)
        if north:
            p.draw_line(left, top - 1 - offset, right - 1, top - 1 - offset, 12, 9, 13, alpha)
        if west:
            p.draw_line(left + offset, bottom, left + offset, top - 1, 12, 9, 13, alpha // 2)
        if east:
            p.draw_line(right - 1 - offset, bottom, right - 1 - offset, top - 1, 12, 9, 13, alpha // 3)


def wall_recess(art, board, pos, facing, materials):
    """실내로 열린 벽감에 소품 받침과 바닥을 가르는 문턱을 그린다."""
    x, y = pos
    dx, dy = facing
    size = board.cell_size
    sx, sy = board.screen((x + dx * .07, y + dy * .07))
    width = size * (.86 if dx else .74)
    height = size * (.86 if dy else .74)
    left, bottom = sx - width / 2, sy - height / 2
    trim = size * .09
    panel(art, materials.face, left, bottom, width, height)
    panel(art, materials.cap, left, bottom, trim, height, vertical=True)
    panel(art, materials.cap, left + width - trim, bottom, trim, height, vertical=True)
    panel(art, materials.cap, left + trim, bottom, width - 2 * trim, trim)
    panel(art, materials.cap, left + trim, bottom + height - trim, width - 2 * trim, trim)


def smoothstep(fraction):
    fraction = max(0, min(1, fraction))
    return fraction * fraction * (3 - 2 * fraction)


@lru_cache(maxsize=64)
def floor_sample_weights(floors, samples_per_cell, fade_start, fade_length):
    """각 표본에 가장 가까운 바닥의 밝기를 기록한다."""
    radius = ceil((.5 + fade_start + fade_length) * samples_per_cell)
    offsets = []
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            distance = hypot(max(0, abs(dx) / samples_per_cell - .5),
                             max(0, abs(dy) / samples_per_cell - .5))
            weight = 1 - smoothstep((distance - fade_start) / fade_length)
            if weight:
                offsets.append((dx, dy, weight))
    samples = {}
    for x, y in floors:
        sx, sy = x * samples_per_cell, y * samples_per_cell
        for dx, dy, weight in offsets:
            cell = sx + dx, sy + dy
            if weight > samples.get(cell, 0):
                samples[cell] = weight
    return samples


def light_samples(x, y, lights, visibility, exterior):
    samples = []
    for index, light in enumerate(lights):
        spills_outside = exterior and light.range_variation
        if not visibility and not spills_outside:
            continue
        lx, ly = light.position
        distance = hypot((x - lx) / light.width, (y - ly) / light.height)
        max_scale = 1 + light.range_variation * INTERIOR_PULSE_STRENGTH
        if spills_outside:
            max_scale = (1 + light.range_variation) * EXTERIOR_RANGE_SCALE
        if distance < max_scale:
            samples.append((index, light, distance))
    return samples


def light_tint(samples, background, visibility, exterior, scales):
    """바닥 그림자와 바깥으로 새어 나가는 빛을 한 번에 합성한다."""
    total_light = 0.0
    reflected_light = 0.0
    red = green = blue = 0.0
    for light_index, light, distance in samples:
        interior_scale, exterior_scale = scales[light_index]
        reflected = 0.0
        if visibility:
            falloff = smoothstep(1 - distance / interior_scale)
            if light.range_variation:
                # 중심 밝기는 유지하고 바닥에 닿는 빛의 가장자리가 더 잘 보이게 한다.
                falloff += .45 * falloff * (1 - falloff)
            weight = light.alpha * falloff
            total_light += weight
            reflected = weight * visibility
        if exterior and light.range_variation:
            spill = smoothstep(1 - distance / exterior_scale / EXTERIOR_RANGE_SCALE)
            reflected += light.alpha * spill * exterior
        reflected_light += reflected
        r, g, b = light.color
        red += r * reflected
        green += g * reflected
        blue += b * reflected

    glow = min(.54 * (visibility + exterior), reflected_light / 255)
    ambient = .42 * (1 - min(1, total_light / 84))
    shade = (1 - glow) * (1 - visibility * (1 - ambient))
    opacity = shade + glow
    if not glow:
        return p.SDL_Color(*background, round(255 * opacity))
    base_red, base_green, base_blue = background
    base_weight = shade / opacity
    light_weight = glow / (reflected_light * opacity)
    return p.SDL_Color(round(base_red * base_weight + red * light_weight),
                       round(base_green * base_weight + green * light_weight),
                       round(base_blue * base_weight + blue * light_weight), round(255 * opacity))


def lighting_axis(cells, before, after):
    """방 바깥의 부드러운 빛은 더 넓은 간격으로 표본을 잡는다."""
    last = cells * LIGHT_SAMPLES_PER_CELL
    offsets = [-step for step in range(2, before, 2)]
    if before:
        offsets.append(-before)
    outer = list(range(last + 2, last + after, 2))
    if after:
        outer.append(last + after)
    return (*reversed(offsets), *range(last + 1), *outer)


def doorway_shadow(x, y, doorways):
    """문틀 안쪽에서 시작해 건너편 바닥까지 깊이에 따라 진해진다."""
    shadow = 0.0
    for (sx, sy), (bx, by) in doorways:
        dx, dy = bx - sx, by - sy
        depth = (x - sx) * dx + (y - sy) * dy
        offset = abs((x - sx) * dy - (y - sy) * dx)
        fade = smoothstep((depth - .15) / 1.10)
        spread = 1 - smoothstep((offset - .75) / .90)
        shadow = max(shadow, fade * spread)
    return shadow


@lru_cache(maxsize=16)
def lighting_mesh(board, floors, lights, background, exterior_strength=EXTERIOR_LIGHT_STRENGTH,
                  doorways=()):
    """방과 전원 상태별로 화면 좌표와 광원까지의 거리를 재사용한다."""
    padding = EXTERIOR_PADDING_SAMPLES
    sample_step = board.cell_size / LIGHT_SAMPLES_PER_CELL
    top = board.screen((0, -.5))[1]
    bottom = board.screen((0, board.height - .5))[1]
    # 화면 좌표의 반올림으로 격자 밖에 드러나는 암석 픽셀도 덮는다.
    above = max(1, min(padding, int((BOARD_TOP - top) // sample_step)))
    below = max(1, min(padding, int((bottom - BOARD_BOTTOM) // sample_step)))
    horizontal = lighting_axis(board.width, padding, padding)
    vertical = lighting_axis(board.height, above, below)
    columns = len(horizontal)
    vertices = (p.SDL_Vertex * (columns * len(vertical)))()
    indices = []
    animated = []
    lit_or_terrain = []
    base_scales = ((1.0, 1.0),) * len(lights)
    floor_weights = floor_sample_weights(floors, LIGHT_SAMPLES_PER_CELL, .32, .93)
    center = LIGHT_SAMPLES_PER_CELL // 2
    for row, row_sample in enumerate(vertical):
        y = row_sample / LIGHT_SAMPLES_PER_CELL - .5
        sy = board.screen((0, y))[1]
        hud_gap = min(sy - BOARD_BOTTOM, BOARD_TOP - sy)
        exterior_fade = smoothstep((hud_gap - sample_step) / (sample_step * 2))
        for column, column_sample in enumerate(horizontal):
            current = row * columns + column
            x = column_sample / LIGHT_SAMPLES_PER_CELL - .5
            edge = min(x + .5, y + .5, board.width - .5 - x, board.height - .5 - y)
            # 통로와 지도 경계에서 멀어지는 돌은 어둠에 섞는다.
            visibility = smoothstep(edge / .58) * floor_weights.get((column_sample - center, row_sample - center), 0)
            shadow = doorway_shadow(x, y, doorways) if doorways else 0
            visibility *= 1 - shadow
            exterior = exterior_strength * (1 - visibility) * exterior_fade * (1 - shadow)
            sx = board.screen((x, y))[0]
            samples = light_samples(x, y, lights, visibility, exterior) if visibility or exterior else ()
            if any(light.range_variation for _, light, _ in samples):
                animated.append((current, visibility, exterior, samples))
            lit_or_terrain.append(edge >= 0 or bool(samples))
            # 소프트웨어 렌더러에서 삼각형 경계 사이에 암석이 비치지 않게 맞춘다.
            vertex = vertices[current]
            vertex.position.x = round(sx)
            vertex.position.y = round(HEIGHT - sy)
            vertex.color = light_tint(samples, background, visibility, exterior, base_scales)
            if row and column:
                corner = current - columns - 1
                if any(lit_or_terrain[i] for i in (corner, current - columns, current - 1, current)):
                    indices.extend((corner, current - columns, current, corner, current, current - 1))
    return vertices, (c_int * len(indices))(*indices), animated


def position_lighting(mesh, reference, board):
    """카메라 이동 중에도 조명 표본을 다시 계산하지 않는다."""
    scale = board.cell_size / reference.cell_size
    rx, ry = reference.origin
    bx, by = board.origin
    tx, ty = bx - rx * scale, HEIGHT - by - (HEIGHT - ry) * scale
    moved = type(mesh).from_buffer_copy(mesh)
    for vertex in moved:
        vertex.position.x = round(vertex.position.x * scale + tx)
        vertex.position.y = round(vertex.position.y * scale + ty)
    return moved


@lru_cache(maxsize=32)
def reveal_mesh(old_floor, new_floor):
    """새 구역 안쪽은 어둡게 덮고 기존 바닥과 맞닿는 가장자리는 흐리게 섞는다."""
    xs, ys = zip(*new_floor)
    left, right = (min(xs) - 2) * 3, (max(xs) + 2) * 3
    top, bottom = (min(ys) - 2) * 3, (max(ys) + 2) * 3
    columns = right - left + 1
    vertices, indices = [], []
    old_edge = floor_sample_weights(old_floor, 3, 0, .75)
    new_edge = floor_sample_weights(new_floor, 3, .46, .95)
    for row in range(top, bottom + 1):
        y = row / 3
        for column in range(left, right + 1):
            x = column / 3
            sample = column, row
            alpha = round(255 * new_edge.get(sample, 0) * (1 - old_edge.get(sample, 0)))
            vertices.append((x, y, alpha))
            if row > top and column > left:
                end = len(vertices) - 1
                corner = end - columns - 1
                quad = (corner, end - columns, end, end - 1)
                if any(vertices[index][2] for index in quad):
                    indices.extend((corner, end - columns, end, corner, end, end - 1))
    return vertices, (c_int * len(indices))(*indices)


def draw_room_reveals(board, background, reveals, player):
    previous = c_int()
    p.SDL_GetRenderDrawBlendMode(p.renderer, byref(previous))
    p.SDL_SetRenderDrawBlendMode(p.renderer, p.SDL_BLENDMODE_BLEND)
    try:
        for before, after, opacity in reveals:
            points, indices = reveal_mesh(before.floor, after.floor - before.floor)
            mesh = (p.SDL_Vertex * len(points))()
            for vertex, (x, y, alpha) in zip(mesh, points):
                sx, sy = board.screen((x, y))
                # 문턱을 넘는 수리공은 새 구역이 어두운 동안에도 보인다.
                away = smoothstep((hypot(x - player[0], y - player[1]) - .48) / .60)
                vertex.position.x = round(sx)
                vertex.position.y = round(HEIGHT - sy)
                vertex.color = p.SDL_Color(*background, round(alpha * opacity * away))
            p.SDL_RenderGeometry(p.renderer, None, mesh, len(mesh), indices, len(indices))
    finally:
        p.SDL_SetRenderDrawBlendMode(p.renderer, previous.value)


class TourTerrain:
    """입장 연출에서 정지한 바닥과 벽, 석문을 텍스처로 재사용한다."""

    def __init__(self):
        self.stage = None
        self.textures = {}

    def close(self):
        for texture in self.textures.values():
            p.SDL_DestroyTexture(texture)
        self.textures.clear()

    def draw(self, board, key, background, paint):
        if key[0] != self.stage:
            self.close()
            self.stage = key[0]
        if key not in self.textures:
            tile = 128
            texture = p.SDL_CreateTexture(p.renderer, p.SDL_PIXELFORMAT_RGB888, p.SDL_TEXTUREACCESS_TARGET,
                                           board.width * tile, board.height * tile)
            previous = p.SDL_GetRenderTarget(p.renderer)
            sx, sy = c_float(), c_float()
            p.SDL_RenderGetScale(p.renderer, byref(sx), byref(sy))
            if not texture:
                return False
            if p.SDL_SetRenderTarget(p.renderer, texture) < 0:
                p.SDL_DestroyTexture(texture)
                return False
            try:
                try:
                    p.SDL_RenderSetScale(p.renderer, 1, 1)
                    p.SDL_SetRenderDrawColor(p.renderer, *background, 255)
                    p.SDL_RenderClear(p.renderer)
                    paint(replace(board, camera_pose=(tile / 2, HEIGHT - tile / 2, tile)))
                finally:
                    p.SDL_SetRenderTarget(p.renderer, previous)
                    p.SDL_RenderSetScale(p.renderer, sx.value, sy.value)
            except Exception:
                p.SDL_DestroyTexture(texture)
                raise
            p.SDL_SetTextureScaleMode(texture, p.SDL_ScaleModeLinear)
            if len(self.textures) == 2:
                p.SDL_DestroyTexture(self.textures.pop(next(iter(self.textures))))
            self.textures[key] = texture
        size = board.cell_size
        x, y = board.origin
        target = p.SDL_FRect(x - size / 2, HEIGHT - y - size / 2, board.width * size, board.height * size)
        return p.SDL_RenderCopyF(p.renderer, self.textures[key], None, byref(target)) == 0


def draw_terrain(art, board, level, materials, lights, background, now, recesses, gate_openings, *, section=None,
                 tour=False):
    size = board.cell_size
    tints, partitions = topdown_finishes(level.id)
    doorways = section.doorways if section else ()
    walls = section.walls if section else level.walls
    doorway_masonry = section.doorway_masonry if section else frozenset()
    if section:
        floors = section.floor
        painted_floor = section.painted_floor
        terrain = section.terrain
    else:
        floors = frozenset((x, y) for y in range(level.height) for x in range(level.width)
                           if (x, y) not in level.walls)
        painted_floor = floors
        terrain = None

    def paint_geometry(projection):
        tile_size = projection.cell_size
        for y in range(level.height):
            for x in range(level.width):
                pos = x, y
                if terrain is not None and pos not in terrain:
                    continue
                center = projection.screen(pos)
                if pos in painted_floor:
                    art.draw(materials.floor, *center, tile_size, tint=tints.get(pos, FLOOR_TINT))
                    floor_shadows(center, tile_size, (x, y - 1) not in painted_floor, (x - 1, y) not in painted_floor,
                                  (x + 1, y) not in painted_floor)
                else:
                    masonry = pos in doorway_masonry
                    partition = masonry or (pos in walls and pos in partitions)
                    if partition:
                        art.draw(materials.face, *center, tile_size, tint=PARTITION_TINT)
                    else:
                        distance = min((abs(x - fx) + abs(y - fy) for fx, fy in floors), default=3)
                        rock = materials.rocks[int((x + y * 2) % 3 == 0)]
                        art.draw(rock, *center, tile_size, angle=((x * 3 + y) % 4) * pi / 2,
                                 opacity=max(.14, .77 - .28 * (distance - 1)))
                    if masonry or pos in walls:
                        wall_rim(art, projection, pos, painted_floor, materials, partition=partition)
                    if pos in recesses:
                        wall_recess(art, projection, pos, recesses[pos], materials)

        stone_gateways = uses_stone_gateways(level)
        for pos in level.gates.keys() & floors:
            if stone_gateways:
                stone_gateway(art, projection, level, pos, materials, gate_openings[pos])
            else:
                doorway_floor(art, projection, level, pos, materials)

    previous = c_int()
    p.SDL_GetRenderDrawBlendMode(p.renderer, byref(previous))
    p.SDL_SetRenderDrawBlendMode(p.renderer, p.SDL_BLENDMODE_BLEND)
    try:
        cached = False
        if tour:
            key = (level.id, board.width, board.height, walls, painted_floor, terrain, doorway_masonry,
                   tuple(sorted(recesses.items())), tuple(sorted(gate_openings.items())))
            cached = art.tour_terrain.draw(board, key, background, paint_geometry)
        if not cached:
            paint_geometry(board)
        spill = .18 if section else EXTERIOR_LIGHT_STRENGTH
        reference = board
        if board.camera_pose is not None:
            reference = section.board if section else replace(board, camera_pose=None)
        mesh, triangles, animated = lighting_mesh(reference, floors, lights, background, spill, doorways)
        if reference is not board:
            mesh = position_lighting(mesh, reference, board)
        scales = []
        for light in lights:
            x, y = light.position
            pulse = sin(now * (2 * pi / LIGHT_PULSE_SECONDS) + x * .75 + y * 1.15)
            variation = light.range_variation * pulse
            scales.append((1 + variation * INTERIOR_PULSE_STRENGTH, 1 + variation))
        for index, visibility, exterior, samples in animated:
            mesh[index].color = light_tint(samples, background, visibility, exterior, scales)
        p.SDL_RenderGeometry(p.renderer, None, mesh, len(mesh), triangles, len(triangles))
    finally:
        p.SDL_SetRenderDrawBlendMode(p.renderer, previous.value)


def draw_shadows(board, player, objects):
    size = board.cell_size
    previous = c_int()
    p.SDL_GetRenderDrawBlendMode(p.renderer, byref(previous))
    p.SDL_SetRenderDrawBlendMode(p.renderer, p.SDL_BLENDMODE_BLEND)
    try:
        for pos in objects:
            sx, sy = board.screen(pos)
            radial_layer(sx + size * .05, sy - size * .13, size * .36, size * .22, (12, 9, 11), 134)
        sx, sy = board.screen(player)
        radial_layer(sx + size * .04, sy - size * .24, size * .28, size * .14, (12, 9, 11), 191)
    finally:
        p.SDL_SetRenderDrawBlendMode(p.renderer, previous.value)
