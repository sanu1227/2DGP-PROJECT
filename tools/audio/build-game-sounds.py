"""공개 녹음과 Jfxr WAV를 게임용 PCM으로 편집한다.

decoded는 FFmpeg로 변환한 44.1kHz 모노 PCM 폴더, synth는 Jfxr WAV 폴더다.
실행 방법과 원본 출처는 assets/audio/README.md에 정리했다.
"""
from argparse import ArgumentParser
from array import array
from functools import lru_cache
from pathlib import Path
import wave


RATE = 44100
ROOT = Path(__file__).resolve().parents[2] / "assets" / "audio"


def layer(name, at=0, gain=1, start=None, seconds=None, speed=1):
    return name, at, gain, start, seconds, speed


# 목표 피크와 구성 요소. at/start/seconds는 초 단위다.
CUES = {
    "step_1": (.47, layer("stone01", seconds=.22)),
    "step_2": (.46, layer("footstep02", seconds=.19, speed=.96)),
    "step_3": (.44, layer("footstep05", seconds=.20, speed=1.06)),
    "step_4": (.45, layer("footstep07", seconds=.20, speed=.94)),
    "carry": (.35, layer("beltHandle2", seconds=.19)),
    "bump": (.42, layer("stone01", seconds=.12, speed=.82)),
    "part_pick": (.53, layer("metalClick", seconds=.16), layer("quiver-leather-squeeze-01", .045, .32, seconds=.14)),
    "part_drop": (.60, layer("metal-hammer-hit-02", seconds=.30, speed=1.1)),
    "bone_pick": (.52, layer("wood-twigs-break-01", seconds=.16)),
    "bone_drop": (.54, layer("wood-bowl-spoon-03", seconds=.23)),
    "soldier_pick": (.55, layer("wood-bowl-spoon-01", seconds=.24), layer("wood-twigs-break-01", .10, .53, seconds=.17)),
    "soldier_drop": (.57, layer("wood-bowl-spoon-03", seconds=.25), layer("chop", .09, .42, seconds=.14)),
    "rubble": (.57, layer("handsaw-knife-scrape-01", gain=.68, seconds=.24, speed=.72),
               layer("stone01", .18, .89, seconds=.17, speed=.78)),
    "mirror_push": (.53, layer("drawer-open-01", seconds=.25, speed=1.05), layer("metalClick", .19, .45, seconds=.15)),
    "mirror_turn": (.55, layer("keyhole-lockbox-turn-01", seconds=.23), layer("metalClick", .15, .46, seconds=.16)),
    "install": (.66, layer("keyhole-lockbox-insert-01", seconds=.23), layer("metalLatch", .14, .67, seconds=.22)),
    "lever": (.65, layer("creak2", gain=.55, seconds=.22), layer("metalLatch", .095, 1, seconds=.21, speed=.9)),
    "trap": (.64, layer("metal-knife-scrape-02", seconds=.27, speed=1.18), layer("metal-hammer-hit-01", .12, .68, seconds=.31)),
    "deliver": (.55, layer("wood-bowl-spoon-03", seconds=.22), layer("wood-twigs-break-01", .055, .34, seconds=.18)),
    "assemble": (.67, layer("wood-bowl-spoon-01", seconds=.18), layer("wood-twigs-break-01", .095, .58, seconds=.16),
                 layer("wood-bowl-spoon-03", .22, 1.06, seconds=.22, speed=1.12)),
    "deploy": (.62, layer("footstep00", seconds=.19, speed=.84), layer("wood-bowl-spoon-03", .085, .56, seconds=.19)),
    "chute_in": (.59, layer("drawer-close-01", seconds=.17), layer("tube-plastic-whoosh-01", .045, .52, seconds=.20)),
    "chute_out": (.55, layer("wood-bowl-spoon-03", seconds=.20), layer("wood-twigs-break-01", .07, .45, seconds=.17)),
    "plate_down": (.55, layer("stone01", seconds=.19, speed=.7), layer("metalLatch", .045, .45, seconds=.12, speed=1.17)),
    "plate_up": (.48, layer("metalClick", seconds=.14, speed=1.08)),
    "gate_open": (.63, layer("metalLatch", gain=.59, seconds=.17), layer("doorOpen_1", .085, 1, seconds=.49, speed=.87)),
    "gate_close": (.61, layer("doorClose_3", seconds=.56, speed=.90), layer("stone01", .27, .50, seconds=.18, speed=.72)),
    "gate_held": (.45, layer("metalClick", seconds=.13, speed=.78)),
    "worker_step_1": (.47, layer("wood-bowl-spoon-01", seconds=.16, speed=1.25)),
    "worker_step_2": (.46, layer("wood-twigs-break-01", seconds=.14, speed=1.13)),
    "record_tick": (.42, layer("metalClick", seconds=.08, speed=1.28)),
    "ui_move": (.49, layer("metalClick", seconds=.074, speed=1.26)),
    "ui_confirm": (.57, layer("keyhole-lockbox-insert-01", seconds=.12, speed=1.30)),
    "ui_back": (.53, layer("bookPlace3", seconds=.12, speed=1.14)),
    "ui_error": (.50, layer("chop", seconds=.11, speed=.72)),
    "paper_page": (.48, layer("bookFlip3", seconds=.23)),
    "paper_open": (.54, layer("paper_open", seconds=.62)),
    "paper_close": (.52, layer("paper_close", seconds=.61)),
    "paper_draw": (.40, layer("book-page-02", seconds=.12, speed=1.38)),
    "paper_erase": (.44, layer("book-page-02", seconds=.20, speed=.88)),
    "wire_commit": (.61, layer("metalLatch", gain=.74, seconds=.19, speed=1.15), layer("paper_close", .04, .64, seconds=.43)),
    "undo": (.56, layer("keyhole-lockbox-turn-01", gain=.49, seconds=.17, speed=1.19), layer("@undo_tone", .04, .76)),
    "restart": (.55, layer("metalLatch", seconds=.19), layer("creak2", .06, .50, seconds=.24)),
    "stamp": (.64, layer("bookPlace3", seconds=.23, speed=.84), layer("paper_close", .02, .24, seconds=.18)),
    "room_clear": (.65, layer("bookPlace3", seconds=.23, speed=.84), layer("@success", .10, .57)),
    "comic_hero": (.62, layer("cloth4", seconds=.36), layer("metal-hammer-hit-02", .095, .65, seconds=.38, speed=1.13)),
    "comic_debris": (.55, layer("stone01", seconds=.20), layer("wood-twigs-break-01", .12, .48, seconds=.18)),
    "comic_coin": (.57, layer("handleCoins2", seconds=.34)),
    "comic_toolbox": (.56, layer("drawer-open-01", seconds=.42), layer("metalClick", .17, .58, seconds=.17)),
    "comic_toolbox_stop": (.53, layer("bookPlace3", seconds=.23, speed=.83), layer("metalClick", .043, .35, seconds=.13)),
    "comic_inhale": (.36, layer("breath", start=2.31, seconds=.54)),
    "comic_sigh": (.50, layer("breath", start=.09, seconds=1.12, speed=.93)),
    "comic_boss": (.59, layer("cloth3", seconds=.25), layer("bookPlace3", .035, .56, seconds=.19, speed=.9)),
    "comic_clock": (.46, layer("metalClick", seconds=.11), layer("metalClick", .16, .56, seconds=.108)),
    "comic_lift": (.52, layer("beltHandle2", seconds=.29), layer("breath", .08, .45, start=1.29, seconds=.34)),
    "comic_glove": (.49, layer("quiver-leather-squeeze-01", seconds=.38), layer("cloth4", .04, .55, seconds=.25)),
    "comic_dawn": (.46, layer("cloth4", seconds=.37), layer("birds", .16, .76, start=.65, seconds=1.33)),
}


