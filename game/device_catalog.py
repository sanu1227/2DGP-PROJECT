"""실제 게임 그림과 짧은 작동 조건으로 읽는 장치 도감."""

from dataclasses import dataclass
from functools import lru_cache
from math import pi
import ctypes

import pico2d.pico2d as p

from game.front_end import Button, bevel
from game.inspection_view import Camera, inspection_mirror_faces, polygon, wall_lever_faces
from game.logo_mode import fade_to_black
from game.topdown import ROOM_SPRITES, draw_mirror

INK = (239, 237, 219)
MUTED = (164, 182, 177)
GOLD = (231, 190, 108)
TEAL = (112, 216, 190)
CARDS_PER_PAGE = 3


@dataclass(frozen=True)
class DeviceCard:
    kind: str
    title: str
    pictures: tuple[tuple[str, str], ...]
    action: str
    rule: str


CARDS = (
    DeviceCard("trap", "함정 복구", (("trap_broken", "파손"), ("trap_active", "가동")),
               "부품을 들고 함정 위에서 E / Space로 설치하세요.",
               "설치만 한 함정은 통과 가능. 가동하면 지나갈 수 없어요."),
    DeviceCard("lever", "레버 가동", (("lever_off", "대기"), ("lever_on", "가동")),
               "모든 함정을 설치한 뒤 빈손으로 레버 옆에서 E / Space를 누르세요.",
               "가동 전에 남은 작업과 출구로 돌아갈 길을 확인하세요."),
    DeviceCard("assembly", "해골 병사 조립", (("bench_empty", "작업대"), ("soldier_deployed", "병사")),
               "작업대 옆 칸에서 뼈 2묶음을 하나씩 납품하고, 병사를 배치대로 옮기세요.",
               "배치대에서 E / Space로 배치. 배치한 칸은 다시 들어갈 수 없어요."),
    DeviceCard("plate", "발판과 발판문", (("plate_down", "발판"), ("gate_closed", "발판문")),
               "수리공, 인부, 물건이 발판을 누르면 연결된 문이 열려요.",
               "무게가 사라지면 닫혀요. 문 위에 있으면 나갈 때까지 기다려요."),
    DeviceCard("chute", "뼈 투입구", (("chute_inlet", "투입구"), ("chute_dispenser", "배출구")),
               "뼈를 들고 투입구 옆에서 E / Space를 누르면 연결된 배출구로 보내요.",
               "뼈만 전송 가능. 배출구가 물건이나 병사로 막히면 보낼 수 없어요."),
    DeviceCard("rubble", "잔해 밀기", (("push_rubble", "밀 수 있는 잔해"),),
               "빈손으로 잔해 쪽 방향키를 누르면 한 칸 밀며 이동해요.",
               "광로 위에서는 빛을 막아요. 빈 바닥이나 발판으로 밀 수 있어요."),
    DeviceCard("mirror", "마력 반사 거울", (("mirror", "4방향 · 90도 회전"), ("mana_receiver", "수신기")),
               "빈손으로 거울 옆에서 E / Space를 누르면 돌아가요.",
               "이동 거울은 옆 칸에서 방향키로 밀어요. 거울 옆에서 E로 돌리면 광로가 바뀌어요."),
    DeviceCard("helper", "해골 인부", (("skeleton_worker_down_1", "해골 인부"),),
               "기록 발판을 밟고 표시된 칸 수만큼 이동하면 방향이 기록돼요.",
               "기록석마다 한 번만 기록해요. 인부가 발판 위에 멈추면 연결문이 계속 열려요."),
)
PAGE_COUNT = (len(CARDS) + CARDS_PER_PAGE - 1) // CARDS_PER_PAGE


def present_devices(level):
    return {kind for kind, exists in (
        ("trap", level.traps), ("lever", level.levers),
        ("assembly", level.benches and level.posts), ("plate", level.plates),
        ("chute", level.chutes), ("rubble", level.rubble), ("mirror", level.mirrors),
        ("helper", level.jobs)) if exists}


WALL_LEVER = DeviceCard("lever", "벽 레버 가동", (("wall_lever", "대기"), ("wall_lever_on", "가동")),
                        "함정을 모두 설치한 뒤 빈손으로 벽 레버 앞에서 F를 누르세요.",
                        "벽을 향해 E로 손잡이를 잡고 Space로 힘을 조절하세요.")
INSPECTION_MIRROR = DeviceCard("mirror", "고정 거울", (("inspection_mirror", "점검 거울"), ("mana_receiver", "수신기")),
                               "빈손으로 거울 옆에서 F를 누르고 거울을 바라보세요.",
                               "E로 거울을 돌려 수신기에 빛을 보내세요.")


