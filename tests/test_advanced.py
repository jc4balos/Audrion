import numpy as np

from audio.engine import AudioEngine, SR


def loaded():
    e = AudioEngine()
    e.decks[0].load(np.full((SR * 4, 2), 0.25, dtype=np.float32), "t")
    e.decks[0].play()
    return e


def test_loop_speed_and_hot_cue():
    e = loaded()
    a = e.decks[0]
    a.rate = 1.2
    a.render(1000)
    assert abs(a.pos - 1200) < 1
    a.hot_cue(0)
    a.set_loop_start()
    a.render(9000)
    a.set_loop_end()
    for _ in range(40):
        a.render(1000)
    assert a.loop_start <= a.pos < a.loop_end
    a.hot_cue(0)
    assert abs(a.pos - 1200) < 1


def test_flat_eq_is_transparent():
    e = AudioEngine()
    x = np.random.default_rng(1).uniform(-0.5, 0.5, (512, 2)).astype(np.float32)
    assert np.allclose(e._tone(0, x), x, atol=1e-6)


def test_mic_lowers_then_restores_music():
    e = loaded()
    e.mic_level = 0.5
    for _ in range(30):
        e.render(480)
    low = e.peaks[0]
    e.mic_level = 0.0
    for _ in range(300):
        e.render(480)
    assert e.peaks[0] > low * 2
