"""가상 SDL 화면에서 타이틀·일시정지 설정과 창 닫기 저장을 확인한다."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pico2d.pico2d as p

from game import view
from game.blueprint_rooms import blueprint_rooms
from game.layout import HEIGHT
from game.levels import load_levels
from game.model import Game
from game.progress import Progress
from game.settings import SettingsMenu


def key(code):
    return SimpleNamespace(type=p.SDL_KEYDOWN, key=code)


def click(x, y):
    return SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN, button=p.SDL_BUTTON_LEFT, x=x, y=HEIGHT - 1 - y)


def main():
    levels = blueprint_rooms(load_levels())
    create_renderer = p.SDL_CreateRenderer
    # 가상 디스플레이에는 가속 렌더러가 없다. SDL의 소프트웨어 렌더러를 사용한다.
    def software_renderer(window, index, flags):
        return create_renderer(window, index, p.SDL_RENDERER_SOFTWARE)

    with TemporaryDirectory() as folder, patch.dict(os.environ, {
            "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy", "LOCALAPPDATA": folder}):
        path = Path(folder) / "progress.json"
        progress = Progress(path, levels)
        assert progress.suspend(Game(levels[0]), "up")
        events = [
            key(p.SDLK_F10), click(1100, 130), click(680, 600), click(870, 500), key(p.SDLK_ESCAPE),
            click(455, 225), key(p.SDLK_RIGHT), key(p.SDLK_ESCAPE), click(1095, 735),
            click(800, 340), click(800, 265), key(p.SDLK_ESCAPE), SimpleNamespace(type=p.SDL_QUIT),
        ]
        with patch.object(p, "get_events", side_effect=([event] for event in events)), \
                patch.object(p, "SDL_CreateRenderer", side_effect=software_renderer):
            view.run(levels, progress=progress)
        values = SettingsMenu().values
        assert (values.display, values.music, values.muted) == ("small", 90, True)
        snapshot = Progress(path, levels).suspended
        assert snapshot.state.moves == 1 and snapshot.facing == "right"
    print("가상 화면 검사 통과: 타이틀·일시정지 설정, 음량 복원, 창 닫기 후 이어하기")


if __name__ == "__main__":
    main()
