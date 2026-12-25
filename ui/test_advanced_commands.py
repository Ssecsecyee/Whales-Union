"""Independent advanced-command grammar and real graph sampling tests."""

import json
import math
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bindings" / "python"))

import numpy as np

from advanced_commands import parse_advanced_command
from commands import parse_command
from plot import PlotSpec, PlotStyle, sample_plot_spec


class AdvancedCommandTests(unittest.TestCase):
    def test_curve_style_aliases_and_native_style_round_trip(self):
        for fields in ("Plot[x,{x,0,1}", "ParametricPlot[{t,t^2},{t,0,1}",
                       "ParametricPlot3D[{Cos[t],Sin[t],t/(2*Pi)},{t,0,10*Pi}"):
            with self.subTest(fields=fields):
                blue = parse_advanced_command(fields + ",PlotStyle->Blue]")
                self.assertEqual(blue.style, PlotStyle(line_color="blue"))
                spec = parse_advanced_command(fields + ",PlotStyle->Directive[Blue,AbsoluteThickness[3]]]")
                legacy = parse_advanced_command(fields + ',LineColor->"blue",LineWidth->3]')
                self.assertEqual(spec, legacy)
                self.assertEqual(PlotSpec.from_dict(json.loads(json.dumps(spec.to_dict()))), legacy)
                data = sample_plot_spec(spec)
                self.assertEqual(data.style, PlotStyle(line_color="blue", line_width=3))
                if spec.kind == "parametric3d":
                    self.assertAlmostEqual(data.z[-1], 5)
                    np.testing.assert_allclose(data.x**2 + data.y**2, 1)

        for color in ("Blue", "Orange", "Green", "Red", "Purple", "Gray"):
            spec = parse_advanced_command(f"Plot[x,{{x,0,1}},PlotStyle->Directive[ {color}, AbsoluteThickness[ .5 ] ]]")
            self.assertEqual(spec.style, PlotStyle(line_color=color.lower(), line_width=.5))
        mixed = parse_advanced_command('Plot[x,{x,0,1},LineWidth->4,PlotStyle->Red,LineStyle->"dashed"]')
        self.assertEqual(mixed.style, PlotStyle(line_color="red", line_width=4, line_style="dashed"))

    def test_curve_style_rejects_untrusted_or_conflicting_directives(self):
        for option in ('"Blue"', "blue", "Pink", "RGBColor[0,0,1]", "Directive[Blue,Red]",
                       "Directive[Red,AbsoluteThickness[1+2]]", "Directive[Red,AbsoluteThickness[NaN]]",
                       "Directive[Red,AbsoluteThickness[.49]]", "Directive[Red,AbsoluteThickness[4.01]]",
                       "Directive[Red,AbsoluteThickness[1e0]]", "Directive[Red,AbsoluteThickness[True]]",
                       "Directive[Red,AbsoluteThickness[3],Black]", "Directive[Blue,AbsoluteThickness[3]];1",
                       "Directive[Blue,AbsoluteThickness[__import__('os')]]", 'Blue,LineColor->"red"',
                       "Blue,PlotStyle->Red",
                       "Directive[Blue,AbsoluteThickness[3]],LineWidth->2",
                       "Blue,LineWidth->1,PlotStyle->Blue"):
            with self.subTest(option=option), self.assertRaises(ValueError):
                parse_advanced_command(f"Plot[x,{{x,0,1}},PlotStyle->{option}]")
        with self.assertRaises(ValueError):
            parse_advanced_command("Plot3D[x*y,{x,0,1},{y,0,1},PlotStyle->Blue]")
        for option in ('LineColor->"red",PlotStyle->Blue',
                       "LineWidth->2,PlotStyle->Directive[Blue,AbsoluteThickness[3]]"):
            with self.subTest(option=option), self.assertRaises(ValueError):
                parse_advanced_command(f"Plot[x,{{x,0,1}},{option}]")

    def test_parametric_commands_and_source_contract(self):
        circle = parse_advanced_command(" ParametricPlot [{ Cos[u], Sin[u] }, {u,0,2*Pi}] ")
        self.assertEqual(circle.kind, "parametric2d")
        self.assertEqual(circle.expressions, ("cos(u)", "sin(u)"))
        self.assertEqual(circle.ranges[0][:2], ("u", "0"))
        self.assertAlmostEqual(float(circle.ranges[0][2]), 2 * math.pi)
        data = sample_plot_spec(circle)
        np.testing.assert_allclose(data.x ** 2 + data.y ** 2, 1)

        source = 'ParametricPlot3D[{Cos[t],Sin[t],t},{t,0,6*Pi},LineColor->"blue",LineWidth->2.5]'
        helix = parse_advanced_command(source)
        self.assertEqual(helix.kind, "parametric3d")
        self.assertEqual(helix.style.line_width, 2.5)
        self.assertEqual(PlotSpec.from_dict(json.loads(json.dumps(helix.to_dict()))), helix)
        data = sample_plot_spec(helix)
        self.assertAlmostEqual(data.z[-1], 6 * math.pi)
        np.testing.assert_allclose(data.x, np.cos(data.z))
        np.testing.assert_allclose(data.y, np.sin(data.z))

    def test_fields_and_allowlisted_options(self):
        for command, kind in (("DensityPlot", "density"), ("ContourPlot", "contour")):
            with self.subTest(command=command):
                source = (f"{command}[Sin[u]^2*Sin[v]^2,{{u,0,Pi}},{{v,-Pi/2,Pi}},"
                          'ColorMap->"plasma", Axes->False, Grid->True, ColorBar->True')
                if kind == "contour":
                    source += ', LineStyle->"dashed", LineWidth->.75, Levels->12'
                source += "]"
                spec = parse_advanced_command(source)
                self.assertEqual(spec.kind, kind)
                self.assertEqual(spec.expressions, ("sin(u)^2*sin(v)^2",))
                expected = (PlotStyle(colormap="plasma", axes=False, grid=True, colorbar=True,
                                      line_style="dashed", line_width=.75) if kind == "contour"
                            else PlotStyle(colormap="plasma", axes=False, grid=True, colorbar=True))
                self.assertEqual(spec.style, expected)
                data = sample_plot_spec(spec)
                self.assertEqual(data.axis_names, ("u", "v", "z"))
                self.assertEqual(data.z.shape, (65, 65))
                self.assertAlmostEqual(data.y[0, 0], -math.pi / 2)
                np.testing.assert_allclose(data.z, np.sin(data.x) ** 2 * np.sin(data.y) ** 2)

    def test_malformed_commands_and_invalid_bounds_or_axes(self):
        invalid = (
            "ParametricPlot[Cos[t],{t,0,1}]",
            "ParametricPlot[{t},{t,0,1}]",
            "ParametricPlot3D[{t,t},{t,0,1}]",
            "ParametricPlot[{t,t},{t,0}]",
            "ParametricPlot[{t,t},{t,1,0}]",
            "ParametricPlot[{t,t},{t,0,Sin[Pi]}]",
            "ParametricPlot[{t,t},{t,0,Infinity}]",
            "ParametricPlot[{t,t},{t,0,t+1}]",
            "ParametricPlot[{t,t},{t,0,1e13}]",
            "ParametricPlot[{t,t},{pi,0,1}]",
            "ParametricPlot[{e,e},{e,0,1}]",
            "DensityPlot[x*y,{x,0,1},{x,0,1}]",
            "DensityPlot[x*y,{x,0,1}]",
            "DensityPlot[x*y,{x,0,1},{z,0,1}]",
            "ParametricPlot[{t,z},{t,0,1}]",
            "ParametricPlot[{t,t.real},{t,0,1}]",
            "ParametricPlot[{t,unknown(t)},{t,0,1}]",
            "ParametricPlot[{t,__import__('os')},{t,0,1}]",
            "ParametricPlot[{t,t},{t,0,1}] trailing",
            "ContourPlot[Sin[x),{x,0,1},{y,0,1}]",
        )
        for source in invalid:
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_advanced_command(source)

    def test_style_rejects_unknown_duplicate_and_unbounded_values(self):
        for option in ('ColorMap->"unknown"', 'LineColor->"pink"', 'LineStyle->"unknown"',
                       'Axes->false', 'Grid->1', 'ColorBar->"True"', 'LineWidth->0',
                       'LineWidth->5', 'LineWidth->NaN', 'Levels->2', 'Levels->100',
                       'Levels->12.5', 'ColorMap->plasma', 'Axes->True,Axes->False',
                       'Unknown->True', 'Axes=True', 'Axes->True;evil'):
            with self.subTest(option=option), self.assertRaises(ValueError):
                parse_advanced_command(f"ContourPlot[x+y,{{x,0,1}},{{y,0,1}},{option}]")
        with self.assertRaises(ValueError):
            parse_advanced_command('ParametricPlot[{t,t},{t,0,1},ColorMap->"plasma"]')
        with self.assertRaises(ValueError):
            parse_advanced_command('ParametricPlot[{t,t},{t,0,1},LineColor->"pink"]')
        with self.assertRaises(ValueError):
            parse_advanced_command("DensityPlot[x+y,{x,0,1},{y,0,1},Levels->12]")

    def test_existing_commands_are_not_claimed_and_sampling_handles_domains(self):
        for source in ("x^2+1", "Plot[Sin[x],{x,0,Pi}]", "Plot3D[x*y,{x,0,1},{y,0,1}]",
                       "D[Sin[x],x]", "Factor[x^2-1]"):
            with self.subTest(source=source):
                self.assertIsNone(parse_advanced_command(source))
                parse_command(source)
        spec = parse_advanced_command("ParametricPlot[{t,1/(t-0.041)},{t,-2,2}]")
        result = sample_plot_spec(spec)
        self.assertTrue(np.isnan(result.x).any())
        np.testing.assert_array_equal(np.isnan(result.x), np.isnan(result.y))
        spec = parse_advanced_command("DensityPlot[Sqrt[-1],{x,0,1},{y,0,1}]")
        with self.assertRaises(ValueError):
            sample_plot_spec(spec)


if __name__ == "__main__":
    unittest.main()
