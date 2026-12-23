"""Mic monitoring through VST3 effects. feed(): input thread. pull(): output thread."""
import logging
from threading import Lock

import numpy as np


class MicBus:
    def __init__(self, samplerate=48000):
        self.sr, self.on, self.volume = samplerate, False, 0.8
        self.board, self.error = None, ""
        self.monitor = False
        self._buffer, self._lock = np.zeros((0, 2), np.float32), Lock()

    def feed(self, data):
        if not (self.on or self.monitor):
            return
        x = np.repeat(data[:, :1], 2, axis=1).astype(np.float32)
        board = self.board
        if board is not None:
            try:
                x = board(x.T, self.sr, reset=False).T
            except Exception as error:
                logging.exception("Mic effect failed; bypassed")
                self.board, self.error = None, str(error)
        with self._lock:   # keep at most 100 ms, so delay cannot grow
            self._buffer = np.concatenate((self._buffer, x))[-self.sr // 10:]

    def pull(self, frames):
        out = np.zeros((frames, 2), np.float32)
        with self._lock:
            chunk, self._buffer = self._buffer[:frames], self._buffer[frames:]
        if self.on or self.monitor:
            out[:len(chunk)] = chunk * self.volume
        return out
