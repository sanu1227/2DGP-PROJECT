"""잡고 있는 도르래 테두리를 따라가는 1인칭 작업자의 팔."""

from math import atan2, cos, sin

from game.inspection_view import polygon
from game.layout import WIDTH


ARMS_ART = "workbench_v1/pulley_grip_arms.png"
# 같은 그림의 손목 경계에서 작업복과 장갑을 나눠 합성한다.
ARMS = (
    ((44, 58, 501, 1226), (404, 210), 546, WIDTH * .30),
    ((753, 58, 1207, 1226), (850, 210), 546, WIDTH * .70),
)


def draw_arms(view, contacts, depth, separation, *, gloves):
    for side, contact in enumerate(contacts):
        draw_arm(view, side, contact, depth, separation, gloves=gloves)


def draw_arm(view, side, contact, depth, separation, *, gloves):
    art = view.field_art.image(ARMS_ART)
    width, height = art.w, art.h
    scale = max(.15, min(.32, .43 / depth))
    bounds, pinch, wrist_row, shoulder = ARMS[side]
    left, top, right, bottom = bounds
    direction = -1 if side == 0 else 1
    x = contact[0] + direction * 38 * separation
    y = contact[1] - 124 * separation
    root_x = shoulder + (x - shoulder) * .28
    root_y = -56.
    bend = atan2(x - root_x, max(45., y - root_y))
    angle = max(-.64, min(.64, bend * .89 - direction * .16 * separation))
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

    # 팔꿈치를 화면 바깥쪽으로 굽히되 손목은 장갑의 경계에 붙여 둔다.
    wrist_x = (wrist_left[0] + wrist_right[0]) / 2
    wrist_y = (wrist_left[1] + wrist_right[1]) / 2
    elbow_x = root_x + (wrist_x - root_x) * .53 + direction * (25. + 22. * separation)
    elbow_y = root_y + (wrist_y - root_y) * .50
    elbow_angle = atan2(wrist_x - elbow_x, max(40., wrist_y - elbow_y))
    shoulder_width = (right - left) * scale * .74
    elbow_width = (right - left) * scale * .60
    dx, dy = cos(elbow_angle) * elbow_width, -sin(elbow_angle) * elbow_width
    elbow_left, elbow_right = (elbow_x - dx, elbow_y - dy), (elbow_x + dx, elbow_y + dy)
    elbow_row = wrist_row + round((bottom - wrist_row) * .48)
    draw(((root_x - shoulder_width, root_y), (root_x + shoulder_width, root_y),
          elbow_right, elbow_left), (elbow_row, bottom))
    draw((elbow_left, elbow_right, wrist_right, wrist_left), (wrist_row, elbow_row))


def region_uv(bounds, width, height):
    left, top, right, bottom = bounds
    return ((left / width, bottom / height), (right / width, bottom / height),
            (right / width, top / height), (left / width, top / height))
