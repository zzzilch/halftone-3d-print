#!/usr/bin/env python3
"""Convert a photograph into square-halftone OpenSCAD tiles and STL meshes."""

import argparse
import math
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image


TILE_SIZE = 30
NULL_ZONE = 5
MIN_DARKNESS = 0.15


def darkness(gray):
    """Preserve the original tone curve and small gap between black pixels."""
    return (255 + NULL_ZONE - gray) / (255 + 2 * NULL_ZONE)


def image_to_scad(input_path, output_path, out_width=120, out_height=95,
                  pixel_size=7.0, base_thickness=0.6, max_column_height=None):
    """Write previews and rendered tiles into a NEW output directory.

    Dimensions are millimetres. Footprints depend on pixel_size; heights depend
    on max_column_height (default: pixel_size, producing the original cubes).
    Edge tiles retain a full 30-by-30-cell base. Return the created STL paths.
    On failure, partial outputs remain for inspection; the caller must select
    a new output directory for a retry. Existing directories are never reused.
    """
    for name, value in (("out_width", out_width), ("out_height", out_height)):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
    if max_column_height is None:
        max_column_height = pixel_size
    for name, value in (("pixel_size", pixel_size),
                        ("base_thickness", base_thickness),
                        ("max_column_height", max_column_height)):
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and greater than zero")

    output_dir = Path(output_path).resolve()
    if output_dir.exists():
        raise FileExistsError(f"Output directory already exists: {output_dir}. Choose a new directory.")
    openscad = shutil.which("openscad")
    if openscad is None:
        raise RuntimeError("OpenSCAD was not found on PATH. Install OpenSCAD before running this command.")
    with Image.open(input_path) as source:
        grayscale = source.convert("L")
    img = grayscale.resize((out_width, out_height), Image.Resampling.BICUBIC)
    output_dir.mkdir(parents=True, exist_ok=False)
    grayscale.save(output_dir / "grayscale.jpg")
    img.save(output_dir / "sampled.png")

    tones = [[darkness(img.getpixel((x, y))) for x in range(out_width)]
             for y in range(out_height)]
    svg = [f"<svg xmlns='http://www.w3.org/2000/svg' "
           f"width='{out_width * pixel_size}' height='{out_height * pixel_size}' "
           f"viewBox='0 0 {out_width * pixel_size} {out_height * pixel_size}'>"]
    for y, row in enumerate(tones):
        for x, tone in enumerate(row):
            if tone > MIN_DARKNESS:
                side = tone * pixel_size
                offset = (pixel_size - side) / 2
                svg.append(f"<rect x='{x * pixel_size + offset:.2f}' "
                           f"y='{y * pixel_size + offset:.2f}' "
                           f"width='{side:.2f}' height='{side:.2f}' fill='black' />")
    svg.append("</svg>")
    (output_dir / "halftone.svg").write_text("\n".join(svg), encoding="utf-8")

    stl_paths = []
    for tile_x in range((out_width + TILE_SIZE - 1) // TILE_SIZE):
        for tile_y in range((out_height + TILE_SIZE - 1) // TILE_SIZE):
            lines = ["module pixel_halftone_model() {",
                     f"cube([{TILE_SIZE * pixel_size}, {TILE_SIZE * pixel_size}, {base_thickness}]);"]
            for y in range(min(TILE_SIZE, out_height - tile_y * TILE_SIZE)):
                for x in range(min(TILE_SIZE, out_width - tile_x * TILE_SIZE)):
                    tone = tones[tile_y * TILE_SIZE + y][tile_x * TILE_SIZE + x]
                    if tone <= MIN_DARKNESS:
                        continue
                    side = tone * pixel_size
                    height = tone * max_column_height
                    offset = (pixel_size - side) / 2
                    pos_x = x * pixel_size + offset
                    pos_y = (TILE_SIZE - 1 - y) * pixel_size + offset
                    lines.append(f"translate([{pos_x}, {pos_y}, {base_thickness}]) "
                                 f"cube([{side}, {side}, {height}]);")
            lines.extend(["}", "pixel_halftone_model();"])
            stem = f"tile_{tile_x}_{tile_y}"
            scad_path = output_dir / f"{stem}.scad"
            stl_path = output_dir / f"{stem}.stl"
            scad_path.write_text("\n".join(lines), encoding="utf-8")
            try:
                subprocess.run([openscad, "-o", str(stl_path), str(scad_path)],
                               check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as exc:
                detail = (exc.stderr or exc.stdout or "No renderer diagnostic").strip()
                raise RuntimeError(f"OpenSCAD failed for {stem} (exit {exc.returncode}): {detail}") from exc
            except OSError as exc:
                raise RuntimeError(f"Could not run OpenSCAD for {stem}: {exc}") from exc
            if not stl_path.is_file() or stl_path.stat().st_size == 0:
                raise RuntimeError(f"OpenSCAD produced no nonempty STL for {stem}")
            stl_paths.append(stl_path)
    return stl_paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_image", type=Path)
    parser.add_argument("output_dir", type=Path, help="new directory for this run; must not already exist")
    parser.add_argument("--width", type=int, default=120, help="sample width in pixels (default: 120)")
    parser.add_argument("--height", type=int, default=95, help="sample height in pixels (default: 95)")
    parser.add_argument("--pixel-size", type=float, default=7.0, help="cell spacing in mm (default: 7)")
    parser.add_argument("--base-thickness", type=float, default=0.6, help="base thickness in mm (default: 0.6)")
    parser.add_argument("--max-column-height", type=float, help="height scale in mm (default: pixel size)")
    args = parser.parse_args(argv)
    try:
        paths = image_to_scad(args.input_image, args.output_dir, args.width, args.height,
                              args.pixel_size, args.base_thickness, args.max_column_height)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Created {len(paths)} STL tiles and their SCAD sources in {args.output_dir.resolve()}")
    print("Previews: grayscale.jpg, sampled.png, halftone.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
