from types import SimpleNamespace as M

from midi.mapping import pressed, read


def test_keys_ignore_port_number_and_detect_release():
    on = read("APC mini 0", M(type="note_on", channel=0, note=5, velocity=90))
    off = read("APC mini 1", M(type="note_off", channel=0, note=5, velocity=0))
    assert on[0] == off[0]
    assert pressed(*on) and not pressed(*off)
    assert read("x", M(type="clock")) is None
