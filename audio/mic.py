"""Mic monitoring through VST3 effects. feed(): input thread. pull(): output thread."""
from threading import Lock

import numpy as np

from .chain import Chain


class MicBus:
    def __init__(self, samplerate=48000):
        self.sr, self.on, self.volume = samplerate, False, 0.8
        self.chain = Chain()
        self.monitor = False
        self._buffer, self._lock = np.zeros((0, 2), np.float32), Lock()

    def feed(self, data):
        if not (self.on or self.monitor):
            return
        x = np.repeat(data[:, :1], 2, axis=1).astype(np.float32)
        x = self.chain.process(x, self.sr)
        with self._lock:   # keep at most 100 ms, so delay cannot grow
            self._buffer = np.concatenate((self._buffer, x))[-self.sr // 10:]

    def pull(self, frames):
        out = np.zeros((frames, 2), np.float32)
        with self._lock:
            chunk, self._buffer = self._buffer[:frames], self._buffer[frames:]
        if self.on or self.monitor:
            out[:len(chunk)] = chunk * self.volume
        return out
