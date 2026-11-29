"""아틀라스에서 장식의 고정 부분과 움직이는 부분을 나눠 그린다."""

from ctypes import byref, c_int
from math import cos, degrees, pi, sin

import pico2d.pico2d as p

from game.layout import HEIGHT


# 각 아틀라스 안 소품의 원본 픽셀 좌표.
SHACKLE_PENDULUMS = (
    ((41, 41), ((30, 41, 64, 54), (17, 54, 65, 112))),
    ((83, 41), ((73, 41, 96, 104),)),
    ((125, 41), ((103, 41, 150, 112),)),
    ((166, 41), ((150, 41, 177, 104),)),
)
URN_SEAM = 65
KEY_RAIL_SEAM = 54
KEY_PENDULUMS = ((26, 74, 47), (76, 132, 102), (135, 185, 159))
# 잘라 내는 높이, 주기, 최대 각도, 매달린 부분의 가로 범위와 회전축.
HANGING_PROPS = {
    "forge_amber_signal": (61, 2.6, .22, ((0, 101, 42, 55),)),
    "crypt_mourning_wreath": (30, 1.9, .16, ((0, 119, 59, 24),)),
    "archive_star_prism": (65, 2.35, .25, ((0, 96, 36, 59),)),
    "prison_ration_dipper": (42, 2.8, .25, ((0, 67, 42, 40), (69, 138, 100, 42))),
    "sewer_sample_rack": (61, 3.05, .17, ((8, 61, 35, 56), (61, 111, 86, 56), (111, 164, 134, 56))),
    "treasury_medal_rack": (30, 2.9, .22, ((15, 62, 40, 28), (63, 108, 85, 28), (109, 155, 131, 28))),
    "palace_fanfare_horn": (139, 3.2, .32, ((48, 92, 69, 136),)),
}
# 움직이는 등불의 발광점은 본체와 같은 회전축을 따른다.
HANGING_LIGHTS = {"forge_amber_signal": (-.03, -.27), "archive_star_prism": (-.055, -.19)}
WHEEL_CENTER = (102.5, 110.5)
WHEEL_RADII = (71.5, 72)
WHEEL_SEGMENTS = 48
_WHEEL_POINTS = tuple((cos(2 * pi * i / WHEEL_SEGMENTS), sin(2 * pi * i / WHEEL_SEGMENTS))
                      for i in range(WHEEL_SEGMENTS))
_WHEEL_INDICES = tuple(index for i in range(WHEEL_SEGMENTS)
                       for index in (0, i + 1, (i + 1) % WHEEL_SEGMENTS + 1))
_WHEEL_TRIANGLES = (c_int * len(_WHEEL_INDICES))(*_WHEEL_INDICES)


def sprite_frame(art, asset, x, y, size):
    atlas, (left, top, width, height) = art.region(asset)
    scale = size / max(width, height)
    return atlas, (left, top, width, height), (x - width * scale / 2, HEIGHT - y - height * scale / 2, scale)


def draw_piece(atlas, region, frame, bounds, *, angle=0., pivot=None, lift=0.):
    left, top, right, bottom = bounds
    src_x, src_y = region[:2]
    x, y, scale = frame
    source = p.SDL_Rect(src_x + left, src_y + top, right - left, bottom - top)
    target = p.SDL_FRect(x + left * scale, y + top * scale - lift,
                        (right - left) * scale, (bottom - top) * scale)
    anchor = p.SDL_FPoint((pivot[0] - left) * scale, (pivot[1] - top) * scale) if pivot else None
    p.SDL_RenderCopyExF(p.renderer, atlas.texture, byref(source), byref(target), degrees(angle),
                       byref(anchor) if anchor else None, p.SDL_FLIP_NONE)


def draw_shackles(art, asset, x, y, size, age, focus):
    atlas, region, frame = sprite_frame(art, asset, x, y, size)
    for index, (pivot, pieces) in enumerate(SHACKLE_PENDULUMS):
        swing = (.12 + .17 * focus) * sin(age * 3.0 + index * .93)
        for bounds in pieces:
            draw_piece(atlas, region, frame, bounds, angle=swing, pivot=pivot)
    # 고정된 쇠봉과 양옆 브래킷은 쇠고리의 회전축 위에 남겨 둔다.
    width = region[2]
    for bounds in ((0, 0, width, 43), (0, 43, 28, 55), (179, 43, width, 55)):
        draw_piece(atlas, region, frame, bounds)


