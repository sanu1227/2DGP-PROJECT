"""돌바닥 위에 서는 해골 병사의 1인칭 조립."""

from dataclasses import dataclass, field
from functools import cache, cached_property
from json import loads
from math import atan2, cos, hypot, pi, sin, tau

import pico2d.pico2d as p
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from game.field_art import ROOT as ART_ROOT
from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.play_effects import alpha_blend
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
GESTURE_SECONDS = .52
GUARD_FOOT = (WIDTH // 2, 248.47)
FLOOR_BONE_DEPTH = .58
FLOOR_RINGS = tuple(
    tuple((GUARD_FOOT[0] + width * cos(i * tau / count), y + height * sin(i * tau / count))
          for i in range(count))
    for y, width, height, count in ((227.54, 213.53, 82.83, 44), (233.66, 180.88, 69.49, 40))
)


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
class AssemblyGesture:
    part: int
    title: str
    hint: str
    handle: tuple[float, float]
    travel: tuple[int, int]
    requires: tuple[int, ...]
    blocks: int | None = None

    def near(self, point):
        return hypot(point[0] - self.handle[0], point[1] - self.handle[1]) <= 30

    def progress(self, start, point):
        dx, dy = self.travel
        length = dx * dx + dy * dy
        if not length:
            return float(self.near(point))
        return max(0, min(1, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length))


@dataclass(frozen=True)
class PileBone:
    index: int
    center: tuple[int, int]
    angle: float
    scale: float

    def contains(self, part, point):
        mask = part.alpha_mask
        cx, cy = self.center
        raised = (point[0], cy + (point[1] - cy) / FLOOR_BONE_DEPTH)
        x, y = rotate_about(raised, self.center, -self.angle)
        scale = self.scale * part.image_scale
        pixel_x = (x - cx) / scale + mask.width / 2
        pixel_y = (cy - y) / scale + mask.height / 2
        return (0 <= pixel_x < mask.width and 0 <= pixel_y < mask.height
                and mask.getpixel((int(pixel_x), int(pixel_y))) >= 64)


def assembly_gesture(stage_id, screen, parts, feet, blocked_fragment):
    indices = {part.tray.action: index for index, part in enumerate(parts)}
    if stage_id == "stage_03":
        x, y = screen((409, 131))
        head = indices["head"]
        return AssemblyGesture(head, "턱뼈 잠그기", "매달린 턱뼈를 잡고 위로 돌려 끼우세요.",
                               (x + 2, y - 10), (-15, 26), (head,))
    if stage_id == "stage_04":
        arm = indices["left_arm"]
        elbow = rotate_about(screen((145, 328)), parts[arm].joint, .94)
        return AssemblyGesture(arm, "팔 젖히기", "가슴을 가린 팔꿈치를 왼쪽으로 당기세요.",
                               elbow, (-53, -10), (arm,), indices[blocked_fragment])
    if stage_id == "stage_05":
        x, y = screen((684, 466))
        arm = indices["right_arm"]
        return AssemblyGesture(arm, "어깨 잠그기", "매달린 오른팔을 위로 밀어 올리세요.",
                               (x, y - 34), (0, 46), (arm,))
    if stage_id == "stage_06":
        x, y = feet["right_leg"]
        return AssemblyGesture(indices["right_leg"], "발 딛기", "오른쪽 뒤꿈치를 눌러 해골을 일으키세요.",
                               (x - 9, y + 11), (0, 0), tuple(range(len(parts))))
    return None


@dataclass(frozen=True)
class AssemblyDesign:
    title: str
    art: str
    height: int
    parts: tuple[AssemblyPart, ...]
    feet: dict[str, tuple[float, float]]
    eyes: tuple[tuple[float, float, int], ...]
    gesture: AssemblyGesture | None
    blade_hand: tuple[float, float] | None = None
    blade_pivot: tuple[float, float] | None = None
    shield_center: tuple[float, float] | None = None
    solid_silhouette: bool = False
    bone_pile: tuple[PileBone, ...] = ()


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
    gesture = assembly_gesture(stage_id, screen, parts, feet, layout.get("gesture_block", "chest"))
    equipment = layout.get("equipment")
    solid_silhouette = layout.get("solid_silhouette", False)
    indices = {part.tray.action: index for index, part in enumerate(parts)}
    pile = tuple(PileBone(indices[key], (x, y), angle, scale)
                 for key, (x, y, angle, scale) in layout.get("bone_pile", {}).items())
    if equipment:
        return AssemblyDesign(layout["title"], art, height, tuple(parts), feet, tuple(eyes), gesture, screen(equipment["blade_hand"]),
                              tuple(equipment["blade_pivot"]), screen(equipment["shield_center"]),
                              solid_silhouette=solid_silhouette, bone_pile=pile)
    return AssemblyDesign(layout["title"], art, height, tuple(parts), feet, tuple(eyes), gesture,
                          solid_silhouette=solid_silhouette, bone_pile=pile)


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


def socket_at(point, parts, *, prefer_anchor=False):
    x, y = point
    if prefer_anchor:
        distance, index = min(((x - part.anchor[0]) ** 2 + (y - part.anchor[1]) ** 2, index)
                              for index, part in enumerate(parts))
        if distance <= SNAP_MARGIN ** 2:
            return index, distance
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
    missed_slot: bool = False
    gesture_start: tuple[int, int] | None = None
    gesture_done: float | None = None
    gesture_from: float = 0

    @property
    def assembly_ready(self):
        return (len(self.fitted) == len(self.design.parts)
                and (self.design.gesture is None or self.gesture_done is not None))

    def part_available(self, index):
        gesture = self.design.gesture
        return index not in self.fitted and (gesture is None or gesture.blocks != index or self.gesture_done is not None)

    def part_at_rest(self, index, now):
        snap = self.snaps.get(index)
        return snap is None or now >= snap.started + SNAP_SECONDS

    def gesture_ready(self, now):
        gesture = self.design.gesture
        return (gesture is not None and self.gesture_done is None
                and (gesture.travel != (0, 0) or now >= max(self.fitted_at.values(), default=0) + .44)
                and all(index in self.fitted and self.part_at_rest(index, now) for index in gesture.requires))

    def begin_gesture(self, point, now):
        if self.dragging is not None or not self.gesture_ready(now) or not self.design.gesture.near(point):
            return False
        self.pointer = self.gesture_start = point
        self.missed_slot = False
        return True

    def gesture_progress(self):
        if self.gesture_start is None:
            return 0
        return self.design.gesture.progress(self.gesture_start, self.pointer)

    def complete_gesture(self, now, progress=0):
        if self.dragging is not None or not self.gesture_ready(now):
            return False
        self.gesture_done = now
        self.gesture_from = progress
        self.gesture_start = None
        if self.design.gesture.blocks is not None:
            self.select_part(self.design.gesture.blocks)
        return True

    def release_gesture(self, point, now):
        if self.gesture_start is None:
            return None
        self.pointer = point
        progress = self.gesture_progress()
        self.gesture_start = None
        return progress >= .88 and self.complete_gesture(now, progress if self.design.gesture.travel != (0, 0) else 0)

    def gesture_amount(self, now):
        if self.gesture_done is None:
            return smooth(self.gesture_progress())
        return self.gesture_from + (1 - self.gesture_from) * smooth((now - self.gesture_done) / GESTURE_SECONDS)

    def select_part(self, index):
        if self.dragging is None and self.gesture_start is None and self.part_available(index):
            self.selected = index
            self.missed_slot = False

    def step_part(self, direction):
        if self.dragging is not None or self.gesture_start is not None:
            return
        count = len(self.design.parts)
        for offset in range(1, count + 1):
            index = (self.selected + offset * direction) % count
            if self.part_available(index):
                self.select_part(index)
                return

    def fit_selected(self, now=0):
        if self.dragging is not None or self.gesture_start is not None or not self.part_available(self.selected):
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
        if self.dragging is not None or self.gesture_start is not None:
            return False
        if self.design.bone_pile:
            index = self.pile_bone_at(point)
        else:
            index = next((index for index, part in enumerate(self.design.parts)
                          if self.part_available(index) and part.tray.contains(point)), None)
        if index is None:
            return False
        self.select_part(index)
        self.pointer = point
        self.dragging = index
        return True

    def drop_part(self, point, now=0):
        index = self.dragging
        self.dragging = None
        if index is None:
            return None
        self.selected = index
        part = self.design.parts[index]
        match, distance = socket_at(point, self.design.parts, prefer_anchor=bool(self.design.bone_pile))
        if match == index:
            position, angle = drag_pose(part, point, None if self.design.solid_silhouette else distance)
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
                and (self.gesture_done is None or now >= self.gesture_done + GESTURE_SECONDS)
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


def draw_jaw(view, part, adjustment):
    image = view.field_art.image(part.image_path)
    w, h, scale = image.w, image.h, part.image_scale
    left, right = round(w * .30), round(w * .72)
    top, bottom = round(h * .71), round(h * .90)
    ax, ay = part.anchor

    def clip(a, b, c, d, angle=0, lift=0):
        x = ax + ((a + c) / 2 - w / 2) * scale
        y = ay + (h / 2 - (b + d) / 2) * scale
        if angle:
            pivot = ax + (left - w / 2) * scale, ay + (h / 2 - top) * scale
            x, y = rotate_about((x, y), pivot, angle)
        image.clip_composite_draw(a, h - d, c - a, d - b, angle, "", x, y + lift,
                                  (c - a) * scale, (d - b) * scale)

    clip(0, 0, w, top)
    clip(0, bottom, w, h)
    clip(0, top, left, bottom)
    clip(right, top, w, bottom)
    clip(left, top, right, bottom, -.52 * (1 - adjustment), -4 * (1 - adjustment))


def crouch_amount(session, now):
    gesture = session.design.gesture
    if gesture is None or gesture.travel != (0, 0) or len(session.fitted) != len(session.design.parts):
        return 0
    began = max(session.fitted_at.values(), default=0) + SNAP_SECONDS
    end = now if session.gesture_done is None else session.gesture_done
    rise = 0 if session.gesture_done is None else session.gesture_amount(now)
    return smooth((end - began) / .26) * (1 - rise)


def draw_crouched_leg(view, part, crouch):
    image = view.field_art.image(part.image_path)
    width, height = image.w * part.image_scale, image.h * part.image_scale
    ax, ay = part.anchor
    # 무릎과 발목의 경계를 공유하고, 발목 아래는 통째로 옮겨 발 모양을 유지한다.
    offsets = (((16, -78), (-25, -145), (49, 28), (49, 28)) if part.tray.action == "left_leg"
               else ((16, -78), (33, -38), (0, 0), (0, 0)))
    rows = []
    splits = (0, .25, .79, 1)
    for step, (dx, dy) in zip(splits, offsets):
        x = ax + dx * crouch - width / 2
        y = ay + height * (.5 - step) + dy * crouch
        rows.append(((x, y), (x + width, y)))
    for index in reversed(range(len(rows) - 1)):
        vertices = (*rows[index], *reversed(rows[index + 1]))
        top, bottom = splits[index:index + 2]
        polygon(vertices, (255, 255, 255), image.texture, ((0, top), (1, top), (1, bottom), (0, bottom)))


def supporting_arm(session, now):
    if session.dragging is not None:
        target = session.pointer
        strength = 1
    elif session.snaps:
        index, snap = max(session.snaps.items(), key=lambda entry: entry[1].started)
        strength = 1 - smooth((now - snap.started - .08) / .33)
        target = session.design.parts[index].anchor
    else:
        return None, 0
    if strength <= 0:
        return None, 0
    arms = []
    for index, part in enumerate(session.design.parts):
        if part.tray.action not in ("left_arm", "right_arm"):
            continue
        gesture = session.design.gesture
        if index not in session.fitted or not session.part_at_rest(index, now):
            continue
        if gesture is not None and gesture.part == index and session.gesture_amount(now) < 1:
            continue
        hand = min(part.contours[0], key=lambda point: point[1])
        arms.append((hypot(target[0] - hand[0], target[1] - hand[1]), index, hand))
    if not arms:
        return None, 0
    distance, index, hand = min(arms)
    if distance >= 210:
        return None, 0
    x, y = session.design.parts[index].joint
    angle = (atan2(target[1] - y, target[0] - x) - atan2(hand[1] - y, hand[0] - x) + pi) % tau - pi
    return index, max(-.50, min(.50, angle)) * strength * (1 - smooth((distance - 85) / 125))


def draw_bone_pose(view, session, index, now, crouch, helper, reach):
    part = session.design.parts[index]
    gesture = session.design.gesture
    key = part.tray.action
    if crouch:
        if key in ("left_leg", "right_leg"):
            draw_crouched_leg(view, part, crouch)
        else:
            x, y = part.anchor
            draw_part(view, part, (x + 16 * crouch, y - 78 * crouch))
        return
    if gesture is not None and gesture.part == index and session.gesture_amount(now) < 1:
        loosened = 1 - session.gesture_amount(now)
        if key == "head":
            draw_jaw(view, part, 1 - loosened)
            return
        if key == "left_arm":
            reach = .94 * loosened
            helper = index
        elif key == "right_arm":
            x, y = part.anchor
            draw_part(view, part, (x, y - 34 * loosened), angle=-.12 * loosened)
            return
    angle = reach if index == helper else 0
    point = rotate_about(part.anchor, part.joint, angle) if angle else None
    draw_part(view, part, point, angle=angle)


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


def draw_fitting_bone(view, session, index, now, crouch, helper, reach):
    part = session.design.parts[index]
    snap = session.snaps.get(index)
    elapsed = now - snap.started if snap is not None else SNAP_SECONDS + 1
    if elapsed < SNAP_SECONDS:
        point, angle = snap.pose(part.anchor, now)
        draw_part(view, part, point, angle=angle)
    else:
        draw_bone_pose(view, session, index, now, crouch, helper, reach)
    if elapsed < SNAP_SECONDS + .18:
        x, y = part.joint
        pulse = smooth(elapsed / .09) * (1 - smooth((elapsed - .09) / .27))
        with alpha_blend():
            radial_layer(x, y, 26, 24, TEAL, round(pulse * 92))
            p.draw_circle(x, y, round(3 + 15 * (1 - pulse)), *TEAL, round(150 * pulse))


def draw_awake_eyes(session, now, crouch):
    pointer = session.pointer
    with alpha_blend():
        for x, y, owner in session.design.eyes:
            if owner not in session.fitted or not session.part_at_rest(owner, now):
                continue
            gain = smooth((now - session.fitted_at.get(owner, now)) / .45)
            x, y = x + 16 * crouch, y - 78 * crouch
            dx = max(-2.6, min(2.6, (pointer[0] - x) * .016)) if pointer else 0
            dy = max(-2, min(2, (pointer[1] - y) * .012)) if pointer else 0
            x, y = x + dx, y + dy
            radial_layer(x, y, 9, 7, TEAL, round(90 * gain))
            p.draw_circle(x, y, 2, 167, 236, 199, round(230 * gain), filled=True)


def draw_gesture_hint(view, session, now):
    if not session.gesture_ready(now):
        return
    gesture = session.design.gesture
    x, y = gesture.handle
    dx, dy = gesture.travel
    progress = session.gesture_progress()
    with alpha_blend():
        if dx or dy:
            for step in (.25, .5, .75, 1):
                p.draw_circle(x + dx * step, y + dy * step, 3, *GOLD, 180, filled=True)
            x, y = x + dx * progress, y + dy * progress
        radial_layer(x, y, 31, 26, GOLD, 75)
        p.draw_circle(x, y, 14 if session.gesture_start is None else 10, *GOLD, 230)
        p.draw_circle(x, y, 3, *INK, 240, filled=True)
    view.centered(800, 805, gesture.title, 22, GOLD)


def draw_floor_marks(elapsed=None):
    x, y = GUARD_FOOT
    flash = 0 if elapsed is None else max(0, 1 - abs(elapsed - (SUMMON_SECONDS - .09)) / .24)
    with alpha_blend():
        radial_layer(x, y, 255, 70, TEAL, round(12 + 43 * flash))
        for ring, points in enumerate(FLOOR_RINGS):
            for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                if ring == 0 or i % 4 in (0, 1):
                    p.draw_line(*a, *b, *TEAL, round(43 + 112 * flash))


def draw_finished_guard(view, design, elapsed):
    progress = smooth(elapsed / SUMMON_SECONDS)
    if progress > 0 and design.blade_hand:
        draw_sprite(view.field_art.image(SWORD_ART), *design.blade_hand, 282,
                    angle=-.42, opacity=progress, pivot=design.blade_pivot)
    draw_sprite(view.field_art.image(design.art), *GUARD_FOOT, design.height, stand=True)
    if progress > 0 and design.shield_center:
        draw_sprite(view.field_art.image(SHIELD_ART), *design.shield_center, 217,
                    angle=.12, opacity=progress)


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
        if not session.part_available(bone.index):
            tint = (142, 137, 132)
        polygon(corners, tint, image.texture, uv)


def draw_assembly(view, session, now):
    design = session.design
    parts = design.parts
    match, distance = None, None
    if design.solid_silhouette:
        draw_sprite(view.field_art.image(design.art), *GUARD_FOOT, design.height, stand=True, tint=(0, 0, 0))
    elif session.dragging is not None:
        match, distance = socket_at(session.pointer, parts)
    crouch = crouch_amount(session, now)
    helper, reach = supporting_arm(session, now)
    for index, part in enumerate(parts):
        fitted = index in session.fitted
        available = session.part_available(index)
        held = session.dragging == index
        focused = not fitted and session.selected == index
        snapped = held and match == index
        if fitted:
            draw_fitting_bone(view, session, index, now, crouch, helper, reach)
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
    draw_awake_eyes(session, now, crouch)
    if session.dragging is None:
        draw_gesture_hint(view, session, now)
    if session.dragging is not None:
        part = parts[session.dragging]
        snapped = match == session.dragging
        point, angle = drag_pose(part, session.pointer, distance if snapped else None)
        if not design.bone_pile:
            stroke_outline(part, TEAL if snapped else GOLD, 172, point, angle=angle)
        draw_part(view, part, point, angle=angle)


def draw_workbench_view(view, game, session):
    design = session.design
    now = view.now()
    elapsed = None if session.assembled_at is None else now - session.assembled_at
    joining = elapsed is not None and elapsed < SUMMON_SECONDS
    backdrop = view.field_art.image(f"{ASSEMBLY_BACKDROPS}/{game.level.id}.jpg")
    backdrop.draw(WIDTH / 2, HEIGHT / 2, WIDTH, HEIGHT)
    crouch = crouch_amount(session, now)
    with alpha_blend():
        radial_layer(*GUARD_FOOT, 222, 37, (10, 12, 14), 150)
        for index, part in enumerate(design.parts):
            foot = design.feet.get(part.tray.action)
            if foot is not None and (elapsed is not None or index in session.fitted):
                x, y = foot
                if part.tray.action == "left_leg":
                    x, y = x + 49 * crouch, y + 28 * crouch
                radial_layer(x, y - 5, 49, 14, (6, 9, 10), 212)
    draw_floor_marks(elapsed)
    if elapsed is not None:
        draw_finished_guard(view, design, elapsed)
        draw_awake_eyes(session, now, 0)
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
    elif session.gesture_ready(now) and session.dragging is None:
        hint = design.gesture.hint
    elif design.gesture is not None and len(session.fitted) == len(design.parts):
        hint = "해골이 몸을 낮춰 발을 디디고 있어요."
    elif design.solid_silhouette:
        hint = ("뼈의 모양이 실루엣에 맞는 자리를 찾아보세요." if session.missed_slot else
                "바닥의 뼈를 집어 실루엣에 맞춰 끼워 보세요.")
    elif session.missed_slot:
        part = design.parts[session.selected]
        hint = f"{part.tray.label} 부품을 '{part.label}' 윤곽 가까이 놓으세요."
    elif session.dragging is not None:
        part = design.parts[session.dragging]
        hint = f"'{part.label}' 윤곽이 초록색으로 빛나면 놓으세요."
    else:
        hint = ("왼팔을 먼저 끼워 몸통 자리를 열어 주세요."
                if design.gesture is not None and design.gesture.blocks is not None and session.gesture_done is None
                else "양옆의 뼈를 집어 모양이 맞는 윤곽 가까이 끌어다 놓으세요.")
    if session.gesture_ready(now):
        controls = "E  추가 조작"
    elif session.assembly_ready:
        controls = "조합 작업"
    else:
        controls = "마우스 드래그" if design.bone_pile else "← / →  부품 선택    ·    E  끼우기"
    view.text(56, 91, controls, 18, MUTED)
    view.text(56, 53, hint, 22, TEAL)
    if session.assembly_ready:
        draw_button(view, ASSEMBLE_BUTTON, session.pointer, active=session.can_confirm(game, now))
    draw_button(view, RETURN_BUTTON, session.pointer)
