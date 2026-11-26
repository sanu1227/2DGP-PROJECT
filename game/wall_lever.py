"""석벽에 고정한 레버의 몸체와 회전 손잡이를 입체 면으로 만든다."""

from functools import cache
from math import cos, hypot, pi, radians, sin, tau
from typing import NamedTuple


IRON = (78, 84, 85)
STONE = (105, 108, 101)
BRONZE = (119, 86, 49)
BRASS = (181, 129, 66)
POLISHED = (220, 174, 102)
PIVOT_HEIGHT = 1.105
LIGHT = (-.46, .69, .56)


class MeshFace(NamedTuple):
    points: tuple
    color: tuple
    normals: tuple = ()


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(vector):
    length = hypot(*vector)
    return tuple(value / length for value in vector) if length else (0., 0., 0.)


def ring_sides(back, front, color, normals=()):
    for index in range(len(back)):
        following = (index + 1) % len(back)
        vertices = (back[index], back[following], front[following], front[index])
        shades = (normals[index], normals[following], normals[following], normals[index]) if normals else ()
        yield MeshFace(vertices, color, shades)


def ring_faces(back, front, color, normals=()):
    yield MeshFace(front, color)
    yield MeshFace(back[::-1], color)
    yield from ring_sides(back, front, color, normals)


def extrude(profile, back, front, color):
    return ring_faces(tuple((x, y, back) for x, y in profile), tuple((x, y, front) for x, y in profile), color)


def block(left, bottom, right, top, back, front, color):
    return extrude(((left, bottom), (right, bottom), (right, top), (left, top)), back, front, color)


def beveled_block(left, bottom, right, top, back, front, color):
    bevel = min(.009, (top - bottom) * .32)
    rear = ((left, bottom, back), (right, bottom, back), (right, top, back), (left, top, back))
    edge = tuple((x, y, front - bevel) for x, y, _ in rear)
    lip = ((left + bevel, bottom + bevel, front), (right - bevel, bottom + bevel, front),
           (right - bevel, top - bevel, front), (left + bevel, top - bevel, front))
    yield MeshFace(rear[::-1], color)
    yield from ring_sides(rear, edge, color)
    yield from ring_sides(edge, lip, color)
    yield MeshFace(lip, color)


def cylinder(start, end, radius, color, *, sides=16, end_radius=None):
    span = tuple(b - a for a, b in zip(start, end))
    axis = unit(span)
    reference = (0, 0, 1) if abs(axis[2]) < .85 else (0, 1, 0)
    side = unit(cross(reference, axis))
    up = cross(axis, side)

    radial = tuple(tuple(u * cos(angle) + v * sin(angle) for u, v in zip(side, up))
                   for angle in (tau * index / sides for index in range(sides)))

    def ring(center, size):
        return tuple(tuple(c + size * offset for c, offset in zip(center, normal)) for normal in radial)

    end_radius = radius if end_radius is None else end_radius
    taper = (radius - end_radius) / hypot(*span)
    normals = tuple(unit(tuple(a + b * taper for a, b in zip(normal, axis))) for normal in radial) if sides >= 12 else ()
    return ring_faces(ring(start, radius), ring(end, end_radius), color, normals)


def sphere(center, radius, color):
    segments, bands = 20, 8
    cx, cy, cz = center
    rows = []
    for band in range(1, bands):
        latitude = pi * (band / bands - .5)
        height, width = radius * sin(latitude), radius * cos(latitude)
        rows.append(tuple((cx + width * cos(angle), cy + height, cz + width * sin(angle))
                          for angle in (tau * index / segments for index in range(segments))))
    def face(points):
        normals = tuple(((x - cx) / radius, (y - cy) / radius, (z - cz) / radius) for x, y, z in points)
        return MeshFace(points, color, normals)

    for index in range(segments):
        following = (index + 1) % segments
        yield face(((cx, cy - radius, cz), rows[0][index], rows[0][following]))
        for lower, upper in zip(rows, rows[1:]):
            yield face((lower[index], upper[index], upper[following], lower[following]))
        yield face((rows[-1][index], (cx, cy + radius, cz), rows[-1][following]))


