"""진행 중인 방을 JSON 값으로 변환하고 본편의 방 데이터에 맞춰 복원한다."""

from copy import deepcopy
from dataclasses import dataclass, fields, is_dataclass
from types import UnionType
from typing import get_args, get_origin

from game.levels import DIRECTIONS, Pos
from game.model import Game, ITEM_NAMES, State, WiringDraft


@dataclass
class RoomSnapshot:
    room: str
    state: State
    visited: set[Pos]
    draft: WiringDraft | None
    facing: str
    layout_revision: int = 1

    @classmethod
    def capture(cls, game, facing):
        return cls(game.level.id, deepcopy(game.state), game.visited_cells.copy(), game.wiring_draft,
                   facing, game.level.layout_revision)

    def saved_layout(self, level):
        while level and self.layout_revision != level.layout_revision:
            level = level.previous_layout
        if level is None:
            raise ValueError("현재 게임에서 지원하지 않는 방 배치")
        return level

    def restore(self, game):
        game.state = deepcopy(self.state)
        game.visited_cells = self.visited.copy()
        game.wiring_draft = self.draft


def encode(value):
    if is_dataclass(value):
        return {field.name: encode(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return [[encode(key), encode(item)] for key, item in sorted(value.items())]
    if isinstance(value, (set, frozenset)):
        return [encode(item) for item in sorted(value)]
    if isinstance(value, tuple):
        return [encode(item) for item in value]
    return value


def decode(kind, value, level):
    """게임 스키마에 선언된 타입만 복원한다. 좌표 키는 JSON의 [좌표, 값] 쌍이다."""
    origin, args = get_origin(kind), get_args(kind)
    if origin is UnionType and type(None) in args:
        return None if value is None else decode(args[0], value, level)
    if is_dataclass(kind) and isinstance(value, dict):
        return kind(**{field.name: decode(field.type, value[field.name], level) for field in fields(kind)})
    if kind == Pos and isinstance(value, list) and len(value) == 2:
        x, y = value
        if type(x) is int and type(y) is int and 0 <= x < level.width and 0 <= y < level.height:
            return x, y
        raise ValueError("방 밖의 좌표")
    if origin is dict and isinstance(value, list):
        return {decode(args[0], key, level): decode(args[1], item, level) for key, item in value}
    if origin in (tuple, set, frozenset) and kind != Pos and isinstance(value, list):
        return origin(decode(args[0], item, level) for item in value)
    if kind in (int, str, bool) and type(value) is kind:
        return value
    raise ValueError("잘못된 방 저장 형식")


def read_snapshot(data, levels):
    if data is None:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("room"), str):
        raise ValueError("저장한 방 정보 누락")
    level = levels[data["room"]]
    # 초기 버전 3 저장에는 직전 배선 항목이 없다.
    if isinstance(data.get("state"), dict):
        data["state"].setdefault("previous_wires", None)
        data["state"].setdefault("cleared_spike_rows", [])
    snapshot = decode(RoomSnapshot, {"layout_revision": 1, **data}, level)
    level = snapshot.saved_layout(level)
    state = snapshot.state
    if (snapshot.facing not in DIRECTIONS or state.moves < 0 or state.cleared
            or state.player in level.walls or state.player not in snapshot.visited
            or state.carrying not in (None, *ITEM_NAMES)
            or any(item not in ITEM_NAMES for item in state.items.values())
            or not state.installed <= level.traps or not state.soldiers <= level.posts
            or not state.fitted_parts.keys() <= level.benches
            or not state.cleared_spike_rows.keys() <= level.traps
            or any(not rows <= {0, 1, 2} for rows in state.cleared_spike_rows.values())
            or any(value not in range(4) for value in state.mirror_rotations.values())):
        raise ValueError("현재 방과 맞지 않는 저장 정보")
    for replay, steps in ((state.recording, state.recording.inputs if state.recording else ()),
                          (state.echo, state.echo.remaining if state.echo else ())):
        if replay and (replay.origin not in level.echo_links or any(step not in DIRECTIONS for step in steps)):
            raise ValueError("현재 방과 맞지 않는 발걸음 기록")
    game = Game(level, keep_history=False)
    snapshot.restore(game)
    game.validate_wiring(state.wires)
    if state.previous_wires is not None:
        game.validate_wiring(state.previous_wires)
    if snapshot.draft is not None:
        game.validate_wiring(snapshot.draft.wires)
    return snapshot
