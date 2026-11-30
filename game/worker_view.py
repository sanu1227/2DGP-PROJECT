"""인부의 기록, 재생, 문양 상태를 표시한다."""

from math import cos, hypot, pi, sin, tau

import pico2d.pico2d as p

from game.device_links import device_links, draw_link_mark
from game.levels import DIRECTIONS
from game.layout import WIDTH, STATUS_Y
from game.play_effects import alpha_blend, ring
from game.worker_animation import smooth


ECHO_COLOR = (197, 137, 243)
STEP_COLOR = (233, 199, 255)
SEAL_COLOR = (123, 223, 192)
STRIDE_SECONDS = .18
STRIDE_FRAMES = (3, 0, 1)
BRACE_SECONDS = .19
WAKE_SECONDS = .24
RECORD_PULSE_SECONDS = .24
RECORD_CONFIRM_SECONDS = .42
BLOCKED_COLOR = (245, 158, 125)
BLOCKED_SECONDS = 1.35
STEP_NAMES = ("첫", "두 번째", "세 번째", "네 번째", "다섯 번째")
RECORD_COLOR = (221, 162, 251)
DORMANT_TINT = (119, 135, 158)
GATE_STYLES = {
    "open": ("통과", (123, 223, 192)),
    "held": ("통과 중", (234, 192, 111)),
    "closed": ("닫힘", (178, 188, 192)),
}


def pressed_worker_seals(game):
    """연결된 인부가 밟아서 문을 해제한 문양만 고른다."""
    return {seal for station, (seals, _) in game.level.echo_links.items()
            if station in game.level.replay_workers
            for seal in seals.values() if game.state.replay_workers.get(station) == seal}


def draw_direction_arrow(x, y, action, color):
    dx, map_dy = DIRECTIONS[action]
    dy = -map_dy
    sx, sy = -dy, dx
    tip = (x + dx * 8, y + dy * 8)
    for offset in (-1, 0, 1):
        p.draw_line(x - dx * 8 + sx * offset, y - dy * 8 + sy * offset,
                    tip[0] + sx * offset, tip[1] + sy * offset, *color)
    for side in (-1, 1):
        p.draw_line(*tip, x + dx * 2 + sx * side * 6, y + dy * 2 + sy * side * 6, *color)


