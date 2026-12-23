# DJ Sound Console: Phases 1-7

The layout follows the window size. Large screens show everything; smaller ones use two tabs. F11: full screen.

Sampler: right-click a pad to set it up, or drop a file on it. Pads save to sampler.json.
Stop all stops decks and samples. Keep sounds in a `sounds` folder here so the paths stay portable.

## Run (Windows, Python 3.12)
    py -3.12 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python main.py

Test: `python -m pytest`

## Build the .exe (preliminary)
    pip install pyinstaller
    pyinstaller --noconfirm --windowed --name DJSoundConsole --collect-all soundfile --collect-all sounddevice --collect-all pedalboard --hidden-import mido.backends.rtmidi main.py

## Behaviour
- Stop: ends playback, returns to the start. Pause: keeps the position.
- Fade out: keeps playing silently; Play brings the level back.
- Mute / Emergency mute: silences output, tracks keep running.
- Stop all: stops both decks.

## Not yet tested or built
- Listen-test on the real sound card, including unplugging it, before an event.
- Seeking during playback may tick. Peaks are clipped; there is no limiter yet.
- Tracks are decoded fully into memory.
- Pad icons, categories and group triggering.
- Macro toggle/hold/repeat modes, conditions, button pages and icons, microphone monitoring.
- Cancelling a macro stops later steps; a fade already started finishes.
- MIDI: relative encoders, pad colours and toggle/momentary settings (only hold pads react to release).
- Right-click a control for MIDI Learn.
- Separate output routing, playback history, independent pitch/tempo and a jog wheel.
- Mic effects: VST3 only. The chain is not saved between runs. pedalboard is GPL-3.0.
- Profiles do not contain audio files. Long-session stress testing is still to do.
- Track preview, automatic cue or queue progression, library rescan.
- macros, MIDI, waveforms, EQ, automatic crossfade and profiles are later phases.
