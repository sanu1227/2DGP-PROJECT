"""잡고 있는 도르래 테두리를 따라가는 1인칭 작업자의 팔."""

from math import atan2, cos, sin

from game.inspection_view import polygon
from game.layout import WIDTH


ARMS_ART = "workbench_v1/pulley_grip_arms.png"
# 같은 그림의 손목 경계에서 작업복과 장갑을 나눠 합성한다.
ARMS = (
    ((44, 58, 501, 1226), (404, 210), 546, WIDTH * .27),
    ((753, 58, 1207, 1226), (850, 210), 546, WIDTH * .73),
)


def draw_arms(view, contacts, depth, separation, *, gloves):
    art = view.field_art.image(ARMS_ART)
    width, height = art.w, art.h
    scale = max(.15, min(.32, .43 / depth))
    for index, (contact, arm) in enumerate(zip(contacts, ARMS)):
        bounds, pinch, wrist_row, shoulder = arm
        left, top, right, bottom = bounds
        # 손을 놓으면 양손이 바깥쪽 아래로 빠진다.
        direction = -1 if index == 0 else 1
        x = contact[0] + direction * 47 * separation
        y = contact[1] - 143 * separation
        root = shoulder + (x - shoulder) * .37, -60.
        angle = max(-.67, min(.67, atan2(x - root[0], y - root[1])))
        c, s = cos(angle), sin(angle)

        def hand_position(px, py):
            across = (px - pinch[0]) * scale
            along = (pinch[1] - py) * scale
            return x + c * across + s * along, y - s * across + c * along

        wrist_left, wrist_right = hand_position(left, wrist_row), hand_position(right, wrist_row)
        if gloves:
            points = (wrist_left, wrist_right, hand_position(right, top), hand_position(left, top))
            uv = region_uv((left, top, right, wrist_row), width, height)
        else:
            opening = (right - left) * scale * .73
            points = ((root[0] - opening, root[1]), (root[0] + opening, root[1]),
                      wrist_right, wrist_left)
            uv = region_uv((left, wrist_row, right, bottom), width, height)
        polygon(points, (246, 237, 222), art.texture, uv)


def region_uv(bounds, width, height):
    left, top, right, bottom = bounds
    return ((left / width, bottom / height), (right / width, bottom / height),
            (right / width, top / height), (left / width, top / height))
