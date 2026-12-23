"""Runs macro steps on the GUI thread without blocking. tick() is called by a timer."""
import logging
import time

ACTIONS = ["play", "pause", "stop", "restart", "fade_in", "fade_out", "fade_out_pause",
           "fade_out_stop", "load_play", "pad", "stop_pad", "stop_samples", "duck", "unduck",
           "next_cue", "wait", "emergency"]


def step(action, target="", seconds=0, delay=0, wait=False, file=""):
    return dict(action=action, target=target, seconds=seconds, delay=delay, wait=wait, file=file)


def touched(steps):
    """Audio sources a macro affects, used to detect conflicts."""
    found = set()
    for s in steps:
        a, t = s["action"], s["target"]
        if a in ("pad", "stop_pad", "stop_samples"):
            found.add("Samples")
        elif a in ("duck", "unduck", "next_cue"):
            found.update(("Deck A", "Deck B"))
        elif a not in ("wait", "emergency"):
            found.update(f"Deck {d}" for d in ("AB" if t == "Both" else t) if d in "AB")
    return found


class Runner:
    def __init__(self, execute, report=lambda text: None, clock=time.monotonic):
        self.execute, self.report, self.clock = execute, report, clock
        self.runs, self.ticking = {}, False

    def start(self, name, steps):
        if name in self.runs:
            return
        targets = touched(steps)
        for other, run in list(self.runs.items()):
            if run["targets"] & targets:
                self.cancel(other)
        self.runs[name] = dict(steps=steps, i=0, due=0, delayed=False, ready=None, targets=targets)
        self.report(f"Running: {name}")
        self.tick()

    def cancel(self, name):
        if self.runs.pop(name, None):
            self.report(f"Cancelled: {name}")

    def cancel_all(self):
        for name in list(self.runs):
            self.cancel(name)

    def tick(self):
        if self.ticking:
            return
        self.ticking = True
        try:
            for name, run in list(self.runs.items()):
                self._advance(name, run)
        finally:
            self.ticking = False

    def _advance(self, name, run):
        while self.runs.get(name) is run:
            if (run["ready"] and not run["ready"]()) or self.clock() < run["due"]:
                return
            run["ready"] = None
            if run["i"] == len(run["steps"]):
                del self.runs[name]
                return self.report(f"Finished: {name}")
            s = run["steps"][run["i"]]
            if not run["delayed"]:
                run["delayed"], run["due"] = True, self.clock() + s["delay"]
                continue
            try:
                result = self.execute(s)
            except Exception as error:
                logging.exception("Macro %s failed", name)
                self.runs.pop(name, None)
                return self.report(f"FAILED: {name}, step {run['i'] + 1}: {error}")
            run["i"], run["delayed"] = run["i"] + 1, False
            if callable(result):          # loading: always wait, so later steps see the track
                run["ready"] = result
            elif s["wait"] and result:
                run["due"] = self.clock() + result + 0.05


def button(name, color, *steps, confirm=False):
    return dict(name=name, color=color, steps=list(steps), confirm=confirm, enabled=True)


TEMPLATES = [
    button("Dramatic entrance", "#5b3a8e", step("fade_out_stop", "A", 3, wait=True), step("stop_samples"),
           step("pad", "1", delay=1), step("load_play", "B", 4)),
    button("Presentation start", "#1f5f8b", step("fade_out_stop", "Both", 3, wait=True),
           step("stop_samples"), step("pad", "2")),
    button("Awarding", "#8a6d1d", step("duck", "30", 1, wait=True), step("pad", "3", wait=True),
           step("pad", "4")),
    button("Intermission", "#2e6b4f", step("fade_out_stop", "A", 3), step("load_play", "B", 3)),
    button("MC speaking", "#40506b", step("duck", "25", 1)),
    button("Party mode", "#8b2f62", step("fade_out_stop", "Both", 3, wait=True), step("load_play", "A", 1)),
    button("End event", "#6b4030", step("fade_out_stop", "Both", 5, wait=True), step("stop_samples"),
           step("load_play", "A", 3), confirm=True),
    button("Emergency silence", "#b0202c", step("emergency")),
]
