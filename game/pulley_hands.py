"""잡고 있는 도르래 테두리를 따라가는 1인칭 작업자의 팔."""

from math import atan2, cos, hypot, sin, sqrt

from game.inspection_view import polygon
from game.layout import WIDTH


ARMS_ART = "workbench_v1/pulley_grip_arms.png"
UPPER_ARM_LENGTH = 304.
FOREARM_LENGTH = 226.
# 같은 그림의 손목 경계에서 작업복과 장갑을 나눠 합성한다.
ARMS = (
    ((44, 58, 501, 1226), (404, 210), 546, WIDTH * .30),
    ((753, 58, 1207, 1226), (850, 210), 546, WIDTH * .70),
)


def draw_arms(view, contacts, depth, separation, *, gloves):
    for side, contact in enumerate(contacts):
        draw_arm(view, side, contact, depth, separation, gloves=gloves)


def arm_joints(wrist, shoulder, direction):
    """팔꿈치 위치를 고정된 위팔과 아래팔 길이로 구한다."""
    wx, wy = wrist
    across = max(-344., min(344., (wx - shoulder) * .56))
    reach = max(496., min(UPPER_ARM_LENGTH + FOREARM_LENGTH - 11., hypot(across, wy + 63.)))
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
    scale = max(.16, min(.29, .43 / depth))
    bounds, pinch, wrist_row, shoulder = ARMS[side]
    left, top, right, bottom = bounds
    direction = -1 if side == 0 else 1
    x = contact[0] + direction * 38 * separation
    y = contact[1] - 124 * separation
    neutral_wrist = x + ((left + right) * .5 - pinch[0]) * scale, y + (pinch[1] - wrist_row) * scale
    _, guide_elbow = arm_joints(neutral_wrist, shoulder, direction)
    bend = atan2(neutral_wrist[0] - guide_elbow[0], neutral_wrist[1] - guide_elbow[1])
    angle = max(-.67, min(.67, bend * .80 - direction * .14 * separation))
    c, s = cos(angle), sin(angle)

    def hand_position(px, py):
        across = (px - pinch[0]) * scale
        along = (pinch[1] - py) * scale
        return x + c * across + s * along, y - s * across + c * along

    def draw(points, rows):
        polygon(points, (246, 237, 222), art.texture,
                region_uv((left, rows[0], right, rows[1]), width, height))

    wrist_left, wrist_right = hand_position(left, wrist_row), hand_position(right, wrist_row)
    if gloves:
        draw((wrist_left, wrist_right, hand_position(right, top), hand_position(left, top)), (top, wrist_row))
        return

    wrist_x = (wrist_left[0] + wrist_right[0]) / 2
    wrist_y = (wrist_left[1] + wrist_right[1]) / 2
    (root_x, root_y), (elbow_x, elbow_y) = arm_joints((wrist_x, wrist_y), shoulder, direction)
    upper_x, upper_y = (elbow_x - root_x) / UPPER_ARM_LENGTH, (elbow_y - root_y) / UPPER_ARM_LENGTH
    fore_x, fore_y = (wrist_x - elbow_x) / FOREARM_LENGTH, (wrist_y - elbow_y) / FOREARM_LENGTH
    shoulder_width = (right - left) * scale * .74
    elbow_width = (right - left) * scale * .60
    elbow_row = wrist_row + round((bottom - wrist_row) * .48)

    def sleeve_edge(x, y, direction_x, direction_y):
        length = hypot(direction_x, direction_y)
        dx, dy = elbow_width * direction_y / length, -elbow_width * direction_x / length
        return (x - dx, y - dy), (x + dx, y + dy)

    # 관절 주변만 둥글게 이어서 소매가 팔꿈치에서 꺾이지 않게 한다.
    curve = 43.
    start = sleeve_edge(elbow_x - upper_x * curve, elbow_y - upper_y * curve, upper_x, upper_y)
    middle = sleeve_edge(elbow_x + (fore_x - upper_x) * curve * .25,
                         elbow_y + (fore_y - upper_y) * curve * .25, upper_x + fore_x, upper_y + fore_y)
    end = sleeve_edge(elbow_x + fore_x * curve, elbow_y + fore_y * curve, fore_x, fore_y)
    edges = (((root_x - shoulder_width, root_y), (root_x + shoulder_width, root_y)),
             start, middle, end, (wrist_left, wrist_right))
    rows = (bottom, elbow_row + 51, elbow_row, elbow_row - 51, wrist_row)
    for (low, high), (lower_row, upper_row) in zip(zip(edges, edges[1:]), zip(rows, rows[1:])):
        draw((low[0], low[1], high[1], high[0]), (upper_row, lower_row))


def region_uv(bounds, width, height):
    left, top, right, bottom = bounds
    return ((left / width, bottom / height), (right / width, bottom / height),
            (right / width, top / height), (left / width, top / height))
