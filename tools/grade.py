"""Talking-head grade: bright and clean, neon walls tamed a little, skin kept, gentle contrast.

grade(img) takes/returns uint8 RGB HxWx3. Used by the compositor on every talking-head frame.
Run directly to grade one still: python tools/grade.py in.jpg out.jpg
"""
import sys
import cv2
import numpy as np

_cache = {}


def _vignette(h, w, cx=0.52, cy=0.36, rx=0.45, ry=0.75, floor=0.84):
    """Soft ellipse: 1.0 on the presenter (face/torso), falling to `floor` at the frame edges."""
    cx, cy = round(cx, 2), round(cy, 2)              # animated zooms move the face every frame: bound the cache
    key = (h, w, cx, cy, rx, ry, floor)
    if key not in _cache:
        if len(_cache) > 12:
            _cache.clear()
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((x / w - cx) / rx) ** 2 + ((y / h - cy) / ry) ** 2)
        m = np.clip(1.0 - np.clip(d - 0.6, 0, None) / 0.8, 0, 1)
        m = m * m * (3 - 2 * m)
        _cache[key] = (floor + (1 - floor) * m)[..., None]
    return _cache[key]


def grade(rgb, cx=0.52, cy=0.36):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    hue = hsv[..., 0] * 360.0 / 256.0
    sat = hsv[..., 1]

    # hue-selective saturation: skin (8-38 deg) kept, neon yellow and blue walls calmed slightly
    keep = np.full(hue.shape, 0.90, np.float32)
    skin = np.clip(1 - np.abs(hue - 23) / 16, 0, 1)
    keep = keep + 0.10 * skin
    yellow = np.clip(1 - np.abs(hue - 52) / 16, 0, 1)
    blue = np.clip(1 - np.abs(hue - 215) / 45, 0, 1)
    keep = keep - 0.14 * yellow - 0.12 * blue
    hsv[..., 1] = sat * np.clip(keep, 0.5, 1)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB_FULL).astype(np.float32) / 255.0

    # gentle S-curve around mid grey (keeps overall brightness), then a soft knee for the white desk
    out = np.clip(out, 0, 1)
    out = out + 0.30 * (out * out * (3 - 2 * out) - out)
    knee = 0.86
    hi = out > knee
    out[hi] = knee + (1 - knee) * np.tanh((out[hi] - knee) / (1 - knee))

    # light vignette to pull the eye to her
    out *= _vignette(rgb.shape[0], rgb.shape[1], cx, cy)
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == "__main__":
    img = cv2.cvtColor(cv2.imread(sys.argv[1]), cv2.COLOR_BGR2RGB)
    cv2.imwrite(sys.argv[2], cv2.cvtColor(grade(img), cv2.COLOR_RGB2BGR))
