"""본편 각 방의 도면 단자, 중계점, 도선 제약."""

from dataclasses import replace

from game.levels import Circuit, Level


def blueprint_rooms(levels: list[Level]) -> list[Level]:
    rooms = {
        "stage_01": dict(circuits=(
                Circuit(((4, 3), (2, 3)), ("레버", "함정"), gap=((4, 4), (2, 4))),
        )),
        "stage_02": dict(circuits=(
            Circuit(((1, 1), (3, 5)), ("전원 단자", "조립 작업대")),
        ), wire_limit=8, wire_blocks=frozenset({(2, 3)})),
        "stage_03": dict(circuits=(
            Circuit(((4, 2), (4, 5)), ("위쪽 함정", "아래쪽 함정")),
        ), wire_limit=11, wire_blocks=frozenset({(2, 3)})),
        "stage_04": dict(circuits=(
            Circuit(((1, 6), (8, 5)), ("P3 발판", "부품 창고 문")),
        ), wire_limit=12, wire_blocks=frozenset({(2, 6), (4, 6)})),
        "stage_05": dict(circuits=(
            Circuit(((3, 5), (4, 4)), ("M1 수신기", "창고 문"), relays=((3, 3),)),
            Circuit(((3, 1), (2, 7)), ("M2 수신기", "출구 문")),
        ), wire_limit=11, wire_blocks=frozenset({(1, 3)})),
        "stage_06": dict(circuits=(
            Circuit(((1, 5), (8, 7)), ("M1 수신기", "남쪽 정비실 문"), relays=((5, 6),)),
        ), wire_limit=12, wire_blocks=frozenset({(6, 6)})),
        "stage_07": dict(circuits=(
            Circuit(((1, 1), (4, 3)), ("J1 인부 발판", "첫 번째 인부 문"), relays=((1, 2), (4, 1))),
        ), wire_limit=9, wire_blocks=frozenset({(2, 1)})),
        "stage_08": dict(circuits=(
            Circuit(((4, 7), (7, 6)), ("M1 수신기", "출구 통로 문"), relays=((5, 5),)),
            Circuit(((9, 4), (9, 1)), ("J2 인부 발판", "보관실 문")),
        ), wire_limit=11, wire_blocks=frozenset({(9, 3)}), parallel_wires=True),
    }
    return [replace(level, **rooms[level.id]) if level.id in rooms else level for level in levels]
