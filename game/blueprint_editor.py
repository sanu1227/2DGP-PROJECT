"""그림판에 표시할 배선도와 저장된 PNG의 연결 판정."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from game.levels import Wire


CELL = 52
LEFT, TOP = 26, 116
PAD = 13
CHANNEL = 20
ROUTING_CHANNEL = 17
FONT = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "Jua-Regular.ttf"
INK = (29, 60, 82)
AMBER = (174, 99, 24)
TEAL = (0, 108, 109)


def paper_point(pos):
    x, y = pos
    return LEFT + x * CELL + CELL // 2, TOP + y * CELL + CELL // 2


def paper_size(level):
    return max(540, 2 * LEFT + level.width * CELL), TOP + level.height * CELL + 65


def circle(center, radius):
    x, y = center
    return x - radius, y - radius, x + radius, y + radius


def channel_box(start, end, radius=CHANNEL):
    xs, ys = zip(start, end)
    return min(xs) - radius, min(ys) - radius, max(xs) + radius + 1, max(ys) + radius + 1


def draw_terminals(draw, points, number, color, font):
    for terminal in points:
        draw.ellipse(circle(terminal, PAD), fill="white", outline=color, width=3)
        draw.text(terminal, str(number), fill=color, font=font, anchor="mm")


def write_blueprint(path, level, wires):
    sheet = Image.new("RGB", paper_size(level), "#e9f1f6")
    draw = ImageDraw.Draw(sheet)
    title = ImageFont.truetype(FONT, 30)
    body = ImageFont.truetype(FONT, 19)
    small = ImageFont.truetype(FONT, 16)
    width, height = sheet.size
    draw.rectangle((0, 0, width, 53), fill="#25445b")
    draw.text((LEFT, 13), f"마력 배선도  /  {level.title}", font=title, fill="white")
    routing = level.wire_limit is not None
    if routing:
        instruction = "검은 선으로 점을 가로세로 이어 같은 번호 단자를 연결하세요."
        if level.parallel_wires:
            guide = f"벽과 X를 피해 두 선을 따로 연결 / 합계 {level.wire_limit}칸 / Ctrl+S"
        else:
            pair_rule = " 한 쌍만" if len(level.circuits) > 1 else ""
            guide = f"벽과 붉은 X를 피해{pair_rule} 연결 / 최대 {level.wire_limit}칸 / Ctrl+S"
    else:
        instruction = "검은색 선 도구로 같은 번호 단자 2개를 잇고 Ctrl+S."
        guide = "저장하고 게임으로 돌아가 레버를 당기세요."
    draw.text((LEFT, 65), instruction, font=body, fill=INK)
    draw.text((LEFT, 89), guide, font=small, fill=INK)
    for y, row in enumerate(level.rows):
        for x, tile in enumerate(row):
            sx, sy = LEFT + x * CELL, TOP + y * CELL
            leak = (x, y) in level.wire_blocks
            fill = "#f5d6d3" if leak else "#b4c5d2" if tile == "#" else "#f1f6fa"
            draw.rectangle((sx, sy, sx + CELL, sy + CELL), fill=fill, outline="#b9cddc")
            center_x, center_y = paper_point((x, y))
            if leak:
                draw.line((center_x - 9, center_y - 9, center_x + 9, center_y + 9), fill="#982e2e", width=4)
                draw.line((center_x - 9, center_y + 9, center_x + 9, center_y - 9), fill="#982e2e", width=4)
            elif routing:
                if y == 0 or x == 0:
                    number = x + 1 if y == 0 else y + 1
                    draw.text((center_x, center_y), str(number), font=small, fill=INK, anchor="mm")
                elif tile != "#":
                    draw.ellipse(circle((center_x, center_y), 6), outline="#8bafc3", width=2)

    for index, circuit in enumerate(level.circuits, start=1):
        color = AMBER if index == 1 else TEAL
        if routing:
            draw_terminals(draw, tuple(map(paper_point, circuit.terminals)), index, color, small)
            for relay_index, pos in enumerate(circuit.relays):
                point = paper_point(pos)
                draw.rounded_rectangle(circle(point, 11), radius=3, fill="white", outline=color, width=2)
                draw.text(point, chr(65 + relay_index), fill=color, font=small, anchor="mm")
        elif circuit.gap:
            start, end = map(paper_point, circuit.gap)
            draw.line(tuple(map(paper_point, circuit.guide)), fill=color, width=5, joint="curve")
            draw.rounded_rectangle(channel_box(start, end), radius=14,
                                   fill="white", outline="#b9cddc", width=2)
            draw.line((start, end), fill="#c6d7e3", width=2)
            draw_terminals(draw, (start, end), index, color, small)
            if any(wire.number == index for wire in wires):
                draw.line((start, end), fill="black", width=5)
            for endpoint, label in zip(map(paper_point, circuit.terminals), circuit.labels):
                x, y = endpoint
                draw.rounded_rectangle((x - 43, y + 11, x + 43, y + 33), radius=5, fill="#25445b")
                draw.text((x, y + 22), label, fill="white", font=small, anchor="mm")
        legend = f"{index}   {circuit.labels[0]}  /  {circuit.labels[1]}"
        if circuit.relays:
            relays = ", ".join(chr(65 + i) for i in range(len(circuit.relays)))
            legend += f"  /  {relays} 순서로 경유" if len(circuit.relays) > 1 else f"  /  {relays} 경유"
        draw.text((LEFT, height - 57 + (index - 1) * 24), legend, font=body, fill=color)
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
            raise ValueError(f"{y + 1}행 {x + 1}열의 벽이나 붉은 X를 피하세요.")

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
        raise ValueError("같은 번호의 두 단자를 점을 따라 가로세로 이으세요.")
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
            raise ValueError(f"{number}번 배선은 도면의 중계점을 표시된 순서로 지나야 합니다.")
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
