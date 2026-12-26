# Build with: pyinstaller --noconfirm Audrion.spec
from PyInstaller.utils.hooks import collect_all

datas, binaries, hidden = [("assets/icon.ico", "assets"), ("assets/logo.png", "assets")], [], ["mido.backends.rtmidi", "rtmidi"]
for package in ("soundfile", "sounddevice", "soxr", "pedalboard"):
    d, b, h = collect_all(package)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h

a = Analysis(["main.py"], pathex=["."], datas=datas, binaries=binaries, hiddenimports=hidden,
             excludes=["tkinter", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Audrion", console=False,
          icon="assets/icon.ico", upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Audrion", upx=False)