def draw_worker_status(view, game, context, context_color):
    """하단에서 입력 순서, 재생 위치, 지금 건널 수 있는 문을 함께 보여준다."""
    state, level = game.state, game.level
    recording, echo = state.recording, state.echo
    if game.failed or state.cleared or (recording is None and echo is None):
        return False

    origin = recording.origin if recording else echo.origin
    seals, total = level.echo_links[origin]
    blocked = view.echo_motion.blocked_at(game, view.now()) if echo and not recording else None
    if recording:
        step = len(recording.inputs)
        slots = recording.inputs + (None,) * (total - step)
        title = "발걸음 기록"
    else:
        step = total - len(echo.remaining)
        crossing = state.player in seals and game.gate_status(state.player) == "held"
        title = "인부 재생" if origin in state.replay_workers else "분신 재생"
        if not echo.remaining and not crossing:
            previous = game.history[-1].echo if game.history else None
            if not blocked and (not previous or previous.origin != origin or not previous.remaining):
                return False
            title = "재생 완료"
        slots = (None,) * step + echo.remaining

    view.play_status_panel(WIDTH - 32, ECHO_COLOR)
    view.text(58, STATUS_Y, f"{title} {step}/{total}", 18, ECHO_COLOR)
    for index, action in enumerate(slots):
        x = 212 + 42 * index
        current = index == (step if recording else step - 1)
        border = ECHO_COLOR if current else (88, 103, 111)
        arrow_color = ECHO_COLOR if recording else (210, 215, 222)
        if blocked and index == blocked[0]:
            action = blocked[1]
            border = arrow_color = BLOCKED_COLOR
        p.draw_rectangle(x, STATUS_Y - 16, x + 34, STATUS_Y + 16, 42, 47, 57, filled=True)
        p.draw_rectangle(x, STATUS_Y - 16, x + 34, STATUS_Y + 16, *border, filled=False)
        if action is not None:
            draw_direction_arrow(x + 17, STATUS_Y, action, arrow_color)
        elif not recording:
            view.centered(x + 17, STATUS_Y, str(index + 1), 16, border)

    if recording:
        controls = "방향키로 이동 · R 기록 초기화" if origin in state.replay_workers else "방향키로 이동"
        view.text(486, STATUS_Y, controls, 16, (178, 188, 192))
    else:
        gates = []
        links_by_gate = {link.cells[-1]: link for link in device_links(level)}
        for gate in seals:
            status = game.gate_status(gate)
            if status == "held" and state.player != gate:
                status = "closed"
            if status != "closed" or len(seals) <= 2:
                gates.append((gate, status))
        for index, (gate, status) in enumerate(gates):
            x = 486 + 124 * index
            word, color = GATE_STYLES[status]
            p.draw_rectangle(x, STATUS_Y - 16, x + 112, STATUS_Y + 16, 42, 47, 57, filled=True)
            p.draw_rectangle(x, STATUS_Y - 16, x + 112, STATUS_Y + 16, *color, filled=False)
            link = links_by_gate.get(gate)
            if link:
                draw_link_mark(x + 16, STATUS_Y, link)
                view.centered(x + 68, STATUS_Y, word, 16, color)
            else:
                view.centered(x + 56, STATUS_Y, f"{level.device_labels[gate]} {word}", 16, color)
        if blocked:
            index = blocked[0]
            ordinal = STEP_NAMES[index] if index < len(STEP_NAMES) else f"{index + 1}번째"
            context, context_color = f"{ordinal} 걸음 막힘", BLOCKED_COLOR
        if context:
            left = max(750, 486 + 124 * len(gates))
            view.wrapped(left, STATUS_Y, context, width=WIDTH - left - 48, size=16, color=context_color)
    return True


