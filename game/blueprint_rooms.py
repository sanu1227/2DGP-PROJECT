"""본편 도면에 연결할 수 있는 발판과 문의 배치."""

from dataclasses import replace

from game.levels import Level


def fit_blueprint(level, plates, doors, budget, *, rubble=(), walls=(), slots=1, blocks=(), hinged=(), hint):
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
                   hinged_gates=dict(hinged),
                   action_limit=None, minimum_actions=None, hint=hint)


def open_workspaces(level, size, bays, moves):
    """본편의 작업 구역과 장치 위치를 지정한다."""
    width, height = size
    rows = [list(row.ljust(width, "#")) for row in level.rows]
    rows.extend(["#"] * width for _ in range(height - level.height))
    for left, top, right, bottom in bays:
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                if rows[y][x] == "#":
                    rows[y][x] = "."
    for x, y in moves:
        rows[y][x] = "."
    for (x, y), (nx, ny) in moves.items():
        rows[ny][nx] = level.rows[y][x]

    def moved(cell):
        return moves.get(cell, cell)

    return replace(level, width=width, height=height, rows=tuple("".join(row) for row in rows), exit=moved(level.exit),
                   walls=frozenset((x, y) for y, row in enumerate(rows) for x, tile in enumerate(row) if tile == "#"),
                   initial_items={moved(cell): kind for cell, kind in level.initial_items.items()},
                   benches=frozenset(map(moved, level.benches)),
                   posts=frozenset(map(moved, level.posts)), levers=frozenset(map(moved, level.levers)),
                   traps=frozenset(map(moved, level.traps)), receivers=frozenset(map(moved, level.receivers)),
                   mirrors=frozenset(map(moved, level.mirrors)),
                   movable_mirrors=frozenset(map(moved, level.movable_mirrors)),
                   mirror_directions={moved(cell): direction for cell, direction in level.mirror_directions.items()},
                   sources={moved(cell): direction for cell, direction in level.sources.items()},
                   rubble=frozenset(map(moved, level.rubble)),
                   plates=frozenset(map(moved, level.plates)),
                   jobs=frozenset(map(moved, level.jobs)), timed_echoes=frozenset(map(moved, level.timed_echoes)),
                   gates={moved(cell): moved(control) for cell, control in level.gates.items()},
                   chutes={moved(inlet): moved(outlet) for inlet, outlet in level.chutes.items()},
                   echo_links={moved(station): ({moved(gate): moved(seal) for gate, seal in seals.items()}, steps)
                               for station, (seals, steps) in level.echo_links.items()},
                   replay_workers={moved(station): moved(worker) for station, worker in level.replay_workers.items()},
                   device_labels={moved(cell): label for cell, label in level.device_labels.items()})


