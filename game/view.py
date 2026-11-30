"""pico2d 화면과 키 입력. 퍼즐 판정은 model.Game이 전담한다."""

import ctypes
import os
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from math import hypot, pi, sin, sqrt

import pico2d.pico2d as p

from game.model import DIRECTIONS, INTERACTION_HELP, PUSH_ACTIONS, Game
from game.navigation import TopDownBoard, find_path
from game.room_sections import RoomCamera, explored_room, room_section
from game.entry_camera import EntryCamera, EntryFog, EntryTarget, SKIP_FOG_SECONDS
from game.inspection_controls import CONDUIT_RIM_SECONDS, RoomLook
from game.inspection_view import (
    LOOK_ENTER, LOOK_MIRROR, RETURN_BUTTON, TURN_BUTTONS,
    InspectionBackdrop, draw_button as draw_inspection_button, draw_conduit_marks,
    clicked_inspection_target, draw_room_view, room_inspection_target,
)
from game.themes import room_background, scene_for
from game.layout import (
    WIDTH, HEIGHT, BOARD_BOTTOM, BOARD_TOP, ACTION_BADGE_BOTTOM_MAX,
    STATUS_BOTTOM, STATUS_TOP, STATUS_Y, TUTORIAL_PANEL,
)
from game.front_end import FrontEnd, bevel
from game.blueprint_editor import BlueprintEditor, PracticeBlueprintEditor
from game.circuit_art import CircuitFeedback
from game.field_art import FieldArt
from game.device_reactions import DeviceReactions, crosswise
from game.tutorial import first_room_hint
from game.mechanics import mirror_axis, mirror_cells, trace_magic, wire_obstructions
from game.optics import trace_display_magic
from game.play_menu import PlayClock, PlayMenu
from game.practice_room import (
    BOARD_VIEWPORT, GUIDE_BOUNDS, PRACTICE_ID, START_BUTTON, PracticeGame, PracticeStep, draw_guide,
)
from game.stage_feedback import PALACE_BEAT_SECONDS, StageFeedback, palace_pulse
from game.receiver_feedback import ReceiverFeedback
from game.play_audio import PlayAudio
from game.room_debris import RoomDebris
from game.room_atmosphere import RoomAtmosphere
from game.play_effects import ChuteFeedback, DEPLOY_MOTION_SECONDS, WorkFeedback, WORK_SECONDS, dust, push_scrape, ring
from game.topdown import ITEMS as TOPDOWN_ITEMS, TopDownArt, draw_board as draw_topdown_board, room_props
from game.worker_view import (
    BRACE_SECONDS, STRIDE_SECONDS, EchoMotion, draw_direction_arrow, draw_recording_progress,
    draw_worker_status,
)
from game.worker_animation import (
    PUSH_BRACE, CarryHandoff, GESTURES, WorkerAction, push_slide_phase, push_travel, sample_pose, smooth,
)
from game.workbench_view import (
    FIT_TOLERANCES, SNAP_SECONDS, SUMMON_SECONDS, WorkbenchView, assembly_design,
    draw_deployment_frame, draw_finished_guard, draw_workbench_view,
)
from game.settings import SettingsMenu, apply_display
from game.spike_repair_view import SpikeRepairView, draw_spike_repair_view, open_spike_repair
from game.trap_work_view import RETURN_SECONDS as TRAP_RETURN_SECONDS, TrapLeverView, draw_trap_lever_view
from game.music import BackgroundMusic

INK = (226, 230, 219)
MUTED = (158, 169, 166)
GOLD = (227, 187, 104)
TEAL = (104, 206, 184)
RED = (232, 119, 105)
HUD_FILL = (26, 39, 42)
HUD_EDGE = (67, 88, 87)
ITEM_NAMES = {None: "빈손", "part": "함정 부품", "bone": "뼈 묶음", "soldier": "해골 병사"}
GATE_SECONDS = 0.36
TIMED_GATE_SECONDS = 0.16
PLATE_SECONDS = 0.24
RESTART_HOLD_SECONDS = .8
WALK_SECONDS = 0.24
PUSH_SECONDS = 0.54
RUBBLE_CONTACT = .80
PUSH_SETTLE = .95
MIRROR_SECONDS = 0.30
TUTORIAL_SECONDS = 4.0
LINK_GLOW_SECONDS = 0.20


