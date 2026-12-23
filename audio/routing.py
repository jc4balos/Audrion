"""Output routing: main stereo/left/right, and a mono monitor feed on any channel(s)."""
from threading import Lock

import numpy as np

MAIN_CHANNELS = {"stereo": (0, 1), "left": (0,), "right": (1,)}


def place_main(out, main, mode):
    """Write the stereo mix. Left/right only gets a mono fold-down, so nothing is lost."""
    if mode == "stereo":
        out[:, :2] = main
    else:
        out[:, MAIN_CHANNELS[mode][0]] = main.mean(axis=1)


def place_monitor(out, mono, channels):
    for c in channels:
        if c < out.shape[1]:
            out[:, c] = mono


class MonitorFeed:
    """Carries monitor audio to a second device. The delay is capped, so clock drift cannot grow."""
    def __init__(self, limit=4800):
        self.limit, self._lock = limit, Lock()
        self._buffer = np.zeros(0, np.float32)

    def push(self, mono):
        with self._lock:
            self._buffer = np.concatenate((self._buffer, mono))[-max(self.limit, len(mono)):]

    def pull(self, frames):
        out = np.zeros(frames, np.float32)
        with self._lock:
            chunk, self._buffer = self._buffer[:frames], self._buffer[frames:]
        out[:len(chunk)] = chunk
        return out
