"""Composite the Jewar hook edit: talking head (EDL + grade) + cards + B-roll -> work/video.mp4 (silent).

python tools/compose.py                 full render to work/video.mp4
python tools/compose.py --stills 3.5,14.8   write review frames to work/stills/
Shot times are output seconds, pinned to work/words_vo.json word starts and work/edl.json take boundaries
(talking-head shots never span two takes, so no jump cut shows inside a shot).
"""
import json, math, os, subprocess, sys
from functools import lru_cache
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
from grade import grade

W, H, FPS = 1920, 1080, 25
END = 44.30          # 41.36 end card lands on a music downbeat; last downbeat 43.78, then a short hold
RAW = "raw/jewar_raw.mp4"
EDL = json.load(open("work/edl.json"))
FD = os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts")

INK = (20, 20, 22); PAPER = (242, 241, 237); RED = (139, 30, 30); RED_L = (226, 72, 58)
BLUE = (74, 108, 219); YEL = (255, 210, 63); GREY = (110, 110, 112); UI_BLUE = (47, 107, 255)
GREEN = (31, 163, 91); NAVY = (20, 32, 64)

FONT = {"dxb": "InterDisplay-ExtraBold.ttf", "db": "InterDisplay-Bold.ttf", "xb": "Inter-ExtraBold.ttf",
        "b": "Inter-Bold.ttf", "sb": "Inter-SemiBold.ttf", "md": "Inter-Medium.ttf",
        "mono": "JetBrainsMono-SemiBold.ttf", "monom": "JetBrainsMono-Medium.ttf"}


@lru_cache(None)
def F(key, size):
    return ImageFont.truetype(os.path.join(FD, FONT[key]), size)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, a, d):
    return clamp((t - a) / d) if d > 0 else float(t >= a)


def eo(x):
    return 1 - (1 - clamp(x)) ** 3


def eio(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def eback(x):
    x = clamp(x); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def eexpo(x):
    x = clamp(x)
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


# ---------- text and drawing helpers ----------
@lru_cache(None)
def text_img(text, key, size, color, track=0):
    f = F(key, size)
    asc, desc = f.getmetrics()
    widths = [f.getlength(c) for c in text] if track else None
    w = int(math.ceil(sum(widths) + track * (len(text) - 1) if track else f.getlength(text))) + 4
    im = Image.new("RGBA", (max(w, 1), asc + desc), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if track:
        x = 0
        for c, cw in zip(text, widths):
            d.text((x, 0), c, font=f, fill=color + (255,)); x += cw + track
    else:
        d.text((0, 0), text, font=f, fill=color + (255,))
    return im


def paste(base, img, x, y, alpha=1.0, scale=1.0, center=False):
    if alpha <= 0.003 or scale <= 0.01:
        return
    if abs(scale - 1) > 1e-3:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.BICUBIC)
    if center:
        x -= img.width / 2; y -= img.height / 2
    if alpha < 0.999:
        img = img.copy(); img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    base.paste(img, (int(round(x)), int(round(y))), img)


def text(base, s, key, size, color, x, y, alpha=1.0, scale=1.0, align="l", track=0):
    im = text_img(s, key, size, color, track)
    if align == "c":
        x -= im.width * scale / 2
    elif align == "r":
        x -= im.width * scale
    paste(base, im, x, y, alpha, scale)
    return im.width * scale


@lru_cache(None)
def plated(s, key, size, color, plate):
    ti = text_img(s, key, size, color); bb = F(key, size).getbbox(s)
    px, py = 24, 18
    im = Image.new("RGBA", (ti.width + 2 * px, bb[3] - bb[1] + 2 * py), plate + (255,))
    im.paste(ti, (px, py - bb[1]), ti)
    return im, bb[1] - py


def kin(base, s, key, size, color, x, y, t, t0, align="l", plate=None):
    """Word pops up 40 px with a small overshoot; `plate` puts it on a solid colour block."""
    if t < t0:
        return
    p = eback(prog(t, t0, 0.24)); a = eo(prog(t, t0, 0.12))
    if plate:
        im, dy = plated(s, key, size, color, plate)
        paste(base, im, x - {"r": im.width, "c": im.width / 2}.get(align, 0), y + dy + (1 - p) * 40, a)
    else:
        text(base, s, key, size, color, x, y + (1 - p) * 40, a, 1.0, align)


def tag(base, s, x, y, t, t0, size=34, bg=YEL, fg=INK, anchor="l"):
    """Yellow mono label that wipes in left to right."""
    if t < t0:
        return
    p = eo(prog(t, t0, 0.22))
    ti = text_img(s, "mono", size, fg, 1)
    px, py = 20, 10
    w, h = ti.width + 2 * px, ti.height + 2 * py - 6
    if anchor == "r":
        x -= w
    elif anchor == "c":
        x -= w / 2
    d = ImageDraw.Draw(base)
    d.rectangle([x, y, x + w * p, y + h], fill=bg)
    vis = int(w * p - px)
    if vis > 0:
        paste(base, ti.crop((0, 0, min(vis, ti.width), ti.height)), x + px, y + py - 4)


def chip(base, s, x, y, t, t0, bg=GREEN, fg=(255, 255, 255), size=38, check=True):
    if t < t0:
        return
    p = eback(prog(t, t0, 0.26)); a = eo(prog(t, t0, 0.1))
    ti = text_img(s, "b", size, fg)
    w, h = ti.width + (96 if check else 50), ti.height + 26
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=bg + (255,))
    tx = 25
    if check:
        cy = h / 2
        d.line([(26, cy), (38, cy + 12), (60, cy - 12)], fill=fg + (255,), width=7, joint="curve"); tx = 74
    im.paste(ti, (tx, 10), ti)
    paste(base, im, x + w / 2, y + h / 2, a, 0.6 + 0.4 * p, center=True)


@lru_cache(None)
def round_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


@lru_cache(None)
def shadow(w, h, r, blur=34, op=150):
    pad = blur * 3
    s = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(s).rounded_rectangle([pad, pad, pad + w, pad + h], radius=r, fill=(0, 0, 0, op))
    return s.filter(ImageFilter.GaussianBlur(blur)), pad


def card(base, img, cx, cy, scale=1.0, alpha=1.0, r=24, shade=True):
    """img: PIL RGB/RGBA card content; drawn centred at (cx, cy) with rounded corners + soft shadow."""
    w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    if (w, h) != img.size:
        img = img.resize((w, h), Image.BICUBIC)
    im = img.convert("RGBA"); im.putalpha(round_mask(w, h, r))
    if shade:
        s, pad = shadow(w, h, r)
        paste(base, s, cx - w / 2 - pad, cy - h / 2 - pad + 18, alpha)
    paste(base, im, cx - w / 2, cy - h / 2, alpha)


