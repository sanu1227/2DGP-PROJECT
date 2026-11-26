"""기존 아트에 고정된 파손 흔적을 더한다. 지형과 게임 상태는 바꾸지 않는다."""

from contextlib import contextmanager
from ctypes import byref, c_ubyte
from math import hypot


def draw_rubble_track(board, track):
    """두 광로 사이에서 차광 블록이 움직일 레일과 양 끝의 멈춤쇠."""
    if not track:
        return
    import pico2d.pico2d as p

    (x1, y1), (x2, y2) = map(board.screen, sorted(track))
    dx, dy = x2 - x1, y2 - y1
    length = hypot(dx, dy)
    offset = board.half_width * .24
    ox, oy = -dy / length * offset, dx / length * offset
    x1, y1, x2, y2 = x1 - dx * .37, y1 - dy * .37, x2 + dx * .37, y2 + dy * .37
    for x, y in ((x1, y1), (x2, y2)):
        p.draw_line(x - ox * 1.25, y - oy * 1.25, x + ox * 1.25, y + oy * 1.25, 179, 140, 80)
    for sign in (-1, 1):
        ax, ay = ox * sign, oy * sign
        for lift, color in ((-2, (27, 25, 24)), (-1, (78, 66, 53)), (0, (156, 133, 100))):
            p.draw_line(x1 + ax, y1 + ay + lift, x2 + ax, y2 + ay + lift, *color)
        for x, y in ((x1, y1), (x2, y2)):
            p.draw_circle(x + ax, y + ay, 2, 189, 157, 105, filled=True)


def draw_mirror_mounts(board, mounts):
    """거울을 밀 수 있는 칸의 황동 모서리."""
    import pico2d.pico2d as p

    for x, y in mounts:
        for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            corner = board.screen((x + .38 * dx, y + .38 * dy))
            for endpoint in ((x + .23 * dx, y + .38 * dy), (x + .38 * dx, y + .23 * dy)):
                end = board.screen(endpoint)
                p.draw_line(corner[0], corner[1] - 1, end[0], end[1] - 1, 43, 31, 25)
                p.draw_line(*corner, *end, 168, 120, 71)
            p.draw_circle(*corner, 2, 207, 162, 96, filled=True)


@contextmanager
def texture_tint(texture, tint):
    """공유 아틀라스의 기존 RGB를 보관하고, 그리기가 실패해도 복원한다."""
    if tint is None:
        yield
        return
    import pico2d.pico2d as p

    previous = (c_ubyte(), c_ubyte(), c_ubyte())
    if p.SDL_GetTextureColorMod(texture, *(byref(channel) for channel in previous)) != 0:
        raise RuntimeError("배경 아틀라스의 기존 색상을 읽지 못했습니다.")
    try:
        if p.SDL_SetTextureColorMod(texture, *tint) != 0:
            raise RuntimeError("배경 아틀라스의 색상을 적용하지 못했습니다.")
        yield
    finally:
        p.SDL_SetTextureColorMod(texture, *(channel.value for channel in previous))
