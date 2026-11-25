"""수리공 시점의 뼈 받침과 해골 병사 조립."""

from dataclasses import dataclass, field
from math import cos, pi, sin, tau

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.levels import DIRECTIONS, Pos
from game.play_effects import WORK_SECONDS, alpha_blend
from game.seal_controls import HEADINGS
from game.seal_view import Camera, GOLD, INK, MUTED, PANEL, RETURN_BUTTON, TEAL, WORKBENCH_TOP, draw_button, polygon
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


ACTION_BOUNDS = (1095, 48, 1334, 99)
PLACE_BUTTON = Button("place_bone", "E  뼈 올리기", ACTION_BOUNDS)
ASSEMBLE_BUTTON = Button("assemble", "E  병사 조합", ACTION_BOUNDS)
BONE_ART = "workbench_v1/bone_bundle.png"
RIB_ART = "workbench_v1/rib_cage.png"
SKULL_ART = "workbench_v1/helmeted_skull.png"
SHIELD_ART = "workbench_v1/round_shield.png"
SOLDIER_ART = "workbench_v1/skeleton_guard.png"
HELD_BONE = (WIDTH * .67, 178)
PAD_BONE_SIZE = 202
GUARD_FOOT = (WIDTH // 2, 448)
GUARD_SIZE = 353
SUMMON_SECONDS = .58


@dataclass(frozen=True)
class AssemblyPart:
    tray: Button
    slot: Button
    anchor: tuple[int, int]
    art: str
    fitted_size: int


PARTS = (
    AssemblyPart(Button("skull", "두개골", (472, 265, 691, 349)),
                 Button("head", "머리", (739, 711, 866, 818)), (803, 764), SKULL_ART, 74),
    AssemblyPart(Button("shield", "방패", (909, 265, 1128, 349)),
                 Button("arm", "팔", (843, 544, 970, 678)), (892, 615), SHIELD_ART, 132),
)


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
    dragging: int | None = None
    missed_slot: bool = False

    @property
    def assembly_ready(self):
        return len(self.fitted) == len(PARTS)

    def select_part(self, index):
        if self.dragging is None and index not in self.fitted:
            self.selected = index
            self.missed_slot = False

    def fit_selected(self):
        if self.dragging is not None or self.selected in self.fitted:
            return False
        self.fitted.add(self.selected)
        self.missed_slot = False
        if not self.assembly_ready:
            self.select_part(1 - self.selected)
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

    def drop_part(self, point):
        index = self.dragging
        self.dragging = None
        if index is None:
            return None
        self.selected = index
        if PARTS[index].slot.contains(point):
            return self.fit_selected()
        self.missed_slot = not PARTS[index].tray.contains(point)
        return False if self.missed_slot else None

    @classmethod
    def open(cls, player: Pos, target: Pos):
        offset = target[0] - player[0], target[1] - player[1]
        direction = next(direction for direction, delta in DIRECTIONS.items() if delta == offset)
        return cls(target, direction)

    def camera(self, player):
        return Camera(player, HEADINGS[self.direction], -.31)

    def can_confirm(self, game, now):
        return self.return_at is None and now >= self.ready_at and game.workbench_target() == self.target

    def can_fit(self, game, now):
        return (game.state.bench_bones.get(self.target, 0) == 2
                and not self.assembly_ready and self.can_confirm(game, now))

    def changed(self, state, now):
        if state.carrying == "soldier":
            self.assembled_at = now
            self.return_at = now + SUMMON_SECONDS + .50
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


def draw_prop(view, path, x, y, size, *, angle=0, opacity=1, flatness=1, stand=False):
    image = view.field_art.image(path)
    scale = size / max(image.w, image.h)
    width, height = image.w * scale, image.h * scale * flatness
    if opacity != 1:
        image.opacify(opacity)
    try:
        image.composite_draw(angle, "", x, y + height / 2 if stand else y, width, height)
    finally:
        if opacity != 1:
            image.opacify(1)


def skull_position(x, y, size):
    return x - size * .36, y + size * .024


def draw_bone_load(view, index, x, y, size, *, angle=0, opacity=1, skull_on_pad=False):
    if index == 0:
        draw_prop(view, RIB_ART, x + size * .06, y, size * .85,
                  angle=angle, opacity=opacity, flatness=.83)
        if skull_on_pad:
            draw_prop(view, SKULL_ART, *skull_position(x, y, size), size * .34,
                      angle=angle + .14, opacity=opacity)
    else:
        draw_prop(view, BONE_ART, x, y, size, angle=angle, opacity=opacity, flatness=.77)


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
    flash = max(0, 1 - abs(elapsed - .28) / .28)
    with alpha_blend():
        radial_layer(x, y, 190, 65, TEAL, round(36 * progress + 114 * flash))
        radial_layer(x, y + 96, 204, 228, TEAL, round(100 * flash))
        for radius, count in ((.35, 24), (.293, 20)):
            points = [screen_point(session, camera, radius * cos(i * tau / count),
                                   radius * sin(i * tau / count), WORKBENCH_TOP + .011)
                      for i in range(count)]
            for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                if radius > .30 or i % 2 == 0:
                    p.draw_line(*a, *b, *TEAL, round(95 * progress + 125 * flash))
        for index in range(8):
            angle = index * tau / 8 + elapsed * 2.4
            drift = (.26 + index % 3 * .027) * (1 - .26 * progress)
            lift = .043 + elapsed * (.28 + (index % 3) * .13)
            sx, sy = screen_point(session, camera, cos(angle) * drift, sin(angle) * drift, WORKBENCH_TOP + lift)
            p.draw_circle(sx, sy, 2 + index % 2, 192, 242, 179, round(195 * flash), filled=True)


def draw_pads(view, game, session, camera, now, stored, fitting):
    assembling = stored == 2
    elapsed = None if session.assembled_at is None else now - session.assembled_at
    center_x, center_y = screen_point(session, camera, 0, 0, WORKBENCH_TOP)
    bench_pads = pads(session, camera)
    for index, pad in enumerate(bench_pads):
        x, y = pad_center(pad)
        focus = stored == index and session.return_at is None
        color = draw_socket(pad, x, y, focus, assembling)
        side = index * 2 - 1
        if index < stored and elapsed is None:
            progress = 1
            if index == stored - 1 and session.placed_at is not None:
                progress = smooth((now - session.placed_at) / (WORK_SECONDS["deliver"] * .83))
            bx = HELD_BONE[0] + (x - HELD_BONE[0]) * progress
            by = HELD_BONE[1] + (y + 16 - HELD_BONE[1]) * progress + 38 * sin(pi * progress)
            with alpha_blend():
                radial_layer(x, y - 3, 96, 21, (18, 16, 12), round(140 * progress))
            draw_bone_load(view, index, bx, by, 178 + (PAD_BONE_SIZE - 178) * progress,
                           angle=.23 * (1 - progress) + .09 * progress * side, skull_on_pad=not fitting)
        elif elapsed is not None and elapsed < .29:
            drawn_together = smooth(elapsed / .29)
            bx = x + (center_x - x) * drawn_together
            by = y + 16 + 41 * sin(pi * drawn_together)
            draw_bone_load(view, index, bx, by, PAD_BONE_SIZE - 64 * drawn_together,
                           angle=side * (.09 + .30 * drawn_together), opacity=1 - drawn_together * .93)
        elif elapsed is None:
            view.centered(x, y, str(index + 1), 22, color)

    if elapsed is not None:
        progress = smooth((elapsed - .22) / (SUMMON_SECONDS - .22))
        draw_summon_light(session, camera, center_x, center_y, elapsed, progress)
        with alpha_blend():
            radial_layer(center_x + 10, center_y - 10, 119, 27, (12, 23, 20), round(162 * progress))
        draw_prop(view, SOLDIER_ART, *GUARD_FOOT, GUARD_SIZE, opacity=.42 + .58 * progress, stand=True)
        if progress < 1:
            for part in PARTS:
                draw_prop(view, part.art, *part.anchor, part.fitted_size, opacity=1 - progress)
    elif game.state.carrying == "bone":
        draw_bone_load(view, stored, *HELD_BONE, 178, angle=.23, skull_on_pad=True)
    if fitting:
        draw_assembly(view, session, now, pad_center(bench_pads[0]))


def draw_assembly(view, session, now, first_pad):
    draw_prop(view, SOLDIER_ART, *GUARD_FOOT, GUARD_SIZE, opacity=.42, stand=True)
    for index, part in enumerate(PARTS):
        fitted = index in session.fitted
        focused = not fitted and session.selected == index
        snapped = session.dragging == index and part.slot.contains(session.pointer)
        color = TEAL if fitted or snapped else GOLD if focused else MUTED
        left, bottom, right, top = part.slot.bounds
        with alpha_blend():
            p.draw_rectangle(left, bottom, right, top, *color, 52 if fitted or snapped else 20, filled=True)
        if fitted or snapped:
            draw_prop(view, part.art, *part.anchor, part.fitted_size)
        p.draw_rectangle(left, bottom, right, top, *color)
        p.draw_rectangle(left, bottom, right, bottom + 28, *PANEL, filled=True)
        p.draw_line(left, bottom, right, bottom, *color)
        view.centered((left + right) // 2, bottom + 14,
                      f"{part.slot.label} · 고정" if fitted else part.slot.label, 18, color)

        left, bottom, right, top = part.tray.bounds
        hovered = not fitted and session.pointer is not None and part.tray.contains(session.pointer)
        bevel(part.tray.bounds, (40, 49, 47) if hovered else PANEL, GOLD if focused or hovered else (126, 106, 78))
        if fitted:
            view.centered((left + right) // 2, (bottom + top) // 2, f"{part.tray.label} 고정", 18, TEAL)
        else:
            view.text(left + 88, (bottom + top) // 2, part.tray.label, 22, color)
            if session.dragging != index:
                x, y, size, angle = left + 45, (bottom + top) // 2, 62, 0
                if part.art == SKULL_ART and session.placed_at is not None:
                    progress = smooth((now - session.ready_at) / .22)
                    start_x, start_y = skull_position(first_pad[0], first_pad[1] + 16, PAD_BONE_SIZE)
                    x = start_x + (x - start_x) * progress
                    y = start_y + (y - start_y) * progress + 24 * sin(pi * progress)
                    size += (PAD_BONE_SIZE * .34 - size) * (1 - progress)
                    angle = .05 * (1 - progress)
                draw_prop(view, part.art, x, y, size, angle=angle)

    if session.dragging is not None:
        part = PARTS[session.dragging]
        if not part.slot.contains(session.pointer):
            draw_prop(view, part.art, *session.pointer, 82)


def draw_workbench_view(view, game, session):
    now = view.now()
    camera = session.camera(game.state.player)
    view.seal_backdrop.draw(camera, view, game, False, show_seals=False)
    draw_tabletop(session, camera)
    stored = 2 if session.assembled_at is not None else game.state.bench_bones.get(session.target, 0)
    fitting = stored == 2 and session.assembled_at is None and now >= session.ready_at
    draw_pads(view, game, session, camera, now, stored, fitting)

    bevel((36, HEIGHT - 116, 363, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "해골 병사 조합대", 26, INK)
    bevel((WIDTH - 220, HEIGHT - 111, WIDTH - 36, HEIGHT - 30), PANEL, (124, 105, 75))
    title = "조합 결과" if session.assembled_at is not None else "뼈 묶음"
    value = "병사 완성" if session.assembled_at is not None else f"{stored} / 2"
    if fitting:
        title, value = "부품 고정", f"{len(session.fitted)} / {len(PARTS)}"
    view.centered(WIDTH - 128, HEIGHT - 54, title, 18, MUTED)
    view.centered(WIDTH - 128, HEIGHT - 85, value, 26, TEAL if stored == 2 else GOLD)

    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if session.assembled_at is not None:
        hint = "해골 병사를 조합했어요. 초소까지 운반하세요."
    elif session.return_at is not None:
        hint = "첫 묶음을 올렸어요. 같은 조합대로 뼈를 한 묶음 더 가져오세요."
    elif fitting and session.assembly_ready:
        hint = "부품을 모두 고정했어요. E로 병사를 완성하세요."
    elif fitting and session.missed_slot:
        part = PARTS[session.selected]
        hint = f"{part.tray.label} 부품은 '{part.slot.label}' 자리에 끼워요."
    elif fitting:
        hint = "두개골은 머리, 방패는 팔 자리로 끌어다 놓으세요."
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
