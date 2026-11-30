"""수신 표시의 실제 입력, 일시정지, 되돌리기와 세 방의 렌더링을 검사한다."""

import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['SDL_RENDER_DRIVER'] = 'software'

from copy import deepcopy
from ctypes import byref, c_int
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pico2d.pico2d as p

from game import topdown, view
from game.levels import load_levels
from game.mechanics import trace_magic
from game.model import Game
from tests.smoke_gate_animation import save_frame
from tests.smoke_play_menu import key
from tests.solutions import SOLUTIONS

FOLDER = Path('docs/screenshots/receiver-feedback')


def input_checks(level):
    level = replace(level, id='receiver_probe', start=(3, 2), exit=(6, 6), action_limit=None,
                    sources={(1, 3): 'right'}, mirrors=frozenset({(3, 3)}), receivers=frozenset({(3, 5)}),
                    width=8, height=8, walls=frozenset(), rubble=frozenset(), traps=frozenset(), posts=frozenset(), benches=frozenset(),
                    levers=frozenset(), gates={}, chutes={}, plates=frozenset(), initial_items={},
                    device_labels={(3, 5): 'M1'})
    # 연속 입력 뒤에도 광선이 수신기까지 돌아온 프레임에서만 파동을 시작한다.
    steps = [
        # 시각, 입력, 논리 수신, 표시 수신, 수신 파동 진행률
        (0, None, False, False, 1), (1, p.SDLK_e, True, False, 1), (1.2, None, True, False, 1),
        (1.2, p.SDLK_ESCAPE, True, False, 1),
        (11.2, None, True, False, 1),
        (11.2, p.SDLK_ESCAPE, True, False, 1),
        (11.31, None, True, True, 0), (12.02, None, True, True, 1),
        (12.1, p.SDLK_e, False, True, 1), (12.13, (p.SDLK_e,) * 3, True, True, 1),
        (12.2, p.SDLK_z, True, False, 1), (12.3, p.SDLK_BACKSPACE, False, False, 1),
        (12.4, p.SDLK_e, True, False, 1),
        (12.8, None, True, True, 0), (12.8, p.SDLK_r, True, True, 0), (13.7, None, False, False, 1),
        (13.8, p.SDLK_e, True, False, 1), (13.9, p.SDLK_1, False, False, 1),
    ]
    frame, now = -1, 0
    receiver_sprites, current = [], []
    draw = view.View.draw
    draw_sprite = topdown.TopDownArt.draw
    draw_beams = topdown.draw_beams

    def events():
        nonlocal frame, now
        frame += 1
        now, code, *_ = steps[frame]
        receiver_sprites.clear()
        return [] if code is None else [key(value) for value in (code if isinstance(code, tuple) else (code,))]

    def checked_draw(display, game, *args):
        state = deepcopy(game.state)
        current[:] = [display, game]
        draw(display, game, *args)
        assert game.state == state, '수신 연출이 게임 상태를 변경했습니다.'

    def checked_sprite(art, sprite, *args, **kwargs):
        name = sprite.removeprefix("depth_")
        if name in ("receiver", "receiver_powered"):
            receiver_sprites.append(name)
        draw_sprite(art, sprite, *args, **kwargs)

    def checked_beams(*args):
        before, after = c_int(), c_int()
        p.SDL_GetRenderDrawBlendMode(p.renderer, byref(before))
        draw_beams(*args)
        p.SDL_GetRenderDrawBlendMode(p.renderer, byref(after))
        assert before.value == after.value, '광선 합성 방식이 다른 그림에 남았습니다.'

    def check_frame():
        if frame < 0:
            return  # open_canvas도 첫 게임 프레임 전에 update_canvas를 호출한다.
        display, game = current
        _, _, powered, visible_power, expected_progress = steps[frame]
        assert bool(trace_magic(game.level, game.state)[1]) == powered
        sprite = "receiver_powered" if visible_power else "receiver"
        assert receiver_sprites == [sprite], (frame, receiver_sprites)
        progress = display.receiver_feedback.progress(game, (3, 5), display.now())
        assert abs(progress - expected_progress) < 1e-8, (frame, progress)
        if not powered or expected_progress == 1:
            assert not display.receiver_feedback.bursts, (frame, display.receiver_feedback.bursts)
        if frame == 2:
            assert display.pick_cell(game, *display.play_projection(game).screen((3, 5))) == (3, 5)

    with (patch.object(p, 'get_events', events), patch.object(p, 'update_canvas', check_frame),
          patch.object(view, 'perf_counter', side_effect=lambda: now),
          patch.object(view.PlayMenu, 'offer', return_value=None),
          patch.dict(topdown.STAGE_THEMES, {level.id: 5}),
          patch.object(view.View, 'draw', checked_draw), patch.object(topdown.TopDownArt, 'draw', checked_sprite),
          patch.object(topdown, 'draw_beams', checked_beams)):
        view.run([level], show_title=False, smoke_frames=len(steps), developer_mode=True)


def capture_rooms(levels):
    p.open_canvas(view.WIDTH, view.HEIGHT)
    display = None
    try:
        display = view.View()
        for index in (4, 5, 7):
            game = Game(levels[index])
            display.reset_player()
            # 재생 전후 화면과 수신 파동을 같은 실제 풀이 위치에서 비교한다.
            for action in SOLUTIONS[game.level.id]:
                previous = game.state
                powered = trace_magic(game.level, previous)[1]
                assert game.act(action)
                if trace_magic(game.level, game.state)[1] - powered:
                    break
            assert game.undo()
            with patch.object(view, 'perf_counter', return_value=10):
                display.draw(game, index, len(levels))
            if index == 4:
                save_frame(FOLDER / 'waiting.png')
            previous = game.state
            assert game.act(action)
            with patch.object(view, 'perf_counter', return_value=10):
                display.animate_devices(game, previous)
            for name, now in [('arrival', 10.31), ('powered', 11.1)]:
                with patch.object(view, 'perf_counter', return_value=now):
                    display.draw(game, index, len(levels))
                for receiver in game.level.receivers:
                    assert display.pick_cell(game, *display.play_projection(game).screen(receiver)) == receiver
                save_frame(FOLDER / f'stage-{index + 1:02}-{name}.png')
    finally:
        if display:
            display.close()
        p.close_canvas()


if __name__ == '__main__':
    levels = load_levels()
    input_checks(levels[4])
    capture_rooms(levels)
    print('Receiver feedback OK: input, stable power, cutoff and reconnection, pause/resume, mirror undo, '
          'restart, room change, blend restoration and rooms 5/6/8 clicks.')
