"""만화의 동작 시간에 맞춰 한 번씩 재생하는 효과음."""

from game.character_motion import ACCEL_SECONDS, EXHALE_START, INHALE_START, WALK_END, WALK_START
from game.comic_effects import IMPACTS, PANEL_BEATS
from game.sound_bank import SoundBank
from game.story import ENDING, MIDPOINT


STEP_TIMES = (WALK_START, *(WALK_START + ACCEL_SECONDS / 2
              + n * (WALK_END - WALK_START - ACCEL_SECONDS / 2) / 4 for n in range(1, 5)),
              WALK_END + (INHALE_START - WALK_END) * .53)
STEP_CUES = ("step_2", "step_1", "step_3", "step_2", "step_4", "step_1")
CUES = (
    ((IMPACTS[0][0][0], "comic_hero"), (.94, "worker_step_2")),
    ((IMPACTS[1][0][0], "comic_debris"), (.58, "step_4"), (.92, "comic_coin"),
     (1.16, "step_3")),
    tuple(sorted((*zip(STEP_TIMES, STEP_CUES), (.33, "comic_toolbox"), (1.36, "carry"),
                  (2.70, "comic_toolbox_stop"), (INHALE_START, "comic_inhale"),
                  (EXHALE_START, "comic_sigh")))),
    ((IMPACTS[3][0][0], "comic_boss"), (IMPACTS[3][1][0], "comic_clock")),
)
PANEL_SOUNDS = {
    "midpoint_gate": "gate_open", "midpoint_checklist": "paper_page",
    "midpoint_light": "mana_off", "midpoint_toolbox": "comic_lift",
    "ending_repair": "install", "ending_hero": "comic_glove",
    "ending_report": "stamp", "ending_dawn": "comic_dawn",
}
COMIC_CUES = {"story": CUES}
for scene, pages in (("midpoint", MIDPOINT), ("ending", ENDING)):
    COMIC_CUES[scene] = tuple(((PANEL_BEATS[page.atlas].time, PANEL_SOUNDS[page.atlas]),) for page in pages)
MAX_LATENESS = .20


class SDLStorySounds(SoundBank):
    def __init__(self):
        super().__init__(range(4, 8), 65)


class StoryAudio:
    def __init__(self, backend=None):
        self.backend = backend if backend is not None else SDLStorySounds()
        self.scene = None
        self.index = None
        self.cursor = 0.0
        self.paused = False

    def set_paused(self, paused):
        if paused != self.paused:
            (self.backend.pause if paused else self.backend.resume)()
            self.paused = paused

    def seek(self, index, elapsed=0.0, paused=False, *, scene="story"):
        self.backend.stop()
        self.scene = scene
        self.index, self.cursor, self.paused = index, elapsed, paused

    def update(self, index, elapsed, paused=False, *, scene="story"):
        if scene != self.scene or index != self.index:
            self.seek(index, scene=scene)
        elif elapsed < self.cursor:
            self.seek(index, elapsed, paused, scene=scene)
        self.set_paused(paused)
        if not paused:
            for time, name in COMIC_CUES[scene][index]:
                # 프레임 경계에서 딱 한 번. 긴 멈춤 뒤 지나간 소리를 몰아서 재생하지 않는다.
                if self.cursor < time <= elapsed and elapsed - time <= MAX_LATENESS:
                    self.backend.play(name)
            self.cursor = elapsed

    def stop(self):
        if self.index is not None:
            self.backend.stop()
        self.scene = None
        self.index, self.cursor, self.paused = None, 0.0, False

    def close(self):
        self.stop()
        self.backend.close()
