from macros.engine import TEMPLATES, Runner, step


def make():
    now, done = [0.0], []

    def execute(s):
        done.append(s["action"])
        return s["seconds"]
    return Runner(execute, clock=lambda: now[0]), now, done


def test_waits_for_fade_and_delay():
    r, now, done = make()
    r.start("x", [step("fade_out", "A", 3, wait=True), step("play", "B", delay=1)])
    assert done == ["fade_out"]
    now[0] = 3.1; r.tick()
    assert done == ["fade_out"]
    now[0] = 4.2; r.tick()
    assert done == ["fade_out", "play"] and not r.runs


def test_conflict_cancels_older_and_duplicates_ignored():
    r, now, done = make()
    r.start("x", [step("play", "A", delay=5)])
    r.start("x", [step("play", "A", delay=5)])
    r.start("y", [step("stop", "Both", delay=1)])
    assert list(r.runs) == ["y"]
    r.cancel_all()
    now[0] = 9; r.tick()
    assert done == []


def test_templates_use_known_actions():
    from macros.engine import ACTIONS
    assert all(s["action"] in ACTIONS for m in TEMPLATES for s in m["steps"])
