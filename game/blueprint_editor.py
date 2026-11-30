"""게임 안에서 격자에 배선을 그리고 기존 구간을 바꾼다."""

from ctypes import byref
from dataclasses import dataclass
from itertools import chain
from time import perf_counter

import pico2d.pico2d as p

from game.blueprint_ink import crossings, draw_ink, draw_tool
from game.circuit_art import RED, point_on_edge
from game.field_art import PAPER_GRID, PAPER_INK, PAPER_WALL
from game.front_end import Button, bevel
from game.layout import WIDTH, HEIGHT
from game.model import WiringDraft
from game.levels import Wire
from game.navigation import TopDownBoard
from game.play_effects import alpha_blend
from game.room_sections import explored_room, room_section
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


INK = (244, 235, 211)
MUTED = (175, 196, 188)
TEAL = (126, 224, 201)
GOLD = (239, 193, 103)
PEN = ((15, 85, 77), (133, 81, 23))
TRAP_WARNING = (153, 91, 27)
TRAP_BLOCK = (165, 52, 37)
CONDUIT = (31, 107, 117)
PAPER_BOUNDS = (18, 126, WIDTH - 18, HEIGHT - 85)
GRID_VIEWPORT = (64, 170, WIDTH - 64, HEIGHT - 127)
TAKE_OUT_SECONDS = .37
ZOOM_SECONDS = .33
OPENING_SECONDS = TAKE_OUT_SECONDS + ZOOM_SECONDS
RETURN_SECONDS = .39
STOW_SECONDS = .29
REVERSE_SPEED = 1.35

BUTTONS = (Button("undo", "한 획 되돌리기", (833, 37, 1020, 99)),
           Button("cancel", "초안 보관하고 닫기", (1028, 37, 1240, 99)),
           Button("apply", "Space  적용", (1249, 37, 1525, 99)))
TOOLS = (Button("pencil", "연필", (770, 884, 882, 930)),
         Button("eraser", "지우개", (894, 884, 1019, 930)))


def box(bounds, color, filled=True):
    p.draw_rectangle(*bounds, *color, filled=filled)


def draw_trap_mark(x, y, dx, dy, color, *, active):
    if active:
        p.draw_line(x - dx, y - dy, x + dx, y + dy, *color)
        p.draw_line(x - dx, y + dy, x + dx, y - dy, *color)
    else:
        p.draw_line(x - dx, y - dy, x, y + dy, *color)
        p.draw_line(x, y + dy, x + dx, y - dy, *color)
        p.draw_line(x + dx, y - dy, x - dx, y - dy, *color)


def move_bounds(start, end, progress):
    return tuple(a + (b - a) * progress for a, b in zip(start, end))


@dataclass(frozen=True)
class Closing:
    action: str
    began: float
    opened_seconds: float
    sheet: tuple[float, float, float, float] | None

    @property
    def duration(self):
        return RETURN_SECONDS + STOW_SECONDS if self.sheet else self.opened_seconds / REVERSE_SPEED


