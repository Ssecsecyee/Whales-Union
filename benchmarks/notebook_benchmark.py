"""Measure repeatable notebook operations against a local Release kernel."""

import argparse
import ctypes
from ctypes import wintypes
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
from time import perf_counter_ns

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "ui"), str(ROOT / "bindings/python")]

import numpy as np
from PySide6.QtCore import QEvent, Qt, QSettings
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from main import NotebookWindow
from notebook import Cell
from plot_widget import PlotWidget
from session import NotebookSession
from whales_union import Engine


CURVE = "Plot[{Sin[x],Cos[x]},{x,-3,3},PlotLegends->Automatic]"
SURFACE = "Plot3D[Sin[x]*Cos[y],{x,-3,3},{y,-3,3}]"


def peak_rss():
    if sys.platform != "win32":
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024

    class MemoryCounters(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "peak_ws", "ws", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
                "pagefile", "peak_pagefile",
            )
        ]

    handle = ctypes.windll.kernel32.GetCurrentProcess
    handle.restype = wintypes.HANDLE
    read = ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes = (wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD)
    counters = MemoryCounters()
    counters.size = ctypes.sizeof(counters)
    if not read(handle(), ctypes.byref(counters), counters.size):
        raise ctypes.WinError()
    return counters.peak_ws


def measure(name, action, iterations):
    action()
    elapsed = []
    for _ in range(iterations):
        start = perf_counter_ns()
        action()
        elapsed.append((perf_counter_ns() - start) / 1e6)
    p95 = sorted(elapsed)[math.ceil(0.95 * iterations) - 1]
    print(f"{name}\t{iterations}\t{statistics.median(elapsed):.3f}\t{p95:.3f}")


def run(app, settings, iterations):
    session = NotebookSession(Engine())
    source = Cell(text="Integrate[Sin[x],{x,0,Pi}]")
    assert session.evaluate(source).expression == "2"
    curve = session.evaluate(Cell(text=CURVE))
    surface = session.evaluate(Cell(text=SURFACE))
    np.testing.assert_allclose(curve.curves[0], np.sin(curve.x))
    np.testing.assert_allclose(surface.z, np.sin(surface.x) * np.cos(surface.y))

    def evaluate(cell):
        session.reset()
        session.evaluate(cell)

    def draw(data):
        widget = PlotWidget(data)
        widget.resize(700, 450)
        widget.canvas.draw()
        widget.close()
        widget.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()

    print("case\titerations\tmedian_ms\tp95_ms")
    measure("session_integrate", lambda: evaluate(source), iterations)
    measure("session_sample_3d", lambda: evaluate(Cell(text=SURFACE)), iterations)
    measure("render_2d", lambda: draw(curve), iterations)
    measure("render_3d", lambda: draw(surface), iterations)

    window = NotebookWindow(settings=settings)
    window.reset_document([Cell(text=SURFACE)])
    window.show()
    app.processEvents()

    def run_surface():
        window.run_all()
        deadline = perf_counter_ns() + 10_000_000_000
        while window.worker is not None and perf_counter_ns() < deadline:
            QTest.qWait(1)
        if window.worker is not None or not window.cells[0].cell.plot_ready:
            raise RuntimeError("Notebook surface evaluation did not complete")
        app.processEvents()

    measure("ui_rerun_3d", run_surface, iterations)
    window.reset_document([Cell(text="Sin[x]") for _ in range(32)])
    app.processEvents()
    editor = window.cells[0].editor
    editor.moveCursor(QTextCursor.MoveOperation.End)

    def keystroke():
        QTest.keyClick(editor, Qt.Key.Key_3)
        QTest.keyClick(editor, Qt.Key.Key_Backspace)
        app.processEvents()

    measure("ui_edit_32_cells_key_and_backspace", keystroke, iterations)
    assert editor.toPlainText() == "Sin[x]"
    window.dirty = False
    window.close()
    window.deleteLater()
    app.processEvents()
    print(f"process_peak_rss_bytes\t{peak_rss()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=15)
    args = parser.parse_args()
    if args.iterations < 2:
        parser.error("--iterations must be at least 2")
    app = QApplication([])
    app.setStyle("Fusion")
    with tempfile.TemporaryDirectory() as directory:
        settings = QSettings(str(Path(directory) / "benchmark.ini"), QSettings.Format.IniFormat)
        run(app, settings, args.iterations)
