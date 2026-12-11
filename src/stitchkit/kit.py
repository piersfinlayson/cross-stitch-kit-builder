import math
import tomllib
from dataclasses import dataclass
from importlib import resources

import numpy as np

from .palette import Floss

# Full stitches one skein covers with 2 strands, divided by fabric count. Measured at:
# https://lordlibidan.com/how-many-stitches-can-you-get-out-of-a-8m-skein/
STITCHES_PER_SKEIN_PER_COUNT = 125


@dataclass
class Line:
    floss: Floss
    symbol: str
    stitches: int
    skeins: int
    cost: float


@dataclass
class Kit:
    lines: list[Line]
    count: int
    strands: int
    width: int
    height: int
    design_cm: tuple[float, float]
    fabric_cm: tuple[float, float]
    piece: dict | None
    fabric_cost: float | None
    prices: dict

    @property
    def total(self) -> float:
        return sum(l.cost for l in self.lines) + (self.fabric_cost or 0)


def by_number(line: Line):
    n = line.floss.number
    return (n.isdigit(), int(n) if n.isdigit() else 0, n)


def load_prices() -> dict:
    return tomllib.loads(
        resources.files("stitchkit").joinpath("data/prices.toml").read_text())


def skeins(stitches: int, count: int, strands: int, wastage: float) -> int:
    per_skein = STITCHES_PER_SKEIN_PER_COUNT * count * 2 / strands
    return max(1, math.ceil(stitches * (1 + wastage / 100) / per_skein))


def choose_fabric(prices: dict, count: int, w_cm: float, h_cm: float):
    pieces = [p for p in prices.get("aida", []) if p["count"] == count]
    fits = [p for p in pieces
            if (p["width_cm"] >= w_cm and p["height_cm"] >= h_cm)
            or (p["width_cm"] >= h_cm and p["height_cm"] >= w_cm)]
    if not fits:
        return None, None
    p = min(fits, key=lambda p: p["price"])
    return p, p["price"]


SYMBOLS = list("■□▲△●○◆◇★☆▼▽♥♡✚✖♠♣◀▶◐◑▣◎⊕⊗⊞⊠✓✗♪☺✿❖⬢✦✱☼"
               "ABCDEFGHJKLMNPRSTUVWXYZ23456789")


def build(grid: np.ndarray, flosses: list[Floss], count: int, strands: int,
          wastage: float, border_cm: float) -> Kit:
    prices = load_prices()
    counts = np.bincount(grid.ravel(), minlength=len(flosses))
    by_use = sorted(range(len(flosses)), key=lambda i: -counts[i])
    if len(flosses) > len(SYMBOLS):
        raise SystemExit(f"at most {len(SYMBOLS)} colours are supported")
    lines = [None] * len(flosses)
    for rank, i in enumerate(by_use):
        n = skeins(int(counts[i]), count, strands, wastage)
        lines[i] = Line(flosses[i], SYMBOLS[rank], int(counts[i]), n,
                        n * prices["skein"])
    h, w = grid.shape
    design = (w / count * 2.54, h / count * 2.54)
    fabric_cm = (design[0] + 2 * border_cm, design[1] + 2 * border_cm)
    piece, fabric_cost = choose_fabric(prices, count, *fabric_cm)
    return Kit(lines, count, strands, w, h, design, fabric_cm, piece, fabric_cost, prices)