def cover_crop(src, w, h, z=1.0, fx=0.5, fy=0.5):
    """Crop PIL image `src` to aspect w:h, zoomed by z around focus (fx, fy), resized to (w, h)."""
    sw, sh = src.size
    a = w / h
    cw, ch = (sw, sw / a) if sw / sh < a else (sh * a, sh)
    cw, ch = cw / z, ch / z
    x0 = clamp(fx * sw - cw / 2, 0, sw - cw); y0 = clamp(fy * sh - ch / 2, 0, sh - ch)
    return src.resize((w, h), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


@lru_cache(None)
def photo(name):
    return Image.open(f"assets/commons/{name}.jpg").convert("RGB")


def zoom_to(img, z, sx, sy, ox=0.5, oy=0.5):
    """Zoom so source point (sx, sy) lands at output point (ox, oy); all normalised."""
    M = np.float32([[z, 0, ox * W - z * sx * W], [0, z, oy * H - z * sy * H]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


@lru_cache(None)
def band_mask(cy, half, feather):
    y = np.linspace(0, 1, H, dtype=np.float32)
    return np.clip(1 - (np.abs(y - cy) - half) / feather, 0, 1)[:, None, None]


def zoom_np(img, z, fx=0.5, fy=0.5):
    if abs(z - 1) < 1e-4:
        return img
    M = np.float32([[z, 0, (1 - z) * fx * W], [0, z, (1 - z) * fy * H]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------- backgrounds ----------
def _radial(inner, outer, cx=0.5, cy=0.45, k=1.0):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.clip(np.sqrt(((x / W - cx) * 1.2) ** 2 + (y / H - cy) ** 2) * k, 0, 1)[..., None]
    return (np.array(inner, np.float32) * (1 - d) + np.array(outer, np.float32) * d).astype(np.uint8)


@lru_cache(None)
def bg(kind):
    if kind == "dark":
        a = _radial((30, 30, 34), (11, 11, 13), k=1.25)
    elif kind == "paper":
        a = _radial((246, 245, 241), (226, 224, 218), k=1.1)
    elif kind == "blue":
        a = _radial((92, 126, 232), (52, 82, 190), k=1.2)
    elif kind == "navy":
        a = _radial((20, 30, 52), (8, 12, 22), k=1.2)
        for gx in range(0, W, 80):
            a[:, gx:gx + 1] = np.minimum(a[:, gx:gx + 1] + 10, 255)
        for gy in range(0, H, 80):
            a[gy:gy + 1] = np.minimum(a[gy:gy + 1] + 10, 255)
    return Image.fromarray(a)


# ---------- media readers ----------
class Pipe:
    def __init__(self, cmd, w, h):
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=w * h * 3)  # low-RAM PC
        self.n, self.w, self.h, self.last = w * h * 3, w, h, None

    def read(self):
        b = self.p.stdout.read(self.n)
        if len(b) == self.n:
            self.last = np.frombuffer(b, np.uint8).reshape(self.h, self.w, 3)
        return self.last

    def close(self):
        self.p.stdout.close(); self.p.kill()


def clip_pipe(path, t0, w=W, h=H):
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},fps={FPS}"
    return Pipe(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", path, "-an", "-vf", vf,
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], w, h)


class TalkingHead:
    """Returns the raw 2880x1620 frame for output time t, following the EDL at its speed."""
    SW, SH = 2880, 1620

    def __init__(self):
        self.pipe = None; self.piece = None

    def frame(self, t):
        ps = EDL["pieces"]
        p = next((q for q in ps if q["out_in"] <= t < q["out_out"]), ps[-1])
        src = p["src_in"] + (t - p["out_in"]) * EDL["speed"]
        if self.pipe is None or p is not self.piece or src < self.base or src - self.base > 30:
            if self.pipe:
                self.pipe.close()
            self.base = math.floor(src * FPS) / FPS
            self.pipe = Pipe(["ffmpeg", "-v", "error", "-ss", f"{self.base:.3f}", "-i", RAW, "-an",
                              "-vf", f"scale={self.SW}:{self.SH}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             self.SW, self.SH)
            self.piece, self.k = p, -1
        need = round((src - self.base) * FPS)
        while self.k < need:
            self.pipe.read(); self.k += 1
        return self.pipe.last


TH = TalkingHead()
FACE = (0.53, 0.33)   # face centre in the wide frame, normalised


def th_view(t, z, fx_out=0.5):
    fr = TH.frame(t)
    if z < 1.01:
        img, left, top, wn = cv2.resize(fr, (W, H), interpolation=cv2.INTER_AREA), 0.0, 0.0, 1.0
    else:
        wn = 1 / z
        left = clamp(FACE[0] - fx_out * wn, 0, 1 - wn); top = clamp(FACE[1] - 0.40 * wn, 0, 1 - wn)
        SW, SH = TalkingHead.SW, TalkingHead.SH
        s = W / (wn * SW)
        M = np.float32([[s, 0, -s * left * SW], [0, s, -s * top * SH]])
        img = cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LINEAR)
    return grade(img, (FACE[0] - left) / wn, (FACE[1] - top) / wn)


@lru_cache(None)
def side_shade():
    x = np.linspace(0, 1, W, dtype=np.float32)
    m = 1 - 0.55 * (np.clip(1 - x / 0.36, 0, 1) ** 1.5 + np.clip((x - 0.64) / 0.36, 0, 1) ** 1.5)
    return m[None, :, None]


PLANE = "assets/stock/mkv_28013.mp4"          # Mixkit "departure from an airport": dusk runway roll, then rotation
P0 = 1.6                                       # clip second shown at edit 1.12


@lru_cache(None)
def plane_track():
    """Template-matched plane centre (work/plane_track2.json, clip time 0.8-5.4 s), smoothed over 9 frames."""
    tr = np.array(json.load(open("work/plane_track2.json")), np.float64)
    k = np.ones(9) / 9
    xs = np.convolve(np.pad(tr[:, 1], 4, mode="edge"), k, "valid"); ys = np.convolve(np.pad(tr[:, 2], 4, mode="edge"), k, "valid")
    return tr[:, 0], xs, ys


@lru_cache(None)
def plane_vig():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x / W - 0.5) / 0.75) ** 2 + ((y / H - 0.45) / 0.85) ** 2)
    return (1.04 - 0.34 * np.clip(d - 0.35, 0, 1))[..., None]


@lru_cache(None)
def dusk_glow():
    """Sunset light from the top of frame, screen-blended over the runway."""
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    return np.array((255, 128, 96), np.float32) / 255 * (0.55 * np.clip(1 - y / 0.62, 0, 1) ** 1.6)


def plane_bg(t, s, a):
    """Close, camera-follows-the-plane runway roll behind the flight search, blurred so the dashboard stays the hero.
    The plane is held just under the card (body and tail fin show around it) and lifts as it rotates."""
    if "bgpipe" not in s:
        s["bgpipe"] = clip_pipe(PLANE, P0 + (a - 1.12))
    fr = s["bgpipe"].read()
    ct = P0 + (t - 1.12)
    ts, xs, ys = plane_track()
    oy = 0.80 - 0.08 * eio(prog(t, 4.0, 0.84))        # rides up with the nose-up at the end
    img = zoom_to(fr, 1.7, float(np.interp(ct, ts, xs)), float(np.interp(ct, ts, ys)), 0.50, oy)
    a = cv2.GaussianBlur(img, (0, 0), 7).astype(np.float32) / 255
    a = np.clip(a * np.array((1.45, 1.18, 1.02), np.float32) + 0.04, 0, 1) ** 0.85   # lift + dusk warmth
    a = 1 - (1 - a) * (1 - dusk_glow())
    return Image.fromarray(np.clip(a * plane_vig() * 255, 0, 255).astype(np.uint8))


# ---------- money: generic banknotes (not replicas), fluttering with motion blur ----------
NOTE_KIND = (("500", (182, 188, 172), (84, 98, 80)), ("200", (236, 196, 104), (140, 96, 30)),
             ("100", (192, 174, 218), (98, 70, 140)), ("50", (150, 204, 214), (40, 110, 128)))


