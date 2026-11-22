"""게임 안에서 격자에 배선을 그리고 기존 구간을 바꾼다."""

from ctypes import byref
from time import perf_counter

import pico2d.pico2d as p

from game.comic import rounded
from game.field_art import PAPER_EDGE, PAPER_GRID, PAPER_INK, PAPER_WALL
from game.front_end import Button, bevel
from game.layout import WIDTH, HEIGHT
from game.levels import Wire
from game.navigation import TopDownBoard
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


INK = (244, 235, 211)
MUTED = (175, 196, 188)
TEAL = (126, 224, 201)
GOLD = (239, 193, 103)
PEN = ((15, 85, 77), (133, 81, 23))
PAPER_BOUNDS = (828, 159, 1553, 803)
CANVAS_PAPER = (-2, -2, WIDTH + 2, HEIGHT + 2)
TAKE_OUT_SECONDS = .37
ZOOM_SECONDS = .33
SPLIT_SECONDS = .30
OPENING_SECONDS = TAKE_OUT_SECONDS + ZOOM_SECONDS + SPLIT_SECONDS

BUTTONS = (Button("undo", "Z  되돌리기", (833, 37, 1020, 99)),
           Button("cancel", "Esc  닫기", (1041, 37, 1228, 99)),
           Button("apply", "Enter  적용", (1249, 37, 1525, 99)))


def box(bounds, color, filled=True):
    p.draw_rectangle(*bounds, *color, filled=filled)


def move_bounds(start, end, progress):
    return tuple(a + (b - a) * progress for a, b in zip(start, end))


