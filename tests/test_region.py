import numpy as np

from audio.engine import AudioEngine
from audio.region import cut


def test_cut_deck_region_and_looping_preview():
    data = np.full((96000, 2), 0.5, np.float32)
    assert cut(data) is data and len(cut(data, 0.5, 1.0)) == 24000
    engine = AudioEngine()
    deck = engine.decks[0]
    deck.load(data, "x")
    deck.set_region(0.5, 1.0, True)
    assert (deck.pos, deck.loop_end, deck.looping) == (24000, 48000, True)
    engine.preview(data[:100], True)
    engine.render(1024)
    assert engine._preview is not None and engine.monitor_mix.min() > 0