@lru_cache(None)
def note_np(k, back):
    den, base, ink = NOTE_KIND[k]
    w, h = 400, 186
    im = Image.new("RGBA", (w, h), base + (255,)); d = ImageDraw.Draw(im)
    for i in range(16):                               # guilloche lines
        pts = [(x, h / 2 + h * 0.40 * math.sin(x / 31 + i * 0.4) * math.cos(x / 83 - i * 0.27)) for x in range(0, w + 4, 4)]
        d.line(pts, fill=ink + (55,), width=1)
    d.rectangle([5, 5, w - 6, h - 6], outline=ink + (190,), width=3)
    d.rectangle([13, 13, w - 14, h - 14], outline=ink + (80,), width=1)
    lite = tuple(min(255, c + 30) for c in base) + (255,)
    if back:
        d.ellipse([w * 0.10, h * 0.16, w * 0.40, h * 0.84], fill=lite, outline=ink + (90,), width=2)
        text(im, den, "dxb", 92, ink, w * 0.56, 34)
    else:
        d.ellipse([w * 0.60, h * 0.16, w * 0.88, h * 0.84], fill=lite, outline=ink + (90,), width=2)
        d.rectangle([w * 0.50, 0, w * 0.50 + 8, h], fill=(146, 150, 160, 210))     # security thread
        text(im, "₹" + den, "dxb", 54, ink, 30, 18)
        text(im, den, "dxb", 40, ink, w * 0.88, h - 62, align="r")
        for j in range(4):
            d.rounded_rectangle([32, 104 + j * 14, 168 - j * 18, 109 + j * 14], radius=2, fill=ink + (110,))
    a = np.asarray(im).astype(np.float32)
    a[..., :3] += np.random.default_rng(k + 9 * back).normal(0, 5, (h, w, 1))      # paper grain
    a[..., :3] = np.clip(a[..., :3], 0, 255) * (a[..., 3:] / 255)                   # premultiplied
    return a


