import numpy as np

from audio.engine import AudioEngine
from audio.routing import MonitorFeed, place_main, place_monitor


def test_right_only_folds_to_mono_and_leaves_left_for_monitor():
    out = np.zeros((4, 2), np.float32)
    main = np.tile([1.0, 0.0], (4, 1)).astype(np.float32)
    place_main(out, main, "right")
    place_monitor(out, np.full(4, 0.25, np.float32), (0,))
    assert np.allclose(out, [0.25, 0.5])


def test_cued_deck_is_heard_on_monitor_only_when_muted():
    engine = AudioEngine()
    engine.decks[0].load(np.full((48000, 2), 0.5, np.float32), "x")
    engine.decks[0].play()
    engine.mutes[0], engine.cue[0] = True, True
    for _ in range(3):
        main = engine.render(1024)
    assert np.abs(main).max() == 0 and engine.monitor_mix.max() > 0.1


def test_mic_on_monitor_stays_out_of_main():
    engine = AudioEngine()
    engine.mic.monitor = True
    engine.mic.feed(np.full((256, 1), 0.5, np.float32))
    assert np.abs(engine.render(256)).max() == 0 and engine.monitor_mix.max() > 0


def test_monitor_feed_delay_is_capped():
    feed = MonitorFeed(100)
    feed.push(np.ones(500, np.float32))
    feed.push(np.zeros(10, np.float32))
    assert len(feed._buffer) == 100


def test_preview_plays_on_monitor_only():
    engine = AudioEngine()
    engine.preview(np.full((2000, 2), 0.5, np.float32))
    assert np.abs(engine.render(1024)).max() == 0 and engine.monitor_mix.max() > 0.1
