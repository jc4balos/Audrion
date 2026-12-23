import numpy as np

from audio.engine import AudioEngine, SR


def engine_with_tracks():
    e = AudioEngine()
    for d in e.decks:
        d.load(np.full((SR * 5, 2), 0.25, dtype=np.float32), "test")
    return e


def run(e, seconds):
    for _ in range(int(seconds * SR / 480)):
        out = e.render(480)
    return out


def test_both_decks_mix():
    e = engine_with_tracks()
    for d in e.decks:
        e.post(d.play)
    assert run(e, 0.1).max() > 0.2


def test_pause_keeps_position_and_stop_resets():
    e = engine_with_tracks()
    a = e.decks[0]
    e.post(a.play); run(e, 0.5)
    e.post(a.pause); run(e, 0.1)
    assert a.state == "paused" and a.pos > 0
    e.post(a.stop); run(e, 0.1)
    assert a.state == "stopped" and a.pos == 0


def test_fade_out_and_stop():
    for curve in ("linear", "power"):
        e = engine_with_tracks()
        a = e.decks[0]
        e.post(a.play); run(e, 0.1)
        e.post(a.fade_out, 1.0, curve, "stop"); run(e, 0.5)
        assert a.state == "playing" and 0 < a.gain < 1
        run(e, 0.6)
        assert a.state == "stopped"


def test_emergency_mute_silences_but_keeps_playing():
    e = engine_with_tracks()
    e.post(e.decks[0].play); run(e, 0.1)
    e.emergency = True
    assert np.all(run(e, 0.1) == 0)
    assert e.decks[0].state == "playing"
