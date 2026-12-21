"""Matplotlib canvases embedded in Qt notebook cells."""

# Wait for parent package initialization if the formula worker started it first.
import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class SurfaceToolbar(NavigationToolbar2QT):
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems if item[0] in ("Home", "Save"))


class PlotWidget(QWidget):
    def __init__(self, data):
        super().__init__()
        self.figure = Figure()
        self.figure.subplots_adjust(left=0.12, right=0.93, bottom=0.17, top=0.94)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setAccessibleName("2D 함수 그래프" if data.z is None else "3D 함수 그래프")
        self.canvas.setMinimumHeight(300 if data.z is None else 360)
        self.axes = self.figure.add_subplot(projection=None if data.z is None else "3d")
        if data.z is None:
            self.axes.plot(data.x, data.y, color="#3478bf")
            self.axes.grid(alpha=0.35)
            self.axes.set_xlim(data.x[0], data.x[-1])
            toolbar = NavigationToolbar2QT(self.canvas, self)
        else:
            self.axes.plot_surface(data.x, data.y, data.z, cmap="viridis",
                                   rstride=1, cstride=1, linewidth=0)
            self.axes.set_xlim(data.x[0, 0], data.x[0, -1])
            self.axes.set_ylim(data.y[0, 0], data.y[-1, 0])
            self.axes.set_zlabel("z")
            toolbar = SurfaceToolbar(self.canvas, self)
        self.axes.set_xlabel("x")
        self.axes.set_ylabel("y")
        toolbar.update()
        toolbar.push_current()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        if data.z is not None:
            hint = QLabel("왼쪽 드래그로 회전 · 오른쪽 드래그로 확대 및 축소")
            hint.setObjectName("muted")
            layout.addWidget(hint)
        layout.addWidget(self.canvas)
        self.apply_palette()

    def apply_palette(self):
        palette = self.palette()
        background = palette.color(QPalette.ColorRole.Window).name()
        foreground = palette.color(QPalette.ColorRole.WindowText).name()
        self.figure.set_facecolor(background)
        self.axes.set_facecolor(background)
        self.axes.tick_params(colors=foreground)
        for axis in (self.axes.xaxis, self.axes.yaxis):
            axis.label.set_color(foreground)
        for spine in self.axes.spines.values():
            spine.set_color(foreground)
        if self.axes.name == "3d":
            self.axes.zaxis.label.set_color(foreground)
            for axis in (self.axes.xaxis, self.axes.yaxis, self.axes.zaxis):
                axis.set_pane_color(palette.color(QPalette.ColorRole.Base).getRgbF())
        self.canvas.draw_idle()
