"""돌바닥 위에 서는 해골 병사의 1인칭 조립."""

from dataclasses import dataclass, field
from functools import cached_property
from json import loads
from math import cos, pi, sin, tau

import pico2d.pico2d as p

from game.field_art import ROOT as ART_ROOT
from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.play_effects import alpha_blend
from game.seal_controls import HEADINGS
from game.seal_view import Camera, GOLD, INK, MUTED, PANEL, RETURN_BUTTON, TEAL, draw_button, polygon, terrain_faces
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


ACTION_BOUNDS = (1095, 48, 1334, 99)
ASSEMBLE_BUTTON = Button("assemble", "E  병사 조합", ACTION_BOUNDS)
SOLDIER_ART = "workbench_v1/dread_guard.png"
SWORD_ART = "workbench_v1/dread_blade.png"
SHIELD_ART = "workbench_v1/round_shield.png"
SUMMON_SECONDS = .52
SNAP_SECONDS = .18
SNAP_MARGIN = 24
GUARD_LAYOUT = loads((ART_ROOT / "workbench_v1" / "dread_guard_layout.json").read_text(encoding="utf-8"))
GUARD_ART_SIZE = GUARD_LAYOUT["art_size"]
ASSEMBLY_CAMERA = Camera((0, 0), HEADINGS["down"], -.045)
ASSEMBLY_TILES = tuple((x, y) for y in range(-1, 8) for x in range(-2, 3))
ASSEMBLY_WALLS = frozenset((x, y) for x, y in ASSEMBLY_TILES if abs(x) == 2 or y in (-1, 7))
GUARD_DISTANCE = 3.12
GUARD_HEIGHT = 2


def assembly_point(lateral=0, depth=0, height=0):
    world = (-lateral, GUARD_DISTANCE + depth, height)
    return ASSEMBLY_CAMERA.screen(ASSEMBLY_CAMERA.space(world))


GUARD_FOOT = assembly_point()
GUARD_SIZE = assembly_point(height=GUARD_HEIGHT)[1] - GUARD_FOOT[1]


def assembly_faces(camera, _game):
    return terrain_faces(camera, ASSEMBLY_TILES, ASSEMBLY_WALLS)


@dataclass(frozen=True)
class AssemblyPart:
    tray: Button
    label: str
    joint: tuple[int, int]
    region_center: tuple[float, float]
    regions: tuple[tuple[tuple[int, int], ...], ...]
    outline: tuple[tuple[tuple[int, int], ...], ...]
    tray_angle: float = 0

    @cached_property
    def anchor(self):
        return tuple(round(value) for value in guard_point(*self.region_center))

    @cached_property
    def contours(self):
        ax, ay = self.anchor
        return tuple(tuple((x + ax, y + ay) for x, y in loop) for loop in self.outline)

    @cached_property
    def tray_pose(self):
        left, bottom, right, top = self.tray.bounds
        x, y = (left + right) / 2, (bottom + top) / 2 + 13
        c, s = cos(self.tray_angle), sin(self.tray_angle)
        xs, ys = zip(*((dx * c - dy * s, dx * s + dy * c) for loop in self.outline for dx, dy in loop))
        scale = min(.92, (right - left - 26) / (max(xs) - min(xs)), 81 / (max(ys) - min(ys)))
        return (x - scale * (min(xs) + max(xs)) / 2, y - scale * (min(ys) + max(ys)) / 2), scale

    @cached_property
    def lines(self):
        return tuple(outline_line(loop) for loop in self.contours)

    @cached_property
    def catch_bounds(self):
        xs, ys = zip(*(point for loop in self.contours for point in loop))
        return min(xs) - SNAP_MARGIN, min(ys) - SNAP_MARGIN, max(xs) + SNAP_MARGIN, max(ys) + SNAP_MARGIN

    def distance_to_socket(self, point):
        left, bottom, right, top = self.catch_bounds
        x, y = point
        if left <= x <= right and bottom <= y <= top:
            return min(outline_distance_sq(point, loop) for loop in self.contours)
        return float("inf")


