"""화면 설정 보관과 SDL 논리 좌표의 창 크기 조정."""
import json
from ctypes import byref, c_int
from dataclasses import asdict, dataclass

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.layout import HEIGHT, WIDTH
from game.progress import atomic_write, progress_path


WINDOW_WIDTHS = {"auto": WIDTH, "small": 960, "medium": 1280}
DISPLAY_MODES = (("auto", "창 · 자동 맞춤"), ("small", "960 × 576"),
                 ("medium", "1280 × 768"), ("fullscreen", "전체 화면"))


@dataclass
class Settings:
    display: str = "auto"
    music: int = 100
    effects: int = 100
    muted: bool = False

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        mode = data.get("display")
        values = cls(mode if isinstance(mode, str) and mode in dict(DISPLAY_MODES) else "auto")
        for field in ("music", "effects"):
            value = data.get(field)
            if type(value) is int and 0 <= value <= 100:
                setattr(values, field, value)
        values.muted = data.get("muted") is True
        return values

    def apply_audio(self, music, play_audio, story_audio):
        music.percent = 0 if self.muted else self.music
        for bank in (play_audio.world, play_audio.ui, play_audio.ambience, story_audio.backend):
            bank.set_percent(0 if self.muted else self.effects)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(asdict(self)).encode("utf-8"))


def apply_display(mode):
    # SDL 논리 크기는 그림과 실제 마우스 이벤트에 같은 레터박스 변환을 적용한다.
    if p.SDL_RenderSetLogicalSize(p.renderer, WIDTH, HEIGHT) < 0:
        raise RuntimeError("게임 화면 배율을 설정할 수 없습니다.")
    display = p.SDL_GetWindowDisplayIndex(p.window)
    flags = p.SDL_WINDOW_FULLSCREEN_DESKTOP if mode == "fullscreen" else 0
    if p.SDL_SetWindowFullscreen(p.window, flags) < 0:
        raise RuntimeError("화면 모드를 바꿀 수 없습니다.")
    if flags:
        return
    bounds = p.SDL_Rect()
    if p.SDL_GetDisplayUsableBounds(display, byref(bounds)) < 0:
        if p.SDL_GetDisplayBounds(display, byref(bounds)) < 0:
            raise RuntimeError("모니터의 사용 가능 영역을 읽을 수 없습니다.")
    top, left, bottom, right = (c_int() for _ in range(4))
    if p.SDL_GetWindowBordersSize(p.window, byref(top), byref(left), byref(bottom), byref(right)) < 0:
        top.value, left.value, bottom.value, right.value = 32, 8, 8, 8
    unit = max(1, min(WINDOW_WIDTHS[mode] // 5, (bounds.w - left.value - right.value) // 5,
                      (bounds.h - top.value - bottom.value) // 3))
    width, height = unit * 5, unit * 3
    p.SDL_SetWindowSize(p.window, width, height)
    p.SDL_SetWindowPosition(p.window, bounds.x + left.value + (bounds.w - left.value - right.value - width) // 2,
                            bounds.y + top.value + (bounds.h - top.value - bottom.value - height) // 2)


class SettingsMenu:
    def __init__(self):
        self.path = progress_path().with_name("settings.json")
        self.values = Settings.load(self.path)
        self.selected = 0
        self.notice = ""

    @property
    def buttons(self):
        buttons = []
        for index, (mode, label) in enumerate(DISPLAY_MODES):
            x = 378 + index * 214
            buttons.append(Button(mode, label, (x, 568, x + 200, 632)))
        for field, y in (("music", 475), ("effects", 395)):
            buttons.append(Button(field + "_less", "−", (840, y, 906, y + 54)))
            buttons.append(Button(field + "_more", "+", (1090, y, 1156, y + 54)))
        buttons.append(Button("mute", "전체 음소거  " + ("켜짐" if self.values.muted else "꺼짐"),
                              (660, 314, 940, 366)))
        buttons.append(Button("back", "돌아가기", (650, 236, 950, 298)))
        return buttons

    def handle(self, event):
        buttons = self.buttons
        if event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN):
            for index, button in enumerate(buttons):
                if button.contains((event.x, HEIGHT - 1 - event.y)):
                    self.selected = index
                    break
            else:
                return
            if event.type != p.SDL_MOUSEBUTTONDOWN or event.button != p.SDL_BUTTON_LEFT:
                return
        elif event.type == p.SDL_KEYDOWN:
            if event.key == p.SDLK_ESCAPE:
                return "back"
            if event.key in (p.SDLK_TAB, p.SDLK_LEFT, p.SDLK_RIGHT, p.SDLK_UP, p.SDLK_DOWN):
                step = -1 if event.key in (p.SDLK_LEFT, p.SDLK_UP) else 1
                self.selected = (self.selected + step) % len(buttons)
                return
            if event.key not in (p.SDLK_RETURN, p.SDLK_SPACE):
                return
        else:
            return
        action = buttons[self.selected].action
        if action == "back":
            return action
        try:
            if action in dict(DISPLAY_MODES):
                apply_display(action)
                self.values.display = action
            elif action == "mute":
                self.values.muted = not self.values.muted
            else:
                field, change = action.split("_")
                value = getattr(self.values, field) + (10 if change == "more" else -10)
                setattr(self.values, field, max(0, min(100, value)))
            self.values.save(self.path)
            self.notice = ""
        except RuntimeError as error:
            self.notice = str(error)
        except OSError:
            self.notice = "설정을 파일에 저장할 수 없습니다."
        if action not in dict(DISPLAY_MODES):
            return "audio"

    def draw(self, view):
        p.clear_canvas()
        bevel((318, 170, 1282, 790), (23, 36, 40), (104, 139, 127))
        view.centered(800, 720, "설정", 48, (231, 190, 108))
        view.text(378, 660, "화면 크기", 22, (239, 237, 219))
        for label, percent, y in (("배경음", self.values.music, 502), ("효과음", self.values.effects, 422)):
            view.text(378, y, label, 24, (239, 237, 219))
            view.centered(998, y, f"{percent}%", 24, (239, 237, 219))
        for index, button in enumerate(self.buttons):
            active = button.action == self.values.display
            bevel(button.bounds, (48, 92, 80) if active else (31, 46, 48),
                  (231, 190, 108) if index == self.selected else (104, 139, 127))
            x, y, right, top = button.bounds
            view.centered((x + right) / 2, (y + top) / 2, button.label, 22, (239, 237, 219))
        if self.notice:
            view.centered(800, 202, self.notice, 18, (231, 190, 108))
