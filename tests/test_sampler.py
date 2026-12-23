import numpy as np

from audio.sampler import Sampler

clip = np.full((4800, 2), 0.5, dtype=np.float32)


def test_pads_play_together_and_stop_all():
    s = Sampler()
    s.trigger(0, clip, "one_shot", "stop")
    s.trigger(1, clip, "loop", "stop")
    assert s.render(480).max() > 0.5
    s.stop_all()
    s.render(480)
    assert not s.voices


def test_one_shot_ends_and_loop_toggles():
    s = Sampler()
    s.trigger(0, clip, "one_shot", "stop")
    s.trigger(1, clip, "loop", "stop")
    for _ in range(20):
        s.render(480)
    assert [v.pad for v in s.voices] == [1]
    s.trigger(1, clip, "loop", "stop")
    s.render(480)
    assert not s.voices


def test_overlap_settings():
    for overlap, expected in (("overlap", 2), ("stop", 1), ("single", 1)):
        s = Sampler()
        for _ in range(2):
            s.trigger(0, clip, "one_shot", overlap)
            s.render(480)
        assert len(s.voices) == expected
