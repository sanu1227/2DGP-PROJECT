"""동작별 수리공 자세와 손에 닿는 프레임을 계산한다."""

from dataclasses import dataclass, replace
from math import pi, sin

from game.levels import DIRECTIONS


@dataclass(frozen=True)
class Gesture:
    frames: tuple
    contact: float


# 각 자세는 (진행률, 무릎 굽힘, 손 뻗기) 순이다.
GESTURES = {
    "pickup": Gesture(((0, 0, 0), (.42, 1, 1), (.51, .97, .94), (.75, .37, .31), (1, 0, 0)), .42),
    "drop": Gesture(((0, 0, 0), (.57, 1, 1), (.69, .85, .82), (1, 0, 0)), .57),
    "install": Gesture(((0, 0, 0), (.39, .64, .83), (.55, .64, .72), (.66, .98, 1),
                        (.77, .81, .93), (1, 0, 0)), .66),
    "lever": Gesture(((0, 0, 0), (.33, .35, 1), (.49, .40, .98), (.60, .48, .96),
                      (.74, .26, .70), (1, 0, 0)), .60),
    "deliver": Gesture(((0, 0, 0), (.29, .13, .62), (.54, .46, 1), (.64, .42, .90), (1, 0, 0)), .54),
    "assemble": Gesture(((0, 0, 0), (.28, .35, .74), (.41, .55, .87), (.48, .43, .77),
                         (.56, .68, 1), (.70, .47, .71), (1, 0, 0)), .56),
    "deploy": Gesture(((0, 0, 0), (.25, .38, .54), (.57, .88, 1), (.69, .76, .91), (1, 0, 0)), .57),
    "rotate": Gesture(((0, .07, .18), (.22, .23, 1), (.78, .25, 1), (1, 0, 0)), .50),
    "send_bone": Gesture(((0, 0, 0), (.29, .15, .73), (.61, .36, 1), (1, 0, 0)), .61),
}

# 투명 여백을 포함한 아틀라스의 운반 자세에서 양 손 사이의 중심.
TOPDOWN_HAND = {"down": (0, .69), "up": (0, .44), "left": (-.24, .55), "right": (.24, .55)}
BREATH_SECONDS = 2.8
RUBBLE_BRACE = .18
RUBBLE_CATCH_START = .43
RUBBLE_CATCH_END = .56


def smooth(value):
    value = max(0, min(1, value))
    return value * value * (3 - 2 * value)


def rubble_slide_phase(progress, brace):
    return max(0, min(1, (progress - brace) / (1 - brace)))


def rubble_travel(progress, brace):
    phase = rubble_slide_phase(progress, brace)
    # 돌이 바닥의 턱에 걸린 뒤 다시 밀려 나가는 위치를 연속적으로 보간한다.
    first_slide = smooth(phase / RUBBLE_CATCH_START)
    second_slide = smooth((phase - RUBBLE_CATCH_END) / (1 - RUBBLE_CATCH_END))
    return .40 * first_slide + .60 * second_slide


@dataclass(frozen=True)
class WorkerAction:
    kind: str
    origin: tuple
    target: tuple
    before_item: str | None
    after_item: str | None
    began: float
    seconds: float
    initial_floor_scale: float = 0
    grip_side: int = 1

    def progress(self, now):
        return max(0, min(1, (now - self.began) / self.seconds))

    @property
    def contact(self):
        return GESTURES[self.kind].contact

    @property
    def direction(self):
        dx = self.target[0] - self.origin[0]
        dy = self.target[1] - self.origin[1]
        return next((name for name, delta in DIRECTIONS.items() if delta == (dx, dy)), None)

    def reaches(self, now):
        phase = self.progress(now)
        frames = GESTURES[self.kind].frames
        for (start, bend, reach), (end, next_bend, next_reach) in zip(frames, frames[1:]):
            if phase <= end:
                mix = smooth((phase - start) / (end - start))
                return bend + (next_bend - bend) * mix, reach + (next_reach - reach) * mix
        return 0, 0

    def lift_from_floor(self, now):
        return 1 - smooth((self.progress(now) - self.contact) / (1 - self.contact))


@dataclass(frozen=True)
class CarryHandoff:
    item: str
    target: tuple
    floor_scale: float
    began: float

    def remaining(self, now):
        return self.floor_scale * (1 - smooth((now - self.began) / .10))


