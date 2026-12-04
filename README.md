# Halftone3D

Convert a photograph into a square halftone, split it into printable tiles, and
generate OpenSCAD source and STL meshes. Python/Pillow calculate the geometry;
the OpenSCAD command-line application evaluates it and exports each mesh.

## Setup

Requires Python 3.10+ and the `openscad` executable on PATH. On Ubuntu/WSL:

```sh
sudo apt install openscad python3-venv
python3 -m venv venv
. venv/bin/activate
python -m pip install -r requirements.txt
```

## Generate a run

```sh
python image2scad.py /path/to/photo.jpg outputs/first-run
```

The second argument is now a **new output directory**, not an output SCAD
filename. The old output-filename argument was ignored. Existing directories
are rejected, including empty ones, to prevent overwrites and stale tiles from
different runs mixing together. Choose a new directory for every run.

Each run contains `grayscale.jpg`, `sampled.png`, `halftone.svg`, and matching
`tile_<column>_<row>.scad` / `.stl` pairs. Tile coordinates start at the image's
top left. SVG is a preview output, not an input to OpenSCAD. Its viewBox matches
the model numerically, but SVG dimensions are display units rather than a
physical-scale printing specification.

```sh
python image2scad.py photo.jpg outputs/shorter-relief --max-column-height 2
python image2scad.py --help
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--width` | 120 | Sample width in pixels |
| `--height` | 95 | Sample height in pixels |
| `--pixel-size` | 7 | Cell spacing in mm |
| `--base-thickness` | 0.6 | Substrate thickness in mm |
| `--max-column-height` | Pixel size | Height scale in mm, independent of footprint |

The resize uses the exact requested dimensions; choose dimensions with your
image's aspect ratio to avoid stretching. Each tile retains a 30-by-30-cell
base, including partial edge tiles. Defaults produce sixteen 210 mm square
bases, with only five occupied image rows in the last tile row. This padding
policy preserves the original geometry.

Tone mapping also preserves the original behavior: darkness is `(260-gray)/265`,
samples at or below 0.15 are omitted, and square side length is darkness times
cell spacing. Area therefore varies quadratically, not linearly, with darkness.
Height is darkness times the height scale. With defaults, features are cubes;
changing the height scale produces square columns without changing the preview.

The command stops on the first renderer failure and returns a nonzero status.
Partial artifacts remain in the new output directory for diagnosis and are not
a completed run. A successful exit requires a nonempty STL for every tile.

## Printing

Configure the white-to-black filament change in your slicer at the top of the
base. A 0.6 mm base is three layers at a uniform 0.2 mm layer height. STL files
contain geometry, not filament-change instructions. Inspect the slicer preview
and check dimensions against your printer before printing. Assemble tiles using
their filename coordinates; assembly is not generated automatically.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use temporary synthetic images. The real-render test runs when OpenSCAD
is installed and otherwise skips. It checks mesh export, not printability.
The VS Code launch configuration prompts for an image and a new output directory.

## Publication

Personal photographs and generated models remain ignored. No license has been
selected yet; choose one before publishing a reusable public release.
