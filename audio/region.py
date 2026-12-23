"""Cuts the chosen part out of a decoded file, with 3 ms fades so edges do not click."""
import numpy as np


def cut(data, start=0.0, end=0.0, samplerate=48000):
    if not start and not end:
        return data
    a = min(int(start * samplerate), len(data) - 1)
    b = min(int(end * samplerate), len(data)) if end else len(data)
    clip = np.array(data[a:max(b, a + 1)], np.float32)
    n = min(144, len(clip) // 2)
    if n:
        ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
        clip[:n] *= ramp
        clip[-n:] *= ramp[::-1]
    return clip
