"""본편의 인장 점검 위치와 기존 장치에 연결되는 복구 조건."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from game.levels import DIRECTIONS, Pos
from game.mechanics import trace_magic

if TYPE_CHECKING:
    from game.levels import Level
    from game.model import Game


@dataclass(frozen=True)
class Sightline:
    cell: Pos
    direction: str
    depths: tuple[float, ...]
    blocked_by: Pos | None = None


@dataclass(frozen=True)
class Seal:
    name: str
    sightlines: tuple[Sightline, ...]
    lock: str
    target: Pos | None = None
    other_marks: tuple[Pos, ...] = ()
    installed: Pos | None = None
    doors: tuple[Pos, ...] = ()
    lit: Pos | None = None
    dark: Pos | None = None
    slab: Pos | None = None
    worker: tuple[Pos, Pos] | None = None
    glyph_scale: float = 1.0
    drain_repair: bool = False

    @property
    def marks(self) -> tuple[Pos, ...]:
        return tuple(line.cell for line in self.sightlines) + self.other_marks

    @property
    def locked_message(self) -> str:
        if self.drain_repair:
            return "배수구를 먼저 수리하세요. 투입구 작업 표시에서 F로 확인할 수 있어요."
        return f"{self.name} 인장을 먼저 복구하세요. 작업 표시에서 F로 점검할 수 있어요."


SEALS = {
    "stage_01": Seal("함정 점검", (Sightline((2, 4), "down", (.58, 1.20)),),
                     "activate", installed=(2, 4)),
    "stage_02": Seal("석관", (Sightline((7, 2), "right", (.53, 1.26)),),
                     "pickup", (8, 2), other_marks=((8, 3), (8, 2))),
    "stage_03": Seal("서고 함정", (Sightline((1, 2), "down", (.57, 1.44), blocked_by=(1, 3)),
                                  Sightline((2, 5), "up", (.54, 1.24))), "activate"),
    "stage_04": Seal("무기고", (Sightline((4, 5), "right", (1.61, 4.39)),),
                     "pickup", (11, 6), doors=((5, 5), (8, 5)), glyph_scale=.49),
    "stage_05": Seal("배수구", (Sightline((10, 4), "right", ()),),
                     "send_bone", (11, 4), lit=(7, 3), slab=(11, 3), drain_repair=True),
    "stage_06": Seal("마력 수신기", (Sightline((5, 4), "right", (.66, 3.72)),),
                     "gate", (7, 2), lit=(9, 4), dark=(4, 5)),
    "stage_07": Seal("왕실 금고", (Sightline((7, 5), "up", (.65, 2.78)),),
                     "gate", (9, 6), worker=((4, 6), (7, 2))),
    "stage_08": Seal("왕좌", (Sightline((9, 8), "up", (.62, 1.19, 1.84)),),
                     "gate", (3, 9), lit=(3, 4), worker=((8, 1), (9, 3))),
}


def inspection_rooms(levels: list["Level"]) -> list["Level"]:
    """최종 본편 배치 위에 인장과 관련 장치를 얹는다."""
    campaign = []
    for level in levels:
        seal = SEALS.get(level.id)
        if seal:
            _validate(level, seal)
            level = replace(level, seal=seal, first_person_assembly=bool(level.benches))
        if level.id == "stage_04":
            level = replace(level, wire_slots=2, wire_limit=12,
                            wall_conduits=frozenset({(6, 7)}),
                            hint="뼈를 발판에 올려 두 문을 함께 열고 무기고 인장을 점검하세요.")
        elif level.id == "stage_05":
            slab = (10, 3)
            rows = list(level.rows)
            row = rows[slab[1]]
            rows[slab[1]] = row[:slab[0]] + "R" + row[slab[0] + 1:]
            level = replace(level, rows=tuple(rows), rubble=level.rubble | {slab},
                            rubble_track=level.rubble_track | {slab, seal.slab})
        campaign.append(level)
    return campaign


def _validate(level: "Level", seal: Seal) -> None:
    if any(not 0 <= x < level.width or not 0 <= y < level.height
           or (x, y) in level.walls or (x, y) in level.solid_devices
           for x, y in seal.marks):
        raise ValueError(f"{level.id} 인장의 작업 표시가 바닥에 있어야 합니다.")
    targets = {"gate": level.gates, "pickup": level.initial_items, "send_bone": level.chutes}
    if seal.lock in targets and seal.target not in targets[seal.lock]:
        raise ValueError(f"{level.id} 인장이 연결된 장치를 찾을 수 없습니다.")


def scene_condition(game: "Game", line: Sightline) -> str | None:
    """현재 시야에서 복구에 필요한 장치 상태를 확인한다."""
    seal, state = game.level.seal, game.state
    if line.blocked_by in state.soldiers:
        return "배치된 병사가 시야를 가려요. 다른 작업 표시를 찾으세요."
    if seal.installed and seal.installed not in state.installed:
        return "함정을 설치한 뒤 점검하세요."
    if any(game.gate_status(door) != "open" for door in seal.doors):
        return "두 문이 함께 열려야 뒤쪽 인장이 보여요."
    if seal.slab and seal.slab not in state.rubble:
        return "차수판을 레일 끝까지 밀어 물살을 줄이세요."
    if seal.lit or seal.dark:
        _, powered = trace_magic(game.level, state)
        if seal.lit and seal.lit not in powered:
            if seal.drain_repair:
                return "거울빛을 수신기에 보내 배수구 안을 밝히세요."
            return "인장을 비추는 광로를 연결하세요."
        if seal.dark and seal.dark in powered:
            return "겹치는 반대쪽 빛을 잔해로 가리세요."
    if seal.worker:
        station, destination = seal.worker
        echo = state.echo
        if (state.replay_workers.get(station) != destination
                or (echo and echo.origin == station and echo.remaining)):
            return "해골 인부가 문양에 도착해 멈출 때까지 탑다운에서 작업하세요."
    return None


def inspection_prompt(game: "Game", direction: str | None) -> tuple[bool, str]:
    if port := game.conduit_at():
        if direction == port[1]:
            return True, "황동관이 벽 너머까지 이어져요. E로 도면에 표시하세요."
        return False, "벽에서 튀어나온 황동관을 찾아 바라보세요."
    return inspection_status(game, direction)


def drain_repair_blocker(game: "Game") -> str | None:
    seal, state = game.level.seal, game.state
    if not seal or not seal.drain_repair:
        return "이 방에는 수리할 배수구가 없어요."
    if state.seal_restored:
        return "배수구를 이미 수리했어요."
    if state.recording:
        return "발걸음 기록을 마친 뒤 수리하세요."
    line = seal.sightlines[0]
    if state.player != line.cell:
        return "뼈 투입구의 작업 표시에서 F를 누르세요."
    return scene_condition(game, line)


def inspection_status(game: "Game", direction: str | None) -> tuple[bool, str]:
    seal, state = game.level.seal, game.state
    if not seal:
        return False, "이 방에는 점검할 인장이 없어요."
    if seal.drain_repair:
        return False, seal.locked_message
    if state.seal_restored:
        return False, f"{seal.name} 인장을 이미 복구했어요."
    if state.recording:
        return False, "발걸음 기록을 마친 뒤 점검하세요."
    line = next((line for line in seal.sightlines if line.cell == state.player), None)
    if line is None:
        if state.player in seal.other_marks:
            return False, "두 조각이 어긋나요. 탑다운으로 돌아가 관측 위치를 바꿔 보세요."
        return False, "탑다운의 작업 표시에서 인장을 점검하세요."
    if direction not in DIRECTIONS or direction != line.direction:
        return False, "화면 양옆 화살표를 눌러 인장 조각이 보이는 방향을 살펴보세요."
    if problem := scene_condition(game, line):
        return False, problem
    return True, "문양이 맞물렸어요. E로 인장을 복구하세요."