def bone_part(index, key, label, socket_label, tray_angle=0):
    x = 94 if index % 2 == 0 else WIDTH - 310
    y = 620 - 197 * (index // 2)
    layout = GUARD_LAYOUT["parts"][key]
    regions = tuple(tuple(tuple(point) for point in region) for region in layout["regions"])
    ratio = GUARD_SIZE / GUARD_LAYOUT["display_height"]
    outline = tuple(tuple((dx * ratio, dy * ratio) for dx, dy in loop) for loop in layout["outline"])
    return AssemblyPart(Button(key, label, (x, y, x + 216, y + 138)),
                        socket_label, tuple(layout["joint"]), tuple(layout["center"]), regions, outline, tray_angle)


PARTS = (
    bone_part(0, "head", "두개골", "머리"),
    bone_part(1, "chest", "몸통 뼈", "몸통", -pi / 2),
    bone_part(2, "left_arm", "왼팔 뼈", "왼팔", -1.24),
    bone_part(3, "right_arm", "오른팔 뼈", "오른팔", 1.30),
    bone_part(4, "left_leg", "왼다리 뼈", "왼다리", -1.24),
    bone_part(5, "right_leg", "오른다리 뼈", "오른다리", 1.23),
)


def outline_distance_sq(point, loop):
    x, y = point
    inside = False
    nearest = float("inf")
    for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]):
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        along = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0
        nearest = min(nearest, (x - ax - dx * along) ** 2 + (y - ay - dy * along) ** 2)
        if (ay > y) != (by > y) and x < ax + dx * (y - ay) / dy:
            inside = not inside
    return 0 if inside else nearest


def socket_at(point):
    x, y = point
    distance, _, index = min(
        (part.distance_to_socket(point), (x - part.anchor[0]) ** 2 + (y - part.anchor[1]) ** 2, index)
        for index, part in enumerate(PARTS)
    )
    return (index, distance) if distance <= SNAP_MARGIN ** 2 else (None, distance)


def drag_pose(part, point, distance=None):
    x, y = point
    ax, ay = part.anchor
    pull = 0 if distance is None else .48 * (1 - distance / SNAP_MARGIN ** 2)
    return (x + (ax - x) * pull, y + (ay - y) * pull), part.tray_angle * .12 * (1 - pull)


@dataclass(frozen=True)
class BoneSnap:
    started: float
    point: tuple[float, float]
    angle: float

    def pose(self, anchor, now):
        elapsed = (now - self.started) / SNAP_SECONDS
        step = 1 - (1 - max(0, min(1, elapsed))) ** 3
        x, y = self.point
        return (x + (anchor[0] - x) * step, y + (anchor[1] - y) * step), self.angle * (1 - step)


