"""Centres the next window this process opens (a plug-in editor). Windows only."""
import os
import sys
import threading
import time
from contextlib import contextmanager


def _windows():
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    found = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        if pid.value == os.getpid() and user.IsWindowVisible(wintypes.HWND(hwnd)):
            found.add(hwnd)
        return True
    user.EnumWindows(each, 0)
    return found


def _centre(hwnd):
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    window, area = wintypes.RECT(), wintypes.RECT()
    user.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(window))
    user.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)    # primary screen work area
    w, h = window.right - window.left, window.bottom - window.top
    if w < 50 or h < 50:
        return False
    x = area.left + max((area.right - area.left - w) // 2, 0)     # never above or left of the screen
    y = area.top + max((area.bottom - area.top - h) // 2, 0)
    # no resize, no z-order change, asynchronous so the two threads cannot deadlock
    user.SetWindowPos(wintypes.HWND(hwnd), None, x, y, 0, 0, 0x0001 | 0x0004 | 0x4000)
    return True


@contextmanager
def centred():
    done = threading.Event()
    if sys.platform == "win32":
        before = _windows()

        def watch():
            end = time.monotonic() + 10
            while not done.is_set() and time.monotonic() < end:
                new = [h for h in _windows() - before if _centre(h)]
                if new:
                    time.sleep(0.3)               # the editor may resize itself after opening
                    for h in new:
                        _centre(h)
                    return
                time.sleep(0.05)
        threading.Thread(target=watch, daemon=True).start()
    try:
        yield
    finally:
        done.set()
