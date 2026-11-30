"""방 입장과 출구 복귀를 알리는 연출. 게임 판정과 행동 수는 변경하지 않는다."""

from math import cos, exp, pi, sin

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.layout import WIDTH, HEIGHT
from game.logo_mode import fade_to_black
from game.play_effects import alpha_blend
from game.topdown_terrain import radial_layer

INK = (239, 237, 219)
MUTED = (164, 182, 177)
GOLD = (231, 190, 108)
TEAL = (112, 216, 190)
ENTRY_SECONDS = 2.4
ENTRY_FADE_SECONDS = .55
EXIT_GLOW_SECONDS = .34
PALACE_BEAT_SECONDS = .42


REPAIR_REPORTS = {
    "stage_01": "정비실 가시 함정, 다시 작동합니다.",
    "stage_02": "납골당 경비병이 초소로 돌아왔습니다.",
    "stage_03": "서고의 가시 함정 두 곳이 다시 작동합니다.",
    "stage_04": "지하 감옥에 다시 보초가 섰습니다.",
    "stage_05": "배수로로 보낸 뼈가 경비병이 되었습니다.",
    "stage_06": "중계실의 병사가 근무를 시작했습니다.",
    "stage_07": "보물창고를 지킬 병사가 돌아왔습니다.",
    "stage_08": "왕좌실까지 복구했습니다. 오늘 근무 끝!",
}


def palace_pulse(age, beat):
    phase = (age - beat * PALACE_BEAT_SECONDS) / PALACE_BEAT_SECONDS
    return sin(pi * phase) ** 2 if 0 < phase < 1 else 0.


