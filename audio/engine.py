"""Central mixer and output stream. The GUI talks to the audio thread via post()."""
import logging
from time import monotonic
from queue import Empty, SimpleQueue

import numpy as np
from scipy.signal import lfilter

from .chain import Chain
from .deck import Deck
from .mic import MicBus
from .routing import MAIN_CHANNELS, MonitorFeed, place_main, place_monitor
from .sampler import Sampler

SR = 48000
POLES = [float(np.exp(-2 * np.pi * f / SR)) for f in (250, 2500)]


class AudioEngine:
    def __init__(self):
        self.decks = [Deck(SR), Deck(SR)]
        self.sampler = Sampler()
        self.master_chain = Chain()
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
        self.main_mode, self.monitor, self.monitor_volume = "stereo", None, 0.8
        self.monitor_status, self.monitor_stream, self._feed = "Monitor is off.", None, None
        self.cue = [False, False]
        self.monitor_mix = np.zeros(0, np.float32)
        self._shared, self._beep = (), 0
        self._device, self._blocksize = None, 1024
        self._preview, self._preview_pos = None, 0

    def preview(self, data, loop=False):
        self._preview, self._preview_pos, self._preview_loop = data, 0, loop

    def beep(self):
        self._beep = SR // 4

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
        cued = np.zeros((frames, 2), dtype=np.float32)
        for i, deck in enumerate(self.decks):
            target = 0.0 if self.mutes[i] else float(self.volumes[i] * sides[i] * self.master * self.duck * speech)
            ramp = np.linspace(self._levels[i], target, frames, dtype=np.float32)
            self._levels[i] = target
            raw = self._tone(i, deck.render(frames))
            if self.cue[i]:
                cued += raw                    # before fader, crossfader and mute
            signal = raw * ramp[:, None]
            self.peaks[i] = float(np.abs(signal).max())
            mix += signal
        mix += self.sampler.render(frames) * self.master
        voice = self.mic.pull(frames)
        if self.mic.on:
            mix += voice * self.master
        if self.mic.monitor:
            cued += voice
        mon = cued.mean(axis=1)
        if self._preview is not None:
            if self._preview_loop:
                chunk = self._preview[np.arange(self._preview_pos, self._preview_pos + frames) % len(self._preview)]
            else:
                chunk = self._preview[self._preview_pos:self._preview_pos + frames]
            mon[:len(chunk)] += chunk.mean(axis=1)
            self._preview_pos += len(chunk)
            if self._preview_loop:
                self._preview_pos %= len(self._preview)
            elif self._preview_pos >= len(self._preview):
                self._preview = None
        if self._beep:
            n = min(frames, self._beep)
            t = np.arange(SR // 4 - self._beep, SR // 4 - self._beep + n)
            mon[:n] += (0.3 * np.sin(2 * np.pi * 880 * t / SR)).astype(np.float32)
            self._beep -= n
        self.monitor_mix = np.clip(mon * self.monitor_volume, -1, 1)
        mix = self.master_chain.process(mix, SR)     # before mute, so effect tails are muted too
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
        mix = self.render(frames)
        outdata.fill(0)
        place_main(outdata, mix, self.main_mode)
        if self._shared:
            place_monitor(outdata, self.monitor_mix, self._shared)
        elif self._feed is not None:
            self._feed.push(self.monitor_mix)

    def outputs(self):
        """name -> (index, output channel count), mono devices included."""
        import sounddevice as sd
        apis = sd.query_hostapis()
        return {f"{d['name']} ({apis[d['hostapi']]['name']})": (i, d["max_output_channels"])
                for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0}

    def devices(self):
        return [(i, name) for name, (i, count) in self.outputs().items() if count >= 2]

    def _open(self, index, channels, blocksize, callback):
        import sounddevice as sd
        api = sd.query_hostapis(sd.query_devices(index)["hostapi"])["name"]
        extra = sd.WasapiSettings(auto_convert=True) if "WASAPI" in api else None
        stream = sd.OutputStream(samplerate=SR, device=index, channels=channels, dtype="float32",
                                 blocksize=blocksize, callback=callback, extra_settings=extra)
        stream.start()
        return stream

    def start(self, device=None, blocksize=1024):
        import sounddevice as sd
        self.stop()
        index = sd.default.device[1] if device is None else device
        self._device, self._blocksize = index, blocksize
        self._shared, self._feed, self.monitor_status = (), None, "Monitor is off."
        channels, separate = 2, None
        if self.monitor:
            name, wanted = self.monitor
            target, count = self.outputs().get(name, (None, 0))
            if target is None or max(wanted) >= count:
                self.monitor_status = "Monitor device or channel not found."
            elif target != index:
                separate = (target, count, wanted)
            elif set(wanted) & set(MAIN_CHANNELS[self.main_mode]):
                self.monitor_status = ("Monitor is off: that channel also carries the main output. "
                                       "Pick another channel, or set Main to Left or Right only.")
            else:
                channels, self._shared = count, wanted
                self.monitor_status = "Monitor ready (same device as main)."
        self.last_callback = monotonic()
        try:
            self.stream = self._open(index, channels, blocksize, self._callback)
        except Exception:
            self._shared = ()
            raise
        if separate:
            self._start_monitor(*separate, blocksize)
        logging.info("Audio started on device %s", index)

    def _start_monitor(self, index, count, wanted, blocksize):
        feed = MonitorFeed(max(4800, blocksize * 3))

        def play(outdata, frames, time, status):
            outdata.fill(0)
            place_monitor(outdata, feed.pull(frames), wanted)
        try:
            self.monitor_stream = self._open(index, count, blocksize, play)
            self._feed, self.monitor_status = feed, "Monitor ready."
        except Exception as error:
            logging.exception("Monitor start failed")
            self.monitor_status = f"Could not open the monitor: {error}"

    def restart(self):
        self.start(self._device, self._blocksize)

    def stop(self):
        for name in ("stream", "monitor_stream"):
            stream = getattr(self, name)
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    logging.exception("Closing an audio stream failed")
                setattr(self, name, None)
