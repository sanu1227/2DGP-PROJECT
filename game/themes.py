"""스테이지의 장식만 선택한다. 이동·충돌·장치 상태는 모델이 관리한다."""

from functools import lru_cache
import json
from pathlib import Path

from game.levels import DIRECTIONS


FLOOR_TONES = {
    "workshop": (246, 228, 202),
    "storage": (184, 220, 232),
    "passage": (177, 185, 191),
}


def _cells(rectangles):
    for left, top, right, bottom in rectangles:
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                yield x, y


@lru_cache(maxsize=1)
def _catalog():
    source = Path(__file__).resolve().parents[1] / "data" / "scenery.json"
    return json.loads(source.read_text(encoding="utf-8"))


@lru_cache(maxsize=16)
def _checked_scene(identifier, width, height, walls, campaign):
    scene = _catalog().get(identifier)
    if scene:
        if campaign:
            scene = scene | {kind: scene[f"campaign_{kind}"] for kind in ("decorations", "wall_mounts", "floor_decorations")
                             if f"campaign_{kind}" in scene}
            extra_mounts = scene.get("campaign_extra_wall_mounts")
            if extra_mounts:
                scene["wall_mounts"] = [*scene.get("wall_mounts", ()), *extra_mounts]
        occupied = set()
        for mount, entries in ((False, scene["decorations"]), (True, scene.get("wall_mounts", ()))):
            for entry in entries:
                x, y = entry["cell"]
                dx, dy = DIRECTIONS[entry["facing"]]
                cell, room_cell = (x, y), (x + dx, y + dy)
                if (cell not in walls or cell in occupied or room_cell in walls
                        or not (0 <= room_cell[0] < width and 0 <= room_cell[1] < height)):
                    raise ValueError(f"{identifier}: {entry['sprite']}는 실내 바닥과 맞닿은 빈 벽면에 둬야 합니다.")
                if mount and not entry["sprite"].endswith("_nw" if dx else "_ne"):
                    raise ValueError(f"{identifier}: {entry['sprite']}의 벽면 방향이 맞지 않습니다.")
                if not mount and not (0 < x < width - 1 and 0 < y < height - 1):
                    raise ValueError(f"{identifier}: {entry['sprite']}는 방 안쪽 벽칸에 둬야 합니다.")
                occupied.add(cell)
        for entry in scene.get("floor_decorations", ()):
            x, y = cell = tuple(entry["cell"])
            dx, dy = DIRECTIONS[entry["facing"]]
            if (not (0 <= x < width and 0 <= y < height) or cell in walls or cell in occupied
                    or (x + dx, y + dy) not in walls):
                raise ValueError(f"{identifier}: {entry['sprite']}는 벽에 붙은 빈 바닥에 둬야 합니다.")
            occupied.add(cell)
    return scene


def scene_for(level):
    return _checked_scene(level.id, level.width, level.height, level.walls, bool(level.paint_plates))


def room_background(scene):
    return tuple(scene["background"]) if scene else (19, 27, 32)


@lru_cache(maxsize=16)
def topdown_finishes(identifier):
    """방별 석축과 작업 구역의 바닥색. 벽·바닥 여부는 실제 맵을 따른다."""
    finish = _catalog().get(identifier, {}).get("topdown_finish", {})
    tints = {cell: FLOOR_TONES[tone] for tone, rectangles in finish.get("floor", {}).items()
             for cell in _cells(rectangles)}
    return tints, frozenset(_cells(finish.get("partitions", ())))
