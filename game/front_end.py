"""그림 타이틀과 야근 코미디 화면을 관리한다."""

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import pico2d.pico2d as p

from game.layout import WIDTH, HEIGHT
from game.story import ENDING, ENDING_DURATIONS, MIDPOINT, MIDPOINT_DURATIONS, ComicPlayback
from game.comic import COMIC_PAGES, draw_comic_page
from game.comic_effects import PANEL_BEATS
from game.comic_motion import MOTION_IMAGES
from game.story_audio import StoryAudio
from game.title_motion import TITLE_IMAGES, draw_title
from game.logo_mode import LOGO_IMAGES, LogoPlayback, draw_logos, fade_to_black, smooth, FADE_SECONDS


INK = (250, 239, 209)
MUTED = (188, 200, 191)
GOLD = (239, 193, 103)
TEAL = (126, 224, 201)
ART_ROOT = Path(__file__).resolve().parents[1] / "assets" / "menu_v2"
STORY_ROOT = ART_ROOT.parent / "story_overtime_v1"
STORY_IMAGES = {"overtime_01": STORY_ROOT / "act_01.png",
                "overtime_02": STORY_ROOT / "act_02.png", **MOTION_IMAGES, **TITLE_IMAGES, **LOGO_IMAGES}
for scene, pages in (("midpoint", MIDPOINT), ("ending", ENDING)):
    for page in pages:
        beat = PANEL_BEATS[page.atlas]
        for frame in (page.atlas, beat.before, beat.after):
            if frame is not None:
                STORY_IMAGES[frame] = ART_ROOT.parent / f"{scene}_v1" / f"{frame}.jpg"


def panel(bounds, color, filled=True):
    p.draw_rectangle(*bounds, *color, filled=filled)


def bevel(bounds, fill, edge):
    """모서리를 깎은 게임 버튼. 그리는 영역과 클릭 영역을 공유한다."""
    left, bottom, right, top = bounds
    cut = 10
    for y in range(bottom, top + 1):
        inset = max(0, cut - min(y - bottom, top - y))
        p.draw_line(left + inset, y, right - inset, y, *fill)
    points = ((left + cut, bottom), (right - cut, bottom), (right, bottom + cut),
              (right, top - cut), (right - cut, top), (left + cut, top),
              (left, top - cut), (left, bottom + cut))
    for start, end in zip(points, points[1:] + points[:1]):
        p.draw_line(*start, *end, *edge)


@dataclass(frozen=True)
class Button:
    action: str
    label: str
    bounds: tuple[int, int, int, int]

    def contains(self, point):
        x, y = point
        left, bottom, right, top = self.bounds
        return (left <= x <= right and bottom <= y <= top
                and min(x - left, right - x) + min(y - bottom, top - y) >= 10)


