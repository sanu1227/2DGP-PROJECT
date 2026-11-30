"""플레이를 멈춘 상태에서 사용하는 메뉴와 조작 안내."""

import pico2d.pico2d as p

from game.blueprint_guide import draw_blueprint_guide
from game.front_end import Button, bevel
from game.layout import BOARD_BOTTOM, BOARD_TOP, WIDTH, HEIGHT
from game.logo_mode import fade_to_black
from game.tutorial import device_lessons
from game.device_guide import target_region, card_bounds, draw_lesson, draw_guide_buttons
from game.device_catalog import PAGE_COUNT, catalog_buttons, draw_catalog

INK = (239, 237, 219)
MUTED = (164, 182, 177)
GOLD = (231, 190, 108)
TEAL = (112, 216, 190)


class PlayClock:
    """메뉴에서 흐른 실제 시간을 모든 플레이 애니메이션에서 제외한다."""

    def __init__(self):
        self.offset = 0.0
        self.frozen = None

    def now(self, real_time):
        return self.frozen if self.frozen is not None else real_time - self.offset

    def pause(self, real_time):
        if self.frozen is None:
            self.frozen = self.now(real_time)

    def resume(self, real_time):
        if self.frozen is not None:
            self.offset = real_time - self.frozen
            self.frozen = None


