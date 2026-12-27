# OBS Stream Timings

OBS Studio script that marks stream timings with a hotkey and renames the recording plus the timings file after the stream.

## What it does

- While streaming or recording, press a hotkey to write a timestamp line into a temporary `.txt` file.
- Each line has the form `HH:MM:SS [Category]`, where the category is the current Twitch game.
- On recording stop, the script fetches the Twitch game and stream title, then renames both the timings `.txt` and the video file to `Category - Stream title (YYYY-MM-DD)`.

## Requirements

- OBS Studio 28 or newer.
- Python scripting support enabled in OBS (OBS ships with Python 3.10 on Windows).
- A Twitch channel name (optional, used to fetch game/title).

The script uses the public `decapi.me` Twitch wrapper. No API keys are needed.

## Install

1. Download `timings.py` from this repository.
2. In OBS, go to Tools -> Scripts.
3. Click the `+` button and select `timings.py`.
4. Set the "Folder for video and timings" path (must be the same folder OBS writes recordings to).
5. Enter your Twitch login (latin letters) if you want game/title lookup.
6. Set the back offset in seconds (default 30).
7. Assign a hotkey to "Save timing" in OBS Settings -> Hotkeys.

## Notes

- The hotkey works while streaming or recording.
- If the Twitch lookup fails, timings are still written with the `Stream` category.
- File names are capped at 180 characters; duplicates get `(2)`, `(3)`, etc.

## License

MIT
