"""One music deck. After start-up, only the audio thread calls these methods."""
import numpy as np

DECLICK = 0.01  # seconds


class Deck:
    def __init__(self, samplerate=48000):
        self.sr = samplerate
        self.data = None          # float32 (frames, 2), fully decoded before load()
        self.title = "No track loaded"
        self.pos = 0
        self.state = "empty"      # empty, stopped, playing, paused
        self.gain = 0.0           # transport and fade gain
        self.rate = 1.0
        self.hot, self.loop_start, self.loop_end, self.looping = [None] * 4, None, None, False
        self._ramp = None         # (start, target, total, done, curve, then)

    def load(self, data, title):
        self.data, self.title = data, title
        self.clear_marks()
        self.pos, self.gain, self._ramp, self.state = 0, 0.0, None, "stopped"

    def _start_ramp(self, target, seconds, curve="linear", then=None):
        total = max(1, int(seconds * self.sr))
        self._ramp = (self.gain, target, total, 0, curve, then)

    def play(self):
        if self.data is not None:
            self.state = "playing"
            self._start_ramp(1.0, DECLICK)

    def pause(self):
        if self.state == "playing":
            self._start_ramp(0.0, DECLICK, then="pause")

    def stop(self):
        if self.state == "playing":
            self._start_ramp(0.0, DECLICK, then="stop")
        elif self.state == "paused":
            self._finish("stop")

    def restart(self):
        if self.data is not None:
            self.pos, self.gain = 0, 0.0
            self.play()

    def seek(self, fraction):
        if self.data is not None:
            self.pos = int(min(max(fraction, 0.0), 1.0) * (len(self.data) - 1))

    def fade_in(self, seconds, curve):
        if self.data is not None:
            if self.state != "playing":
                self.gain = 0.0
                self.state = "playing"
            self._start_ramp(1.0, seconds, curve)

    def fade_out(self, seconds, curve, then=None):
        """then: None (keep playing silently), "stop" or "pause"."""
        if self.state == "playing":
            self._start_ramp(0.0, seconds, curve, then)

    def set_region(self, start, end, loop):
        """Seconds. Starts at 'start'; loops start..end (0 = end of file) when asked."""
        if self.data is None:
            return
        self.pos = min(int(start * self.sr), len(self.data) - 1)
        if loop:
            self.loop_start = self.pos
            self.loop_end = min(int(end * self.sr), len(self.data)) if end else len(self.data)
            self.looping = self.loop_end > self.loop_start

    def clear_marks(self):
        self.hot, self.loop_start, self.loop_end, self.looping = [None] * 4, None, None, False

    def hot_cue(self, i):
        """First press stores the position; later presses jump there and play."""
        if self.data is None:
            return
        if self.hot[i] is None:
            self.hot[i] = self.pos
        else:
            self.pos = self.hot[i]
            if self.state != "playing":
                self.play()

    def set_loop_start(self):
        self.loop_start, self.loop_end, self.looping = self.pos, None, False

    def set_loop_end(self):
        if self.loop_start is not None and self.pos - self.loop_start > self.sr * 0.05:
            self.loop_end, self.looping = self.pos, True
            self.pos = self.loop_start

    def toggle_loop(self):
        if self.loop_end is not None:
            self.looping = not self.looping
            if self.looping and self.pos >= self.loop_end:
                self.pos = self.loop_start

    def fade_progress(self):
        r = self._ramp
        return None if r is None or r[2] <= self.sr * DECLICK else r[3] / r[2]

    def _finish(self, then):
        self._ramp, self.gain = None, 0.0
        if then == "stop":
            self.state, self.pos = "stopped", 0
        elif then == "pause":
            self.state = "paused"

    def _envelope(self, frames):
        env = np.full(frames, self.gain, dtype=np.float32)
        if self._ramp is None:
            return env, None
        start, target, total, done, curve, then = self._ramp
        n = min(frames, total - done)
        t = np.arange(done + 1, done + n + 1, dtype=np.float32) / total
        if curve == "power":
            t = np.sin(t * np.pi / 2) if target > start else 1 - np.cos(t * np.pi / 2)
        env[:n] = start + (target - start) * t
        env[n:] = target
        self.gain = float(env[n - 1])
        done += n
        if done >= total:
            self._ramp, self.gain = None, target
            return env, then
        self._ramp = (start, target, total, done, curve, then)
        return env, None

    def render(self, frames):
        out = np.zeros((frames, 2), dtype=np.float32)
        if self.state != "playing":
            return out
        env, then = self._envelope(frames)
        at = self.pos + np.arange(frames + 1) * self.rate
        if self.looping and self.pos < self.loop_end:
            past = at >= self.loop_end
            at[past] = self.loop_start + (at[past] - self.loop_start) % (self.loop_end - self.loop_start)
        now = at[:frames]
        n = int(np.count_nonzero(now <= len(self.data) - 1))
        low = now[:n].astype(np.int64)
        high = np.minimum(low + 1, len(self.data) - 1)
        mix = (now[:n] - low)[:, None]
        out[:n] = (self.data[low] * (1 - mix) + self.data[high] * mix) * env[:n, None]
        self.pos = min(float(at[frames]), len(self.data))
        if then:
            self._finish(then)
        elif self.pos >= len(self.data):
            self._finish("stop")
        return out
