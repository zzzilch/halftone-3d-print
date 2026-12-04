import contextlib
import io
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from PIL import Image
import image2scad as app


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.png"
        Image.new("L", (1, 1), 128).save(self.source)
        self.output = self.root / "output with spaces; literal"

    @staticmethod
    def fake_render(args, **kwargs):
        Path(args[2]).write_text("test STL placeholder")
        return subprocess.CompletedProcess(args, 0)

    def convert(self, **kwargs):
        with patch.object(app.shutil, "which", return_value="/fake/openscad"), \
             patch.object(app.subprocess, "run", side_effect=self.fake_render):
            return app.image_to_scad(self.source, self.output, **kwargs)

    def test_output_directory_and_literal_command_arguments(self):
        with patch.object(app.shutil, "which", return_value="/fake/openscad"), \
             patch.object(app.subprocess, "run", side_effect=self.fake_render) as render:
            paths = app.image_to_scad(self.source, self.output, 1, 1)
        self.assertEqual(paths, [self.output / "tile_0_0.stl"])
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {"grayscale.jpg", "sampled.png", "halftone.svg", "tile_0_0.scad", "tile_0_0.stl"})
        self.assertEqual(render.call_args.args[0],
                         ["/fake/openscad", "-o", str(paths[0]), str(self.output / "tile_0_0.scad")])
        self.assertTrue(render.call_args.kwargs["check"])

    def test_existing_directory_is_not_overwritten_or_reused(self):
        self.output.mkdir()
        old = self.output / "tile_9_9.stl"
        old.write_text("keep this")
        with self.assertRaises(FileExistsError):
            self.convert(out_width=1, out_height=1)
        self.assertEqual(list(self.output.iterdir()), [old])
        self.assertEqual(old.read_text(), "keep this")

    def test_renderer_failure_stops_at_first_tile_and_cli_fails(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        failure = subprocess.CalledProcessError(2, "openscad", stderr="render failed")
        with patch.object(app.shutil, "which", return_value="/fake/openscad"), \
             patch.object(app.subprocess, "run", side_effect=failure) as render, \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = app.main([str(self.source), str(self.output), "--width", "31", "--height", "1"])
        self.assertEqual(status, 1)
        self.assertEqual(render.call_count, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("tile_0_0 (exit 2): render failed", stderr.getvalue())
        self.assertFalse((self.output / "tile_1_0.scad").exists())

    def test_missing_openscad_leaves_no_output_directory(self):
        with patch.object(app.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "not found on PATH"):
                app.image_to_scad(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_zero_exit_without_stl_is_a_failure(self):
        with patch.object(app.shutil, "which", return_value="/fake/openscad"), \
             patch.object(app.subprocess, "run"):
            with self.assertRaisesRegex(RuntimeError, "no nonempty STL for tile_0_0"):
                app.image_to_scad(self.source, self.output, 1, 1)

    def test_height_changes_do_not_change_footprint_or_position(self):
        self.convert(out_width=1, out_height=1, max_column_height=2)
        rect = ET.parse(self.output / "halftone.svg").find("{http://www.w3.org/2000/svg}rect")
        scad = (self.output / "tile_0_0.scad").read_text()
        dimensions = re.findall(r"cube\(\[([^]]+)\]", scad)
        x, y, z = map(float, dimensions[1].split(","))
        self.assertAlmostEqual(x, 132 / 265 * 7)
        self.assertEqual(x, y)
        self.assertAlmostEqual(z, 132 / 265 * 2)
        self.assertAlmostEqual(float(rect.attrib["width"]), x, delta=0.005)
        position = list(map(float, re.search(r"translate\(\[([^]]+)\]", scad)[1].split(",")))
        self.assertAlmostEqual(position[0], (7 - x) / 2)
        self.assertAlmostEqual(position[1], 29 * 7 + (7 - x) / 2)
        self.assertEqual(position[2], 0.6)

    def test_default_mapping_retains_cubes_and_light_cutoff(self):
        img = Image.new("L", (3, 1))
        img.putdata([0, 128, 255])
        img.save(self.source)
        self.convert(out_width=3, out_height=1)
        scad = (self.output / "tile_0_0.scad").read_text()
        cubes = re.findall(r"cube\(\[([^]]+)\]", scad)
        self.assertEqual(len(cubes), 3)  # Base, black and mid-gray. White is absent.
        self.assertEqual(list(map(float, cubes[0].split(","))), [210, 210, 0.6])
        for cube, tone in zip(cubes[1:], [260 / 265, 132 / 265]):
            for dimension in map(float, cube.split(",")):
                self.assertAlmostEqual(dimension, tone * 7)

    def test_partial_tiles_keep_full_bases_and_local_coordinates(self):
        img = Image.new("L", (31, 31), 255)
        img.putpixel((30, 30), 0)
        img.save(self.source)
        paths = self.convert(out_width=31, out_height=31)
        self.assertEqual(len(paths), 4)
        for path in self.output.glob("*.scad"):
            self.assertIn("cube([210.0, 210.0, 0.6])", path.read_text())
            self.assertEqual(path.read_text().count("translate("), int(path.stem == "tile_1_1"))

    def test_invalid_dimensions_do_not_create_outputs(self):
        for values in ({"pixel_size": 0}, {"max_column_height": float("nan")},
                       {"base_thickness": -1}, {"out_width": 0}, {"out_height": 1.5}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.convert(**values)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(shutil.which("openscad"), "OpenSCAD not installed")
    def test_actual_openscad_exports_a_small_model(self):
        paths = app.image_to_scad(self.source, self.output, 1, 1)
        self.assertEqual(len(paths), 1)
        self.assertGreater(paths[0].stat().st_size, 84)


if __name__ == "__main__":
    unittest.main()