def draw_note(arr, k, x, y, sc, rot, flip, blur=0.0, alpha=1.0, vel=(0.0, 0.0), shadow=0.0):
    """Composite one note into uint8 HxWx3 `arr` in place. flip: angle about the note's long axis (flutter)."""
    c = math.cos(flip)
    spr = note_np(k, c < 0)
    h, w = spr.shape[:2]
    ca, sa = math.cos(rot), math.sin(rot)
    A = np.array([[ca, -sa], [sa, ca]]) @ np.diag([sc, sc * max(0.05, abs(c))])
    cor = np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]) @ A.T
    L = int(min(40, math.hypot(*vel) / FPS * 0.5))    # half-frame shutter
    pad = int(3 * blur + L + 30)
    x0, y0 = int(x + cor[:, 0].min()) - pad, int(y + cor[:, 1].min()) - pad
    bw, bh = int(np.ptp(cor[:, 0])) + 2 * pad, int(np.ptp(cor[:, 1])) + 2 * pad
    M = np.hstack([A, (np.array([x - x0, y - y0]) - A @ np.array([w / 2, h / 2]))[:, None]]).astype(np.float32)
    out = cv2.warpAffine(spr, M, (bw, bh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    out[..., :3] *= 0.72 + 0.28 * abs(c)              # turning edge-on catches less light
    if L > 2:
        ker = np.zeros((L, L), np.float32); m = (L - 1) / 2; dx, dy = vel[0], vel[1]; n = math.hypot(dx, dy) + 1e-6
        cv2.line(ker, (int(m - dx / n * m), int(m - dy / n * m)), (int(m + dx / n * m), int(m + dy / n * m)), 1.0, 1)
        out = cv2.filter2D(out, -1, ker / ker.sum())
    if blur > 0.5:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + bw), min(H, y0 + bh)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    if shadow > 0:                                    # soft contact shadow, offset down-right
        sh = cv2.GaussianBlur(out[..., 3], (0, 0), 6 + blur) * (shadow / 255)
        sx0, sy0 = ax0 + 10, ay0 + 16
        sx1, sy1 = min(W, ax1 + 10), min(H, ay1 + 16)
        if sx1 > sx0 and sy1 > sy0:
            sub = sh[ay0 - y0:ay0 - y0 + sy1 - sy0, ax0 - x0:ax0 - x0 + sx1 - sx0][..., None]
            reg = arr[sy0:sy1, sx0:sx1].astype(np.float32)
            arr[sy0:sy1, sx0:sx1] = (reg * (1 - sub * alpha)).astype(np.uint8)
    o = out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    a = o[..., 3:] / 255 * alpha
    reg = arr[ay0:ay1, ax0:ax1].astype(np.float32)
    arr[ay0:ay1, ax0:ax1] = np.clip(reg * (1 - a) + o[..., :3] * alpha, 0, 255).astype(np.uint8)


def make_rain(seed, t0, t1, n):
    """Notes falling with flutter: far (small, soft), mid, near (big, out of focus, kept to the sides)."""
    rng = np.random.default_rng(seed); out = []
    for i in range(n):
        layer = rng.choice(("far", "mid", "near"), p=(0.38, 0.47, 0.15))
        sc = {"far": rng.uniform(0.30, 0.42), "mid": rng.uniform(0.55, 0.74), "near": rng.uniform(1.05, 1.30)}[layer]
        x = rng.choice((rng.uniform(-60, 380), rng.uniform(1540, 1980))) if layer == "near" else rng.uniform(-40, W + 40)
        out.append(dict(layer=layer, sc=sc, ts=t0 + (t1 - t0) * rng.uniform(0, 1) ** 0.8, x=x, y=-150 - 160 * sc,
                        vy=rng.uniform(330, 470) * (0.6 + 0.6 * sc), sway=rng.uniform(50, 120) * sc,
                        om=rng.uniform(2.0, 3.4), ph=rng.uniform(0, 6.3), rot=rng.uniform(-0.6, 0.6),
                        rw=rng.uniform(-1.4, 1.4), fl=rng.uniform(0, 6.3), fw=rng.uniform(3.0, 6.5) * rng.choice((-1, 1)),
                        k=int(rng.integers(4))))
    return out


def rain_pose(n, t):
    u = t - n["ts"]
    x = n["x"] + n["sway"] * math.sin(n["om"] * u + n["ph"])
    y = n["y"] + n["vy"] * u + 90 * u * u
    return x, y, n["rot"] + n["rw"] * u + 0.35 * math.sin(n["om"] * u), n["fl"] + n["fw"] * u


def draw_rain(arr, notes, t, layers):
    for n in notes:
        if n["layer"] not in layers or t < n["ts"]:
            continue
        x, y, r, f = rain_pose(n, t)
        if y > H + 300:
            continue
        x2, y2, _, _ = rain_pose(n, t - 1 / FPS)
        blur, al, shd = {"far": (2.2, 0.75, 0.0), "mid": (0.0, 1.0, 0.22), "near": (5.5, 0.95, 0.0)}[n["layer"]]
        draw_note(arr, n["k"], x, y, n["sc"], r, f, blur, al, ((x - x2) * FPS, (y - y2) * FPS), shd)


RAIN = make_rain(11, 17.30, 19.70, 42)               # project cost: rain thickens as the counter climbs


def make_burst(seed, t0, t1, n, ox, oy):
    """Notes flicked out of a stack, one after another (cab fare): ballistic, spinning, fluttering."""
    rng = np.random.default_rng(seed); out = []
    for i in range(n):
        ang = math.radians(rng.uniform(-128, -48)); sp = rng.uniform(950, 1450)
        out.append(dict(ts=t0 + (t1 - t0) * i / max(1, n - 1), x=ox + rng.uniform(-30, 30), y=oy,
                        vx=math.cos(ang) * sp, vy=math.sin(ang) * sp, rot=rng.uniform(-0.4, 0.4), rw=rng.uniform(-5, 5),
                        fl=rng.uniform(0, 6.3), fw=rng.uniform(6, 11), sc=rng.uniform(0.5, 0.7) if i % 4 else 1.0,
                        k=int(rng.integers(4))))
    return out


def burst_pose(n, t):
    u = t - n["ts"]
    return n["x"] + n["vx"] * u, n["y"] + n["vy"] * u + 950 * u * u, n["rot"] + n["rw"] * u, n["fl"] + n["fw"] * u


def draw_burst(arr, notes, t, front):
    for n in notes:
        if t < n["ts"] or (n["sc"] >= 1.0) != front:
            continue
        x, y, r, f = burst_pose(n, t); x2, y2, _, _ = burst_pose(n, t - 1 / FPS)
        draw_note(arr, n["k"], x, y, n["sc"], r, f, 4.5 if front else 0.0, 1.0, ((x - x2) * FPS, (y - y2) * FPS))


BURST = make_burst(5, 8.84, 9.34, 9, 1240, 600)


# ---------- talking head inside a card (GrowthX-style inset) ----------
CARD = (1480, 560, 520, 640)                          # centre x, centre y, width, height
FULL = (W / 2, H / 2, W, H)


def th_crop(t, w, h, z):
    """Her face framed for a w x h box; z = source height / crop height (th_view's zoom, same face placement)."""
    fr = TH.frame(t); SW, SH = TalkingHead.SW, TalkingHead.SH
    ch = SH / z; cw = ch * w / h
    if cw > SW:
        cw = SW; ch = cw * h / w
    left = clamp(FACE[0] * SW - cw / 2, 0, SW - cw); top = clamp(FACE[1] * SH - 0.40 * ch, 0, SH - ch)
    crop = fr[int(top):int(top + ch), int(left):int(left + cw)]
    img = cv2.resize(crop, (w, h), interpolation=cv2.INTER_AREA)
    return grade(img, (FACE[0] * SW - left) / cw, (FACE[1] * SH - top) / ch)


def lerp_rect(r0, r1, u):
    return tuple(a + (b - a) * u for a, b in zip(r0, r1))


def th_inset(im, t, rect, z, radius, shade=True):
    cx, cy, w, h = rect; w, h = max(2, int(round(w))), max(2, int(round(h)))
    card(im, Image.fromarray(th_crop(t, w, h, z)), cx, cy, 1.0, 1.0, r=max(0, int(radius)), shade=shade)


def zoom_keys(t, keys):
    """keys: (t0, t1, z0, z1, ease) segments; holds the nearest end outside them."""
    for t0, t1, z0, z1, e in keys:
        if t < t1:
            u = prog(t, t0, t1 - t0)
            return z0 + (z1 - z0) * {"io": eio, "o": eo, "l": clamp}[e](u)
    return keys[-1][3]


# ---------- shots ----------
def sh_laptop(t, lt, s):
    if "pipe" not in s:
        s["pipe"] = clip_pipe("assets/stock/px_6862465.mp4", 15.0)
    # tilt-shift on the "Search flights" heading: the stock page's NYC field and banner stay unreadable
    a = zoom_to(s["pipe"].read(), 1.9 + 0.12 * lt / s["dur"], 0.27, 0.38, 0.42, 0.45)
    m = band_mask(0.45, 0.07, 0.14)
    a = (a * m + cv2.GaussianBlur(a, (0, 0), 16) * (1 - m)).astype(np.uint8)
    return Image.fromarray(a)


def sh_search(t, lt, s):
    im = plane_bg(t, s, 1.12); d = ImageDraw.Draw(im)
    p = eback(prog(lt, 0, 0.3))
    panel = Image.new("RGB", (1200, 560), (255, 255, 255)); pd = ImageDraw.Draw(panel)
    text(panel, "Search flights", "b", 50, INK, 60, 46)
    pd.rounded_rectangle([60, 130, 220, 180], radius=25, fill=UI_BLUE)
    text(panel, "One way", "sb", 26, (255, 255, 255), 140, 138, align="c")
    text(panel, "Round trip", "md", 26, GREY, 250, 138)
    for (x0, x1, lab, val, ta, tb) in ((60, 560, "FROM", "Noida", 1.20, 1.55), (640, 1140, "TO", "Bengaluru", 1.80, 2.38)):
        active = ta <= t < tb + 0.25
        pd.rounded_rectangle([x0, 220, x1, 345], radius=16, outline=UI_BLUE if active else (210, 212, 220),
                             width=4 if active else 2, fill=(250, 250, 252))
        text(panel, lab, "mono", 22, GREY, x0 + 26, 236, track=2)
        n = int(len(val) * prog(t, ta, tb - ta))
        w = text(panel, val[:n], "sb", 46, INK, x0 + 24, 268)
        if active and int(t * 4) % 2 == 0:
            pd.rectangle([x0 + 28 + w, 276, x0 + 31 + w, 324], fill=UI_BLUE)
    pd.ellipse([574, 254, 626, 306], fill=(255, 255, 255), outline=(210, 212, 220), width=2)
    pd.line([(588, 274), (612, 274)], fill=GREY, width=3); pd.line([(588, 288), (612, 288)], fill=GREY, width=3)
    press = 2.62 <= t < 2.74
    pd.rounded_rectangle([60, 390, 1140, 500], radius=18, fill=(30, 80, 220) if press else UI_BLUE)
    text(panel, "Search flights", "sb", 40, (255, 255, 255), 600, 420, align="c")
    z = 1 + 0.035 * lt / s["dur"]
    card(im, panel, W / 2, H / 2 + 10, (0.94 + 0.06 * p) * z, eo(prog(lt, 0, 0.15)), r=28)
    q = eio(prog(t, 2.30, 0.30))                       # pointer glides to the button and clicks
    px, py = 1180 + (980 - 1180) * q, 860 + (760 - 860) * q
    if t > 2.25:
        sc = 0.85 if press else 1.0
        pts = [(0, 0), (0, 44), (12, 33), (21, 52), (29, 48), (20, 30), (36, 30)]
        d.polygon([(px + x * sc, py + y * sc) for x, y in pts], fill=(255, 255, 255), outline=(0, 0, 0))
    return im


def sh_results(t, lt, s):
    im = plane_bg(t, s, 2.98)
    panel = Image.new("RGB", (1500, 820), (255, 255, 255))
    text(panel, "Noida  →  Bengaluru", "b", 44, INK, 60, 40)
    text(panel, "DEPARTURES", "mono", 22, GREY, 1440, 54, align="r", track=2)
    rows = [("DXN", "Noida International Airport", "Jewar, Gautam Buddh Nagar", True),
            ("DEL", "Indira Gandhi International", "New Delhi", False),
            ("DEL", "Indira Gandhi International", "New Delhi", False)]
    for i, (code, name, sub, new) in enumerate(rows):
        a = eo(prog(t, 2.90 + 0.08 * i, 0.25))
        if a <= 0:
            continue
        y = 130 + i * 220 + (1 - a) * 40
        hl = new and t >= 3.78
        row = Image.new("RGBA", (1380, 190), (0, 0, 0, 0)); rd = ImageDraw.Draw(row)
        rd.rounded_rectangle([0, 0, 1379, 189], radius=20, fill=(238, 243, 255) if hl else (248, 248, 250),
                             outline=UI_BLUE if hl else (226, 227, 232), width=5 if hl else 2)
        text(row, code, "xb", 56, INK, 40, 30); text(row, "→  BLR", "b", 34, GREY, 44, 108)
        text(row, name, "sb", 40, INK if i == 0 else GREY, 290, 36)
        text(row, sub, "md", 28, GREY, 290, 100)
        for k, x in enumerate((1010, 1150)):      # skeleton placeholders, no invented times or fares
            rd.rounded_rectangle([x, 70, x + 110 - 30 * k, 98], radius=14, fill=(226, 227, 232))
        if new:
            nb = 1 + 0.2 * (1 - eo(prog(t, 3.78, 0.25))) if t >= 3.78 else 1
            ti = text_img("NEW", "mono", 30, INK, 2)
            tg = Image.new("RGBA", (ti.width + 32, ti.height + 10), YEL + (255,)); tg.paste(ti, (16, 2), ti)
            paste(row, tg, 1290, 95, 1, nb, center=True)
        paste(panel, row, 60, y, a)
    card(im, panel, W / 2, H / 2 + 20, 0.98 + 0.02 * eo(prog(lt, 0, 0.3)), 1, r=28)
    z = 1 + 0.12 * eio(prog(t, 3.78, 1.0))
    return Image.fromarray(zoom_np(np.asarray(im), z, 0.5, 0.36))


def sh_plane(t, lt, s):
    im = bg("dark").copy()
    pic = cover_crop(photo("naidu_jewar"), 1360, 850, 1.0 + 0.06 * lt / s["dur"], 0.55, 0.45)
    card(im, pic, W / 2, H / 2, 0.93 + 0.07 * eback(prog(lt, 0, 0.32)), eo(prog(lt, 0, 0.15)))
    tag(im, "NOIDA INTERNATIONAL AIRPORT · JEWAR", 310, 870, t, 5.00)
    chip(im, "SOUNDS PERFECT", 1250, 160, t, 5.74)
    return im


LL = ((76.95, 28.75), (77.80, 27.95))   # lon/lat window of the map


def ll2xy(lon, lat):
    k = 1060 / (LL[0][1] - LL[1][1])
    cx = (LL[0][0] + LL[1][0]) / 2; cy = (LL[0][1] + LL[1][1]) / 2
    return W / 2 + (lon - cx) * k * math.cos(math.radians(28.4)), H / 2 - (lat - cy) * k


def sh_map(t, lt, s):
    im = bg("navy").copy(); d = ImageDraw.Draw(im)
    igi, noida, jewar = ll2xy(77.100, 28.556), ll2xy(77.326, 28.570), ll2xy(77.610, 28.175)

    def bez(a, b, bend, u):
        mx, my = (a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend
        return ((1 - u) ** 2 * a[0] + 2 * (1 - u) * u * mx + u * u * b[0],
                (1 - u) ** 2 * a[1] + 2 * (1 - u) * u * my + u * u * b[1])
    g = eo(prog(t, 6.66, 0.35))
    pts = [bez(noida, igi, 0.15, u / 40 * g) for u in range(41)]
    for i in range(0, 40, 2):
        d.line([pts[i], pts[i + 1]], fill=(120, 130, 150), width=5)
    r = eio(prog(t, 7.00, 0.90))
    if r > 0:
        d.line([bez(noida, jewar, -0.18, u / 60 * r) for u in range(61)], fill=RED_L, width=9, joint="curve")

    def pin(p, col, t0, label, lx, ly, al="l"):
        if t < t0:
            return
        k = eback(prog(t, t0, 0.25)); rr = 16 * k
        d.ellipse([p[0] - rr - 6, p[1] - rr - 6, p[0] + rr + 6, p[1] + rr + 6], fill=(255, 255, 255))
        d.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], fill=col)
        text(im, label, "sb", 32, (255, 255, 255), p[0] + lx, p[1] + ly, eo(prog(t, t0, 0.2)), align=al)
    pin(igi, (150, 160, 180), 6.66, "DELHI AIRPORT (IGI)", -30, -70, "r")
    pin(noida, UI_BLUE, 6.62, "NOIDA", 30, -60)
    pin(jewar, RED_L, 7.90, "NOIDA INTL. AIRPORT, JEWAR", 34, -20)
    mid = bez(noida, jewar, -0.18, 0.5)
    tag(im, "HOW FAR?", mid[0] + 50, mid[1] - 30, t, 7.46)
    return Image.fromarray(zoom_np(np.asarray(im), 1.0 + 0.07 * eio(lt / s["dur"]), 0.58, 0.62))


