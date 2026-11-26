"""제자리에서 둘러보는 점검 카메라와 배선관 발견 안내."""

from collections import deque
from math import exp, pi

from game.worker_animation import smooth

HEADINGS = {"up": 0.0, "right": pi / 2, "down": pi, "left": -pi / 2}
TURN_RATE = 23.0
AIM_WINDOW = .28
CONFIRM_BUFFER = .24
ROOM_TURN_SECONDS = .36


def angle_delta(target, current):
    return (target - current + pi) % (2 * pi) - pi


def nearest_heading(yaw):
    return min(HEADINGS, key=lambda direction: abs(angle_delta(HEADINGS[direction], yaw)))


def conduit_prompt(game, direction):
    port = game.conduit_at()
    if port is None:
        return False, "탑다운에서 벽 가까이 다가가세요."
    if direction == port[1]:
        return True, "황동관이 벽 너머까지 이어져요. E로 도면에 표시하세요."
    return False, "벽에서 튀어나온 황동관을 찾아 바라보세요."


class InspectionLook:
    def __init__(self, direction, now):
        self.yaw = self.target_yaw = HEADINGS[direction]
        self.last_update = now
        self.pointer = None
        self.pending_until = None

    @property
    def direction(self):
        if abs(self.target_yaw - self.yaw) <= AIM_WINDOW:
            return self.target_direction
        return None

    @property
    def target_direction(self):
        return nearest_heading(self.target_yaw)

    def advance(self, now):
        elapsed = max(0, now - self.last_update)
        self.last_update = now
        step = 1 - exp(-TURN_RATE * elapsed)
        yaw_delta = self.target_yaw - self.yaw
        if abs(yaw_delta) < .0007:
            self.yaw = self.target_yaw = HEADINGS[self.target_direction]
        else:
            self.yaw += step * yaw_delta
        if self.pending_until is not None and now > self.pending_until:
            self.pending_until = None

    def turn(self, step):
        self.target_yaw += step * pi / 2
        self.pending_until = None

    def buffer_confirm(self, now):
        self.pending_until = now + CONFIRM_BUFFER


class RoomLook:
    """탑다운에서 선 칸을 기준으로 네 방향을 점검한다."""

    def __init__(self, direction):
        self.yaw = HEADINGS[direction]
        self.turn_started = None
        self.turn_from = self.turn_to = self.yaw
        self.queued_turns = deque()
        self.pointer = None
        self.pending_confirm = False

    @property
    def direction(self):
        return nearest_heading(self.yaw)

    @property
    def turning(self):
        return self.turn_started is not None

    def turn(self, step, now):
        self.pending_confirm = False
        if self.turning:
            self.queued_turns.append(step)
        else:
            self.start_turn(step, now)

    def start_turn(self, step, now):
        self.turn_from = self.yaw
        self.turn_to = self.yaw + step * pi / 2
        self.turn_started = now

    def advance(self, now):
        while self.turning:
            finished_at = self.turn_started + ROOM_TURN_SECONDS
            if now < finished_at:
                mix = smooth((now - self.turn_started) / ROOM_TURN_SECONDS)
                self.yaw = self.turn_from + (self.turn_to - self.turn_from) * mix
                return
            self.yaw = HEADINGS[nearest_heading(self.turn_to)]
            self.turn_started = None
            if self.queued_turns:
                self.start_turn(self.queued_turns.popleft(), finished_at)