class BlueprintEditor:
    def __init__(self, game):
        level = game.level
        self.room = TopDownBoard(level.width, level.height, viewport=(80, 184, 740, 774))
        self.paper = TopDownBoard(level.width, level.height, viewport=(860, 184, 1520, 774))
        self.terminals = level.paint_plates | level.paint_gates
        self.walls = level.wire_walls
        self.wires = game.state.wires
        self.history: list[tuple[Wire, ...]] = []
        self.stroke = []
        self.owner = None
        self.dragging = False
        self.notice = ""
        self.opened_at = perf_counter()
        self.opening_skipped = False

    def wire_at(self, cell):
        return next((wire for wire in self.wires if cell in wire.path), None)

    def start(self, cell):
        if cell is None:
            return
        if self.stroke:
            self.dragging = cell == self.stroke[-1]
            if not self.dragging:
                self.notice = "마지막 점에서 이어 그리거나 우클릭으로 취소하세요."
            return
        owner = self.wire_at(cell)
        if owner is not None or cell in self.terminals:
            self.owner = owner
            self.stroke = [cell]
            self.dragging = True
            self.notice = ""

    def extend(self, target):
        if not self.dragging or target is None:
            return
        while self.stroke[-1] != target:
            x, y = self.stroke[-1]
            dx, dy = target[0] - x, target[1] - y
            cell = (x + (1 if dx > 0 else -1), y) if abs(dx) >= abs(dy) else (x, y + (1 if dy > 0 else -1))
            if cell in self.walls:
                self.notice = "회색 칸을 피해 그리세요."
                break
            if cell in self.stroke:
                del self.stroke[self.stroke.index(cell) + 1:]
            else:
                self.stroke.append(cell)
            self.notice = ""

    def revised_path(self, game):
        stroke = tuple(self.stroke)
        start, end = stroke[0], stroke[-1]
        level = game.level
        if self.owner is None:
            if start in level.paint_plates and end in level.paint_gates:
                return stroke
            if start in level.paint_gates and end in level.paint_plates:
                return stroke[::-1]
            return None

        old = self.owner.path
        first = old.index(start)
        if end in old:
            last = old.index(end)
            if first < last:
                return old[:first] + stroke + old[last + 1:]
            return old[:last] + stroke[::-1] + old[first + 1:]
        if end in level.paint_gates and start != self.owner.gate:
            return old[:first] + stroke
        if end in level.paint_plates and start != self.owner.plate:
            return stroke[::-1] + old[first + 1:]
        return None

    def change(self, wires):
        if wires != self.wires:
            self.history.append(self.wires)
            self.wires = wires

    def cancel_stroke(self):
        self.stroke.clear()
        self.owner = None
        self.dragging = False
        self.notice = ""

    def finish(self, game, cell):
        if not self.dragging:
            return
        self.extend(cell)
        self.dragging = False
        if len(self.stroke) < 2:
            self.cancel_stroke()
            return
        path = self.revised_path(game) if cell == self.stroke[-1] else None
        if path is None:
            if not self.notice:
                self.notice = "마지막 점에서 문이나 기존 선까지 이어 그리세요."
            return
        wire = Wire(path)
        if self.owner is None:
            candidate = self.wires + (wire,)
        else:
            candidate = tuple(wire if previous == self.owner else previous for previous in self.wires)
        try:
            game.validate_wiring(candidate)
        except ValueError as error:
            self.notice = str(error)
            return
        self.change(candidate)
        self.cancel_stroke()

    def undo(self):
        if self.stroke:
            self.cancel_stroke()
        elif self.history:
            self.wires = self.history.pop()
            self.notice = ""

    def activate(self, action):
        if action == "undo":
            self.undo()
        elif action == "apply" and self.stroke:
            self.notice = "그리고 있는 선을 마무리하거나 우클릭으로 취소하세요."
        else:
            return action
        return None

    def handle(self, game, event):
        if event.type == p.SDL_KEYDOWN:
            action = {p.SDLK_ESCAPE: "cancel", p.SDLK_b: "cancel", p.SDLK_z: "undo",
                      p.SDLK_RETURN: "apply", p.SDLK_KP_ENTER: "apply"}.get(event.key)
            if action is not None:
                return self.activate(action)
        elif event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP):
            point = event.x, HEIGHT - 1 - event.y
            cell = self.paper.pick(*point)
            if event.type == p.SDL_MOUSEMOTION:
                self.extend(cell)
            elif event.type == p.SDL_MOUSEBUTTONDOWN:
                if cell is not None:
                    self.opening_skipped = True
                if event.button == p.SDL_BUTTON_LEFT:
                    for button in BUTTONS:
                        if button.contains(point):
                            return self.activate(button.action)
                    self.start(cell)
                elif event.button == p.SDL_BUTTON_RIGHT:
                    if self.stroke:
                        self.cancel_stroke()
                    elif (wire := self.wire_at(cell)) is not None:
                        self.change(tuple(other for other in self.wires if other != wire))
                        self.notice = ""
            elif event.button == p.SDL_BUTTON_LEFT:
                self.finish(game, cell)
        return None

    def draw_axes(self, view, grid, color):
        ax, ay = grid.origin
        offset = grid.half_width + 17
        for col in range(grid.width):
            view.centered(grid.screen((col, 0))[0], ay + offset, str(col + 1), 16, color)
        for row in range(grid.height):
            view.centered(ax - offset, grid.screen((0, row))[1], str(row + 1), 16, color)

    def draw_paper(self, view, level, bounds=PAPER_BOUNDS, *, ink=1):
        view.field_art.paper(*bounds)
        if ink <= 0:
            return
        left, bottom, right, top = bounds
        base_left, base_bottom, base_right, base_top = PAPER_BOUNDS
        sx = (right - left) / (base_right - base_left)
        sy = (top - bottom) / (base_top - base_bottom)
        half_x, half_y = self.paper.half_width * sx, self.paper.half_width * sy
        scale = min(sx, sy)

        def screen(cell):
            x, y = self.paper.screen(cell)
            return left + (x - base_left) * sx, bottom + (y - base_bottom) * sy

        grid_color = (*PAPER_GRID, round(255 * ink))
        ink_color = (*PAPER_INK, round(255 * ink))
        wall_color = (*PAPER_WALL[:3], round(PAPER_WALL[3] * ink))
        with alpha_blend():
            for y in range(level.height):
                for x in range(level.width):
                    cell = (x, y)
                    px, py = screen(cell)
                    tile = (px - half_x, py - half_y, px + half_x, py + half_y)
                    if cell in self.walls:
                        box(tile, wall_color)
                    else:
                        p.draw_circle(px, py, max(1, round(2 * scale)), *grid_color, filled=True)
                    box(tile, grid_color, filled=False)
                    if cell in level.paint_plates:
                        box((px - 13 * sx, py - 5 * sy, px + 13 * sx, py + 5 * sy), ink_color, filled=False)
                        p.draw_line(px - 15 * sx, py - 9 * sy, px + 15 * sx, py - 9 * sy, *ink_color)
                    elif cell in level.paint_gates:
                        box((px - 9 * sx, py - 12 * sy, px + 9 * sx, py + 12 * sy), ink_color, filled=False)
                        for offset in (-3, 3):
                            px_offset = px + offset * sx
                            p.draw_line(px_offset, py - 12 * sy, px_offset, py + 12 * sy, *ink_color)
            for index, wire in enumerate(self.wires):
                color = (152, 162, 151) if wire == self.owner else PEN[index % len(PEN)]
                self.draw_line(wire.path, (*color, round(255 * ink)), screen, scale)
            if self.stroke:
                self.draw_line(self.stroke, (33, 138, 112), screen, scale)
                p.draw_circle(*screen(self.stroke[-1]), max(1, round(7 * scale)), 33, 138, 112)
        if bounds == PAPER_BOUNDS:
            self.draw_axes(view, self.paper, PAPER_INK)

    @staticmethod
    def draw_line(path, color, screen, scale):
        edge = 2 * scale
        for start, end in zip(path, path[1:]):
            x, y = screen(start)
            nx, ny = screen(end)
            box((min(x, nx) - edge, min(y, ny) - edge, max(x, nx) + edge, max(y, ny) + edge), color)

    def draw(self, view, game):
        elapsed = max(0, perf_counter() - self.opened_at)
        if self.opening_skipped or elapsed >= OPENING_SECONDS:
            self.draw_split(view, game, PAPER_BOUNDS)
        elif elapsed < TAKE_OUT_SECONDS + ZOOM_SECONDS:
            self.draw_opening(view, game, elapsed)
        else:
            dock = smooth((elapsed - TAKE_OUT_SECONDS - ZOOM_SECONDS) / SPLIT_SECONDS)
            self.draw_split(view, game, move_bounds(CANVAS_PAPER, PAPER_BOUNDS, dock))

    def draw_opening(self, view, game, elapsed):
        gesture = min(1, elapsed / TAKE_OUT_SECONDS)
        held, opacity = view.draw_blueprint_opening(game, gesture)
        zoom = smooth((elapsed - TAKE_OUT_SECONDS) / ZOOM_SECONDS)
        focus = smooth(gesture)
        with alpha_blend():
            box((0, 0, WIDTH - 1, HEIGHT - 1), (12, 19, 23, round(68 * focus + 132 * zoom)))
            if opacity:
                left, bottom, right, top = held
                radial_layer((left + right) / 2, (bottom + top) / 2,
                             126, 102, (231, 178, 105), round(65 * opacity * (1 - zoom)))
        if zoom:
            bounds = move_bounds(held, CANVAS_PAPER, zoom ** 1.30)
            self.draw_paper(view, game.level, bounds, ink=smooth((zoom - .12) / .60))
        elif opacity:
            view.field_art.paper(*held, opacity=opacity)

    def draw_split(self, view, game, paper_bounds):
        box((0, 0, WIDTH - 1, HEIGHT - 1), (13, 22, 25))
        view.text(42, 906, "마력 배선", 48, INK)
        view.text(320, 902, game.level.title, 22, MUTED)
        view.text(42, 843, "현재 방", 26, GOLD)
        view.text(822, 843, "도면", 26, TEAL)
        used = sum(wire.length for wire in self.wires)
        limit = game.level.wire_limit
        budget = f"도선 {used} / {limit}칸" if limit is not None else f"도선 {used}칸"
        counter = f"{budget}     연결 {len(self.wires)} / {game.level.wire_slots}"
        view.text(1557 - view.text_width(counter, 22), 843, counter, 22, TEAL)

        rounded((42, 153, 779, 809), 12, (24, 36, 39))
        rounded((822, 153, 1559, 809), 12, PAPER_EDGE)
        clip = p.to_sdl_rect(51, 162, 719, 637)
        p.SDL_RenderSetClipRect(p.renderer, byref(clip))
        try:
            view.draw_blueprint_room(game, self.room)
        finally:
            p.SDL_RenderSetClipRect(p.renderer, None)
        self.draw_axes(view, self.room, MUTED)

        if self.notice:
            view.text(42, 119, self.notice, 22, GOLD)
        elif len(self.stroke) > 1:
            view.text(42, 119, f"그리는 구간 {len(self.stroke) - 1}칸", 22, TEAL)
        view.text(42, 86, "발판과 문을 드래그로 이어요.", 22, INK)
        view.text(42, 48, "선 위에서 드래그하면 일부 수정  ·  우클릭으로 선 지우기", 18, MUTED)
        for button in BUTTONS:
            primary = button.action == "apply"
            bevel(button.bounds, (49, 91, 82) if primary else (30, 46, 48), TEAL if primary else (84, 111, 105))
            left, bottom, right, top = button.bounds
            view.centered((left + right) / 2, (bottom + top) / 2, button.label, 22, INK)
        self.draw_paper(view, game.level, paper_bounds)