def sh_traffic(t, lt, s):
    im = bg("dark").copy()
    if "pipe" not in s:
        s["pipe"] = clip_pipe("assets/stock/px_35069807.mp4", 2.0, 540, 960)
    raw = s["pipe"].read()
    fill = cv2.resize(raw, (W, round(W * 960 / 540)))[:H]
    im = Image.fromarray((cv2.GaussianBlur(fill, (0, 0), 30) * 0.32).astype(np.uint8))
    fr = Image.fromarray(raw)
    card(im, fr, 560, H / 2, 0.94 + 0.06 * eback(prog(lt, 0, 0.3)), eo(prog(lt, 0, 0.12)), r=26)
    if t >= BURST[0]["ts"]:                          # notes flicked off a stack behind the fare, one by one
        a = np.array(im); draw_burst(a, BURST, t, False); im = Image.fromarray(a)
    tag(im, "WHAT WILL THE CAB COST?", 960, 360, t, 8.62)
    if t >= 8.80:                                    # scrambling digits that never settle: no invented fare
        text(im, "₹", "dxb", 190, (255, 255, 255), 960, 430, eo(prog(t, 8.80, 0.1)))
        if t < 9.40:                                 # blurred digits: never readable as a fare
            rng = np.random.default_rng(int(t * FPS))
            d = "".join(str(v) for v in rng.integers(0, 10, 4))
            ti = np.asarray(text_img(d[0] + "," + d[1:], "dxb", 190, (255, 255, 255)))
            ti = np.pad(ti, ((110, 110), (0, 0), (0, 0)))
            ti = Image.fromarray(cv2.blur(cv2.blur(ti, (5, 170)), (5, 120)))       # slot-reel motion blur: unreadable
            paste(im, ti, 1080, 320, eo(prog(t, 8.80, 0.1)))
        else:
            text(im, "?,???", "dxb", 190, YEL, 1080, 430)
    if t >= BURST[0]["ts"]:                          # the big out-of-focus notes pass in front
        a = np.array(im); draw_burst(a, BURST, t, True); im = Image.fromarray(a)
    return im


def sh_clock(t, lt, s):
    im = bg("dark").copy(); d = ImageDraw.Draw(im)
    cx, cy, R = 600, 540, 300
    k = eback(prog(lt, 0, 0.3)); Rk = R * (0.9 + 0.1 * k)
    d.ellipse([cx - Rk, cy - Rk, cx + Rk, cy + Rk], fill=(245, 244, 240), outline=(255, 255, 255), width=8)
    for i in range(60):
        a = math.radians(i * 6); l = 34 if i % 5 == 0 else 14
        d.line([(cx + math.sin(a) * (Rk - 22), cy - math.cos(a) * (Rk - 22)),
                (cx + math.sin(a) * (Rk - 22 - l), cy - math.cos(a) * (Rk - 22 - l))],
               fill=INK if i % 5 == 0 else (170, 170, 170), width=8 if i % 5 == 0 else 3)
    mins = 9 * 60 - (9 * 60 - 5 * 60 - 30) * eio(prog(t, 9.75, 1.15))      # rewinds 9:00 -> 5:30
    ha, ma = math.radians((mins / 60 % 12) * 30), math.radians((mins % 60) * 6)
    d.line([(cx, cy), (cx + math.sin(ha) * Rk * 0.5, cy - math.cos(ha) * Rk * 0.5)], fill=INK, width=18)
    d.line([(cx, cy), (cx + math.sin(ma) * Rk * 0.78, cy - math.cos(ma) * Rk * 0.78)], fill=RED, width=10)
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=INK)
    tag(im, "HOW EARLY?", 1040, 330, t, 9.86)
    kin(im, "LEAVE HOME", "dxb", 118, (255, 255, 255), 1030, 420, t, 10.78)
    kin(im, "EARLIER", "dxb", 118, YEL, 1030, 560, t, 10.98)
    return im


def th_shot(zk, words=(), tags=(), fx_out=0.5, blur=False):
    """zk: zoom segments for zoom_keys (slow pushes/pulls, fast punch-ins on key words);
    words: (text, font, size, colour, x, t0, y, align[, plate]); tags: (text, x, y, t0, anchor)."""
    def f(t, lt, s):
        a = th_view(t, zoom_keys(t, zk), fx_out)
        if blur:
            a = (cv2.GaussianBlur(a, (0, 0), 26) * 0.5).astype(np.uint8)
        if words:                                     # side shade eases in so it never pops
            k = eo(prog(t, min(w[5] for w in words) - 0.2, 0.3))
            if k > 0:
                a = (a.astype(np.float32) * (1 - k * (1 - side_shade()))).astype(np.uint8)
        im = Image.fromarray(a)
        for w in words:
            kin(im, w[0], w[1], w[2], w[3], w[4], w[6], t, w[5], w[7], w[8] if len(w) > 8 else None)
        for (s_, x, y, t0, anc) in tags:
            tag(im, s_, x, y, t, t0, anchor=anc)
        return im
    f.is_th = True
    return f