def dial_point(radius, angle):
    direction = radians(angle)
    return radius * cos(direction), PIVOT_HEIGHT + radius * sin(direction)


def dial_band(inner, outer, begin, end, depth, color, *, edge_depth=None):
    edge = depth if edge_depth is None else edge_depth
    points = ((*dial_point(inner, begin), depth), (*dial_point(outer, begin), edge),
              (*dial_point(outer, end), edge), (*dial_point(inner, end), depth))
    return MeshFace(points, color)


@cache
def housing(active):
    """고정된 부품은 레버 상태별로 한 번만 조립한다."""
    mesh = list(beveled_block(-.267, .918, .267, .991, -.008, .145, STONE))
    mesh.extend(beveled_block(-.276, .973, .276, .996, -.006, .153, IRON))
    for side in (-1, 1):
        center = side * .193
        mesh.extend(block(center - .025, .801, center + .025, .943, -.01, .036, IRON))
        mesh.extend(cylinder((center, .855, .025), (center, .929, .114), .019, IRON, sides=8))
        for height in (.836, .914):
            mesh.extend(cylinder((center, height, .022), (center, height, .045), .011, BRONZE, sides=6))

    mesh.extend(cylinder((0., -.008, .024), (0., .922, .024), .019, BRONZE))
    mesh.extend(cylinder((0., .003, .027), (0., .055, .027), .032, IRON, end_radius=.025))
    for height in (.24, .55, .82):
        mesh.extend(block(-.033, height - .014, .033, height + .014, -.006, .035, IRON))
        mesh.extend(cylinder((0., height - .015, .024), (0., height + .015, .024), .026, BRASS))

    mesh.extend(beveled_block(-.249, .998, .249, 1.055, .022, .151, BRONZE))
    mesh.extend(beveled_block(-.237, 1.054, .237, 1.069, .031, .142, BRASS))
    frame = ((-.215, 1.061), (.215, 1.061), *(dial_point(.215, deg) for deg in range(0, 181, 6)))
    panel = ((-.192, 1.069), (.192, 1.069), *(dial_point(.192, deg) for deg in range(0, 181, 6)))
    mesh.extend(extrude(frame, .029, .131, BRONZE))
    mesh.extend(extrude(panel, .13, .146, (56, 60, 59)))
    for angle in range(0, 180, 6):
        mesh.append(dial_band(.184, .195, angle, angle + 6, .148, BRONZE, edge_depth=.158))
        mesh.append(dial_band(.195, .204, angle, angle + 6, .158, POLISHED))
        mesh.append(dial_band(.204, .215, angle, angle + 6, .158, BRASS, edge_depth=.135))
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


def visible_faces(eye, mesh):
    """벽을 향한 면은 빼고 금속 면을 방향에 따라 밝힌다."""
    for points, color, normals in mesh:
        first, second, third = points[:3]
        normal = unit(cross(tuple(b - a for a, b in zip(first, second)),
                            tuple(c - a for a, c in zip(first, third))))
        if sum((viewer - coord) * direction for viewer, coord, direction in zip(eye, first, normal)) <= 0:
            continue
        colors = []
        metallic = color in (BRASS, POLISHED, BRONZE)
        for point, direction in zip(points, normals or (normal,) * len(points)):
            diffuse = max(0, sum(a * b for a, b in zip(direction, LIGHT)))
            shade = .48 + .52 * diffuse
            shine = 0.
            if metallic:
                towards_eye = unit(tuple(a - b for a, b in zip(eye, point)))
                half_angle = unit(tuple(a + b for a, b in zip(LIGHT, towards_eye)))
                shine = 56 * max(0, sum(a * b for a, b in zip(direction, half_angle))) ** 16
            colors.append((*tuple(min(255, round(channel * shade + shine)) for channel in color), 255))
        yield points, tuple(colors)
