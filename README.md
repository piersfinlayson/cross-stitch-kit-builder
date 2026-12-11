# cross-stitch-kit-builder

Creates a cross-stitch pattern and shopping list from a supplied image.

```bash
uv run stitchkit https://upload.wikimedia.org/wikipedia/commons/a/a5/Tsunami_by_hokusai_19th_century.jpg --width 30cm --title "The Great Wave off Kanagawa"
```

Run `uv run stitchkit --help` to see the options.

## Example output

![Cover](docs/cover.png)

![Chart](docs/chart.png)

![Bill of materials](docs/bom.png)

## Prices

Prices are stored in `src/stitchkit/data/prices.toml` and will require updating from time to time.

## Credits

Colour data: craft-color-codes by MakeBead (https://makebead.com), CC BY 4.0.

Symbol font: DejaVu Sans Bold (https://dejavu-fonts.github.io), Bitstream Vera licence. See `src/stitchkit/data/fonts/LICENSE-DejaVu`.
