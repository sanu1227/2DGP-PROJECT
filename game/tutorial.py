"""방의 장치 안내와 1번 방의 현재 연습 목표를 계산한다."""

from dataclasses import dataclass

from game.levels import Level, Pos
from game.mechanics import mirror_cells
from game.model import ITEM_NAMES, Game, State


@dataclass(frozen=True)
class TutorialHint:
    step: int
    title: str
    instruction: str
    target: Pos | None
    target_label: str = ""
    complete: bool = False
    persistent: bool = False


@dataclass(frozen=True)
class DeviceLesson:
    kind: str
    title: str
    instruction: str
    target: Pos


def device_lessons(level: Level, state: State | None = None) -> tuple[DeviceLesson, ...]:
    """현재 방의 물건과 장치에서 실제로 할 수 있는 행동을 설명한다."""
    lessons = []
    items = level.initial_items if state is None else state.items
    for kind, instruction in (
        ("part", "함정 하나를 고치는 데 부품 하나가 필요해요."),
        ("bone", "해골 병사를 만드는 재료예요."),
        ("soldier", "초소에 바로 배치할 수 있는 병사예요."),
    ):
        target = min((pos for pos, item in items.items() if item == kind), default=None)
        if target is not None:
            lessons.append(DeviceLesson(kind, ITEM_NAMES[kind], instruction, target))
    if level.traps and level.levers:
        lessons.append(DeviceLesson("trap", "함정", "부품을 들고 함정 칸에서 설치해요.", min(level.traps)))
        lever_hint = "함정을 모두 설치한 뒤 레버 옆에서\n빈손으로 레버를 당겨요."
        lessons.append(DeviceLesson("trap", "가동 레버", lever_hint, min(level.levers)))
    if level.benches and level.posts:
        assembly_hint = ("뼈를 두 번 가져와 조합대 옆에서 각각 E를 눌러요.\n"
                         "두 번째에는 1인칭에서 바로 뼈 조각을 맞춰요."
                         if level.first_person_assembly else
                         "작업대 옆 칸에서 뼈를 한 묶음씩 넣어요.\n"
                         "같은 작업대에 두 묶음을 모으면 병사가 완성돼요.")
        lessons.extend((
            DeviceLesson("assembly", "조합대" if level.first_person_assembly else "작업대",
                         assembly_hint, min(level.benches)),
            DeviceLesson("assembly", "초소", "병사를 배치하면 이 칸을 지나갈 수 없어요.", min(level.posts)),
        ))
    fixed_plate_links = [(gate, control) for gate, control in level.gates.items() if control in level.plates]
    if fixed_plate_links:
        gate, plate = min(fixed_plate_links)
        lessons.extend((
            DeviceLesson("plate", "발판", "직접 밟거나 물건을 올려 연결문을 열어요.", plate),
            DeviceLesson("plate", "연결문", "발판이 비면 문이 닫혀요.", gate),
        ))
    if level.chutes:
        inlet, outlet = min(level.chutes.items())
        lessons.extend((
            DeviceLesson("chute", "뼈 투입구", "뼈를 넣으면 연결된 배출구로 나와요.", inlet),
            DeviceLesson("chute", "배출구", "배출구 칸을 비워 두어야 뼈를 보낼 수 있어요.", outlet),
        ))
    rubble = level.rubble if state is None else state.rubble
    if rubble:
        if level.seal and level.seal.slab:
            stone = next(iter(rubble & level.rubble_track), level.seal.slab)
            lessons.append(DeviceLesson("seal_slab", "차수판", "빈손으로 차수판을 레일 끝까지 밀어 물살을 줄여요.", stone))
        elif level.rubble_track:
            lessons.append(DeviceLesson("beam_switch", "차광 블록", "블록을 밀어 광선을 가려요.\n"
                                        "빛이 닿는 수신기에 따라 열리는 문이 달라져요.", min(rubble)))
        else:
            lessons.append(DeviceLesson("rubble", "잔해", "빈손으로 잔해를 향해 움직이면 한 칸 밀 수 있어요.", min(rubble)))
    movable = level.movable_mirrors if state is None else state.movable_mirrors
    mirrors = level.mirrors if state is None else mirror_cells(level, state)
    fixed = mirrors - movable
    if movable:
        lessons.append(DeviceLesson("mirror", "이동 거울", "빈손으로 거울을 향해 움직이면 밀 수 있어요.\n"
                                    "옆 칸에서 거울을 돌려 빛의 방향을 바꿔요.", min(movable)))
    if fixed:
        lessons.append(DeviceLesson("fixed_mirror", "고정 거울", "빈손으로 거울 옆 칸에 서서 돌려요.\n"
                                    "빛은 거울의 화살표 방향으로 나가요.", min(fixed)))
    if level.receivers:
        lessons.append(DeviceLesson("receiver", "빛 수신기", "빛이 수신기에 닿는 동안 연결문이 열려요.", min(level.receivers)))
    worker_doors = [gate for gate, station in level.gates.items()
                    if station in level.replay_workers and station not in level.timed_echoes]
    if worker_doors:
        lessons.append(DeviceLesson("worker_door", "인부 전용 문",
                                    "지정된 인부가 연결된 발판이나 문양에 도착해야 열려요.", min(worker_doors)))
    if level.echo_links:
        station = min(level.echo_links)
        workers = level.replay_workers if state is None else state.replay_workers
        has_worker = station in workers
        seals, steps = level.echo_links[station]
        recording = (f"발판을 밟은 뒤 {steps}칸 움직이면 이동 방향이 기록돼요." if has_worker
                     else f"빈손으로 발판에서 기록을 시작해요.\n그다음 {steps}칸 움직여요.")
        lessons.append(DeviceLesson("helper", "기록 발판", recording, station))
        if has_worker:
            lessons.append(DeviceLesson("helper", "해골 인부", "기록이 끝난 뒤 수리공이 행동할 때마다\n"
                                        "인부도 기록한 방향으로 한 칸씩 움직여요.", workers[station]))
        seal = min(seals.values())
        title = "무게 발판" if seal in level.plates else "기록 문양"
        actor = "인부가" if has_worker else "분신이"
        effect = (f"{actor} 이 칸을 밟으면 연결문이 잠깐 열려요." if station in level.timed_echoes
                  else f"{actor} 이 칸을 밟고 있는 동안 연결문이 열려요.")
        lessons.append(DeviceLesson("helper", title, effect, seal))
    winches = level.jobs - level.echo_links.keys()
    if winches:
        lessons.append(DeviceLesson("winch", "작업 윈치", "병사를 들고 윈치 옆에서 배치해요.\n"
                                    "배치한 인부가 연결문을 열어 둬요.", min(winches)))
    if level.paint_plates:
        lessons.append(routing_lesson(level))
    if level.seal and level.seal.drain_repair:
        lessons.append(DeviceLesson("drain_repair", "배수구 수리",
                                    "차수판으로 물살을 줄이고 거울빛을 수신기에 보내요.\n"
                                    "투입구 작업 표시에서 F를 눌러 손잡이를 수리해요.",
                                    level.seal.sightlines[0].cell))
    elif level.seal:
        lessons.append(DeviceLesson("inspection_seal", "1인칭 인장 점검",
                                    "바닥 작업 표시에 서서 F를 눌러요.\n"
                                    "화면 양옆 화살표로 둘러보고 문양이 이어지면 E로 복구해요.",
                                    level.seal.sightlines[0].cell))
    return tuple(lessons)