@lru_cache(maxsize=3)
def inspection_picture(name):
    camera = Camera((0, 0), pi / 2)
    if name == "inspection_mirror":
        faces = inspection_mirror_faces(camera, (1, 0), 0)
    else:
        active = name == "wall_lever_on"
        faces = wall_lever_faces(camera, (1, 0), (2, 0), force=float(active), active=active)
    faces = sorted(faces, key=lambda face: -face.depth)
    xs, ys = zip(*(point for face in faces for point in face.points))
    center = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    return [(face.color, [((x - center[0]) / span, (y - center[1]) / span)
                          for x, y in face.points]) for face in faces]


def catalog_buttons():
    return (Button("catalog_prev", "이전 카드", (94, 206, 354, 262)),
            Button("catalog_next", "다음 카드", (1246, 206, 1506, 262)),
            Button("catalog_back", "메뉴로 돌아가기", (600, 140, 1000, 196)))


def picture(view, name, x, y, width=160, height=126, *, stage_id="stage_02"):
    size = min(width, height)
    if name in ("wall_lever", "wall_lever_on", "inspection_mirror"):
        for color, points in inspection_picture(name):
            polygon([(x + u * size, y + v * size) for u, v in points], color)
        return
    if name == "soldier_deployed":
        view.draw_deployed_guard(stage_id, x, y - size / 2, size)
        return
    if name in ("gate_open", "gate_closed"):
        view.topdown_art.draw_gate(x, y, size, float(name == "gate_open"))
        return
    sprite = {"mirror": "mirror_base", "mana_receiver": "receiver", "push_rubble": "rubble",
              "chute_dispenser": "chute_outlet"}.get(name, name)
    view.topdown_art.draw(ROOM_SPRITES.get(sprite, sprite), x, y, size)
    if name == "mirror":
        draw_mirror(x, y, size, 0)


def card_text(view, x, y, value, size, color):
    """짧은 고정 문구를 단어 단위로 감싸 조작키와 낱말이 쪼개지지 않게 한다."""
    current = ""
    for word in value.split():
        candidate = f"{current} {word}" if current else word
        width = ctypes.c_int()
        p.TTF_SizeUTF8(view.fonts[size].font, candidate.encode(), ctypes.byref(width), None)
        if current and width.value > 388:
            view.text(x, y, current, size, color)
            y -= size + 9
            current = word
        else:
            current = candidate
    if current:
        view.text(x, y, current, size, color)
    return y


def draw_catalog(view, game, page):
    fade_to_black(.8)
    bevel((64, 120, 1536, 886), (22, 35, 40), (104, 139, 127))
    view.centered(800, 840, "던전 정비 수첩", 48, GOLD)
    view.centered(800, 792, "장치의 모습과 작동 조건을 확인하세요.", 18, INK)
    present = present_devices(game.level)
    cards = CARDS[page * CARDS_PER_PAGE:(page + 1) * CARDS_PER_PAGE]
    for index, card in enumerate(cards):
        if card.kind == "lever" and game.level.wall_levers:
            card = WALL_LEVER
        elif card.kind == "mirror" and game.level.inspection_mirrors == game.level.mirrors and game.level.mirrors:
            card = INSPECTION_MIRROR
        left, bottom, right, top = 94 + index * 476, 298, 530 + index * 476, 746
        in_room = card.kind in present
        bevel((left, bottom, right, top), (30, 48, 52), TEAL if in_room else (81, 99, 99))
        view.text(left + 24, top - 27, "이 방에 있음" if in_room else "다른 구역의 장치", 16, TEAL if in_room else MUTED)
        view.text(left + 24, top - 68, card.title, 32, INK)
        pictures = card.pictures
        if card.kind == "helper":
            pictures += (("recording_plate", "기록 발판"),)
        for i, (name, label) in enumerate(pictures):
            x = left + 114 + i * 206
            picture(view, name, x, top - 167, stage_id=game.level.id)
            view.centered(x, top - 247, label, 16, MUTED)
        view.text(left + 24, top - 284, "사용 방법", 16, TEAL)
        last = card_text(view, left + 24, top - 313, card.action, 18, INK)
        card_text(view, left + 24, last - 39, card.rule, 16, GOLD)
    view.centered(800, 234, f"{page + 1} / {PAGE_COUNT}    ← → 페이지 이동", 18, INK)
    view.centered(800, 78, "도감을 읽는 동안 게임은 멈춥니다.    Esc 메뉴로 돌아가기", 18, INK)