def save(path, samples, peak, *, loop=False):
    maximum = max(map(abs, samples))
    if not maximum:
        raise ValueError(f"빈 효과음: {path}")
    scale = peak * 32767 / maximum
    if not loop:
        fade = int(.027 * RATE)
        samples = [sample * min(1, i / (.002 * RATE), (len(samples) - 1 - i) / fade)
                   for i, sample in enumerate(samples)]
    with wave.open(str(path), "wb") as writer:
        writer.setparams((1, 2, RATE, 0, "NONE", ""))
        writer.writeframes(array("h", (round(sample * scale) for sample in samples)).tobytes())


def build(decoded, synth):
    ROOT.mkdir(exist_ok=True)

    @lru_cache(maxsize=None)
    def read(name):
        directory = synth if name.startswith("@") else decoded
        with wave.open(str(directory / (name.lstrip("@") + ".wav")), "rb") as reader:
            if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, RATE):
                raise ValueError(f"44.1kHz 16비트 모노 PCM이 필요합니다: {name}")
            return array("h", reader.readframes(reader.getnframes()))

    def cut(name, start, seconds, speed):
        source = read(name)
        if start is None:
            threshold = max(map(abs, source)) * .035
            first = max(0, next(i for i, x in enumerate(source) if abs(x) >= threshold) - 88)
        else:
            first = round(start * RATE)
        end = min(len(source), first + round(seconds * RATE * speed)) if seconds else len(source)
        count = int((end - first) / speed)
        return [source[min(end - 1, int(first + i * speed))] for i in range(count)]

    def mix(layers, *, fade_layers=True):
        result = []
        for name, at, gain, start, seconds, speed in layers:
            audio = cut(name, start, seconds, speed)
            offset = round(at * RATE)
            result.extend([0.] * max(0, offset + len(audio) - len(result)))
            for index, value in enumerate(audio):
                fade = min(1, index / 66, (len(audio) - 1 - index) / 700) if fade_layers else 1
                result[offset + index] += value * gain * fade
        return result

    for name, (peak, *layers) in CUES.items():
        save(ROOT / f"{name}.wav", mix(layers), peak)
    for name in ("mana_on", "mana_off", "wire_live", "wire_break", "record_start",
                 "record_done", "worker_seal", "exit_ready"):
        save(ROOT / f"{name}.wav", read("@" + name), .56)

    room = layer("room", start=2, seconds=4.85)
    ambience = {
        "amb_room": [room],
        "amb_crypt": [layer("room", start=8, seconds=4.85, speed=.86)],
        "amb_drain": [room, layer("water-drop-02", .98, .07, seconds=.28),
                      layer("water-drop-02", 3.2, .10, seconds=.29, speed=.86)],
        "amb_relay": [layer("room", start=24, seconds=4.85, speed=.92)],
        "amb_fire": [room, layer("fire", .95, .18, start=0, seconds=2.6)],
    }
    for name, layers in ambience.items():
        samples = mix(layers, fade_layers=False)
        blend = round(.55 * RATE)
        for i in range(blend):
            samples[i] = samples[i - blend] * (1 - i / blend) + samples[i] * i / blend
        save(ROOT / f"{name}.wav", samples[:-blend], .33, loop=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path)
    parser.add_argument("synth", type=Path)
    args = parser.parse_args()
    build(args.decoded, args.synth)
