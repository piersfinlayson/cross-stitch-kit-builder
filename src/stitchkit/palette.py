import csv
import io
import urllib.error
import urllib.request
from dataclasses import dataclass
from importlib import resources

import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

CHROMA_WEIGHT = 7


@dataclass
class Floss:
    number: str
    name: str
    rgb: tuple[int, int, int]


def load_dmc() -> list[Floss]:
    text = resources.files("stitchkit").joinpath("data/dmc.csv").read_text()
    return [
        Floss(r["number"], r["name"], (int(r["r"]), int(r["g"]), int(r["b"])))
        for r in csv.DictReader(text.splitlines())
    ]


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


def delta_e2000(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """CIEDE2000 distance between every row of a (N,3) and every row of b (M,3)."""
    L1, a1, b1 = (a[:, None, i] for i in range(3))
    L2, a2, b2 = (b[None, :, i] for i in range(3))
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cm7 = ((C1 + C2) / 2) ** 7
    G = 0.5 * (1 - np.sqrt(Cm7 / (Cm7 + 25.0 ** 7)))
    a1p, a2p = a1 * (1 + G), a2 * (1 + G)
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dLp, dCp = L2 - L1, C2p - C1p
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(C1p * C2p == 0, 0, dh)
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lm, Cmp = (L1 + L2) / 2, (C1p + C2p) / 2
    hs = h1p + h2p
    hm = np.where(np.abs(h1p - h2p) > 180,
                  np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2), hs / 2)
    hm = np.where(C1p * C2p == 0, hs, hm)
    T = (1 - 0.17 * np.cos(np.radians(hm - 30)) + 0.24 * np.cos(np.radians(2 * hm))
         + 0.32 * np.cos(np.radians(3 * hm + 6)) - 0.20 * np.cos(np.radians(4 * hm - 63)))
    SL = 1 + 0.015 * (Lm - 50) ** 2 / np.sqrt(20 + (Lm - 50) ** 2)
    SC = 1 + 0.045 * Cmp
    SH = 1 + 0.015 * Cmp * T
    Cm7p = Cmp ** 7
    RT = (-2 * np.sqrt(Cm7p / (Cm7p + 25.0 ** 7))
          * np.sin(np.radians(60 * np.exp(-(((hm - 275) / 25) ** 2)))))
    return np.sqrt((dLp / SL) ** 2 + (dCp / SC) ** 2 + (dHp / SH) ** 2
                   + RT * (dCp / SC) * (dHp / SH))


def kmeans(x: np.ndarray, weight: np.ndarray, k: int, iterations: int = 25,
           seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    centres = [x[rng.choice(len(x), p=weight / weight.sum())]]
    for _ in range(1, k):
        d = np.min(((x[:, None] - np.array(centres)[None]) ** 2).sum(-1), axis=1) * weight
        if d.sum() == 0:
            break
        centres.append(x[rng.choice(len(x), p=d / d.sum())])
    centres = np.array(centres)
    for _ in range(iterations):
        label = ((x[:, None] - centres[None]) ** 2).sum(-1).argmin(1)
        moved = centres.copy()
        for i in range(len(centres)):
            m = label == i
            if m.any():
                moved[i] = np.average(x[m], axis=0, weights=weight[m])
        if np.allclose(moved, centres):
            break
        centres = moved
    return centres


def is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


def load_image(source: str, width: int) -> Image.Image:
    if is_url(source):
        request = urllib.request.Request(source, headers={"User-Agent": "stitchkit/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                source = io.BytesIO(r.read())
        except urllib.error.URLError as e:
            raise SystemExit(f"Can't download {source}: {e}")
    img = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
    height = max(1, round(width * img.height / img.width))
    return img.resize((width, height), Image.Resampling.LANCZOS)


def quantise(img: Image.Image, dmc: list[Floss], colours: int):
    """Return (grid of indices into the chosen floss list, chosen floss list)."""
    pixels = np.asarray(img).reshape(-1, 3)
    lab = rgb_to_lab(pixels)
    dmc_lab = rgb_to_lab(np.array([f.rgb for f in dmc]))
    # Weight saturated pixels more so small bright areas get their own thread.
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    weight = 1 + chroma / CHROMA_WEIGHT
    # Several groups can match the same DMC thread. Add groups until there are
    # --colours different threads.
    k = min(colours, len(np.unique(pixels, axis=0)))
    while True:
        chosen = sorted(set(delta_e2000(kmeans(lab, weight, k), dmc_lab).argmin(1)))
        if len(chosen) >= colours or k >= 2 * colours:
            break
        k += colours - len(chosen)
    if len(chosen) > colours:
        label = delta_e2000(lab, dmc_lab[chosen]).argmin(1)
        use = np.bincount(label, weights=weight, minlength=len(chosen))
        chosen = sorted(np.array(chosen)[np.argsort(-use)[:colours]])
    label = delta_e2000(lab, dmc_lab[chosen]).argmin(1)
    used = np.unique(label)
    remap = np.full(len(chosen), -1)
    remap[used] = np.arange(len(used))
    grid = remap[label].reshape(img.height, img.width)
    return grid, [dmc[chosen[i]] for i in used]
