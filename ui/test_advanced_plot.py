"""Advanced plot source contracts, bounded samples and native canvas checks."""

import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

from plot import PlotData, PlotSpec, PlotStyle, sample_plot_spec


PARAMETER = (("t", "0", "12.566370614359172"),)
PLANE = (("x", "-3", "3"), ("y", "-3", "3"))


class AdvancedSamplingTests(unittest.TestCase):
    def test_parametric_curves_and_shared_domain(self):
        circle = sample_plot_spec(PlotSpec("parametric2d", ("cos(t)", "sin(t)"), PARAMETER))
        self.assertEqual(circle.x.shape, (1201,))
        np.testing.assert_allclose(circle.x ** 2 + circle.y ** 2, 1.0)
        spiral = sample_plot_spec(PlotSpec("parametric3d", ("cos(t)", "sin(t)", "t"), PARAMETER))
        np.testing.assert_allclose(spiral.z, np.linspace(0, 4 * np.pi, 1201))
        np.testing.assert_allclose(spiral.x, np.cos(spiral.z))
        np.testing.assert_allclose(spiral.y, np.sin(spiral.z))

        interval = (("t", "-2", "2"),)
        curve = sample_plot_spec(PlotSpec("parametric3d", ("t", "1/(t-0.041)^2", "sqrt(t)"), interval))
        mask = np.isnan(curve.y)
        self.assertGreater(mask.sum(), 0)
        np.testing.assert_array_equal(np.isnan(curve.x), mask)
        np.testing.assert_array_equal(np.isnan(curve.z), mask)
        self.assertTrue(mask[:600].all())
        index = np.searchsorted(np.linspace(-2, 2, 1201), 0.041)
        self.assertTrue(mask[index - 1:index + 1].all())

    def test_density_contour_grid_and_spec_round_trip(self):
        style = PlotStyle(colormap="plasma", line_style="dashed", line_width=2.0,
                          axes=False, grid=False, colorbar=True, levels=8)
        for kind in ("density", "contour"):
            with self.subTest(kind=kind):
                spec = PlotSpec(kind, ("sin(u)*cos(v)",), (("u", "-3", "3"), ("v", "-2", "2")), style)
                restored = PlotSpec.from_dict(json.loads(json.dumps(spec.to_dict())))
                self.assertEqual(restored, spec)
                data = sample_plot_spec(restored)
                self.assertEqual(data.plot_kind, kind)
                self.assertEqual(data.axis_names, ("u", "v", "z"))
                self.assertEqual(data.z.shape, (65, 65))
                np.testing.assert_allclose(data.z, np.sin(data.x) * np.cos(data.y))
                self.assertEqual(data.style, style)
        discontinuous = sample_plot_spec(PlotSpec("density", ("1/(x-0.04)",), PLANE))
        index = np.searchsorted(discontinuous.x[0], 0.04)
        self.assertTrue(np.isnan(discontinuous.z[:, index - 1:index + 1]).all())

    def test_rejects_unsafe_sources_bounds_and_styles(self):
        for source in ("__import__('os')", "t.real", "unknown(t)", "y", "t**2", "sqrt(-1)", "9" * 350):
            with self.subTest(source=source), self.assertRaises(ValueError):
                sample_plot_spec(PlotSpec("parametric2d", ("t", source), PARAMETER))
        for bad in (
            {"kind": "density", "expressions": ["x"], "ranges": [["x", "1", "-1"], ["y", "0", "1"]]},
            {"kind": "parametric3d", "expressions": ["cos(t)", "sin(t)"], "ranges": [list(PARAMETER[0])]},
            {"kind": "contour", "expressions": ["x"], "ranges": [["x", "-1", "1"], ["x", "0", "1"]]},
            {"kind": "plot2d", "expressions": ["pi"], "ranges": [["pi", "0", "1"]]},
            {"kind": "plot2d", "expressions": ["x"], "ranges": [["x", "0", "1"]], "style": {"colormap": "unknown"}},
            {"kind": "plot2d", "expressions": ["x"], "ranges": [["x", "0", "1"]], "style": {"line_width": float("nan")}},
            {"kind": "plot2d", "expressions": ["x"], "ranges": [["x", "0", "1"]], "style": {"levels": 1000}},
        ):
            with self.subTest(spec=bad), self.assertRaises(ValueError):
                PlotSpec.from_dict(bad)
        self.assertEqual(PlotData(np.arange(3), np.arange(3)).plot_kind, "plot2d")


class AdvancedCanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_multiple_spatial_coordinates_render_on_one_axis(self):
        from advanced_commands import parse_advanced_command
        from plot_widget import PlotWidget

        for source, counts in (
            ("ParametricPlot3D[{{t,t,t},{t,-t,10*t}},{t,0,1},PlotStyle->Red]", (2, 0)),
            ("Plot3D[{x+y,x-y+10},{x,-1,1},{y,-1,1}]", (0, 2)),
        ):
            with self.subTest(source=source):
                spec = parse_advanced_command(source)
                self.assertEqual(PlotSpec.from_dict(spec.to_dict()), spec)
                widget = PlotWidget(sample_plot_spec(spec))
                try:
                    widget.canvas.draw()
                    self.assertEqual((len(widget.axes.lines), len(widget.axes.collections)), counts)
                    self.assertGreaterEqual(widget.axes.get_zlim()[1], 10)
                    if widget.axes.lines:
                        self.assertEqual(len({line.get_color() for line in widget.axes.lines}), 1)
                finally:
                    widget.close()
                    widget.deleteLater()
        self.app.processEvents()

    def test_show_applies_default_limits_to_all_first_graph_layers(self):
        from advanced_commands import parse_advanced_command
        from dataclasses import replace
        from plot_widget import PlotWidget

        first = sample_plot_spec(parse_advanced_command("Plot3D[{x,10+x},{x,0,1},{y,0,1}]"))
        last = sample_plot_spec(PlotSpec("plot3d", ("100",), PLANE))
        combined = replace(first, layers=(*first.layers, last))
        for all_layers in (False, True):
            widget = PlotWidget(replace(combined, show_all=all_layers))
            try:
                upper = widget.axes.get_zlim()[1]
                self.assertGreaterEqual(upper, 11)
                self.assertEqual(upper >= 100, all_layers)
            finally:
                widget.close()
                widget.deleteLater()
        self.app.processEvents()

    def test_explicit_plot_style_colors_all_curves(self):
        from advanced_commands import parse_advanced_command
        from plot import LINE_COLORS
        from plot_widget import PlotWidget

        source = "Plot[{x,x^2},{x,0,1}"
        for option, expected in (
            ("", ("blue", "orange")),
            (',LineColor->"red"', ("red", "purple")),
            (",PlotStyle->Directive[Red,AbsoluteThickness[3]]", ("red", "red")),
        ):
            with self.subTest(option=option):
                spec = parse_advanced_command(source + option + "]")
                restored = PlotSpec.from_dict(spec.to_dict())
                widget = PlotWidget(sample_plot_spec(restored))
                try:
                    self.assertEqual(tuple(line.get_color() for line in widget.axes.lines),
                                     tuple(LINE_COLORS[color] for color in expected))
                finally:
                    widget.close()
                    widget.deleteLater()
        self.app.processEvents()

    def test_curve_navigation_and_field_style(self):
        from matplotlib.backend_bases import MouseEvent
        from plot_widget import PlotWidget

        def drag(widget, button):
            widget.canvas.draw()
            box = widget.axes.bbox
            start = (box.x0 + box.width / 4, box.y0 + box.height / 4)
            end = (box.x0 + box.width / 2, box.y0 + box.height / 2)
            for signal, point in (("button_press_event", start), ("motion_notify_event", end),
                                  ("button_release_event", end)):
                state = {"buttons": {button}} if signal == "motion_notify_event" else {"button": button}
                widget.canvas.callbacks.process(signal, MouseEvent(signal, widget.canvas, *point, **state))

        style = PlotStyle(line_color="orange", line_style="dashed", line_width=2.5)
        specs = [
            PlotSpec("parametric2d", ("cos(t)", "sin(t)"), PARAMETER, style),
            PlotSpec("parametric3d", ("cos(t)", "sin(t)", "t"), PARAMETER, style),
            PlotSpec("density", ("x^2+y^2",), PLANE, PlotStyle(colormap="plasma", colorbar=True)),
            PlotSpec("contour", ("x^2-y^2",), PLANE,
                     PlotStyle(colormap="coolwarm", colorbar=True, axes=False, grid=False, levels=7)),
        ]
        widgets = []
        try:
            for spec in specs:
                widget = PlotWidget(sample_plot_spec(spec))
                widgets.append(widget)
                widget.resize(700, 450)
                widget.show()
                self.app.processEvents()
                widget.canvas.draw()
            circle, spiral, density, contour = widgets
            self.assertEqual(circle.axes.lines[0].get_linestyle(), "--")
            self.assertEqual(circle.axes.lines[0].get_linewidth(), 2.5)
            circle.canvas.toolbar.pan()
            original = circle.axes.get_xlim()
            drag(circle, 1)
            self.assertNotEqual(circle.axes.get_xlim(), original)
            circle.canvas.toolbar.pan()
            circle.canvas.toolbar.zoom()
            drag(circle, 1)
            self.assertLess(np.ptp(circle.axes.get_xlim()), np.ptp(original))
            angles = (spiral.axes.elev, spiral.axes.azim)
            drag(spiral, 1)
            self.assertNotEqual((spiral.axes.elev, spiral.axes.azim), angles)
            zlim = spiral.axes.get_zlim()
            drag(spiral, 3)
            self.assertNotEqual(spiral.axes.get_zlim(), zlim)
            self.assertEqual(density.axes.collections[0].cmap.name, "plasma")
            self.assertIsNotNone(density.colorbar)
            self.assertEqual(contour.axes.collections[0].cmap.name, "coolwarm")
            self.assertEqual(len(contour.axes.collections[0].levels), 7)
            self.assertFalse(contour.axes.axison)
            density.canvas.toolbar.zoom()
            original = density.axes.get_xlim()
            drag(density, 1)
            self.assertLess(np.ptp(density.axes.get_xlim()), np.ptp(original))
            constant = PlotWidget(sample_plot_spec(PlotSpec("contour", ("1",), PLANE)))
            widgets.append(constant)
            constant.canvas.draw()
            self.assertFalse(constant.axes.collections)
            self.assertEqual(constant.axes.texts[0].get_text(), "No contour levels")
        finally:
            for widget in widgets:
                widget.close()
                widget.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
