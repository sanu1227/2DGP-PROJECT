"""석벽에 고정한 레버의 몸체와 회전 손잡이를 입체 면으로 만든다."""

from functools import cache
from math import cos, hypot, pi, radians, sin, tau


IRON = (78, 84, 85)
STONE = (105, 108, 101)
BRONZE = (119, 86, 49)
BRASS = (181, 129, 66)
POLISHED = (220, 174, 102)
PIVOT_HEIGHT = 1.105


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(vector):
    length = hypot(*vector)
    return tuple(value / length for value in vector) if length else (0., 0., 0.)


def ring_faces(back, front, color):
    yield front, color
    yield back[::-1], color
    for index in range(len(back)):
        following = (index + 1) % len(back)
        yield (back[index], back[following], front[following], front[index]), color


def extrude(profile, back, front, color):
    return ring_faces(tuple((x, y, back) for x, y in profile), tuple((x, y, front) for x, y in profile), color)


def block(left, bottom, right, top, back, front, color):
    return extrude(((left, bottom), (right, bottom), (right, top), (left, top)), back, front, color)


def cylinder(start, end, radius, color, *, sides=16, end_radius=None):
    axis = unit(tuple(b - a for a, b in zip(start, end)))
    reference = (0, 0, 1) if abs(axis[2]) < .85 else (0, 1, 0)
    side = unit(cross(reference, axis))
    up = cross(axis, side)

    def ring(center, size):
        return tuple(tuple(c + size * (u * cos(angle) + v * sin(angle)) for c, u, v in zip(center, side, up))
                     for angle in (tau * index / sides for index in range(sides)))

    return ring_faces(ring(start, radius), ring(end, radius if end_radius is None else end_radius), color)


def sphere(center, radius, color):
    segments, bands = 16, 8
    cx, cy, cz = center
    rows = []
    for band in range(1, bands):
        latitude = pi * (band / bands - .5)
        height, width = radius * sin(latitude), radius * cos(latitude)
        rows.append(tuple((cx + width * cos(angle), cy + height, cz + width * sin(angle))
                          for angle in (tau * index / segments for index in range(segments))))
    for index in range(segments):
        following = (index + 1) % segments
        yield ((cx, cy - radius, cz), rows[0][index], rows[0][following]), color
        for lower, upper in zip(rows, rows[1:]):
            yield (lower[index], upper[index], upper[following], lower[following]), color
        yield (rows[-1][index], (cx, cy + radius, cz), rows[-1][following]), color


def dial_point(radius, angle):
    direction = radians(angle)
    return radius * cos(direction), PIVOT_HEIGHT + radius * sin(direction)


def dial_band(inner, outer, begin, end, depth, color):
    return tuple((*dial_point(radius, angle), depth)
                 for radius, angle in ((inner, begin), (outer, begin), (outer, end), (inner, end))), color


@cache
def housing(active):
    """고정된 부품은 레버 상태별로 한 번만 조립한다."""
    mesh = list(block(-.267, .918, .267, .991, -.008, .145, STONE))
    mesh.extend(block(-.276, .973, .276, .996, -.006, .153, IRON))
    for side in (-1, 1):
        center = side * .193
        mesh.extend(block(center - .025, .801, center + .025, .943, -.01, .036, IRON))
        mesh.extend(block(center - .028, .894, center + .028, .93, .01, .117, IRON))
        for height in (.836, .914):
            mesh.extend(cylinder((center, height, .022), (center, height, .045), .011, BRONZE, sides=6))

    mesh.extend(cylinder((0., .025, .024), (0., .922, .024), .019, BRONZE))
    for height in (.24, .55, .82):
        mesh.extend(block(-.033, height - .014, .033, height + .014, -.006, .035, IRON))
        mesh.extend(cylinder((0., height - .015, .024), (0., height + .015, .024), .026, BRASS))

    mesh.extend(block(-.249, .998, .249, 1.055, .022, .151, BRONZE))
    mesh.extend(block(-.237, 1.054, .237, 1.069, .031, .142, BRASS))
    frame = ((-.215, 1.061), (.215, 1.061), *(dial_point(.215, deg) for deg in range(0, 181, 6)))
    panel = ((-.192, 1.069), (.192, 1.069), *(dial_point(.192, deg) for deg in range(0, 181, 6)))
    mesh.extend(extrude(frame, .029, .131, BRONZE))
    mesh.extend(extrude(panel, .13, .146, (56, 60, 59)))
    for angle in range(0, 180, 6):
        mesh.append(dial_band(.191, .205, angle, angle + 6, .149, POLISHED))
        mesh.append(dial_band(.205, .215, angle, angle + 6, .145, BRASS))
    for angle in range(36, 147, 18):
        mesh.append(dial_band(.154, .179, angle, angle + 2.5, .148, (136, 123, 99)))
    for angle in range(67, 113, 6):
        mesh.append(dial_band(.128, .147, angle, angle + 6, .149, (106, 207, 164) if active else (75, 97, 87)))
    for side in (-1, 1):
        center = side * .216
        mesh.extend(cylinder((center, 1.028, .143), (center, 1.028, .161), .018, POLISHED, sides=6))
    mesh.extend(cylinder((0., PIVOT_HEIGHT, .142), (0., PIVOT_HEIGHT, .202), .058, BRASS, end_radius=.051))
    return tuple(mesh)


def rotating_handle(force):
    angle = radians(141 - 95 * force)
    direction = cos(angle), sin(angle)

    def on_arm(distance):
        x, y = direction
        return distance * x, PIVOT_HEIGHT + distance * y, .194 + .21 * distance

    yield from cylinder(on_arm(.02), on_arm(.245), .021, BRONZE, end_radius=.016)
    yield from cylinder(on_arm(.073), on_arm(.093), .024, POLISHED)
    yield from cylinder(on_arm(.204), on_arm(.225), .021, BRASS)
    yield from sphere(on_arm(.248), .039, BRASS)
    yield from cylinder((0., PIVOT_HEIGHT, .197), (0., PIVOT_HEIGHT, .224), .039, POLISHED, end_radius=.034)


def visible_faces(eye, force, active):
    """벽을 향한 면은 빼고 금속 면을 방향에 따라 밝힌다."""
    light = unit((-.48, .72, .54))
    for mesh in (housing(active), rotating_handle(force)):
        for points, color in mesh:
            first, second, third = points[:3]
            normal = unit(cross(tuple(b - a for a, b in zip(first, second)),
                                tuple(c - a for a, c in zip(first, third))))
            if sum((viewer - coord) * direction for viewer, coord, direction in zip(eye, first, normal)) <= 0:
                continue
            incidence = max(0, sum(a * b for a, b in zip(normal, light)))
            shade = .62 + .39 * incidence
            if color in (BRASS, POLISHED, BRONZE):
                shade += .16 * incidence ** 9
            yield points, tuple(min(255, round(channel * shade)) for channel in color)