@lru_cache(None)
def esa():
    return Image.open("assets/commons/delhi_esa.jpg").convert("RGB").resize((2400, 2400), Image.LANCZOS)


def sh_delhi(t, lt, s):
    igi = (0.29, 0.617)                              # IGI runways in the ESA frame
    im = cover_crop(esa(), W, H, 1.8 + 0.35 * eio(lt / s["dur"]), *igi)
    im = Image.fromarray((np.asarray(im).astype(np.float32) * 0.82).astype(np.uint8)); d = ImageDraw.Draw(im)
    cx, cy = W / 2, H / 2
    k = eback(prog(lt, 0.05, 0.3))
    if k > 0:
        ring = 30 + 60 * ((lt * 1.2) % 1)
        d.ellipse([cx - ring, cy - ring, cx + ring, cy + ring], outline=(255, 255, 255), width=3)
        r = 16 * k
        d.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], fill=(255, 255, 255))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=UI_BLUE)
        lab = text_img("DELHI AIRPORT (IGI)", "sb", 40, (255, 255, 255))
        pl = Image.new("RGBA", (lab.width + 36, lab.height + 14), (10, 12, 18, 200)); pl.paste(lab, (18, 4), lab)
        paste(im, pl, cx + 104, cy - 34, eo(prog(lt, 0.1, 0.2)))
    tag(im, "FLYING FROM DELHI", 110, 900, t, 12.48)
    chip(im, "NOT SO BAD", 1240, 160, t, 13.30)
    return im


def sh_foundation(t, lt, s):
    im = bg("dark").copy()
    pic = cover_crop(photo("foundation_stone"), 1400, 780, 1.0 + 0.05 * lt / s["dur"], 0.62, 0.45)
    card(im, pic, W / 2, H / 2, 0.93 + 0.07 * eback(prog(lt, 0, 0.3)), eo(prog(lt, 0, 0.12)))
    tag(im, "FOUNDATION STONE · 2021", 290, 860, t, 16.40)
    return im


def fmt(n):
    return f"{n:,}"


def number(base, s, key, size, color, cx, y, alpha=1.0, scale=1.0):
    """Fixed-width digit cells so a counting number does not wobble."""
    f = F(key, size); cw = f.getlength("0")
    widths = [cw if c.isdigit() else f.getlength(c) for c in s]
    x = cx - sum(widths) * scale / 2
    for c, w in zip(s, widths):
        ci = text_img(c, key, size, color)
        paste(base, ci, x + (w - ci.width + 4) * scale / 2, y, alpha, scale); x += w * scale


def sh_cost(t, lt, s):
    a = np.array(bg("paper")); draw_rain(a, RAIN, t, ("far", "mid"))
    im = Image.fromarray(a); d = ImageDraw.Draw(im)
    text(im, "PROJECT COST", "mono", 36, GREY, W / 2, 250, eo(prog(t, 17.28, 0.2)), align="c", track=4)
    v = round(11200 * eexpo(prog(t, 17.42, 1.48)))
    number(im, "₹" + fmt(v), "dxb", 250, INK, W / 2, 320, eo(prog(t, 17.28, 0.12)))
    if t >= 18.94:
        p = eback(prog(t, 18.94, 0.28))
        text(im, "CRORE", "dxb", 150, RED, W / 2, 640, eo(prog(t, 18.94, 0.08)), 1.25 - 0.25 * p, align="c")
        b = eo(prog(t, 19.05, 0.35))
        d.rectangle([W / 2 - 300, 840, W / 2 - 300 + 600 * b, 852], fill=RED)
    a = np.array(im); draw_rain(a, RAIN, t, ("near",))
    return Image.fromarray(zoom_np(a, 1 + 0.035 * lt / s["dur"]))


def sh_inaug(t, lt, s):
    im = cover_crop(photo("inauguration"), W, H, 1.0 + 0.07 * lt / s["dur"], 0.55, 0.30)
    chip(im, "FINALLY OPEN", 120, 880, t, 21.84)
    return im


def sh_date(t, lt, s):
    im = bg("dark").copy()
    tile = Image.new("RGB", (560, 620), (250, 250, 248)); td = ImageDraw.Draw(tile)
    td.rectangle([0, 0, 560, 150], fill=RED)
    text(tile, "JUNE 2026", "mono", 56, (255, 255, 255), 280, 40, align="c", track=4)
    text(tile, "15", "dxb", 330, INK, 280, 170, align="c")
    f = eo(prog(lt, 0, 0.28))                        # page drops down from its top hinge
    tile_s = tile.resize((560, max(1, int(620 * f))), Image.BICUBIC)
    card(im, tile_s, W / 2, 160 + tile_s.height / 2, 1.0, 1.0, r=26)
    text(im, "OPENING DAY", "mono", 40, (200, 200, 200), W / 2, 830, eo(prog(t, 23.30, 0.25)), align="c", track=6)
    return im


def sh_boarding(t, lt, s):
    if "pipe" not in s:
        s["pipe"] = clip_pipe("assets/stock/px_3695994.mp4", 2.0)
    im = Image.fromarray(zoom_np(s["pipe"].read(), 1.0 + 0.05 * lt / s["dur"], 0.6, 0.5))
    return im


PAX_X = 760                                          # card content shifts left to make room for her inset


def pax_content(t):
    im = bg("paper").copy()
    text(im, "AROUND", "mono", 36, GREY, PAX_X, 270, eo(prog(t, 26.54, 0.2)), align="c", track=4)
    v = round(77000 * eexpo(prog(t, 26.90, 0.60)))     # locks on the spoken "...thousand" (27.48)
    pop = 0.06 * (1 - eback(prog(t, 27.50, 0.25))) if t >= 27.50 else 0
    number(im, fmt(v), "dxb", 230, INK, PAX_X, 340, eo(prog(t, 26.54, 0.12)), 1.0 + pop)
    text(im, "PASSENGERS IN JULY", "mono", 44, RED, PAX_X, 670, eo(prog(t, 27.98, 0.2)), align="c", track=4)
    text(im, "its first full month", "md", 40, GREY, PAX_X, 750, eo(prog(t, 28.20, 0.25)), align="c")
    return im


def sh_pax(t, lt, s):
    im = pax_content(t)
    p = eexpo(prog(lt, 0.02, 0.5))                   # her card slides in from the right
    cx, cy, w, h = CARD
    th_inset(im, t, (cx + (1 - p) * 820, cy, w, h), 1.45 + 0.10 * lt / s["dur"], 34)
    return im


def sh_th_expand(t, lt, s):
    """Her card grows out of the passenger slide to full frame while the camera pulls back."""
    D = 0.36
    z = 1.55 + (1.08 - 1.55) * eo(lt / s["dur"])
    if lt >= D:
        return Image.fromarray(th_crop(t, W, H, z))
    u = eio(lt / D)
    im = pax_content(t)
    th_inset(im, t, lerp_rect(CARD, FULL, u), z, 34 * (1 - u), shade=False)
    return im


sh_th_expand.is_th = True