class StageFeedback:
    def __init__(self):
        self.game = None
        self.entered_at = 0.0
        self.entry_duration = ENTRY_SECONDS
        self.completed_at = None
        self.previous_best = None
        self.replay = False

    def enter(self, game, now, *, duration=ENTRY_SECONDS):
        self.game = game
        self.entered_at = now
        self.entry_duration = duration
        self.completed_at = None
        self.previous_best = None

    def update(self, game, now):
        if self.game is not game:
            self.enter(game, now)
        if game.state.cleared:
            if self.completed_at is None:
                self.completed_at = now
        else:
            # 완료 행동을 되돌리면 결과 화면도 즉시 사라진다.
            self.completed_at = None

    @staticmethod
    def next_button(index, total, *, replay=False):
        label = "엔딩 보기" if index + 1 == total else "방 선택으로" if replay else "다음 방으로"
        return Button("next", label, (600, 240, 1000, 304))

    def entry_visible(self, now):
        return 0 <= now - self.entered_at < self.entry_duration

    def draw(self, view, game, index, total):
        now = view.now()
        if game.state.cleared:
            elapsed = max(0, now - self.completed_at)
            if view.exit_landed_at is not None:
                age = now - view.exit_landed_at
                palace = game.level.id == "stage_08"
                duration = 3 * PALACE_BEAT_SECONDS if palace else EXIT_GLOW_SECONDS
                if age < duration:
                    if age >= 0:
                        board = view.play_projection(game)
                        x, y = board.screen(game.level.exit)
                        radius = board.cell_size * .66
                        glow = sin(pi * min(1, age / EXIT_GLOW_SECONDS))
                        with alpha_blend():
                            radial_layer(x, y, radius, radius * .8, TEAL, round(165 * glow))
                            p.draw_circle(x, y, round(radius * (.48 + .42 * min(1, age / EXIT_GLOW_SECONDS))),
                                          *GOLD, round(220 * glow))
                        if palace:
                            view.centered(WIDTH / 2, 86, "E / Space  건너뛰기", 16, MUTED)
                    return
                elapsed = age - duration
            self.draw_result(view, game, index, total, elapsed)
        elif self.entry_visible(now):
            self.draw_entry(view, game, self.entered_at + self.entry_duration - now)

    @staticmethod
    def draw_entry(view, game, remaining):
        opacity = min(1, remaining / ENTRY_FADE_SECONDS)
        alpha = round(255 * opacity)
        title = game.level.title
        size = 32
        x = WIDTH // 2
        y = HEIGHT - 74 if view.entry_camera else HEIGHT // 2
        shadow_width = view.text_width(title, size) / 2 + 126
        with alpha_blend():
            radial_layer(x, y + 4, shadow_width, 82, (6, 9, 12), round(235 * opacity))
            ornament_y = y + 32
            hairline = (*GOLD, round(alpha * .55))
            p.draw_line(x - 56, ornament_y, x - 12, ornament_y, *hairline)
            p.draw_line(x + 12, ornament_y, x + 56, ornament_y, *hairline)
            for offset in range(-4, 5):
                span = 4 - abs(offset)
                p.draw_line(x - span, ornament_y + offset, x + span, ornament_y + offset, *GOLD, alpha)
        view.centered(x, y - 2, title, size, (8, 11, 13, alpha))
        view.centered(x, y, title, size, (*INK, alpha))

    def draw_result(self, view, game, index, total, elapsed):
        fade_to_black(.64)
        bevel((390, 180, 1210, 808), (23, 37, 41), (104, 139, 127))
        view.centered(800, 766, f"제 {index + 1:02d} 구역 작업 보고", 22, GOLD)
        # 도장이 찍힌 뒤 살짝 튀었다가 멈춘다. 화면 전체는 흔들지 않는다.
        bounce = round(32 * exp(-elapsed * 12) * cos(elapsed * 21))
        y = 659 + bounce
        bevel((528, y - 54, 1072, y + 54), (30, 73, 64), TEAL)
        p.draw_rectangle(538, y - 44, 1062, y + 44, *TEAL)
        view.centered(800, y, "복구 완료!", 64, INK)
        view.draw_worker_completion(1138, 625, elapsed)
        if elapsed < .65:
            radius = 285 + elapsed * 90
            for i in range(12):
                angle = i * pi / 6
                x1, y1 = 800 + cos(angle) * radius, 659 + sin(angle) * radius * .25
                x2, y2 = 800 + cos(angle) * (radius + 14), 659 + sin(angle) * (radius + 14) * .25
                p.draw_line(x1, y1, x2, y2, *GOLD)
        view.centered(800, 564, game.level.title, 26, INK)
        remaining = game.remaining_actions
        moves = game.state.moves
        headline = REPAIR_REPORTS.get(game.level.id, "이 구역의 장치가 다시 작동합니다.")
        detail = f"사용 행동 {moves}회"
        if self.previous_best is not None:
            saved = self.previous_best - moves
            if saved > 0:
                headline = f"최고 기록보다 {saved}회 단축!"
            elif saved == 0:
                headline = "최고 기록과 같은 횟수로 복구했습니다."
            else:
                headline = f"내 최고 기록 {self.previous_best}회"
            detail = f"이번 복구 {moves}회  ·  이전 최고 {self.previous_best}회"
        if remaining is not None:
            detail += f"  ·  남은 행동 {remaining}회"
        view.centered(800, 478, headline, 32, TEAL)
        view.centered(800, 422, detail, 18, MUTED)
        tasks = []
        if game.level.traps:
            tasks.append(f"함정 {len(game.state.installed)} / {len(game.level.traps)} 가동")
        if game.level.posts:
            tasks.append(f"병사 {len(game.state.soldiers)} / {len(game.level.posts)} 배치")
        view.centered(800, 378, "   ·   ".join(tasks) + "   ·   출구 복귀 완료", 18, INK)
        if index + 1 == total and not self.replay:
            view.centered(800, 337, "모든 구역 복구 완료. 오늘의 근무를 마쳤습니다!", 22, GOLD)
        button = self.next_button(index, total, replay=self.replay)
        hovered = view.mouse_position is not None and button.contains(view.mouse_position)
        bevel(button.bounds, (61, 116, 100) if hovered else (43, 86, 76), TEAL)
        view.centered(800, 272, button.label, 26, INK)
        view.centered(800, 211, "E / Space 또는 버튼 클릭", 16, MUTED)
        view.centered(800, 130, "R 길게 다시 시작    Esc 메뉴", 18, INK)