@dataclass(frozen=True)
class WorkerPose:
    upper: str
    boots: str
    height: float
    shift: tuple
    grip: tuple
    item: str | None
    item_floor_scale: float
    split_layers: bool = False

    def layers(self):
        dx, dy = self.shift
        # 호흡은 원위치에서도 발 레이어를 유지해 프레임 사이의 픽셀 흔들림을 막는다.
        if not self.split_layers and self.upper == self.boots and self.shift == (0, 0):
            return ((self.upper, 0, 0, None),)
        seam, bottom = 212, 248
        return ((self.boots, 0, 0, (seam - 8, bottom)), (self.upper, dx, dy, (0, seam)))

    def item_position(self, feet, floor):
        hand_x, hand_y = feet[0] + self.grip[0], feet[1] + self.grip[1]
        ratio = self.item_floor_scale
        return hand_x + (floor[0] - hand_x) * ratio, hand_y + (floor[1] - hand_y) * ratio

    def reach_toward(self, feet, point, weight, body_size):
        limit = .14 * body_size
        dx = max(-limit, min(limit, point[0] - feet[0] - self.grip[0])) * weight
        dy = max(-limit, min(limit, point[1] - feet[1] - self.grip[1])) * weight
        return replace(self, shift=(self.shift[0] + dx, self.shift[1] + dy),
                       grip=(self.grip[0] + dx, self.grip[1] + dy))


def sample_pose(direction, body_size, rest_height, walk, carrying, action, now, *,
                push=None, rubble_brace=None, stride=0, idle_age=None):
    """상체를 움직여도 발은 밟고 있던 자리에 둔다."""
    hand_x, hand_row = TOPDOWN_HAND[direction]
    forward_x, forward_y = DIRECTIONS[direction]
    upper = "carry" if carrying else walk
    boots = walk if walk != "idle" else upper
    item, floor_scale = carrying, 0
    bend = reach = 0
    rise = sway = 0
    breathing = False
    if action:
        bend, reach = action.reaches(now)
        phase, contact = action.progress(now), action.contact
        upper, boots = "carry", "idle"
        if action.kind == "pickup":
            floor_scale = action.lift_from_floor(now)
        elif action.kind in ("drop", "install", "deliver", "deploy", "send_bone"):
            floor_scale = action.initial_floor_scale + (1 - action.initial_floor_scale) * smooth(phase / contact)
            item = action.before_item if phase < contact else None
        elif action.kind == "assemble":
            if phase < contact:
                item = action.before_item
                floor_scale = smooth(phase / contact)
            else:
                item = action.after_item
                floor_scale = action.lift_from_floor(now)
    elif push is not None:
        upper = "carry"
        release = 1 - smooth((push - .76) / .24)
        if rubble_brace is None:
            load = (.45 + .55 * smooth(push / .2)) * release
            bend, reach = .70 * load, .98 * load
        else:
            load = (.28 + .72 * smooth(push / max(.12, rubble_brace))) * release
            slide = rubble_slide_phase(push, rubble_brace)
            strain = smooth((slide - RUBBLE_CATCH_START + .14) / .14)
            strain *= 1 - smooth((slide - RUBBLE_CATCH_END) / .17)
            bend, reach = .82 * load + .14 * strain, .98 * load
        if rubble_brace and push < rubble_brace:
            boots = "idle"
        else:
            boots = "walk_a" if push < .73 else "walk_b"
    elif stride:
        # 딛기 직전에는 무릎을 살짝 굽히고, 들고 있는 물건은 상체와 함께 움직인다.
        progress = abs(stride)
        bend = .14 * sin(pi * smooth((progress - .58) / .42))
        rise = .027 * sin(pi * progress)
        sway = .024 * sin(pi * stride)
    elif walk == "idle" and idle_age is not None:
        # 발 레이어는 고정하고 상체만 올린다. 운반 중에는 손과 짐도 따라간다.
        breathing = True
        phase = (idle_age / BREATH_SECONDS) % 1
        rise = (.022 if carrying else .028) * sin(pi * phase) ** 2

    height = rest_height * (1 - .25 * bend)
    shift = (body_size * (.14 * reach * forward_x + sway),
             body_size * (rise - .09 * bend))
    # 발 기준 높이로 변환해서 스프라이트 압축과 손에 든 물건이 함께 움직이게 한다.
    grip = (hand_x * body_size + shift[0], (1 - hand_row) * body_size * height + shift[1])
    return WorkerPose(upper, boots, height, shift, grip, item, floor_scale, split_layers=breathing)


def blueprint_pose(progress, size, feet):
    """허리 주머니로 손을 내렸다가, 가슴 앞으로 도면을 들어 펼친다."""
    lift = smooth((progress - .15) / .36)
    spread = smooth((progress - .35) / .55)
    reach = smooth(progress / .18) * (1 - lift)
    bend = .11 * reach + .024 * spread
    shift = (size * .086 * reach, -size * (.085 * reach + .024 * spread))
    hand_x = .30 * (1 - lift)
    grip = (size * hand_x, size * (.155 + .142 * lift) * (1 - bend))
    upper = "carry" if progress >= .12 else "idle"
    pose = WorkerPose(upper, "idle", 1 - bend, shift, grip, None, 0)
    width = size * (.115 + .57 * spread)
    height = size * (.29 + .035 * spread)
    x, y = feet[0] + grip[0], feet[1] + grip[1]
    bounds = x - width / 2, y - height / 2, x + width / 2, y + height / 2
    return pose, bounds, smooth((progress - .11) / .15)
