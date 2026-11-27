"""도선, 점등된 단자, 방 안의 차단 효과."""

from math import cos, hypot, sin

import pico2d.pico2d as p

from game.gate_art import uses_stone_gateways
from game.levels import DIRECTIONS
from game.mechanics import wire_obstructions
from game.play_effects import alpha_blend


AMBER = (230, 174, 86)
TEAL = (114, 213, 188)
RED = (251, 126, 105)
DIM = (143, 119, 83)
JACKET = (39, 31, 28)
HIGHLIGHT = (254, 242, 196)


def point_on_edge(start, end, t):
    return start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t


def edge_pieces(points):
    edges = tuple(zip(points, points[1:]))
    lengths = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in edges]
    total = sum(lengths)
    traveled = 0.
    for (start, end), length in zip(edges, lengths):
        if length:
            yield start, end, traveled / total, (traveled + length) / total
            traveled += length


def conduit_edge(board, port, wall, floor_anchor):
    floor_center, wall_center = board.screen(port), board.screen(wall)
    if floor_center[0] == wall_center[0]:
        return floor_anchor, wall_center
    # 황동관 입구에 닿기 전에 바닥 도선의 높이에서 통로 중심선으로 맞춘다.
    lead_x, lead_y = point_on_edge(floor_center, wall_center, .24)
    offset = floor_anchor[1] - floor_center[1]
    return floor_anchor, (lead_x, lead_y + offset), (lead_x, lead_y), wall_center


def cable(start, end, color, live):
    x, y = start
    nx, ny = end
    magnitude = max(1, hypot(nx - x, ny - y))
    dx, dy = (y - ny) / magnitude, (nx - x) / magnitude
    for offset in (-2, -1, 0, 1, 2):
        p.draw_line(x + dx * offset, y + dy * offset, nx + dx * offset, ny + dy * offset,
                    *(JACKET if abs(offset) == 2 else color))
    if live:
        p.draw_line(x, y, nx, ny, *HIGHLIGHT, 143)


def socket(art, center, size, kind, color, lit=False):
    x, y = center
    if lit:
        p.draw_circle(x, y, round(size * .55), *color, 43, filled=True)
    art.terminal(x, y, size)
    radius = max(4, round(size * .22))
    if kind == "plate":
        p.draw_rectangle(x - radius, y - 2, x + radius, y + 2, *color)
        p.draw_line(x - radius, y - 5, x + radius, y - 5, *color)
    elif kind == "gate":
        for dx in (-radius + 1, 0, radius - 1):
            p.draw_line(x + dx, y - radius, x + dx, y + radius, *color)
    else:
        for offset in (-1, 0, 1):
            p.draw_line(x - radius, y - radius + offset, x + radius, y + radius + offset, *color)
            p.draw_line(x - radius, y + radius + offset, x + radius, y - radius + offset, *color)