class FrontEnd:
    def __init__(self, show_title=True, audio=None):
        self.screen = "logo" if show_title else "playing"
        self.logos = LogoPlayback()
        self.logo_clock = None
        self.selected = 0
        self.comic = ComicPlayback()
        self.ending = ComicPlayback(durations=ENDING_DURATIONS)
        self.comics = {
            "story": self.comic,
            "midpoint": ComicPlayback(durations=MIDPOINT_DURATIONS),
            "ending": self.ending,
        }
        self.ending_return = "title"
        self.story_clock = None
        self.images = {}
        self.audio = audio if audio is not None else StoryAudio()
        self.title_elapsed = 0.0
        self.title_clock = None
        self.title_fade_in = False
        self.progress = None
        self.levels = ()

    def close(self):
        self.audio.close()
        self.images.clear()

    @property
    def story_page(self):
        return self.active_comic.index

    @property
    def active_comic(self):
        return self.comics.get(self.screen, self.comic)

    @property
    def ending_return_label(self):
        return "방 선택으로" if self.ending_return == "rooms" else "타이틀로"

    def update(self, now):
        if self.screen == "logo":
            if self.logo_clock is not None:
                self.logos.update(now - self.logo_clock)
            self.logo_clock = now
            if self.logos.finished:
                self.finish_logos(now)
        comic_screen = self.screen in self.comics
        if comic_screen and self.story_clock is not None:
            comic = self.active_comic
            comic.update(now - self.story_clock)
            self.audio.update(comic.index, comic.elapsed, comic.paused, scene=self.screen)
        elif not comic_screen:
            self.audio.stop()
        self.story_clock = now if comic_screen else None
        if self.screen == "title" and self.title_clock is not None:
            self.title_elapsed += max(0, now - self.title_clock)
        self.title_clock = now if self.screen == "title" else None

    def finish_logos(self, now):
        self.screen = "title"
        self.logo_clock = None
        self.selected = 0
        self.title_elapsed = 0.0
        self.title_clock = now
        self.title_fade_in = True

    def image(self, name):
        if name not in self.images:
            path = STORY_IMAGES[name] if name in STORY_IMAGES else ART_ROOT / f"{name}.png"
            self.images[name] = p.load_image(str(path))
            p.SDL_SetTextureScaleMode(self.images[name].texture, p.SDL_ScaleModeLinear)
        return self.images[name]

    @property
    def buttons(self):
        if self.screen == "title":
            start = Button("story", "게임 시작", (600, 188, 1000, 266))
            quit_button = Button("quit", "게임 종료", (650, 100, 950, 162))
            settings = Button("settings", "설정", (1010, 100, 1190, 162))
            if not self.cleared_rooms and not (self.progress and self.progress.suspended):
                return start, quit_button, settings
            options = [start]
            if self.progress.checkpoint is not None:
                options.insert(0, Button("continue", "이어하기", (330, 196, 580, 258)))
            if self.cleared_rooms:
                options.append(Button("rooms", "방 선택", (1020, 196, 1270, 258)))
            return (*options, quit_button, settings)
        if self.screen == "rooms":
            return tuple(
                Button(f"room:{index}", f"{index + 1:02d}   {level.title}",
                       (400, 760 - row * 65, 1200, 816 - row * 65))
                for row, (index, level) in enumerate(self.cleared_rooms)
            ) + (Button("title", "타이틀로", (650, 106, 950, 162)),)
        if self.screen in self.comics:
            comic = self.active_comic
            next_label, back_label = {
                "story": ("조작 연습", "타이틀로"),
                "midpoint": ("5번 방으로", "건너뛰기"),
                "ending": (self.ending_return_label, self.ending_return_label),
            }[self.screen]
            bottom = COMIC_PAGES[self.screen][1][-1][1] - 64
            buttons = [
                Button("story_next", next_label if comic.index == len(comic.durations) - 1 else "다음 컷",
                       (1260, bottom, 1520, bottom + 48)),
                Button("story_back", back_label if comic.index == 0 else "이전 컷",
                       (80, bottom, 340, bottom + 48)),
            ]
            if self.screen == "story":
                buttons.append(Button("practice", "만화 건너뛰고 연습하기", (1220, 876, 1540, 924)))
            buttons.append(Button("story_play", "다시 보기" if comic.finished else
                                  "자동재생" if comic.paused else "일시정지", (680, bottom + 4, 920, bottom + 46)))
            return tuple(buttons)
        return ()

    @property
    def cleared_rooms(self):
        if self.progress is None:
            return ()
        return tuple((index, level) for index, level in enumerate(self.levels)
                     if level.id in self.progress.completed)

    def activate(self, action):
        if action == "logo_next":
            self.logos.advance()
            if self.logos.finished:
                self.finish_logos(perf_counter())
            else:
                self.logo_clock = perf_counter()
            return action
        if action == "settings":
            return action
        self.selected = 0
        comic = self.active_comic
        comic_return = self.ending_return if self.screen == "ending" else "title"
        toggling_pause = action == "story_play" and not comic.finished
        if action == "title":
            self.screen = "title"
            self.comic.reset()
            self.title_elapsed = 0.0
        elif action in self.comics:
            self.screen = action
            self.active_comic.reset()
        elif action == "rooms":
            self.screen = "rooms"
        elif action in ("practice", "continue") or action.startswith("room:"):
            self.screen = "playing"
        elif action == "midpoint_continue":
            self.screen = "playing"
        elif action in ("story_next", "story_back"):
            forward = action == "story_next"
            if not (comic.advance() if forward else comic.back()):
                if self.screen == "midpoint":
                    self.screen, action = "playing", "midpoint_continue"
                elif forward and self.screen == "story":
                    self.screen, action = "playing", "practice"
                else:
                    self.screen = comic_return
        elif action == "story_play":
            if comic.finished:
                comic.reset()
            else:
                comic.paused = not comic.paused
        self.story_clock = perf_counter() if self.screen in self.comics else None
        if self.screen in self.comics:
            comic = self.active_comic
            if toggling_pause:
                self.audio.set_paused(comic.paused)
            else:
                self.audio.seek(comic.index, comic.elapsed, comic.paused, scene=self.screen)
        else:
            self.audio.stop()
        if self.screen == "title":
            self.title_elapsed = 0.0
            self.title_clock = perf_counter()
            self.title_fade_in = False
        else:
            self.title_clock = None
        if self.screen != "logo":
            self.logo_clock = None
        return action

    def handle(self, event):
        if self.screen == "logo":
            if event.type == p.SDL_KEYDOWN:
                if event.key in (p.SDLK_RETURN, p.SDLK_SPACE):
                    return self.activate("logo_next")
                # F10은 화면에 표시하지 않는 테스트용 타이틀 직행 키다.
                if event.key in (p.SDLK_ESCAPE, p.SDLK_F10):
                    return self.activate("title")
            elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                return self.activate("logo_next")
            return None
        if event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN):
            point = (event.x, HEIGHT - 1 - event.y)
            for index, button in enumerate(self.buttons):
                if button.contains(point):
                    self.selected = index
                    if event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                        return self.activate(button.action)
                    break
            else:
                if (self.screen in self.comics and event.type == p.SDL_MOUSEBUTTONDOWN
                        and event.button == p.SDL_BUTTON_LEFT):
                    _, panels, _ = COMIC_PAGES[self.screen]
                    left, bottom, right, top = panels[self.story_page]
                    if left <= point[0] <= right and bottom <= point[1] <= top:
                        return self.activate("story_next")
        elif event.type == p.SDL_KEYDOWN:
            if event.key == p.SDLK_ESCAPE:
                if self.screen == "story":
                    return self.activate("practice")
                if self.screen == "midpoint":
                    return self.activate("midpoint_continue")
                if self.screen == "ending":
                    return self.activate(self.ending_return)
                return self.activate("quit" if self.screen == "title" else "title")
            if self.screen in self.comics and event.key in (p.SDLK_LEFT, p.SDLK_RIGHT):
                return self.activate("story_back" if event.key == p.SDLK_LEFT else "story_next")
            if self.screen in self.comics and event.key == p.SDLK_SPACE:
                return self.activate("story_next")
            if event.key in (p.SDLK_TAB, p.SDLK_DOWN, p.SDLK_RIGHT, p.SDLK_UP, p.SDLK_LEFT):
                delta = -1 if event.key in (p.SDLK_UP, p.SDLK_LEFT) else 1
                self.selected = (self.selected + delta) % len(self.buttons)
            elif event.key in (p.SDLK_RETURN, p.SDLK_SPACE):
                return self.activate(self.buttons[self.selected].action)
        return None

    def draw(self, view):
        if self.screen == "logo":
            draw_logos(self.image, self.logos)
        elif self.screen == "title":
            self.draw_title(view)
        elif self.screen in self.comics:
            draw_comic_page(view, self.active_comic, self.image, scene=self.screen)
        elif self.screen == "rooms":
            panel((0, 0, WIDTH - 1, HEIGHT - 1), (14, 24, 26))
            view.centered(800, 895, "복구한 방", 48, GOLD)
            show_minimum = any(level.minimum_actions is not None for _, level in self.cleared_rooms)
            best_x = 920 if show_minimum else 1090
            view.centered(best_x, 841, "내 최고 기록", 16, MUTED)
            if show_minimum:
                view.centered(1090, 841, "최단 횟수", 16, MUTED)
        for index, button in enumerate(self.buttons):
            focused = index == self.selected
            fill = (52, 89, 76) if focused else (27, 43, 43)
            edge = GOLD if focused else (123, 123, 99)
            left, bottom, right, top = button.bounds
            bevel((left, bottom - 5, right, top - 5), (13, 20, 20), (61, 49, 33))
            bevel(button.bounds, fill, edge)
            p.draw_line(left + 12, top - 3, right - 12, top - 3, *edge)
            size = 32 if button.action == "story" else 22
            x, y = (left + right) / 2, (bottom + top) / 2
            if self.screen == "rooms" and button.action.startswith("room:"):
                level = self.levels[int(button.action.split(":")[1])]
                best = self.progress.records[level.id]
                minimum = level.minimum_actions
                view.text(left + 30, y, button.label, 22, INK)
                view.centered(best_x, y, f"{best}회" if best is not None else "기록 없음", 18,
                              TEAL if best is not None else MUTED)
                if show_minimum:
                    view.centered(1090, y, f"{minimum}회" if minimum is not None else "—", 18, GOLD)
                continue
            view.centered(x + 1, y - 2, button.label, size, (10, 21, 22))
            view.centered(x, y, button.label, size, INK if focused else MUTED)
        if self.screen == "title" and self.title_fade_in:
            fade_to_black(1 - smooth(self.title_elapsed / FADE_SECONDS))
        if self.screen in ("title", "rooms") and self.progress and self.progress.notice:
            view.centered(800, 60, self.progress.notice, 18, GOLD)

    def draw_title(self, view):
        draw_title(self.image, self.title_elapsed)