def routing_lesson(level: Level) -> DeviceLesson:
    lines = [f"이 방에서 쓸 수 있는 도선은 합계 {level.wire_limit}칸이에요."]
    if level.id == "stage_01":
        lines.insert(0, "B로 도면을 열고 발판에서 문까지 이은 뒤 Enter를 눌러요.")
    if level.wire_slots > 1:
        lines.append("두 발판과 두 문을 따로 연결할 수 있어요. 두 선은 서로 닿으면 안 돼요.")
    elif len(level.paint_gates) > 1:
        lines.append("기존 선에서 다른 문까지 드래그하면 그 뒤쪽 연결이 바뀌어요.")
    if level.conduit_ports:
        lines.append("벽의 황동관을 F로 살펴보고 E로 표시하면 도면에서 배선할 수 있어요.")
    elif level.wall_conduits:
        lines.append("청록색 사각형은 함정을 피할 수 있는 벽 속 도선 통로예요.")
    return DeviceLesson("routed_wiring", "이 방의 배선 조건", "\n".join(lines), min(level.paint_plates))


def device_introductions(levels):
    """각 물건과 장치의 첫 등장 방에 입장 안내를 배정한다."""
    known = set()
    introductions = {}
    for level in levels:
        lessons = device_lessons(level)
        introductions[level.id] = tuple(lesson for lesson in lessons
                                         if lesson.kind == "routed_wiring" or lesson.kind not in known)
        known.update(lesson.kind for lesson in lessons)
    return introductions