@dataclass
class WorkbenchView:
    target: Pos
    pointer: tuple[int, int] | None = None
    return_at: float | None = None
    assembled_at: float | None = None
    selected: int = 0
    fitted: set[int] = field(default_factory=set)
    snaps: dict[int, BoneSnap] = field(default_factory=dict)
    dragging: int | None = None
    missed_slot: bool = False

    @property
    def assembly_ready(self):
        return len(self.fitted) == len(PARTS)

    def select_part(self, index):
        if self.dragging is None and index not in self.fitted:
            self.selected = index
            self.missed_slot = False

    def step_part(self, direction):
        if self.dragging is not None:
            return
        for offset in range(1, len(PARTS) + 1):
            index = (self.selected + offset * direction) % len(PARTS)
            if index not in self.fitted:
                self.select_part(index)
                return

    def fit_selected(self):
        if self.dragging is not None or self.selected in self.fitted:
            return False
        self.fitted.add(self.selected)
        self.missed_slot = False
        if not self.assembly_ready:
            self.step_part(1)
        return True

    def grab_part(self, point):
        if self.dragging is not None:
            return False
        for index, part in enumerate(PARTS):
            if index not in self.fitted and part.tray.contains(point):
                self.select_part(index)
                self.pointer = point
                self.dragging = index
                return True
        return False

    def drop_part(self, point, now=0):
        index = self.dragging
        self.dragging = None
        if index is None:
            return None
        self.selected = index
        part = PARTS[index]
        match, distance = socket_at(point)
        if match == index:
            position, angle = drag_pose(part, point, distance)
            self.snaps[index] = BoneSnap(now, position, angle)
            return self.fit_selected()
        self.missed_slot = not part.tray.contains(point)
        return False if self.missed_slot else None

    @classmethod
    def open(cls, game, target: Pos):
        if game.workbench_target() != target:
            return None
        if game.state.carrying == "bone" and not game.act_at_workbench(target):
            return None
        if game.state.bench_bones.get(target, 0) == 2 and game.workbench_target() == target:
            return cls(target)
        return None

    def can_confirm(self, game, now):
        return (self.return_at is None and game.workbench_target() == self.target
                and game.state.bench_bones.get(self.target, 0) == 2
                and (not self.assembly_ready or all(now >= snap.started + SNAP_SECONDS for snap in self.snaps.values())))

    def can_fit(self, game, now):
        return not self.assembly_ready and self.can_confirm(game, now)

    def finish(self, now):
        self.assembled_at = now
        self.return_at = now + SUMMON_SECONDS + .36

    def clicked_action(self, point):
        return self.assembly_ready and ASSEMBLE_BUTTON.contains(point)


def draw_prop(view, path, x, y, size, *, angle=0, opacity=1, stand=False, pivot=None):
    image = view.field_art.image(path)
    scale = size / max(image.w, image.h)
    width, height = image.w * scale, image.h * scale
    if pivot is not None:
        dx, dy = width * (.5 - pivot[0]), height * (pivot[1] - .5)
        x, y = x + dx * cos(angle) - dy * sin(angle), y + dx * sin(angle) + dy * cos(angle)
    if opacity != 1:
        image.opacify(opacity)
    try:
        image.composite_draw(angle, "", x, y + height / 2 if stand else y, width, height)
    finally:
        if opacity != 1:
            image.opacify(1)


def guard_point(x, y):
    width, height = GUARD_ART_SIZE
    scale = GUARD_SIZE / height
    return GUARD_FOOT[0] + (x - width / 2) * scale, GUARD_FOOT[1] + (height - y) * scale


def draw_guard_region(view, region, opacity, *, points=None, tint=None):
    if opacity <= 0:
        return
    image = view.field_art.image(SOLDIER_ART)
    if points is None:
        points = [guard_point(x, y) for x, y in region]
    uv = [(x / image.w, y / image.h) for x, y in region]
    polygon(points, tint or (255, 255, 255), image.texture, uv, alpha=round(255 * opacity))


def draw_part(view, part, point=None, *, scale=1, angle=0, opacity=1, tint=None):
    if point is None:
        for region in part.regions:
            draw_guard_region(view, region, opacity, tint=tint)
        return

    # 원본의 정강이 갑옷과 발 등 빼낸 여러 영역을 함께 움직인다.
    ax, ay = part.region_center
    sx, sy = point
    factor = scale * GUARD_SIZE / GUARD_ART_SIZE[1]
    c, s = cos(angle) * factor, sin(angle) * factor
    for region in part.regions:
        points = [(sx + (x - ax) * c + (y - ay) * s, sy + (x - ax) * s - (y - ay) * c)
                  for x, y in region]
        draw_guard_region(view, region, opacity, points=points, tint=tint)


def outline_line(loop):
    points = [p.SDL_Point(round(x), HEIGHT - 1 - round(y)) for x, y in loop]
    return (p.SDL_Point * (len(points) + 1))(*points, points[0])


