"""Central mixer and output stream. The GUI talks to the audio thread via post()."""
import logging
from time import monotonic
from queue import Empty, SimpleQueue

import numpy as np
from scipy.signal import lfilter

from .deck import Deck
from .mic import MicBus
from .sampler import Sampler

SR = 48000
POLES = [float(np.exp(-2 * np.pi * f / SR)) for f in (250, 2500)]


class AudioEngine:
    def __init__(self):
        self.decks = [Deck(SR), Deck(SR)]
        self.sampler = Sampler()
        self.mic, self.last_callback = MicBus(SR), 0.0
        self.eq = [[1.0, 1.0, 1.0], [1.0, 1.0, 1.0]]   # bass, mid, treble
        self._eq_state = np.zeros((2, 2, 1, 2))
        self.mic_level, self.mic_threshold, self.mic_floor, self.mic_release = 0.0, 0.08, 0.3, 1.5
        self._mic_gain, self._mic_hold = 1.0, 0
        self.duck, self.duck_target, self.duck_rate = 1.0, 1.0, 1.0
        self.volumes = [0.8, 0.8]
        self.mutes = [False, False]
        self.master = 0.8
        self.crossfade = 0.5
        self.curve = "power"
        self.emergency = False
        self.peaks = [0.0, 0.0, 0.0]   # deck A, deck B, master
        self.clipped = False
        self._levels = [0.0, 0.0]
        self._commands = SimpleQueue()
        self.stream = None

    def post(self, fn, *args):
        self._commands.put((fn, args))

    def set_duck(self, level, seconds):
        self.duck_rate = 1 / (max(seconds, 0.05) * SR)
        self.duck_target = level

    def stop_all(self):
        for deck in self.decks:
            self.post(deck.stop)
        self.post(self.sampler.stop_all)

    def _tone(self, i, x):
        low, upper = (0, 0)
        bands = []
        for n, pole in enumerate(POLES):
            y, self._eq_state[i, n] = lfilter([1 - pole], [1, -pole], x, axis=0,
                                              zi=self._eq_state[i, n])
            bands.append(y)
        low, upper = bands
        bass, mid, treble = self.eq[i]
        return (low * bass + (upper - low) * mid + (x - upper) * treble).astype(np.float32)

    def _speech(self, frames):
        if self.mic_level > self.mic_threshold:
            self._mic_hold = int(0.6 * SR)     # bridge pauses between words
        else:
            self._mic_hold = max(self._mic_hold - frames, 0)
        target = self.mic_floor if self._mic_hold else 1.0
        seconds = 0.1 if target < self._mic_gain else self.mic_release
        move = frames / (seconds * SR)
        self._mic_gain += min(max(target - self._mic_gain, -move), move)
        return self._mic_gain

    def render(self, frames):
        while True:
            try:
                fn, args = self._commands.get_nowait()
            except Empty:
                break
            fn(*args)
        x = self.crossfade
        if self.curve == "power":
            sides = (np.cos(x * np.pi / 2), np.sin(x * np.pi / 2))
        else:
            sides = (1 - x, x)
        mix = np.zeros((frames, 2), dtype=np.float32)
        move = frames * self.duck_rate
        self.duck += min(max(self.duck_target - self.duck, -move), move)
        speech = self._speech(frames)
        for i, deck in enumerate(self.decks):
            target = 0.0 if self.mutes[i] else float(self.volumes[i] * sides[i] * self.master * self.duck * speech)
            ramp = np.linspace(self._levels[i], target, frames, dtype=np.float32)
            self._levels[i] = target
            signal = self._tone(i, deck.render(frames)) * ramp[:, None]
            self.peaks[i] = float(np.abs(signal).max())
            mix += signal
        mix += self.sampler.render(frames) * self.master
        mix += self.mic.pull(frames) * self.master
        if self.emergency:
            n = min(frames, 128)       # under 3 ms: immediate, without a hard click
            mix[:n] *= np.linspace(self._muted_from, 0, n, dtype=np.float32)[:, None]
            mix[n:] = 0
            self._muted_from = 0.0
        else:
            self._muted_from = 1.0
        self.peaks[2] = float(np.abs(mix).max())
        if self.peaks[2] > 1.0:
            self.clipped = True
        return np.clip(mix, -1, 1)

    _muted_from = 1.0

    def _callback(self, outdata, frames, time, status):
        self.last_callback = monotonic()
        outdata[:] = self.render(frames)

    def devices(self):
        import sounddevice as sd
        apis = sd.query_hostapis()
        return [(i, f"{d['name']} ({apis[d['hostapi']]['name']})")
                for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] >= 2]

    def start(self, device=None, blocksize=1024):
        import sounddevice as sd
        self.stop()
        index = sd.default.device[1] if device is None else device
        api = sd.query_hostapis(sd.query_devices(index)["hostapi"])["name"]
        extra = sd.WasapiSettings(auto_convert=True) if "WASAPI" in api else None
        stream = sd.OutputStream(samplerate=SR, device=index, channels=2, dtype="float32",
                                 blocksize=blocksize, callback=self._callback,
                                 extra_settings=extra)
        self.last_callback = monotonic()
        stream.start()
        self.stream = stream
        logging.info("Audio started on device %s", index)

    def stop(self):
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                logging.exception("Closing the audio stream failed")
            self.stream = None
