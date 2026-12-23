# Building for Windows (64-bit)

1. Install Python 3.12 (with the `py` launcher) and, for an installer, Inno Setup 6.
2. Double-click `build.bat`. It needs internet on the first run.
3. Results: `dist\CueForge\CueForge.exe` (copy the whole folder) and
   `dist\installer\CueForge-Setup.exe`.

The target PC does not need Python. FFmpeg is not needed: MP3, WAV, FLAC and OGG are
decoded by soundfile, and no other formats are supported.

Assets: add files to `datas` in `CueForge.spec`.

User data (console.db, sampler.json, profiles, console.log) is stored beside the .exe.
Put audio in `music` and `sounds` there to keep paths portable. Back up before upgrading
or uninstalling.

## Check on a clean PC before an event
- Sound plays on the real output; unplugging and replugging it recovers.
- MP3 import, sound pads, a macro, MIDI Learn, mic and a VST3 effect work.
- A rehearsal of at least the event's length has no dropouts or growing memory use.