def stroke_outline(part, color, alpha, point=None, *, scale=1, angle=0):
    if point is None:
        lines = part.lines
    else:
        x, y = point
        c, s = cos(angle) * scale, sin(angle) * scale
        lines = [outline_line([(x + dx * c - dy * s, y + dx * s + dy * c) for dx, dy in loop])
                 for loop in part.outline]
    with alpha_blend():
        p.SDL_SetRenderDrawColor(p.renderer, *color, alpha)
        for line in lines:
            p.SDL_RenderDrawLines(p.renderer, line, len(line))


def draw_fitting_bone(view, part, snap, now):
    elapsed = now - snap.started if snap is not None else SNAP_SECONDS + 1
    if elapsed < SNAP_SECONDS:
        point, angle = snap.pose(part.anchor, now)
        draw_part(view, part, point, angle=angle)
    else:
        draw_part(view, part)
    if elapsed < SNAP_SECONDS + .18:
        x, y = guard_point(*part.joint)
        pulse = smooth(elapsed / .09) * (1 - smooth((elapsed - .09) / .27))
        with alpha_blend():
            radial_layer(x, y, 26, 24, TEAL, round(pulse * 92))
            p.draw_circle(x, y, round(3 + 15 * (1 - pulse)), *TEAL, round(150 * pulse))


def draw_floor_marks(elapsed=None):
    x, y = GUARD_FOOT
    flash = 0 if elapsed is None else max(0, 1 - abs(elapsed - (SUMMON_SECONDS - .09)) / .24)
    with alpha_blend():
        radial_layer(x, y, 255, 70, TEAL, round(12 + 43 * flash))
        for radius, count in ((.83, 44), (.71, 40)):
            points = [assembly_point(radius * cos(i * tau / count), radius * sin(i * tau / count), .003)
                      for i in range(count)]
            for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                if radius > .80 or i % 4 in (0, 1):
                    p.draw_line(*a, *b, *TEAL, round(43 + 112 * flash))


def draw_finished_guard(view, elapsed):
    progress = smooth(elapsed / SUMMON_SECONDS)
    equipment = GUARD_LAYOUT["equipment"]
    if progress > 0:
        draw_prop(view, SWORD_ART, *guard_point(*equipment["blade_hand"]), 282, angle=-.42,
                  opacity=progress, pivot=tuple(equipment["blade_pivot"]))
    draw_prop(view, SOLDIER_ART, *GUARD_FOOT, GUARD_SIZE, stand=True)
    if progress > 0:
        draw_prop(view, SHIELD_ART, *guard_point(*equipment["shield_center"]), 217, angle=.12, opacity=progress)


