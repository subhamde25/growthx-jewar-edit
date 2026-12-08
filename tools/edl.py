"""Talking-head EDL for the 40 s hook: picks takes, drops pauses, writes work/edl.json + work/vo_cut.wav.

Source times are seconds in raw/jewar_raw.mp4. Output times are after SPEED is applied.
"""
import json, subprocess

RAW = "raw/jewar_raw.mp4"
SPEED = 1.07      # brisk GrowthX pacing; brings ~43 s of speech close to 40 s
PAD = 0.06        # keep soft word onsets/tails the -38 dB gate misses
GAP = 0.10        # breath left between phrases (source seconds)

# (take, line, speech intervals in source seconds) - from work/silences.txt + work/words_hook.json
TAKES = [
    ("T1", "Say you're booking a flight to Bengaluru from Noida.", [(0.32, 3.30)]),
    ("T2", "A flight from the brand-new Jewar airport shows up, and it sounds perfect.", [(10.72, 13.23), (13.63, 14.72)]),
    ("T3", "Then you check how far the airport is, what a cab will cost, and how early you'll have to leave home.", [(15.12, 16.94), (17.37, 20.32)]),
    ("T4", "Suddenly, flying from Delhi doesn't sound so bad.", [(20.96, 23.46)]),
    ("T5", "That small decision is becoming a big problem for a brand-new 11,200 crore project.", [(34.00, 36.39), (36.60, 40.56)]),
    ("T6", "Noida International Airport finally opened on 15th June 2026, but in July, its first full month, around 77,000 passengers used it.", [(44.95, 54.16)]),  # one piece: a cut at the 49.03 pause clipped "2026"
    ("T7", "The airport was built to handle 1.2 crore passengers a year, and its operator was already warning that growth would be slower than expected.", [(66.33, 70.28), (70.94, 71.35), (73.48, 77.22)]),
    ("T8", "So why are people still choosing the old airport when a brand-new one is waiting for them?", [(94.01, 98.53)]),  # third take: one clean read, eyes to camera (81-86 take looks down at the tablet)
]


def build():
    pieces, t = [], 0.0
    for take, line, ivs in TAKES:
        for i, (a, b) in enumerate(ivs):
            a, b = a - PAD, b + PAD
            last = i == len(ivs) - 1
            b += GAP if last else 0.0   # breath only at the end of each line
            d = (b - a) / SPEED
            pieces.append({"take": take, "src_in": round(a, 3), "src_out": round(b, 3),
                           "out_in": round(t, 3), "out_out": round(t + d, 3),
                           "line": line if i == 0 else ""})
            t += d
    return pieces, t


if __name__ == "__main__":
    pieces, total = build()
    json.dump({"speed": SPEED, "duration": round(total, 3), "pieces": pieces}, open("work/edl.json", "w"), indent=1)
    # audio: trim each piece from the raw 48 kHz track, 8 ms fades against clicks, concat, then speed up
    chains, labels = [], []
    for i, p in enumerate(pieces):
        dur = p["src_out"] - p["src_in"]
        chains.append(f"[0:a]atrim={p['src_in']}:{p['src_out']},asetpts=PTS-STARTPTS,"
                      f"afade=t=in:d=0.008,afade=t=out:st={dur - 0.008:.3f}:d=0.008[a{i}]")
        labels.append(f"[a{i}]")
    fc = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(pieces)}:v=0:a=1,atempo={SPEED}[out]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", RAW, "-filter_complex", fc, "-map", "[out]",
                    "-ac", "2", "-ar", "48000", "work/vo_cut.wav"], check=True)
    assert abs(total - float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "work/vo_cut.wav"]))) < 0.1
    print(f"{len(pieces)} pieces, {total:.2f} s")