def sh_capacity(t, lt, s):
    im = bg("paper").copy(); d = ImageDraw.Draw(im)
    text(im, "BUILT TO HANDLE", "mono", 34, GREY, PAX_X, 150, eo(prog(t, 30.30, 0.2)), align="c", track=4)
    p = eback(prog(t, 30.34, 0.3))
    text(im, "1.2 CRORE", "dxb", 160, INK, PAX_X, 200, eo(prog(t, 30.34, 0.1)), 0.9 + 0.1 * p, align="c")
    text(im, "passengers a year", "md", 46, GREY, PAX_X, 400, eo(prog(t, 31.64, 0.25)), align="c")
    x0, bw = 170, 1000
    for i, (lab, val, frac, col, t0, d0) in enumerate((
            ("CAPACITY PER MONTH", "~10 LAKH", 1.0, (176, 174, 166), 31.95, 0.45),
            ("JULY 2026, ACTUAL", "~77,000", 0.077, RED, 32.46, 0.25))):
        a = eo(prog(t, t0 - 0.1, 0.2))
        if a <= 0:
            continue
        y = 540 + i * 160
        text(im, lab, "mono", 30, GREY, x0, y, a, track=3)
        text(im, val, "b", 44, col if i else INK, x0 + bw, y - 10, a, align="r")
        g = eo(prog(t, t0, d0))
        d.rounded_rectangle([x0, y + 55, x0 + bw, y + 115], radius=12, fill=(232, 230, 224))
        if g > 0:
            d.rounded_rectangle([x0, y + 55, x0 + max(24, bw * frac * g), y + 115], radius=12, fill=col)
    text(im, "1.2 crore ÷ 12 months", "monom", 30, (105, 105, 105), x0, 890, eo(prog(t, 32.0, 0.3)))
    D = 0.36                                         # full-frame her shrinks back into the card
    z = 1.50 + 0.10 * lt / s["dur"] + (0.20 if t >= 32.86 else 0)   # punch-in hides the 32.86 pause cut
    if lt < D:
        u = eio(lt / D)
        th_inset(im, t, lerp_rect(FULL, CARD, u), 1.08 + (z - 1.08) * u, 34 * u, shade=u > 0.99)
    else:
        th_inset(im, t, CARD, z, 34)
    return Image.fromarray(zoom_np(np.asarray(im), 1 + 0.03 * eio(lt / s["dur"]), 0.5, 0.45))