class CircuitFeedback:
    def __init__(self):
        self.connected_at = {}
        self.blocked_at = {}

    def changed(self, game, previous, now):
        level, state = game.level, game.state
        new_connections, new_blocks = {}, {}
        for wire in state.wires:
            if wire not in previous.wires or (game.gate_status(wire.gate, state) == "open"
                                              and game.gate_status(wire.gate, previous) != "open"):
                new_connections[wire] = now
            elif wire in self.connected_at:
                new_connections[wire] = self.connected_at[wire]
            old_blocks = dict(wire_obstructions(level, previous, wire)) if wire in previous.wires else {}
            for pos, obstacle in wire_obstructions(level, state, wire):
                if old_blocks.get(pos) != obstacle:
                    new_blocks[pos] = now
                elif pos in self.blocked_at:
                    new_blocks[pos] = self.blocked_at[pos]
        self.connected_at, self.blocked_at = new_connections, new_blocks

    def draw(self, game, board, art, now, *, visible=None):
        level, state = game.level, game.state
        hinges = level.hinged_gates
        conduits = game.known_conduits & set(level.conduit_ports.values())
        recessed_gates = level.paint_gates if uses_stone_gateways(level) else frozenset()

        def point(cell):
            x, y = board.screen(cell)
            if cell in conduits:
                return x, y
            if direction := hinges.get(cell):
                dx, dy = DIRECTIONS[direction]
                # 문짝에서 벗어나도록 단자를 문틀 쪽으로 옮긴다.
                x += board.half_width * (.44 * dx - .54 * dy)
                y -= board.half_height * (.44 * dy + .54 * dx)
            return x, y - board.half_height * .48

        def edge(start, end):
            # 철창에 닿는 마지막 도선은 석벽 속을 지나간다.
            if level.id == "stage_01" and (start in recessed_gates or end in recessed_gates):
                return ()
            if end in conduits and level.conduit_ports.get(start) == end:
                return conduit_edge(board, start, end, point(start))
            if start in conduits and level.conduit_ports.get(end) == start:
                return conduit_edge(board, end, start, point(end))[::-1]
            return point(start), point(end)

        size = max(22, min(32, round(board.half_width * .66)))
        with alpha_blend():
            for index, wire in enumerate(state.wires):
                obstructions = dict(wire_obstructions(level, state, wire))
                live = game.gate_status(wire.gate, state) == "open"
                signal = (AMBER, TEAL)[index % 2]
                color = signal if live else DIM
                self.draw_wire(wire, edge, color, live, obstructions, now, visible=visible,
                               recessed=wire.gate in recessed_gates)
                for cell in obstructions:
                    if visible is not None and cell not in visible:
                        continue
                    x, y = point(cell)
                    socket(art, (x, y), size, "break", RED)
                    age = now - self.blocked_at.get(cell, now - 1)
                    if 0 <= age < .40:
                        for index in range(5):
                            angle = index * 2.4
                            radius = size * .3 + age * size * 1.8
                            px, py = x + cos(angle) * radius, y + sin(angle) * radius * .64
                            p.draw_line(px, py, px + cos(angle) * 4, py + sin(angle) * 4,
                                        *RED, round(192 * (1 - age / .40)))
            for cell in level.paint_plates:
                if visible is not None and cell not in visible:
                    continue
                pressed = game.plate_pressed(cell)
                socket(art, point(cell), size, "plate", TEAL if pressed else AMBER, pressed)
            for cell in level.paint_gates - recessed_gates:
                if visible is not None and cell not in visible:
                    continue
                opened = game.gate_status(cell) == "open"
                socket(art, point(cell), size, "gate", TEAL if opened else AMBER, opened)

    def draw_wire(self, wire, edge, color, live, obstructions, now, *, visible=None, recessed=False):
        began = self.connected_at.get(wire)
        pulse = None
        if live:
            age = now if began is None else max(0, now - began)
            pulse = (age * 5) % (wire.length + .8)
        elif began is not None and 0 <= now - began < wire.length / 10 and not obstructions:
            pulse = (now - began) * 10
        for index, (start, end) in enumerate(zip(wire.path, wire.path[1:])):
            if visible is not None and (start not in visible or end not in visible):
                continue
            left = .22 if start in obstructions else 0
            right = .78 if end in obstructions else 1
            if recessed and end == wire.gate:
                right = min(right, .70)
            for a, b, begin, finish in edge_pieces(edge(start, end)):
                lo, hi = max(left, begin), min(right, finish)
                if lo >= hi:
                    continue
                span = finish - begin
                cable(point_on_edge(a, b, (lo - begin) / span), point_on_edge(a, b, (hi - begin) / span), color, live)
                if pulse is not None:
                    glow_start, glow_end = max(lo, pulse - index - .38), min(hi, pulse - index)
                    if glow_start < glow_end:
                        p.draw_line(*point_on_edge(a, b, (glow_start - begin) / span),
                                    *point_on_edge(a, b, (glow_end - begin) / span), *HIGHLIGHT)
