"""Matplotlib canvases embedded in Qt notebook cells."""

# Wait for parent package initialization if the formula worker started it first.
import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np
from locale_ui import tr

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QPalette
from PySide6.QtWidgets import QFrame, QGridLayout, QLayout, QMenu, QSizePolicy, QVBoxLayout, QWidget

from plot import LINE_COLORS, PlotData, PlotGroup


class SurfaceToolbar(NavigationToolbar2QT):
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems if item[0] in ("Home", "Save"))


class PlotCanvas(FigureCanvasQTAgg):
    focused = Signal()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.focused.emit()

    def mousePressEvent(self, event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if event.button() == Qt.MouseButton.RightButton:
            self.right_press = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.RightButton:
            start = getattr(self, "right_press", event.position())
            if (event.position() - start).manhattanLength() < 6:
                self.parentWidget().show_plot_menu(event.globalPosition().toPoint())

    def contextMenuEvent(self, event):
        # A right drag is already used for zoom. Only a click opens the menu.
        if event.reason() == event.Reason.Keyboard:
            self.parentWidget().show_plot_menu(self.mapToGlobal(self.rect().center()))
        event.accept()


class PlotResizeHandle(QFrame):
    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        self.setFixedHeight(5)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip(tr("드래그하여 그래프 높이 조절"))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_y = event.globalPosition().y()
            self.start_height = self.canvas.height()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            delta = round(event.globalPosition().y() - self.start_y)
            self.canvas.setFixedHeight(max(240, min(900, self.start_height + delta)))
            event.accept()


class PlotWidget(QWidget):
    def __init__(self, data: PlotData):
        super().__init__()
        kind = data.plot_kind
        style = data.style
        spatial = data.spatial
        self.figure = Figure()
        self.figure.subplots_adjust(left=0.12, right=0.93, bottom=0.17, top=0.94)
        self.canvas = PlotCanvas(self.figure)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.canvas.setAccessibleName({
            "plot2d": tr("2D 함수 그래프"), "plot3d": tr("3D 함수 그래프"),
            "mesh3d": tr("3D 함수 그래프"),
            "parametric2d": tr("2D 매개변수 곡선"), "parametric3d": tr("3D 매개변수 곡선"),
            "density": tr("밀도 그래프"), "contour": tr("등고선 그래프"),
        }[kind])
        self.canvas.setMinimumHeight(360 if spatial else 300)
        self.axes = self.figure.add_subplot(projection="3d" if spatial else None)
        self.colorbar = None
        mappable = self._draw_layer(data)
        if kind == "parametric2d":
            self.axes.set_aspect("equal", adjustable="box")
        # A list of curves or surfaces is one graph. Include its entire extent
        # before freezing the first graph's view for a Show overlay.
        split = data.primary_layer_count - 1
        for layer in data.layers[:split]:
            self._draw_layer(layer)
        if not data.show_all or not data.layers:
            if kind == "plot2d":
                self.axes.set_xlim(data.x[0], data.x[-1])
            if kind in ("plot3d", "density", "contour"):
                self.axes.set_xlim(data.x[0, 0], data.x[0, -1])
                self.axes.set_ylim(data.y[0, 0], data.y[-1, 0])
            if len(data.layers) > split:
                # Preserve the first graph's view when adding subsequent artists.
                self.axes.get_xlim()
                self.axes.set_autoscale_on(False)
                if spatial:
                    self.axes.get_zlim()
                    self.axes.set_autoscalez_on(False)
        for layer in data.layers[split:]:
            self._draw_layer(layer)
        if self.axes.get_legend_handles_labels()[0]:
            self.axes.legend()
        if mappable is not None and style.colorbar:
            self.colorbar = self.figure.colorbar(mappable, ax=self.axes)
        self.axes.set_xlabel(data.axis_names[0])
        self.axes.set_ylabel(data.axis_names[1])
        if spatial:
            self.axes.set_zlabel(data.axis_names[2])
        self.axes.grid(style.grid, **({"alpha": 0.35} if style.grid else {}))
        if not style.axes:
            self.axes.set_axis_off()
        self.toolbar = SurfaceToolbar(self.canvas, self) if spatial else NavigationToolbar2QT(self.canvas, self)
        self.toolbar.hide()
        self.toolbar.update()
        self.toolbar.push_current()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        hint = tr("우클릭 또는 Shift+F10으로 그래프 도구 열기")
        if spatial:
            hint = tr("왼쪽 드래그로 회전 · 오른쪽 드래그로 확대 · ") + hint
        self.canvas.setToolTip(hint)
        self.canvas.setAccessibleDescription(hint)
        menu_action = QAction(self.canvas)
        menu_action.setShortcut("Shift+F10")
        menu_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        menu_action.triggered.connect(lambda: self.show_plot_menu(self.canvas.mapToGlobal(self.canvas.rect().center())))
        self.canvas.addAction(menu_action)
        layout.addWidget(self.canvas)
        layout.addWidget(PlotResizeHandle(self.canvas))
        self.apply_palette()

    def _draw_layer(self, data: PlotData):
        kind, style = data.plot_kind, data.style
        line_options = {"color": LINE_COLORS[style.line_color], "linestyle": style.line_style,
                        "linewidth": style.line_width}
        mappable = None
        if kind == "mesh3d":
            from mpl_toolkits.mplot3d.art3d import Poly3DCollection

            coordinates = np.column_stack((data.x, data.y, data.z))
            polygons = [coordinates[list(face)] for face in data.faces]
            surface = Poly3DCollection(polygons, cmap=style.colormap, linewidths=0)
            surface.set_array(np.asarray([polygon[:, 2].mean() for polygon in polygons]))
            self.axes.add_collection3d(surface, autolim=False)
            self.axes.auto_scale_xyz(data.x, data.y, data.z)
        elif kind == "parametric3d":
            self.axes.plot(data.x, data.y, data.z, **line_options)
        elif kind in ("plot2d", "parametric2d"):
            if data.curves:
                colors = tuple(LINE_COLORS.values())
                first = colors.index(line_options["color"])
                for index, curve in enumerate(data.curves):
                    color = line_options["color"] if style.uniform_color else colors[(first + index) % len(colors)]
                    options = dict(line_options, color=color)
                    if data.curve_labels:
                        options["label"] = data.curve_labels[index]
                    self.axes.plot(data.x, curve, **options)
            else:
                if data.curve_labels:
                    line_options["label"] = data.curve_labels[0]
                self.axes.plot(data.x, data.y, **line_options)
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
        return mappable

    def show_plot_menu(self, position):
        menu = QMenu(self)
        captions = {
            "Home": tr("보기 초기화"), "Back": tr("이전 보기"), "Forward": tr("다음 보기"),
            "Pan": tr("이동"), "Zoom": tr("영역 확대"), "Subplots": tr("그래프 여백"),
            "Customize": tr("축·곡선 설정"), "Save": tr("이미지 저장…"),
        }
        for action in self.toolbar.actions():
            caption = captions.get(action.text())
            if caption is None:
                continue
            item = QAction(caption, menu)
            item.setCheckable(action.isCheckable())
            item.setChecked(action.isChecked())
            item.setEnabled(action.isEnabled())
            item.triggered.connect(action.trigger)
            menu.addAction(item)
        size_menu = menu.addMenu(tr("그래프 크기"))
        for title, height in ((tr("작게"), 240), (tr("보통"), 360), (tr("크게"), 520)):
            size_menu.addAction(title, lambda h=height: self.canvas.setFixedHeight(h))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(position)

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
        legend = self.axes.get_legend()
        if legend is not None:
            legend.get_frame().set_facecolor(background)
            for caption in legend.get_texts():
                caption.set_color(foreground)
        self.canvas.draw_idle()


class PlotGroupWidget(QWidget):
    def __init__(self, data: PlotGroup):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.plots = tuple(PlotWidget(plot) for plot in data.plots)
        self.active_plot = self.plots[0]
        for widget in self.plots:
            widget.canvas.focused.connect(lambda plot=widget: self.select_plot(plot))
        self.grid = QGridLayout(self)
        self.grid.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.columns = 0
        self.arrange()

    def select_plot(self, plot):
        self.active_plot = plot

    @property
    def toolbar(self):
        return self.active_plot.toolbar

    def arrange(self):
        spacing = self.grid.horizontalSpacing()
        columns = min(len(self.plots), max(1, (self.width() + spacing) // (300 + spacing)))
        if self.columns == columns:
            return
        for plot in self.plots:
            self.grid.removeWidget(plot)
        for column in range(len(self.plots)):
            self.grid.setColumnStretch(column, int(column < columns))
        for index, plot in enumerate(self.plots):
            self.grid.addWidget(plot, index // columns, index % columns)
        self.columns = columns
        # Propagate the new row height to the notebook's scroll area on this resize.
        self.grid.activate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def apply_palette(self):
        for plot in self.plots:
            plot.apply_palette()