def sh_warning(t, lt, s):
    im = bg("blue").copy()
    panel = Image.new("RGB", (1240, 560), (252, 251, 248)); pd = ImageDraw.Draw(panel)
    text(panel, "THE OPERATOR", "mono", 30, GREY, 70, 60, track=4)
    text(panel, "Yamuna International Airport", "b", 60, INK, 70, 120)
    text(panel, "Pvt. Ltd.  ·  Noida International Airport", "md", 40, GREY, 70, 210)
    pd.line([(70, 300), (1170, 300)], fill=(225, 223, 218), width=3)
    text(panel, "Outlook on passenger growth", "md", 40, INK, 70, 340)
    p = eo(prog(lt, 0, 0.32))
    card(im, panel, W / 2, H / 2 + (1 - p) * 120, 1.0, eo(prog(lt, 0, 0.12)), r=22)
    if t >= 34.46:                                   # red stamp on "warning"
        k = eo(prog(t, 34.46, 0.16))
        st = Image.new("RGBA", (520, 150), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([4, 4, 515, 145], radius=14, outline=(200, 32, 32, 255), width=10)
        stx = text_img("WARNING", "dxb", 100, (200, 32, 32))
        st.paste(stx, ((520 - stx.width) // 2, 14), stx)
        st = st.rotate(-8, resample=Image.BICUBIC, expand=True)
        paste(im, st, W / 2 + 300, H / 2 + 150, k, 1.6 - 0.6 * k, center=True)
    return Image.fromarray(zoom_np(np.asarray(im), 1 + 0.05 * eio(lt / s["dur"])))


def sh_crowd(t, lt, s):
    if "pipe" not in s:
        s["pipe"] = clip_pipe("assets/stock/px_3701058.mp4", 1.0)
    im = Image.fromarray(zoom_np(s["pipe"].read(), 1.02 + 0.05 * lt / s["dur"], 0.5, 0.5))
    tag(im, "THE OLD AIRPORT", 110, 900, t, 38.68)
    return im


def sh_empty(t, lt, s):
    if "pipe" not in s:
        s["pipe"] = clip_pipe("assets/stock/px_4919561.mp4", 3.0)
    # frame the empty seats only (the plane outside is a foreign airline), no label
    a = zoom_np(s["pipe"].read(), 2.05 + 0.08 * lt / s["dur"], 0.0, 1.0)
    y = np.linspace(0, 1, H, dtype=np.float32)
    m = np.clip((y - 0.22) / 0.16, 0, 1)[:, None, None]  # shallow focus: window and plane out of focus
    return Image.fromarray((a * m + cv2.GaussianBlur(a, (0, 0), 22) * (1 - m)).astype(np.uint8))


@lru_cache(None)
def cta_bg():
    a = _radial((40, 40, 44), (12, 12, 14), k=1.15).astype(np.float32)
    tex = cv2.GaussianBlur(np.random.default_rng(3).normal(0, 1, (H, W)).astype(np.float32), (0, 0), 2.2)
    return np.clip(a + tex[..., None] * 5, 0, 255).astype(np.uint8)


@lru_cache(None)
def folder_img(col, label):
    """Tabbed document folder (GrowthX chapter style): back panel + tab, paper peeking out, front panel."""
    w, h = 330, 270
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    dark = tuple(int(c * 0.72) for c in col)
    d.rounded_rectangle([0, 0, 130, 50], radius=12, fill=dark + (255,))
    d.rounded_rectangle([0, 26, w - 1, h - 1], radius=16, fill=dark + (255,))
    d.rounded_rectangle([22, 14, w - 26, h - 30], radius=6, fill=(246, 244, 238, 255))
    for j in range(4):
        d.rounded_rectangle([44, 34 + j * 14, 190 - j * 22, 40 + j * 14], radius=3, fill=(196, 194, 188, 255))
    d.rounded_rectangle([0, 70, w - 1, h - 1], radius=16, fill=col + (255,))
    text(im, label, "monom", 22, tuple(int(c * 0.42) for c in col), 22, 88, track=2)
    return im


CTA = [(41.96, (106, 142, 96), "01", "HOW FAR?", "the distance to Jewar"),
       (42.36, (66, 100, 214), "02", "THE CAB FARE", "what getting there costs"),
       (42.76, (226, 184, 52), "03", "HOW EARLY?", "when you leave home")]


def sh_cta(t, lt, s):
    """Question title card on the downbeat, then the three things the viewer checked slide in as chapters."""
    a = cta_bg().copy()
    for i, (t0, col, num, title, sub) in enumerate(CTA):   # folders: slide in from the right with motion blur
        p = eexpo(prog(t, t0, 0.45))
        if p <= 0:
            continue
        fi = folder_img(col, num); cx = 560 + 400 * i + (1 - p) * 1100
        f = np.array(fi); vx = 1100 * (1 - eexpo(prog(t + 1 / FPS, t0, 0.45))) - 1100 * (1 - p)
        L = int(min(60, abs(vx) * 0.5))
        if L > 2:
            f = cv2.blur(f, (L, 1))
        pil = Image.fromarray(a); s_, pad = shadow(fi.width, fi.height, 16, 26, 160)
        paste(pil, s_, cx - fi.width / 2 - pad, 600 - fi.height / 2 - pad + 16, p)
        paste(pil, Image.fromarray(f), cx - fi.width / 2, 600 - fi.height / 2)
        k = eo(prog(t, t0 + 0.18, 0.25))
        text(pil, title, "dxb", 46, (255, 255, 255), 560 + 400 * i, 770 + (1 - k) * 20, k, align="c")
        text(pil, sub, "md", 28, (160, 160, 160), 560 + 400 * i, 832 + (1 - k) * 20, k, align="c")
        a = np.array(pil)
    im = Image.fromarray(a)
    pin = eexpo(prog(t, 41.36, 0.30)); lift = eio(prog(t, 41.80, 0.45))
    sc = (1.14 - 0.14 * pin) * (1 - 0.42 * lift); al = eo(prog(t, 41.36, 0.10))
    y = 360 - 250 * lift
    text(im, "WHY IS JEWAR", "dxb", 150, (255, 255, 255), W / 2, y, al, sc, align="c")
    text(im, "STRUGGLING?", "dxb", 150, YEL, W / 2, y + 170 * sc, al, sc, align="c")
    z = 1 + 0.025 * eio(prog(t, 43.78, 0.5))          # last downbeat: a small push to finish
    return Image.fromarray(zoom_np(np.asarray(im), z))


def sh_black(t, lt, s):
    return Image.new("RGB", (W, H), (0, 0, 0))


WHITE = (255, 255, 255)
SHOTS = [  # (start, end, renderer, watermark: w white / n navy / None)
    (0.00, 1.12, sh_laptop, "w"),
    (1.12, 2.98, sh_search, "w"),
    (2.98, 4.84, sh_results, "w"),
    (4.84, 6.72, sh_plane, "w"),
    (6.72, 8.46, sh_map, "w"),
    (8.46, 9.66, sh_traffic, "w"),
    (9.66, 11.50, sh_clock, "w"),
    (11.50, 12.40, th_shot(((11.50, 12.40, 1.42, 1.10, "io"),)), "w"),          # pull back on "flying from Delhi"
    (12.40, 14.00, sh_delhi, "w"),
    (14.00, 16.20, th_shot(((14.00, 15.56, 1.16, 1.28, "io"), (15.56, 15.70, 1.28, 1.55, "o"),
                            (15.70, 16.20, 1.55, 1.60, "l")), words=(               # slow push, punch on "BIG"
        ("SMALL", "dxb", 100, WHITE, 110, 14.24, 360, "l"), ("DECISION", "dxb", 100, WHITE, 110, 14.56, 470, "l"),
        ("BIG", "dxb", 100, WHITE, 1810, 15.62, 360, "r"),
        ("PROBLEM", "dxb", 92, WHITE, 1810, 15.78, 490, "r", (200, 36, 36)))), "w"),
    (16.20, 17.38, sh_foundation, "w"),
    (17.38, 20.40, sh_cost, "n"),
    (20.40, 23.00, sh_inaug, "w"),
    (23.00, 24.42, sh_date, "w"),
    (24.42, 26.62, sh_boarding, "n"),
    (26.62, 29.08, sh_pax, "n"),
    (29.08, 30.40, sh_th_expand, "w"),
    (30.40, 33.06, sh_capacity, "n"),
    (33.06, 35.08, sh_warning, "w"),
    (35.08, 37.04, th_shot(((35.08, 37.04, 1.30, 1.46, "io"),), words=(
        ("SLOWER", "dxb", 150, WHITE, W / 2, 35.86, 400, "c", (200, 36, 36)),
        ("THAN EXPECTED", "dxb", 120, WHITE, W / 2, 36.16, 620, "c")),
        tags=(("GROWTH", W / 2, 290, 35.12, "c"),), fx_out=0.5, blur=True), "w"),
    (37.04, 39.20, sh_crowd, "n"),
    (39.20, 40.00, sh_empty, "n"),
    (40.00, 41.36, th_shot(((40.00, 40.56, 1.10, 1.28, "io"), (40.56, 40.68, 1.28, 1.50, "o"),
                            (40.68, 41.36, 1.50, 1.56, "l")), words=(               # push, punch on "waiting"
        ("BRAND-NEW", "dxb", 88, WHITE, 110, 40.00, 380, "l"), ("ONE", "dxb", 88, WHITE, 110, 40.26, 485, "l"),
        ("WAITING", "dxb", 88, WHITE, 1810, 40.58, 380, "r", (200, 36, 36)),
        ("FOR THEM?", "dxb", 88, WHITE, 1810, 41.07, 500, "r"))), "w"),
    (41.36, END, sh_cta, "w"),                                                    # end card on the music downbeat
]
ZOOM_CUTS = (11.50, 20.40, 37.04, 41.36)


@lru_cache(None)
def watermark(col):
    im = Image.open("assets/brand/SD_watermark_white.png").convert("RGBA")
    im = im.crop(im.getbbox()); im = im.resize((round(im.width * 84 / im.height), 84), Image.LANCZOS)
    pad = 16
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    if col == "w":                                   # soft dark halo keeps it visible on bright skies
        a = Image.new("L", out.size, 0); a.paste(im.getchannel("A").point(lambda v: int(v * 0.8)), (pad, pad))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 255)); sh.putalpha(a.filter(ImageFilter.GaussianBlur(5)))
        out = Image.alpha_composite(out, sh)
    mk = Image.new("RGBA", im.size, (NAVY if col == "n" else WHITE) + (0,))
    mk.putalpha(im.getchannel("A").point(lambda v: int(v * 0.6)))
    out.alpha_composite(mk, (pad, pad))
    return out, pad


GRAIN = [np.clip(np.random.default_rng(i).normal(0, 3.2, (H, W)), -127, 127).astype(np.int8)[..., None] for i in range(6)]


def zoom_blur(a, s):
    z = 1 + 0.10 * s
    acc = sum(zoom_np(a, z * (1 - 0.025 * i)).astype(np.float32) for i in range(4)) / 4
    return np.clip(acc * (1 + 0.12 * s), 0, 255).astype(np.uint8)


STATE = {}


def render(n):
    t = n / FPS
    i = next(k for k, sh in enumerate(SHOTS) if sh[0] <= t + 1e-6 < sh[1])
    a, b, fn, wm = SHOTS[i]
    s = STATE.setdefault(i, {"dur": b - a})
    lead = 0 if getattr(fn, "is_th", False) else 0.08   # card entrances start 2 frames in: no blank first frame
    img = fn(t, t - a + lead, s)
    arr = np.asarray(img.convert("RGB"))
    for c in ZOOM_CUTS:
        d = round((t - c) * FPS)
        if -3 <= d <= 2:
            arr = zoom_blur(arr, (d + 4) / 3 if d < 0 else (3 - d) / 3)
    arr = np.clip(arr.astype(np.int16) + GRAIN[n % 6], 0, 255).astype(np.uint8)
    if wm:                                           # after the zoom transitions, so it never smears
        mk, pad = watermark(wm); img = Image.fromarray(arr)
        img.paste(mk, (W - 40 - mk.width + pad, 40 - pad), mk); arr = np.asarray(img)
    for k in [k for k in STATE if k < i]:            # close finished shots' clip readers
        for key in [key for key, v in STATE[k].items() if isinstance(v, Pipe)]:
            STATE[k].pop(key).close()
    return arr


def main():
    if "--stills" in sys.argv:
        os.makedirs("work/stills", exist_ok=True)
        for ts in sorted(float(x) for x in sys.argv[sys.argv.index("--stills") + 1].split(",")):
            n = round(ts * FPS)
            cv2.imwrite(f"work/stills/{ts:05.2f}.jpg", cv2.cvtColor(cv2.resize(render(n), (960, 540)), cv2.COLOR_RGB2BGR))
        return
    N = round(END * FPS)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                            "-pix_fmt", "yuv420p", "work/video.mp4"], stdin=subprocess.PIPE)
    import gc, time
    for n in range(N):
        for tries in range(8):                       # this PC runs near its commit limit: retry a frame after freeing
            try:
                fr = render(n); break
            except MemoryError:
                gc.collect(); time.sleep(3)
                print(f"frame {n}: out of memory, retry {tries + 1}", flush=True)
        else:
            raise MemoryError(f"frame {n} failed 8 times")
        enc.stdin.write(fr.tobytes())
        if n % 50 == 0:
            print(f"{n}/{N}", flush=True)
    enc.stdin.close(); enc.wait()
    print("done", N, "frames")


if __name__ == "__main__":
    main()
