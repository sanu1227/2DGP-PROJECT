"""수리공 시점의 조합대와 두 개의 뼈 받침."""

from dataclasses import dataclass
from math import sin, pi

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


@dataclass
class WorkbenchView:
    target: Pos
    direction: str
    pointer: tuple[int, int] | None = None
    placed_at: float | None = None
    ready_at: float = 0
    return_at: float | None = None
    assembled_at: float | None = None

    @classmethod
    def open(cls, player: Pos, target: Pos):
        offset = target[0] - player[0], target[1] - player[1]
        direction = next(direction for direction, delta in DIRECTIONS.items() if delta == offset)
        return cls(target, direction)

    def camera(self, player):
        return Camera(player, HEADINGS[self.direction], -.31)

    def can_confirm(self, game, now):
        return self.return_at is None and now >= self.ready_at and game.workbench_target() == self.target

    def changed(self, state, now):
        if state.carrying == "soldier":
            self.assembled_at = now
            self.return_at = now + WORK_SECONDS["assemble"] + .15
        else:
            self.placed_at = now
            self.ready_at = now + WORK_SECONDS["deliver"]
            if state.bench_bones[self.target] == 1:
                self.return_at = self.ready_at + .12

    def clicked_action(self, game, point):
        stored = game.state.bench_bones.get(self.target, 0)
        if stored == 2:
            return ASSEMBLE_BUTTON.contains(point)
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


def draw_pads(view, game, session, camera, now, stored):
    art = view.topdown_art
    assembling = stored == 2
    elapsed = None if session.assembled_at is None else now - session.assembled_at
    center_x, center_y = screen_point(session, camera, 0, 0, WORKBENCH_TOP)
    for index, pad in enumerate(pads(session, camera)):
        x = sum(point[0] for point in pad) / len(pad)
        y = sum(point[1] for point in pad) / len(pad)
        focus = stored == index and session.return_at is None
        color = TEAL if assembling else GOLD if focus else (160, 130, 93)
        polygon(pad, (49, 45, 39) if focus else (63, 52, 44))
        for a, b in zip(pad, pad[1:] + pad[:1]):
            p.draw_line(*a, *b, *color)
        if index < stored and elapsed is None:
            progress = 1
            if index == stored - 1 and session.placed_at is not None:
                progress = smooth((now - session.placed_at) / (WORK_SECONDS["deliver"] * .83))
            bx = WIDTH * .66 + (x - WIDTH * .66) * progress
            by = 166 + (y - 149) * progress + 32 * sin(pi * progress)
            art.draw("depth_bone", bx, by, 148 + 25 * progress, height_scale=.74,
                     angle=.23 * (1 - progress), tint=(242, 225, 192))
        elif elapsed is not None and elapsed < .20:
            drawn_together = smooth(elapsed / .20)
            bx = x + (center_x - x) * drawn_together
            by = y + 17 + 24 * sin(pi * drawn_together)
            art.draw("depth_bone", bx, by, 173 - 52 * drawn_together, height_scale=.74,
                     angle=(index * 2 - 1) * .25 * drawn_together, opacity=1 - drawn_together * .80)
        elif elapsed is None:
            view.centered(x, y, str(index + 1), 22, color)

    if elapsed is not None:
        progress = smooth((elapsed - .16) / (WORK_SECONDS["assemble"] - .16))
        flash = max(0, 1 - abs(elapsed - .22) / .22)
        with alpha_blend():
            radial_layer(center_x, center_y + 65, 228, 230, TEAL, round(38 * progress + 142 * flash))
        if progress:
            art.draw("depth_soldier_deployed", center_x, center_y + 45 + 95 * progress, 245,
                     height_scale=.65 + .35 * progress, opacity=progress)
    elif game.state.carrying == "bone":
        art.draw("depth_bone", WIDTH * .66, 166, 148, height_scale=.74, tint=(242, 225, 192))


def draw_workbench_view(view, game, session):
    now = view.now()
    camera = session.camera(game.state.player)
    view.seal_backdrop.draw(camera, view, game, False, show_seals=False)
    stored = 2 if session.assembled_at is not None else game.state.bench_bones.get(session.target, 0)
    draw_pads(view, game, session, camera, now, stored)

    bevel((36, HEIGHT - 116, 363, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "해골 병사 조합대", 26, INK)
    bevel((WIDTH - 220, HEIGHT - 111, WIDTH - 36, HEIGHT - 30), PANEL, (124, 105, 75))
    title = "조합 결과" if session.assembled_at is not None else "뼈 묶음"
    value = "병사 완성" if session.assembled_at is not None else f"{stored} / 2"
    view.centered(WIDTH - 128, HEIGHT - 54, title, 18, MUTED)
    view.centered(WIDTH - 128, HEIGHT - 85, value, 26, TEAL if stored == 2 else GOLD)

    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    if session.assembled_at is not None:
        hint = "해골 병사를 조합했어요. 초소까지 운반하세요."
    elif session.return_at is not None:
        hint = "첫 묶음을 올렸어요. 같은 조합대로 뼈를 한 묶음 더 가져오세요."
    elif stored == 2:
        hint = "두 묶음이 준비됐어요. E로 해골 병사를 조합하세요."
    else:
        hint = "E를 누르거나 빛나는 받침을 클릭해 뼈 묶음을 올리세요."
    view.text(56, 91, "조합 작업    ·    Esc  탑다운으로 돌아가기", 18, MUTED)
    view.text(56, 53, hint, 22, TEAL if stored == 2 else INK)
    draw_button(view, ASSEMBLE_BUTTON if stored == 2 else PLACE_BUTTON, session.pointer,
                active=session.can_confirm(game, now))
    draw_button(view, RETURN_BUTTON, session.pointer)
