"""제자리에서 둘러보는 점검 카메라와 배선관 발견 안내."""

from math import exp, pi

from game.worker_animation import smooth


HEADINGS = {"up": 0.0, "right": pi / 2, "down": pi, "left": -pi / 2}
TURN_RATE = 23.0
AIM_WINDOW = .28
CONFIRM_BUFFER = .24
LOOK_SENSITIVITY = .004
WALK_INTERVAL = .19
WALK_SECONDS = .15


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
    """시야는 자유롭게 돌고 이동 입력은 기존 격자의 한 칸을 요청한다."""

    def __init__(self, direction):
        self.yaw = HEADINGS[direction]
        self.pitch = -.07
        self.keys = {}
        self.pending_step = None
        self.next_move = 0.
        self.stride = None

    def turn(self, dx, dy):
        self.yaw = angle_delta(self.yaw + dx * LOOK_SENSITIVITY, 0.)
        self.pitch = max(-.93, min(.82, self.pitch - dy * LOOK_SENSITIVITY))

    def press(self, key, offset):
        self.keys[key] = offset
        self.pending_step = offset

    def release(self, key):
        self.keys.pop(key, None)

    def clear_movement(self):
        self.keys.clear()
        self.pending_step = None

    def movement(self, now):
        if (self.pending_step is None and not self.keys) or now < self.next_move:
            return None
        offset = self.pending_step if self.pending_step is not None else next(reversed(self.keys.values()))
        self.pending_step = None
        self.next_move = now + WALK_INTERVAL
        return nearest_heading(self.yaw + offset * pi / 2)

    def camera_position(self, player, now):
        if self.stride is None:
            return player
        start, began = self.stride
        mix = smooth((now - began) / WALK_SECONDS)
        return tuple(a + (b - a) * mix for a, b in zip(start, player))
