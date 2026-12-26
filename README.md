# Audrion

Sound sampler and live event audio console for Windows, made for programs and ceremonies.

**Version 1.0.0** · Developed by Jc Abalos

## Features

- **Two decks and a mixer:** waveforms, cue points, loops, fades, EQ, speed and an automatic crossfade
- **Sampler pads:** drag in a sound, trim its start and loop, and arrange pads to suit your program
- **Action buttons:** run several steps with one click, such as an entrance or awarding sequence
- **Music library:** search, preview, playlists, queue and event cues
- **Monitoring:** hear a deck, a track preview or the mic on a separate output
- **Mic and master effects:** add your own VST3 plugins
- **MIDI controllers:** right-click a control to use MIDI Learn
- **Profiles:** save your setup for different events
- **Safety controls:** Stop all and Emergency mute

Supported audio: MP3, WAV, FLAC and OGG.

## Install

Python is not needed to run the released app.

1. Download `Audrion-Setup.exe` from the release assets.
2. Run it, then open Audrion from the Start menu or desktop shortcut.

Windows may show a SmartScreen warning for a new, unsigned app. Continue only if you downloaded it from this repository's release page.

## Quick start

1. Close the About window.
2. Choose your output device and press **Connect audio**.
3. Press **Import files** or **Import folder** to fill the library.
4. Drag a track onto a deck, a pad or an action button.
5. Press **Play**, or click the pad or button.

Keep your audio in the `music` and `sounds` folders inside the app folder so that saved paths keep working.

## Controls

| Control        | What it does                                       |
| -------------- | -------------------------------------------------- |
| Stop           | Ends playback and returns to the start             |
| Pause          | Keeps the current position                         |
| Fade out       | Keeps playing silently; Play brings the level back |
| Stop all       | Stops both decks and all samples                   |
| Emergency mute | Silences the main output while tracks keep running |
| F11            | Full screen                                        |

- Right-click a pad to set it up.
- Turn **Arrange** on to drag one pad onto another and swap them.
- In **Audio settings**, press **Apply routing** after a change. Master volume and Emergency mute do not affect the monitor.

## Your data

Settings, profiles and the log are saved in the app folder. Back up that folder before upgrading or uninstalling. Profiles do not include audio files.

## Known limitations

- There is no limiter, so loud mixes can clip.
- Tracks are loaded fully into memory.
- Seeking during playback may cause a tick.
- Changes made in a VST3 plugin's settings window apply when you close it.

**Before an event,** test with your real sound card and speakers, and rehearse for at least as long as the event.

## Run from source

Requires 64-bit Python 3.12 on Windows.

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Run the tests with `python -m pytest`. To build the app and installer, see [BUILD.md](BUILD.md).

## Contributing

Bug reports and pull requests are welcome. For a bug, include the steps to reproduce it and the relevant lines from `console.log`.

## Third-party software

Audrion uses Python, PySide6 (Qt), pedalboard and other open-source libraries, each under its own license.

## License

Audrion is licensed under the [GNU General Public License v3.0](LICENSE).
