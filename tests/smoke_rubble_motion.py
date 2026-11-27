"""실제 밀기 입력의 보간·상판 진입·빠른 재입력·정지·되돌리기를 SDL로 검사한다."""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['SDL_RENDER_DRIVER'] = 'software'
import argparse
from copy import deepcopy
from ctypes import create_string_buffer
from math import dist
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import pico2d.pico2d as p
from game.levels import load_levels
from game.model import Game
from game.view import View, WIDTH, HEIGHT, PLATE_SECONDS, RUBBLE_PUSH_SECONDS, WALK_SECONDS
from game.worker_animation import RUBBLE_BRACE
from tests.smoke_gate_animation import save_frame


def pixels(x, y, width, height):
    capture = p.SDL_Rect(x, HEIGHT - y - height, width, height)
    buffer = create_string_buffer(width * height * 4)
    assert p.SDL_RenderReadPixels(p.renderer, capture, p.SDL_PIXELFORMAT_RGBA32, buffer, width * 4) == 0
    return buffer.raw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--capture', type=Path)
    args = parser.parse_args()
    game = Game(load_levels()[3])
    game.state.player = (2, 2)
    source, target = (2, 3), (2, 4)
    gate = next(pos for pos, control in game.level.gates.items() if control == target)
    p.open_canvas(WIDTH, HEIGHT, sync=True)
    view = None
    try:
        view = View()

        def frame(now):
            state = deepcopy(game.state)
            with patch('game.view.perf_counter', return_value=now):
                view.draw(game, 3, 8)
                position, _ = view.rubble_pose(game, next(iter(game.state.rubble)), view.now())
            assert game.state == state
            return position

        def move(now, action):
            with patch('game.view.perf_counter', return_value=now):
                assert view.apply_board_action(game, action), game.message

        initial = frame(0)
        move(1, 'down')
        assert view.move_seconds == RUBBLE_PUSH_SECONDS > WALK_SECONDS
        assert frame(1) == initial, '밀기 시작 순간 잔해가 튀었습니다.'
        assert frame(1.03) == initial, '힘을 싣기 전에 잔해가 미끄러졌습니다.'
        assert view.player_position(game.state.player, 1.03) == (2, 2)
        assert view.audio.pending['push'].time == 1 + RUBBLE_PUSH_SECONDS * RUBBLE_BRACE
        with patch('game.view.perf_counter', return_value=1 + RUBBLE_PUSH_SECONDS / 2):
            position, height = view.rubble_pose(game, target, view.now())
            assert 3.25 < position[1] < 3.5 and height == 0
            player = view.player_position(game.state.player, view.now())
            assert abs(position[1] - player[1] - 1) < 1e-8, '캐릭터와 잔해 속도가 다릅니다.'
        contact = view.plate_delays[target][0]
        end = contact + PLATE_SECONDS
        frame(1.1)
        assert view.plate_depths[target] == 0, '잔해 도착 전에 발판이 눌렸습니다.'
        assert game.gate_status(gate) == 'open' and view.gate_motions[gate][1] == 0
        caught = frame(1 + RUBBLE_PUSH_SECONDS * .56)
        assert frame(1 + RUBBLE_PUSH_SECONDS * .62) == caught, '잔해가 바닥에 걸리는 구간이 없습니다.'
        assert frame(1 + RUBBLE_PUSH_SECONDS * .78)[1] > caught[1], '걸린 뒤 잔해가 다시 움직이지 않았습니다.'
        frame(contact + .04)
        assert view.rubble_pose(game, target, contact + .04)[1] > 0
        assert 0 < view.plate_depths[target] < 1
        assert view.gate_motions[gate][1] == 1, '발판이 눌린 뒤 격자가 올라가야 합니다.'
        frame(end + .001)
        assert view.plate_depths[target] == 1
        assert frame(2) == target

        # 밀기 중 SDL 뷰포트와 HUD가 고정된다.
        assert game.undo()
        view.reset_player()
        view.reset_plates()
        frame(2)
        hud_area = (32, HEIGHT - 70, 650, 52)
        stable_hud = pixels(*hud_area)
        move(2.1, 'down')
        board_x, board_y = map(round, view.projection(game.level).screen(source))
        with patch.object(p, 'SDL_RenderSetViewport') as viewport:
            for time in (2.125, 2.18, 2.24):
                frame(time)
                assert pixels(*hud_area) == stable_hud
            viewport.assert_not_called()
        assert view.pick_cell(game, board_x, board_y) is not None

        # 다시 시작해 일정 간격의 실제 렌더 프레임을 남긴다.
        assert game.undo()
        view.reset_player()
        view.reset_plates()
        frame(3)
        move(4, 'down')
        for i in range(round((RUBBLE_PUSH_SECONDS + PLATE_SECONDS) * 60) + 1):
            frame(4 + i / 60)
            if args.capture:
                save_frame(args.capture / f'frame-{i:02d}.png')

        # 연타가 들어와도 한 번만 저장하고 밀기 한 칸이 끝난 뒤 이어 간다.
        game = Game(replace(game.level, id='push_fixture', walls=frozenset(), plates=frozenset(), gates={},
                            benches=frozenset(), rubble=frozenset({(2, 3)})))
        game.state.player = (2, 2)
        view.reset_player()
        frame(5)
        move(6, 'down')
        for time in (6.03, 6.06):
            with patch('game.view.perf_counter', return_value=time):
                assert not view.apply_board_action(game, 'down')
                assert not view.flush_rubble_push(game)
                assert game.state.rubble == {(2, 4)}
        paused_at = 6 + RUBBLE_PUSH_SECONDS * .38
        frozen = frame(paused_at)
        with patch('game.view.perf_counter', return_value=paused_at):
            view.pause()
        assert dist(frame(paused_at + 10), frozen) < 1e-8
        with patch('game.view.perf_counter', return_value=paused_at + 10):
            view.resume()
        assert dist(frame(paused_at + 10), frozen) < 1e-8
        with patch('game.view.perf_counter', return_value=16 + RUBBLE_PUSH_SECONDS + .001):
            assert view.flush_rubble_push(game)
            assert not view.flush_rubble_push(game) and view.queued_rubble_push is None
            assert view.rubble_brace == 0 and game.state.rubble == {(2, 5)}
        assert game.undo()
        view.reset_player()
        assert not view.rubble_motions and not view.plate_delays
        assert frame(17) == (2, 4)
        game.restart()
        view.reset_player()
        assert frame(18) == (2, 3)
        print('Rubble motion OK: smooth push, plate contact, fixed viewport and HUD, '
              'picking, rapid input, pause, undo, restart; no model mutation.')
    finally:
        if view:
            view.close()
        p.close_canvas()


if __name__ == '__main__':
    main()