class BlueprintEditor:
    paper_bounds = PAPER_BOUNDS
    grid_viewport = GRID_VIEWPORT
    buttons = BUTTONS
    tools = TOOLS

    def __init__(self, game, *, limit_to_discovered=True):
        level = game.level
        self.paper = TopDownBoard(level.width, level.height, viewport=self.grid_viewport)
        self.section = room_section(level, game.state.player) if limit_to_discovered else None
        if self.section is None:
            self.visible = frozenset((x, y) for y in range(level.height) for x in range(level.width))
        else:
            explored = explored_room(game)
            self.visible = explored.floor | explored.walls
        self.terminals = level.paint_plates | level.paint_gates
        self.conduits = game.known_conduits
        self.marked_conduit = None
        self.mark_began = None
        self.walls = game.wire_walls
        self.active_traps = level.traps if game.state.active else frozenset()
        self.wires = game.state.wires
        self.history: list[tuple[Wire, ...]] = []
        self.stroke = []
        self.ink = []
        self.pointer = None
        self.tool = "pencil"
        self.owner = None
        self.dragging = False
        self.notice = ""
        draft = game.wiring_draft
        if draft is not None:
            self.change(draft.wires)
            self.stroke = list(draft.stroke)
            self.ink = [[self.paper.screen(cell)] for cell in self.stroke]
            self.owner = self.wire_at(self.stroke[0]) if self.stroke else None
        self.opened_at = perf_counter()
        self.opening_skipped = False
        self.closing = None
        self.viewing_room = False

    def begin_close(self, action):
        now = perf_counter()
        opened = OPENING_SECONDS if self.opening_skipped else max(0, min(OPENING_SECONDS, now - self.opened_at))
        sheet = PAPER_BOUNDS if opened >= OPENING_SECONDS else None
        self.closing = Closing(action, now, opened, sheet)

    def closing_result(self):
        closing = self.closing
        if closing and perf_counter() >= closing.began + closing.duration:
            return closing.action
        return None

    def wire_at(self, cell):
        if cell in self.visible:
            return next((wire for wire in self.wires if cell in wire.path), None)

    @property
    def ink_tip(self):
        return self.ink[-1][-1] if self.ink else None

    def start(self, cell, point):
        if cell is None:
            return
        if cell not in self.visible:
            self.notice = "방에서 먼저 이 구역을 확인하세요."
            return
        if cell in self.active_traps:
            self.notice = "가동된 함정을 피해 그리세요."
            return
        if self.stroke:
            self.dragging = cell == self.stroke[-1]
            if not self.dragging:
                self.notice = "마지막 점에서 이어 그리거나 우클릭으로 취소하세요."
            else:
                self.add_ink(point)
            return
        owner = self.wire_at(cell)
        if owner is not None or cell in self.terminals:
            self.owner = owner
            self.stroke = [cell]
            self.ink = [[self.paper.screen(cell)]]
            self.add_ink(point)
            self.dragging = True
            self.notice = ""
        else:
            self.notice = "발판이나 문, 기존 선에서 그리기 시작하세요."

    def add_ink(self, point):
        points = self.ink[-1]
        if point != points[-1]:
            if len(points) >= 48:
                del points[1:-1:2]
            points.append(point)

    def extend(self, target, point):
        if not self.dragging or target is None:
            return
        for cell, boundary in crossings(self.paper, self.stroke[-1], self.ink_tip, target, point):
            if cell not in self.visible:
                self.notice = "방에서 먼저 이 구역을 확인하세요."
                return
            if cell in self.active_traps:
                self.notice = "가동된 함정을 피해 그리세요."
                return
            if cell in self.walls:
                self.notice = "회색 칸을 피해 그리세요."
                return
            if cell in self.stroke:
                tail = self.stroke.index(cell) + 1
                del self.stroke[tail:]
                del self.ink[tail:]
                self.add_ink(boundary)
            else:
                self.stroke.append(cell)
                self.add_ink(boundary)
                self.ink.append([boundary])
        self.add_ink(point)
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

    def draft(self, game):
        if self.stroke or self.wires != game.state.wires:
            return WiringDraft(self.wires, tuple(self.stroke))
        return None

    def change(self, wires):
        if wires != self.wires:
            self.history.append(self.wires)
            self.wires = wires

    def cancel_stroke(self):
        self.stroke.clear()
        self.ink.clear()
        self.owner = None
        self.dragging = False
        self.notice = ""

    def finish(self, game, cell, point):
        if not self.dragging:
            return
        self.extend(cell, point)
        self.dragging = False
        if len(self.stroke) < 2:
            notice = self.notice
            self.cancel_stroke()
            self.notice = notice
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

    def erase(self, cell):
        if self.stroke:
            self.cancel_stroke()
        elif (wire := self.wire_at(cell)) is not None:
            self.change(tuple(other for other in self.wires if other != wire))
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
        if self.closing is not None:
            return None
        if event.type in (p.SDL_KEYDOWN, p.SDL_KEYUP) and event.key == p.SDLK_TAB:
            self.viewing_room = event.type == p.SDL_KEYDOWN
            if self.viewing_room:
                self.opening_skipped = True
                self.dragging = False
                self.pointer = None
            return None
        if self.viewing_room:
            return None
        if event.type == p.SDL_KEYDOWN:
            action = {p.SDLK_ESCAPE: "cancel", p.SDLK_b: "cancel", p.SDLK_SPACE: "apply"}.get(event.key)
            if action is not None:
                return self.activate(action)
        elif event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP):
            point = event.x, HEIGHT - 1 - event.y
            self.pointer = point
            cell = self.paper.pick(*point)
            if event.type == p.SDL_MOUSEMOTION:
                self.extend(cell, point)
            elif event.type == p.SDL_MOUSEBUTTONDOWN:
                if cell is not None:
                    self.opening_skipped = True
                if event.button == p.SDL_BUTTON_LEFT:
                    for button in self.buttons:
                        if button.contains(point):
                            return self.activate(button.action)
                    for button in self.tools:
                        if button.contains(point):
                            self.tool = button.action
                            self.opening_skipped = True
                            return None
                    if self.tool == "eraser" and cell is not None:
                        self.erase(cell)
                    else:
                        self.start(cell, point)
                elif event.button == p.SDL_BUTTON_RIGHT:
                    self.erase(cell)
            elif event.button == p.SDL_BUTTON_LEFT:
                self.finish(game, cell, point)
        return None

    def draw_axes(self, view, grid, color):
        ax, ay = grid.origin
        offset = grid.half_width + 17
        for col in range(grid.width):
            view.centered(grid.screen((col, 0))[0], ay + offset, str(col + 1), 16, color)
        for row in range(grid.height):
            view.centered(ax - offset, grid.screen((0, row))[1], str(row + 1), 16, color)

    def draw_paper(self, view, level, bounds=None, *, ink=1):
        if bounds is None:
            bounds = self.paper_bounds
        view.field_art.paper(*bounds)
        if ink <= 0:
            return
        left, bottom, right, top = bounds
        base_left, base_bottom, base_right, base_top = self.paper_bounds
        sx = (right - left) / (base_right - base_left)
        sy = (top - bottom) / (base_top - base_bottom)
        half_x, half_y = self.paper.half_width * sx, self.paper.half_width * sy
        scale = min(sx, sy)

        def project(point):
            x, y = point
            return left + (x - base_left) * sx, bottom + (y - base_bottom) * sy

        def screen(cell):
            return project(self.paper.screen(cell))

        grid_color = (*PAPER_GRID, round(255 * ink))
        ink_color = (*PAPER_INK, round(255 * ink))
        wall_color = (*PAPER_WALL[:3], round(PAPER_WALL[3] * ink))
        conduit_color = (*CONDUIT, ink_color[3])
        trap_color = (*TRAP_WARNING, ink_color[3])
        block_color = (*TRAP_BLOCK, ink_color[3])
        with alpha_blend():
            for cell in self.visible:
                px, py = screen(cell)
                tile = (px - half_x, py - half_y, px + half_x, py + half_y)
                if cell in self.walls or cell in self.conduits:
                    box(tile, wall_color)
                box(tile, grid_color, filled=False)
                if cell in self.conduits:
                    box((px - 10 * sx, py - 10 * sy, px + 10 * sx, py + 10 * sy), conduit_color, filled=False)
                    for port, wall in level.conduit_ports.items():
                        if wall == cell:
                            dx, dy = (port[0] - cell[0]) * sx, (cell[1] - port[1]) * sy
                            for near, far in ((0, 3), (6, 9)):
                                p.draw_line(px + near * dx, py + near * dy,
                                            px + far * dx, py + far * dy, *conduit_color)
                elif cell in level.paint_plates:
                    box((px - 13 * sx, py - 5 * sy, px + 13 * sx, py + 5 * sy), ink_color, filled=False)
                    p.draw_line(px - 15 * sx, py - 9 * sy, px + 15 * sx, py - 9 * sy, *ink_color)
                elif cell in level.paint_gates:
                    box((px - 9 * sx, py - 12 * sy, px + 9 * sx, py + 12 * sy), ink_color, filled=False)
                    for offset in (-3, 3):
                        px_offset = px + offset * sx
                        p.draw_line(px_offset, py - 12 * sy, px_offset, py + 12 * sy, *ink_color)
            for index, wire in enumerate(self.wires):
                color = (152, 162, 151) if wire == self.owner else PEN[index % len(PEN)]
                radius = max(1, round(2 * scale))
                for start, end in zip(wire.path, wire.path[1:]):
                    if start not in self.visible or end not in self.visible:
                        continue
                    a, b = screen(start), screen(end)
                    first = point_on_edge(a, b, .22) if start in self.active_traps else a
                    last = point_on_edge(a, b, .78) if end in self.active_traps else b
                    draw_ink((first, last), (*color, ink_color[3]), radius)
            for cell in level.traps & self.visible:
                px, py = screen(cell)
                if cell in self.active_traps:
                    draw_trap_mark(px, py, 8 * sx, 8 * sy, block_color, active=True)
                else:
                    x, y = px + half_x * .56, py + half_y * .52
                    draw_trap_mark(x, y, 7 * sx, 6 * sy, trap_color, active=False)
            if self.stroke:
                self.draw_line(self.stroke, (42, 105, 89, round(93 * ink)), screen, scale)
                points = tuple(project(point) for point in chain.from_iterable(self.ink))
                draw_ink(points, (25, 86, 76, round(240 * ink)), max(1, round(2 * scale)))
        if bounds == self.paper_bounds:
            self.draw_axes(view, self.paper, PAPER_INK)
            if (self.closing is None and self.pointer is not None
                    and self.paper.pick(*self.pointer) is not None):
                draw_tool(self.tool, *self.pointer)

    @staticmethod
    def draw_line(path, color, screen, scale):
        draw_ink(tuple(map(screen, path)), color, max(1, round(2 * scale)))

    def draw(self, view, game):
        now = perf_counter()
        if self.closing:
            self.draw_closing(view, game, max(0, now - self.closing.began))
            return
        elapsed = max(0, now - self.opened_at)
        if self.opening_skipped or elapsed >= OPENING_SECONDS:
            if self.viewing_room:
                self.draw_room_reference(view, game)
            else:
                self.draw_editor(view, game)
        else:
            self.draw_opening(view, game, elapsed)

    def draw_opening(self, view, game, elapsed):
        gesture = min(1, elapsed / TAKE_OUT_SECONDS)
        zoom = smooth((elapsed - TAKE_OUT_SECONDS) / ZOOM_SECONDS)
        held, opacity = self.draw_worker_scene(view, game, gesture, zoom)
        if zoom:
            bounds = move_bounds(held, PAPER_BOUNDS, zoom ** 1.30)
            self.draw_paper(view, game.level, bounds, ink=smooth((zoom - .12) / .60))
        elif opacity:
            view.field_art.paper(*held, opacity=opacity)

    @staticmethod
    def draw_worker_scene(view, game, gesture, zoom=0):
        held, opacity = view.draw_blueprint_opening(game, gesture)
        focus = smooth(gesture)
        with alpha_blend():
            box((0, 0, WIDTH - 1, HEIGHT - 1), (12, 19, 23, round(68 * focus + 132 * zoom)))
            if opacity:
                left, bottom, right, top = held
                radial_layer((left + right) / 2, (bottom + top) / 2,
                             126, 102, (231, 178, 105), round(65 * opacity * (1 - zoom)))
        return held, opacity

    def draw_closing(self, view, game, elapsed):
        closing = self.closing
        if closing.sheet is None:
            # 펼치고 있는 도면은 보고 있던 프레임에서 접는 방향으로 되돌린다.
            self.draw_opening(view, game, max(0, closing.opened_seconds - elapsed * REVERSE_SPEED))
        elif elapsed < RETURN_SECONDS:
            travel = smooth(elapsed / RETURN_SECONDS)
            held, _ = self.draw_worker_scene(view, game, 1, 1 - travel)
            self.draw_paper(view, game.level, move_bounds(closing.sheet, held, travel),
                            ink=1 - smooth((travel - .48) / .42))
        else:
            gesture = 1 - min(1, (elapsed - RETURN_SECONDS) / STOW_SECONDS)
            self.draw_opening(view, game, gesture * TAKE_OUT_SECONDS)

    def draw_room_reference(self, view, game):
        box((0, 0, WIDTH - 1, HEIGHT - 1), (13, 22, 25))
        self.draw_room_pane(view, game, self.paper, PAPER_BOUNDS)
        self.draw_axes(view, self.paper, MUTED)
        view.text(42, 906, "현재 방", 48, INK)
        view.text(320, 902, self.section.name if self.section else game.level.title, 22, MUTED)
        view.text(1041, 902, "Tab을 떼면 도면으로", 22, TEAL)

    @staticmethod
    def draw_room_pane(view, game, board, bounds):
        left, bottom, right, top = bounds
        clip = p.to_sdl_rect(left, bottom, right - left, top - bottom)
        p.SDL_RenderSetClipRect(p.renderer, byref(clip))
        try:
            view.draw_blueprint_room(game, board)
        finally:
            p.SDL_RenderSetClipRect(p.renderer, None)

    def draw_editor(self, view, game):
        box((0, 0, WIDTH - 1, HEIGHT - 1), (13, 22, 25))
        self.draw_paper(view, game.level)
        if view.pending_conduit_mark in self.conduits:
            self.marked_conduit = view.pending_conduit_mark
            view.pending_conduit_mark = None
            self.mark_began = perf_counter()
        if self.marked_conduit is not None:
            age = perf_counter() - self.mark_began
            if age < 1.1:
                x, y = self.paper.screen(self.marked_conduit)
                span = self.paper.cell_size * .29
                end = x - span + 2 * span * smooth(age / .36)
                with alpha_blend():
                    strength = round(255 * min(1, (1.1 - age) / .35))
                    draw_ink(((x - span, y - span), (end, y - span + .08 * (end - x + span))),
                             (*GOLD, strength), 2)
            else:
                self.marked_conduit = None
        view.text(42, 906, "마력 도면", 48, INK)
        view.text(320, 902, game.level.title + ("  (초안)" if self.draft(game) else ""), 22, MUTED)
        self.draw_tools(view)
        view.text(1041, 919, "Tab 누르는 동안 방 보기", 16, TEAL)
        view.text(1041, 895, f"연결 {len(self.wires)}/{game.level.wire_slots}개", 16, MUTED)
        self.draw_wire_budget(view, game, left=1240)

        if self.notice:
            view.text(42, 104, self.notice, 22, GOLD)
        elif len(self.stroke) > 1:
            view.text(42, 104, f"그리는 구간 {len(self.stroke) - 1}칸", 22, TEAL)
        elif self.wires and game.level.traps & self.visible:
            active = bool(self.active_traps)
            trap_hint = "가동된 함정" if active else "함정은 가동 시 배선 차단"
            trap_color = RED if active else GOLD
            draw_trap_mark(48, 104, 6, 5, trap_color, active=active)
            view.text(62, 104, trap_hint, 22, trap_color)
            if self.conduits & self.visible:
                x = 80 + view.text_width(trap_hint, 22)
                box((x - 5, 99, x + 5, 109), TEAL, filled=False)
                view.text(x + 14, 104, "벽 속 도선 통로", 22, TEAL)
        if not self.notice and (hint := self.drawing_hint(game)):
            view.text(42, 72, hint, 22, INK)
        self.draw_buttons(view)

    def drawing_hint(self, game):
        if self.stroke or not self.wires or self.wires != game.state.wires:
            return ""
        return ("지울 선을 클릭하세요." if self.tool == "eraser" else
                "기존 선에서 이어 그리면 경로를 바꿀 수 있어요.")

    def preview_wire_length(self, game):
        used = sum(wire.length for wire in self.wires)
        if len(self.stroke) < 2:
            return used
        if self.owner is None:
            return used + len(self.stroke) - 1
        if path := self.revised_path(game):
            return used - self.owner.length + len(path) - 1
        return used

    def draw_wire_budget(self, view, game, *, left):
        right = left + 318
        used, limit = self.preview_wire_length(game), game.level.wire_limit
        if limit is None:
            bevel((left, 882, right, 941), (24, 44, 46), (77, 126, 120))
            view.text(left + 16, 911, f"도선 {used}칸", 22, INK)
            view.text(right - 16 - view.text_width("제한 없음", 18), 911, "제한 없음", 18, MUTED)
            return

        remaining = limit - used
        accent = RED if remaining < 0 else GOLD if remaining == 0 else TEAL
        balance = f"{-remaining}칸 초과" if remaining < 0 else f"남은 {remaining}칸"
        bevel((left, 882, right, 941), (24, 44, 46), accent)
        view.text(left + 16, 919, f"도선 {used}/{limit}칸", 26, INK)
        view.text(right - 16 - view.text_width(balance, 26), 919, balance, 26, accent)
        start, end = left + 16, right - 16
        box((start, 894, end, 902), (49, 67, 70))
        filled = round((end - start) * min(used / max(1, limit), 1))
        if filled:
            box((start, 894, start + filled, 902), accent)

    def draw_tools(self, view):
        for button in self.tools:
            selected = self.tool == button.action
            bevel(button.bounds, (81, 62, 38) if selected else (30, 46, 48),
                  GOLD if selected else (84, 111, 105))
            left, bottom, right, top = button.bounds
            draw_tool(button.action, left + 14, bottom + 12)
            view.centered((left + right + 29) / 2, (bottom + top) / 2, button.label, 22, INK)

    def draw_buttons(self, view):
        for button in self.buttons:
            primary = button.action == "apply"
            bevel(button.bounds, (49, 91, 82) if primary else (30, 46, 48), TEAL if primary else (84, 111, 105))
            left, bottom, right, top = button.bounds
            view.centered((left + right) / 2, (bottom + top) / 2, button.label, 22, INK)


