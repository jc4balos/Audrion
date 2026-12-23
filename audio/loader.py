"""Decode a whole file to stereo float32. Never call this from the audio thread."""
import numpy as np
import soundfile as sf
import soxr


def decode(path, samplerate):
    data, rate = sf.read(path, dtype="float32", always_2d=True)
    data = np.repeat(data, 2, axis=1) if data.shape[1] == 1 else data[:, :2]
    if rate != samplerate:
        data = soxr.resample(data, rate, samplerate)
    if not len(data):
        raise ValueError("the file has no audio")
    return np.ascontiguousarray(data)