def draw_assembly(view, session, now):
    match, distance = socket_at(session.pointer) if session.dragging is not None else (None, None)
    for index, part in enumerate(PARTS):
        fitted = index in session.fitted
        held = session.dragging == index
        focused = not fitted and session.selected == index
        snapped = held and match == index
        if fitted:
            draw_fitting_bone(view, part, session.snaps.get(index), now)
        else:
            color = TEAL if snapped else GOLD if focused else (163, 184, 178)
            draw_part(view, part, opacity=.70, tint=(86, 138, 114) if snapped else (36, 47, 53))
            stroke_outline(part, color, 229 if focused else 126)
            if held:
                x, y = guard_point(*part.joint)
                with alpha_blend():
                    radial_layer(x, y, 27, 25, color, 74 if snapped else 32)
                    p.draw_circle(x, y, 5, *color, 216)
                    p.draw_circle(x, y, 2, *color, 216, filled=True)

        left, bottom, right, top = part.tray.bounds
        x = (left + right) // 2
        hovered = not fitted and session.pointer is not None and part.tray.contains(session.pointer)
        margin = TEAL if fitted else GOLD if focused or hovered else (131, 105, 76)
        bevel(part.tray.bounds, (58, 45, 36) if hovered else (37, 32, 30), margin)
        if not fitted and not held:
            point, scale = part.tray_pose
            with alpha_blend():
                radial_layer(x, (bottom + top) // 2 + 6, 64, 33, (217, 158, 93), 61 if focused else 37)
                radial_layer(x, (bottom + top) // 2, 62, 10, (8, 7, 6), 156)
            stroke_outline(part, (247, 211, 154), 109 if focused else 70,
                           point, scale=scale, angle=part.tray_angle)
            draw_part(view, part, point, scale=scale, angle=part.tray_angle)
        label = f"{part.label} 장착" if fitted else part.tray.label
        view.centered(x, bottom + 21, label, 18, margin if fitted or focused else INK)

    if session.dragging is not None:
        part = PARTS[session.dragging]
        snapped = match == session.dragging
        point, angle = drag_pose(part, session.pointer, distance if snapped else None)
        stroke_outline(part, TEAL if snapped else GOLD, 172, point, angle=angle)
        draw_part(view, part, point, angle=angle)


def draw_workbench_view(view, game, session):
    now = view.now()
    elapsed = None if session.assembled_at is None else now - session.assembled_at
    joining = elapsed is not None and elapsed < SUMMON_SECONDS
    view.seal_backdrop.draw(ASSEMBLY_CAMERA, view, game, False, show_seals=False, scene=assembly_faces)
    with alpha_blend():
        p.draw_rectangle(0, 0, WIDTH - 1, HEIGHT - 1, 8, 13, 20, 78, filled=True)
        radial_layer(GUARD_FOOT[0], GUARD_FOOT[1] + 254, 340, 322, (68, 116, 115), 80)
        radial_layer(*GUARD_FOOT, 222, 37, (10, 12, 14), 150)
        for index, part in enumerate(PARTS):
            foot = GUARD_LAYOUT["feet"].get(part.tray.action)
            if foot is not None and (elapsed is not None or index in session.fitted):
                x, y = guard_point(*foot)
                radial_layer(x, y - 5, 49, 14, (6, 9, 10), 212)
    draw_floor_marks(elapsed)
    if elapsed is not None:
        draw_finished_guard(view, elapsed)
    else:
        draw_assembly(view, session, now)

    bevel((36, HEIGHT - 116, 363, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "해골 병사 조립", 26, INK)
    bevel((WIDTH - 220, HEIGHT - 111, WIDTH - 36, HEIGHT - 30), PANEL, (124, 105, 75))
    if joining:
        title, value = "해골 병사", "조립 중"
    elif elapsed is not None:
        title, value = "조합 결과", "병사 완성"
    else:
        title, value = "부품 고정", f"{len(session.fitted)} / {len(PARTS)}"
    view.centered(WIDTH - 128, HEIGHT - 54, title, 18, MUTED)
    view.centered(WIDTH - 128, HEIGHT - 85, value, 26, TEAL)

    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if joining:
        hint = "장착한 뼈에 장비를 갖추고 있어요."
    elif elapsed is not None:
        hint = "해골 병사를 조합했어요. 초소까지 운반하세요."
    elif session.assembly_ready:
        hint = "뼈를 모두 끼웠어요. 병사 조합 버튼으로 완성하세요."
    elif session.missed_slot:
        part = PARTS[session.selected]
        hint = f"{part.tray.label} 부품을 '{part.label}' 윤곽 가까이 놓으세요."
    elif session.dragging is not None:
        part = PARTS[session.dragging]
        hint = f"'{part.label}' 윤곽이 초록색으로 빛나면 놓으세요."
    else:
        hint = "양옆의 뼈를 집어 모양이 맞는 윤곽 가까이 끌어다 놓으세요."
    controls = "← / →  부품 선택    ·    E  끼우기" if not session.assembly_ready else "조합 작업"
    view.text(56, 91, controls, 18, MUTED)
    view.text(56, 53, hint, 22, TEAL)
    if session.assembly_ready:
        draw_button(view, ASSEMBLE_BUTTON, session.pointer, active=session.can_confirm(game, now))
    draw_button(view, RETURN_BUTTON, session.pointer)
