"""수리공 시점의 뼈 받침과 해골 병사 조립."""

from dataclasses import dataclass, field
from functools import cached_property
from json import loads
from math import cos, pi, sin, tau

import pico2d.pico2d as p

from game.field_art import ROOT as ART_ROOT
from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS, Pos
from game.play_effects import WORK_SECONDS, alpha_blend
from game.scenery import texture_tint
from game.seal_controls import HEADINGS
from game.seal_view import Camera, GOLD, INK, MUTED, PANEL, RETURN_BUTTON, TEAL, WORKBENCH_TOP, draw_button, polygon
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


ACTION_BOUNDS = (1095, 48, 1334, 99)
PLACE_BUTTON = Button("place_bone", "E  뼈 올리기", ACTION_BOUNDS)
ASSEMBLE_BUTTON = Button("assemble", "E  병사 조합", ACTION_BOUNDS)
BONE_ART = "workbench_v1/bone_bundle.png"
RIB_ART = "workbench_v1/rib_cage.png"
SOLDIER_ART = "workbench_v1/dread_guard.png"
SWORD_ART = "workbench_v1/dread_blade.png"
SHIELD_ART = "workbench_v1/round_shield.png"
HELD_BONE = (WIDTH * .67, 178)
PAD_BONE_SIZE = 202
GUARD_FOOT = (WIDTH // 2, 408)
SUMMON_SECONDS = .52
SNAP_SECONDS = .18
SNAP_MARGIN = 24
GUARD_LAYOUT = loads((ART_ROOT / "workbench_v1" / "dread_guard_layout.json").read_text(encoding="utf-8"))
GUARD_ART_SIZE = GUARD_LAYOUT["art_size"]
GUARD_SIZE = GUARD_LAYOUT["display_height"]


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
        scale = min(.92, 126 / (max(xs) - min(xs)), 77 / (max(ys) - min(ys)))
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
    x = 351 + 151 * index
    layout = GUARD_LAYOUT["parts"][key]
    regions = tuple(tuple(tuple(point) for point in region) for region in layout["regions"])
    outline = tuple(tuple(tuple(point) for point in loop) for loop in layout["outline"])
    return AssemblyPart(Button(key, label, (x, 216, x + 143, 348)),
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
    direction: str
    pointer: tuple[int, int] | None = None
    placed_at: float | None = None
    ready_at: float = 0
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
    def open(cls, player: Pos, target: Pos):
        offset = target[0] - player[0], target[1] - player[1]
        direction = next(direction for direction, delta in DIRECTIONS.items() if delta == offset)
        return cls(target, direction)

    def camera(self, player):
        return Camera(player, HEADINGS[self.direction], -.31)

    def can_confirm(self, game, now):
        return (self.return_at is None and now >= self.ready_at and game.workbench_target() == self.target
                and (not self.assembly_ready or all(now >= snap.started + SNAP_SECONDS for snap in self.snaps.values())))

    def can_fit(self, game, now):
        return (game.state.bench_bones.get(self.target, 0) == 2
                and not self.assembly_ready and self.can_confirm(game, now))

    def changed(self, state, now):
        if state.carrying == "soldier":
            self.assembled_at = now
            self.return_at = now + SUMMON_SECONDS + .36
        else:
            self.placed_at = now
            self.ready_at = now + WORK_SECONDS["deliver"]
            if state.bench_bones[self.target] == 1:
                self.return_at = self.ready_at + .12

    def clicked_action(self, game, point):
        stored = game.state.bench_bones.get(self.target, 0)
        if stored == 2:
            return self.assembly_ready and ASSEMBLE_BUTTON.contains(point)
        if PLACE_BUTTON.contains(point):
            return True
        pad = pads(self, self.camera(game.state.player))[stored]
        xs, ys = zip(*pad)
        return min(xs) <= point[0] <= max(xs) and min(ys) - 15 <= point[1] <= max(ys) + 35


def screen_point(session, camera, lateral, depth, height):
    x, y = session.target
    dx, dy = DIRECTIONS[session.direction]
    world = x - dy * lateral + dx * depth, y + dx * lateral + dy * depth, height
    return camera.screen(camera.space(world))


def pads(session, camera):
    result = []
    for x in (-.188, .188):
        outline = ((-.13, -.19), (.13, -.19), (.15, -.15), (.15, .15),
                   (.13, .19), (-.13, .19), (-.15, .15), (-.15, -.15))
        result.append([screen_point(session, camera, x + lateral, depth, WORKBENCH_TOP + .007)
                       for lateral, depth in outline])
    return result


def pad_center(pad):
    return tuple(sum(values) / len(pad) for values in zip(*pad))


def draw_prop(view, path, x, y, size, *, angle=0, opacity=1, flatness=1, stand=False, tint=None, pivot=None):
    image = view.field_art.image(path)
    scale = size / max(image.w, image.h)
    width, height = image.w * scale, image.h * scale * flatness
    if pivot is not None:
        dx, dy = width * (.5 - pivot[0]), height * (pivot[1] - .5)
        x, y = x + dx * cos(angle) - dy * sin(angle), y + dx * sin(angle) + dy * cos(angle)
    if opacity != 1:
        image.opacify(opacity)
    try:
        with texture_tint(image.texture, tint):
            image.composite_draw(angle, "", x, y + height / 2 if stand else y, width, height)
    finally:
        if opacity != 1:
            image.opacify(1)


def skull_position(x, y, size):
    return x - size * .36, y + size * .024


def draw_bone_load(view, index, x, y, size, *, angle=0):
    if index == 0:
        draw_prop(view, RIB_ART, x + size * .06, y, size * .85,
                  angle=angle, flatness=.83)
        draw_part(view, PARTS[0], skull_position(x, y, size), scale=size / 300, angle=angle + .14)
    else:
        draw_prop(view, BONE_ART, x, y, size, angle=angle, flatness=.77)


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


def draw_tabletop(session, camera):
    height = WORKBENCH_TOP + .004
    for index in range(5):
        near = -.376 + index * .15
        far = near + .146
        corners = ((-.377, near), (.377, near), (.377, far), (-.377, far))
        plank = [screen_point(session, camera, lateral, depth, height) for lateral, depth in corners]
        shade = (127, 88, 57) if index % 2 else (113, 79, 54)
        polygon(plank, shade)
        p.draw_line(*plank[0], *plank[1], 77, 51, 35)
        p.draw_line(*plank[2], *plank[3], 159, 112, 67)
    for depth in (-.345, .345):
        start = screen_point(session, camera, -.354, depth, height)
        end = screen_point(session, camera, .354, depth, height)
        p.draw_line(*start, *end, 177, 126, 73)
        for x, y in (start, end):
            p.draw_circle(x, y, 5, 64, 45, 35, filled=True)
            p.draw_circle(x - 1, y + 1, 2, 179, 138, 86, filled=True)


def draw_socket(pad, x, y, focus, assembling):
    rim = TEAL if assembling else GOLD if focus else (153, 113, 73)
    polygon(pad, (104, 73, 47) if focus else (77, 59, 44))
    inset = [(x + (px - x) * .92, y + (py - y) * .84) for px, py in pad]
    polygon(inset, (34, 37, 34) if assembling else (46, 39, 33))
    for a, b in zip(pad, pad[1:] + pad[:1]):
        p.draw_line(*a, *b, *rim)
    return rim


def draw_summon_light(session, camera, x, y, elapsed, progress):
    flash = max(0, 1 - abs(elapsed - (SUMMON_SECONDS - .09)) / .24)
    wake = smooth(elapsed / .28)
    with alpha_blend():
        radial_layer(x, y, 190, 65, TEAL, round(26 * wake + 58 * flash))
        radial_layer(x, y + 96, 204, 228, TEAL, round(38 * flash))
        for radius, count in ((.35, 24), (.293, 20)):
            points = [screen_point(session, camera, radius * cos(i * tau / count),
                                   radius * sin(i * tau / count), WORKBENCH_TOP + .011)
                      for i in range(count)]
            for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                if radius > .30 or i % 2 == 0:
                    p.draw_line(*a, *b, *TEAL, round(48 * wake + 36 * progress + 86 * flash))
        for index in range(8):
            angle = index * tau / 8 + elapsed * 2.4
            drift = (.26 + index % 3 * .027) * (1 - .26 * progress)
            lift = .043 + elapsed * (.28 + (index % 3) * .13)
            sx, sy = screen_point(session, camera, cos(angle) * drift, sin(angle) * drift, WORKBENCH_TOP + lift)
            p.draw_circle(sx, sy, 2 + index % 2, 192, 242, 179, round(125 * flash), filled=True)


def draw_pads(view, game, session, camera, now, stored):
    assembling = stored == 2
    for index, pad in enumerate(pads(session, camera)):
        x, y = pad_center(pad)
        focus = stored == index and session.return_at is None
        color = draw_socket(pad, x, y, focus, assembling)
        side = index * 2 - 1
        if index < stored:
            progress = 1
            if index == stored - 1 and session.placed_at is not None:
                progress = smooth((now - session.placed_at) / (WORK_SECONDS["deliver"] * .83))
            bx = HELD_BONE[0] + (x - HELD_BONE[0]) * progress
            by = HELD_BONE[1] + (y + 16 - HELD_BONE[1]) * progress + 38 * sin(pi * progress)
            with alpha_blend():
                radial_layer(x, y - 3, 96, 21, (18, 16, 12), round(140 * progress))
            draw_bone_load(view, index, bx, by, 178 + (PAD_BONE_SIZE - 178) * progress,
                           angle=.23 * (1 - progress) + .09 * progress * side)
        else:
            view.centered(x, y, str(index + 1), 22, color)

    if game.state.carrying == "bone":
        draw_bone_load(view, stored, *HELD_BONE, 178, angle=.23)


def draw_finished_guard(view, session, camera, elapsed):
    progress = smooth(elapsed / SUMMON_SECONDS)
    center = screen_point(session, camera, 0, -.20, WORKBENCH_TOP)
    draw_summon_light(session, camera, *center, elapsed, progress)
    equipment = GUARD_LAYOUT["equipment"]
    if progress > 0:
        draw_prop(view, SWORD_ART, *guard_point(*equipment["blade_hand"]), 298, angle=-.42,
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
    camera = session.camera(game.state.player)
    stored = 2 if session.assembled_at is not None else game.state.bench_bones.get(session.target, 0)
    fitting = stored == 2 and session.assembled_at is None and now >= session.ready_at
    joining = session.assembled_at is not None and now < session.assembled_at + SUMMON_SECONDS
    guard_visible = fitting or session.assembled_at is not None
    view.seal_backdrop.draw(camera, view, game, False, show_seals=False)
    if guard_visible:
        with alpha_blend():
            p.draw_rectangle(0, 0, WIDTH - 1, HEIGHT - 1, 8, 13, 20, 100, filled=True)
            radial_layer(GUARD_FOOT[0], GUARD_FOOT[1] + 280, 329, 319, (68, 116, 115), 83)
    draw_tabletop(session, camera)
    if guard_visible:
        with alpha_blend():
            radial_layer(GUARD_FOOT[0], GUARD_FOOT[1] + 4, 229, 29, (12, 12, 15), 202)
            for index, part in enumerate(PARTS):
                foot = GUARD_LAYOUT["feet"].get(part.tray.action)
                if foot is not None and (session.assembled_at is not None or index in session.fitted):
                    x, y = guard_point(*foot)
                    radial_layer(x, y - 4, 48, 12, (8, 8, 10), 151)
    if session.assembled_at is not None:
        draw_finished_guard(view, session, camera, now - session.assembled_at)
    elif fitting:
        draw_assembly(view, session, now)
    else:
        draw_pads(view, game, session, camera, now, stored)

    bevel((36, HEIGHT - 116, 363, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "해골 병사 조합대", 26, INK)
    bevel((WIDTH - 220, HEIGHT - 111, WIDTH - 36, HEIGHT - 30), PANEL, (124, 105, 75))
    title = "조합 결과" if session.assembled_at is not None else "뼈 묶음"
    value = "병사 완성" if session.assembled_at is not None else f"{stored} / 2"
    if joining:
        title, value = "해골 병사", "조립 중"
    elif fitting:
        title, value = "부품 고정", f"{len(session.fitted)} / {len(PARTS)}"
    view.centered(WIDTH - 128, HEIGHT - 54, title, 18, MUTED)
    view.centered(WIDTH - 128, HEIGHT - 85, value, 26, TEAL if stored == 2 else GOLD)

    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if joining:
        hint = "장착한 뼈에 장비를 갖추고 있어요."
    elif session.assembled_at is not None:
        hint = "해골 병사를 조합했어요. 초소까지 운반하세요."
    elif session.return_at is not None:
        hint = "첫 묶음을 올렸어요. 같은 조합대로 뼈를 한 묶음 더 가져오세요."
    elif fitting and session.assembly_ready:
        hint = "뼈를 모두 끼웠어요. 병사 조합 버튼으로 완성하세요."
    elif fitting and session.missed_slot:
        part = PARTS[session.selected]
        hint = f"{part.tray.label} 부품을 '{part.label}' 윤곽 가까이 놓으세요."
    elif fitting and session.dragging is not None:
        part = PARTS[session.dragging]
        hint = f"'{part.label}' 윤곽이 초록색으로 빛나면 놓으세요."
    elif fitting:
        hint = "뼈를 집어 모양이 맞는 윤곽 가까이 끌어다 놓으세요."
    elif stored == 2:
        hint = "두 번째 뼈 묶음을 올리고 있어요."
    else:
        hint = "E를 누르거나 빛나는 받침을 클릭해 뼈 묶음을 올리세요."
    controls = "← / →  부품 선택    ·    E  끼우기" if fitting and not session.assembly_ready else "조합 작업"
    view.text(56, 91, controls, 18, MUTED)
    view.text(56, 53, hint, 22, TEAL if stored == 2 else INK)
    if stored != 2 or session.assembly_ready:
        draw_button(view, ASSEMBLE_BUTTON if stored == 2 else PLACE_BUTTON, session.pointer,
                    active=session.can_confirm(game, now))
    draw_button(view, RETURN_BUTTON, session.pointer)
