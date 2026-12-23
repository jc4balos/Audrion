import numpy as np
import pytest

from audio.chain import Slot
from audio.mic import MicBus
from library import profiles
from library.store import Store


def test_profile_round_trip_and_bad_file_changes_nothing(tmp_path):
    s = Store(tmp_path / "c.db", tmp_path)
    pads = tmp_path / "sampler.json"
    s.put("cues", "Grad", [1])
    saved = profiles.capture(s.db, pads, {})
    s.delete("cues", "Grad")
    profiles.apply(s.db, pads, saved)
    assert s.get("cues", "Grad") == [1]
    with pytest.raises(ValueError):
        profiles.apply(s.db, pads, {"version": 9})
    assert s.names("cues") == ["Grad"]


def test_mic_passes_through_effects():
    mic = MicBus()
    mic.on, mic.volume = True, 1.0
    mic.chain.slots = [Slot('p', 'half', lambda x, sr, reset: x * 0.5)]
    mic.feed(np.ones((256, 1), np.float32))
    assert np.allclose(mic.pull(256), 0.5)
    assert not mic.pull(256).any()