def draw_flywheel(art, asset, x, y, size, age, focus):
    draw_rotating_inset(art, asset, x, y, size, WHEEL_CENTER, WHEEL_RADII, age * 1.85)


def draw_pressure_gauge(art, asset, x, y, size, age, focus):
    # 눈금 없는 둥근 문자판 안에서만 바늘이 움직인다.
    angle = (.46 + .19 * focus) * sin(age * 1.95) + .095 * sin(age * 12)
    draw_rotating_inset(art, asset, x, y, size, (46., 74.), (28., 26.5), angle)


def draw_rotating_inset(art, asset, x, y, size, center, radii, angle):
    art.draw(asset, x, y, size)
    atlas, region, (left, top, scale) = sprite_frame(art, asset, x, y, size)
    src_left, src_top = region[:2]
    cx, cy = center
    rx, ry = radii
    sine, cosine = sin(angle), cos(angle)
    mesh = (p.SDL_Vertex * (WHEEL_SEGMENTS + 1))()
    white = p.SDL_Color(255, 255, 255, 255)
    for index, (dx, dy) in enumerate(((0., 0.), *_WHEEL_POINTS)):
        u = (src_left + cx + rx * dx) / atlas.w
        v = (src_top + cy + ry * dy) / atlas.h
        world_x = left + (cx + rx * (cosine * dx - sine * dy)) * scale
        world_y = top + (cy + ry * (sine * dx + cosine * dy)) * scale
        mesh[index] = p.SDL_Vertex(p.SDL_FPoint(world_x, world_y), white, p.SDL_FPoint(u, v))
    p.SDL_RenderGeometry(p.renderer, atlas.texture, mesh, len(mesh), _WHEEL_TRIANGLES, len(_WHEEL_TRIANGLES))


def draw_urn(art, asset, x, y, size, age, focus):
    atlas, region, frame = sprite_frame(art, asset, x, y, size)
    width, height = region[2:]
    lift = size * (.025 + .035 * focus) * (.5 - .5 * cos(age * 2.15)) ** 2
    draw_piece(atlas, region, frame, (0, URN_SEAM, width, height))
    draw_piece(atlas, region, frame, (0, 0, width, URN_SEAM + 1), lift=lift)


def draw_jailer_keys(art, asset, x, y, size, age, focus):
    atlas, region, frame = sprite_frame(art, asset, x, y, size)
    width, height = region[2:]
    for index, (left, right, pivot_x) in enumerate(KEY_PENDULUMS):
        angle = (.11 + .085 * focus) * sin(age * 2.6 + index * 1.1)
        draw_piece(atlas, region, frame, (left, KEY_RAIL_SEAM, right, height),
                   angle=angle, pivot=(pivot_x, KEY_RAIL_SEAM))
    draw_piece(atlas, region, frame, (0, 0, width, KEY_RAIL_SEAM + 1))


def draw_hanging_prop(art, asset, x, y, size, age, focus):
    atlas, region, frame = sprite_frame(art, asset, x, y, size)
    width, height = region[2:]
    seam, speed, maximum, pieces = HANGING_PROPS[asset]
    strength = maximum * (.68 + .32 * focus)
    fixed_left = 0
    for index, (left, right, px, py) in enumerate(pieces):
        if fixed_left < left:
            draw_piece(atlas, region, frame, (fixed_left, seam, left, height))
        angle = strength * sin(age * speed + index * 1.67)
        draw_piece(atlas, region, frame, (left, seam, right, height), angle=angle, pivot=(px, py))
        fixed_left = right
    if fixed_left < width:
        draw_piece(atlas, region, frame, (fixed_left, seam, width, height))
    draw_piece(atlas, region, frame, (0, 0, width, seam + 1))

    if asset in HANGING_LIGHTS:
        dx, dy = HANGING_LIGHTS[asset]
        _, _, px, py = pieces[0]
        scale = frame[2]
        local_x = (width / 2 - px) * scale + size * dx
        local_y = (height / 2 - py) * scale - size * dy
        angle = strength * sin(age * speed)
        return (
            x + local_x * (cos(angle) - 1) - local_y * sin(angle),
            y - local_x * sin(angle) - local_y * (cos(angle) - 1),
        )
    return x, y


MOVING_SCENERY = {
    "prison_shackles": draw_shackles,
    "relay_flywheel": draw_flywheel,
    "crypt_urn": draw_urn,
    "prison_jailer_keys": draw_jailer_keys,
    "relay_pressure_gauge": draw_pressure_gauge,
    **dict.fromkeys(HANGING_PROPS, draw_hanging_prop),
}
