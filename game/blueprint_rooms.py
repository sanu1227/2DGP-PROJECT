"""본편 도면에 연결할 수 있는 발판과 문의 배치."""

from dataclasses import replace

from game.levels import Level


def fit_blueprint(level, plates, doors, budget, *, rubble=(), walls=(), slots=1, blocks=(), hint):
    rows = [list(row) for row in level.rows]
    for glyph, positions in (("#", walls), ("R", rubble), ("F", plates), ("G", doors)):
        for x, y in positions:
            rows[y][x] = glyph
    labels = dict(level.device_labels)
    labels.update({cell: f"배선 발판 {index}" for index, cell in enumerate(plates, 1)})
    labels.update({cell: f"배선문 {index}" for index, cell in enumerate(doors, 1)})
    return replace(level, rows=tuple("".join(row) for row in rows),
                   plates=level.plates | set(plates), paint_plates=frozenset(plates),
                   gates=level.gates | dict.fromkeys(doors), device_labels=labels,
                   walls=level.walls | set(walls), rubble=level.rubble | set(rubble),
                   wire_limit=budget, wire_slots=slots, wire_blocks=frozenset(blocks),
                   minimum_actions=None, hint=hint)


def blueprint_rooms(levels: list[Level]) -> list[Level]:
    rooms = {
        "stage_01": dict(plates=((3, 2),), doors=((2, 4),), budget=4, rubble=((2, 2),),
                         hint="잔해를 발판 위로 밀고 도면에서 문에 연결하세요."),
        "stage_02": dict(plates=((2, 2),), doors=((5, 3), (2, 6)), budget=8,
                         rubble=((2, 3),), walls=((1, 5),),
                         hint="같은 발판으로 창고를 열고, 복구를 마치면 출구 쪽 문으로 배선을 옮기세요."),
        "stage_03": dict(plates=((2, 4),), doors=((5, 2), (5, 5)), budget=11,
                         rubble=((2, 5),), blocks=((2, 3),),
                         hint="위아래 재료실의 문을 번갈아 열고, 함정을 가동한 뒤 돌아갈 길을 남기세요."),
        "stage_04": dict(plates=((3, 5), (1, 6)), doors=((5, 5), (8, 5)), budget=12,
                         blocks=((4, 6),), hint="밟히거나 무게가 실린 발판을 지금 통과할 문에 연결하세요."),
        "stage_05": dict(plates=((5, 6), (1, 5)), doors=((5, 7), (3, 7)), budget=9,
                         rubble=((1, 5),), slots=2,
                         hint="벽 너머로 보낸 뼈로 발판을 눌러 재료실을 열 수 있어요."),
        "stage_06": dict(plates=((6, 3), (2, 2)), doors=((9, 2), (2, 8)), budget=14,
                         rubble=((2, 2),), walls=((1, 7),),
                         hint="광로로 구역을 오가고, 도면으로 작업실과 복귀 통로의 문을 여세요."),
        "stage_07": dict(plates=((2, 5), (7, 2)), doors=((3, 6), (9, 5)), budget=12, slots=2,
                         hint="물건과 인부가 누른 발판을 각각 필요한 문으로 이으세요."),
        "stage_08": dict(plates=((3, 7), (3, 1)), doors=((8, 6), (8, 2)), budget=18,
                         rubble=((3, 7),), slots=2,
                         hint="두 발판의 신호로 상층 보관 구역과 출구 통로를 여세요."),
    }
    return [fit_blueprint(level, **rooms[level.id]) if level.id in rooms else level for level in levels]
