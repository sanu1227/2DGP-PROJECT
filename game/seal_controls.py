"""제자리에서 둘러보는 점검 카메라와 복구 입력."""

from math import exp, pi


HEADINGS = {"up": 0.0, "right": pi / 2, "down": pi, "left": -pi / 2}
TURN_RATE = 23.0
AIM_WINDOW = .28
RESTORE_BUFFER = .24


def angle_delta(target, current):
    return (target - current + pi) % (2 * pi) - pi


def nearest_heading(yaw):
    return min(HEADINGS, key=lambda direction: abs(angle_delta(HEADINGS[direction], yaw)))


class SealLook:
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

    def buffer_restore(self, now):
        self.pending_until = now + RESTORE_BUFFER
