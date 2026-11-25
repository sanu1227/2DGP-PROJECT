"""제자리에서 둘러보는 점검 카메라와 복구 입력."""

from math import exp, pi


HEADINGS = {"up": 0.0, "right": pi / 2, "down": pi, "left": -pi / 2}
TURN_RATE = 23.0
LOOK_SENSITIVITY = .005
MAX_PITCH = .40
AIM_WINDOW = .28
RESTORE_BUFFER = .24


def angle_delta(target, current):
    return (target - current + pi) % (2 * pi) - pi


def nearest_heading(yaw):
    return min(HEADINGS, key=lambda direction: abs(angle_delta(HEADINGS[direction], yaw)))


def focused_heading(yaw, pitch):
    heading = nearest_heading(yaw)
    if abs(angle_delta(HEADINGS[heading], yaw)) <= AIM_WINDOW and abs(pitch) <= AIM_WINDOW:
        return heading
    return None


class SealLook:
    def __init__(self, direction, now):
        self.yaw = self.target_yaw = HEADINGS[direction]
        self.pitch = self.target_pitch = 0.0
        self.last_update = now
        self.pointer = None
        self.dragging = False
        self.pending_until = None

    @property
    def direction(self):
        return focused_heading(self.yaw, self.pitch)

    @property
    def target_direction(self):
        return focused_heading(self.target_yaw, self.target_pitch)

    def advance(self, now):
        elapsed = max(0, now - self.last_update)
        self.last_update = now
        step = 1 - exp(-TURN_RATE * elapsed)
        yaw_delta = angle_delta(self.target_yaw, self.yaw)
        pitch_delta = self.target_pitch - self.pitch
        self.yaw = self.target_yaw if abs(yaw_delta) < .0007 else self.yaw + step * yaw_delta
        self.pitch = self.target_pitch if abs(pitch_delta) < .0007 else self.pitch + step * pitch_delta
        if self.pending_until is not None and now > self.pending_until:
            self.pending_until = None

    def face(self, direction):
        self.target_yaw = HEADINGS[direction]
        self.target_pitch = 0.0
        self.pending_until = None

    def begin_drag(self, point):
        self.pointer = point
        self.dragging = True

    def move_pointer(self, point):
        if self.dragging:
            x, y = self.pointer
            self.target_yaw = angle_delta(self.target_yaw + (point[0] - x) * LOOK_SENSITIVITY, 0)
            pitch = self.target_pitch + (point[1] - y) * LOOK_SENSITIVITY
            self.target_pitch = max(-MAX_PITCH, min(MAX_PITCH, pitch))
            self.pending_until = None
        self.pointer = point

    def end_drag(self, point):
        self.dragging = False
        self.pointer = point

    def buffer_restore(self, now):
        self.pending_until = now + RESTORE_BUFFER