def font_path(size=18) -> str:
    """큰 대사는 주아체, 작은 안내는 기호가 풍부한 고운돋움으로 표시한다."""
    override = os.environ.get("DUNGEON_FONT")
    if override:
        if not Path(override).is_file():
            raise OSError(f"DUNGEON_FONT 파일을 찾을 수 없습니다: {override}")
        return override
    candidates = (
        Path(__file__).resolve().parents[1] / "assets/fonts" / (
            "Jua-Regular.ttf" if size >= 22 else "GowunDodum-Regular.ttf"),
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf",
        Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise OSError("한글 글꼴이 없습니다. DUNGEON_FONT에 한글 TTF/TTC 경로를 지정하세요.")


def box(x1, y1, x2, y2, color, filled=True):
    p.draw_rectangle(x1, y1, x2, y2, *color, filled=filled)


def line(x1, y1, x2, y2, color):
    p.draw_line(x1, y1, x2, y2, *color)


def rounded_box(left, bottom, right, top, radius, color):
    """작은 UI 배지의 모서리를 별도 이미지 없이 둥글게 채운다."""
    for y in range(round(bottom), round(top) + 1):
        distance = max(bottom + radius - y, y - (top - radius), 0)
        inset = radius - sqrt(max(0, radius * radius - distance * distance))
        line(left + inset, y, right - inset, y, color)


def diamond(x, y, half_width, half_height, color, outline=None):
    # 상호작용 표식의 마름모.
    if color is not None:
        for offset in range(-half_height, half_height + 1):
            span = half_width * (1 - abs(offset) / half_height)
            line(x - span, y + offset, x + span, y + offset, color)
    if outline:
        points = ((x, y + half_height), (x + half_width, y),
                  (x, y - half_height), (x - half_width, y))
        for first, second in zip(points, points[1:] + points[:1]):
            line(*first, *second, outline)


class View:
    def __init__(self):
        self.clock = PlayClock()
        self.fonts = {}
        self.field_art = FieldArt()
        self.topdown_art = None
        self.entry_fog = EntryFog()
        self.entry_target = EntryTarget()
        renderer = p.SDL_RendererInfo()
        software = p.SDL_GetRendererInfo(p.renderer, ctypes.byref(renderer)) == 0 and renderer.flags & p.SDL_RENDERER_SOFTWARE
        self.entry_scale = .625 if software else 1.
        self.inspection_backdrop = InspectionBackdrop()
        self.mouse_position = None
        self.inspected = None
        self.exit_route_key = None
        self.exit_route_open = False
        self.show_coordinates = False
        self.tutorial = None
        self.tutorial_phase = None
        self.tutorial_started_at = 0.0
        self.tutorial_visible = False
        self.tutorial_hidden = False
        self.hit_regions = []
        self.receiver_feedback = ReceiverFeedback()
        self.audio = PlayAudio()
        self.link_glow_game = None
        self.link_glow_motions = {}
        self.reset_gates()
        self.reset_plates()
        self.reset_player()
        try:
            for size in (13, 16, 18, 22, 26, 32, 48, 64):
                self.fonts[size] = p.load_font(font_path(size), size)
        except Exception:
            self.close()
            raise

    def now(self):
        return self.clock.now(perf_counter())

    def projection(self, level):
        if level.id == PRACTICE_ID:
            return TopDownBoard(level.width, level.height, viewport=BOARD_VIEWPORT)
        return TopDownBoard.fit(level.width, level.height, level.walls, tutorial=level.id == "stage_01")

    def work_section(self, game):
        return explored_room(game)

    def play_projection(self, game):
        section = self.work_section(game)
        if section and self.room_camera.game is game:
            return self.room_camera.board
        return section.board if section else self.projection(game.level)

    @staticmethod
    def tile_outline(x, y, width, height, color):
        box(x - width, y - height, x + width, y + height, color, filled=False)

    def pause(self):
        self.clock.pause(perf_counter())
        self.audio.pause()

    def resume(self):
        self.clock.resume(perf_counter())
        self.audio.resume()

    def close(self):
        self.entry_fog.close()
        self.entry_target.close()
        self.audio.close()
        self.field_art.close()
        self.inspection_backdrop.close()
        if self.topdown_art:
            self.topdown_art.close()
            self.topdown_art = None
        for font in self.fonts.values():
            p.TTF_CloseFont(font.font)
        self.fonts.clear()

    def reset_gates(self):
        self.gate_game = None
        self.gate_motions = {}

    def reset_plates(self):
        self.plate_motions = {}
        self.plate_depths = {}

    @staticmethod
    def device_progress(motions, pos, target, now, seconds):
        motion = motions.get(pos)
        if motion is None:
            motions[pos] = (target, target, now, 0)
            return target
        start, end, began, duration = motion
        t = min(1, max(0, (now - began) / duration)) if duration else 1
        value = start + (end - start) * t * t * (3 - 2 * t)
        if end != target:
            motions[pos] = (value, target, now, seconds * abs(target - value))
        return value

    def gate_opening(self, pos, target, now, *, seconds=GATE_SECONDS):
        motion = self.gate_motions.get(pos)
        amount = self.device_progress(self.gate_motions, pos, target, now, seconds)
        if motion and motion[1] != target:
            duration = self.gate_motions[pos][3]
            self.device_reactions.start("gate", pos, now + duration * (.24 if target else .79))
        return amount

    def link_glow(self, game, link, highlighted, now):
        if game.level.id == PRACTICE_ID:
            return 0.0
        if self.link_glow_game is not game:
            self.link_glow_game = game
            self.link_glow_motions.clear()
        self.link_glow_motions.setdefault(link, (0.0, 0.0, now, 0.0))
        return self.device_progress(self.link_glow_motions, link, float(highlighted), now, LINK_GLOW_SECONDS)

    def reset_player(self):
        self.room_camera = RoomCamera()
        self.entry_camera = None
        self.skip_fog_until = None
        self.audio.reset()
        self.receiver_feedback.reset()
        self.bump_at = None
        self.exit_landed_at = None
        self.conduit_glow = None
        self.pending_conduit_mark = None
        self.practice_key_motions = {}
        self.practice_bone_fall = None
        self.mirror_game = None
        self.mirror_motions = {}
        self.facing = "right"
        self.motion = None
        self.idle_since = self.now()
        self.step_side = -1
        self.move_seconds = WALK_SECONDS
        self.next_held_move = 0.0
        self.push_motions = {}
        self.push_brace = None
        self.queued_push = None
        self.push_target = None
        self.plate_delays = {}
        self.echo_motion = EchoMotion()
        self.chute_feedback = ChuteFeedback()
        self.work_feedback = WorkFeedback()
        self.circuit_feedback = CircuitFeedback()
        self.device_reactions = DeviceReactions()
        self.foot_contact = None
        self.worker_action = None
        self.carry_handoff = None
        self.action_badge_bounds = None

    def mirror_rotation(self, game, pos, now):
        """정수 논리 방향과 별개인 표시 각도. 마지막 방향에서 첫 방향도 계속 같은 쪽으로 돈다."""
        motion = self.mirror_motions.get(pos) if self.mirror_game is game else None
        if motion is None:
            return game.state.mirror_rotations.get(pos, 0)
        start, target, began, duration = motion
        t = max(0, min(1, (now - began) / duration))
        if t >= 1:
            self.mirror_motions.pop(pos)
            return game.state.mirror_rotations.get(pos, 0)
        return start + (target - start) * t * t * (3 - 2 * t)

    def animate_devices(self, game, previous):
        """성공한 행동 이벤트에만 연결한다. 연타는 현재 각도에서 이어지며 입력을 막지 않는다."""
        now = self.now()
        if isinstance(game, PracticeGame):
            if game.step is PracticeStep.PICK_UP and not previous.items:
                self.practice_bone_fall = (game.bone_spawn, now)
                self.audio.cue("bone_drop", now + .30, game.bone_spawn, priority=2)
            elif game.step is PracticeStep.DROP:
                self.practice_bone_fall = None
        self.circuit_feedback.changed(game, previous, now)
        optical_delay = 0.
        if previous.rubble != game.state.rubble or previous.movable_mirrors != game.state.movable_mirrors:
            optical_delay = PUSH_SECONDS * PUSH_SETTLE
        self.echo_motion.change(game, previous, now)
        self.animate_worker_reactions(game, previous, now)
        work = self.work_feedback.changed(game, previous, now)
        if work:
            kind, target = work
            if kind in GESTURES:
                self.start_worker_action(game, previous, kind, target, now)
                contact = now + WORK_SECONDS[kind] * GESTURES[kind].contact
                sound = kind
                if kind in {"pickup", "drop"}:
                    item = game.state.carrying if kind == "pickup" else previous.carrying
                    sound = f"{item}_{'pick' if kind == 'pickup' else 'drop'}"
                self.audio.cue(sound, contact, target, key="work", priority=2)
                if kind == "lever":
                    nearest = min(game.level.traps, key=lambda pos: hypot(
                        pos[0] - previous.player[0], pos[1] - previous.player[1]))
                    self.audio.cue("trap", contact + .16, nearest, priority=3)
            if kind in {"install", "lever", "deploy", "assemble", "deliver"}:
                contact = now + WORK_SECONDS[kind] * GESTURES[kind].contact
                self.device_reactions.start("work", target, contact)
                if kind == "lever":
                    for trap in game.level.traps:
                        self.device_reactions.start("trap", trap, contact)
        transfer = self.chute_feedback.transferred(game, previous, now)
        if transfer is not None:
            inlet, outlet = transfer
            self.start_worker_action(game, previous, "send_bone", inlet, now)
            contact = now + WORK_SECONDS["send_bone"] * GESTURES["send_bone"].contact
            self.device_reactions.start("air", inlet, contact)
            self.device_reactions.start("air", outlet, now + self.chute_feedback.arrival)
            self.audio.cue("chute_in", contact, inlet, priority=2)
            self.audio.cue("chute_out", now + self.chute_feedback.arrival + .12, outlet, priority=2)
        for pos in game.state.workers - previous.workers:
            self.device_reactions.start("work", pos, now)
            self.audio.cue("deploy", now, pos, priority=2)
        for pos in previous.workers - game.state.workers:
            self.audio.cue("soldier_pick", now, pos, priority=2)
        if self.mirror_game is not game:
            self.mirror_game, self.mirror_motions = game, {}
        for pos in mirror_cells(game.level, previous) & mirror_cells(game.level, game.state):
            old, new = previous.mirror_rotations.get(pos, 0), game.state.mirror_rotations.get(pos, 0)
            if old == new:
                continue
            motion = self.mirror_motions.get(pos)
            if motion and now < motion[2] + motion[3]:
                start = self.mirror_rotation(game, pos, now)
                target = motion[1] + (new - old) % 4
            else:
                start, target = old, old + (new - old) % 4
            duration = min(.5, MIRROR_SECONDS * (target - start))
            self.mirror_motions[pos] = (start, target, now, duration)
            axis = mirror_axis(start)
            relative = tuple(a - b for a, b in zip(previous.player, pos))
            side = 1 if sum(a * b for a, b in zip(axis, relative)) >= 0 else -1
            self.start_worker_action(game, previous, "rotate", pos, now, seconds=duration, grip_side=side)
            nx, ny = mirror_axis(new)
            self.device_reactions.start("mirror", pos, now + duration * .86,
                                        directions=((nx, ny), (-nx, -ny)))
            optical_delay = max(optical_delay, duration * .86)
            self.audio.cue("mirror_turn", now + max(0, duration - .20), pos,
                           key=("mirror", pos), priority=2)

        def plate_contact(pos):
            if delayed := self.plate_delays.get(pos):
                return delayed[0]
            echo = game.state.echo
            if (echo and echo.position == pos and echo.origin in game.state.replay_workers
                    and previous.replay_workers[echo.origin] != pos):
                return now + STRIDE_SECONDS
            if game.state.player == pos and previous.player != pos and self.foot_contact:
                return self.foot_contact[2]
            return now

        self.audio.changed(game, previous, now, contact=plate_contact,
                           optical_delay=optical_delay, stride=STRIDE_SECONDS)

    def animate_worker_reactions(self, game, previous, now):
        state = game.state
        for station in state.recorded_stations - previous.recorded_stations:
            self.device_reactions.start("recording", station, now)
        echo = state.echo
        if echo is None or echo.origin not in state.replay_workers:
            return
        before = previous.replay_workers[echo.origin]
        pos = state.replay_workers[echo.origin]
        if pos == before:
            return
        self.device_reactions.cancel_pending("worker_step", before, now)
        self.device_reactions.cancel_pending("seal", before, now)
        directions = crosswise(pos[0] - before[0], pos[1] - before[1])
        self.device_reactions.start("worker_step", pos, now + STRIDE_SECONDS, directions=directions)
        brace = self.echo_motion.braced_at
        if brace and brace[:2] == (echo.origin, pos):
            self.device_reactions.start("seal", pos, brace[2] + BRACE_SECONDS * .32)

    def draw_mirror_stop(self, board, pos, point, now):
        motion = self.mirror_motions.get(pos)
        if motion:
            t = (now - motion[2]) / motion[3]
            if .72 < t < 1:
                x, y = point
                ring(x, y, board.half_width * (.45 + (t - .72) * .6), GOLD, 170 * (1 - t) / .28)

    @staticmethod
    def fatigue(game):
        """행동 제한의 시각적 경고 단계. 퍼즐 규칙과 이동 속도는 바꾸지 않는다."""
        remaining = game.remaining_actions
        if remaining is None or game.state.cleared:
            return 0
        if remaining == 0:
            return 3
        if remaining <= 5:
            return 2
        return int(remaining <= max(5, game.level.action_limit // 5))

    def place_action_badge(self, game, x, head_top, now):
        remaining = game.remaining_actions
        if remaining is None:
            self.action_badge_bounds = None
            return
        width = max(88, len(str(remaining)) * 22 + 24)
        x = min(WIDTH - 40 - width / 2, max(40 + width / 2, x))
        bottom = min(ACTION_BADGE_BOTTOM_MAX, head_top + 16 + sin(now * 2.5) * 2)
        self.action_badge_bounds = (x - width / 2, bottom, x + width / 2, bottom + 64)

    def action_badge(self, game):
        """벽·장치보다 나중에 그려 남은 행동을 항상 머리 위에서 읽게 한다."""
        if self.action_badge_bounds is None:
            return
        left, bottom, right, top = self.action_badge_bounds
        x = (left + right) / 2
        tired = self.fatigue(game)
        accent = ((58, 129, 113), (168, 110, 37), (190, 69, 66), (157, 54, 64))[tired]
        fill = ((238, 250, 225), (255, 242, 201), (255, 224, 215), (250, 215, 222))[tired]
        rounded_box(left + 2, bottom - 4, right + 2, top - 4, 18, (18, 32, 36))
        for offset in range(9):
            line(x - offset, bottom - 9 + offset, x + offset, bottom - 9 + offset, accent)
        rounded_box(left, bottom, right, top, 18, accent)
        rounded_box(left + 3, bottom + 3, right - 3, top - 3, 15, fill)
        self.centered(x, top - 15, "남은 행동", 13, accent)
        self.centered(x, bottom + 23, str(game.remaining_actions), 32, accent)

    @staticmethod
    def worker_height(tired, now):
        """발은 지지면에 두고 상체를 낮추며, 남은 행동이 적을수록 숨을 가쁘게 쉰다."""
        if not tired:
            return 1.0
        base, amplitude, speed = ((.92, .018, 4.5), (.83, .028, 7), (.72, .012, 3))[tired - 1]
        return base + sin(now * speed) * amplitude

    def worker_effort(self, bounds, tired, now):
        if not tired:
            return
        left, bottom, right, top = bounds
        side = 1 if self.facing in ("up", "right") else -1
        x = right + 6 if side == 1 else left - 6
        # 크기와 낙하 위상이 다른 물방울로 반복되는 땀을 표현한다.
        for index in range(1 if tired == 1 else 2):
            phase = (now * (.9 if tired == 1 else 1.3) + index * .5) % 1
            y = top - 8 - phase * 23
            radius = 2 + sin(phase * 3.14159) * 2
            dx = x + side * index * 11
            for offset in range(6):
                span = radius * offset / 5
                line(dx - span, y + 6 - offset, dx + span, y + 6 - offset, (119, 222, 244))
            rounded_box(dx - radius, y - radius, dx + radius, y + 1, radius, (119, 222, 244))
            line(dx - 1, y, dx - 1, y + 2, (235, 255, 255))
        value = ("후우…", "헉…", "털썩…")[tired - 1]
        tx = right + 14 if side == 1 else left - 61
        ty = max(bottom + 18, top - 38) + sin(now * 3) * 2
        self.text(tx + 1, ty - 1, value, 18, (23, 31, 36))
        self.text(tx, ty, value, 18, (255, 231, 178) if tired == 1 else (255, 187, 169))

    def player_position(self, fallback, now):
        if self.motion is None:
            return fallback
        start, target, began = self.motion
        progress = min(1.0, max(0, (now - began) / self.move_seconds))
        if progress >= 1:
            self.motion = None
            return fallback
        if self.push_brace is not None:
            progress = push_travel(progress, self.push_brace)
        return tuple(a + (b - a) * progress for a, b in zip(start, target))

    def move_player(self, previous, destination, action, seconds=WALK_SECONDS, *, push_brace=None):
        """논리 이동은 즉시 완료하고 표시 위치만 짧게 보간한다."""
        now = self.now()
        start = self.player_position(previous, now)
        self.facing = action
        gesture = self.worker_action
        if gesture and gesture.kind in ("pickup", "assemble") and gesture.after_item:
            mix = gesture.lift_from_floor(now)
            if mix:
                self.carry_handoff = CarryHandoff(gesture.after_item, gesture.target, mix, now)
        self.worker_action = None
        self.move_seconds = seconds
        self.push_brace = push_brace
        self.motion = (start, destination, now)
        self.idle_since = now + seconds
        self.foot_contact = None
        if push_brace is None:
            self.step_side = -self.step_side
            self.foot_contact = (previous, destination, now + seconds * .83)

    def rubble_pose(self, game, destination, now):
        """잔해의 표시 위치와 칸 크기 대비 발판 높이를 보간한다."""
        target_height = 0
        if destination in game.level.plates:
            pressed = float(game.plate_pressed(destination))
            if self.gate_game is game:
                pressed = self.plate_depths.get(destination, pressed)
            target_height = (60 - 28 * pressed) / 256
        return self.pushed_pose(destination, now, target_height)

    def pushed_pose(self, destination, now, target_height=0):
        motion = self.push_motions.get(destination)
        if motion is None:
            return destination, target_height
        start, height, began, brace = motion
        t = min(1, max(0, (now - began) / PUSH_SECONDS))
        if t >= 1:
            self.push_motions.pop(destination)
            return destination, target_height
        travel = push_travel(t, brace)
        position = tuple(a + (b - a) * travel for a, b in zip(start, destination))
        # 잔해가 상판에 걸치기 전에는 바닥 높이를 유지한다.
        climb = smooth((travel - .42) / .38)
        return position, height + (target_height - height) * climb

    def mirror_position(self, destination, now):
        return self.pushed_pose(destination, now)[0]

    def animate_move(self, game, previous, action, *, continuing_push=False):
        """성공한 이동 이벤트에서만 표시 동작을 시작한다. 연속 입력은 현 위치에서 잇는다."""
        if (previous.recording and game.state.recording is None
                and previous.recording.origin not in game.state.replay_workers):
            self.motion = None
            self.push_target = None
            self.push_brace = None
            self.worker_action = None
            self.idle_since = self.now()
            self.facing = action
            return
        removed = previous.rubble - game.state.rubble
        added = game.state.rubble - previous.rubble
        moved_mirrors = game.state.movable_mirrors - previous.movable_mirrors
        self.push_target = None
        brace = None
        if moved_mirrors or len(removed) == len(added) == 1:
            if moved_mirrors:
                source, destination = game.state.player, next(iter(moved_mirrors))
            else:
                source, destination = next(iter(removed)), next(iter(added))
            now = self.now()
            position, height = (self.pushed_pose(source, now) if moved_mirrors
                                else self.rubble_pose(game, source, now))
            # 연달아 밀 때는 방금 그린 위치에서 다시 힘을 모으지 않고 이어 민다.
            brace = 0. if continuing_push or source in self.push_motions else PUSH_BRACE
            self.push_motions.pop(source, None)
            self.push_motions[destination] = (position, height, now, brace)
            if moved_mirrors:
                if source in self.mirror_motions:
                    self.mirror_motions[destination] = self.mirror_motions.pop(source)
                self.device_reactions.cancel_pending("mirror", source, now)
            elif destination in game.level.plates:
                was_pressed = float(game.plate_pressed(destination, previous))
                self.plate_motions.setdefault(destination, (was_pressed, was_pressed, now, 0))
                contact = brace + (1 - brace) * RUBBLE_CONTACT
                self.plate_delays[destination] = (now + PUSH_SECONDS * contact, was_pressed)
            self.push_target = destination
            self.device_reactions.cancel_pending("slide", source, now)
            self.device_reactions.start("slide", destination, now + PUSH_SECONDS * PUSH_SETTLE,
                                        directions=crosswise(*DIRECTIONS[action]))
            self.audio.cancel("foot", "carry")
            self.audio.cue("mirror_push" if moved_mirrors else "rubble", now + PUSH_SECONDS * brace, destination,
                           key="push", priority=2)
        seconds = PUSH_SECONDS if brace is not None else WALK_SECONDS
        self.move_player(previous.player, game.state.player, action, seconds, push_brace=brace)
        if game.state.cleared and game.level.id != PRACTICE_ID:
            self.exit_landed_at = self.motion[2] + seconds
            if game.level.id == "stage_08":
                for kind, cells, beat in (("trap", game.state.installed, 0),
                                          ("seal", game.state.replay_workers.values(), 1),
                                          ("gate", game.level.paint_gates, 2)):
                    for cell in cells:
                        self.device_reactions.start(kind, cell, self.exit_landed_at + beat * PALACE_BEAT_SECONDS)
        if self.foot_contact:
            self.audio.play_step(self.foot_contact[2], game.state.carrying)

    def movement_in_progress(self, now):
        return self.motion is not None and now < self.motion[2] + self.move_seconds

    def pushing_in_direction(self, game, direction):
        return (self.push_brace is not None and direction == self.facing
                and (self.push_target in game.state.rubble or self.push_target in game.state.movable_mirrors))

    def apply_board_action(self, game, action, *, continuing_push=False):
        self.queued_push = None
        direction = PUSH_ACTIONS.get(action, action)
        if self.pushing_in_direction(game, direction) and self.movement_in_progress(self.now()):
            self.queued_push = action
            return False

        if direction in DIRECTIONS:
            self.next_held_move = self.now() + WALK_SECONDS
        previous = game.state
        changed = game.act(action)
        if changed:
            self.bump_at = None
            if direction in DIRECTIONS:
                self.animate_move(game, previous, direction, continuing_push=continuing_push)
            self.animate_devices(game, previous)
        elif action == "interact":
            self.chute_feedback.blocked(game, self.now())
            self.audio.play_ui("ui_error", cooldown=.25)
        elif direction in DIRECTIONS and not game.state.cleared and not game.failed:
            self.facing = direction
            self.bump_at = self.now()
            self.audio.play_ui("bump", cooldown=.24)
        return changed

    def flush_push(self, game):
        if self.queued_push is not None and not self.movement_in_progress(self.now()):
            return self.apply_board_action(game, self.queued_push, continuing_push=True)
        return False

    def repeat_board_move(self, game, direction):
        now = self.now()
        if now < self.next_held_move or self.movement_in_progress(now):
            return False
        return self.apply_board_action(game, direction, continuing_push=self.pushing_in_direction(game, direction))

    def start_worker_action(self, game, previous, kind, target, now, *, seconds=None, grip_side=1):
        old = self.worker_action
        initial_scale = 0
        if (old and old.target == target and old.kind in ("pickup", "assemble")
                and old.after_item == previous.carrying):
            initial_scale = old.lift_from_floor(now)
        action = WorkerAction(kind, previous.player, target, previous.carrying,
                              game.state.carrying, now, seconds if seconds is not None else WORK_SECONDS[kind],
                              initial_scale, grip_side)
        self.carry_handoff = None
        self.worker_action = action
        self.idle_since = now + action.seconds
        if action.direction:
            self.facing = action.direction
        elif kind == "lever":
            self.facing = "down"
        if kind == "drop" and target in game.level.plates and not game.plate_pressed(target, previous):
            self.plate_motions.setdefault(target, (0, 0, now, 0))
            self.plate_delays[target] = (now + action.contact * action.seconds, 0)

    def current_worker_action(self, game, now):
        action = self.worker_action
        if action and action.origin == game.state.player and action.progress(now) < 1:
            return action
        return None

    def push_progress(self, now):
        if self.motion and self.push_target is not None:
            return min(1, max(0, (now - self.motion[2]) / self.move_seconds))
        return None

    def worker_foot_offset(self, board, now):
        """몸을 싣는 동안 받침발을 진행 방향으로 반 걸음 당긴다."""
        progress = self.push_progress(now)
        if progress is None:
            return 0, 0
        dx, dy = DIRECTIONS[self.facing]
        x, y = board.screen((dx, dy))
        ox, oy = board.screen((0, 0))
        reach = smooth(progress / .21) * (1 - smooth((progress - .72) / .28))
        distance = .16 * reach
        return (x - ox) * distance, (y - oy) * distance

    def character_pose(self, game, board, feet, now, body_size):
        walk = "idle"
        stride = 0
        if self.motion:
            phase = max(0, min(1, (now - self.motion[2]) / self.move_seconds))
            if .10 <= phase < .91:
                walk = "walk_a" if self.step_side > 0 else "walk_b"
            stride = self.step_side * phase
        push = self.push_progress(now)
        action = self.current_worker_action(game, now)
        tired = self.fatigue(game)
        idle_age = max(0, now - self.idle_since) if not tired and self.motion is None else None
        pose = sample_pose(self.facing, body_size, self.worker_height(tired, now),
                           walk, game.state.carrying, action, now, push=push,
                           push_brace=self.push_brace or 0., stride=stride, idle_age=idle_age)
        if self.bump_at is not None:
            age = (now - self.bump_at) / .18
            if age >= 1:
                self.bump_at = None
            elif age >= 0:
                dx, dy = DIRECTIONS[self.facing]
                lean = body_size * .075 * sin(pi * age)
                offset = (dx * lean, -dy * lean)
                return replace(pose, shift=tuple(a + b for a, b in zip(pose.shift, offset)),
                               grip=tuple(a + b for a, b in zip(pose.grip, offset)), split_layers=True)
        if push is not None and action is None:
            target = self.push_target
            mirror = target in game.state.movable_mirrors
            position = self.mirror_position(target, now) if mirror else self.rubble_pose(game, target, now)[0]
            sx, sy = board.screen(position)
            map_x, map_y = DIRECTIONS[self.facing]
            bx, by = board.screen((0, 0))
            tx, ty = board.screen((map_x, map_y))
            length = hypot(tx - bx, ty - by)
            side = board.half_width * .69
            contact = (sx - (tx - bx) / length * side, sy - (ty - by) / length * side)
            grip = 1 - smooth((push - .71) / .29)
            if self.push_brace:
                grip *= smooth((push + .04) / (self.push_brace + .04))
            return pose.reach_toward(feet, contact, grip, body_size)
        if action and action.kind == "lever":
            x, y = board.screen(action.target)
            _, reach = action.reaches(now)
            throw = smooth((action.progress(now) - .49) / .22)
            handle = (x, y + body_size * .32 * (2 * throw - 1))
            pose = pose.reach_toward(feet, handle, reach, body_size)
        elif action and action.kind in ("deliver", "assemble"):
            edge = tuple(a + (b - a) * .57 for a, b in zip(action.origin, action.target))
            x, y = board.screen(edge)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y + body_size * .03), reach, body_size)
        elif action and action.kind == "rotate":
            axis = mirror_axis(self.mirror_rotation(game, action.target, now))
            grip = tuple(a + b * action.grip_side * .30 for a, b in zip(action.target, axis))
            x, y = board.screen(grip)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y), reach, body_size)
        elif action and action.kind == "send_bone":
            x, y = board.screen(action.target)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y), reach, body_size)
        if action is None and self.carry_handoff and pose.item == self.carry_handoff.item:
            pose = replace(pose, item_floor_scale=self.carry_handoff.remaining(now))
        return pose

    def worker_item_target(self, game, now):
        action = self.current_worker_action(game, now)
        if action:
            return action.target
        if self.carry_handoff and self.carry_handoff.remaining(now):
            return self.carry_handoff.target
        return game.state.player

    def item_is_in_hands(self, game, pos, now):
        action = self.current_worker_action(game, now)
        return action and action.kind == "drop" and action.target == pos and action.progress(now) < action.contact

    def practice_bone_lift(self, pos, now):
        if self.practice_bone_fall is None or pos != self.practice_bone_fall[0]:
            return 0.0
        elapsed = max(0, now - self.practice_bone_fall[1])
        return .85 * (1 - min(1, elapsed / .30) ** 2)

    def draw_deployed_guard(self, stage_id, x, y, height, *, opacity=1, tint=None, age=None):
        design_stage = stage_id if stage_id in FIT_TOLERANCES else "stage_02"
        if age is not None and 0 <= age < DEPLOY_MOTION_SECONDS:
            animation_stage = "stage_07" if stage_id == "stage_07" else design_stage
            draw_deployment_frame(self, animation_stage, (x, y), height, age, opacity, tint)
            return
        design = assembly_design(design_stage)
        draw_finished_guard(self, design, SUMMON_SECONDS, foot=(x, y), scale=height / design.height,
                            opacity=opacity, tint=tint)

    def bench_shows_bones(self, game, pos, now):
        if not self.work_feedback.contacted(pos, "assemble", now):
            return True
        return pos in game.state.bench_bones and self.work_feedback.contacted(pos, "deliver", now)

    def draw_push_scrape(self, board, pos, position, now):
        motion = self.push_motions.get(pos)
        if motion:
            start, _, began, brace = motion
            progress = push_slide_phase((now - began) / PUSH_SECONDS, brace)
            if progress > 0:
                push_scrape(board, start, pos, position, progress)

    def draw_gate_dust(self, board, pos, now):
        motion = self.gate_motions.get(pos)
        if motion is None:
            return
        start, end, began, duration = motion
        age = now - (began + duration * .85)
        if duration and 0 <= age < .26:
            x, y = board.screen(pos)
            dust(x, y - board.half_height * .14, age / .26, size=.84 if end < start else .63)

    def draw_plate_contact(self, board, pos, now):
        start, end, began, duration = self.plate_motions[pos]
        age = now - (began + duration * .75)
        if duration and end > start and 0 <= age < .24:
            x, y = board.screen(pos)
            radius = min(24, board.half_width * .42) + age * 32
            ring(x, y - board.half_height * .22, radius, TEAL, 94 * (1 - age / .24))

    def draw_foot_contact(self, board, now):
        if self.foot_contact is None:
            return
        start, end, began = self.foot_contact
        age = now - began
        if 0 <= age < .22:
            x, y = board.screen(end)
            sx, sy = board.screen(start)
            length = max(1, hypot(x - sx, y - sy))
            dx, dy = (x - sx) / length, (y - sy) / length
            dust(x - dx * 7, y - dy * 5 - board.half_height * .15, age / .22,
                 direction=(-dx, -dy), size=.40)

    def plate_pressure(self, game, pos, now):
        target = float(game.plate_pressed(pos))
        motion = self.plate_motions.get(pos)
        delayed = self.plate_delays.get(pos)
        if delayed:
            until, previous = delayed
            if now < until:
                target = previous
            else:
                self.plate_delays.pop(pos)
                self.device_progress(self.plate_motions, pos, target, until, PLATE_SECONDS)
        amount = self.device_progress(self.plate_motions, pos, target, now, PLATE_SECONDS)
        if motion and motion[1] < target:
            _, _, began, duration = self.plate_motions[pos]
            self.device_reactions.start("plate", pos, began + duration * .75)
        return amount

    def text(self, x, y, value, size=18, color=INK):
        font = self.fonts[size]
        if len(color) == 3:
            font.draw(x, y, str(value), color)
            return

        red, green, blue, alpha = color
        surface = p.TTF_RenderUTF8_Blended(font.font, str(value).encode("utf-8"), p.SDL_Color(red, green, blue, 255))
        if not surface:
            return
        try:
            texture = p.SDL_CreateTextureFromSurface(p.renderer, surface)
        finally:
            p.SDL_FreeSurface(surface)
        if texture:
            image = p.Image(texture)
            p.SDL_SetTextureAlphaMod(texture, alpha)
            image.draw(x + image.w / 2, y)

    def text_width(self, value, size):
        width = ctypes.c_int()
        p.TTF_SizeUTF8(self.fonts[size].font, str(value).encode("utf-8"), ctypes.byref(width), None)
        return width.value

    def centered(self, x, y, value, size=18, color=INK):
        self.text(x - self.text_width(value, size) / 2, y, value, size, color)

    def wrapped(self, x, y, value, width=300, size=16, color=MUTED):
        """UTF-8 실제 글꼴 폭을 기준으로 안내문을 줄바꿈한다."""
        current = ""
        for character in value:
            if current and self.text_width(current + character, size) > width:
                self.text(x, y, current, size, color)
                current = ""
                y -= size + 9
            current += character
        if current:
            self.text(x, y, current, size, color)
        return y

    def hud_item(self, kind, x, y):
        self.topdown_art.draw(TOPDOWN_ITEMS[kind], x, y + 11, 24)

    def draw_worker_completion(self, x, y, elapsed):
        phase = min(1, elapsed / .43)
        reach = sin(pi * phase)
        self.topdown_art.draw("worker_down_idle", x, y + 24, 52, height_scale=1 - reach * .12)
        if phase < 1:
            for side in (-1, 1):
                dust(x + side * (9 + reach * 12), y + 24, phase, direction=(side, 0), size=.65)

    def pick_cell(self, game, x, y):
        """UI는 제외하고 앞에 그려진 물체부터 검사한 뒤 바닥 칸을 고른다."""
        if not BOARD_BOTTOM < y < BOARD_TOP:
            return None
        if game.level.id == PRACTICE_ID:
            left, bottom, right, top = GUIDE_BOUNDS
            if left <= x <= right and bottom <= y <= top:
                return None
        left, bottom, right, top = TUTORIAL_PANEL
        if self.tutorial_visible and self.tutorial.instruction and left <= x <= right and bottom <= y <= top:
            return None
        if self.action_badge_bounds:
            left, bottom, right, top = self.action_badge_bounds
            if left <= x <= right and bottom - 9 <= y <= top:
                return None
        section = self.work_section(game)
        if section and self.room_camera.game is game:
            section = self.room_camera.section
        tile = self.play_projection(game).pick(x, y)
        if section and tile not in section.floor:
            return None
        for pos, (left, bottom, right, top) in reversed(self.hit_regions):
            if section and pos not in section.floor:
                continue
            if left <= x < right and bottom <= y < top:
                return pos
        return tile

    def hover_device_hint(self, game, details, *, avoid=(), visible=None):
        if not self.mouse_position or game.failed or game.state.cleared or game.level.id == PRACTICE_ID:
            return
        hovered = self.pick_cell(game, *self.mouse_position)
        if hovered not in details or (visible is not None and hovered not in visible):
            return
        label, color = details[hovered]
        width = self.text_width(label, 18) + 24
        height = 34
        x, y = self.mouse_position

        def fit(left, bottom):
            return (max(32, min(left, WIDTH - 32 - width)),
                    max(BOARD_BOTTOM + 4, min(bottom, BOARD_TOP - height - 4)))

        left, bottom = fit(x + 18, y + 22)
        if avoid:
            def overlap(point):
                a, b = point
                return sum(max(0, min(a + width, r) - max(a, l)) * max(0, min(b + height, t) - max(b, d))
                           for l, d, r, t in avoid)

            left, bottom = min((left, bottom), fit(x - width - 18, y + 22),
                               fit(x + 18, y - height - 22), fit(x - width - 18, y - height - 22),
                               key=overlap)
        box(left, bottom, left + width, bottom + height, (20, 32, 36))
        box(left, bottom, left + width, bottom + height, color, filled=False)
        self.text(left + 12, bottom + height - 18, label, 18, color)

    def interaction_markers(self, game, projection, *, visible=None):
        """작업 대상은 금색 표식, 현재 실행 가능한 행동은 E로 표시한다."""
        level, state = game.level, game.state
        self.interaction_regions = {}
        self.interaction_hint = None
        if state.cleared or game.failed:
            return
        ready_target = game.interaction_target()
        pointed = self.pick_cell(game, *self.mouse_position) if self.mouse_position else None
        solid_devices = level.solid_devices | state.movable_mirrors
        targets = {pos: "함정 설치" for pos in level.traps - state.installed}
        targets.update({pos: "병사 배치" for pos in level.posts - state.soldiers})
        targets.update({pos: "해골 병사 조립" for pos in level.benches})
        targets.update({pos: "뼈 투입구" for pos in level.chutes})
        mirrors = mirror_cells(level, state) - level.inspection_mirrors
        targets.update({pos: "이동 거울 · 방향키로 밀기" if pos in state.movable_mirrors else "거울 회전"
                        for pos in mirrors})
        targets.update({pos: "인부 회수" if pos in state.workers else "인부 배치"
                        for pos in level.jobs - level.echo_links.keys()})
        targets.update({pos: "발걸음 기록" for pos in level.echo_links})
        if not state.active:
            targets.update({pos: "레버 가동" for pos in level.floor_levers})
        targets.update({pos: ITEM_NAMES[kind] for pos, kind in state.items.items()})
        badge = (self.action_badge_bounds,) if self.action_badge_bounds is not None else ()
        for pos in sorted(targets, key=lambda cell: (sum(cell), cell)):
            if visible is not None and pos not in visible and pos not in (ready_target, pointed):
                continue
            # 탑다운 기록 발판의 표시등을 금색 표식으로 가리지 않는다.
            if pos in level.echo_links:
                continue
            sx, sy = projection.screen(pos)
            y = min(sy + 23, BOARD_TOP - 15)
            if pos in mirrors:
                sx += projection.half_width * .70
            if pos == state.player and self.action_badge_bounds:
                sx = self.action_badge_bounds[2] + 18
                y = self.action_badge_bounds[1] + 22
            original_y = y
            # 겹치는 표식은 위아래로 나누고 연결선을 남긴다.
            for offset in (0, 28, -28, 56, -56, 84, -84, 112, -112):
                candidate = original_y + offset
                if not BOARD_BOTTOM + 15 < candidate < BOARD_TOP - 12:
                    continue
                if all(sx + 12 <= left or sx - 12 >= right
                       or candidate + 12 <= bottom or candidate - 12 >= upper
                       for left, bottom, right, upper in (
                           *self.interaction_regions.values(), *badge)):
                    y = candidate
                    break
            if y != original_y:
                line(sx, original_y, sx, y, GOLD)
            ready = pos == ready_target
            on_marker = (self.mouse_position is not None
                         and abs(self.mouse_position[0] - sx) <= 12
                         and abs(self.mouse_position[1] - y) <= 12)
            if ready:
                box(sx - 11, y - 11, sx + 11, y + 11, (24, 35, 40))
                box(sx - 11, y - 11, sx + 11, y + 11, TEAL, filled=False)
                self.text(sx - 5, y, "E", 16, TEAL)
            elif pos == pointed or on_marker:
                diamond(sx, y, 9, 9, (24, 35, 40), GOLD)
                diamond(sx, y, 3, 3, GOLD)
            else:
                diamond(sx, y, 5, 5, (51, 43, 34), (150, 125, 87))
            rect = (sx - 12, y - 12, sx + 12, y + 12)
            self.interaction_regions[pos] = rect
            self.hit_regions.append((pos, rect))
        hovered = self.pick_cell(game, *self.mouse_position) if self.mouse_position else None
        if hovered in targets and hovered != state.player:
            if hovered in solid_devices:
                self.interaction_hint = f"{targets[hovered]} · 옆 칸에서 E"
            elif level.id == "stage_01" and hovered not in state.items:
                self.interaction_hint = f"상호작용 대상: {targets[hovered]} · 해당 칸에서 E"
            else:
                self.interaction_hint = targets[hovered]

    def board(self, game):
        now = self.now()
        progress = None
        if self.skip_fog_until is not None:
            if now < self.skip_fog_until:
                progress = 1 - (self.skip_fog_until - now) / SKIP_FOG_SECONDS
            else:
                self.skip_fog_until = None
        self._draw_board(game, now, fog_progress=progress)

    def skip_entry(self):
        camera = self.entry_camera
        now = self.now()
        if camera.section:
            remaining = 1 - camera.fog_progress(now - camera.started)
            self.skip_fog_until = now + remaining * SKIP_FOG_SECONDS
        self.entry_camera = None

    def draw_blueprint_opening(self, game, gesture):
        self.draw_room_backdrop(game)
        return self._draw_board(game, self.now(), blueprint_gesture=gesture)

    def draw_blueprint_room(self, game, board):
        """도면과 같은 눈금으로 방을 보여주고 배선과 차단 표시는 생략한다."""
        box(0, 0, WIDTH, HEIGHT, room_background(scene_for(game.level)))
        section = self.work_section(game)
        self._draw_board(game, self.now(), preview=board, preview_section=section)

    def _draw_board(self, game, now, *, preview=None, preview_section=None, blueprint_gesture=None,
                    fog_progress=None, scenery_focus=0., prepare_fog=False):
        level, state = game.level, game.state
        if self.mirror_game is not game:
            self.mirror_game, self.mirror_motions = game, {}
        mirrors = mirror_cells(level, state)
        mirror_positions = {pos: self.mirror_position(pos, now) for pos in mirrors}
        mirror_rotations = {pos: self.mirror_rotation(game, pos, now) for pos in mirrors}
        rubble_positions = {self.rubble_pose(game, pos, now)[0] for pos in state.rubble}
        rubble_contacts = []
        beam_segments, powered_receivers = trace_display_magic(
            level, state, mirror_rotations, mirrors=mirror_positions, rubble=rubble_positions,
            rubble_contacts=rubble_contacts)
        logical_power = trace_magic(level, state)[1]
        gate_statuses = {pos: game.gate_status(pos, state, powered_receivers=logical_power)
                         for pos in level.gates}
        if self.gate_game is not game:
            if self.gate_game is not None:
                self.device_reactions = DeviceReactions()
            self.reset_gates()
            self.reset_plates()
            self.gate_game = game
            self.room_debris = RoomDebris(game, now)
            self.room_atmosphere = RoomAtmosphere(level, now, self.field_art)
        for receiver in self.receiver_feedback.observe(game, powered_receivers, now):
            self.device_reactions.start("mana", receiver, now)
        gate_openings = {}
        self.plate_depths = {pos: self.plate_pressure(game, pos, now) for pos in level.plates}
        for pos, control in level.gates.items():
            opening = float(gate_statuses[pos] != "closed")
            if control in level.receivers:
                opening = float(control in powered_receivers or gate_statuses[pos] == "held")
            if gate_statuses[pos] == "open" and control in self.plate_delays:
                # 블록이 발판에 닿기 전까지 격자의 표시 위치를 유지한다.
                opening = self.plate_delays[control][1]
            seconds = TIMED_GATE_SECONDS if control in level.timed_echoes else GATE_SECONDS
            gate_openings[pos] = self.gate_opening(pos, opening, now, seconds=seconds)
        if game.level.id == "stage_08" and state.cleared and self.exit_landed_at is not None:
            pulse = palace_pulse(now - self.exit_landed_at, 2)
            for pos in level.paint_gates:
                gate_openings[pos] += (.82 - gate_openings[pos]) * pulse
        if self.topdown_art is None:
            self.topdown_art = TopDownArt()
        section = self.work_section(game) if preview is None else preview_section
        reveals = ()
        if preview is not None:
            board = preview
        elif section:
            footfall = self.foot_contact[2] if self.foot_contact else None
            if self.motion and self.push_brace is not None:
                footfall = self.motion[2] + self.move_seconds
            board, reveals = self.room_camera.update(game, section, now, footfall=footfall)
        else:
            board = self.projection(level)
        def paint(projection, region, is_preview):
            paper = draw_topdown_board(
                self, game, projection, now, beam_segments, powered_receivers,
                mirror_rotations, mirror_positions, gate_statuses, gate_openings, rubble_contacts,
                preview=is_preview, blueprint_gesture=blueprint_gesture, section=region,
                reveals=reveals if region else (), scenery_focus=scenery_focus)
            if is_preview and fog_progress is not None and level.paint_plates:
                visible = (region.floor | (region.walls & game.known_conduits)) if region else None
                self.draw_circuits(game, projection, visible=visible)
            return paper

        if fog_progress is None or not section or fog_progress >= 1:
            return paint(board, section, preview is not None)

        def draw_explored():
            self.draw_room_backdrop(game)
            paint(board, section, preview is not None)

        if prepare_fog:
            # 전경이 움직이기 전에 탐색 시야의 텍스처와 조명을 준비한다.
            self.entry_fog.draw(0, draw_explored)
        full = TopDownBoard.fit(level.width, level.height, level.walls)
        paint(replace(full, camera_pose=(*board.origin, board.cell_size)), None, True)
        if fog_progress <= 0 and preview is not None:
            return
        self.entry_fog.draw(smooth(fog_progress), draw_explored)

    def coordinate_overlay(self, level, projection, *, visible=None):
        """벽과 물체 위에도 데이터의 (열, 행) 좌표를 표시한다."""
        for y in range(level.height):
            for x in range(level.width):
                if visible is not None and (x, y) not in visible:
                    continue
                sx, sy = projection.screen((x, y))
                label = f"({x},{y})"
                width = len(label) * 8 + 6
                box(sx - width / 2, sy, sx + width / 2, sy + 18, (19, 27, 32))
                self.text(sx - width / 2 + 3, sy + 9, label, 13, GOLD)

    def update_tutorial(self, game):
        self.tutorial = hint = first_room_hint(game)
        if hint is None or hint.complete:
            self.tutorial_phase = None
            self.tutorial_visible = False
            return
        if self.tutorial_hidden:
            self.tutorial_visible = False
            return

        now = self.now()
        phase = (game, hint.step, hint.title)
        if self.tutorial_phase != phase:
            self.tutorial_phase = phase
            self.tutorial_started_at = now
        self.tutorial_visible = hint.persistent or now - self.tutorial_started_at < TUTORIAL_SECONDS

    def tutorial_overlay(self, game):
        if not self.tutorial_visible:
            return
        hint = self.tutorial
        if hint.opening_dialogue and self.now() - self.tutorial_started_at < 8:
            bevel(TUTORIAL_PANEL, HUD_FILL, HUD_EDGE)
            self.text(52, 776, "수리공", 18, GOLD)
            for index, line_text in enumerate(hint.opening_dialogue):
                self.text(52, 732 - index * 42, line_text, 22, INK)
            return
        if hint.target is not None:
            projection = self.play_projection(game)
            sx, sy = projection.screen(hint.target)
            color = TEAL if game.state.player == hint.target else GOLD
            for inset in (3, 5):
                self.tile_outline(sx, sy, projection.half_width - inset,
                                  int(projection.half_height) - inset // 2, color)
            # 이름표를 가리켜도 같은 목표 칸으로 판정한다.
            label_y = sy - 46
            half_width = self.text_width(hint.target_label, 22) / 2 + 14
            left, right = sx - half_width, sx + half_width
            if self.action_badge_bounds:
                badge_left, badge_bottom, badge_right, badge_top = self.action_badge_bounds
                if (left < badge_right and right > badge_left
                        and label_y - 16 < badge_top and label_y + 16 > badge_bottom - 9):
                    label_y = sy + 46
            bounds = (left, label_y - 16, right, label_y + 16)
            box(*bounds, (25, 40, 42))
            box(*bounds, color, filled=False)
            self.centered(sx, label_y, hint.target_label, 22, color)
            self.hit_regions.append((hint.target, bounds))
        if not hint.instruction:
            return
        bevel(TUTORIAL_PANEL, HUD_FILL, HUD_EDGE)
        self.text(52, 786, "첫 근무 안내", 22, GOLD)
        self.text(344, 786, f"{hint.step} / 5", 22, TEAL)
        self.text(52, 748, hint.title, 32, INK)
        y = 707
        for instruction in hint.instruction.splitlines():
            y = self.wrapped(52, y, instruction, width=348, size=26, color=INK) - 35

    def exit_route_available(self, game):
        if self.exit_route_key is not game.state:
            self.exit_route_key = game.state
            self.exit_route_open = find_path(game, game.level.exit) is not None
        return self.exit_route_open

    def play_context(self, game):
        """현재 입력에 바로 필요한 안내를 오래된 피드백보다 먼저 표시한다."""
        if game.failed:
            return game.context_action(), RED
        if game.state.cleared:
            return "", MUTED
        if game.state.recording:
            return game.context_action(), GOLD
        context = game.context_action()
        if game.can_interact():
            if self.tutorial_visible and self.tutorial.target == game.state.player:
                return "", MUTED
            return context, TEAL
        exit_cell = game.level.exit
        px, py = game.state.player
        near_exit = abs(px - exit_cell[0]) + abs(py - exit_cell[1]) <= 1
        hover_exit = self.mouse_position and self.pick_cell(game, *self.mouse_position) == exit_cell
        if near_exit or hover_exit:
            requirements = game.exit_requirements()
            if requirements:
                return "출구  |  " + " · ".join(requirements), GOLD
            if not self.exit_route_available(game):
                return "출구  |  현재 복귀 경로가 막혀 있습니다", GOLD
            return "출구  |  복귀 가능", TEAL
        if self.interaction_hint:
            return self.interaction_hint, GOLD
        if context != INTERACTION_HELP:
            return context, INK
        if game.message != INTERACTION_HELP and not game.message.startswith("한 칸 이동했습니다."):
            return game.message, INK
        return "", MUTED

    def play_header(self, game, index, total):
        level, state = game.level, game.state
        top, bottom = HEIGHT - 20, HEIGHT - 84
        label_y, value_y = top - 17, bottom + 18
        bevel((32, bottom, 420, top), HUD_FILL, HUD_EDGE)
        box(42, bottom + 12, 45, top - 12, GOLD)
        section = room_section(level, state.player)
        label = f"{index + 1:02d} / {total:02d} 방"
        if section:
            label += f"  ·  {section.name}"
        self.text(62, label_y, label, 16, GOLD)
        self.text(62, value_y, level.title, 26, INK)

        if level.id == "stage_01":
            if game.failed:
                objective = "행동 소진"
            elif not state.active:
                objective = "레버로 가동" if level.traps <= state.installed else "가시 함정 수리"
            elif not game.ready_to_exit:
                objective = "빈손으로 복귀 준비" if state.carrying else "출구 배선 복구"
            else:
                objective = "출구로 복귀" if self.exit_route_available(game) else "복귀 경로 확인"
            right = WIDTH - 32
            if state.carrying:
                self.hud_item(state.carrying, right - 40, value_y + 6)
                right -= 76
            if not state.cleared:
                bevel((right - 230, bottom, right, top), HUD_FILL, HUD_EDGE)
                self.centered(right - 115, (bottom + top) / 2, objective, 22, TEAL if state.active else INK)
            return

        tasks = []
        if level.traps:
            tasks.extend((
                ("함정 설치", len(state.installed), len(level.traps)),
                ("함정 가동", len(level.traps) if state.active else 0, len(level.traps)),
            ))
        if level.posts:
            tasks.append(("병사 배치", len(state.soldiers), len(level.posts)))
        work_done = all(done == required for _, done, required in tasks)
        if game.state.cleared:
            return_text, return_color = "복귀 완료", TEAL
        elif game.failed:
            return_text, return_color = "행동 소진", RED
        elif not work_done:
            return_text, return_color = "작업 대기", MUTED
        elif not game.ready_to_exit:
            return_text, return_color = "복귀 준비", GOLD
        elif self.exit_route_available(game):
            return_text, return_color = "출구로 복귀", TEAL
        else:
            return_text, return_color = "경로 확인", GOLD

        task_width, return_width, carry_width = 144, 156, 178
        right = WIDTH - 32
        if state.carrying:
            bevel((right - carry_width, bottom, right, top), HUD_FILL, HUD_EDGE)
            self.text(right - carry_width + 18, label_y, "운반", 16, MUTED)
            self.text(right - carry_width + 18, value_y, ITEM_NAMES[state.carrying], 22, GOLD)
            self.hud_item(state.carrying, right - 34, bottom + 17)
            right -= carry_width + 12
        return_left = right - return_width
        bevel((return_left, bottom, right, top), HUD_FILL, HUD_EDGE)
        box(return_left + 10, bottom + 12, return_left + 13, top - 12, return_color)
        self.text(return_left + 23, label_y, "복귀", 16, MUTED)
        self.text(return_left + 23, value_y, return_text, 22, return_color)
        if not tasks:
            return
        task_right = return_left - 12
        left = task_right - task_width * len(tasks)
        bevel((left, bottom, task_right, top), HUD_FILL, HUD_EDGE)
        for column, (label, done, required) in enumerate(tasks):
            x = left + column * task_width
            if column:
                box(x, bottom + 12, x + 1, top - 12, HUD_EDGE)
            complete = done == required
            color = TEAL if complete else GOLD
            self.text(x + 18, label_y, label, 16, MUTED)
            self.text(x + 18, value_y, f"{done} / {required}", 26, TEAL if complete else INK)
            icon_x, icon_y = x + task_width - 27, bottom + 21
            diamond(icon_x, icon_y, 10, 10, HUD_FILL, color)
            if complete:
                line(icon_x - 4, icon_y, icon_x - 1, icon_y - 3, color)
                line(icon_x - 1, icon_y - 3, icon_x + 5, icon_y + 4, color)

    def play_status_panel(self, right, accent):
        bevel((32, STATUS_BOTTOM, right, STATUS_TOP), HUD_FILL, HUD_EDGE)
        box(42, STATUS_BOTTOM + 8, 45, STATUS_TOP - 8, accent)

    def play_footer(self, game):
        context, color = self.play_context(game)
        if not draw_worker_status(self, game, context, color) and context:
            self.play_status_panel(78 + self.text_width(context, 18), color)
            self.text(58, STATUS_Y, context, 18, color)
        if not game.state.cleared and game.level.has_inspection_devices:
            x, y = game.state.player
            dx, dy = DIRECTIONS[self.facing]
            button = LOOK_MIRROR if (x + dx, y + dy) in game.level.inspection_mirrors else LOOK_ENTER
            draw_inspection_button(self, button, self.mouse_position, active=not game.failed)
        self.text(WIDTH - 32 - self.text_width("Esc  메뉴", 16), 27, "Esc  메뉴", 16, MUTED)
        if self.show_coordinates:
            self.text(32, 27, "F2 좌표 · x 오른쪽 / y 아래", 16, MUTED)

    def draw_circuits(self, game, board, *, visible=None):
        draw_conduit_marks(game, board, visible=visible)
        self.circuit_feedback.draw(game, board, self.field_art, self.now(), visible=visible)
        if self.conduit_glow:
            wall, began = self.conduit_glow
            phase = (self.now() - began) / .48
            if phase >= 1:
                self.conduit_glow = None
            elif visible is None or wall in visible:
                x, y = board.screen(wall)
                ring(x, y, board.cell_size * (.17 + .38 * smooth(phase)), GOLD, 220 * (1 - phase))

    def blueprint_conditions(self, game):
        level, wires = game.level, game.state.wires
        used = sum(wire.length for wire in wires)
        length = f"도선 {used}/{level.wire_limit}칸" if level.wire_limit is not None else f"도선 {used}칸"
        details = f"{length} · 배선 {len(wires)}/{level.wire_slots}개"
        if level.wire_slots > 1:
            details += " · 겹침 금지"
        title = "배선 조건"
        left, bottom, top = 32, BOARD_TOP + 8, BOARD_TOP + 42
        text_x, y = left + 18, (bottom + top) // 2
        divider = text_x + self.text_width(title, 18) + 10
        details_x = divider + 11
        right = details_x + self.text_width(details, 16) + 14
        bevel((left, bottom, right, top), HUD_FILL, HUD_EDGE)
        box(divider, bottom + 8, divider + 1, top - 8, HUD_EDGE)
        self.text(text_x, y, title, 18, GOLD)
        self.text(details_x, y, details, 16, INK)

    def blueprint_status(self, game):
        if (game.level.id == "stage_01" and not game.known_conduits
                and not game.state.wires and not game.wiring_draft):
            return
        self.blueprint_conditions(game)
        blocked = [(game.level.device_labels[wire.gate], stops[0]) for wire in game.state.wires
                   if (stops := wire_obstructions(game.level, game.state, wire))]
        if blocked:
            door, ((x, y), equipment) = blocked[0]
            notice = f"{door} 차단 / {y + 1}행 {x + 1}열 {equipment}"
        elif game.state.wires:
            notice = "배선 연결됨"
        else:
            notice = "미연결"
        color = RED if blocked else TEAL if game.blueprint_complete(game.state) else GOLD
        if game.state.previous_wires is not None:
            notice += " · Z 적용 취소"
        if game.wiring_draft is not None:
            notice += " · 초안 보관 중"
        label = f"B  마력 배선   |   {notice}"
        right = WIDTH - 32
        left = right - self.text_width(label, 18) - 37
        bevel((left, BOARD_TOP + 8, right, BOARD_TOP + 42), HUD_FILL, HUD_EDGE)
        self.text(left + 18, BOARD_TOP + 25, label, 18, color)

    @staticmethod
    def inspection_target(game, target):
        level, state = game.level, game.state
        selected = None
        if target in level.receivers:
            selected = ("receiver", target)
        elif target in level.gates and level.gates[target] in level.receivers:
            selected = ("receiver", level.gates[target])
        else:
            for origin, pos in state.replay_workers.items():
                echo = state.echo
                current = echo.position if echo and echo.origin == origin else pos
                if target == current or target == origin:
                    selected = ("worker", origin)
                    break
        return selected

    def inspect_cell(self, game, target):
        selected = self.inspection_target(game, target)
        self.inspected = None if selected == self.inspected else selected

    def draw_inspection(self, game):
        level, state = game.level, game.state
        section = self.work_section(game)
        if section and self.inspected:
            kind, origin = self.inspected
            pos = state.replay_workers.get(origin, origin) if kind == "worker" else origin
            if pos not in section.floor:
                self.inspected = None
        if not self.inspected:
            if self.mouse_position and (level.receivers or state.replay_workers):
                target = self.inspection_target(game, self.pick_cell(game, *self.mouse_position))
                if target:
                    label = "연결된 문 확인" if target[0] == "receiver" else "인부 발걸음 확인"
                    self.text(32, 27 if not self.show_coordinates else 108, f"우클릭  {label}", 16, MUTED)
            return
        kind, origin = self.inspected
        if kind == "receiver":
            gate = next(gate for gate, control in level.gates.items() if control == origin)
            powered = origin in trace_magic(level, state)[1]
            title = f"마력 수신기  {level.device_labels[origin]}"
            status = "빛 수신 중" if powered else "빛 수신 대기"
            gate_status = {"open": "열림", "held": "닫힘 대기", "closed": "닫힘"}[game.gate_status(gate)]
            detail, color = f"연결문 {gate_status}", TEAL if powered else GOLD
        else:
            echo = state.echo
            active = echo and echo.origin == origin
            direction = echo.remaining[0] if active and echo.remaining else None
            detail = (f"{len(echo.remaining)}걸음 남음" if direction else
                      "재생 완료" if origin in state.recorded_stations else
                      "기록 대기")
            pos = echo.position if active else state.replay_workers[origin]
            board = self.play_projection(game)
            self.tile_outline(*board.screen(pos), board.half_width - 4, int(board.half_height) - 4, GOLD)
            if state.recording and state.recording.origin == origin:
                return
            pose = self.echo_motion.pose(game, self.now()) if active else None
            x, y = board.screen(pose[0] if pose else pos)
            half = max(62, self.text_width(detail, 16) / 2 + (26 if direction else 16))
            center = round(max(half + 16, min(WIDTH - half - 16, x)))
            gap = max(30, board.half_width * .65)
            below = y + gap + 38 > HEIGHT - 94
            edge = round(y - gap if below else y + gap)
            bottom = edge - 34 if below else edge
            bevel((round(center - half), bottom, round(center + half), bottom + 34), HUD_FILL, GOLD)
            line(center, edge, center, edge + (7 if below else -7), GOLD)
            if direction:
                draw_direction_arrow(center - half + 19, bottom + 17, direction, GOLD)
            self.centered(center + (12 if direction else 0), bottom + 17, detail, 16, INK)
            return
        bevel((32, 682, 278, 832), HUD_FILL, HUD_EDGE)
        box(42, 698, 45, 816, color)
        self.text(58, 804, title, 22, INK)
        self.text(58, 770, status, 18, color)
        self.text(58, 742, detail, 18, INK)
        self.text(58, 708, "우클릭  고정 해제", 16, MUTED)

    def draw_room_backdrop(self, game):
        box(0, 0, WIDTH, HEIGHT, room_background(scene_for(game.level)))

    def draw(self, game, index, total):
        self.update_tutorial(game)
        if self.entry_camera:
            camera = self.entry_camera
            elapsed = 0. if camera.first_frame else self.now() - camera.started
            if elapsed < camera.duration:
                board = camera.board(elapsed)
                focus = camera.scenery_focus(board.cell_size)

                def paint():
                    self.draw_room_backdrop(game)
                    self._draw_board(game, self.now(), preview=board, preview_section=camera.section,
                                     fog_progress=camera.fog_progress(elapsed), scenery_focus=focus,
                                     prepare_fog=camera.first_frame)

                texture = self.entry_target.render(self.entry_scale, paint) if self.entry_scale < 1 else None
                if texture:
                    p.SDL_RenderCopy(p.renderer, texture, None, None)
                else:
                    paint()
                camera.draw_arrival(board, game.level.start, elapsed)
                if camera.first_frame:
                    camera.started = self.now()
                    camera.first_frame = False
                return
            self.entry_camera = None
        self.draw_room_backdrop(game)
        self.board(game)
        if game.level.id == PRACTICE_ID:
            draw_guide(self, game)
            if game.level.has_inspection_devices and not game.state.cleared:
                draw_inspection_button(self, LOOK_ENTER, self.mouse_position)
            return
        if game.state.recording and game.state.replay_workers:
            section = self.work_section(game)
            worker = game.state.replay_workers.get(game.state.recording.origin)
            if not section or worker in section.floor:
                draw_recording_progress(game, self.play_projection(game), self.echo_motion, self.now())
        self.tutorial_overlay(game)
        self.play_header(game, index, total)
        self.play_footer(game)
        if not game.state.cleared and not self.tutorial_hidden:
            self.draw_inspection(game)


def run(levels, index=0, smoke_frames=None, *, show_title=True, progress=None, developer_mode=False):
    # 글꼴 오류는 SDL 창을 열기 전에 보고한다.
    font_path()
    p.open_canvas(WIDTH, HEIGHT, sync=True)
    view = None
    front_end = None
    music = None
    blueprint_editor = None
    inspection_look = None
    workbench = None
    trap_work = None
    try:
        if not p.window or not p.renderer:
            raise RuntimeError("SDL 게임 창 또는 렌더러를 만들 수 없습니다.")
        settings_menu = SettingsMenu()
        settings_open = False
        apply_display(settings_menu.values.display)
        view = View()
        front_end = FrontEnd(show_title)
        front_end.progress = progress
        front_end.levels = levels
        music = BackgroundMusic()
        settings_menu.values.apply_audio(music, view.audio, front_end.audio)
        play_menu = PlayMenu()
        feedback = StageFeedback()
        game = Game(levels[index])
        track_progress = False
        saved_clear = None
        session_visits = set()

        def begin_entry(*, resume=False, save_visit=False):
            room = game.level.id
            now = view.now()
            visited = room in session_visits or (progress is not None and room in progress.visited_rooms)
            if not visited and not resume and not game.state.cleared:
                section = view.work_section(game)
                board = section.board if section else view.projection(game.level)
                props, _, _ = room_props(scene_for(game.level))
                camera = EntryCamera(game, board, section, props, now)
                view.entry_camera = camera
            feedback.enter(game, now, duration=view.entry_camera.duration if view.entry_camera else 0)
            session_visits.add(room)
            if save_visit and progress:
                progress.visit(room)

        def enter_game(next_game):
            nonlocal game, inspection_look, workbench, trap_work
            game = next_game
            inspection_look = None
            workbench = None
            trap_work = None
            view.reset_player()
            view.hit_regions.clear()
            view.mouse_position = None
            view.inspected = None

        def select_room(new_index, *, resume=False, save_visit=False, snapshot=None):
            nonlocal index
            index = new_index
            level = snapshot.saved_layout(levels[index]) if snapshot else levels[index]
            enter_game(Game(level))
            if snapshot:
                snapshot.restore(game)
                view.facing = snapshot.facing
            begin_entry(resume=resume, save_visit=save_visit)

        def next_room():
            if game.level.id == PRACTICE_ID:
                select_room(0, save_visit=track_progress)
                return
            if index + 1 == len(levels):
                front_end.ending_return = "rooms" if feedback.replay else "title"
                feedback.replay = False
                front_end.activate("ending")
                return
            if feedback.replay:
                feedback.replay = False
                front_end.activate("rooms")
                return
            if game.level.id == "stage_04":
                front_end.activate("midpoint")
                return
            select_room(index + 1, save_visit=track_progress)

        def restart_room():
            nonlocal inspection_look, workbench, trap_work
            inspection_look = None
            workbench = None
            trap_work = None
            game.restart()
            feedback.enter(game, view.now(), duration=0)
            view.tutorial_phase = None
            view.reset_player()
            view.reset_gates()
            view.reset_plates()
            view.audio.play_ui("restart", cooldown=.30)

        def start_reset():
            nonlocal inspection_look, workbench, trap_work, restart_pressed_at
            previous = game.state
            if not game.reset_worker_recording():
                if restart_pressed_at is None:
                    restart_pressed_at = perf_counter()
                return
            inspection_look = workbench = trap_work = None
            if game.state is not previous:
                view.animate_devices(game, previous)
                view.audio.play_ui("restart", cooldown=.30)

        def enter_workbench(target):
            nonlocal workbench
            previous = game.state
            workbench = WorkbenchView.open(game, target)
            if game.state is not previous:
                view.animate_devices(game, previous)
            if workbench is None:
                return False
            view.mouse_position = None
            view.inspected = None
            view.audio.play_ui("ui_confirm")
            return True

        def leave_workbench():
            nonlocal workbench
            workbench = None
            view.audio.play_ui("ui_back")

        def enter_trap_work(operation, target):
            nonlocal trap_work
            if operation == "activate":
                trap_work = TrapLeverView(target)
            else:
                trap_work = open_spike_repair(game.level, target, cleared_rows=game.state.cleared_spike_rows.get(target))
            view.mouse_position = None
            view.inspected = None
            view.audio.play_ui("ui_confirm")
            return True

        def remember_spike_repair():
            if isinstance(trap_work, SpikeRepairView) and trap_work.diagnosed:
                game.state.cleared_spike_rows[trap_work.target] = trap_work.removed.copy()

        def leave_trap_work(*, play_sound=True):
            nonlocal trap_work
            remember_spike_repair()
            trap_work = None
            if play_sound:
                view.audio.play_ui("ui_back")

        def confirm_trap_work():
            remember_spike_repair()
            previous = game.state
            complete = game.activate_traps if isinstance(trap_work, TrapLeverView) else game.install_trap
            if complete(trap_work.target):
                trap_work.completed_at = view.now()
                view.animate_devices(game, previous)
                view.audio.play_ui("ui_confirm")

        def confirm_workbench():
            now = view.now()
            if not workbench.can_confirm(game, now):
                return
            if workbench.can_fit(game, now):
                if not workbench.design.bone_pile and workbench.fit_selected(now):
                    view.audio.play_ui("ui_confirm")
                return
            previous = game.state
            if game.act_at_workbench(workbench.target):
                workbench.finish(now)
                view.animate_devices(game, previous)

        def enter_inspection():
            nonlocal inspection_look
            if game.state.cleared or game.failed or not game.level.has_inspection_devices:
                return False
            inspection_look = RoomLook(view.facing)
            view.mouse_position = None
            view.inspected = None
            view.audio.play_ui("ui_confirm")
            return True

        def leave_inspection(*, play_sound=True):
            nonlocal inspection_look
            view.facing = inspection_look.direction
            if isinstance(game, PracticeGame):
                game.finish_inspection()
            if inspection_look.conduit_marked_at is not None:
                wall = game.level.conduit_ports[game.state.player]
                view.conduit_glow = (wall, view.now())
            inspection_look = None
            if play_sound:
                view.audio.play_ui("ui_back")

        def confirm_room_inspection():
            if inspection_look.turning:
                inspection_look.pending_confirm = True
                return False
            inspection_look.pending_confirm = False
            target = room_inspection_target(game, inspection_look)
            if target is None:
                return False
            if not target.ready:
                view.audio.play_ui("ui_error", cooldown=.25)
                return False
            if target.action in ("install", "activate"):
                return enter_trap_work(target.action, target.cell)
            previous = game.state
            if target.action == "conduit":
                changed = game.discover_conduit(inspection_look.direction)
            else:
                changed = game.rotate_inspection_mirror(target.cell)
            if changed:
                view.animate_devices(game, previous)
                view.audio.play_ui("ui_confirm")
                if target.action == "conduit" and game.level.id == "stage_01":
                    inspection_look.conduit_marked_at = view.now()
                    view.pending_conduit_mark = target.cell
                    return True
            return False

        wasd = {p.SDLK_w: "up", p.SDLK_s: "down", p.SDLK_a: "left", p.SDLK_d: "right"}
        held_moves = {}
        movement = {**wasd, p.SDLK_UP: "up", p.SDLK_DOWN: "down", p.SDLK_LEFT: "left", p.SDLK_RIGHT: "right"}
        actions = {
            **movement,
            p.SDLK_e: "interact", p.SDLK_SPACE: "interact",
        }
        stage_keys = {
            p.SDLK_1: 0, p.SDLK_2: 1, p.SDLK_3: 2,
            p.SDLK_4: 3, p.SDLK_5: 4, p.SDLK_6: 5, p.SDLK_7: 6, p.SDLK_8: 7,
        }
        play_keys = actions.keys() | stage_keys.keys() | {p.SDLK_b, p.SDLK_F2, p.SDLK_z, p.SDLK_BACKSPACE}
        entry_skip_keys = play_keys | {p.SDLK_f}
        restart_pressed_at = None
        running, frames = True, 0
        if not show_title:
            begin_entry()
        while running:
            if blueprint_editor is not None and (result := blueprint_editor.closing_result()) is not None:
                previous = game.state
                view.resume()
                game.wiring_draft = blueprint_editor.draft(game) if result == "cancel" else None
                if result == "apply" and game.apply_wiring(blueprint_editor.wires):
                    view.audio.play_ui("wire_commit")
                    view.animate_devices(game, previous)
                else:
                    view.audio.play_ui("paper_close")
                blueprint_editor = None
            if front_end.screen == "playing":
                play_menu.offer(game)
            screen_changed = workbench is not None and workbench.return_at is not None and view.now() >= workbench.return_at
            if screen_changed:
                workbench = None
            if (trap_work is not None and trap_work.completed_at is not None
                    and view.now() >= trap_work.completed_at + TRAP_RETURN_SECONDS):
                leave_trap_work(play_sound=False)
                screen_changed = True
            if (inspection_look is not None and inspection_look.conduit_marked_at is not None
                    and view.now() >= inspection_look.conduit_marked_at + CONDUIT_RIM_SECONDS):
                leave_inspection(play_sound=False)
            events = p.get_events()
            if inspection_look is not None:
                inspection_look.advance(view.now())
            if trap_work is not None and trap_work.advance(view.now()):
                confirm_trap_work()
            for event in events:
                if (view.entry_camera and not screen_changed and not play_menu.active
                        and front_end.screen == "playing"
                        and ((event.type == p.SDL_KEYDOWN and event.key in entry_skip_keys)
                             or event.type == p.SDL_MOUSEBUTTONDOWN)):
                    view.skip_entry()
                    feedback.entry_duration = 0
                    if event.type == p.SDL_MOUSEBUTTONDOWN:
                        continue
                if (not screen_changed and inspection_look is not None
                        and inspection_look.conduit_marked_at is not None
                        and event.type == p.SDL_KEYDOWN and event.key in play_keys
                        and event.key not in (p.SDLK_e, p.SDLK_SPACE)):
                    leave_inspection(play_sound=False)
                if event.type == p.SDL_QUIT:
                    if (track_progress and progress is not None and front_end.screen == "playing"
                            and game.level.id != PRACTICE_ID and not game.state.cleared):
                        remember_spike_repair()
                        if blueprint_editor is not None:
                            if blueprint_editor.closing and blueprint_editor.closing.action == "apply":
                                game.apply_wiring(blueprint_editor.wires)
                                game.wiring_draft = None
                                blueprint_editor = None
                                view.resume()
                            else:
                                game.wiring_draft = blueprint_editor.draft(game)
                        facing = inspection_look.direction if inspection_look else view.facing
                        if not game.state.cleared and not progress.suspend(game, facing):
                            p.SDL_ShowSimpleMessageBox(p.SDL_MESSAGEBOX_ERROR, "저장 실패".encode(),
                                                       progress.notice.encode(), p.window)
                            continue
                    running = False
                    break
                elif event.type == p.SDL_KEYUP and event.key == p.SDLK_r:
                    if (restart_pressed_at is not None and not screen_changed
                            and perf_counter() - restart_pressed_at >= RESTART_HOLD_SECONDS):
                        restart_room()
                        screen_changed = True
                    restart_pressed_at = None
                elif screen_changed:
                    continue
                elif settings_open:
                    setting = settings_menu.handle(event)
                    if setting == "audio":
                        settings_menu.values.apply_audio(music, view.audio, front_end.audio)
                        view.audio.play_ui("ui_move")
                    elif setting == "back":
                        settings_open = False
                        screen_changed = True
                elif (front_end.screen == "title" and event.type == p.SDL_KEYDOWN
                      and event.key in stage_keys and stage_keys[event.key] < len(levels)):
                    select_room(stage_keys[event.key])
                    track_progress = False
                    feedback.replay = False
                    front_end.screen = "playing"
                    screen_changed = True
                elif front_end.screen != "playing":
                    old_screen, selection = front_end.screen, front_end.selected
                    result = front_end.handle(event)
                    if old_screen != "logo":
                        view.audio.menu(result, selection, front_end.selected)
                    if result == "settings":
                        settings_open = True
                        settings_menu.selected = 0
                    elif result == "quit":
                        running = False
                    elif result == "practice":
                        enter_game(PracticeGame())
                        track_progress = progress is not None
                        feedback.replay = False
                    elif result == "continue":
                        select_room(progress.checkpoint, resume=True, save_visit=True, snapshot=progress.suspended)
                        track_progress = True
                        feedback.replay = False
                    elif result == "midpoint_continue":
                        select_room(index + 1, save_visit=track_progress)
                    elif result and result.startswith("room:"):
                        select_room(int(result.split(":")[1]), resume=True)
                        track_progress = False
                        feedback.replay = True
                    if result is not None:
                        # 전환 뒤 입력은 무시하되 같은 묶음의 창 닫기는 처리한다.
                        screen_changed = True
                elif play_menu.active:
                    selection = play_menu.selected
                    result = play_menu.handle(event)
                    view.audio.menu(result, selection, play_menu.selected)
                    if result == "settings":
                        settings_open = True
                        settings_menu.selected = 0
                    elif result == "save_title":
                        if not progress.suspend(game, view.facing):
                            play_menu.save_error = progress.notice
                            continue
                        result = "title"
                    if result in ("resume", "restart", "title"):
                        play_menu.close(view)
                        if result == "restart":
                            restart_room()
                        elif result == "title":
                            view.reset_player()
                            view.reset_gates()
                            view.reset_plates()
                            front_end.activate("title")
                    if result is not None:
                        screen_changed = True
                elif blueprint_editor is not None:
                    old_stroke = tuple(blueprint_editor.stroke)
                    old_tip = blueprint_editor.ink_tip
                    old_wires, old_notice = blueprint_editor.wires, blueprint_editor.notice
                    result = blueprint_editor.handle(game, event)
                    new_stroke = tuple(blueprint_editor.stroke)
                    if old_wires != blueprint_editor.wires:
                        edited = event.type == p.SDL_MOUSEBUTTONUP
                        view.audio.play_ui("ui_confirm" if edited else "paper_erase")
                    elif blueprint_editor.notice and old_notice != blueprint_editor.notice:
                        view.audio.play_ui("ui_error", cooldown=.25)
                    elif old_stroke != new_stroke or old_tip != blueprint_editor.ink_tip:
                        if not old_stroke:
                            view.audio.play_ui("ui_move")
                        elif not new_stroke:
                            view.audio.play_ui("paper_erase")
                        else:
                            view.audio.play_ui("paper_draw", cooldown=.11)
                    if result is not None:
                        blueprint_editor.begin_close(result)
                        screen_changed = True
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_r:
                    held_moves.clear()
                    start_reset()
                elif trap_work is not None:
                    wall_lever_work = isinstance(trap_work, TrapLeverView) and trap_work.target in game.level.wall_levers
                    if event.type == p.SDL_MOUSEMOTION and not wall_lever_work:
                        trap_work.pointer = (event.x, HEIGHT - 1 - event.y)
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT and not wall_lever_work:
                        point = (event.x, HEIGHT - 1 - event.y)
                        if RETURN_BUTTON.contains(point):
                            leave_trap_work()
                            screen_changed = True
                        elif not isinstance(trap_work, TrapLeverView):
                            now = view.now()
                            pressed = trap_work.press(point, now)
                            if pressed == "plate":
                                view.audio.cue("lever", now, gain=.58)
                            elif pressed is not None:
                                view.audio.play_ui("ui_move")
                    elif (event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT
                          and not isinstance(trap_work, TrapLeverView)):
                        point, now = (event.x, HEIGHT - 1 - event.y), view.now()
                        released = trap_work.release(point, now)
                        if released:
                            view.audio.cue("install" if trap_work.repaired else "lever", now, gain=.68)
                        elif released is False:
                            view.audio.play_ui("ui_error")
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_trap_work()
                            screen_changed = True
                        elif event.key == p.SDLK_SPACE and isinstance(trap_work, TrapLeverView):
                            trap_work.holding_space = True
                    elif (event.type == p.SDL_KEYUP and event.key == p.SDLK_SPACE
                          and isinstance(trap_work, TrapLeverView)):
                        trap_work.holding_space = False
                elif workbench is not None:
                    if event.type == p.SDL_MOUSEMOTION:
                        workbench.pointer = (event.x, HEIGHT - 1 - event.y)
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                        workbench.pointer = (event.x, HEIGHT - 1 - event.y)
                        if RETURN_BUTTON.contains(workbench.pointer):
                            leave_workbench()
                            screen_changed = True
                        elif workbench.clicked_action(workbench.pointer):
                            confirm_workbench()
                        elif workbench.can_fit(game, view.now()):
                            if workbench.grab_part(workbench.pointer):
                                view.audio.play_ui("ui_move")
                    elif event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT:
                        workbench.pointer = (event.x, HEIGHT - 1 - event.y)
                        now = view.now()
                        fitted = workbench.drop_part(workbench.pointer, now)
                        if fitted:
                            view.audio.cue("bone_drop", now + SNAP_SECONDS * .65, gain=.79)
                        elif fitted is False:
                            view.audio.play_ui("ui_error")
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_workbench()
                            screen_changed = True
                        elif event.key in (p.SDLK_e, p.SDLK_SPACE):
                            confirm_workbench()
                        elif (event.key in (p.SDLK_LEFT, p.SDLK_RIGHT) and not workbench.design.bone_pile
                              and workbench.can_fit(game, view.now())):
                            workbench.step_part(-1 if event.key == p.SDLK_LEFT else 1)
                elif inspection_look is not None:
                    if event.type == p.SDL_MOUSEMOTION:
                        inspection_look.pointer = (event.x, HEIGHT - 1 - event.y)
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                        point = event.x, HEIGHT - 1 - event.y
                        inspection_look.pointer = point
                        if RETURN_BUTTON.contains(point):
                            leave_inspection()
                            screen_changed = True
                        elif inspection_look.conduit_marked_at is None:
                            for button, step in TURN_BUTTONS:
                                if button.contains(point):
                                    inspection_look.turn(step, view.now())
                                    break
                            else:
                                if clicked_inspection_target(view, game, inspection_look, point):
                                    screen_changed = confirm_room_inspection()
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_inspection()
                            screen_changed = True
                        elif event.key in (p.SDLK_e, p.SDLK_SPACE):
                            screen_changed = confirm_room_inspection()
                        elif event.key in (p.SDLK_LEFT, p.SDLK_RIGHT):
                            inspection_look.turn(-1 if event.key == p.SDLK_LEFT else 1, view.now())
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_f:
                    screen_changed = enter_inspection()
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_ESCAPE:
                    play_menu.can_save = (track_progress and progress is not None and game.level.id != PRACTICE_ID
                                          and not game.state.cleared)
                    play_menu.open(view)
                    view.audio.play_ui("ui_back")
                    screen_changed = True
                elif event.type == p.SDL_MOUSEMOTION:
                    view.mouse_position = (event.x, HEIGHT - 1 - event.y)
                elif event.type == p.SDL_MOUSEBUTTONDOWN:
                    view.mouse_position = (event.x, HEIGHT - 1 - event.y)
                    if event.button == p.SDL_BUTTON_LEFT and game.state.cleared:
                        button = (START_BUTTON if game.level.id == PRACTICE_ID else
                                  feedback.next_button(index, len(levels), replay=feedback.replay))
                        if button.contains(view.mouse_position):
                            view.audio.play_ui("ui_confirm")
                            view.audio.reset()
                            next_room()
                            screen_changed = True
                    elif (event.button == p.SDL_BUTTON_RIGHT and not game.state.cleared
                          and game.level.id != PRACTICE_ID):
                        view.inspect_cell(game, view.pick_cell(game, *view.mouse_position))
                    elif (event.button == p.SDL_BUTTON_LEFT
                          and game.level.has_inspection_devices
                          and LOOK_ENTER.contains(view.mouse_position)):
                        screen_changed = enter_inspection()
                    elif (event.button == p.SDL_BUTTON_LEFT and (work := game.trap_work_target())
                          and view.pick_cell(game, *view.mouse_position) == work[1]):
                        screen_changed = enter_trap_work(*work)
                    elif event.button == p.SDL_BUTTON_LEFT and (target := game.workbench_target()):
                        if view.pick_cell(game, *view.mouse_position) == target:
                            screen_changed = enter_workbench(target)
                elif event.type == p.SDL_KEYDOWN and event.key in play_keys:
                    if event.key == p.SDLK_b and not game.level.paint_plates:
                        continue
                    if event.key == p.SDLK_b and game.level.paint_plates:
                        blocker = game.blueprint_blocker()
                        if blocker:
                            game.message = blocker
                        else:
                            blueprint_editor = (PracticeBlueprintEditor(game) if isinstance(game, PracticeGame)
                                                else BlueprintEditor(game))
                            view.audio.play_ui("paper_open")
                            view.mouse_position = None
                            view.pause()
                    elif event.key == p.SDLK_F2:
                        view.show_coordinates = not view.show_coordinates
                    elif event.key in stage_keys and stage_keys[event.key] < len(levels):
                        select_room(stage_keys[event.key])
                        track_progress = False
                        feedback.replay = False
                        screen_changed = True
                    elif event.key == p.SDLK_BACKSPACE:
                        if game.level.id != PRACTICE_ID and not game.state.cleared and game.undo():
                            held_moves.clear()
                            facing = view.facing
                            view.reset_player()
                            view.facing = facing
                            view.reset_gates()
                            view.reset_plates()
                            view.audio.play_ui("ui_back")
                    elif event.key == p.SDLK_z:
                        previous = game.state
                        if game.undo_wiring():
                            view.animate_devices(game, previous)
                            view.audio.play_ui("wire_commit")
                    elif event.key in (p.SDLK_e, p.SDLK_SPACE) and game.state.cleared:
                        view.audio.play_ui("ui_confirm")
                        view.audio.reset()
                        next_room()
                        screen_changed = True
                    elif event.key in actions:
                        action = actions[event.key]
                        if action == "interact" and (work := game.trap_work_target()):
                            screen_changed = enter_trap_work(*work)
                            continue
                        if action == "interact" and (target := game.workbench_target()):
                            screen_changed = enter_workbench(target)
                            continue
                        if event.key in movement:
                            held_moves.pop(event.key, None)
                            held_moves[event.key] = action
                        if view.apply_board_action(game, action):
                            if isinstance(game, PracticeGame) and action in DIRECTIONS:
                                game.movement_keys = 1 if event.key in wasd else 0
                            if game.state.cleared:
                                screen_changed = True
            if screen_changed or play_menu.active or blueprint_editor is not None or front_end.screen != "playing":
                restart_pressed_at = None
            elif restart_pressed_at is not None:
                if not p.SDL_GetKeyboardFocus():
                    restart_pressed_at = None
                elif perf_counter() - restart_pressed_at >= RESTART_HOLD_SECONDS:
                    restart_room()
                    restart_pressed_at = None
                    screen_changed = True
            board_input = (running and not screen_changed and front_end.screen == "playing"
                           and not play_menu.active and not game.state.cleared and not game.failed
                           and all(mode is None for mode in (blueprint_editor, inspection_look, workbench, trap_work)))
            if not board_input:
                held_moves.clear()
                view.queued_push = None
            elif view.queued_push is not None:
                screen_changed = view.flush_push(game) and game.state.cleared
            elif held_moves:
                keyboard = p.SDL_GetKeyboardState(None)
                held_moves = {key: direction for key, direction in held_moves.items()
                             if keyboard[p.SDL_GetScancodeFromKey(key)]}
                if held_moves:
                    direction = next(reversed(held_moves.values()))
                    screen_changed = view.repeat_board_move(game, direction) and game.state.cleared
            if (running and not screen_changed and trap_work is None and inspection_look is not None
                    and inspection_look.pending_confirm and not inspection_look.turning):
                confirm_room_inspection()
            if front_end.screen == "playing":
                play_menu.offer(game)
            now = view.now()
            front_end.update(perf_counter())
            if running:
                music.update(front_end.screen, quiet=play_menu.active or blueprint_editor is not None
                             or inspection_look is not None or workbench is not None or trap_work is not None)
                view.audio.enter(game.level.id if front_end.screen == "playing" else None)
            if running and front_end.screen == "playing" and view.audio.pending:
                view.audio.tick(view.now(), game.state.player, view.play_projection(game).screen)
            if settings_open:
                settings_menu.draw(view)
            elif blueprint_editor is not None:
                blueprint_editor.draw(view, game)
            elif isinstance(trap_work, TrapLeverView):
                draw_trap_lever_view(view, game, trap_work,
                                     room_look=inspection_look)
            elif trap_work is not None:
                draw_spike_repair_view(view, game, trap_work, room_return=inspection_look is not None)
            elif workbench is not None:
                draw_workbench_view(view, game, workbench)
            elif inspection_look is not None:
                guidance = game.inspection_hint(inspection_look.direction) if isinstance(game, PracticeGame) else None
                draw_room_view(view, game, inspection_look, guidance=guidance)
            elif front_end.screen == "playing":
                practice = game.level.id == PRACTICE_ID
                if (progress is not None and not practice and (track_progress or feedback.replay)
                        and game.state.cleared and saved_clear is not game.state):
                    feedback.previous_best = progress.records.get(game.level.id)
                    progress.complete(game.level.id, game.state.moves, replay=feedback.replay)
                    saved_clear = game.state
                feedback.update(game, now)
                view.tutorial_hidden = play_menu.mode == "device" or feedback.entry_visible(now)
                view.draw(game, index, len(levels))
                if play_menu.active:
                    play_menu.draw(view, game)
                elif isinstance(game, PracticeGame) and game.step is PracticeStep.VERIFY_WIRE:
                    open_gates = {pos for pos, (_, target, began, duration) in view.gate_motions.items()
                                  if target == 1 and now >= began + duration}
                    game.confirm_gate_open(open_gates)
                elif not practice:
                    if game.level.paint_plates and not (view.entry_camera or game.failed or game.state.cleared):
                        view.blueprint_status(game)
                    if view.entry_camera:
                        feedback.entered_at = view.entry_camera.started
                    feedback.draw(view, game, index, len(levels))
            else:
                front_end.draw(view)
            if restart_pressed_at is not None:
                fraction = min(1, (perf_counter() - restart_pressed_at) / RESTART_HOLD_SECONDS)
                bevel((610, 110, 990, 170), HUD_FILL, GOLD)
                view.centered(800, 146, "R 길게 눌러 방 다시 시작", 22, INK)
                box(626, 118, 626 + round(348 * fraction), 124, GOLD)
            if developer_mode and front_end.screen == "playing" and not track_progress:
                view.centered(WIDTH // 2, HEIGHT - 14, "개발 모드 · 진행 저장 꺼짐", 16, GOLD)
            p.update_canvas()
            p.SDL_SetWindowTitle(p.window, "용사가 지나간 자리 — 기초 프로토타입".encode("utf-8"))
            frames += 1
            if smoke_frames is not None and frames >= smoke_frames:
                running = False
    finally:
        if music:
            music.close()
        if front_end:
            front_end.close()
        if view:
            view.close()
        p.close_canvas()
