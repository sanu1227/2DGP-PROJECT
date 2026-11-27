"""돌바닥 위에 서는 해골 병사의 1인칭 조립."""

from dataclasses import dataclass, field
from functools import cache, cached_property
from json import loads
from math import cos, hypot, pi, sin, tau

import pico2d.pico2d as p
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from game.field_art import ROOT as ART_ROOT
from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.play_effects import DEPLOY_MOTION_SECONDS, alpha_blend
from game.scenery import texture_tint
from game.inspection_view import GOLD, INK, MUTED, PANEL, RETURN_BUTTON, TEAL, draw_button, polygon
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


ACTION_BOUNDS = (1095, 48, 1334, 99)
ASSEMBLE_BUTTON = Button("assemble", "E  병사 조합", ACTION_BOUNDS)
SOLDIER_ART = "workbench_v1/dread_guard.png"
SWORD_ART = "workbench_v1/dread_blade.png"
SHIELD_ART = "workbench_v1/round_shield.png"
ASSEMBLY_BACKDROPS = "workbench_v1/assembly_backdrops"
SUMMON_SECONDS = .52
SNAP_SECONDS = .18
SNAP_MARGIN = 24
FIT_TOLERANCES = {"stage_02": 17, "stage_03": 16, "stage_04": 15, "stage_05": 14, "stage_06": 13}
GUARD_FOOT = (WIDTH // 2, 248.47)
FLOOR_BONE_DEPTH = .58
FLOOR_RINGS = tuple(
    tuple((GUARD_FOOT[0] + width * cos(i * tau / count), y + height * sin(i * tau / count))
          for i in range(count))
    for y, width, height, count in ((227.54, 213.53, 82.83, 44), (233.66, 180.88, 69.49, 40))
)
SWORD_DEPLOY = (
    (0, 0, 0), (.16, -.62, -1.10), (.31, -.76, -1.58),
    (.46, .46, .29), (.57, .37, -.04), (DEPLOY_MOTION_SECONDS, 0, 0),
)
FISTS_DEPLOY = (
    (0, 0, 0), (.14, -.20, -.72), (.28, -.25, -2.14),
    (.39, -.96, -1.21), (.48, -.91, -1.24), (.61, -.48, -.95), (.78, 0, 0),
)
GUARD_ELBOWS = {
    "stage_02": ((235, 364), (681, 369)),
    "stage_03": ((216, 336), (585, 335)),
    "stage_04": ((169, 366), (635, 363)),
    "stage_05": ((165, 345), (630, 353)),
    "stage_06": ((202, 344), (594, 338)),
}


def deployment_arm_angles(age, armed, side):
    """검 쪽 팔은 베는 동작, 맨손은 양 주먹을 들어 경계하는 동작을 한다."""
    frames = SWORD_DEPLOY if armed else FISTS_DEPLOY
    age = None if age is None else age - side * .04
    if age is None or not 0 <= age < frames[-1][0]:
        return 0, 0
    direction = -1 if side else 1
    for (start, upper, lower), (end, next_upper, next_lower) in zip(frames, frames[1:]):
        if age <= end:
            progress = smooth((age - start) / (end - start))
            return (direction * (upper + (next_upper - upper) * progress),
                    direction * (lower + (next_lower - lower) * progress))


@dataclass(frozen=True)
class GuardArm:
    path: str
    center: tuple[float, float]
    shoulder: tuple[float, float]
    elbow: tuple[float, float]


@dataclass(frozen=True)
class AssemblyPart:
    tray: Button
    label: str
    image_path: str
    joint: tuple[float, float]
    anchor: tuple[int, int]
    image_scale: float
    outline: tuple[tuple[tuple[int, int], ...], ...]
    tray_angle: float
    bitmap: Image.Image | None = None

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
    def alpha_mask(self):
        if self.bitmap is not None:
            return self.bitmap.getchannel("A")
        with Image.open(ART_ROOT / self.image_path) as image:
            return image.convert("RGBA").getchannel("A")

    @cached_property
    def socket_mask(self):
        mask = self.alpha_mask
        size = tuple(max(1, round(length * self.image_scale)) for length in mask.size)
        return mask.resize(size, Image.Resampling.BILINEAR).point(lambda value: 255 if value >= 64 else 0)

    @cached_property
    def catch_bounds(self):
        xs, ys = zip(*(point for loop in self.contours for point in loop))
        return min(xs) - SNAP_MARGIN, min(ys) - SNAP_MARGIN, max(xs) + SNAP_MARGIN, max(ys) + SNAP_MARGIN

    def distance_to_socket(self, point):
        if self.bitmap is not None:
            mask = self.socket_mask
            x = round(point[0] - self.anchor[0] + mask.width / 2)
            y = round(self.anchor[1] - point[1] + mask.height / 2)
            if 0 <= x < mask.width and 0 <= y < mask.height and mask.getpixel((x, y)):
                return 0
            left, top = max(0, x - SNAP_MARGIN), max(0, y - SNAP_MARGIN)
            right, bottom = min(mask.width, x + SNAP_MARGIN + 1), min(mask.height, y + SNAP_MARGIN + 1)
            if left >= right or top >= bottom:
                return float("inf")
            region = mask.crop((left, top, right, bottom))
            return min(((left + i % region.width - x) ** 2 + (top + i // region.width - y) ** 2
                        for i, value in enumerate(region.tobytes()) if value), default=float("inf"))
        left, bottom, right, top = self.catch_bounds
        x, y = point
        if left <= x <= right and bottom <= y <= top:
            return min(outline_distance_sq(point, loop) for loop in self.contours)
        return float("inf")


PART_LABELS = (
    ("head", "두개골", "머리", 0),
    ("chest", "몸통 뼈", "몸통", -pi / 2),
    ("left_arm", "왼팔 뼈", "왼팔", -1.24),
    ("right_arm", "오른팔 뼈", "오른팔", 1.30),
    ("left_leg", "왼다리 뼈", "왼다리", -1.24),
    ("right_leg", "오른다리 뼈", "오른다리", 1.23),
)


EYES = {
    "stage_02": ((431, 100), (481, 100)),
    "stage_03": ((382, 84), (414, 84)),
    "stage_04": ((382, 99), (419, 99)),
    "stage_05": ((376, 94), (416, 94)),
    "stage_06": ((382, 85), (414, 85)),
}


def rotate_about(point, pivot, angle):
    x, y = point[0] - pivot[0], point[1] - pivot[1]
    c, s = cos(angle), sin(angle)
    return pivot[0] + x * c - y * s, pivot[1] + x * s + y * c


@dataclass(frozen=True)
class PileBone:
    index: int
    center: tuple[int, int]
    angle: float
    scale: float

    def grip_offset(self, point):
        cx, cy = self.center
        raised = (point[0], cy + (point[1] - cy) / FLOOR_BONE_DEPTH)
        x, y = rotate_about(raised, self.center, -self.angle)
        return (x - cx) / self.scale, (y - cy) / self.scale

    def contains(self, part, point):
        mask = part.alpha_mask
        dx, dy = self.grip_offset(point)
        pixel_x = dx / part.image_scale + mask.width / 2
        pixel_y = -dy / part.image_scale + mask.height / 2
        return (0 <= pixel_x < mask.width and 0 <= pixel_y < mask.height
                and mask.getpixel((int(pixel_x), int(pixel_y))) >= 64)


@dataclass(frozen=True)
class AssemblyDesign:
    title: str
    art: str
    height: int
    parts: tuple[AssemblyPart, ...]
    feet: dict[str, tuple[float, float]]
    eyes: tuple[tuple[float, float, int], ...]
    blade_hand: tuple[float, float] | None = None
    blade_pivot: tuple[float, float] | None = None
    shield_center: tuple[float, float] | None = None
    solid_silhouette: bool = False
    bone_pile: tuple[PileBone, ...] = ()
    fit_tolerance: int = SNAP_MARGIN
    deployment_arms: tuple[GuardArm, ...] = ()


def cut_fragments(art, regions, screen, scale, reserved):
    with Image.open(ART_ROOT / art) as source:
        image = source.convert("RGBA")
    remaining = image.getchannel("A")
    for part, (x, y) in reserved:
        alpha = part.alpha_mask
        mask = Image.new("L", image.size)
        mask.paste(alpha.point(lambda value: 255 if value else 0),
                   (round(x - alpha.width / 2), round(y - alpha.height / 2)))
        remaining.paste(0, (0, 0), mask)
    for key, vertices in regions.items():
        if vertices is None:
            piece_alpha = remaining
        else:
            region = Image.new("L", image.size)
            ImageDraw.Draw(region).polygon([tuple(point) for point in vertices], fill=255)
            piece_alpha = ImageChops.multiply(remaining, region)
            remaining = ImageChops.subtract(remaining, piece_alpha)
        bounds = piece_alpha.getbbox()
        if reserved and bounds:
            # 기존 부품 경계에 남은 반투명 픽셀이 조각의 기준점을 멀리 미는 경우를 막는다.
            left, top, right, bottom = bounds
            solid = piece_alpha.crop(bounds).point(lambda value: 255 if value >= 64 else 0)
            if core := solid.filter(ImageFilter.MedianFilter(5)).getbbox():
                x0, y0, x1, y1 = core
                bounds = (max(left, left + x0 - 3), max(top, top + y0 - 3),
                          min(right, left + x1 + 3), min(bottom, top + y1 + 3))
        if bounds is None:
            raise ValueError(f"해골 조각 {key}의 영역이 비어 있습니다.")
        left, top, right, bottom = bounds
        bitmap = image.crop(bounds)
        bitmap.putalpha(piece_alpha.crop(bounds))
        anchor = tuple(round(value) for value in screen(((left + right) / 2, (top + bottom) / 2)))
        yield AssemblyPart(Button(key, "", (0, 0, 0, 0)), "", art, anchor, anchor,
                           scale, (), 0, bitmap=bitmap)


@cache
def assembly_design(stage_id):
    if stage_id == "stage_02":
        art = SOLDIER_ART
        layout_path = "workbench_v1/dread_guard_layout.json"
        part_dir = "workbench_v1/assembly_parts"
    else:
        part_dir = f"workbench_v1/guardians/{stage_id}"
        art = f"{part_dir}/guard.png"
        layout_path = f"{part_dir}/layout.json"
    layout = loads((ART_ROOT / layout_path).read_text(encoding="utf-8"))
    source_width, source_height = layout["art_size"]
    height = layout["display_height"]
    scale = height / source_height

    def screen(point):
        x, y = point
        return GUARD_FOOT[0] + (x - source_width / 2) * scale, GUARD_FOOT[1] + (source_height - y) * scale

    regions = layout.get("fragment_regions")
    reserved_keys = layout.get("reserved_parts", ())
    parts, reserved = [], []
    for index, (key, label, socket_label, angle) in enumerate(PART_LABELS):
        if regions and key not in reserved_keys:
            continue
        x = 94 if index % 2 == 0 else WIDTH - 310
        y = 620 - 197 * (index // 2)
        part = layout["parts"][key]
        entry = AssemblyPart(
            Button(key, label, (x, y, x + 216, y + 138)), socket_label, f"{part_dir}/{key}.png",
            screen(part["joint"]), tuple(round(value) for value in screen(part["center"])), scale,
            tuple(tuple(tuple(point) for point in loop) for loop in part["outline"]), angle,
        )
        parts.append(entry)
        reserved.append((entry, part["center"]))
    if regions:
        parts.extend(cut_fragments(art, regions, screen, scale, reserved))
    feet = {key: screen(point) for key, point in layout["feet"].items()}
    eyes = []
    for point in EYES[stage_id]:
        position = screen(point)
        owner, _ = socket_at(position, parts)
        if owner is not None:
            eyes.append((*position, owner))
    equipment = layout.get("equipment")
    solid_silhouette = layout.get("solid_silhouette", False)
    indices = {part.tray.action: index for index, part in enumerate(parts)}
    pile = tuple(PileBone(indices[key], (x, y), angle, scale)
                 for key, (x, y, angle, scale) in layout.get("bone_pile", {}).items())
    fit_tolerance = FIT_TOLERANCES[stage_id]
    arm_names = ("left_arm",) if equipment else ("left_arm", "right_arm")
    arms = tuple(GuardArm(f"{part_dir}/{key}.png", tuple(layout["parts"][key]["center"]),
                          tuple(layout["parts"][key]["joint"]), elbow)
                 for key, elbow in zip(arm_names, GUARD_ELBOWS[stage_id]))
    if equipment:
        return AssemblyDesign(layout["title"], art, height, tuple(parts), feet, tuple(eyes), screen(equipment["blade_hand"]),
                              tuple(equipment["blade_pivot"]), screen(equipment["shield_center"]),
                              solid_silhouette=solid_silhouette, bone_pile=pile, fit_tolerance=fit_tolerance,
                              deployment_arms=arms)
    return AssemblyDesign(layout["title"], art, height, tuple(parts), feet, tuple(eyes),
                          solid_silhouette=solid_silhouette, bone_pile=pile, fit_tolerance=fit_tolerance,
                          deployment_arms=arms)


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


def socket_at(point, parts):
    x, y = point
    distance, _, index = min(
        (part.distance_to_socket(point), (x - part.anchor[0]) ** 2 + (y - part.anchor[1]) ** 2, index)
        for index, part in enumerate(parts)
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
    design: AssemblyDesign
    pointer: tuple[int, int] | None = None
    return_at: float | None = None
    assembled_at: float | None = None
    selected: int = 0
    fitted: set[int] = field(default_factory=set)
    snaps: dict[int, BoneSnap] = field(default_factory=dict)
    fitted_at: dict[int, float] = field(default_factory=dict)
    dragging: int | None = None
    grip_offset: tuple[float, float] = (0, 0)
    missed_slot: bool = False

    @property
    def assembly_ready(self):
        return len(self.fitted) == len(self.design.parts)

    def part_available(self, index):
        return index not in self.fitted

    def part_at_rest(self, index, now):
        snap = self.snaps.get(index)
        return snap is None or now >= snap.started + SNAP_SECONDS

    def select_part(self, index):
        if self.dragging is None and self.part_available(index):
            self.selected = index
            self.missed_slot = False

    def step_part(self, direction):
        if self.dragging is not None:
            return
        count = len(self.design.parts)
        for offset in range(1, count + 1):
            index = (self.selected + offset * direction) % count
            if self.part_available(index):
                self.select_part(index)
                return

    def fit_selected(self, now=0):
        if self.dragging is not None or not self.part_available(self.selected):
            return False
        self.fitted.add(self.selected)
        self.fitted_at[self.selected] = now
        self.missed_slot = False
        if not self.assembly_ready:
            self.step_part(1)
        return True

    def pile_bone_at(self, point):
        for bone in reversed(self.design.bone_pile):
            index = bone.index
            if (self.part_available(index) and self.dragging != index
                    and bone.contains(self.design.parts[index], point)):
                return index
        return None

    def grab_part(self, point):
        if self.dragging is not None:
            return False
        if self.design.bone_pile:
            index = self.pile_bone_at(point)
        else:
            index = next((index for index, part in enumerate(self.design.parts)
                          if self.part_available(index) and part.tray.contains(point)), None)
        if index is None:
            return False
        if self.design.bone_pile:
            bone = next(bone for bone in self.design.bone_pile if bone.index == index)
            self.grip_offset = bone.grip_offset(point)
        self.select_part(index)
        self.pointer = point
        self.dragging = index
        return True

    def held_center(self, point):
        return point[0] - self.grip_offset[0], point[1] - self.grip_offset[1]

    def drop_part(self, point, now=0):
        index = self.dragging
        self.dragging = None
        if index is None:
            return None
        self.selected = index
        part = self.design.parts[index]
        if self.design.bone_pile:
            position, angle = self.held_center(point), 0
            fits = hypot(position[0] - part.anchor[0], position[1] - part.anchor[1]) <= self.design.fit_tolerance
        else:
            match, distance = socket_at(point, self.design.parts)
            fits = match == index
            position, angle = drag_pose(part, point, distance if fits and not self.design.solid_silhouette else None)
        if fits:
            self.snaps[index] = BoneSnap(now, position, angle)
            return self.fit_selected(now)
        if self.design.bone_pile:
            self.missed_slot = self.pile_bone_at(point) is None
        else:
            self.missed_slot = not part.tray.contains(point)
        return False if self.missed_slot else None

    @classmethod
    def open(cls, game, target: Pos):
        if game.workbench_target() != target:
            return None
        if game.state.carrying == "bone" and not game.act_at_workbench(target):
            return None
        if game.state.bench_bones.get(target, 0) == 2 and game.workbench_target() == target:
            return cls(target, assembly_design(game.level.id))
        return None

    def can_confirm(self, game, now):
        return (self.return_at is None and game.workbench_target() == self.target
                and game.state.bench_bones.get(self.target, 0) == 2
                and (not self.assembly_ready or all(self.part_at_rest(index, now) for index in self.fitted)))

    def can_fit(self, game, now):
        return not self.assembly_ready and self.can_confirm(game, now)

    def finish(self, now):
        self.assembled_at = now
        self.return_at = now + SUMMON_SECONDS + .36

    def clicked_action(self, point):
        return self.assembly_ready and ASSEMBLE_BUTTON.contains(point)


def draw_sprite(image, x, y, size, *, angle=0, opacity=1, stand=False, pivot=None, tint=None):
    scale = size / max(image.w, image.h)
    width, height = image.w * scale, image.h * scale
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


def part_image(view, part):
    if part.bitmap is not None:
        return view.field_art.rgba_image((part.image_path, part.tray.action), part.bitmap)
    return view.field_art.image(part.image_path)


def draw_part(view, part, point=None, *, scale=1, angle=0, opacity=1, tint=None):
    image = part_image(view, part)
    draw_sprite(image, *(point or part.anchor), max(image.w, image.h) * scale * part.image_scale,
                angle=angle, opacity=opacity, tint=tint)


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


def draw_fitting_bone(view, session, index, now):
    part = session.design.parts[index]
    snap = session.snaps.get(index)
    elapsed = now - snap.started if snap is not None else SNAP_SECONDS + 1
    if elapsed < SNAP_SECONDS:
        point, angle = snap.pose(part.anchor, now)
        draw_part(view, part, point, angle=angle)
    else:
        draw_part(view, part)
    if elapsed < SNAP_SECONDS + .18:
        x, y = part.joint
        pulse = smooth(elapsed / .09) * (1 - smooth((elapsed - .09) / .27))
        with alpha_blend():
            radial_layer(x, y, 26, 24, TEAL, round(pulse * 92))
            p.draw_circle(x, y, round(3 + 15 * (1 - pulse)), *TEAL, round(150 * pulse))


def draw_awake_eyes(session, now):
    pointer = session.pointer
    with alpha_blend():
        for x, y, owner in session.design.eyes:
            if owner not in session.fitted or not session.part_at_rest(owner, now):
                continue
            gain = smooth((now - session.fitted_at.get(owner, now)) / .45)
            dx = max(-2.6, min(2.6, (pointer[0] - x) * .016)) if pointer else 0
            dy = max(-2, min(2, (pointer[1] - y) * .012)) if pointer else 0
            x, y = x + dx, y + dy
            radial_layer(x, y, 9, 7, TEAL, round(90 * gain))
            p.draw_circle(x, y, 2, 167, 236, 199, round(230 * gain), filled=True)


def draw_floor_marks(elapsed=None):
    x, y = GUARD_FOOT
    flash = 0 if elapsed is None else max(0, 1 - abs(elapsed - (SUMMON_SECONDS - .09)) / .24)
    with alpha_blend():
        radial_layer(x, y, 255, 70, TEAL, round(12 + 43 * flash))
        for ring, points in enumerate(FLOOR_RINGS):
            for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                if ring == 0 or i % 4 in (0, 1):
                    p.draw_line(*a, *b, *TEAL, round(43 + 112 * flash))


@cache
def guard_arm_layers(art, arms):
    """완성 그림의 팔을 팔꿈치에서 나눠 두 뼈가 각각 회전할 수 있게 한다."""
    with Image.open(ART_ROOT / art) as source:
        body = source.convert("RGBA")
    remaining = body.getchannel("A")
    layers = []
    span = max(body.size) * 2
    overlap = body.height * .028
    for arm in arms:
        with Image.open(ART_ROOT / arm.path) as source:
            mask = source.convert("RGBA").getchannel("A").point(lambda value: 255 if value else 0)
        region = Image.new("L", body.size)
        region.paste(mask, (round(arm.center[0] - mask.width / 2), round(arm.center[1] - mask.height / 2)))
        alpha = ImageChops.multiply(remaining, region)
        remaining = ImageChops.subtract(remaining, alpha)
        ex, ey = arm.elbow
        dx, dy = ex - arm.shoulder[0], ey - arm.shoulder[1]
        length = hypot(dx, dy)
        dx, dy = dx / length, dy / length
        pieces = []
        # 절단면을 조금 겹쳐 팔꿈치를 구부려도 관절에 빈틈이 보이지 않게 한다.
        for side in (-1, 1):
            cut = Image.new("L", body.size)
            ImageDraw.Draw(cut).polygon([
                (ex + dx * forward - dy * across, ey + dy * forward + dx * across)
                for forward, across in ((-side * overlap, -span), (-side * overlap, span),
                                        (side * span, span), (side * span, -span))
            ], fill=255)
            piece_alpha = ImageChops.multiply(alpha, cut)
            bounds = piece_alpha.getbbox()
            piece = body.crop(bounds)
            piece.putalpha(piece_alpha.crop(bounds))
            left, top, right, bottom = bounds
            pieces.append((piece, ((left + right) / 2, (top + bottom) / 2)))
        layers.append(tuple(pieces))
    body.putalpha(remaining)
    return body, tuple(layers)


def draw_finished_guard(view, design, elapsed, *, foot=GUARD_FOOT, scale=1, opacity=1, tint=None, age=None):
    """같은 완성 병사를 조립 화면과 배치 화면의 크기에 맞춰 그린다."""
    size = design.height * scale
    armed = design.blade_hand is not None
    angles = tuple(deployment_arm_angles(age, armed, side) for side in range(len(design.deployment_arms)))
    moving = any(upper or lower for upper, lower in angles)

    def position(point):
        x, y = point
        return foot[0] + (x - GUARD_FOOT[0]) * scale, foot[1] + (y - GUARD_FOOT[1]) * scale

    progress = smooth(elapsed / SUMMON_SECONDS)

    def blade(hand, angle=0):
        draw_sprite(view.field_art.image(SWORD_ART), *hand, 282 * scale,
                    angle=-.42 + angle, opacity=progress * opacity, pivot=design.blade_pivot, tint=tint)

    if moving:
        body, limbs = guard_arm_layers(design.art, design.deployment_arms)
        image = view.field_art.rgba_image((design.art, "deployment_body"), body)
    else:
        image = view.field_art.image(design.art)
        if armed and progress > 0:
            blade(position(design.blade_hand))
    draw_sprite(image, *foot, size, stand=True, opacity=opacity, tint=tint)
    if progress > 0 and design.shield_center:
        draw_sprite(view.field_art.image(SHIELD_ART), *position(design.shield_center), 217 * scale,
                    angle=.12, opacity=progress * opacity, tint=tint)
    if not moving:
        return

    image_scale = size / max(image.w, image.h)

    def source_position(point):
        x, y = point
        return foot[0] + (x - image.w / 2) * image_scale, foot[1] + (image.h - y) * image_scale

    for side, (arm, (upper, lower), (shoulder_angle, elbow_angle)) in enumerate(
            zip(design.deployment_arms, limbs, angles)):
        shoulder, elbow = source_position(arm.shoulder), source_position(arm.elbow)
        turned_elbow = rotate_about(elbow, shoulder, shoulder_angle)

        def forearm(point):
            return rotate_about(rotate_about(point, shoulder, shoulder_angle), turned_elbow, elbow_angle)

        upper_at = rotate_about(source_position(upper[1]), shoulder, shoulder_angle)
        lower_at = forearm(source_position(lower[1]))
        twist = shoulder_angle + elbow_angle
        if armed and progress > 0:
            blade(forearm(position(design.blade_hand)), twist)
        for name, (bitmap, _), center, angle in (("upper", upper, upper_at, shoulder_angle),
                                                  ("forearm", lower, lower_at, twist)):
            segment = view.field_art.rgba_image((design.art, name, side), bitmap)
            draw_sprite(segment, *center, max(segment.w, segment.h) * image_scale,
                        angle=angle, opacity=opacity, tint=tint)


def draw_bone_pile(view, session):
    visible = [bone for bone in session.design.bone_pile
               if bone.index not in session.fitted and session.dragging != bone.index]
    if not visible:
        return
    hovered = session.pile_bone_at(session.pointer) if session.pointer is not None and session.dragging is None else None
    with alpha_blend():
        for bone in visible:
            x, y = bone.center
            radial_layer(x, y - 13, 67 * bone.scale, 20 * bone.scale, (7, 6, 10), 112)
    for bone in visible:
        part = session.design.parts[bone.index]
        image = part_image(view, part)
        x, y = bone.center
        scale = bone.scale * part.image_scale / 2
        w, h = image.w * scale, image.h * scale
        c, s = cos(bone.angle), sin(bone.angle)
        corners = [(x + dx * c - dy * s, y + (dx * s + dy * c) * FLOOR_BONE_DEPTH)
                   for dx, dy in ((-w, h), (w, h), (w, -h), (-w, -h))]
        uv = ((0, 0), (1, 0), (1, 1), (0, 1))
        polygon([(px + 4, py - 5) for px, py in corners], (8, 7, 9), image.texture, uv, alpha=96)
        tint = (255, 255, 255) if hovered == bone.index else (225, 219, 212)
        polygon(corners, tint, image.texture, uv)


def draw_assembly(view, session, now):
    design = session.design
    parts = design.parts
    match, distance = None, None
    if design.solid_silhouette:
        draw_sprite(view.field_art.image(design.art), *GUARD_FOOT, design.height, stand=True, tint=(0, 0, 0))
    elif session.dragging is not None:
        match, distance = socket_at(session.pointer, parts)
    for index, part in enumerate(parts):
        fitted = index in session.fitted
        available = session.part_available(index)
        held = session.dragging == index
        focused = not fitted and session.selected == index
        snapped = held and match == index
        if fitted:
            draw_fitting_bone(view, session, index, now)
        elif not design.solid_silhouette:
            color = TEAL if snapped else GOLD if focused else (163, 184, 178)
            draw_part(view, part, opacity=.70, tint=(86, 138, 114) if snapped else (36, 47, 53))
            stroke_outline(part, color, 229 if focused else 126)
            if held:
                x, y = part.joint
                with alpha_blend():
                    radial_layer(x, y, 27, 25, color, 74 if snapped else 32)
                    p.draw_circle(x, y, 5, *color, 216)
                    p.draw_circle(x, y, 2, *color, 216, filled=True)

        if design.bone_pile:
            continue
        left, bottom, right, top = part.tray.bounds
        x = (left + right) // 2
        hovered = available and session.pointer is not None and part.tray.contains(session.pointer)
        margin = TEAL if fitted else GOLD if focused or hovered else (131, 105, 76)
        bevel(part.tray.bounds, (58, 45, 36) if hovered else (37, 32, 30), margin)
        if not fitted and not held:
            point, scale = part.tray_pose
            with alpha_blend():
                radial_layer(x, (bottom + top) // 2 + 6, 64, 33, (217, 158, 93), 61 if focused else 37)
                radial_layer(x, (bottom + top) // 2, 62, 10, (8, 7, 6), 156)
            stroke_outline(part, (247, 211, 154), 109 if focused else 70,
                           point, scale=scale, angle=part.tray_angle)
            draw_part(view, part, point, scale=scale, angle=part.tray_angle, opacity=1 if available else .38)
        label = f"{part.label} 장착" if fitted else part.tray.label
        view.centered(x, bottom + 21, label, 18, margin if fitted or focused else INK)

    if design.bone_pile:
        draw_bone_pile(view, session)
    draw_awake_eyes(session, now)
    if session.dragging is not None:
        part = parts[session.dragging]
        if design.bone_pile:
            point, angle = session.held_center(session.pointer), 0
        else:
            snapped = match == session.dragging
            point, angle = drag_pose(part, session.pointer, distance if snapped else None)
            stroke_outline(part, TEAL if snapped else GOLD, 172, point, angle=angle)
        draw_part(view, part, point, angle=angle)


def draw_workbench_view(view, game, session):
    design = session.design
    now = view.now()
    elapsed = None if session.assembled_at is None else now - session.assembled_at
    joining = elapsed is not None and elapsed < SUMMON_SECONDS
    backdrop = view.field_art.image(f"{ASSEMBLY_BACKDROPS}/{game.level.id}.jpg")
    backdrop.draw(WIDTH / 2, HEIGHT / 2, WIDTH, HEIGHT)
    with alpha_blend():
        radial_layer(*GUARD_FOOT, 222, 37, (10, 12, 14), 150)
        for index, part in enumerate(design.parts):
            foot = design.feet.get(part.tray.action)
            if foot is not None and (elapsed is not None or index in session.fitted):
                x, y = foot
                radial_layer(x, y - 5, 49, 14, (6, 9, 10), 212)
    draw_floor_marks(elapsed)
    if elapsed is not None:
        draw_finished_guard(view, design, elapsed)
        draw_awake_eyes(session, now)
    else:
        draw_assembly(view, session, now)

    bevel((36, HEIGHT - 116, 363, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, f"{design.title} 조립", 26, INK)
    bevel((WIDTH - 220, HEIGHT - 111, WIDTH - 36, HEIGHT - 30), PANEL, (124, 105, 75))
    if joining:
        title, value = "해골 병사", "조립 중"
    elif elapsed is not None:
        title, value = "조합 결과", "병사 완성"
    else:
        title, value = "부품 고정", f"{len(session.fitted)} / {len(design.parts)}"
    view.centered(WIDTH - 128, HEIGHT - 54, title, 18, MUTED)
    view.centered(WIDTH - 128, HEIGHT - 85, value, 26, TEAL)

    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if joining:
        hint = "장착한 뼈에 마력을 넣고 있어요."
    elif elapsed is not None:
        hint = "해골 병사를 조합했어요. 초소까지 운반하세요."
    elif session.assembly_ready:
        hint = "뼈를 모두 끼웠어요. 병사 조합 버튼으로 완성하세요."
    elif design.solid_silhouette:
        hint = ("뼈의 윤곽을 실루엣에 조금 더 정확히 겹쳐 보세요." if session.missed_slot else
                "바닥의 뼈를 집어 실루엣에 맞춰 끼워 보세요.")
    elif session.missed_slot:
        part = design.parts[session.selected]
        hint = f"{part.tray.label} 부품을 '{part.label}' 윤곽 가까이 놓으세요."
    elif session.dragging is not None:
        part = design.parts[session.dragging]
        hint = f"'{part.label}' 윤곽이 초록색으로 빛나면 놓으세요."
    else:
        hint = "양옆의 뼈를 집어 모양이 맞는 윤곽 가까이 끌어다 놓으세요."
    if session.assembly_ready:
        controls = "조합 작업"
    else:
        controls = "마우스 드래그" if design.bone_pile else "← / →  부품 선택    ·    E  끼우기"
    view.text(56, 91, controls, 18, MUTED)
    view.text(56, 53, hint, 22, TEAL)
    if session.assembly_ready:
        draw_button(view, ASSEMBLE_BUTTON, session.pointer, active=session.can_confirm(game, now))
    draw_button(view, RETURN_BUTTON, session.pointer)
