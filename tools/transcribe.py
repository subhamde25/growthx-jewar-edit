"""Transcribe work/audio16k.wav with word timestamps -> work/words.json + work/transcript.txt."""
import json, sys, wave
import numpy as np
from faster_whisper import WhisperModel

src = sys.argv[1] if len(sys.argv) > 1 else "work/audio16k.wav"
# installed PyAV is too new for faster_whisper's decoder, so read the 16 kHz mono s16 wav directly
with wave.open(src) as w:
    audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
model = WhisperModel("small.en", device="cpu", compute_type="int8")
segs, _ = model.transcribe(audio,language="en", word_timestamps=True, vad_filter=False, beam_size=5)
words, lines = [], []
for s in segs:
    lines.append(f"[{s.start:7.2f}-{s.end:7.2f}] {s.text.strip()}")
    words += [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for w in s.words]
    print(lines[-1], flush=True)
json.dump(words, open("work/words.json", "w"), indent=0)
open("work/transcript.txt", "w", encoding="utf-8").write("\n".join(lines))
