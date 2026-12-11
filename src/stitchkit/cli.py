import argparse
import csv
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import kit as kitmod
from . import palette, pdf


def width_arg(text: str) -> tuple[float, str]:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(cm)?", text.strip())
    if not m:
        raise argparse.ArgumentTypeError("use a number of stitches, e.g. 120, or cm, e.g. 20cm")
    return float(m.group(1)), m.group(2) or "stitches"


def main():
    p = argparse.ArgumentParser(
        prog="stitchkit",
        description="Make a cross-stitch pattern PDF and shopping list from an image.")
    p.add_argument("image", help="image file or http(s) URL")
    p.add_argument("--width", type=width_arg, required=True,
                   help="design width in stitches (120) or cm (20cm)")
    p.add_argument("--count", type=int, default=11,
                   help="fabric count in stitches per inch (default 11)")
    p.add_argument("--strands", type=int, default=2,
                   help="strands per stitch (default 2)")
    p.add_argument("--colours", type=int, default=24,
                   help="maximum number of DMC colours (default 24)")
    p.add_argument("--wastage", type=float, default=20,
                   help="extra thread in percent (default 20)")
    p.add_argument("--border", type=float, default=7.5,
                   help="fabric border on each side in cm (default 7.5)")
    p.add_argument("--title", default="", help="title for the cover and chart pages")
    p.add_argument("-o", dest="output",
                   help="output name without extension (default: the image's name)")
    a = p.parse_args()

    value, unit = a.width
    stitches = round(value / 2.54 * a.count) if unit == "cm" else int(value)
    if stitches < 10:
        p.error(f"--width is {stitches} stitches. Use at least 10.")

    img = palette.load_image(a.image, stitches)
    grid, flosses = palette.quantise(img, palette.load_dmc(), a.colours)
    kit = kitmod.build(grid, flosses, a.count, a.strands, a.wastage, a.border)

    name = unquote(urlparse(a.image).path) if palette.is_url(a.image) else a.image
    out = Path(a.output or Path(name).stem)
    pdf.write_pattern(str(out.with_suffix(".pdf")), grid, kit, a.title)
    pdf.write_bom(str(out.parent / f"{out.name}-bom.pdf"), kit, a.title)
    with open(out.with_suffix(".csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["DMC", "Name", "Skeins"])
        for l in sorted(kit.lines, key=kitmod.by_number):
            w.writerow([l.floss.number, l.floss.name, l.skeins])
    print(f"{out.with_suffix('.pdf')}: {kit.width} x {kit.height} stitches, "
          f"{len(kit.lines)} colours, {sum(l.skeins for l in kit.lines)} skeins, "
          f"about £{kit.total:.2f}")


if __name__ == "__main__":
    main()