class PlayMenu:
    def __init__(self):
        self.mode = None
        self.selected = 0
        self.room = None
        self.lessons = ()
        self.pages = ()
        self.page_index = 0
        self.guide_region = None
        self.guide_card = None
        self.catalog_page = 0
        self.can_save = False
        self.save_error = ""

    @property
    def active(self):
        return self.mode is not None

    @property
    def has_blueprint(self):
        return self.room is not None and bool(self.room.level.paint_plates)

    def open(self, view):
        self.save_error = ""
        self.mode, self.selected = "pause", 0
        if self.room is not None:
            section = view.work_section(self.room)
            board = view.play_projection(self.room)

            def visible(pos):
                if section and pos not in section.floor:
                    return False
                x, y = board.screen(pos)
                return 0 <= x < WIDTH and BOARD_BOTTOM < y < BOARD_TOP

            self.lessons = device_lessons(self.room.level, self.room.state, visible=visible)
        view.pause()
        view.mouse_position = None

    def close(self, view):
        self.mode = None
        view.resume()
        view.mouse_position = None

    def offer(self, game):
        if self.room is game:
            return
        self.room = game
        self.lessons = device_lessons(game.level)

    def start_guide(self, pages):
        self.pages, self.page_index = pages, 0
        self.mode, self.selected = "device", 0
        self.guide_card = None

    @property
    def buttons(self):
        if self.mode == "confirm_restart":
            return (Button("cancel_restart", "메뉴로 돌아가기", (478, 406, 774, 472)),
                    Button("confirm_restart", "처음부터 다시 시작", (826, 406, 1122, 472)))
        if self.mode == "confirm_discard":
            return (Button("cancel_discard", "메뉴로 돌아가기", (478, 406, 774, 472)),
                    Button("confirm_discard", "버리고 타이틀로", (826, 406, 1122, 472)))
        if self.mode == "catalog":
            return catalog_buttons()
        if self.mode == "blueprint_guide":
            return (Button("blueprint_back", "메뉴로 돌아가기", (650, 44, 950, 100)),)
        if self.mode == "device":
            left, bottom, right, _ = self.guide_card
            label = "안내 마치기" if self.page_index == len(self.pages) - 1 else "다음"
            return (Button("guide_next", label, (right - 138, bottom + 7, right - 14, bottom + 37)),
                    Button("guide_skip", "건너뛰기", (left + 14, bottom + 7, left + 138, bottom + 37)))
        if self.mode == "controls":
            if self.lessons:
                return (Button("devices", "이 방 안내", (420, 224, 780, 282)),
                        Button("back", "메뉴로 돌아가기", (820, 224, 1180, 282)))
            return (Button("back", "메뉴로 돌아가기", (610, 224, 990, 282)),)
        entries = [("resume", "계속하기"), ("restart", "다시 시작"),
                   ("controls", "조작법"), ("catalog", "장치 도감")]
        if self.has_blueprint:
            entries.append(("blueprint_guide", "마력 배선 안내"))
        if self.can_save:
            entries.extend((("save_title", "저장하고 타이틀로"), ("discard_title", "이번 진행 버리기")))
        else:
            entries.append(("title", "타이틀로"))
        spacing = 65 if self.can_save else 74 if self.has_blueprint else 80
        return tuple(Button(action, label, (550, 574 - i * spacing, 1050, 636 - i * spacing))
                     for i, (action, label) in enumerate(entries)) + (
                         Button("settings", "설정", (1016, 700, 1176, 758)),)

    def activate(self, action):
        if action == "discard_title":
            self.mode, self.selected = "confirm_discard", 0
            return "prompt_discard"
        if action == "confirm_discard":
            return "title"
        if action == "cancel_discard":
            self.mode, self.selected = "pause", 0
            return action
        if action == "restart":
            self.mode, self.selected = "confirm_restart", 0
            return "prompt_restart"
        if action == "confirm_restart":
            return "restart"
        if action == "cancel_restart":
            self.mode, self.selected = "pause", 1
            return action
        if action == "catalog":
            self.mode, self.selected, self.catalog_page = "catalog", 2, 0
        elif action in ("catalog_prev", "catalog_next"):
            self.catalog_page = (self.catalog_page + (1 if action == "catalog_next" else -1)) % PAGE_COUNT
        elif action == "catalog_back":
            self.mode, self.selected = "pause", 3
        elif action == "blueprint_guide":
            self.mode, self.selected = "blueprint_guide", 0
        elif action == "blueprint_back":
            self.mode, self.selected = "pause", 4
        elif action in ("guide_next", "guide_skip"):
            if action == "guide_skip" or self.page_index + 1 == len(self.pages):
                self.mode, self.selected = "controls", 0
                return "controls"
            self.page_index += 1
            self.selected = 0
        elif action == "devices":
            self.start_guide(self.lessons)
        elif action == "controls":
            self.mode, self.selected = "controls", 0
        elif action == "back":
            self.mode, self.selected = "pause", 2
        return action

    def handle(self, event):
        if self.mode == "device" and self.guide_card is None:
            return None
        if event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN):
            point = event.x, HEIGHT - 1 - event.y
            for index, button in enumerate(self.buttons):
                if button.contains(point):
                    self.selected = index
                    if event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                        return self.activate(button.action)
                    break
        elif event.type == p.SDL_KEYDOWN:
            if self.mode == "catalog" and event.key in (p.SDLK_LEFT, p.SDLK_RIGHT):
                return self.activate("catalog_prev" if event.key == p.SDLK_LEFT else "catalog_next")
            if event.key == p.SDLK_ESCAPE:
                action = {"device": "guide_skip", "controls": "back", "catalog": "catalog_back",
                          "blueprint_guide": "blueprint_back", "confirm_restart": "cancel_restart",
                          "confirm_discard": "cancel_discard"}.get(self.mode, "resume")
                return self.activate(action)
            if event.key in (p.SDLK_UP, p.SDLK_w, p.SDLK_DOWN, p.SDLK_s, p.SDLK_TAB):
                step = -1 if event.key in (p.SDLK_UP, p.SDLK_w) else 1
                self.selected = (self.selected + step) % len(self.buttons)
            elif event.key in (p.SDLK_RETURN, p.SDLK_SPACE):
                return self.activate(self.buttons[self.selected].action)
        return None

    def draw_buttons(self, view):
        for index, button in enumerate(self.buttons):
            chosen = index == self.selected
            bevel(button.bounds, (49, 91, 82) if chosen else (32, 48, 52), TEAL if chosen else (79, 100, 98))
            left, bottom, right, top = button.bounds
            view.centered((left + right) / 2, (bottom + top) / 2, button.label, 26, INK)

    def draw(self, view, game):
        if self.mode in ("confirm_restart", "confirm_discard"):
            fade_to_black(.72)
            bevel((380, 332, 1220, 666), (23, 36, 40), GOLD)
            if self.mode == "confirm_discard":
                title, detail = "이번 진행을 버리고 타이틀로 갈까요?", "마지막 저장 이후의 작업을 잃게 됩니다."
            else:
                title, detail = "이 방을 처음부터 다시 시작할까요?", "이번 방에서 진행한 작업이 초기화됩니다."
            view.centered(800, 591, title, 32, INK)
            view.centered(800, 530, detail, 22, MUTED)
            self.draw_buttons(view)
            return
        if self.mode == "catalog":
            draw_catalog(view, game, self.catalog_page)
            self.draw_buttons(view)
            return
        if self.mode == "blueprint_guide":
            draw_blueprint_guide(view)
            self.draw_buttons(view)
            return
        if self.mode == "device":
            lesson = self.pages[self.page_index]
            lines = lesson.instruction.splitlines()
            self.guide_region = target_region(view, game, lesson.target)
            self.guide_card = card_bounds(view, self.guide_region, lines)
            draw_lesson(view, lesson.title, lines, self.guide_region, self.guide_card, self.page_index, len(self.pages))
            draw_guide_buttons(view, self.buttons, self.selected)
            return
        fade_to_black(.72)
        bevel((380, 180 if self.mode == "controls" else 136, 1220, 800), (23, 36, 40), (104, 139, 127))
        if self.mode == "controls":
            view.centered(800, 742, "작업 조작법", 48, GOLD)
            controls = (
                ("이동", "WASD / 방향키"),
                ("연결문 / 인부 확인", "수신기, 연결문, 인부, 기록 발판 우클릭"),
                ("줍기 / 설치 / 내려놓기", "같은 칸에서 E / Space"),
                ("잔해와 이동 거울 밀기", "빈손으로 옆 칸에서 WASD / 방향키"),
                ("기록 초기화 / 현재 방 다시 시작", "R 기록 초기화 / R 0.8초 방 재시작"),
                ("한 수 되돌리기 / 배선 취소", "Backspace / Z"),
                ("일시정지 / 계속하기", "Esc"),
            )
            for i, (label, keys) in enumerate(controls):
                y = 650 - i * 45
                view.text(436, y, label, 22, INK)
                view.text(800, y, keys, 22, TEAL)
            view.centered(800, 315, "목표를 모두 복구한 뒤, 빈손으로 출구에 도착하세요.", 18, MUTED)
        else:
            view.centered(800, 742, "잠깐 휴식", 48, GOLD)
            view.centered(800, 686, game.level.title, 22, INK)
            selected = self.buttons[self.selected].action
            hint = {"restart": "다시 시작하면 현재 방의 작업과 행동 횟수가 초기화됩니다.",
                    "save_title": "현재 작업을 저장하고 타이틀로 돌아갑니다.",
                    "discard_title": "마지막 저장 이후의 작업을 버립니다.",
                    "title": "타이틀로 돌아가면 현재 방의 진행이 초기화됩니다."}.get(
                        selected, "이동과 장치가 멈춰 있습니다. 천천히 쉬어 가세요.")
            view.centered(800, 171 if self.has_blueprint else 198, self.save_error or hint, 18, GOLD if self.save_error else MUTED)
        self.draw_buttons(view)
        view.centered(800, 98, "↑ ↓ 선택    Enter / Space 결정    Esc 돌아가기    마우스 클릭", 18, MUTED)
