"""방 클리어 기록과 이어하기 지점을 저장한다."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from game.room_snapshot import RoomSnapshot, encode, read_snapshot


def progress_path():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        root = Path.home() / ".local" / "share"
    return Path(root) / "2DGP-DungeonRestoration" / "progress.json"


def atomic_write(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            pending.replace(path)
        finally:
            temp.close()
            pending.unlink(missing_ok=True)


class Progress:
    def __init__(self, path, levels):
        self.path = path
        self.backup = path.with_suffix(".bak")
        self.levels = {level.id: level for level in levels}
        self.ids = tuple(self.levels)
        self.records = {}
        self.visited_rooms = set()
        self.notice = ""
        self.read_only = False
        self.saved_bytes = None
        self.suspended = None
        for candidate in (self.path, self.backup):
            try:
                raw = candidate.read_bytes()
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
                version = data.get("version")
                if type(version) is int and version > 3:
                    self.read_only = True
                    self.notice = "더 최신 버전의 저장 파일입니다."
                    break
                rooms = data.get("completed")
                if type(version) is int and version == 1 and isinstance(rooms, list):
                    if any(not isinstance(room, str) for room in rooms):
                        raise ValueError
                    rooms = dict.fromkeys(rooms)
                elif (type(version) is not int or version not in (2, 3) or not isinstance(rooms, dict)
                      or any(count is not None and (type(count) is not int or count <= 0)
                             for count in rooms.values())):
                    raise ValueError
                suspended = read_snapshot(data.get("suspended"), self.levels) if version == 3 else None
                visited = data.get("visited_rooms", [])
                if not isinstance(visited, list) or any(not isinstance(room, str) for room in visited):
                    raise ValueError
            except FileNotFoundError:
                continue
            except (OSError, ValueError, KeyError, TypeError):
                self.notice = "진행 기록을 읽을 수 없습니다."
                continue
            self.records = rooms
            self.visited_rooms.update(visited)
            self.visited_rooms.update(rooms)
            if suspended is not None:
                self.visited_rooms.add(suspended.room)
            self.saved_bytes = raw
            self.suspended = suspended
            if candidate == self.backup:
                self.notice = "백업에서 진행 기록을 불러왔습니다."
            break

    @property
    def completed(self):
        return self.records.keys()

    @property
    def checkpoint(self):
        if self.suspended is not None:
            return self.ids.index(self.suspended.room)
        return next((i for i, room in enumerate(self.ids) if room not in self.completed), None)

    def suspend(self, game, facing):
        snapshot = RoomSnapshot.capture(game, facing)
        if not self.write(snapshot):
            return False
        self.suspended = snapshot
        return True

    def visit(self, room):
        if room not in self.visited_rooms:
            self.visited_rooms.add(room)
            self.write(self.suspended)

    def complete(self, room, moves, *, replay=False):
        best = self.records.get(room)
        self.records[room] = moves if best is None else min(best, moves)
        if not replay and self.suspended is not None and self.suspended.room == room:
            self.suspended = None
        self.write(self.suspended)

    def write(self, suspended):
        if self.read_only:
            return False
        data = {"version": 3, "completed": self.records, "suspended": encode(suspended),
                "visited_rooms": sorted(self.visited_rooms)}
        payload = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        if payload != self.saved_bytes:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.saved_bytes is not None:
                    atomic_write(self.backup, self.saved_bytes)
                atomic_write(self.path, payload)
            except OSError:
                self.notice = "진행 기록을 저장할 수 없습니다."
                return False
            self.saved_bytes = payload
        self.notice = ""
        return True
