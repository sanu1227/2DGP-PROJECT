"""정비실과 배수로의 마력 배선 배치."""

from dataclasses import replace

from game.levels import Circuit, Level


def blueprint_rooms(levels: list[Level]) -> list[Level]:
    rooms = []
    for level in levels:
        if level.id == "stage_01":
            level = replace(level, circuits=(
                Circuit(((4, 3), (2, 3)), ("레버", "함정"), gap=((4, 4), (2, 4))),
            ))
        elif level.id == "stage_05":
            level = replace(level, circuits=(
                Circuit(((3, 5), (4, 4)), ("M1 수신기", "창고 문")),
                Circuit(((3, 1), (2, 7)), ("M2 수신기", "출구 문")),
            ), wire_limit=11, wire_blocks=frozenset({(2, 3), (3, 4)}))
        rooms.append(level)
    return rooms
