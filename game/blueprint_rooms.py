"""본편 도면에 연결할 수 있는 발판과 문의 배치."""

from dataclasses import replace

from game.levels import Level


def fit_blueprint(level, plates, doors, budget, *, rubble=(), walls=(), slots=1, blocks=(), ports=(),
                  hinged=(), movable_mirrors=(), wiring_required_for_exit=True, hint):
    rows = [list(row) for row in level.rows]
    for glyph, positions in (("#", walls), ("R", rubble), ("F", plates), ("G", doors), ("N", movable_mirrors)):
        for x, y in positions:
            rows[y][x] = glyph
    labels = dict(level.device_labels)
    labels.update({cell: f"배선 발판 {index}" for index, cell in enumerate(plates, 1)})
    labels.update({cell: f"배선문 {index}" for index, cell in enumerate(doors, 1)})
    return replace(level, rows=tuple("".join(row) for row in rows),
                   plates=level.plates | set(plates), paint_plates=frozenset(plates),
                   gates=level.gates | dict.fromkeys(doors), device_labels=labels,
                   walls=level.walls | set(walls), rubble=level.rubble | set(rubble),
                   movable_mirrors=level.movable_mirrors | set(movable_mirrors),
                   wire_limit=budget, wire_slots=slots, wire_blocks=frozenset(blocks),
                   wiring_required_for_exit=wiring_required_for_exit,
                   wall_conduits=level.wall_conduits | {wall for _, wall in ports},
                   conduit_ports=dict(ports),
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

    return replace(level, width=width, height=height, rows=tuple("".join(row) for row in rows),
                   start=moved(level.start), exit=moved(level.exit),
                   walls=frozenset((x, y) for y, row in enumerate(rows) for x, tile in enumerate(row) if tile == "#"),
                   initial_items={moved(cell): kind for cell, kind in level.initial_items.items()},
                   benches=frozenset(map(moved, level.benches)),
                   posts=frozenset(map(moved, level.posts)), levers=frozenset(map(moved, level.levers)),
                   traps=frozenset(map(moved, level.traps)), receivers=frozenset(map(moved, level.receivers)),
                   mirrors=frozenset(map(moved, level.mirrors)),
                   movable_mirrors=frozenset(map(moved, level.movable_mirrors)),
                   mirror_mounts=frozenset(map(moved, level.mirror_mounts)),
                   mirror_directions={moved(cell): direction for cell, direction in level.mirror_directions.items()},
                   sources={moved(cell): direction for cell, direction in level.sources.items()},
                   rubble=frozenset(map(moved, level.rubble)),
                   drop_blocks=frozenset(map(moved, level.drop_blocks)),
                   plates=frozenset(map(moved, level.plates)),
                   jobs=frozenset(map(moved, level.jobs)), timed_echoes=frozenset(map(moved, level.timed_echoes)),
                   gates={moved(cell): moved(control) for cell, control in level.gates.items()},
                   chutes={moved(inlet): moved(outlet) for inlet, outlet in level.chutes.items()},
                   echo_links={moved(station): ({moved(gate): moved(seal) for gate, seal in seals.items()}, steps)
                               for station, (seals, steps) in level.echo_links.items()},
                   replay_workers={moved(station): moved(worker) for station, worker in level.replay_workers.items()},
                   device_labels={moved(cell): label for cell, label in level.device_labels.items()})


def add_trap_station(level, trap, part, lever):
    rows = [list(row) for row in level.rows]
    for (x, y), tile in ((trap, "T"), (part, "P"), (lever, "L")):
        rows[y][x] = tile
    return replace(level, rows=tuple("".join(row) for row in rows), walls=level.walls - {trap, part, lever},
                   traps=level.traps | {trap}, levers=level.levers | {lever},
                   initial_items=level.initial_items | {part: "part"})


def palace_weight_puzzle(previous):
    level = open_workspaces(previous, (12, 12), (), {
        (8, 7): (4, 7), (10, 8): (1, 8), (8, 8): (1, 6),
    })
    level = fit_blueprint(level, plates=((7, 8), (3, 6)), doors=((6, 7), (3, 9)), budget=5,
                          walls=((3, 7),), blocks=((2, 7), (4, 7)),
                          ports=(((3, 6), (3, 7)), ((3, 8), (3, 7))),
                          hint="인부가 문양을 지난 뒤 어디에 멈출지 살펴보세요. 부품을 회수할 때도 회랑문은 열려 있어야 합니다.")
    # 기록문을 건너는 마지막 박자에 인부가 옆 발판을 눌러 안쪽 문을 유지한다.
    plate, gate = (8, 3), (7, 6)
    rows = [list(row) for row in level.rows]
    rows[plate[1]][plate[0]], rows[gate[1]][gate[0]] = "F", "G"
    return replace(level, rows=tuple("".join(row) for row in rows), plates=level.plates | {plate},
                   gates=level.gates | {gate: plate}, device_labels=level.device_labels | {plate: "P2", gate: "P2"},
                   wall_conduits=frozenset(level.conduit_ports.values()),
                   layout_revision=2, previous_layout=previous)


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
                     {(10, 5): (11, 6), (1, 9): (4, 10), (2, 3): (2, 2), (3, 7): (4, 8), (5, 9): (2, 10)}),
        # 입장 직후 두 문을 제어하는 거울만 보이고, 복귀 광로와 초소는 서쪽 석실에 둔다.
        "stage_05": ((13, 11), ((8, 1, 11, 4), (6, 6, 11, 8),
                              (3, 7, 4, 9), (5, 9, 6, 9), (1, 8, 1, 9)),
                     {(1, 1): (6, 4), (6, 6): (10, 8), (8, 1): (11, 4),
                      (7, 2): (10, 2), (4, 6): (7, 6), (2, 6): (10, 6), (1, 4): (2, 1),
                      (2, 3): (3, 2), (4, 3): (2, 3), (4, 8): (4, 9), (5, 7): (6, 7), (5, 8): (6, 9),
                      (2, 5): (3, 1), (1, 7): (1, 9), (2, 7): (2, 8)}),
        # 두 광선을 중앙실에 두고 서쪽 조작실에는 남쪽 문턱으로 드나든다.
        "stage_06": ((13, 12), ((10, 1, 11, 3), (9, 7, 11, 9), (10, 5, 10, 5),
                              (1, 9, 2, 9), (1, 10, 3, 10)),
                     {(1, 1): (3, 1), (10, 1): (11, 1), (10, 2): (11, 3),
                      (9, 7): (10, 7), (9, 5): (10, 5), (1, 8): (2, 10),
                      (1, 4): (4, 4), (1, 5): (4, 5)}),
        # 병사 창고를 넓히고 금고 뒤에 레버와 출구를 둔다.
        "stage_07": ((13, 11), ((1, 6, 1, 8), (2, 7, 3, 8), (5, 6, 6, 8), (8, 8, 11, 9),
                              (9, 6, 11, 7)),
                     {(2, 4): (5, 4), (2, 5): (2, 4), (3, 7): (2, 8), (5, 7): (6, 8),
                      (8, 6): (11, 9), (9, 6): (10, 7), (8, 7): (8, 9)}),
        # 거울은 광로 밖에서 시작하고 복귀 발판은 석벽 건너편에 둔다.
        "stage_08": ((12, 12), (),
                     {(3, 2): (4, 3), (8, 1): (8, 2), (3, 7): (7, 8), (4, 7): (8, 7)}),
    }
    rooms = {
        "stage_01": dict(plates=((5, 3),), doors=((4, 5),), budget=3, rubble=((3, 3),),
                         walls=((1, 2), (3, 2), (4, 2), (5, 2), (1, 4), (3, 4), (4, 4)),
                         ports=(((4, 3), (4, 4)), ((4, 5), (4, 4))),
                         hint="잔해를 발판 위로 밀고 벽에서 튀어나온 황동관을 살펴보세요."),
        "stage_02": dict(plates=((2, 2),), doors=((5, 3), (2, 6)), budget=6,
                         rubble=((2, 3),), walls=((1, 5), (5, 4), (6, 4), (7, 4), (5, 5)),
                         hint="같은 발판으로 창고를 열고, 복구를 마치면 출구 쪽 문으로 배선을 옮기세요."),
        "stage_03": dict(plates=((2, 4),), doors=((5, 2), (5, 5)), budget=7,
                         rubble=((2, 6),), walls=((5, 1), (2, 3), (5, 3), (3, 4), (5, 6)),
                         ports=(((3, 6), (4, 6)), ((4, 5), (4, 6))),
                         hinged=(((5, 2), "right"),),
                         wiring_required_for_exit=False,
                         hint="위아래 재료실의 문을 배선으로 열고, 복구를 마치면 출구로 돌아가세요."),
        "stage_04": dict(plates=((3, 5), (1, 6)), doors=((5, 5), (8, 5)), budget=8,
                         walls=((4, 6), (1, 7), (1, 9), (5, 9)),
                         hint="밟히거나 무게가 실린 발판을 지금 통과할 문에 연결하세요."),
        "stage_05": dict(plates=((6, 9), (1, 5)), doors=((6, 7), (3, 6)), budget=7,
                         rubble=((2, 5),), walls=((4, 3), (4, 5), (7, 1), (8, 1), (7, 2), (8, 2), (8, 3),
                                                  (2, 6), (4, 6), (6, 6), (1, 7), (2, 7), (6, 8)),
                         slots=2,
                         hinged=(((5, 4), "right"), ((7, 4), "right")),
                         hint="앞의 고정 거울을 돌려 동쪽 문을 여세요. 뼈는 투입구로 보내고, 아래 발판은 배선하세요."),
        "stage_06": dict(plates=((6, 3), (2, 2)), doors=((9, 2), (2, 8)), budget=12,
                         rubble=((2, 2),), walls=((4, 3), (3, 4), (3, 5), (1, 6), (6, 6),
                                                  (1, 7), (4, 7), (1, 8), (3, 8), (4, 8)),
                         blocks=((2, 4),),
                         hint="광로로 작업실을 오가고, 도면의 회색 칸을 돌아 복귀 통로에 배선하세요."),
        "stage_07": dict(plates=((2, 4), (7, 2)), doors=((3, 6), (9, 6)), budget=11,
                         walls=((5, 2), (2, 5), (1, 6), (8, 6), (10, 6), (1, 7), (5, 7), (1, 8), (5, 8)),
                         blocks=((3, 5),), slots=2,
                         hint="물건과 인부가 누른 발판을 각각 필요한 문으로 이으세요."),
        "stage_08": dict(plates=((7, 8),), doors=((3, 9),), budget=5,
                         ports=(((5, 8), (6, 8)), ((7, 8), (6, 8))), movable_mirrors=((4, 3),),
                         hint="광원과 수신기에 거울을 맞추고 기록문의 잠금이 풀리는 동안 건너세요. 복귀문 도선은 석벽 안을 지납니다."),
    }
    trap_stations = {
        # 납골당의 출구 통로 옆과 배수로의 복귀 통로 옆 정비 칸.
        "stage_02": ((4, 4), (3, 4), (4, 6)),
        "stage_05": ((4, 8), (3, 8), (2, 9)),
    }
    wall_levers = {
        "stage_02": {(4, 6): (5, 6)},
        "stage_04": {(4, 10): (5, 10)},
        "stage_06": {(3, 1): (3, 0)},
        "stage_07": {(11, 9): (11, 10)},
    }
    inspection_mirrors = {
        "stage_05": ((6, 3), "F로 고정 거울을 찾아 동쪽 문을 여세요. 뼈는 투입구로 보내고, 아래 발판은 배선하세요."),
    }
    campaign = []
    for level in levels:
        if layout := workspaces.get(level.id):
            level = open_workspaces(level, *layout)
        if wiring := rooms.get(level.id):
            level = fit_blueprint(level, **wiring)
        if level.id == "stage_08":
            station = (8, 2)
            seals, _ = level.echo_links[station]
            level = replace(level, echo_links={station: (seals, 5)}, timed_echoes=frozenset({station}),
                            mirror_mounts=frozenset({(3, 2), (4, 2), (3, 3), (4, 3)}))
        if level.benches:
            level = replace(level, first_person_assembly=True)
        if station := trap_stations.get(level.id):
            level = add_trap_station(level, *station)
        if level.traps:
            level = replace(level, first_person_traps=True)
        if mounts := wall_levers.get(level.id):
            level = replace(level, wall_levers=mounts)
        if optics := inspection_mirrors.get(level.id):
            mirror, hint = optics
            level = replace(level, inspection_mirrors=frozenset({mirror}), hint=hint)
        if level.id == "stage_01":
            level = replace(level, first_person_levers=True)
        if level.id == "stage_04":
            level = replace(level, wire_slots=2, wire_limit=12,
                            wall_conduits=frozenset({(6, 7)}),
                            hint="발판을 문과 연결해 무기고에 있는 뼈를 가져오세요.")
        if level.id == "stage_08":
            level = palace_weight_puzzle(level)
        campaign.append(level)
    return campaign
