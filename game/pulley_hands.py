"""잡고 있는 도르래 테두리를 따라가는 1인칭 작업자의 팔."""

from math import atan2, cos, hypot, sin, sqrt

from game.inspection_view import polygon
from game.layout import WIDTH


ARMS_ART = "workbench_v1/pulley_grip_arms.png"
UPPER_ARM_LENGTH = 292.
FOREARM_LENGTH = 218.
# 같은 그림의 손목 경계에서 작업복과 장갑을 나눠 합성한다.
ARMS = (
    ((44, 58, 501, 1226), (404, 210), (254, 546), 233, WIDTH * .30),
    ((753, 58, 1207, 1226), (850, 210), (996, 546), 1021, WIDTH * .70),
)


def draw_arms(view, contacts, depth, separation, *, gloves):
    for side, contact in enumerate(contacts):
        draw_arm(view, side, contact, depth, separation, gloves=gloves)


def arm_joints(wrist, shoulder, direction):
    """팔꿈치 위치를 고정된 위팔과 아래팔 길이로 구한다."""
    wx, wy = wrist
    across = max(-344., min(344., (wx - shoulder) * .56))
    straight = UPPER_ARM_LENGTH + FOREARM_LENGTH
    reach = max(straight - 34., min(straight - 11., hypot(across, wy + 63.)))
    above = sqrt(reach * reach - across * across)
    root = wx - across, wy - above
    ahead = (UPPER_ARM_LENGTH ** 2 - FOREARM_LENGTH ** 2 + reach ** 2) / (2 * reach)
    outward = direction * sqrt(UPPER_ARM_LENGTH ** 2 - ahead ** 2)
    ux, uy = across / reach, above / reach
    elbow = root[0] + ux * ahead + uy * outward, root[1] + uy * ahead - ux * outward
    return root, elbow


def draw_arm(view, side, contact, depth, separation, *, gloves):
    art = view.field_art.image(ARMS_ART)
    width, height = art.w, art.h
    scale = max(.185, min(.315, .50 / depth))
    palm_width, palm_length = scale * 1.06, scale * .92
    bounds, pinch, cuff, sleeve_center, shoulder = ARMS[side]
    left, top, right, bottom = bounds
    cuff_x, wrist_row = cuff
    direction = -1 if side == 0 else 1
    x = contact[0] + direction * 38 * separation
    y = contact[1] - 124 * separation
    neutral_wrist = x + (cuff_x - pinch[0]) * palm_width, y + (pinch[1] - wrist_row) * palm_length
    _, guide_elbow = arm_joints(neutral_wrist, shoulder, direction)
    bend = atan2(neutral_wrist[0] - guide_elbow[0], neutral_wrist[1] - guide_elbow[1])
    angle = max(-.67, min(.67, bend * .80 - direction * .14 * separation))
    c, s = cos(angle), sin(angle)

    def hand_position(px, py):
        across = (px - pinch[0]) * palm_width
        along = (pinch[1] - py) * palm_length
        return x + c * across + s * along, y - s * across + c * along

    def draw(points, rows):
        polygon(points, (246, 237, 222), art.texture,
                region_uv((left, rows[0], right, rows[1]), width, height))

    wrist_left, wrist_right = hand_position(left, wrist_row), hand_position(right, wrist_row)
    if gloves:
        draw((wrist_left, wrist_right, hand_position(right, top), hand_position(left, top)), (top, wrist_row))
        return

    wrist_x, wrist_y = hand_position(cuff_x, wrist_row)
    (root_x, root_y), (elbow_x, elbow_y) = arm_joints((wrist_x, wrist_y), shoulder, direction)
    upper_x, upper_y = (elbow_x - root_x) / UPPER_ARM_LENGTH, (elbow_y - root_y) / UPPER_ARM_LENGTH
    fore_x, fore_y = (wrist_x - elbow_x) / FOREARM_LENGTH, (wrist_y - elbow_y) / FOREARM_LENGTH
    elbow_row = wrist_row + round((bottom - wrist_row) * .48)

    def sleeve_edge(x, y, direction_x, direction_y, scale):
        # 그림의 투명 여백을 빼고 실제 소매 중심을 팔뼈에 맞춘다.
        length = hypot(direction_x, direction_y)
        dx, dy = direction_y * scale / length, -direction_x * scale / length
        return ((x + (left - sleeve_center) * dx, y + (left - sleeve_center) * dy),
                (x + (right - sleeve_center) * dx, y + (right - sleeve_center) * dy))

    # 관절 주변만 둥글게 이어서 소매가 팔꿈치에서 꺾이지 않게 한다.
    curve = 43.
    start = sleeve_edge(elbow_x - upper_x * curve, elbow_y - upper_y * curve, upper_x, upper_y, scale * 1.43)
    middle = sleeve_edge(elbow_x + (fore_x - upper_x) * curve * .25,
                         elbow_y + (fore_y - upper_y) * curve * .25,
                         upper_x + fore_x, upper_y + fore_y, scale * 1.45)
    end = sleeve_edge(elbow_x + fore_x * curve, elbow_y + fore_y * curve, fore_x, fore_y, scale * 1.38)
    # 카메라 쪽 소매 끝을 화면 밖으로 보내, 높이 들었을 때도 몸에서 이어져 보이게 한다.
    near_clip = max(0., (root_y + 22.) / max(.45, upper_y))
    root = sleeve_edge(root_x - upper_x * near_clip, root_y - upper_y * near_clip,
                       0., 1., scale * 1.60)
    edges = (root, start, middle, end, (wrist_left, wrist_right))
    rows = (bottom, elbow_row + 51, elbow_row, elbow_row - 51, wrist_row)
    for (low, high), (lower_row, upper_row) in zip(zip(edges, edges[1:]), zip(rows, rows[1:])):
        draw((low[0], low[1], high[1], high[0]), (upper_row, lower_row))


def region_uv(bounds, width, height):
    left, top, right, bottom = bounds
    return ((left / width, bottom / height), (right / width, bottom / height),
            (right / width, top / height), (left / width, top / height))
