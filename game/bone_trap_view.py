"""왕실 납골당의 가시 함정을 1인칭에서 멈춘다."""

from dataclasses import dataclass

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.inspection_view import GOLD, INK, PANEL, RETURN_BUTTON, TEAL, draw_button
from game.layout import HEIGHT, WIDTH
from game.levels import Pos
from game.play_effects import alpha_blend
from game.scenery import texture_tint
from game.topdown_terrain import radial_layer
from game.worker_animation import smooth


ART = "topdown_v1/sprites"
LEVER = Button("safety_lever", "", (1160, 295, 1400, 459))
BONES = Button("bones", "", (705, 397, 895, 517))
CYCLE = 2.65
SAFE_BEGIN, SAFE_END = 1.14, 2.41
SPIKE_TRAVEL_SECONDS = .15


@dataclass
class BoneTrapView:
    target: Pos
    started_at: float
    pointer: tuple[int, int] | None = None
    disabled: bool = False
    rejected_until: float = 0

    def spike_height(self, now):
        if self.disabled:
            return 0
        phase = (now - self.started_at) % CYCLE
        return smooth(max((SAFE_BEGIN - phase) / SPIKE_TRAVEL_SECONDS,
                          (phase - SAFE_END) / SPIKE_TRAVEL_SECONDS))

    def lock(self, now):
        if self.disabled or self.spike_height(now) > 0:
            self.rejected_until = now + .65
            return False
        self.disabled = True
        return True


def draw_bone_trap_view(view, session):
    now = view.now()
    height = session.spike_height(now)
    backdrop = view.field_art.image("workbench_v1/assembly_backdrops/stage_02.jpg")
    backdrop.draw(WIDTH / 2, HEIGHT / 2, WIDTH, HEIGHT)
    with alpha_blend():
        radial_layer(800, 280, 465, 110, (12, 10, 17), 220)
        radial_layer(1275, 329, 134, 50, (12, 10, 17), 190)
    plate = view.field_art.image(f"{ART}/td_trap_installed.png")
    plate.draw(800, 558, 800, 800)
    if height:
        spikes = view.field_art.image(f"{ART}/td_trap_active.png")
        p.SDL_SetTextureAlphaMod(spikes.texture, round(255 * height))
        try:
            spikes.draw(800, 558, 800, 800)
        finally:
            p.SDL_SetTextureAlphaMod(spikes.texture, 255)

    lever = view.field_art.image(f"{ART}/td_lever_{'on' if session.disabled else 'off'}.png")
    hover = session.pointer is not None and LEVER.contains(session.pointer)
    tint = (255, 186, 146) if now < session.rejected_until else None
    with texture_tint(lever.texture, tint):
        lever.draw(1275, 425, 265, 265)
    with alpha_blend():
        light = TEAL if height == 0 else (243, 123, 65)
        radial_layer(1275, 358, 65, 33, light, 142 if hover else 95)
    if session.disabled:
        bones = view.field_art.image("workbench_v1/bone_bundle.png")
        with alpha_blend():
            radial_layer(800, 417, 122, 36, (8, 6, 12), 198)
        bones.draw(800, 457, 196, 196 * bones.h / bones.w)

    bevel((36, HEIGHT - 116, 353, HEIGHT - 30), PANEL, (124, 105, 75))
    view.text(56, HEIGHT - 53, "1인칭 작업", 18, GOLD)
    view.text(56, HEIGHT - 90, "가시 함정", 26, INK)
    if session.disabled:
        hint = "가시를 고정했어요. 뼈를 클릭하거나 E를 눌러 집으세요."
    elif now < session.rejected_until:
        hint = "가시가 올라와 있어요. 바닥까지 내려갈 때 다시 누르세요."
    else:
        hint = "가시가 바닥까지 내려갔을 때 오른쪽 레버를 클릭하세요."
    p.draw_rectangle(36, 28, WIDTH - 37, 119, *PANEL, filled=True)
    view.text(58, 74, hint, 22, INK)
    draw_button(view, RETURN_BUTTON, session.pointer)
