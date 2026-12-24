from ui.responsive import modes


def test_layout_by_screen_size():
    assert modes(1920, 1040) == (False, "row")
    assert modes(2560, 1380) == (True, "row")
    assert modes(1366, 700) == (False, "row")
    assert modes(1024, 700) == (False, "row")
    assert modes(700, 900) == (False, "row")
