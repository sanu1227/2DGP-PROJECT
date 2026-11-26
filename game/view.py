"""pico2d 화면과 키 입력. 퍼즐 판정은 model.Game이 전담한다."""

import ctypes
import os
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from math import floor, hypot, pi, sin, sqrt

import pico2d.pico2d as p

from game.model import DIRECTIONS, INTERACTION_HELP, PUSH_ACTIONS, Game
from game.art import Art, MAGIC_BEAM_HEIGHT
from game.scenery import draw_rubble_track, draw_scars, draw_tinted, floor_style, wall_style
from game.navigation import IsoBoard, TopDownBoard, find_path
from game.room_sections import RoomCamera, explored_room, room_section
from game.inspection_controls import InspectionLook, RoomLook, conduit_prompt, nearest_heading
from game.inspection_view import (
    CONDUIT_ENTER, CONDUIT_MARK, RETURN_BUTTON, TURN_BUTTONS,
    InspectionBackdrop, aimed_wall_lever, draw_button as draw_inspection_button, draw_conduit_marks, draw_conduit_view,
    draw_room_view, room_camera,
)
from game.themes import boundary_walls, low_wall_sprite, room_background, scene_for, themed_floor
from game.layout import (
    WIDTH, HEIGHT, BOARD_BOTTOM, BOARD_TOP, ACTION_BADGE_BOTTOM_MAX,
    STATUS_BOTTOM, STATUS_TOP, STATUS_Y, TUTORIAL_PANEL,
)
from game.front_end import FrontEnd, bevel
from game.blueprint_editor import BlueprintEditor, PracticeBlueprintEditor
from game.circuit_art import CircuitFeedback
from game.field_art import FieldArt
from game.device_links import device_links, draw_link_line
from game.device_reactions import DeviceReactions, crosswise
from game.tutorial import device_introductions, first_room_hint
from game.mechanics import fixed_devices, mirror_axis, mirror_cells, trace_magic, wire_obstructions
from game.optics import TOPDOWN_SOURCE_REACH, trace_display_magic
from game.play_menu import PlayClock, PlayMenu
from game.practice_room import (
    BOARD_VIEWPORT, GUIDE_BOUNDS, PRACTICE_ID, START_BUTTON, PracticeGame, PracticeStep, draw_guide,
)
from game.stage_feedback import StageFeedback
from game.receiver_feedback import ReceiverFeedback
from game.play_audio import PlayAudio
from game.room_debris import RoomDebris
from game.room_atmosphere import RoomAtmosphere, prop_kind
from game.play_effects import ChuteFeedback, WorkFeedback, WORK_SECONDS, beam_contacts, dust, ring, rubble_scrape, trap_motion
from game.topdown import ITEMS as TOPDOWN_ITEMS, STAGE_THEMES, TopDownArt, draw_board as draw_topdown_board
from game.worker_view import (
    BRACE_SECONDS, STRIDE_SECONDS, EchoMotion, draw_direction_arrow, draw_echo_marks, draw_echo_turn,
    draw_recording_progress, draw_skeleton_worker,
    draw_worker_status, pressed_worker_seals, recording_label,
)
from game.worker_animation import CarryHandoff, GESTURES, WorkerAction, blueprint_pose, sample_pose, smooth
from game.workbench_view import SNAP_SECONDS, WorkbenchView, draw_workbench_view
from game.pulley_install_view import TrapInstallView, draw_trap_install_view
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
ITEM_SPRITES = {"part": "part", "bone": "bone_bundle", "soldier": "soldier_carried"}
FACING = {"up": "ne", "right": "se", "down": "sw", "left": "nw"}
FACING_DIRECTION = {sprite: direction for direction, sprite in FACING.items()}
LOOK_ENTER = replace(CONDUIT_ENTER, label="F  1인칭 탐색")
LOOK_STEPS = {p.SDLK_w: 0, p.SDLK_d: 1, p.SDLK_s: 2, p.SDLK_a: -1}
GATE_SECONDS = 0.36
PLATE_SECONDS = 0.24
PUSH_SECONDS = 0.28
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
    # 에셋 위의 선택 칸 윤곽에도 사용하는 2:1 마름모.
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
        self.art = None
        self.field_art = FieldArt()
        self.topdown_art = None
        self.inspection_backdrop = InspectionBackdrop()
        self.top_down = False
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
        self.hit_masks = {}
        self.gate_hit_masks = {}
        self.plate_hit_masks = {}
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
            self.art = Art()
        except Exception:
            self.close()
            raise

    def now(self):
        return self.clock.now(perf_counter())

    def projection(self, level):
        if self.top_down:
            if level.id == PRACTICE_ID:
                return TopDownBoard(level.width, level.height, viewport=BOARD_VIEWPORT)
            return TopDownBoard.fit(level.width, level.height, level.walls, tutorial=level.id == "stage_01")
        return IsoBoard(level.width, level.height)

    def work_section(self, game):
        return explored_room(game) if self.top_down else None

    def play_projection(self, game):
        section = self.work_section(game)
        if section and self.room_camera.game is game:
            return self.room_camera.board
        return section.board if section else self.projection(game.level)

    @staticmethod
    def tile_outline(projection, x, y, width, height, color):
        if isinstance(projection, TopDownBoard):
            box(x - width, y - height, x + width, y + height, color, filled=False)
        else:
            diamond(x, y, width, height, None, color)

    def pause(self):
        self.clock.pause(perf_counter())
        self.audio.pause()

    def resume(self):
        self.clock.resume(perf_counter())
        self.audio.resume()

    def close(self):
        self.audio.close()
        self.field_art.close()
        self.inspection_backdrop.close()
        if self.topdown_art:
            self.topdown_art.close()
            self.topdown_art = None
        if self.art:
            self.art.close()
            self.art = None
        for font in self.fonts.values():
            p.TTF_CloseFont(font.font)
        self.fonts.clear()

    def reset_gates(self):
        self.gate_game = None
        self.gate_motions = {}
        self.gate_inlets = {}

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

    def gate_opening(self, pos, target, now, *, instant=False):
        motion = self.gate_motions.get(pos)
        amount = self.device_progress(self.gate_motions, pos, target, now, 0 if instant else GATE_SECONDS)
        if motion and motion[1] != target:
            duration = self.gate_motions[pos][3]
            self.device_reactions.start("gate", pos, now + duration * (.24 if target else .79))
        return target if instant else amount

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
        self.audio.reset()
        self.receiver_feedback.reset()
        self.practice_key_motions = {}
        self.practice_bone_fall = None
        self.mirror_game = None
        self.mirror_motions = {}
        self.facing = "se"
        self.motion = None
        self.idle_since = self.now()
        self.step_side = -1
        self.move_seconds = 0.18
        self.rubble_motions = {}
        self.push_target = None
        self.mirror_pushes = {}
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
        optical_delay = PUSH_SECONDS * .78 if (
            previous.rubble != game.state.rubble or previous.movable_mirrors != game.state.movable_mirrors
        ) else 0.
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
        side = 1 if self.facing in ("ne", "se") else -1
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
        if self.move_seconds == PUSH_SECONDS:
            progress = smooth(progress)
        return tuple(a + (b - a) * progress for a, b in zip(start, target))

    def move_player(self, previous, destination, action, seconds=0.18):
        """논리 이동은 즉시 완료하고 표시 위치만 짧게 보간한다."""
        now = self.now()
        start = self.player_position(previous, now)
        self.facing = FACING[action]
        gesture = self.worker_action
        if gesture and gesture.kind in ("pickup", "assemble") and gesture.after_item:
            mix = gesture.lift_from_floor(now)
            if mix:
                self.carry_handoff = CarryHandoff(gesture.after_item, gesture.target, mix, now)
        self.worker_action = None
        self.move_seconds = seconds
        self.motion = (start, destination, now)
        self.idle_since = now + seconds
        if seconds != PUSH_SECONDS:
            self.step_side = -self.step_side
        self.foot_contact = (previous, destination, now + seconds * .83) if seconds != PUSH_SECONDS else None

    def rubble_pose(self, game, destination, now):
        """논리 칸과 별개인 잔해의 위치·밑면 높이. 발판 턱을 타고 올라간다."""
        target_height = self.support_height(game, destination)
        motion = self.rubble_motions.get(destination)
        if motion is None:
            return destination, target_height
        start, height, began = motion
        t = min(1, max(0, (now - began) / PUSH_SECONDS))
        if t >= 1:
            self.rubble_motions.pop(destination)
            return destination, target_height
        travel = t * t * (3 - 2 * t)
        position = tuple(a + (b - a) * travel for a, b in zip(start, destination))
        # 이동의 마지막 부분은 상판에 얹힌 채 함께 내려온다. 공중으로 튀지 않는다.
        climb = min(1, travel / .65)
        climb = climb * climb * (3 - 2 * climb)
        return position, height + (target_height - height) * climb

    def mirror_position(self, destination, now):
        motion = self.mirror_pushes.get(destination)
        if motion is None:
            return destination
        start, began = motion
        t = min(1, max(0, (now - began) / PUSH_SECONDS))
        if t >= 1:
            self.mirror_pushes.pop(destination)
            return destination
        travel = t * t * (3 - 2 * t)
        return tuple(a + (b - a) * travel for a, b in zip(start, destination))

    def animate_move(self, game, previous, action):
        """성공한 이동 이벤트에서만 표시 동작을 시작한다. 연속 입력은 현 위치에서 잇는다."""
        if (previous.recording and game.state.recording is None
                and previous.recording.origin not in game.state.replay_workers):
            self.motion = None
            self.push_target = None
            self.worker_action = None
            self.idle_since = self.now()
            self.facing = FACING[action]
            return
        removed = previous.rubble - game.state.rubble
        added = game.state.rubble - previous.rubble
        pushing = len(removed) == len(added) == 1
        if pushing:
            source, destination = next(iter(removed)), next(iter(added))
            now = self.now()
            position, height = self.rubble_pose(game, source, now)
            self.rubble_motions.pop(source, None)
            self.rubble_motions[destination] = (position, height, now)
            if destination in game.level.plates:
                was_pressed = float(game.plate_pressed(destination, previous))
                self.plate_motions.setdefault(destination, (was_pressed, was_pressed, now, 0))
                self.plate_delays[destination] = (now + PUSH_SECONDS * .65, was_pressed)
        moved_mirrors = game.state.movable_mirrors - previous.movable_mirrors
        if moved_mirrors:
            now = self.now()
            source = game.state.player
            destination = next(iter(moved_mirrors))
            position = self.mirror_position(source, now)
            self.mirror_pushes.pop(source, None)
            self.mirror_pushes[destination] = (position, now)
            if source in self.mirror_motions:
                self.mirror_motions[destination] = self.mirror_motions.pop(source)
            self.device_reactions.cancel_pending("mirror", source, now)
        self.push_target = destination if pushing or moved_mirrors else None
        if self.push_target is not None:
            self.device_reactions.cancel_pending("slide", source, now)
            self.device_reactions.start("slide", destination, now + PUSH_SECONDS * .78,
                                        directions=crosswise(*DIRECTIONS[action]))
        self.move_player(previous.player, game.state.player, action,
                         PUSH_SECONDS if self.push_target else .18)
        if self.push_target is not None:
            self.audio.cancel("foot", "carry")
            self.audio.cue("mirror_push" if moved_mirrors else "rubble", now, self.push_target,
                           key="push", priority=2)
        elif self.foot_contact:
            self.audio.play_step(self.foot_contact[2], game.state.carrying)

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
            self.facing = FACING[action.direction]
        elif kind == "lever":
            self.facing = FACING["down"]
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
        dx, dy = DIRECTIONS[FACING_DIRECTION[self.facing]]
        x, y = board.screen((dx, dy))
        ox, oy = board.screen((0, 0))
        reach = smooth(progress / .21) * (1 - smooth((progress - .72) / .28))
        distance = (.19 if self.top_down else .10) * reach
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
        pose = sample_pose(FACING_DIRECTION[self.facing], body_size, self.worker_height(tired, now),
                           walk, game.state.carrying, action, now, top_down=self.top_down, push=push,
                           stride=stride, idle_age=idle_age)
        if push is not None and action is None:
            target = self.push_target
            mirror = target in game.state.movable_mirrors
            position, height = ((self.mirror_position(target, now), 0) if mirror
                                else self.rubble_pose(game, target, now))
            sx, sy = board.screen(position)
            map_x, map_y = DIRECTIONS[FACING_DIRECTION[self.facing]]
            bx, by = board.screen((0, 0))
            tx, ty = board.screen((map_x, map_y))
            length = hypot(tx - bx, ty - by)
            side = board.half_width * (.69 if self.top_down else .48)
            contact = (sx - (tx - bx) / length * side, sy - (ty - by) / length * side)
            if not self.top_down:
                lift = .20 if mirror else .13
                contact = (contact[0], contact[1] + body_size * (lift + height / 256))
            return pose.reach_toward(feet, contact, 1 - smooth((push - .71) / .29), body_size)
        if action and action.kind == "lever":
            x, y = board.screen(action.target)
            _, reach = action.reaches(now)
            throw = smooth((action.progress(now) - .49) / .22)
            if self.top_down:
                handle = (x, y + body_size * .32 * (2 * throw - 1))
            else:
                handle = (x + body_size * .16 * (2 * throw - 1), y + body_size * .42)
            pose = pose.reach_toward(feet, handle, reach, body_size)
        elif action and action.kind in ("deliver", "assemble"):
            edge = tuple(a + (b - a) * .57 for a, b in zip(action.origin, action.target))
            x, y = board.screen(edge)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y + body_size * (.03 if self.top_down else .28)), reach, body_size)
        elif action and action.kind == "rotate":
            axis = mirror_axis(self.mirror_rotation(game, action.target, now))
            grip = tuple(a + b * action.grip_side * .30 for a, b in zip(action.target, axis))
            x, y = board.screen(grip)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y + (0 if self.top_down else body_size * .27)), reach, body_size)
        elif action and action.kind == "send_bone":
            x, y = board.screen(action.target)
            _, reach = action.reaches(now)
            pose = pose.reach_toward(feet, (x, y + (0 if self.top_down else body_size * .24)), reach, body_size)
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

    def bench_shows_bones(self, game, pos, now):
        if not self.work_feedback.contacted(pos, "assemble", now):
            return True
        return pos in game.state.bench_bones and self.work_feedback.contacted(pos, "deliver", now)

    def draw_iso_worker(self, game, board, sx, sy, scale, now, *, blueprint_gesture=None):
        state = game.state
        dx, dy = self.worker_foot_offset(board, now)
        sx, sy = sx + dx, sy + dy
        paper = None
        facing = self.facing
        if blueprint_gesture is None:
            pose = self.character_pose(game, board, (sx, sy), now, 256 * scale)
        else:
            facing = FACING["down"]
            pose, bounds, opacity = blueprint_pose(blueprint_gesture, 256 * scale, (sx, sy), top_down=False)
            paper = bounds, opacity
        action = self.current_worker_action(game, now)

        def draw_item():
            kind = pose.item
            if kind is None:
                return
            sprite = ITEM_SPRITES[kind]
            data = self.art.manifest["sprites"][sprite]
            rect = data["content_rect"]
            center = {"x": rect["left"] + rect["width"] / 2, "y": rect["top"] + rect["height"] / 2}
            target = self.worker_item_target(game, now)
            x, y = board.screen(target)
            y += (self.support_height(game, target) + data["anchor"]["y"] - center["y"]) * scale
            if action and action.kind in ("deliver", "assemble"):
                y += 64 * scale
            elif action and action.kind == "send_bone":
                y += 32 * scale
            x, y = pose.item_position((sx, sy), (x, y))
            swing = .08 if pose.boots == "walk_a" else -.08 if pose.boots == "walk_b" else 0
            self.art.draw(sprite, x, y, scale * (.65 + .35 * pose.item_floor_scale), anchor=center,
                          rotation=swing if kind == "bone" else 0)

        back = facing in ("ne", "nw")
        if back:
            draw_item()
        for part, dx, dy, rows in pose.layers(False):
            sprite = f"worker_{facing}_{part}"
            self.art.draw(sprite, sx + dx, sy + dy, scale, height_scale=pose.height, rows=rows)
            self.sprite_hit_region(state.player, sprite, sx + dx, sy + dy, scale, height_scale=pose.height, rows=rows)
        if not back:
            draw_item()
        if paper is not None:
            return paper
        body_bounds = self.hit_regions[-1][1]
        self.place_action_badge(game, sx, body_bounds[3], now)
        self.worker_effort(body_bounds, self.fatigue(game), now)

    def draw_rubble_scrape(self, board, pos, position, now):
        motion = self.rubble_motions.get(pos)
        if motion:
            start, _, began = motion
            rubble_scrape(board, start, pos, position, min(1, max(0, (now - began) / PUSH_SECONDS)))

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

    def item(self, kind, x, y, scale):
        sprite = ITEM_SPRITES[kind]
        entry = self.art.manifest["sprites"][sprite]
        self.art.draw(sprite, x, y, scale, anchor=entry.get("display_anchor", entry["anchor"]))

    def hud_item(self, kind, x, y):
        if self.top_down:
            self.topdown_art.draw(TOPDOWN_ITEMS[kind], x, y + 11, 24)
        else:
            self.item(kind, x, y, 0.19)

    def draw_worker_completion(self, x, y, elapsed):
        phase = min(1, elapsed / .43)
        reach = sin(pi * phase)
        if self.top_down:
            self.topdown_art.draw("worker_down_idle", x, y + 24, 52, height_scale=1 - reach * .12)
        else:
            self.art.draw("worker_sw_idle", x, y, .34, height_scale=1 - reach * .12)
        if phase < 1:
            for side in (-1, 1):
                dust(x + side * (9 + reach * 12), y + 24, phase, direction=(side, 0), size=.65)

    def support_height(self, game, pos):
        """발판 위 물건과 캐릭터의 접점을 지지면에 맞춘다."""
        if pos in game.level.plates:
            pressed = self.plate_depths.get(pos, float(game.plate_pressed(pos))) if self.gate_game is game else float(game.plate_pressed(pos))
            up, down = self.art.surface_height("plate_up"), self.art.surface_height("plate_down")
            return up + (down - up) * pressed
        return 0

    def player_support_height(self, game, position):
        """걸어서 올라가거나 내려올 때도 이동 중 발 높이가 끊기지 않게 한다."""
        x, y = position
        left, top = floor(x), floor(y)
        u, v = x - left, y - top
        return sum(self.support_height(game, pos) * weight for pos, weight in (
            ((left, top), (1 - u) * (1 - v)), ((left + 1, top), u * (1 - v)),
            ((left, top + 1), (1 - u) * v), ((left + 1, top + 1), u * v)))

    def pick_cell(self, game, x, y):
        """UI는 제외하고 앞에 그려진 물체부터 검사한 뒤 바닥 칸을 고른다."""
        if not BOARD_BOTTOM < y < BOARD_TOP:
            return None
        if game.level.id == PRACTICE_ID:
            left, bottom, right, top = GUIDE_BOUNDS
            if left <= x <= right and bottom <= y <= top:
                return None
        left, bottom, right, top = TUTORIAL_PANEL
        if self.tutorial_visible and left <= x <= right and bottom <= y <= top:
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
                mask = self.hit_masks.get((pos, (left, bottom, right, top)))
                gate_mask = self.gate_hit_masks.get((pos, (left, bottom, right, top)))
                plate_mask = self.plate_hit_masks.get((pos, (left, bottom, right, top)))
                if plate_mask:
                    sx, sy, scale, pressed = plate_mask
                    if not self.art.plate_hit_test(sx, sy, scale, (x, y), pressed):
                        continue
                    return pos
                if gate_mask:
                    sx, sy, scale, opening, flip = gate_mask
                    # 반투명 문 너머 실제로 보이는 투입구를 클릭하면 그 칸을 고른다.
                    through_inlet = False
                    for inlet_region in self.gate_inlets.get((pos, (left, bottom, right, top)), ()):
                        if inlet_region not in self.hit_regions:
                            continue
                        inlet = self.hit_masks[inlet_region]
                        if self.art.hit_test(*inlet[:4], (x, y), *inlet[4:]):
                            through_inlet = True
                            break
                    if through_inlet:
                        # 문만 통과시켜 그 사이의 다른 불투명 물체는 정상적으로 판정한다.
                        continue
                    if not self.art.gate_hit_test(sx, sy, scale, (x, y), opening, flip):
                        continue
                    return pos
                if mask:
                    if not self.art.hit_test(*mask[:4], (x, y), *mask[4:]):
                        continue
                return pos
        return tile

    def sprite_hit_region(self, pos, sprite, sx, sy, scale, flip=False, height_scale=1.0, rotation=0, rows=None):
        region = (pos, self.art.bounds(sprite, sx, sy, scale, flip, height_scale, rotation, rows))
        self.hit_regions.append(region)
        mask = (sprite, sx, sy, scale, flip, height_scale, rotation)
        self.hit_masks[region] = (*mask, rows) if rows else mask

    @staticmethod
    def chute_outlet_labels(level):
        return {outlet: f"{level.device_labels[inlet]} 배출구" for inlet, outlet in level.chutes.items()}

    def draw_chute_outlet(self, board, pos):
        self.art.load_chute_outlet()
        name = "chute_dispenser"
        x, y = board.screen(pos)
        y += board.half_width * .18
        scale = board.half_width * .79 / self.art.manifest["sprites"][name]["height"]
        self.art.draw(name, x, y, scale)
        self.sprite_hit_region(pos, name, x, y, scale)

    def highlight_chute_pair(self, game, board):
        if not game.level.chutes or self.mouse_position is None:
            return
        hovered = self.pick_cell(game, *self.mouse_position)
        for inlet, outlet in game.level.chutes.items():
            if hovered in (inlet, outlet):
                for pos in (inlet, outlet):
                    self.tile_outline(board, *board.screen(pos), board.half_width - 3,
                                      int(board.half_height) - 2, TEAL)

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
        mirrors = mirror_cells(level, state)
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
            if self.top_down and pos in level.echo_links:
                continue
            sx, sy = projection.screen(pos)
            # 같은 칸 캐릭터까지 포함해 표식이 머리나 물건에 가려지지 않게 한다.
            top = max((rect[3] for cell, rect in self.hit_masks if cell == pos), default=sy + 8)
            y = min(top + 15, BOARD_TOP - 15)
            if self.top_down and pos in mirrors:
                sx += projection.half_width * .70
            if pos == state.player and self.action_badge_bounds:
                sx = self.action_badge_bounds[2] + 18
                y = self.action_badge_bounds[1] + 22
            original_y = y
            # 사선상 앞뒤 물건의 표식이 겹치면 위아래로 나누고 연결선을 남긴다.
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
            elif not self.top_down or pos == pointed or on_marker:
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
            elif level.id == "stage_01":
                self.interaction_hint = f"상호작용 대상: {targets[hovered]} · 해당 칸에서 E"
            else:
                self.interaction_hint = targets[hovered]

    def gate(self, level, pos, sx, sy, scale, status, opening=None):
        """문틀의 사선 축을 양옆 벽에 맞추고 열린 중앙은 클릭을 통과시킨다."""
        x, y = pos
        along_x = sum(cell in level.walls for cell in ((x - 1, y), (x + 1, y)))
        along_y = sum(cell in level.walls for cell in ((x, y - 1), (x, y + 1)))
        flip = along_x > along_y
        if opening is None:
            opening = 0 if status == "closed" else 1
        left, bottom, right, top = self.art.bounds("gate_closed", sx, sy, scale, flip)
        hidden_inlets = [region for region, mask in self.hit_masks.items()
                         if mask[0] == "chute_inlet"
                         and min(right, region[1][2]) - max(left, region[1][0]) > 12
                         and min(top, region[1][3]) - max(bottom, region[1][1]) > 12]
        atlas = self.art.atlases["gates"]
        # 앞쪽 문의 형체는 남기되, 뒤에 있는 필수 장치가 완전히 묻히지 않게 한다.
        atlas.opacify(.42 if hidden_inlets else 1)
        try:
            sprite = self.art.draw_gate(sx, sy, scale, opening, flip=flip)
        finally:
            atlas.opacify(1)
        self.sprite_hit_region(pos, sprite, sx, sy, scale, flip)
        self.gate_hit_masks[self.hit_regions[-1]] = (sx, sy, scale, opening, flip)
        if hidden_inlets:
            self.gate_inlets[self.hit_regions[-1]] = hidden_inlets

    def board(self, game):
        self._draw_board(game, self.now())

    def draw_blueprint_opening(self, game, gesture):
        self.draw_room_backdrop(game)
        return self._draw_board(game, self.now(), blueprint_gesture=gesture)

    def draw_blueprint_room(self, game, board):
        """도면과 같은 눈금으로 방을 보여주고 배선과 차단 표시는 생략한다."""
        box(0, 0, WIDTH, HEIGHT, room_background(scene_for(game.level)))
        section = self.work_section(game)
        top_down = self.top_down
        self.top_down = True
        try:
            self._draw_board(game, self.now(), preview=board, preview_section=section)
        finally:
            self.top_down = top_down

    def _draw_board(self, game, now, *, preview=None, preview_section=None, blueprint_gesture=None):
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
            source_reach=TOPDOWN_SOURCE_REACH if self.top_down else None, rubble_contacts=rubble_contacts)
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
            gate_openings[pos] = self.gate_opening(pos, opening, now, instant=control in level.timed_echoes)
        if self.top_down:
            if self.topdown_art is None:
                self.topdown_art = TopDownArt()
            section = self.work_section(game) if preview is None else preview_section
            reveals = ()
            if preview is not None:
                board = preview
            elif section:
                board, reveals = self.room_camera.update(game, section, now)
            else:
                board = self.projection(level)
            return draw_topdown_board(
                self, game, board, now, beam_segments, powered_receivers,
                mirror_rotations, mirror_positions, gate_statuses, gate_openings, rubble_contacts,
                preview=preview is not None, blueprint_gesture=blueprint_gesture, section=section, reveals=reveals)
        rubble_draws = {}
        mirror_draws = {}
        if level.gates:
            self.art.load_gates()
        scene = scene_for(level)
        if scene:
            for pack in scene["packs"]:
                self.art.load_theme(pack)
            self.art.load_walls(scene.get("wall_pack", scene["packs"][0]))
            for mount in scene.get("wall_mounts", ()):
                self.art.load_walls(mount["sprite"].split("_", 1)[0])
        # 기존 사선 비율로 바닥과 높은 외곽 벽을 함께 화면에 넣는다.
        projection = IsoBoard(level.width, level.height)
        half_width, half_height = projection.half_width, projection.half_height
        scale = half_width * 2 / self.art.manifest["coordinates"]["tile_footprint"]["width"]
        screen = projection.screen
        outlet_labels = self.chute_outlet_labels(level)
        self.hit_regions.clear()
        self.hit_masks.clear()
        self.gate_hit_masks.clear()
        self.gate_inlets.clear()
        self.plate_hit_masks.clear()

        exit_ready = game.ready_to_exit
        objects, labels, wall_tints = [], [], {}
        decor_draws = {}
        decoration_cells = {tuple(entry["cell"]) for entry in scene["decorations"]} if scene else set()
        worker_seals = pressed_worker_seals(game)
        device_floor = level.plates | level.gates.keys() | fixed_devices(level, state) | worker_seals
        for depth in range(level.width + level.height - 1):
            for y in range(level.height):
                x = depth - y
                if not 0 <= x < level.width:
                    continue
                pos = (x, y)
                sx, sy = screen(pos)
                near_trap = any(abs(x - tx) + abs(y - ty) <= 1 for tx, ty in level.traps)
                tile, tint = themed_floor(scene, pos, near_trap) if scene else floor_style(pos, near_trap)
                if pos in level.walls:
                    wall_sprite, wall_tint = wall_style(pos)
                    low_wall = low_wall_sprite(scene, pos, level)
                    if wall_sprite == "wall_low":
                        wall_sprite = low_wall
                    if pos in decoration_cells:
                        # 소품 아래는 속이 빈 코너나 잔해 대신 평평한 받침을 둔다.
                        wall_sprite = low_wall = "wall_low_pier"
                    faces = boundary_walls(scene, pos, level) if scene else []
                    if scene:
                        wall_tint = tuple(scene["wall_tint"])
                    if faces:
                        for face in faces:
                            objects.append((depth, 0, face, sx, sy))
                        # 벽면은 칸 뒤쪽에만 서 있으므로 막힌 칸 전체를 석축으로 채운다.
                        # 일반 바닥만 남기면 외곽 벽 바로 앞도 걸을 수 있는 것처럼 보인다.
                        objects.append((depth, 0.1, low_wall, sx, sy))
                        wall_tints[(sx, sy)] = tuple(round(153 + channel * 0.4) for channel in wall_tint)
                    elif wall_sprite == "rubble":
                        tile, tint = wall_sprite, wall_tint
                    else:
                        objects.append((depth, 0, wall_sprite, sx, sy))
                        wall_tints[(sx, sy)] = wall_tint
                elif pos in level.traps:
                    installed = pos in state.installed and self.work_feedback.contacted(pos, "install", now)
                    tile = "trap_installed" if installed else "trap_broken"
                    tint = None
                    if state.active and self.work_feedback.contacted(pos, "trap", now):
                        objects.append((depth, 0, "trap_active", sx, sy))
                    labels.append((pos, "가동" if state.active else "설치" if pos in state.installed else "파손"))
                elif pos in level.posts:
                    if pos in state.soldiers and self.work_feedback.contacted(pos, "deploy", now):
                        tile, tint = "post_empty", None
                    else:
                        # 발판까지 포함한 통합 그림을 깊이 순서에 맞춰 한 번만 그린다.
                        objects.append((depth, 1, "post_rack", sx, sy))
                    labels.append((pos, "배치 완료" if pos in state.soldiers else "몬스터 배치"))
                elif pos == level.exit:
                    tile = "exit_ready" if exit_ready else "exit_closed"
                    tint = None
                    labels.append((pos, "출구"))
                if tint:
                    draw_tinted(self.art, tile, sx, sy, scale, tint)
                else:
                    self.art.draw(tile, sx, sy, scale)
                if pos not in level.walls and pos not in device_floor and (not scene or near_trap):
                    draw_scars(pos, sx, sy, scale, near_trap)

                for cells, sprite, label in (
                        (mirrors, "mirror", "이동 거울" if pos in state.movable_mirrors
                         else f"거울 {state.mirror_rotations.get(pos, 0) + 1}/4"),
                        (level.sources, "mana_source", "광원"),
                        (level.receivers, "mana_receiver", level.device_labels.get(pos, "") + (" 수신 완료" if pos in powered_receivers else " 수신 대기")),
                        (state.rubble, "push_rubble", "밀기 · 방향키"),
                        (level.jobs - level.echo_links.keys(), "helper_work" if pos in state.workers else "winch", level.device_labels.get(pos, "") + (" 인부 회수" if pos in state.workers else " 인부 배치"))):
                    if pos in cells:
                        # 잔해는 발판 상판을 그린 다음 얹는다. 같은 깊이의 장치보다 앞이다.
                        if sprite == "push_rubble":
                            position, height = self.rubble_pose(game, pos, now)
                            rx, ry = screen(position)
                            rubble_draws[(rx, ry)] = (pos, position, height)
                            draw_depth = max(sum(position), depth) if pos in level.plates else sum(position)
                            objects.append((draw_depth, 2, sprite, rx, ry))
                        elif sprite == "mirror":
                            position = mirror_positions[pos]
                            mx, my = screen(position)
                            mirror_draws[(mx, my)] = pos
                            objects.append((sum(position), 1, sprite, mx, my))
                        else:
                            objects.append((depth, 1, sprite, sx, sy))
                        if sprite != "push_rubble" or pos not in level.plates:
                            labels.append((pos, label))
                if pos in level.chutes:
                    objects.append((depth, 1, "chute_inlet", sx, sy))
                    labels.append((pos, f"{level.device_labels[pos]} 투입구"))
                elif pos in outlet_labels:
                    objects.append((depth, 1.25, "chute_dispenser", sx, sy))
                    labels.append((pos, outlet_labels[pos]))
                if pos in worker_seals:
                    objects.append((depth, 1, "worker_plate_down", sx, sy))
                    labels.append((pos, "인부 발판 · 눌림"))
                elif pos in level.plates:
                    pressed = game.plate_pressed(pos, state)
                    objects.append((depth, 1, "plate_down" if pressed else "plate_up", sx, sy))
                    plate_label = "잔해 적재" if pos in state.rubble else "눌림" if pressed else "발판"
                    labels.append((pos, f"{level.device_labels[pos]} {plate_label}"))
                elif pos in level.gates:
                    status = gate_statuses[pos]
                    objects.append((depth, 1, f"gate_{status}", sx, sy))
                    label = {"open": "열림", "held": "닫힘 대기", "closed": "닫힘"}[status]
                    if status == "open" and level.gates[pos] in level.timed_echoes:
                        label = "지금 통과"
                    labels.append((pos, f"{level.device_labels[pos]} {label}"))
                elif pos in level.floor_levers:
                    objects.append((depth, 1, "lever_on" if state.active else "lever_off", sx, sy))
                    labels.append((pos, "레버"))
                elif pos in level.benches:
                    stored = state.bench_bones.get(pos, 0)
                    bench = "bench_one_bone" if self.bench_shows_bones(game, pos, now) else "bench_empty"
                    objects.append((depth, 1, bench, sx, sy))
                    labels.append((pos, f"조립 {stored}/2"))
                if pos in state.items and not self.item_is_in_hands(game, pos, now):
                    objects.append((depth, 2, ITEM_SPRITES[state.items[pos]], sx, sy))
                if pos in state.soldiers and self.work_feedback.contacted(pos, "deploy", now):
                    objects.append((depth, 2, "soldier_deployed", sx, sy))

        self.device_reactions.draw(projection, level, now)
        draw_rubble_track(projection, level.rubble_track)
        draw_echo_marks(game, projection)
        for station, (seals, _) in level.echo_links.items():
            labels.append((station, "기록 완료" if station in state.recorded_stations else recording_label(level, station)))
            if len(seals) > 1:
                labels.extend((seal, level.device_labels[gate]) for gate, seal in seals.items()
                              if seal not in level.plates)
        resting_workers = {}
        for origin, pos in state.replay_workers.items():
            if state.echo is None or state.echo.origin != origin:
                sx, sy = screen(pos)
                key = f"resting_recorded_worker_{origin}"
                resting_workers[key] = origin
                objects.append((sum(pos), 2, key, sx, sy))
        echo_pose = self.echo_motion.pose(game, now)
        if echo_pose:
            position, direction = echo_pose
            sx, sy = screen(position)
            objects.append((sum(position), 2, "echo_actor", sx, sy))

        if scene:
            for mount in scene.get("wall_mounts", ()):
                pos = tuple(mount["cell"])
                dx, dy = DIRECTIONS[mount["facing"]]
                sx, sy = screen((pos[0] + dx * .43, pos[1] + dy * .43))
                tall_wall = (pos[0] == 0 and dx == 1) or (pos[1] == 0 and dy == 1)
                sy += (140 if tall_wall else self.art.surface_height("wall_low_pier") + 25) * scale
                sprite = mount["sprite"]
                objects.append((sum(pos), 0.25, sprite, sx, sy))
                decor_draws[(sprite, sx, sy)] = scale * (.83 if tall_wall else .58)
            for decoration in scene["decorations"]:
                pos = tuple(decoration["cell"])
                sx, sy = screen(pos)
                sy += self.art.surface_height("wall_low_pier") * scale
                sprite = decoration["sprite"]
                objects.append((sum(pos), 1.5, sprite, sx, sy))
                decor_draws[(sprite, sx, sy)] = scale * decoration["scale"]

        # 바닥 전체를 먼저 그려 앞 칸의 바닥이 캐릭터 다리를 덮지 않게 한다.
        target_x, target_y = screen(state.player)
        diamond(target_x, target_y, half_width - 3, int(half_height) - 2, None, TEAL)
        self.draw_foot_contact(projection, now)
        player = self.player_position(state.player, now)
        px, py = screen(player)
        # 같은 칸의 작업대나 배치한 병사와 구별되도록 약간 앞쪽에 선다.
        if state.player in state.soldiers | level.plates | level.gates.keys() | fixed_devices(level, state):
            px -= 9
            py -= 7
        objects.append((sum(player), 3, "player", px, py))
        paper = None
        for _, _, sprite, sx, sy in sorted(objects, key=lambda obj: obj[:2]):
            pos = state.player if sprite == "player" else projection.pick(sx, sy)
            if sprite == "push_rubble":
                pos, position, height = rubble_draws[(sx, sy)]
            decor_scale = decor_draws.get((sprite, sx, sy))
            if decor_scale is not None:
                kind = prop_kind(sprite)
                size = min(projection.half_width, self.art.manifest["sprites"][sprite]["height"] * decor_scale)
                gust = self.device_reactions.gust(pos, now)
                height = 1 + self.room_atmosphere.banner(now, gust) if kind == "treasure_banner" else 1
                if kind == "boss_throne":
                    self.room_atmosphere.throne_shadow(sx, sy, size, now)
                self.art.draw(sprite, sx, sy, decor_scale, height_scale=height)
                self.room_atmosphere.draw(kind, sx, sy, size, now, top_down=False, gust=gust)
                # 장식의 위쪽 그림이 뒤의 이동 칸/장치 클릭을 가로채지 않는다.
                continue
            # 논리 칸은 높이를 더하기 전에 결정해야 클릭 대상이 옆 칸으로 밀리지 않는다.
            if sprite == "player":
                sy += self.player_support_height(game, player) * scale
            elif sprite == "push_rubble":
                sy += height * scale
                self.draw_rubble_scrape(projection, pos, position, now)
            elif sprite in ITEM_SPRITES.values():
                sy += self.support_height(game, pos) * scale
                sy += self.chute_feedback.item_lift(pos, now) * 28 * scale
                sy += self.work_feedback.drop_lift(pos, now) * 22 * scale
            if sprite in ("plate_up", "plate_down"):
                pressed = self.plate_depths[pos]
                self.art.draw_plate(sx, sy, scale, pressed)
                self.draw_plate_contact(projection, pos, now)
                self.sprite_hit_region(pos, "plate_up", sx, sy, scale)
                self.plate_hit_masks[self.hit_regions[-1]] = (sx, sy, scale, pressed)
                continue
            if sprite == "chute_dispenser":
                self.draw_chute_outlet(projection, pos)
                continue
            if sprite == "mirror":
                pos = mirror_draws[(sx, sy)]
                rotation = mirror_rotations[pos]
                self.art.draw(sprite, sx, sy, scale, rotation=rotation)
                self.draw_mirror_stop(projection, pos, (sx, sy + 56 * scale), now)
                self.sprite_hit_region(pos, sprite, sx, sy, scale, rotation=rotation)
                continue
            if sprite == 'mana_source':
                source_sprite, flip = self.art.source_pose(level.sources[pos])
                self.art.draw(source_sprite, sx, sy, scale, flip=flip)
                self.sprite_hit_region(pos, source_sprite, sx, sy, scale, flip=flip)
                continue
            if sprite.startswith("gate_"):
                self.gate(level, pos, sx, sy, scale, sprite.removeprefix("gate_"), gate_openings[pos])
                self.draw_gate_dust(projection, pos, now)
                continue
            if sprite in resting_workers:
                self.draw_iso_skeleton_worker(game, resting_workers[sprite], sx, sy, half_width, now)
                continue
            if sprite == "echo_actor":
                if state.echo.origin in state.replay_workers:
                    self.draw_iso_skeleton_worker(game, state.echo.origin, sx, sy, half_width, now,
                                                  sprite=self.echo_motion.skeleton_sprite(now))
                else:
                    draw_tinted(self.art, f"worker_{FACING[direction]}_idle", sx, sy, scale, (206, 150, 255))
                continue
            if sprite != "player":
                height = 1
                if sprite == "soldier_deployed":
                    height = self.work_feedback.soldier_height(pos, now)
                elif sprite == "lever_on":
                    progress = self.work_feedback.progress(pos, "lever", now)
                    if not self.work_feedback.contacted(pos, "lever", now):
                        sprite = "lever_off"
                    height = 1 - .11 * sin(pi * progress)
                if (sx, sy) in wall_tints and (sprite.startswith("wall_low") or "_wall_" in sprite):
                    draw_tinted(self.art, sprite, sx, sy, scale, wall_tints[(sx, sy)])
                else:
                    self.art.draw(sprite, sx, sy, scale, height_scale=height)
                if sprite == "trap_active":
                    trap_motion(sx, sy + projection.half_height * .32, projection.half_width, now)
                if sprite == "mana_receiver" and pos in powered_receivers:
                    self.receiver_feedback.draw(game, pos, sx, sy, scale, now)
                self.sprite_hit_region(pos, sprite, sx, sy, scale, height_scale=height)
                continue
            paper = self.draw_iso_worker(game, projection, sx, sy, scale, now, blueprint_gesture=blueprint_gesture)

        self.room_debris.draw(projection, now)
        self.work_feedback.draw(projection, now)
        self.chute_feedback.draw(projection, now, top_down=False)
        draw_echo_turn(game, projection, self.echo_motion, now)
        # 광선은 물체와 구별되는 높은 선으로 그리고 끝점도 현재 상태에서 계산한다.
        for start, end in beam_segments:
            x1,y1=screen(start); x2,y2=screen(end)
            edge, core = (157, 72, 216), (244, 185, 255)
            for offset,color in ((-1,edge),(0,core),(1,edge)):
                line(x1,y1+MAGIC_BEAM_HEIGHT*scale+offset,x2,y2+MAGIC_BEAM_HEIGHT*scale+offset,color)
        beam_contacts(projection, rubble_contacts, now, height=MAGIC_BEAM_HEIGHT * scale)
        if paper is not None:
            return paper
        # 상태 문구를 바닥 아트와 함께 유지해 색이나 작은 그림에만 의존하지 않는다.
        for pos, label in labels:
            sx, sy = screen(pos)
            # 큰 방의 인접 장치 이름표는 배치별 여백으로 분리한다.
            dx, dy = scene.get("label_offsets", {}).get(f"{pos[0]},{pos[1]}", (0, 0)) if scene else (0, 0)
            if pos in level.posts:
                # 발판의 해골·발자국 문양을 이름표가 덮지 않게 한다.
                dy -= 18
            sx, sy = sx + dx, sy + dy
            width = len(label) * 16 + 10
            box(sx - width / 2, sy - 28, sx + width / 2, sy - 6, (24, 35, 40))
            color = TEAL if pos == level.exit and exit_ready else INK
            if pos in level.posts:
                color = TEAL if pos in state.soldiers else (218, 174, 255)
            elif pos in level.gates:
                color = {"open": TEAL, "held": GOLD, "closed": RED}[gate_statuses[pos]]
            elif pos in level.plates:
                color = TEAL if game.plate_pressed(pos, state) else GOLD
            elif pos in level.receivers:
                color = TEAL if pos in powered_receivers else MUTED
                if pos in powered_receivers:
                    box(sx - width / 2, sy - 28, sx + width / 2, sy - 6, TEAL, filled=False)
            self.text(sx - width / 2 + 5, sy - 17, label, 16, color)
            self.hit_regions.append((pos, (sx - width / 2, sy - 28, sx + width / 2, sy - 6)))
        self.highlight_chute_pair(game, projection)
        if level.paint_plates:
            self.draw_circuits(game, projection)
        self.interaction_markers(game, projection)
        if self.show_coordinates:
            self.coordinate_overlay(level, projection)
        self.action_badge(game)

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

        now = self.now()
        phase = (game, hint.step, hint.title)
        if self.tutorial_phase != phase:
            self.tutorial_phase = phase
            self.tutorial_started_at = now
        self.tutorial_visible = (not self.tutorial_hidden
                                 and (hint.persistent or now - self.tutorial_started_at < TUTORIAL_SECONDS))

    def tutorial_overlay(self, game):
        if not self.tutorial_visible:
            return
        hint = self.tutorial
        if hint.target is not None:
            projection = self.projection(game.level)
            sx, sy = projection.screen(hint.target)
            color = TEAL if game.state.player == hint.target else GOLD
            for inset in (3, 5):
                self.tile_outline(projection, sx, sy, projection.half_width - inset,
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
        section = room_section(level, state.player) if self.top_down else None
        label = f"{index + 1:02d} / {total:02d} 방"
        if section:
            label += f"  ·  {section.name}"
        self.text(62, label_y, label, 16, GOLD)
        self.text(62, value_y, level.title, 26, INK)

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
        if not draw_worker_status(self, game, context, color, link_symbols=self.top_down) and context:
            self.play_status_panel(78 + self.text_width(context, 18), color)
            self.text(58, STATUS_Y, context, 18, color)
        if not game.state.cleared and (game.level.wall_levers or game.conduit_at()):
            button = LOOK_ENTER if game.level.wall_levers else CONDUIT_ENTER
            draw_inspection_button(self, button, self.mouse_position, active=not game.failed)
        self.text(WIDTH - 32 - self.text_width("Esc  메뉴", 16), 27, "Esc  메뉴", 16, MUTED)
        if self.show_coordinates:
            axes = "x 오른쪽 / y 아래" if self.top_down else "x 오른쪽 아래 / y 왼쪽 아래"
            self.text(32, 27, f"F2 좌표 · {axes}", 16, MUTED)

    def draw_circuits(self, game, board):
        self.circuit_feedback.draw(game, board, self.field_art, self.now())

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
        label = f"B  마력 배선   |   {notice}"
        right = WIDTH - 32
        left = right - self.text_width(label, 18) - 37
        bevel((left, BOARD_TOP + 8, right, BOARD_TOP + 42), HUD_FILL, HUD_EDGE)
        self.text(left + 18, BOARD_TOP + 25, label, 18, color)

    def draw_iso_skeleton_worker(self, game, origin, x, y, half_width, now, *, sprite="skeleton_worker_down_1"):
        if self.topdown_art is None:
            self.topdown_art = TopDownArt()
        draw_skeleton_worker(self.topdown_art, game, origin, self.echo_motion, x, y + half_width * .24,
                             half_width * 1.28, now, sprite=sprite)

    def inspect_cell(self, game, target):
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
            if level.receivers or state.replay_workers:
                self.text(32, 27 if not self.show_coordinates else 108, "우클릭  장치 확인", 16, MUTED)
            return
        kind, origin = self.inspected
        if kind == "receiver":
            gate = next(gate for gate, control in level.gates.items() if control == origin)
            if not self.top_down:
                board = self.projection(level)
                link = next(link for link in device_links(level) if link.cells == (origin, gate))
                draw_link_line(board.screen(origin), board.screen(gate), link.color)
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
            self.tile_outline(board, *board.screen(pos), board.half_width - 4, int(board.half_height) - 4, GOLD)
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
        if self.work_section(game):
            return
        stage = STAGE_THEMES.get(game.level.id)
        if stage:
            projection = self.projection(game.level)
            left, right = WIDTH * .23, WIDTH * .77
            if isinstance(projection, TopDownBoard):
                level = game.level
                columns = [projection.screen((x, y))[0]
                           for y in range(level.height) for x in range(level.width) if (x, y) not in level.walls]
                margin = projection.cell_size * 3
                left, right = min(columns) - margin, max(columns) + margin
            self.field_art.room_reliefs(stage, ((0, left), (right, WIDTH)), HEIGHT)

    def draw(self, game, index, total):
        self.update_tutorial(game)
        self.draw_room_backdrop(game)
        self.board(game)
        if game.level.id == PRACTICE_ID:
            draw_guide(self, game)
            return
        draw_conduit_marks(self, game)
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


def run(levels, index=0, smoke_frames=None, *, show_title=True, top_down=False, progress=None):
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
        view = View()
        view.top_down = top_down
        front_end = FrontEnd(show_title)
        front_end.progress = progress
        front_end.levels = levels
        music = BackgroundMusic()
        play_menu = PlayMenu()
        feedback = StageFeedback()
        introductions = device_introductions(levels)
        game = Game(levels[index], keep_history=False)
        track_progress = False
        saved_clear = None

        def enter_game(next_game, *, replay_intro=False):
            nonlocal game, inspection_look, workbench, trap_work
            game = next_game
            if isinstance(inspection_look, RoomLook):
                p.SDL_SetRelativeMouseMode(False)
            inspection_look = None
            workbench = None
            trap_work = None
            view.top_down = top_down or game.level.id == PRACTICE_ID
            if replay_intro:
                play_menu.introduced_rooms.discard(game.level.id)
            view.reset_player()
            view.hit_regions.clear()
            view.hit_masks.clear()
            view.mouse_position = None
            view.inspected = None

        def select_room(new_index, *, replay_intro=False):
            nonlocal index
            index = new_index
            enter_game(Game(levels[index], keep_history=False), replay_intro=replay_intro)

        def next_room():
            if game.level.id == PRACTICE_ID:
                select_room(0)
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
            select_room(index + 1)

        def restart_room():
            nonlocal inspection_look, workbench, trap_work
            if isinstance(inspection_look, RoomLook):
                p.SDL_SetRelativeMouseMode(False)
            inspection_look = None
            workbench = None
            trap_work = None
            game.restart()
            feedback.enter(game, view.now())
            view.tutorial_phase = None
            view.reset_player()
            view.reset_gates()
            view.reset_plates()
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
            trap_work = TrapInstallView.open(game.level, target) if operation == "install" else TrapLeverView(target)
            if isinstance(inspection_look, RoomLook):
                inspection_look.clear_movement()
                if operation != "activate" or target not in game.level.wall_levers:
                    p.SDL_SetRelativeMouseMode(False)
            view.mouse_position = None
            view.inspected = None
            view.audio.play_ui("ui_confirm")
            return True

        def leave_trap_work(*, play_sound=True):
            nonlocal trap_work
            if isinstance(inspection_look, RoomLook):
                if isinstance(trap_work, TrapLeverView) and trap_work.target in game.level.wall_levers:
                    p.SDL_GetRelativeMouseState(None, None)
                else:
                    p.SDL_SetRelativeMouseMode(True)
            trap_work = None
            if play_sound:
                view.audio.play_ui("ui_back")

        def confirm_trap_work():
            previous = game.state
            complete = game.install_trap if isinstance(trap_work, TrapInstallView) else game.activate_traps
            if complete(trap_work.target):
                trap_work.completed_at = view.now()
                view.animate_devices(game, previous)
                view.audio.play_ui("ui_confirm")

        def confirm_workbench():
            now = view.now()
            if not workbench.can_confirm(game, now):
                return
            if workbench.can_fit(game, now):
                if workbench.complete_gesture(now):
                    view.audio.cue("bone_drop", now + .17, gain=.89)
                elif not workbench.design.bone_pile and workbench.fit_selected(now):
                    view.audio.play_ui("ui_confirm")
                return
            previous = game.state
            if game.act_at_workbench(workbench.target):
                workbench.finish(now)
                view.animate_devices(game, previous)

        def enter_inspection():
            nonlocal inspection_look
            if game.state.cleared or game.failed:
                return False
            direction = FACING_DIRECTION[view.facing]
            if game.level.wall_levers:
                inspection_look = RoomLook(direction)
                p.SDL_SetRelativeMouseMode(True)
            elif game.conduit_at():
                inspection_look = InspectionLook(direction, view.now())
            else:
                return False
            view.mouse_position = None
            view.inspected = None
            view.audio.play_ui("ui_confirm")
            return True

        def leave_inspection():
            nonlocal inspection_look
            if isinstance(inspection_look, RoomLook):
                view.facing = FACING[nearest_heading(inspection_look.yaw)]
                p.SDL_SetRelativeMouseMode(False)
            inspection_look = None
            view.audio.play_ui("ui_back")

        def confirm_inspection(*, buffer=True):
            nonlocal inspection_look
            if (buffer and inspection_look.direction != inspection_look.target_direction
                    and conduit_prompt(game, inspection_look.target_direction)[0]):
                inspection_look.buffer_confirm(view.now())
                return False
            previous = game.state
            if not game.discover_conduit(inspection_look.direction):
                view.audio.play_ui("ui_error", cooldown=.25)
                return False
            view.animate_devices(game, previous)
            view.audio.play_ui("ui_confirm")
            inspection_look = None
            return True

        actions = {
            p.SDLK_UP: "up", p.SDLK_w: "up", p.SDLK_DOWN: "down", p.SDLK_s: "down",
            p.SDLK_LEFT: "left", p.SDLK_a: "left", p.SDLK_RIGHT: "right", p.SDLK_d: "right",
            p.SDLK_e: "interact", p.SDLK_SPACE: "interact",
        }
        stage_keys = {
            p.SDLK_1: 0, p.SDLK_2: 1, p.SDLK_3: 2,
            p.SDLK_4: 3, p.SDLK_5: 4, p.SDLK_6: 5, p.SDLK_7: 6, p.SDLK_8: 7,
        }
        play_keys = actions.keys() | stage_keys.keys() | {p.SDLK_b, p.SDLK_F2, p.SDLK_r}
        running, frames = True, 0
        while running:
            if blueprint_editor is not None and (result := blueprint_editor.closing_result()) is not None:
                previous = game.state
                view.resume()
                if result == "apply" and game.apply_wiring(blueprint_editor.wires):
                    view.audio.play_ui("wire_commit")
                    view.animate_devices(game, previous)
                else:
                    view.audio.play_ui("paper_close")
                blueprint_editor = None
            if front_end.screen == "playing":
                play_menu.offer(game, view, intro_pages=introductions.get(game.level.id, ()))
            if isinstance(inspection_look, InspectionLook):
                inspection_look.advance(view.now())
            screen_changed = workbench is not None and workbench.return_at is not None and view.now() >= workbench.return_at
            if screen_changed:
                workbench = None
            if (trap_work is not None and trap_work.completed_at is not None
                    and view.now() >= trap_work.completed_at + TRAP_RETURN_SECONDS):
                leave_trap_work(play_sound=False)
                screen_changed = True
            events = p.get_events()
            if isinstance(inspection_look, RoomLook) and trap_work is None and not screen_changed:
                dx, dy = ctypes.c_int(), ctypes.c_int()
                p.SDL_GetRelativeMouseState(ctypes.byref(dx), ctypes.byref(dy))
                inspection_look.turn(dx.value, dy.value)
                if not p.SDL_GetWindowFlags(p.window) & p.SDL_WINDOW_INPUT_FOCUS:
                    inspection_look.clear_movement()
            if trap_work is not None and trap_work.advance(view.now()):
                confirm_trap_work()
            for event in events:
                if event.type == p.SDL_QUIT:
                    running = False
                    break
                elif screen_changed:
                    continue
                elif (front_end.screen == "title" and event.type == p.SDL_KEYDOWN
                      and event.key in stage_keys and stage_keys[event.key] < len(levels)):
                    select_room(stage_keys[event.key], replay_intro=True)
                    track_progress = False
                    feedback.replay = False
                    front_end.screen = "playing"
                    screen_changed = True
                elif front_end.screen != "playing":
                    old_screen, selection = front_end.screen, front_end.selected
                    result = front_end.handle(event)
                    if old_screen != "logo":
                        view.audio.menu(result, selection, front_end.selected)
                    if result == "quit":
                        running = False
                    elif result == "practice":
                        play_menu.introduced_rooms.clear()
                        enter_game(PracticeGame())
                        track_progress = progress is not None
                        feedback.replay = False
                    elif result == "continue":
                        select_room(progress.checkpoint, replay_intro=True)
                        track_progress = True
                        feedback.replay = False
                    elif result == "midpoint_continue":
                        select_room(index + 1)
                    elif result and result.startswith("room:"):
                        select_room(int(result.split(":")[1]), replay_intro=True)
                        track_progress = False
                        feedback.replay = True
                    if result is not None:
                        # 전환 뒤 입력은 무시하되 같은 묶음의 창 닫기는 처리한다.
                        screen_changed = True
                elif play_menu.active:
                    selection = play_menu.selected
                    result = play_menu.handle(event)
                    view.audio.menu(result, selection, play_menu.selected)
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
                elif trap_work is not None:
                    wall_lever_work = isinstance(trap_work, TrapLeverView) and trap_work.target in game.level.wall_levers
                    if event.type == p.SDL_MOUSEMOTION and not wall_lever_work:
                        trap_work.pointer = (event.x, HEIGHT - 1 - event.y)
                    elif (event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_RIGHT
                          and isinstance(trap_work, TrapInstallView)):
                        if trap_work.cancel_grab():
                            view.audio.play_ui("ui_back")
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT and not wall_lever_work:
                        point = (event.x, HEIGHT - 1 - event.y)
                        if RETURN_BUTTON.contains(point):
                            leave_trap_work()
                            screen_changed = True
                        elif isinstance(trap_work, TrapInstallView):
                            if trap_work.held is not None:
                                if trap_work.place(point, view.now()):
                                    view.audio.cue("install", view.now(), gain=.68)
                                else:
                                    view.audio.play_ui("ui_error")
                            elif trap_work.layout.pull.contains(point):
                                if trap_work.grab_handle(point, view.now()):
                                    view.audio.play_ui("ui_move")
                            elif trap_work.grab(point, view.now()):
                                view.audio.play_ui("ui_move")
                    elif (event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT
                          and isinstance(trap_work, TrapInstallView)):
                        point, now = (event.x, HEIGHT - 1 - event.y), view.now()
                        if trap_work.handle_start_y is not None:
                            if trap_work.release_handle(point, now):
                                view.audio.cue("lever", now, gain=.70)
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_trap_work()
                            screen_changed = True
                        elif event.key == p.SDLK_r:
                            restart_room()
                            screen_changed = True
                        elif event.key in (p.SDLK_q, p.SDLK_e) and isinstance(trap_work, TrapInstallView):
                            trap_work.turn(-1 if event.key == p.SDLK_q else 1, view.now())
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
                            if workbench.begin_gesture(workbench.pointer, view.now()) or workbench.grab_part(workbench.pointer):
                                view.audio.play_ui("ui_move")
                    elif event.type == p.SDL_MOUSEBUTTONUP and event.button == p.SDL_BUTTON_LEFT:
                        workbench.pointer = (event.x, HEIGHT - 1 - event.y)
                        now = view.now()
                        adjusted = workbench.release_gesture(workbench.pointer, now)
                        if adjusted is not None:
                            if adjusted:
                                view.audio.cue("bone_drop", now + .10, gain=.89)
                            else:
                                view.audio.play_ui("ui_error")
                            continue
                        fitted = workbench.drop_part(workbench.pointer, now)
                        if fitted:
                            view.audio.cue("bone_drop", now + SNAP_SECONDS * .65, gain=.79)
                        elif fitted is False:
                            view.audio.play_ui("ui_error")
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_workbench()
                            screen_changed = True
                        elif event.key == p.SDLK_r:
                            restart_room()
                            screen_changed = True
                        elif event.key in (p.SDLK_e, p.SDLK_SPACE):
                            confirm_workbench()
                        elif (event.key in (p.SDLK_LEFT, p.SDLK_RIGHT) and not workbench.design.bone_pile
                              and workbench.can_fit(game, view.now())):
                            workbench.step_part(-1 if event.key == p.SDLK_LEFT else 1)
                elif isinstance(inspection_look, RoomLook):
                    if event.type == p.SDL_KEYUP:
                        inspection_look.release(event.key)
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_inspection()
                            screen_changed = True
                        elif event.key == p.SDLK_r:
                            restart_room()
                            screen_changed = True
                        elif event.key in LOOK_STEPS:
                            inspection_look.press(event.key, LOOK_STEPS[event.key])
                        elif event.key in (p.SDLK_e, p.SDLK_SPACE):
                            lever = aimed_wall_lever(game, room_camera(game, inspection_look, view.now()))
                            if lever is not None:
                                operation, _ = game.wall_lever_interaction(lever)
                                if operation:
                                    screen_changed = enter_trap_work(operation, lever)
                                elif not game.state.active:
                                    view.audio.play_ui("ui_error", cooldown=.25)
                            elif work := game.trap_work_target():
                                screen_changed = enter_trap_work(*work)
                elif isinstance(inspection_look, InspectionLook):
                    if event.type == p.SDL_MOUSEMOTION:
                        inspection_look.pointer = (event.x, HEIGHT - 1 - event.y)
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
                        point = event.x, HEIGHT - 1 - event.y
                        inspection_look.pointer = point
                        if RETURN_BUTTON.contains(point):
                            leave_inspection()
                            screen_changed = True
                        elif CONDUIT_MARK.contains(point):
                            screen_changed = confirm_inspection()
                        else:
                            for button, step in TURN_BUTTONS:
                                if button.contains(point):
                                    inspection_look.turn(step)
                                    break
                    elif event.type == p.SDL_KEYDOWN:
                        if event.key in (p.SDLK_f, p.SDLK_ESCAPE):
                            leave_inspection()
                            screen_changed = True
                        elif event.key == p.SDLK_r:
                            restart_room()
                            screen_changed = True
                        elif event.key in (p.SDLK_e, p.SDLK_SPACE):
                            screen_changed = confirm_inspection()
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_f:
                    screen_changed = enter_inspection()
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_ESCAPE:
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
                    elif (event.button == p.SDL_BUTTON_LEFT and (game.level.wall_levers or game.conduit_at())
                          and CONDUIT_ENTER.contains(view.mouse_position)):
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
                                                else BlueprintEditor(game, limit_to_discovered=view.top_down))
                            view.audio.play_ui("paper_open")
                            view.mouse_position = None
                            view.pause()
                    elif event.key == p.SDLK_F2:
                        view.show_coordinates = not view.show_coordinates
                    elif event.key in stage_keys and stage_keys[event.key] < len(levels):
                        select_room(stage_keys[event.key], replay_intro=True)
                        track_progress = False
                        feedback.replay = False
                        screen_changed = True
                    elif event.key == p.SDLK_r:
                        restart_room()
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
                        previous = game.state
                        changed = game.act(action)
                        direction = PUSH_ACTIONS.get(action, action)
                        if direction in FACING and changed:
                            view.animate_move(game, previous, direction)
                        if changed:
                            view.animate_devices(game, previous)
                            if game.state.cleared:
                                screen_changed = True
                        elif action == "interact":
                            view.chute_feedback.blocked(game, view.now())
                            view.audio.play_ui("ui_error", cooldown=.25)
                        elif not game.state.cleared and not game.failed:
                            view.audio.play_ui("bump", cooldown=.24)
            if running and isinstance(inspection_look, RoomLook) and trap_work is None and not screen_changed:
                now = view.now()
                if direction := inspection_look.movement(now):
                    previous = game.state
                    if game.act(direction):
                        inspection_look.stride = previous.player, now
                        view.animate_move(game, previous, direction)
                        view.animate_devices(game, previous)
                        if game.state.cleared or game.failed:
                            leave_inspection()
                    else:
                        view.audio.play_ui("bump", cooldown=.24)
            if (isinstance(inspection_look, InspectionLook) and inspection_look.pending_until is not None
                    and conduit_prompt(game, inspection_look.direction)[0]):
                confirm_inspection(buffer=False)
            if front_end.screen == "playing":
                play_menu.offer(game, view, intro_pages=introductions.get(game.level.id, ()))
            now = view.now()
            front_end.update(perf_counter())
            if running:
                music.update(front_end.screen, quiet=play_menu.active or blueprint_editor is not None
                             or inspection_look is not None or workbench is not None or trap_work is not None)
                view.audio.enter(game.level.id if front_end.screen == "playing" else None)
            if running and front_end.screen == "playing" and view.audio.pending:
                view.audio.tick(view.now(), game.state.player, view.play_projection(game).screen)
            if blueprint_editor is not None:
                blueprint_editor.draw(view, game)
            elif isinstance(trap_work, TrapInstallView):
                draw_trap_install_view(view, game, trap_work, room_return=isinstance(inspection_look, RoomLook))
            elif isinstance(trap_work, TrapLeverView):
                draw_trap_lever_view(view, game, trap_work,
                                     room_look=inspection_look if isinstance(inspection_look, RoomLook) else None)
            elif workbench is not None:
                draw_workbench_view(view, game, workbench)
            elif isinstance(inspection_look, RoomLook):
                draw_room_view(view, game, inspection_look)
            elif isinstance(inspection_look, InspectionLook):
                draw_conduit_view(view, game, inspection_look)
            elif front_end.screen == "playing":
                practice = game.level.id == PRACTICE_ID
                if (progress is not None and not practice and (track_progress or feedback.replay)
                        and game.state.cleared and saved_clear is not game.state):
                    progress.complete(game.level.id, game.state.moves)
                    saved_clear = game.state
                feedback.update(game, now)
                view.tutorial_hidden = play_menu.mode == "device"
                view.draw(game, index, len(levels))
                if play_menu.active:
                    play_menu.draw(view, game)
                elif isinstance(game, PracticeGame) and game.step is PracticeStep.VERIFY_WIRE:
                    open_gates = {pos for pos, (_, target, began, duration) in view.gate_motions.items()
                                  if target == 1 and now >= began + duration}
                    game.confirm_gate_open(open_gates)
                elif not practice:
                    if game.level.paint_plates and not (game.failed or game.state.cleared):
                        view.blueprint_status(game)
                    feedback.draw(view, game, index, len(levels))
            else:
                front_end.draw(view)
            p.update_canvas()
            p.SDL_SetWindowTitle(p.window, "용사가 지나간 자리 — 기초 프로토타입".encode("utf-8"))
            frames += 1
            if smoke_frames is not None and frames >= smoke_frames:
                running = False
    finally:
        if isinstance(inspection_look, RoomLook):
            p.SDL_SetRelativeMouseMode(False)
        if music:
            music.close()
        if front_end:
            front_end.close()
        if view:
            view.close()
        p.close_canvas()
