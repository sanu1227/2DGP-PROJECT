"""SDL_mixer 효과음 채널을 화면과 용도별로 관리한다."""

from ctypes import cast, c_void_p
from pathlib import Path
import warnings


AUDIO_ROOT = Path(__file__).resolve().parents[1] / "assets" / "audio"
CHANNEL_COUNT = 16


class SoundBank:
    def __init__(self, channels, volume):
        self.channels = tuple(channels)
        self.volume = volume
        self.percent = 100
        self.sounds = {}
        self.active = {}
        self.unavailable = set()
        self.disabled = False

    def active_channels(self):
        import pico2d.pico2d as p

        for channel, (sound, _, _) in list(self.active.items()):
            if (not p.Mix_Playing(channel)
                    or cast(p.Mix_GetChunk(channel), c_void_p).value != cast(sound.wav, c_void_p).value):
                del self.active[channel]
        return tuple(self.active)

    def set_percent(self, percent):
        import pico2d.pico2d as p

        self.percent = percent
        for channel in self.active_channels():
            p.Mix_Volume(channel, round(self.active[channel][2] * percent / 100))

    def play(self, name, *, gain=1., pan=0., priority=1, loop=False):
        import pico2d.pico2d as p

        if self.disabled or name in self.unavailable:
            return
        if not p.Mix_QuerySpec(None, None, None):
            self.disabled = True
            warnings.warn("오디오 장치가 없어 효과음 없이 진행합니다.", RuntimeWarning)
            return
        try:
            if name not in self.sounds:
                self.sounds[name] = p.load_wav(str(AUDIO_ROOT / f"{name}.wav"))
        except OSError as error:
            self.unavailable.add(name)
            warnings.warn(f"효과음을 불러올 수 없습니다 ({name}): {error}", RuntimeWarning)
            return
        if p.Mix_AllocateChannels(-1) < CHANNEL_COUNT:
            p.Mix_AllocateChannels(CHANNEL_COUNT)
        self.active_channels()
        channel = next((number for number in self.channels if not p.Mix_Playing(number)), None)
        if channel is None and self.active:
            lowest = min(self.active, key=lambda number: self.active[number][1])
            if self.active[lowest][1] < priority:
                p.Mix_HaltChannel(lowest)
                channel = lowest
        if channel is None:
            return
        sound = self.sounds[name]
        base_volume = min(128, max(0, round(self.volume * gain)))
        p.Mix_Volume(channel, round(base_volume * self.percent / 100))
        p.Mix_SetPanning(channel, round(255 * (1 - max(0., pan))), round(255 * (1 + min(0., pan))))
        if p.Mix_PlayChannel(channel, sound.wav, -1 if loop else 0) >= 0:
            self.active[channel] = (sound, priority, base_volume)

    def pause(self):
        import pico2d.pico2d as p

        for channel in self.active_channels():
            p.Mix_Pause(channel)

    def resume(self):
        import pico2d.pico2d as p

        for channel in self.active_channels():
            p.Mix_Resume(channel)

    def stop(self):
        import pico2d.pico2d as p

        for channel in self.active_channels():
            p.Mix_HaltChannel(channel)
        self.active.clear()

    def close(self):
        self.stop()
        self.sounds.clear()