def first_room_hint(game: Game) -> TutorialHint | None:
    """별도 진행 기록을 두지 않아 내려놓기·되돌리기·재시작에도 일치한다."""
    if game.level.id != "stage_01":
        return None
    state, level = game.state, game.level
    if state.cleared:
        return TutorialHint(5, "첫 복구 완료!", "E / Space로 다음 방에 입장하세요.",
                            None, complete=True)
    if state.active:
        if not game.blueprint_complete(state):
            return TutorialHint(5, "출구 배선 복구", "B로 도면을 열고 청록색 통로를\n거쳐 발판과 문을 이으세요.",
                                None, persistent=True)
        return TutorialHint(5, "빈손으로 출구 복귀", "가동된 함정을 피해 출구로 가세요.",
                            level.exit, "출구로 이동")
    if level.paint_plates and not state.rubble.intersection(level.paint_plates):
        instruction = ("E로 부품을 내려놓고 잔해를 미세요." if state.carrying else
                       "잔해 왼쪽에서 D를 눌러\n발판 위까지 밀어 주세요.")
        step = 4 if state.installed == level.traps else 1
        return TutorialHint(step, "잔해로 발판 누르기", instruction, None, persistent=True)
    if state.installed == level.traps:
        if level.seal and not state.seal_restored:
            target = level.seal.sightlines[0].cell
            return TutorialHint(4, "함정 인장 점검", "함정 칸에서 F로 점검하세요.\n"
                                "문양이 이어지면 E로 복구하세요.", target, "F 점검", persistent=True)
        target = min(level.levers)
        if level.conduit_ports and not game.known_conduits:
            port = next(iter(level.conduit_ports))
            return TutorialHint(4, "황동 배선관 찾기", "벽의 황동관 앞에서 F로 살펴보세요.\n관을 바라보고 E로 표시하세요.",
                                port, "F 벽 살펴보기", persistent=True)
        if level.paint_plates and not state.wires:
            return TutorialHint(4, "발판과 문 연결", "B로 도면 열기\n청록색 통로로 발판과 문 잇기",
                                None, persistent=True)
        instruction = ("E로 가동. 가동하면 통과 불가."
                       if game.interaction_target() == target else
                       "함정을 건너 레버 옆에서 E를 누르세요.")
        return TutorialHint(4, "건너편에서 레버 가동", instruction, target, "레버 가동")
    if state.carrying == "part":
        target = min(level.traps - state.installed)
        instruction = ("E로 설치. 가동 전엔 통과 가능."
                       if state.player == target else
                       "함정 위에서 E를 누르세요.")
        return TutorialHint(3, "함정에 부품 설치", instruction, target, "함정에 설치")
    parts = sorted(pos for pos, kind in state.items.items() if kind == "part")
    if parts:
        target = state.player if state.player in parts else parts[0]
        if state.player == target:
            return TutorialHint(2, "부품 줍기", "부품 위에서 E를 누르세요.",
                                target, "E / Space")
        return TutorialHint(1, "부품까지 이동", "WASD / 방향키로 이동",
                            target, "부품으로 이동")
    return None