class EchoMotion:
    def __init__(self):
        self.game = None
        self.motion = None
        self.direction = "down"
        self.lead = 2
        self.braced_at = None
        self.wake_at = None
        self.step_at = None
        self.confirmation = None
        self.blocked_step = None

    def blocked_at(self, game, now):
        if self.game is game and self.blocked_step and now < self.blocked_step[2]:
            return self.blocked_step[:2]
        return None

    def change(self, game, previous, now):
        if game is not self.game:
            self.game, self.motion = game, None
            self.blocked_step = None
            self.direction = "down"
            self.lead = 2
            self.braced_at = None
            self.wake_at = self.step_at = self.confirmation = None
        recording, prior = game.state.recording, previous.recording
        if recording and recording.origin in game.state.replay_workers:
            if not prior or recording.origin != prior.origin:
                self.wake_at, self.step_at = now, None
            elif recording.inputs != prior.inputs:
                self.step_at = now
        elif (prior and prior.origin in game.state.recorded_stations
              and prior.origin not in previous.recorded_stations):
            self.confirmation = (prior.origin, now)
        if self.confirmation and self.confirmation[0] not in game.state.recorded_stations:
            self.confirmation = None
        if self.braced_at and self.braced_at[0] not in game.state.recorded_stations:
            self.braced_at = None
        echo = game.state.echo
        old = previous.echo
        if not echo:
            self.blocked_step = None
            self.motion = None
            return
        same_echo = old is not None and old.origin == echo.origin
        if not same_echo or len(echo.remaining) > len(old.remaining):
            self.blocked_step = None
        elif (echo.origin in game.state.replay_workers and old.remaining and
              old.remaining[1:] == echo.remaining and old.position == echo.position):
            _, total = game.level.echo_links[echo.origin]
            self.blocked_step = (total - len(old.remaining), old.remaining[0], now + BLOCKED_SECONDS)
            self.motion = None
        origin = previous.replay_workers.get(echo.origin, echo.origin)
        previous_cell = old.position if same_echo else origin
        if not same_echo:
            self.motion = None
            self.direction = "down"
            self.lead = 2
        if previous_cell != echo.position:
            delta = (echo.position[0] - previous_cell[0], echo.position[1] - previous_cell[1])
            self.direction = next(key for key, step in DIRECTIONS.items() if step == delta)
            start = self.position_at(now) if self.motion else previous_cell
            self.motion = (start, echo.position, now)
            self.lead = 2 - self.lead
            seals, _ = game.level.echo_links.get(echo.origin, ({}, 0))
            if echo.origin in game.state.replay_workers and echo.position in seals.values():
                self.braced_at = (echo.origin, echo.position, now + STRIDE_SECONDS)

    def stride_progress(self, now):
        if self.motion is None:
            return 1
        return max(0, min(1, (now - self.motion[2]) / STRIDE_SECONDS))

    def position_at(self, now):
        start, end, _ = self.motion
        phase = self.stride_progress(now)
        fraction = .78 * phase + .22 * smooth(phase)
        return tuple(a + (b - a) * fraction for a, b in zip(start, end))

    def skeleton_sprite(self, now):
        fraction = self.stride_progress(now)
        frame = 1
        if fraction < 1:
            index = 0 if fraction < .17 else 1 if fraction < .72 else 2
            frame = (STRIDE_FRAMES[index] + self.lead) % 4
        return f"skeleton_worker_{self.direction}_{frame}"

    def brace(self, game, origin, now):
        seals, _ = game.level.echo_links.get(origin, ({}, 0))
        cell = game.state.replay_workers.get(origin)
        if cell not in seals.values():
            return 0, None
        if self.braced_at and self.braced_at[:2] == (origin, cell):
            age = (now - self.braced_at[2]) / BRACE_SECONDS
            pressure = smooth(age / .42) * (1 + .52 * (1 - smooth((age - .42) / .58)))
            return pressure, age if 0 <= age < 1 else None
        return 1, None

    def recording_pulse(self, now):
        if self.step_at is None:
            return 0
        return 1 - smooth((now - self.step_at) / RECORD_PULSE_SECONDS)

    def pose(self, game, now):
        echo = game.state.echo
        if not echo:
            return None
        position = self.position_at(now) if game is self.game and self.motion else echo.position
        return position, self.direction


def draw_skeleton_worker(art, game, origin, motion, x, y, size, now, *, sprite="skeleton_worker_down_1", salute=0):
    """기록 전에는 웅크리고, 녹화 중에는 받은 발걸음을 인부 주변에 표시한다."""
    state = game.state
    recording = state.recording
    if recording and recording.origin == origin:
        age = max(0, now - motion.wake_at) if motion.wake_at is not None else WAKE_SECONDS
        awake = smooth(age / WAKE_SECONDS)
        draw_recording_orbit(x, y - size * .37, size, age, motion.recording_pulse(now))
    else:
        awake = float(origin in state.recorded_stations)
        if motion.confirmation and motion.confirmation[0] == origin:
            age = (now - motion.confirmation[1]) / RECORD_CONFIRM_SECONDS
            if 0 <= age < 1:
                ring(x, y - size * .28, size * (.24 + .40 * smooth(age)), SEAL_COLOR, 210 * (1 - age))
    pressure, contact = motion.brace(game, origin, now)
    recording_dip = 0
    if recording and recording.origin == origin and motion.step_at is not None:
        phase = 1 - motion.recording_pulse(now)
        recording_dip = .06 * sin(pi * phase)
    echo = state.echo
    playing = echo and echo.origin == origin
    stride = motion.stride_progress(now) if playing else 1
    weight_shift = .043 * sin(pi * stride)
    height = .84 + .16 * awake + weight_shift - .09 * pressure - recording_dip - .15 * salute
    tilt = -.13 if motion.direction == "right" else .13 if motion.direction == "left" else 0
    if contact is not None:
        ring(x, y - size * .33, size * (.20 + .24 * smooth(contact)), SEAL_COLOR, 125 * (1 - contact))
    tint = None if awake == 1 else tuple(round(channel + (255 - channel) * awake) for channel in DORMANT_TINT)
    art.draw(sprite, x, y - size * .45 * (1 - height), size,
             angle=.10 * (1 - awake) + (tilt * pressure if playing else 0), height_scale=height, tint=tint)


