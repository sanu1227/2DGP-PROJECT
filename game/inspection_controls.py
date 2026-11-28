"""제자리에서 둘러보는 1인칭 점검 카메라."""

from collections import deque
from math import pi

from game.worker_animation import smooth

HEADINGS = {"up": 0.0, "right": pi / 2, "down": pi, "left": -pi / 2}
ROOM_TURN_SECONDS = .36
CONDUIT_RIM_SECONDS = .32


def angle_delta(target, current):
    return (target - current + pi) % (2 * pi) - pi


def nearest_heading(yaw):
    return min(HEADINGS, key=lambda direction: abs(angle_delta(HEADINGS[direction], yaw)))


class RoomLook:
    """탑다운에서 선 칸을 기준으로 네 방향을 점검한다."""

    def __init__(self, direction):
        self.yaw = HEADINGS[direction]
        self.turn_started = None
        self.turn_from = self.turn_to = self.yaw
        self.queued_turns = deque()
        self.pointer = None
        self.pending_confirm = False
        self.conduit_marked_at = None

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
