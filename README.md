# Jewar Airport: 44-second talking-head explainer edit

A 1920×1080 sample edit of the opening hook of *Why Jewar Airport Is Struggling to Attract Passengers*,
made for a video editing test. The brief: turn one long talking-head take into a short, fast explainer that
matches the pacing, storytelling and look of the GrowthX YouTube channel, with clean transitions,
engaging visuals and sound design. Everything you see is composited frame by frame in Python: the
talking head, the search UI, map, counters, banknotes, charts and end card. Nothing came from a template
or a paid tool.

![Stills from the final cut](docs/media/stills.jpg)

| | |
|---|---|
| **Final cut** | [`deliverables/Jewar_Airport_GrowthX_Sample_SD.mp4`](deliverables/) (1920×1080, 25 fps, 44.3 s, H.264 at 10 Mbps, −14.2 LUFS, −1.5 dBTP, Git LFS) |
| **Edit** | 26 cuts in 44 s. Pauses and fluffed takes are removed, and each take is level-matched. The talking head never jump-cuts inside a shot |
| **Talking head** | Bright, clean grade. Keyframed push-ins and pull-outs, punch-ins on the key words, and an inset card that grows to full frame and back |
| **Graphics** | A flight search over a blurred plane on its take-off roll (the camera tracks the plane). A route map from real coordinates, a rewinding clock, number counters, capacity bars, an operator card with a warning stamp |
| **Money** | Generic banknotes drawn in code (not copies of real currency). They burst on the cab fare and rain over ₹11,200 crore, with flip, shading, motion blur and depth blur |
| **End card** | "Why is Jewar struggling?" slams in, then three folders built only from the hook's own questions |
| **Sound** | A dark, investigative music bed whose drops land on the story turns. 51 different sound effects, each used once (the mixer asserts it). A synthesized distant jet, and whooshes peak-aligned on their cuts |

## The edit in one glance

| Time | What happens |
|---|---|
| 0.0–4.8 | Booking a flight from Noida: laptop B-roll, a search card over a blurred runway, results with the new Noida airport on top |
| 4.8–8.5 | "Sounds perfect": a photo card, then a route drawn on the map to the Jewar pin |
| 8.5–11.5 | The catch: Delhi traffic, the cab fare scrambling as notes fly, a clock rewinding to "leave home earlier" |
| 11.5–16.2 | Back to her: flying from Delhi on a satellite map, then a punch-in from "small decision" to "big problem" |
| 16.2–23.0 | The foundation stone, ₹11,200 crore counting up under falling notes, the inauguration, a calendar |
| 23.0–35.1 | Boarding, 77,000 passengers in July against a 1.2 crore capacity, the operator's outlook stamped |
| 35.1–41.4 | "Slower than expected", the crowded old airport, an empty new terminal, "a brand-new one waiting for them?" |
| 41.4–44.3 | End card |

## Project layout

```
growthx-jewar/
├── tools/
│   ├── transcribe.py   # word timestamps for the raw take (faster-whisper)
│   ├── edl.py          # picks the takes, drops pauses -> work/edl.json + work/vo_cut.wav
│   ├── grade.py        # the talking-head grade
│   ├── compose.py      # every shot, graphic and animation -> work/video.mp4 (silent)
│   └── mix.py          # voice clean-up, music, SFX and synth cue sheet, loudness, mux
├── assets/brand/       # SD watermark
├── assets/commons/     # openly licensed photos (credits in notes/CREDITS.md)
├── work/plane_track2.json   # tracked plane position for the runway background
├── deliverables/       # final cut [Git LFS]
├── docs/media/         # stills
└── notes/CREDITS.md    # every source and licence
```

## Rebuilding it

Not everything needed to rebuild is in this repo. The recruiter's raw footage goes in `raw/jewar_raw.mp4`.
The stock clips and music are free, but their licences don't allow re-sharing the files, so download them by
the IDs in [`notes/CREDITS.md`](notes/CREDITS.md) into `assets/stock/` and `assets/music/`. The sound
effects come from a local Mixkit library at `~/SFX-Library/mixkit`.

```
python tools/transcribe.py      # after extracting work/audio16k.wav from the raw file
python tools/edl.py
python tools/compose.py         # long on a low-RAM PC; --stills 3.5,14.8 renders review frames only
python tools/mix.py             # -> renders/Jewar_Airport_GrowthX_Sample_SD_v2.mp4
```

Needs Python 3 with numpy, opencv-python, Pillow and faster-whisper, plus ffmpeg on the PATH.

## Credits and rights

The script and talking-head footage belong to the company that set the test. They appear here only inside
the finished sample. Photos, stock video, music and sound effects are credited with their licences in
[`notes/CREDITS.md`](notes/CREDITS.md). Fonts: Inter and JetBrains Mono (SIL OFL).

Built with [Claude Code](https://claude.com/claude-code): the edit decision list, compositor, graphics,
sound design and mix were done by Claude Code, directed and reviewed by the author.
