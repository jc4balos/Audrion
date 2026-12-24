# Audrion

The layout follows the window size. Large screens show everything; smaller ones use two tabs. F11: full screen.

Sampler: right-click a pad to set it up, or drop a file on it. Pads save to sampler.json.
Stop all stops decks and samples. Keep sounds in a `sounds` folder here so the paths stay portable.

Audio settings (top): main output Stereo / Left only / Right only (mono fold-down), a mono monitor on any channel of any output device, deck cue, mic monitoring and a test beep. Press Apply after changing routing. Saves to routing.json. Emergency mute and master volume do not affect the monitor.

## Run (Windows, Python 3.12)
    py -3.12 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python main.py

Test: `python -m pytest`

## Build the .exe
See BUILD.md.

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
- Effects: VST3 only, separate mic and master chains, saved to plugins.json. A settings window runs on its own, so changes apply when you close it. pedalboard is GPL-3.0.
- Profiles do not contain audio files. Long-session stress testing is still to do.
- Track preview, automatic cue or queue progression, library rescan.
- macros, MIDI, waveforms, EQ, automatic crossfade and profiles are later phases.

## Start and loop
Right-click a pad > Edit start and loop (opens by itself after loading a sound). Macro load-and-play steps have the same button. Library: click a track to hear it on the monitor.

## Drag and drop
The library is a side panel. Drag a track onto a deck (loads it), a pad (assigns it and opens the waveform), or an action button (adds a play step). Drop beside the action buttons to make a new one.

## Drag and drop
Drag Library tracks onto decks, pads or action buttons; hold over a tab to open it. Pads: turn Arrange pads ON and drag one pad onto another to swap (macros and MIDI stay with the position).