class PracticeBlueprintEditor(BlueprintEditor):
    room_bounds = (38, 202, 780, 847)
    room_viewport = (64, 235, 754, 813)
    paper_bounds = (820, 202, 1562, 847)
    grid_viewport = (866, 235, 1536, 813)
    tools = (
        Button("pencil", "연필", (1244, 873, 1381, 929)),
        Button("eraser", "지우개", (1394, 873, 1542, 929)),
    )
    buttons = (
        Button("cancel", "초안 보관하고 닫기", (806, 48, 1020, 106)),
        Button("undo", "한 획 되돌리기", (1027, 48, 1244, 106)),
        Button("apply", "Space  적용", (1259, 48, 1562, 106)),
    )

    def __init__(self, game):
        super().__init__(game)
        self.room = TopDownBoard(game.level.width, game.level.height, viewport=self.room_viewport)

    def drawing_hint(self, game):
        if self.stroke:
            return "문까지 이어 그리세요."
        if self.wires != game.state.wires:
            return "Space로 적용하세요."
        if not self.wires:
            return "발판에서 문까지 선을 그으세요."
        return super().drawing_hint(game)

    def activate(self, action):
        if action == "apply" and not self.stroke and not self.wires:
            self.notice = "발판과 문을 먼저 이으세요."
            return None
        return super().activate(action)

    def handle(self, game, event):
        if event.type in (p.SDL_KEYDOWN, p.SDL_KEYUP) and event.key == p.SDLK_TAB:
            return None
        return super().handle(game, event)

    def begin_close(self, action):
        self.closing = Closing(action, perf_counter(), 0, None)

    def draw(self, view, game):
        box((0, 0, WIDTH - 1, HEIGHT - 1), (13, 22, 25))
        self.draw_room_pane(view, game, self.room, self.room_bounds)
        box(self.room_bounds, (76, 111, 103), filled=False)
        self.draw_paper(view, game.level)
        view.text(42, 906, "연습방", 48, INK)
        view.text(824, 906, "마력 도면", 48, INK)
        if self.draft(game):
            view.text(1056, 903, "초안", 22, TEAL)
        self.draw_wire_budget(view, game, left=448)
        for pos, label in ((next(iter(game.level.paint_plates)), "발판"),
                           (next(iter(game.level.paint_gates)), "문")):
            x, y = self.room.screen(pos)
            view.centered(x, y - self.room.cell_size * .36, label, 18, INK)
            x, y = self.paper.screen(pos)
            view.centered(x, y - self.paper.cell_size * .30, label, 18, PAPER_INK)
        self.draw_tools(view)
        view.text(824, 169, self.notice or self.drawing_hint(game), 22, GOLD if self.notice else INK)
        self.draw_buttons(view)
