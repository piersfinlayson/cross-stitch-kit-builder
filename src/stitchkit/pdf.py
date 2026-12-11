import math
from importlib import resources

import numpy as np
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .kit import Kit, by_number

PAGE_W, PAGE_H = A4
MARGIN = 12 * mm
CELL = 3 * mm
CHART_COLS, CHART_ROWS = 60, 80
ROW_H = 6.5 * mm
SYMBOL_FONT = "DejaVuSans-Bold"

pdfmetrics.registerFont(TTFont(SYMBOL_FONT, str(
    resources.files("stitchkit").joinpath(f"data/fonts/{SYMBOL_FONT}.ttf"))))


def preview(grid: np.ndarray, kit: Kit) -> Image.Image:
    h, w = grid.shape
    px = max(4, min(14, 2000 // max(w, h)))
    img = Image.new("RGB", (w * px, h * px))
    draw = ImageDraw.Draw(img)
    width = max(1, px // 4)
    for y in range(h):
        for x in range(w):
            c = kit.lines[grid[y, x]].floss.rgb
            shade = tuple(int(v * 0.8) for v in c)
            x0, y0, x1, y1 = x * px, y * px, (x + 1) * px - 1, (y + 1) * px - 1
            draw.rectangle((x0, y0, x1, y1), fill=c)
            draw.line((x0, y0, x1, y1), fill=shade, width=width)
            draw.line((x0, y1, x1, y0), fill=shade, width=width)
    return img


def ink(rgb) -> tuple[float, float, float]:
    r, g, b = rgb
    return (0, 0, 0) if 0.299 * r + 0.587 * g + 0.114 * b > 140 else (1, 1, 1)


def money(v: float | None) -> str:
    return "-" if v is None else f"£{v:.2f}"


def heading(c: Canvas, text: str, sub: str = ""):
    c.setFont("Helvetica-Bold", 16)
    c.drawString(MARGIN, PAGE_H - MARGIN - 6 * mm, text)
    if sub:
        c.setFont("Helvetica", 9)
        c.drawString(MARGIN, PAGE_H - MARGIN - 11 * mm, sub)


def cover(c: Canvas, grid: np.ndarray, kit: Kit, title: str):
    heading(c, title or "Cross stitch pattern")
    box_w, box_h = PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN - 70 * mm
    img = preview(grid, kit)
    scale = min(box_w / img.width, box_h / img.height)
    iw, ih = img.width * scale, img.height * scale
    top = PAGE_H - MARGIN - 14 * mm
    c.drawImage(ImageReader(img), (PAGE_W - iw) / 2, top - ih, iw, ih)
    rows = [
        ("Design", f"{kit.width} \u00d7 {kit.height} stitches"),
        ("Finished size", f"{kit.design_cm[0]:.1f} \u00d7 {kit.design_cm[1]:.1f} cm"),
        ("Fabric", f"{kit.count}-count white Aida"),
        ("Thread", f"DMC stranded cotton, {kit.strands} strand{'s' if kit.strands > 1 else ''}"),
        ("Colours", str(len(kit.lines))),
        ("Stitches", f"{sum(l.stitches for l in kit.lines):,}"),
    ]
    y = top - ih - 10 * mm
    for label, value in rows:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(MARGIN, y, label)
        c.setFont("Helvetica", 10)
        c.drawString(MARGIN + 32 * mm, y, value)
        y -= 6 * mm
    c.showPage()


def table(c: Canvas, title: str, sub: str, cols: list[float], header: list[str]):
    """Draw a heading and column headers, returning the y of the first row."""
    heading(c, title, sub)
    y = PAGE_H - MARGIN - 20 * mm
    c.setFont("Helvetica-Bold", 9)
    for x, t in zip(cols, header):
        c.drawString(x, y, t)
    return y - ROW_H


def cells(c: Canvas, y: float, cols: list[float], values: list[str], bold=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
    for x, t in zip(cols, values):
        if t:
            c.drawString(x, y, t)


def swatch(c: Canvas, x: float, y: float, rgb, symbol: str = ""):
    c.setFillColorRGB(*(v / 255 for v in rgb))
    c.setStrokeColorRGB(0.5, 0.5, 0.5)
    c.rect(x, y - 1.5 * mm, 6 * mm, 5 * mm, fill=1)
    if symbol:
        c.setFillColorRGB(*ink(rgb))
        c.setFont(SYMBOL_FONT, 9)
        c.drawCentredString(x + 3 * mm, y, symbol)
    c.setFillColorRGB(0, 0, 0)


def key(c: Canvas, kit: Kit):
    cols = [MARGIN, MARGIN + 16 * mm, MARGIN + 32 * mm]
    header = ["Symbol", "DMC", "Name"]
    y = table(c, "Key", "", cols, header)
    for l in sorted(kit.lines, key=by_number):
        if y < MARGIN:
            c.showPage()
            y = table(c, "Key", "", cols, header)
        swatch(c, cols[0], y, l.floss.rgb, l.symbol)
        cells(c, y, cols[1:], [l.floss.number, l.floss.name])
        y -= ROW_H
    c.showPage()


def bom(c: Canvas, kit: Kit):
    cols = [MARGIN, MARGIN + 10 * mm, MARGIN + 26 * mm, MARGIN + 110 * mm,
            MARGIN + 130 * mm, MARGIN + 155 * mm]
    header = ["", "DMC", "Name", "Qty", "Each", "Cost"]
    sub = f"Prices from {kit.prices['shop']}, updated {kit.prices['updated']}"
    y = table(c, "Bill of materials", sub, cols, header)
    for l in sorted(kit.lines, key=by_number):
        if y < MARGIN + 30 * mm:
            c.showPage()
            y = table(c, "Bill of materials", sub, cols, header)
        swatch(c, cols[0], y, l.floss.rgb)
        cells(c, y, cols[1:], [l.floss.number, l.floss.name, str(l.skeins),
                               money(kit.prices["skein"]), money(l.cost)])
        y -= ROW_H
    w, h = kit.fabric_cm
    if kit.piece:
        fabric = f"{kit.count}-count white Aida, {kit.piece['width_cm']} \u00d7 {kit.piece['height_cm']} cm"
    else:
        fabric = f"{kit.count}-count white Aida, at least {w:.0f} \u00d7 {h:.0f} cm"
    cells(c, y, cols[1:], ["", fabric, "1", money(kit.fabric_cost), money(kit.fabric_cost)])
    y -= ROW_H
    cells(c, y, cols[1:], ["", "Total", "", "", money(kit.total)], bold=True)
    y -= 2 * ROW_H
    cells(c, y, cols[1:], ["", f"Cut fabric to {w:.0f} \u00d7 {h:.0f} cm"])
    c.showPage()


def chart_pages(c: Canvas, grid: np.ndarray, kit: Kit, title: str):
    h, w = grid.shape
    across, down = math.ceil(w / CHART_COLS), math.ceil(h / CHART_ROWS)
    total = across * down
    cx, cy = w // 2, h // 2
    for pr in range(down):
        for pc in range(across):
            x0, y0 = pc * CHART_COLS, pr * CHART_ROWS
            x1, y1 = min(w, x0 + CHART_COLS), min(h, y0 + CHART_ROWS)
            n = pr * across + pc + 1
            heading(c, title or "Cross stitch pattern",
                    f"Chart page {n} of {total}: columns {x0 + 1}-{x1}, rows {y0 + 1}-{y1}")
            left = MARGIN + 8 * mm
            top = PAGE_H - MARGIN - 22 * mm
            c.setFont(SYMBOL_FONT, 5.5)
            for y in range(y0, y1):
                for x in range(x0, x1):
                    l = kit.lines[grid[y, x]]
                    px, py = left + (x - x0) * CELL, top - (y - y0 + 1) * CELL
                    c.setFillColorRGB(*(v / 255 for v in l.floss.rgb))
                    c.rect(px, py, CELL, CELL, stroke=0, fill=1)
                    c.setFillColorRGB(*ink(l.floss.rgb))
                    c.drawCentredString(px + CELL / 2, py + 0.9 * mm, l.symbol)
            grid_lines(c, left, top, x0, y0, x1, y1)
            centre_marks(c, left, top, x0, y0, x1, y1, cx, cy)
            c.showPage()


def grid_lines(c, left, top, x0, y0, x1, y1):
    right = left + (x1 - x0) * CELL
    bottom = top - (y1 - y0) * CELL
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 6)
    for x in range(x0, x1 + 1):
        bold = x % 10 == 0 or x in (x0, x1)
        c.setStrokeColorRGB(*((0, 0, 0) if bold else (0.55, 0.55, 0.55)))
        c.setLineWidth(0.8 if bold else 0.2)
        px = left + (x - x0) * CELL
        c.line(px, top, px, bottom)
        if x % 10 == 0 and x > 0:
            c.drawCentredString(px, top + 1.5 * mm, str(x))
    for y in range(y0, y1 + 1):
        bold = y % 10 == 0 or y in (y0, y1)
        c.setStrokeColorRGB(*((0, 0, 0) if bold else (0.55, 0.55, 0.55)))
        c.setLineWidth(0.8 if bold else 0.2)
        py = top - (y - y0) * CELL
        c.line(left, py, right, py)
        if y % 10 == 0 and y > 0:
            c.drawRightString(left - 1.5 * mm, py - 0.7 * mm, str(y))


def centre_marks(c, left, top, x0, y0, x1, y1, cx, cy):
    c.setFillColorRGB(0.8, 0, 0)
    s = 2 * mm
    right = left + (x1 - x0) * CELL
    bottom = top - (y1 - y0) * CELL

    def tri(points):
        p = c.beginPath()
        p.moveTo(*points[0])
        for pt in points[1:]:
            p.lineTo(*pt)
        p.close()
        c.drawPath(p, stroke=0, fill=1)

    if x0 <= cx < x1 or cx == x1:
        px = left + (cx - x0) * CELL
        tri([(px, top + 0.3 * mm), (px - s / 2, top + s), (px + s / 2, top + s)])
        tri([(px, bottom - 0.3 * mm), (px - s / 2, bottom - s), (px + s / 2, bottom - s)])
    if y0 <= cy < y1 or cy == y1:
        py = top - (cy - y0) * CELL
        tri([(left - 0.3 * mm, py), (left - s, py + s / 2), (left - s, py - s / 2)])
        tri([(right + 0.3 * mm, py), (right + s, py + s / 2), (right + s, py - s / 2)])
    c.setFillColorRGB(0, 0, 0)


def write_pattern(path: str, grid: np.ndarray, kit: Kit, title: str):
    c = Canvas(path, pagesize=A4)
    c.setTitle(title or "Cross stitch pattern")
    cover(c, grid, kit, title)
    key(c, kit)
    chart_pages(c, grid, kit, title)
    c.save()


def write_bom(path: str, kit: Kit, title: str):
    c = Canvas(path, pagesize=A4)
    c.setTitle(f"{title or 'Cross stitch pattern'}: bill of materials")
    bom(c, kit)
    c.save()
