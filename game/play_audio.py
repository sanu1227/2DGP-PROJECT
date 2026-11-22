"""성공한 행동과 장치 상태 변화에 맞춰 플레이 효과음을 재생한다."""

from dataclasses import dataclass
from math import hypot
from random import Random
from time import perf_counter

from game.mechanics import trace_magic, wire_obstructions
from game.sound_bank import SoundBank


AMBIENCE = {
    "stage_01": ("amb_room", .62), "stage_02": ("amb_crypt", .85),
    "stage_03": ("amb_relay", .64), "stage_04": ("amb_crypt", .72),
    "stage_05": ("amb_drain", 1.), "stage_06": ("amb_relay", .88),
    "stage_07": ("amb_room", .70), "stage_08": ("amb_fire", 1.),
}
PAGES = {"story_next", "story_back", "guide_next", "guide_back", "catalog_prev", "catalog_next"}
BACK = {"resume", "title", "back", "catalog_back", "blueprint_back", "guide_skip"}


@dataclass(frozen=True)
class Cue:
    time: float
    sound: str
    pos: tuple[int, int] | None
    gain: float
    priority: int


class PlayAudio:
    def __init__(self, world=None, ui=None, ambience=None):
        self.world = SoundBank(range(8, 16), 65) if world is None else world
        self.ui = SoundBank(range(1, 4), 37) if ui is None else ui
        self.ambience = SoundBank((0,), 19) if ambience is None else ambience
        self.pending = {}
        self.last_ui = {}
        self.room = None
        self.paused = False
        self.exit_announced = False
        self.step_index = 0
        self.worker_step_index = 0
        self.random = Random()

    def cue(self, sound, time, pos=None, *, key=None, gain=1., priority=1):
        self.pending[key if key is not None else sound] = Cue(time, sound, pos, gain, priority)

    def cancel(self, *keys):
        for key in keys:
            self.pending.pop(key, None)

    def tick(self, now, listener, project):
        if self.paused:
            return
        due = [(key, cue) for key, cue in self.pending.items() if cue.time <= now]
        for key, cue in sorted(due, key=lambda entry: (entry[1].time, -entry[1].priority)):
            del self.pending[key]
            if now - cue.time > .21:
                continue
            pan, falloff = 0., 1.
            if cue.pos is not None:
                # 작은 화면 좌우 차이만 주고, 먼 장치도 들을 수 있게 한다.
                pan = max(-.45, min(.45, (project(cue.pos)[0] - project(listener)[0]) / 720))
                falloff = max(.70, 1 - .044 * hypot(cue.pos[0] - listener[0], cue.pos[1] - listener[1]))
            self.world.play(cue.sound, gain=cue.gain * falloff, pan=pan, priority=cue.priority)

    def play_ui(self, sound, *, cooldown=.075):
        now = perf_counter()
        if now - self.last_ui.get(sound, -10) >= cooldown:
            self.last_ui[sound] = now
            priority = 1 if sound in {"ui_move", "paper_draw"} else 2
            self.ui.play(sound, priority=priority)

    def menu(self, result, old_selection, selection):
        if result is None:
            if old_selection != selection:
                self.play_ui("ui_move")
        elif result in PAGES:
            self.play_ui("paper_page")
        elif result in BACK:
            self.play_ui("ui_back")
        elif result != "restart":
            self.play_ui("ui_confirm")

    def play_step(self, time, carrying):
        choice = self.random.randrange(1, 4)
        self.step_index = (self.step_index + choice) % 4
        self.cue(f"step_{self.step_index + 1}", time, key="foot", gain=.57, priority=0)
        self.pending.pop("carry", None)
        if carrying and self.random.random() < .45:
            self.cue("carry", time + .02, gain=.47, priority=0)

    def enter(self, level_id):
        if level_id != self.room:
            self.ambience.stop()
            self.room = level_id
            if level_id in AMBIENCE:
                sound, gain = AMBIENCE[level_id]
                self.ambience.play(sound, gain=gain, loop=True)
                if self.paused:
                    self.ambience.pause()

    def pause(self):
        if not self.paused:
            self.paused = True
            self.world.pause()
            self.ambience.pause()

    def resume(self):
        if self.paused:
            self.paused = False
            self.world.resume()
            self.ambience.resume()

    def reset(self):
        self.pending.clear()
        self.world.stop()
        self.exit_announced = False

    def close(self):
        self.reset()
        self.world.close()
        self.ambience.close()
        self.ui.close()

    def changed(self, game, previous, now, *, contact, optical_delay, stride):
        state, level = game.state, game.level
        plate_changes = {}
        for pos in sorted(level.plates):
            before, after = game.plate_pressed(pos, previous), game.plate_pressed(pos, state)
            if before != after:
                time = max(now, contact(pos))
                plate_changes[pos] = time
                self.cue("plate_down" if after else "plate_up", time, pos, key=("plate", pos))
        power_before = trace_magic(level, previous)[1] if level.receivers else set()
        power_after = trace_magic(level, state)[1] if level.receivers else set()
        for pos in sorted(power_before ^ power_after):
            self.cue("mana_on" if pos in power_after else "mana_off", now + optical_delay, pos,
                     key=("receiver", pos), priority=2)

        wire_times = {}
        for removed in set(previous.wires) - set(state.wires):
            self.cancel(("wire_live", removed), ("wire_break", removed))
        for wire in state.wires:
            old = dict(wire_obstructions(level, previous, wire)) if wire in previous.wires else {}
            new = dict(wire_obstructions(level, state, wire))
            time = plate_changes.get(wire.plate, now)
            if wire in previous.wires and new != old:
                time = max(time, now + optical_delay)
            if not new:
                self.cancel(("wire_break", wire))
            for pos, material in new.items():
                if old.get(pos) != material:
                    self.cue("wire_break", time + .045, pos, key=("wire_break", wire), priority=3)
                    break
            live = game.plate_pressed(wire.plate, state) and not new
            was_live = wire in previous.wires and game.plate_pressed(wire.plate, previous) and not old
            if live != was_live:
                self.pending.pop(("wire_live", wire), None)
            if live and not was_live:
                self.cue("wire_live", time + .045, wire.gate, key=("wire_live", wire), priority=2)
            wire_times[wire.gate] = time

        for pos, control in sorted(level.gates.items()):
            before = game.gate_status(pos, previous, powered_receivers=power_before)
            after = game.gate_status(pos, state, powered_receivers=power_after)
            if before == after:
                continue
            time = max(plate_changes.get(control, now), wire_times.get(pos, now))
            if control in level.receivers:
                time = now + optical_delay
            elif control in level.replay_workers:
                time = now + stride
            if after == "open" and before == "held":
                self.pending.pop(("gate", pos), None)
                continue
            delay = .08 if after != "held" else .02
            sound = {"open": "gate_open", "closed": "gate_close", "held": "gate_held"}[after]
            self.cue(sound, time + delay,
                     pos, key=("gate", pos), gain=.65 if after == "held" else .92, priority=2)

        if state.recording:
            if not previous.recording:
                self.cue("record_start", now + .13, state.player, priority=2)
            elif state.recording.inputs != previous.recording.inputs:
                self.cue("record_tick", now + .13, state.player, gain=.58)
        elif previous.recording:
            self.pending.pop("record_tick", None)
            self.cue("record_done", now + .13, state.player, priority=2)

        for origin, pos in state.replay_workers.items():
            old_pos = previous.replay_workers[origin]
            if pos == old_pos:
                if (previous.echo and state.echo and state.echo.origin == origin
                        and previous.echo.origin == origin and state.echo.remaining != previous.echo.remaining):
                    self.cue("record_tick", now + stride, pos, key=("worker_tap", origin), gain=.42)
                continue
            self.worker_step_index = 1 - self.worker_step_index
            self.cue(f"worker_step_{self.worker_step_index + 1}", now + stride, pos,
                     key=("worker_step", origin), gain=.60, priority=0)
            self.pending.pop(("worker_seal", origin), None)
            seals, _ = level.echo_links[origin]
            if pos in seals.values():
                self.cue("worker_seal", now + stride + .045, pos, key=("worker_seal", origin), priority=2)

        if state.cleared and not previous.cleared:
            self.pending.pop("exit_ready", None)
            self.cue("room_clear", now, priority=4)
        elif not self.exit_announced and game.ready_to_exit and game.exit_requirements(previous):
            self.exit_announced = True
            self.cue("exit_ready", now + .30, priority=2)
        elif not game.ready_to_exit and self.pending.pop("exit_ready", None):
            self.exit_announced = False