def blueprint_rooms(levels: list[Level]) -> list[Level]:
    workspaces = {
        # 위쪽 정비실과 아래쪽 가동실을 분리한다.
        "stage_01": ((8, 8), ((1, 1, 5, 3), (2, 5, 6, 5), (2, 6, 2, 6)),
                     {(2, 1): (4, 1), (2, 3): (2, 4), (4, 3): (2, 6), (1, 4): (6, 5)}),
        # 동쪽 뼈 보관실과 조립 공간은 창고문 한 곳으로 출입한다.
        "stage_02": ((10, 9), ((5, 1, 8, 3), (8, 4, 8, 5), (1, 7, 1, 7)),
                     {(6, 2): (8, 2), (7, 5): (6, 5), (3, 5): (4, 5), (4, 3): (3, 1), (1, 6): (1, 7)}),
        # 위아래 재료실을 깊게 하고 왼쪽 중앙을 작업 공간으로 연다.
        "stage_03": ((10, 9), ((6, 1, 8, 3), (6, 5, 7, 7), (3, 3, 3, 4), (1, 7, 3, 7)),
                     {(5, 1): (8, 1), (5, 3): (8, 3), (6, 2): (7, 2), (6, 5): (7, 5), (5, 6): (7, 7),
                      (2, 3): (4, 3), (3, 2): (1, 3), (4, 2): (3, 2), (4, 5): (3, 5),
                      (3, 6): (3, 7), (1, 6): (1, 7)}),
        # 감옥 복도를 중심으로 위쪽 창고, 동쪽 부품실, 아래쪽 가동실이 갈라진다.
        "stage_04": ((13, 12), ((5, 1, 7, 3), (9, 5, 11, 6), (2, 9, 4, 10)),
                     {(10, 5): (11, 6), (3, 9): (4, 10), (2, 3): (2, 2), (3, 7): (4, 8), (5, 9): (2, 10)}),
        # 거울 통과실, 동쪽 투입실, 남쪽 조립실을 층별로 나눈다.
        "stage_05": ((13, 11), ((8, 1, 11, 4), (6, 6, 10, 8), (3, 7, 4, 9), (5, 9, 6, 9), (1, 8, 1, 9)),
                     {(6, 6): (9, 8), (5, 3): (4, 3), (7, 3): (9, 3), (8, 4): (11, 4),
                      (7, 2): (8, 2), (3, 6): (6, 6), (2, 6): (10, 7), (1, 4): (2, 1),
                      (2, 2): (3, 2), (3, 3): (2, 3), (4, 8): (4, 9), (5, 8): (6, 9),
                      (3, 5): (3, 4), (1, 7): (1, 9), (2, 7): (2, 8)}),
        # 중앙 광로의 사방에 작업실을 두고 동쪽 두 재료 구역을 확장한다.
        "stage_06": ((13, 11), ((10, 1, 11, 3), (9, 7, 11, 8), (10, 5, 10, 5), (1, 9, 1, 9)),
                     {(1, 1): (3, 1), (10, 1): (11, 1), (10, 2): (11, 3),
                      (9, 7): (10, 7), (9, 5): (10, 5), (1, 8): (1, 9)}),
        # 인부 작업장과 별도의 금고실을 둔다.
        "stage_07": ((13, 10), ((1, 6, 1, 8), (3, 8, 3, 8), (5, 6, 6, 8), (8, 8, 11, 8),
                              (9, 6, 11, 7)),
                     {(2, 4): (5, 4), (2, 5): (2, 4), (3, 7): (3, 8), (5, 7): (6, 8),
                      (9, 7): (11, 8), (9, 6): (10, 7)}),
        # 중앙에서 남쪽 정비 구역과 동쪽 상·하층 보관실이 갈라진다.
        "stage_08": ((13, 11), ((3, 2, 5, 2), (3, 3, 3, 3), (1, 7, 1, 8), (2, 8, 6, 9),
                              (5, 7, 6, 7), (8, 8, 8, 8), (9, 7, 11, 8),
                              (10, 1, 11, 2), (11, 3, 11, 3), (10, 4, 10, 5)),
                     {(9, 6): (10, 8), (6, 5): (6, 9), (6, 1): (5, 2), (2, 5): (1, 9),
                      (7, 6): (6, 6), (7, 1): (6, 1), (2, 4): (3, 4),
                      (4, 6): (5, 8), (4, 4): (4, 3), (4, 7): (4, 9),
                      (8, 1): (8, 3), (9, 1): (10, 3), (10, 1): (11, 2)}),
    }
    rooms = {
        "stage_01": dict(plates=((5, 3),), doors=((4, 5),), budget=7, rubble=((3, 3),),
                         walls=((1, 2), (3, 2), (4, 2), (5, 2), (1, 4), (3, 4), (4, 4)),
                         hint="잔해를 발판 위로 밀고 도면에서 문에 연결하세요."),
        "stage_02": dict(plates=((2, 2),), doors=((5, 3), (2, 6)), budget=6,
                         rubble=((2, 3),), walls=((1, 5), (5, 4), (6, 4), (7, 4), (5, 5)),
                         hint="같은 발판으로 창고를 열고, 복구를 마치면 출구 쪽 문으로 배선을 옮기세요."),
        "stage_03": dict(plates=((2, 4),), doors=((5, 2), (5, 5)), budget=7,
                         rubble=((2, 6),), walls=((5, 1), (2, 3), (5, 3), (3, 4)),
                         hinged=(((5, 2), "right"),),
                         hint="위아래 재료실의 문을 번갈아 열고, 함정을 가동한 뒤 돌아갈 길을 남기세요."),
        "stage_04": dict(plates=((3, 5), (1, 6)), doors=((5, 5), (8, 5)), budget=8,
                         walls=((4, 6), (1, 7), (5, 9)),
                         hint="밟히거나 무게가 실린 발판을 지금 통과할 문에 연결하세요."),
        "stage_05": dict(plates=((6, 9), (1, 5)), doors=((5, 7), (3, 6)), budget=7,
                         rubble=((2, 5),), walls=((2, 6), (8, 6), (1, 7), (2, 7), (6, 8), (7, 8), (8, 8)),
                         slots=2,
                         hinged=(((5, 4), "right"), ((7, 4), "right")),
                         hint="두 문 사이 거울을 돌려 통로를 바꾸세요. 뼈는 투입구로 보내고, 아래 발판은 배선하세요."),
        "stage_06": dict(plates=((6, 3), (2, 2)), doors=((9, 2), (2, 8)), budget=12,
                         rubble=((2, 2),), walls=((4, 3), (1, 6), (6, 6), (1, 7)), blocks=((2, 4),),
                         hint="광로로 작업실을 오가고, 도면의 회색 칸을 돌아 복귀 통로에 배선하세요."),
        "stage_07": dict(plates=((2, 4), (7, 2)), doors=((3, 6), (9, 6)), budget=11,
                         walls=((2, 5), (1, 6), (1, 7), (5, 7), (1, 8), (5, 8)), blocks=((3, 5),), slots=2,
                         hint="물건과 인부가 누른 발판을 각각 필요한 문으로 이으세요."),
        "stage_08": dict(plates=((2, 8), (3, 1)), doors=((8, 6), (8, 2)), budget=14,
                         rubble=((2, 7),),
                         walls=((9, 1), (9, 2), (7, 3), (2, 4), (5, 5), (6, 5), (7, 5),
                                (1, 7), (3, 7), (5, 7), (6, 7)),
                         slots=2,
                         hint="첫 인부로 길을 열고, 상층 배선문을 지나 두 번째 인부를 보내세요."),
    }
    campaign = []
    for level in levels:
        if layout := workspaces.get(level.id):
            level = open_workspaces(level, *layout)
        if wiring := rooms.get(level.id):
            level = fit_blueprint(level, **wiring)
        if level.id == "stage_08":
            # 왕좌실의 기록문은 무게 발판 대신 그 기록석의 인부 위치로 작동한다.
            recorded_doors = {gate: station for station, (seals, _) in level.echo_links.items()
                              for gate in seals if station in level.replay_workers}
            level = replace(level, gates=level.gates | recorded_doors)
        campaign.append(level)
    return campaign
