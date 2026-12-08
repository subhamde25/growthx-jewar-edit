"""Sound design + mix for the Jewar hook, then mux with work/video.mp4.

python tools/mix.py   -> work/mix.wav (-14 LUFS, TP -1.5) and renders/Jewar_Airport_GrowthX_Sample_SD_v2.mp4
Every SFX file is used once (asserted): the owner asked for no repeated, samey SFX.
Event times are output seconds matching tools/compose.py shot/animation times.
"""
import json, os, re, subprocess
import cv2
import numpy as np

SR = 48000
END = 44.30
LIB = os.path.expanduser("~/SFX-Library/mixkit")
OUT = "renders/Jewar_Airport_GrowthX_Sample_SD_v2.mp4"

# v2: real foley over UI blips; short whooshes peak-aligned on their cut (offset "pk")
# (time, library file, gain dB after peak-normalising to -1 dBFS, max length s, fade-out s, offset s or "pk"[, ffmpeg filter])
SFX = [
    (0.00, "keyboard/slow_typing_on_a_keyboard_2532", -18, 1.15, 0.15, 1.0),   # laptop b-roll
    (1.12, "wind/quick_air_woosh_2605", -18, 0.5, 0.15, "pk"),                  # search card over the runway
    (1.18, "keyboard/laptop_keyboard_typing_sequence_2537", -12, 1.25, 0.15, 0.3),
    (2.62, "click/clear_mouse_clicks_2997", -10, 0.22, 0.05, 0),                # search pressed
    (2.98, "paper/paper_quick_movement_2380", -15, 0.5, 0.1, 0),                # results slide in
    (3.78, "click/interface_device_click_2577", -17, 0.3, 0.1, 0),              # "brand-new" row picked
    (4.84, "camera/camera_lens_shutter_1433", -15, 0.5, 0.2, 0),                # photo card
    (5.74, "notification/light_button_2580", -19, 0.5, 0.2, 0),                 # SOUNDS PERFECT
    (6.72, "wind/deep_air_woosh_2604", -16, 0.6, 0.2, "pk"),                    # into the map
    (7.00, "office/pen_marker_line_2998", -12, 0.95, 0.2, 0),                   # route draws
    (7.90, "hit/weak_hit_impact_2148", -18, 0.5, 0.2, 0),                       # Jewar pin lands
    (8.46, "city/road_traffic_sound_2463", -14, 1.25, 0.2, 5.0),                # Delhi traffic
    (8.84, "paper/fast_browsing_book_paging_1102", -12, 0.6, 0.15, 0.3),        # notes flicked off the stack
    (8.90, "coin/coins_handling_1939", -18, 0.5, 0.15, 0),
    (9.66, "countdown/tick_tock_clock_timer_1045", -19, 1.84, 0.25, 0),         # clock
    (9.75, "rewind/reel_to_reel_rewind_1095", -17, 1.15, 0.3, 0),               # hands rewind 9:00 -> 5:30
    (10.78, "hit/short_bass_hit_2299", -15, 0.6, 0.25, 0),                      # LEAVE HOME EARLIER
    (11.50, "wind/short_wind_swoosh_1461", -14, 0.5, 0.1, "pk"),                # zoom cut to her
    (12.40, "wind/cinematic_wind_swell_1170", -20, 1.6, 0.6, 0),                # satellite: high air
    (13.30, "click/cool_interface_click_tone_2568", -19, 0.4, 0.15, 0, "lowpass=f=6000"),   # NOT SO BAD
    (14.24, "hit/air_in_a_hit_2161", -18, 0.6, 0.2, 0),                         # SMALL DECISION
    (15.58, "cinematic/deep_cinematic_subtle_drum_impact_549", -10, 1.6, 0.7, 0),  # punch-in on BIG PROBLEM
    (16.20, "camera/vintage_camera_shutter_1438", -15, 0.6, 0.2, 0),            # foundation photo
    (16.45, "cinematic/cinematic_fast_raiser_792", -15, 0.95, 0.05, 0),         # riser into the cost
    (17.42, "paper/browsing_book_by_pages_1099", -14, 1.5, 0.3, 0.5),           # notes counted while the number runs
    (17.45, "wind/wind_blowing_papers_2652", -21, 2.9, 0.9, 0),                 # notes raining
    (18.94, "coin/money_bag_drop_1989", -9, 0.9, 0.3, 0),                       # CRORE lands
    (18.94, "cinematic/drum_deep_impact_563", -14, 1.4, 0.7, 0),
    (20.40, "applause/conference_audience_clapping_strongly_476", -22, 2.5, 0.9, 1.0),   # inauguration
    (21.84, "click/modern_click_box_check_1120", -16, 0.4, 0.1, 0),             # FINALLY OPEN
    (23.00, "paper/big_paper_page_turn_1105", -11, 0.6, 0.1, 0),                # calendar page
    (26.64, "wind/swoosh_wind_passing_1167", -18, 0.5, 0.15, "pk"),             # her card slides in
    (27.50, "click/gear_metallic_lock_sound_2858", -12, 0.7, 0.3, 0),           # 77,000 locks
    (29.10, "transition/air_zoom_vacuum_2608", -16, 0.5, 0.15, "pk"),           # card grows to full frame
    (30.42, "wind/fast_air_zoom_2625", -17, 0.45, 0.15, "pk"),                  # and back into the card
    (30.44, "hit/knocking_sub_bass_2300", -14, 0.7, 0.4, 0),                    # 1.2 CRORE
    (31.95, "transition/mechanical_brush_transition_3146", -18, 0.6, 0.2, 0),   # capacity bar grows
    (32.46, "transition/bass_rumble_hum_2297", -16, 0.9, 0.4, 0),               # tiny red July bar
    (33.06, "paper/paper_slide_1530", -11, 0.8, 0.2, 0),                        # operator card
    (34.46, "hit/body_punch_quick_hit_2153", -11, 0.4, 0.15, 0, "lowpass=f=2200"),   # WARNING stamp thump
    (34.47, "paper/paper_quick_slice_2384", -17, 0.3, 0.1, 0),
    (36.98, "transition/transition_windy_swoosh_1474", -15, 0.5, 0.1, "pk"),    # into the old airport
    (37.04, "crowd/busy_crowd_at_airport_terminal_estation_1573", -22, 2.16, 0.08, 10.0),
    (40.00, "wind/quick_hit_swoosh_1472", -16, 0.4, 0.1, "pk"),                 # back to her
    (40.58, "cinematic/cinematic_mystery_trailer_drum_hit_546", -15, 0.8, 0.4, 0),   # punch-in on "waiting"
    (41.36, "transition/movie_trailer_whoosh_hit_2919", -10, 1.3, 0.6, "pk"),   # end card slams in
    (41.36, "impact/blockbuster_suspense_movie_impact_2915", -13, 1.8, 0.9, 0),
    (41.96, "whoosh/arrow_whoosh_1491", -18, 0.4, 0.1, "pk"),                   # folder 1
    (42.36, "wind/throw_hard_wind_woosh_1488", -19, 0.4, 0.1, "pk"),            # folder 2
    (42.76, "whoosh/air_woosh_1489", -19, 0.4, 0.1, "pk"),                      # folder 3
    (43.78, "impact/cinematic_impact_echo_780", -13, 0.52, 0.45, 0),            # last downbeat
]
SFX_V1 = [  # pass-3 list, kept for reference only
    (0.00, "keyboard/slow_typing_on_a_keyboard_2532", -16, 1.15, 0.15, 1.0),   # laptop b-roll
    (1.12, "interface/software_interface_start_2574", -15, 0.8, 0.3, 0),       # search UI appears
    (1.18, "keyboard/laptop_keyboard_typing_sequence_2537", -11, 1.25, 0.15, 0.3),
    (2.62, "click/tech_click_1140", -6, 0.4, 0.05, 0),                          # search pressed
    (2.98, "click/slide_click_1130", -11, 0.4, 0.05, 0),                        # results slide in
    (3.78, "interface/interface_option_select_2573", -14, 0.35, 0.12, 0),          # "brand-new" row picked
    (4.84, "whoosh/explainer_video_pops_whoosh_light_pop_3005", -8, 0.2, 0.03, 0),
    (5.74, "notification/confirmation_tone_2867", -15, 0.8, 0.3, 0, "highpass=f=2500"),            # SOUNDS PERFECT
    (6.72, "high-tech/user_interface_zoom_out_2620", -14, 1.0, 0.3, 0),         # map
    (7.00, "office/pen_marker_line_2998", -9, 1.0, 0.2, 0),                     # route draws
    (7.90, "click/gear_fast_lock_tap_2857", -11, 0.6, 0.2, 0),                  # Jewar pin
    (8.46, "city/road_traffic_sound_2463", -13, 1.25, 0.2, 5.0),                # cab / traffic
    (9.66, "countdown/tick_tock_clock_timer_1045", -17, 1.84, 0.25, 0),         # clock rewinds
    (11.30, "transition/short_transition_sweep_175", -11, 0.6, 0.1, 0),         # into talking head
    (12.40, "high-tech/sci_fi_sweep_2522", -15, 0.7, 0.25, 0),                  # Delhi satellite
    (13.30, "notification/success_software_tone_2865", -18, 0.8, 0.3, 0, "highpass=f=2500"),       # NOT SO BAD
    (14.24, "drum/drum_hit_with_eco_544", -17, 0.8, 0.4, 0),                    # SMALL DECISION
    (15.62, "cinematic/deep_cinematic_subtle_drum_impact_549", -11, 1.6, 0.7, 0),  # BIG PROBLEM
    (16.20, "camera/camera_lens_shutter_1433", -13, 0.6, 0.2, 0),               # foundation photo
    (16.40, "cinematic/cinematic_fast_raiser_792", -14, 1.05, 0.05, 0),          # riser into the cost
    (18.94, "hit/futuristic_bass_hit_2303", -12, 1.4, 0.7, 0),                   # CRORE lands
    (20.40, "bell/airport_announcement_ding_1569", -13, 0.9, 0.4, 0),           # opened
    (21.84, "click/modern_click_box_check_1120", -13, 0.5, 0.1, 0),             # FINALLY OPEN chip
    (23.00, "paper/page_turn_single_1104", -8, 0.5, 0.05, 0),                   # calendar
    (26.62, "click/modern_technology_select_3124", -13, 0.5, 0.1, 0),           # passenger card
    (27.50, "click/gear_metallic_lock_sound_2858", -8, 0.9, 0.3, 0),            # 77,000 locks
    (28.80, "whoosh/fast_whoosh_transition_1490", -13, 0.6, 0.15, 0),           # back to her
    (30.44, "hit/air_in_a_hit_2161", -15, 0.8, 0.2, 0),                         # 1.2 CRORE
    (31.95, "transition/technology_transition_slide_3120", -13, 0.8, 0.3, 0),   # capacity bar grows
    (32.46, "click/negative_tone_interface_tap_2569", -9, 0.9, 0.3, 0),         # tiny red July bar
    (33.06, "paper/paper_slide_1530", -9, 0.9, 0.2, 0),                         # operator card
    (34.46, "drum/tribal_dry_drum_558", -10, 0.5, 0.1, 0),                       # WARNING stamp
    (36.84, "transition/fast_transitions_swoosh_3115", -12, 0.57, 0.1, 0),      # into the old airport
    (37.04, "crowd/busy_crowd_at_airport_terminal_estation_1573", -22, 2.16, 0.08, 10.0),
    (41.52, "hit/knocking_sub_bass_2300", -8, 0.8, 0.6, 0),                     # cut to black                     # final question
]
NATIVE = [  # (time, clip, offset, length, gain dB) - each clip's own sound, at the same in-point as the picture
    (24.42, "assets/stock/px_3695994.mp4", 2.0, 2.20, -12),
    (39.20, "assets/stock/px_4919561.mp4", 3.0, 0.80, -18),
]
# Mixkit 404 "Greed" (dark, 99 bpm, investigative). Delayed 0.24 s so its sections land on the story:
# beat drops on "how EARLY" (9.87), breakdown on "built to handle" (29.08), beat back on "the old airport" (38.34),
# end card on a downbeat (41.36), last downbeat 43.78.
MUSIC = ("assets/music/mk_404.mp3", 0.24, 43.78)    # file, start in the edit, stop


