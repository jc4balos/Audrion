import numpy as np

from audio.chain import Chain, Slot

ONES = np.ones((8, 2), np.float32)


def test_order_and_bypass():
    chain = Chain()
    add, double = Slot("a", "add", lambda x, sr, reset: x + 1), Slot("d", "double", lambda x, sr, reset: x * 2)
    chain.slots = [add, double]
    assert np.all(chain.process(ONES, 48000) == 4)
    chain.reorder([double.id, add.id])
    assert np.all(chain.process(ONES, 48000) == 3)
    add.bypass = True
    assert np.all(chain.process(ONES, 48000) == 2)


def test_latency_is_padded_and_failures_are_bypassed():
    chain = Chain()
    chain.slots = [Slot("l", "late", lambda x, sr, reset: x[:, :5])]
    assert chain.process(ONES, 48000).sum() == 10
    chain.slots = [Slot("b", "bad", lambda x, sr, reset: 1 / 0)]
    assert np.all(chain.process(ONES, 48000) == 1) and chain.slots[0].bypass


def test_saved_chain_keeps_missing_plugins():
    def missing(path, name):
        raise OSError("gone")
    chain = Chain()
    rows = [{"path": "x.vst3", "name": "X", "bypass": False, "state": "YWI="}]
    chain.restore(rows, missing)
    assert chain.data() == rows
