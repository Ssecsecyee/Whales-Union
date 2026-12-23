"""Matplotlib canvases embedded in Qt notebook cells."""

# Wait for parent package initialization if the formula worker started it first.
import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QVBoxLayout, QWidget

from plot import LINE_COLORS, PlotData


class SurfaceToolbar(NavigationToolbar2QT):
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems if item[0] in ("Home", "Save"))


class PlotWidget(QWidget):
    def __init__(self, data: PlotData):
        super().__init__()
        kind = data.plot_kind
        style = data.style
        spatial = kind in ("plot3d", "parametric3d")
        self.figure = Figure()
        self.figure.subplots_adjust(left=0.12, right=0.93, bottom=0.17, top=0.94)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setAccessibleName({
            "plot2d": "2D 함수 그래프", "plot3d": "3D 함수 그래프",
            "parametric2d": "2D 매개변수 곡선", "parametric3d": "3D 매개변수 곡선",
            "density": "밀도 그래프", "contour": "등고선 그래프",
        }[kind])
        self.canvas.setMinimumHeight(360 if spatial else 300)
        self.axes = self.figure.add_subplot(projection="3d" if spatial else None)
        self.colorbar = None
        line_options = {"color": LINE_COLORS[style.line_color], "linestyle": style.line_style,
                        "linewidth": style.line_width}
        mappable = None
        if kind == "parametric3d":
            self.axes.plot(data.x, data.y, data.z, **line_options)
        elif kind in ("plot2d", "parametric2d"):
            self.axes.plot(data.x, data.y, **line_options)
            if kind == "plot2d":
                self.axes.set_xlim(data.x[0], data.x[-1])
            else:
                self.axes.set_aspect("equal", adjustable="box")
        else:
            values = np.ma.masked_invalid(data.z)
            if kind == "plot3d":
                mappable = self.axes.plot_surface(data.x, data.y, values, cmap=style.colormap,
                                                  rstride=1, cstride=1, linewidth=0)
            elif kind == "density":
                mappable = self.axes.pcolormesh(data.x, data.y, values, shading="auto", cmap=style.colormap)
            else:
                minimum, maximum = values.min(), values.max()
                levels = np.unique(np.linspace(minimum, maximum, style.levels + 2)[1:-1])
                levels = levels[(levels > minimum) & (levels < maximum)]
                if levels.size:
                    mappable = self.axes.contour(data.x, data.y, values, levels=levels,
                                                 cmap=style.colormap, linewidths=style.line_width,
                                                 linestyles=style.line_style, corner_mask=False)
                else:
                    self.axes.text(0.5, 0.5, "No contour levels",
                                   transform=self.axes.transAxes, ha="center", va="center")
            self.axes.set_xlim(data.x[0, 0], data.x[0, -1])
            self.axes.set_ylim(data.y[0, 0], data.y[-1, 0])
        if mappable is not None and style.colorbar:
            self.colorbar = self.figure.colorbar(mappable, ax=self.axes)
        self.axes.set_xlabel(data.axis_names[0])
        self.axes.set_ylabel(data.axis_names[1])
        if spatial:
            self.axes.set_zlabel(data.axis_names[2])
        self.axes.grid(style.grid, **({"alpha": 0.35} if style.grid else {}))
        if not style.axes:
            self.axes.set_axis_off()
        toolbar = SurfaceToolbar(self.canvas, self) if spatial else NavigationToolbar2QT(self.canvas, self)
        toolbar.update()
        toolbar.push_current()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        if spatial:
            hint = "왼쪽 드래그로 회전 · 오른쪽 드래그로 확대 및 축소"
            self.canvas.setToolTip(hint)
            self.canvas.setAccessibleDescription(hint)
        layout.addWidget(self.canvas)
        self.apply_palette()

    def apply_palette(self):
        palette = self.palette()
        background = palette.color(QPalette.ColorRole.Window).name()
        foreground = palette.color(QPalette.ColorRole.WindowText).name()
        self.figure.set_facecolor(background)
        self.axes.set_facecolor(background)
        self.axes.tick_params(colors=foreground)
        for annotation in self.axes.texts:
            annotation.set_color(foreground)
        for axis in (self.axes.xaxis, self.axes.yaxis):
            axis.label.set_color(foreground)
        for spine in self.axes.spines.values():
            spine.set_color(foreground)
        if self.axes.name == "3d":
            self.axes.zaxis.label.set_color(foreground)
            for axis in (self.axes.xaxis, self.axes.yaxis, self.axes.zaxis):
                axis.set_pane_color(palette.color(QPalette.ColorRole.Base).getRgbF())
        if self.colorbar is not None:
            self.colorbar.ax.tick_params(colors=foreground)
            self.colorbar.outline.set_edgecolor(foreground)
        self.canvas.draw_idle()
