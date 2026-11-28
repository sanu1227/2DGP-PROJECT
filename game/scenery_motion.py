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
    art.draw(asset, x, y, size)
    atlas, region, (left, top, scale) = sprite_frame(art, asset, x, y, size)
    src_left, src_top = region[:2]
    cx, cy = WHEEL_CENTER
    rx, ry = WHEEL_RADII
    angle = age * 1.85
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


MOVING_SCENERY = {
    "prison_shackles": draw_shackles,
    "relay_flywheel": draw_flywheel,
    "crypt_urn": draw_urn,
    "prison_jailer_keys": draw_jailer_keys,
}