def decode(path, off=0.0, dur=None, af=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{off:.3f}", "-i", path]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    if af:
        cmd += ["-af", af]
    cmd += ["-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


def write(path, a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-",
                    "-c:a", "pcm_s24le", path], input=a.astype(np.float32).tobytes(), check=True)


def lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    return json.loads(re.findall(r"\{[^{}]+\}", r.stderr)[-1])


def fades(a, fin, fout):
    n = len(a)
    if fin:
        k = min(n, int(fin * SR)); a[:k] *= np.linspace(0, 1, k)[:, None]
    if fout:
        k = min(n, int(fout * SR)); a[n - k:] *= np.linspace(1, 0, k)[:, None]
    return a


def place(bus, a, t, gain_db=0.0):
    i = int(round(t * SR)); a = a[: max(0, len(bus) - i)]
    bus[i:i + len(a)] += a * 10 ** (gain_db / 20)


def blip(freq, dur=0.022, kind="sine"):
    n = int(dur * SR); x = np.arange(n) / SR
    if kind == "noise":                                   # dry filtered click
        s = np.convolve(np.random.default_rng(int(freq)).normal(0, 1, n), np.ones(6) / 6, "same")
    elif kind == "tri":                                   # softer, woodier tick
        s = 2 / np.pi * np.arcsin(np.sin(2 * np.pi * freq * x))
    else:
        s = np.sin(2 * np.pi * freq * x)
    s = s * np.exp(-x / (dur / 4))
    return np.repeat(s[:, None], 2, 1).astype(np.float32)


def power_down(dur=0.75):
    """Pitch falling 520 -> 45 Hz with a little grit: a tape-stop style 'slowing down' cue."""
    n = int(dur * SR); x = np.arange(n) / SR
    f = 520 * (45 / 520) ** (x / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.tanh(2.2 * (np.sin(ph) + 0.35 * np.sin(2 * ph))) * np.exp(-x / (dur * 0.55))
    s[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    return np.repeat((s / np.abs(s).max())[:, None], 2, 1).astype(np.float32)


def jet(dur):
    """Distant jet on its take-off roll: band-limited roar that swells, plus a faint rising turbine whine."""
    n = int(dur * SR); x = np.arange(n) / SR; rng = np.random.default_rng(3)
    r = np.zeros((n, 2), np.float32)
    for ch in range(2):
        w = rng.normal(0, 1, n)
        r[:, ch] = cv2.GaussianBlur(w.reshape(1, -1), (0, 0), sigmaX=24).ravel() - cv2.GaussianBlur(
            w.reshape(1, -1), (0, 0), sigmaX=120).ravel()          # band-pass, roughly 250-1200 Hz
    whine = 0.05 * np.sin(2 * np.pi * np.cumsum(2400 + 500 * x / dur) / SR)
    r += whine[:, None]
    env = np.clip(x / 0.6, 0, 1) * (0.55 + 0.45 * x / dur) * np.clip((dur - x) / 0.5, 0, 1)
    r *= env[:, None]
    return (r / np.abs(r).max()).astype(np.float32)


def ticks(bus, t0, t1, steps, freq, gain_db, rng=None, kind="sine"):
    """Counter ticks: one blip each time the eased (expo-out) counter crosses a step, so they slow down."""
    last = -1
    for k in range(int((t1 - t0) * 200)):
        u = k / ((t1 - t0) * 200)
        v = int((1 - 2 ** (-10 * u)) * steps)
        if v != last:
            f = freq if rng is None else rng.uniform(freq * 0.7, freq * 1.4)
            place(bus, blip(f, kind=kind), t0 + k / 200, gain_db); last = v


def main():
    files = [e[1] for e in SFX]
    assert len(files) == len(set(files)), "an SFX file is used twice"
    n = int(END * SR)

    # VO: high-pass, gentle de-ess and compression, measured to -16 LUFS
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "work/vo_cut.wav", "-af",
                    "highpass=f=80,deesser=i=0.35,acompressor=threshold=-22dB:ratio=3:attack=6:release=120:makeup=3",
                    "-ar", str(SR), "-ac", "2", "work/vo_proc.wav"], check=True)
    vo = decode("work/vo_proc.wav")
    # takes were recorded at different levels (the last one ~5 dB quieter): match each take's speech level
    pieces = json.load(open("work/edl.json"))["pieces"]
    mono, blk = vo.mean(1), SR // 30
    def speech_db(ranges):
        fr = np.concatenate([mono[int(a * SR):int(b * SR)] for a, b in ranges])
        fr = fr[:len(fr) // blk * blk].reshape(-1, blk); r = np.sqrt((fr ** 2).mean(1)); r = r[r > r.max() * 0.1]
        return 20 * np.log10(np.sqrt((r ** 2).mean()))
    takes = {}
    for p in pieces:
        takes.setdefault(p["take"], []).append((p["out_in"], p["out_out"]))
    lv = {k: speech_db(v) for k, v in takes.items()}; ref = float(np.median(list(lv.values())))
    env = np.ones(len(vo), np.float32)
    for k, v in takes.items():
        for a, b in v:
            env[int(a * SR):int(b * SR)] = 10 ** (np.clip(ref - lv[k], -8, 8) / 20)
    env = np.convolve(env, np.ones(SR // 30) / (SR // 30), "same").astype(np.float32)
    vo *= env[:, None]
    print("take levels dB:", {k: round(x, 1) for k, x in lv.items()})
    write("work/_vo_lev.wav", vo)
    vo *= 10 ** ((-16 - float(lufs("work/_vo_lev.wav")["input_i"])) / 20)
    vo_bus = np.zeros((n, 2), np.float32); place(vo_bus, vo, 0.0)

    # music: -27 LUFS bed, ducked 6 dB under speech, short tail after the last downbeat
    mus = fades(decode(MUSIC[0], 0, MUSIC[2] - MUSIC[1]), 0.02, 0.35)
    write("work/_music.wav", mus)
    mus *= 10 ** ((-27 - float(lufs("work/_music.wav")["input_i"])) / 20)
    mus = np.concatenate([np.zeros((int(MUSIC[1] * SR), 2), np.float32), mus])
    win = SR // 50
    rms = np.sqrt(np.convolve((vo_bus ** 2).mean(1), np.ones(win) / win, "same"))
    target = np.where(rms > 10 ** (-42 / 20), 10 ** (-6 / 20), 1.0)
    g = np.empty(n, np.float32); g[0] = 1.0
    att, rel = 1 - np.exp(-1 / (0.06 * SR)), 1 - np.exp(-1 / (0.35 * SR))
    for i in range(1, n):                       # one-pole smoothing: fast duck, slow release
        c = att if target[i] < g[i - 1] else rel
        g[i] = g[i - 1] + c * (target[i] - g[i - 1])
    mus_bus = np.zeros((n, 2), np.float32); place(mus_bus, mus, 0.0); mus_bus *= g[:, None]

    # sfx
    sfx = np.zeros((n, 2), np.float32)
    for t, f, gdb, ln, fo, off, *af in SFX:
        if off == "pk":                         # whoosh: its loudest moment lands on the cut, 0.18 s lead-in at most
            raw = decode(f"{LIB}/{f}.mp3", 0, 2.5, af[0] if af else None)
            p = int(np.abs(raw.mean(1)).argmax()); lead = min(p, int(0.18 * SR))
            a, t, fi = raw[p - lead:p - lead + int(ln * SR)], t - lead / SR, 0.03
        else:
            a, fi = decode(f"{LIB}/{f}.mp3", off, ln, af[0] if af else None), (0.004 if off else 0)
        a = fades(a / (np.abs(a).max() + 1e-9) * 10 ** (-1 / 20), fi, fo)
        place(sfx, a, max(t, 0.0), gdb)
    for t, clip, off, ln, gdb in NATIVE:
        a = fades(decode(clip, off, ln), 0.08, 0.15)
        place(sfx, a / (np.abs(a).max() + 1e-9), t, gdb)
    place(sfx, jet(3.72), 1.12, -24)                      # the blurred plane rolling behind the search card
    ticks(sfx, 26.90, 27.50, 22, 900, -25, kind="tri")    # 77,000 counter (cab/cost counters now carry paper foley)
    place(sfx, power_down(), 35.86, -13)                  # "slower": a synthesised power-down, not another drum

    g_sfx = 1 - (1 - g) * (1 - 10 ** (-3 / 20)) / (1 - 10 ** (-6 / 20))   # same envelope, 3 dB deep
    mix = vo_bus + mus_bus + sfx * g_sfx[:, None]
    write("work/mix_pre.wav", mix)
    m = lufs("work/mix_pre.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "work/mix_pre.wav", "-af",
                    f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
                    f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
                    "-ar", str(SR), "-c:a", "pcm_s24le", "work/mix.wav"], check=True)
    f = lufs("work/mix.wav")
    print(f"mix: {f['input_i']} LUFS, TP {f['input_tp']} dBTP")
    if os.path.exists("work/video.mp4"):
        os.makedirs("renders", exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "work/video.mp4", "-i", "work/mix.wav", "-map", "0:v",
                        "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest",
                        "-movflags", "+faststart", OUT], check=True)
        print("wrote", OUT)


if __name__ == "__main__":
    main()