def draw_recording_orbit(x, y, size, age, pulse):
    phase = age * tau / 1.1
    with alpha_blend():
        for index in range(8):
            angle = phase - index * tau / 12
            opacity = round((165 + 60 * pulse) * (1 - index / 9))
            radius = 3 if index == 0 else 2
            p.draw_circle(x + cos(angle) * size * (.49 + .05 * pulse),
                          y + sin(angle) * size * .21,
                          radius, *RECORD_COLOR, opacity, filled=True)


def draw_recording_progress(game, board, motion, now):
    recording = game.state.recording
    pos = game.state.replay_workers.get(recording.origin)
    if pos is None:
        return
    x, y = board.screen(pos)
    y += board.half_width * .94
    _, total = game.level.echo_links[recording.origin]
    count = len(recording.inputs)
    pulse = motion.recording_pulse(now)
    for index in range(total):
        px = round(x + (index - (total - 1) / 2) * 10)
        radius = 3 + round(pulse) if index == count - 1 else 3
        filled = index < count
        p.draw_circle(px, y, radius + 1, 29, 21, 37, filled=True)
        p.draw_circle(px, y, radius, *(RECORD_COLOR if filled else (156, 121, 183)), filled=filled)


def draw_echo_trail(game, board, *, visible=None):
    state = game.state
    if state.recording:
        pos = state.recording.origin
        inputs = state.recording.inputs
        for index, action in enumerate(inputs):
            dx, dy = DIRECTIONS[action]
            target = pos[0] + dx, pos[1] + dy
            color = STEP_COLOR if index == len(inputs) - 1 else ECHO_COLOR
            if visible is None or (pos in visible and target in visible):
                draw_step_arrow(board, pos, target, color)
            pos = target


def draw_step_arrow(board, source, target, color, *, tip_at=.62):
    sx, sy = board.screen(source)
    tx, ty = board.screen(target)
    length = max(1, hypot(tx - sx, ty - sy))
    dx, dy = (tx - sx) / length, (ty - sy) / length
    x, y = sx + (tx - sx) * tip_at, sy + (ty - sy) * tip_at
    size = max(4, min(9, board.half_width * .16))
    for side in (-1, 1):
        p.draw_line(x, y, x - (dx + side * dy) * size, y - (dy - side * dx) * size, *color)


def draw_echo_turn(game, board, motion, now, *, visible=None):
    echo = game.state.echo
    if echo is None:
        return
    seals, _ = game.level.echo_links[echo.origin]
    for gate, seal in seals.items():
        if game.echo_pressed(gate):
            if seal not in game.level.plates and (visible is None or seal in visible):
                x, y = board.screen(seal)
                ring(x, y, board.half_width * .43, SEAL_COLOR, 230)
            if visible is not None and gate not in visible:
                continue
            x, y = board.screen(gate)
            extent = board.half_width * .37
            for side in (-1, 1):
                edge = x + side * extent
                p.draw_line(edge, y - 5, edge, y + 5, *SEAL_COLOR)
                p.draw_line(edge, y + 5, edge - side * 4, y + 5, *SEAL_COLOR)
    if echo.just_stepped and motion.game is game and motion.motion and (visible is None or echo.position in visible):
        dx, dy = DIRECTIONS[motion.direction]
        x, y = echo.position
        draw_step_arrow(board, (x - dx, y - dy), echo.position, STEP_COLOR, tip_at=.8)
