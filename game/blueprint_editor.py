"""그림판에 표시할 배선도와 저장된 PNG의 연결 판정."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from game.levels import Wire


CELL = 52
LEFT = TOP = 26
PAD = 13
CHANNEL = 20
ROUTING_CHANNEL = 17
GRID = "#c9cdcf"
BLOCKED = "#e0e2e3"
MARKER = "#62686c"


def paper_point(pos):
    x, y = pos
    return LEFT + x * CELL + CELL // 2, TOP + y * CELL + CELL // 2


def paper_size(level):
    return 2 * LEFT + level.width * CELL, 2 * TOP + level.height * CELL


def circle(center, radius):
    x, y = center
    return x - radius, y - radius, x + radius, y + radius


def channel_box(start, end, radius=CHANNEL):
    xs, ys = zip(start, end)
    return min(xs) - radius, min(ys) - radius, max(xs) + radius + 1, max(ys) + radius + 1


def write_blueprint(path, level, wires):
    """도면은 격자와 통과 가능 여부만 보여 주고 연결 단서는 게임에 둔다."""
    sheet = Image.new("RGB", paper_size(level), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=14)
    routing = level.wire_limit is not None
    blocked = level.walls | level.wire_blocks
    for y in range(level.height):
        draw.text((LEFT // 2, paper_point((0, y))[1]), str(y + 1), font=font, fill=MARKER, anchor="mm")
        for x in range(level.width):
            sx, sy = LEFT + x * CELL, TOP + y * CELL
            pos = (x, y)
            draw.rectangle((sx, sy, sx + CELL, sy + CELL),
                           fill=BLOCKED if pos in blocked else "white", outline=GRID)
            if routing and pos not in blocked:
                draw.ellipse(circle(paper_point(pos), 3), fill=GRID)
    for x in range(level.width):
        draw.text((paper_point((x, 0))[0], TOP // 2), str(x + 1), font=font, fill=MARKER, anchor="mm")

    for index, circuit in enumerate(level.circuits, start=1):
        if circuit.gap:
            start, end = map(paper_point, circuit.gap)
            source, target = map(paper_point, circuit.terminals)
            draw.line((source, start), fill=MARKER, width=4)
            draw.line((end, target), fill=MARKER, width=4)
        for terminal in circuit.gap or circuit.terminals:
            draw.ellipse(circle(paper_point(terminal), PAD), fill="white", outline=MARKER, width=2)
        for pos in circuit.relays:
            draw.rectangle(circle(paper_point(pos), 10), fill="white", outline=MARKER, width=2)
        if circuit.gap and any(wire.number == index for wire in wires):
            draw.line((start, end), fill="black", width=5)
    for wire in wires:
        if wire.path:
            draw.line(tuple(map(paper_point, wire.path)), fill="black", width=5, joint="curve")
    sheet.save(path, format="PNG")


def joined(ink, first, second, radius):
    start, end = map(paper_point, (first, second))
    area = channel_box(start, end, radius)
    mask = ink.crop(area)
    a, b = ((x - area[0], y - area[1]) for x, y in (start, end))
    draw = ImageDraw.Draw(mask)
    draw.ellipse(circle(a, PAD), fill=255)
    draw.ellipse(circle(b, PAD), fill=255)
    ImageDraw.floodfill(mask, a, 128)
    return mask.getpixel(b) == 128


def read_routed_circuit(black, readable_ink, level):
    bounds = (LEFT, TOP, LEFT + level.width * CELL, TOP + level.height * CELL)
    if not black.crop(bounds).getbbox():
        return ()
    blocked = level.walls | level.wire_blocks
    for pos in sorted(blocked, key=lambda pos: (pos[1], pos[0])):
        if black.crop(circle(paper_point(pos), CELL // 2 - 5)).getbbox():
            x, y = pos
            raise ValueError(f"{y + 1}행 {x + 1}열의 회색 칸을 피하세요.")

    graph = {}
    for y in range(level.height):
        for x in range(level.width):
            pos = (x, y)
            if pos in blocked:
                continue
            for neighbor in ((x + 1, y), (x, y + 1)):
                if (neighbor[0] >= level.width or neighbor[1] >= level.height or neighbor in blocked
                        or not joined(readable_ink, pos, neighbor, ROUTING_CHANNEL)):
                    continue
                graph.setdefault(pos, set()).add(neighbor)
                graph.setdefault(neighbor, set()).add(pos)

    complete_pairs = sum(set(circuit.terminals) <= graph.keys() for circuit in level.circuits)
    if not level.parallel_wires and complete_pairs > 1:
        raise ValueError("도선은 하나뿐입니다. 다른 회로의 선을 지우세요.")
    if not complete_pairs:
        raise ValueError("게임에서 번호가 같은 단자 두 곳을 확인하고 가로세로 이으세요.")
    if any(len(links) > 2 for links in graph.values()):
        raise ValueError("가지가 갈라졌습니다. 두 선은 서로 닿지 않게 그리세요.")

    wires = []
    used = set()
    terminals = {pos for circuit in level.circuits for pos in circuit.terminals}
    for number, circuit in enumerate(level.circuits, start=1):
        start, end = circuit.terminals
        if start not in graph or end not in graph:
            continue
        if len(graph[start]) != 1 or len(graph[end]) != 1:
            raise ValueError("선은 단자에서 시작하고 끝나야 합니다.")
        route, seen = [start], {start}
        while route[-1] != end:
            remaining = graph[route[-1]] - seen
            if not remaining:
                break
            pos = remaining.pop()
            route.append(pos)
            seen.add(pos)
        if route[-1] != end or seen & terminals != {start, end}:
            raise ValueError("같은 번호끼리 연결하고 다른 번호의 단자를 피하세요.")
        if tuple(pos for pos in route if pos in circuit.relays) != circuit.relays:
            raise ValueError(f"{number}번 배선은 게임에 표시된 순서대로 중계점을 지나야 합니다.")
        used.update(seen)
        wires.append(Wire(number, tuple(route)))
    if used != graph.keys():
        raise ValueError("끊어진 구간을 잇고 떨어져 있는 선은 지우세요.")
    length = sum(len(wire.path) - 1 for wire in wires)
    if length > level.wire_limit:
        raise ValueError(f"도선 {length}/{level.wire_limit}칸. 더 짧은 경로를 찾으세요.")

    # 인식한 경로의 바깥에 대각선, 추가 획 또는 끊긴 선이 남아 있으면 적용하지 않는다.
    corridor = Image.new("L", black.size)
    draw = ImageDraw.Draw(corridor)
    for wire in wires:
        points = tuple(map(paper_point, wire.path))
        draw.line(points, fill=255, width=ROUTING_CHANNEL * 2 + 1, joint="curve")
        for point in points:
            draw.ellipse(circle(point, ROUTING_CHANNEL), fill=255)
    if ImageChops.subtract(black.crop(bounds), corridor.crop(bounds)).getbbox():
        raise ValueError("점 사이에서 벗어난 선을 지우세요. 선 도구로 그리면 연결하기 쉬워요.")
    return tuple(wires)


def read_blueprint(path, level):
    with Image.open(path, formats=("PNG",)) as saved:
        if saved.size != paper_size(level):
            raise ValueError("도면 크기가 바뀌었습니다. 그림판에서 크기 변경을 되돌리세요.")
        sheet = saved.convert("RGBA")
    # 투명 영역은 빈 종이로 취급하고 검은 잉크만 배선으로 읽는다.
    paper = Image.new("RGBA", sheet.size, "white")
    paper.alpha_composite(sheet)
    black = paper.convert("L").point(lambda value: 255 if value <= 35 else 0)
    # 1px 대각선도 이어서 인식하도록 판정용 잉크가 한 픽셀 더 넓다.
    readable_ink = black.filter(ImageFilter.MaxFilter(3))
    if level.wire_limit is not None:
        return read_routed_circuit(black, readable_ink, level)
    for index, circuit in enumerate(level.circuits, start=1):
        if circuit.gap and joined(readable_ink, *circuit.gap, CHANNEL):
            return (Wire(index),)
    return ()


def launch_paint(path):
    subprocess.Popen(["mspaint.exe", str(path)])


class BlueprintEditor:
    def __init__(self):
        self.folder = TemporaryDirectory(prefix="dungeon-blueprint-", ignore_cleanup_errors=True)
        self.serial = 0
        self.reset()

    def reset(self):
        self.path = None
        self.stamp = self.pending = None
        self.next_check = 0.0
        self.notice = ""
        self.invalid_drawing = False

    def open(self, game):
        self.invalid_drawing = False
        blocker = game.blueprint_blocker()
        if blocker:
            self.notice = blocker
            return
        try:
            if self.path is None or not self.path.exists():
                self.serial += 1
                path = Path(self.folder.name) / f"{game.level.title} 도면 {self.serial}.png"
                write_blueprint(path, game.level, game.state.wires)
                self.stamp = self.file_stamp(path)
                self.pending = None
                self.path = path
            launch_paint(self.path)
        except OSError:
            self.notice = "그림판을 열 수 없습니다. 설치 상태를 확인하세요."
        else:
            self.notice = "그림판에서 검은 선을 그리고 Ctrl+S로 저장"

    @staticmethod
    def file_stamp(path):
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size

    def update(self, game, now):
        if self.path is None or now < self.next_check or game.blueprint_blocker():
            return
        self.next_check = now + .15
        try:
            stamp = self.file_stamp(self.path)
        except OSError:
            return
        if stamp == self.stamp:
            self.pending = None
            return
        if stamp != self.pending:
            self.pending = stamp
            return
        # 그림판이 쓰는 중인 파일을 읽지 않도록 두 번 확인한다.
        try:
            wires = read_blueprint(self.path, game.level)
        except (OSError, Image.DecompressionBombError):
            self.notice = "도면을 읽을 수 없습니다. PNG로 다시 저장하세요."
            self.invalid_drawing = True
        except ValueError as error:
            self.notice = str(error)
            self.invalid_drawing = True
        else:
            self.invalid_drawing = False
            game.apply_wiring(wires)
            if wires:
                targets = ", ".join(game.level.circuits[wire.number - 1].labels[-1] for wire in wires)
                length = sum(len(wire.path) - 1 for wire in wires if wire.path)
                usage = f" / 도선 {length}/{game.level.wire_limit}칸" if length else ""
                self.notice = f"도면 반영 · {targets} 배선{usage}"
            else:
                self.notice = "도면 반영 · 연결된 단자가 없습니다."
        self.stamp = stamp

    def close(self):
        self.folder.cleanup()
