"""Pad playback. After start-up, only the audio thread calls these methods."""
import numpy as np

PADS, MAX_VOICES, RELEASE = 144, 32, 480   # RELEASE: 10 ms at 48 kHz


class Voice:
    def __init__(self, pad, data, loop, level):
        self.pad, self.data, self.loop, self.level = pad, data, loop, level
        self.pos, self.left = 0, None     # left: release samples remaining


class Sampler:
    def __init__(self):
        self.voices = []
        self.volumes = [1.0] * (PADS + 1)   # last slot: cue effects
        self.master = 0.8
        self.progress = {}                # pad -> 0..1, read by the GUI

    def _active(self, pad):
        return [v for v in self.voices if v.pad == pad and v.left is None]

    def trigger(self, pad, data, mode, overlap):
        """mode: one_shot, loop, hold, restart. overlap: overlap, stop, single."""
        active = self._active(pad)
        if active:
            if mode == "loop":
                return self.stop(pad)
            if mode == "restart" or overlap == "stop":
                self.stop(pad)
            elif overlap == "single":
                return
        if len(self.voices) >= MAX_VOICES:
            self.voices.pop(0)
        level = self.volumes[pad] * self.master
        self.voices.append(Voice(pad, data, mode in ("loop", "hold"), level))

    def stop(self, pad):
        for v in self._active(pad):
            v.left = RELEASE

    def stop_all(self):
        for v in self.voices:
            if v.left is None:
                v.left = RELEASE

    def render(self, frames):
        out = np.zeros((frames, 2), dtype=np.float32)
        keep, progress = [], {}
        for v in self.voices:
            size = len(v.data)
            n = frames if v.loop else min(frames, size - v.pos)
            if v.left is not None:
                n = min(n, v.left)
            target = self.volumes[v.pad] * self.master
            gain = np.linspace(v.level, target, n, dtype=np.float32)
            v.level = target
            if v.left is not None:
                gain *= np.arange(v.left - 1, v.left - n - 1, -1, dtype=np.float32) / RELEASE
                v.left -= n
            index = np.arange(v.pos, v.pos + n) % size
            out[:n] += v.data[index] * gain[:, None]
            v.pos = (v.pos + n) % size if v.loop else v.pos + n
            if v.left != 0 and (v.loop or v.pos < size):
                keep.append(v)
                progress[v.pad] = v.pos / size
        self.voices, self.progress = keep, progress
        return out
