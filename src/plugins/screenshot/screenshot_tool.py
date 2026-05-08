"""Screenshot tool — region select + full editor + OCR + pin

Architecture:
  Selector (dark mask overlay, no screen content)
  -> Editor (toolbar + canvas)
  -> Save / Copy / Pin / Cancel
"""
import os, tempfile, time
from pathlib import Path

from PySide6.QtCore import Qt, QRect, QPoint, Signal, QEvent
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QPixmap,
    QGuiApplication, QMouseEvent, QKeyEvent,
)
from PySide6.QtWidgets import (
    QWidget, QApplication, QVBoxLayout, QHBoxLayout,
    QMessageBox, QDialog, QTextEdit, QPushButton, QLabel,
    QScrollArea, QFileDialog,
)

from src.core.plugin_base import BasePlugin
from src.plugins.screenshot.editor import EditorCanvas, EditorToolbar, ToolType
from src.plugins.screenshot.ocr_engine import OCREngine

# ── Selector overlay ─────────────────────────

class ScreenshotSelector(QWidget):
    """Dark mask over all screens. No screen content rendered — avoids DPI mismatch."""
    region_selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._start = QPoint()
        self._end = QPoint()
        self._selecting = False

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)

        r = QRect()
        for s in QGuiApplication.screens():
            r = r.united(s.geometry())
        self.setGeometry(r)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))

        if self._start.isNull() or self._end.isNull():
            p.setPen(QPen(QColor(200, 200, 200)))
            p.setFont(QFont("Microsoft YaHei", 11))
            p.drawText(self.rect(), Qt.AlignCenter,
                       "Drag to select region  ·  Esc to cancel")
            p.end()
            return

        sel = QRect(self._start, self._end).normalized()

        # Cut out selection
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(sel, Qt.black)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # Border
        p.setPen(QPen(QColor(80, 160, 255), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(sel)

        # Size label
        info = f"{sel.width()} x {sel.height()}"
        lx = sel.right() - 100 if sel.width() > 120 else sel.left()
        ly = sel.bottom() + 22 if sel.bottom() + 40 < self.height() else sel.top() - 26
        lr = QRect(lx, ly, 100, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(40, 40, 40, 200)))
        p.drawRoundedRect(lr, 4, 4)
        p.setPen(QPen(QColor(200, 200, 200)))
        p.setFont(QFont("Consolas", 10))
        p.drawText(lr, Qt.AlignCenter, info)
        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._start = event.globalPosition().toPoint()
            self._end = event.globalPosition().toPoint()
            self._selecting = True
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._selecting:
            self._end = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._selecting:
            self._selecting = False
            sel = QRect(self._start, self._end).normalized()
            if sel.width() > 5 and sel.height() > 5:
                self.hide()
                self.region_selected.emit(sel)
                return
        self._start = QPoint()
        self._end = QPoint()
        self.update()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            self.close()


# ── Pinned window ────────────────────────────

class PinnedScreenshot(QWidget):
    closed = Signal()

    def __init__(self, pixmap: QPixmap):
        super().__init__()
        self._pixmap = pixmap
        self._drag = False
        self._last = QPoint()

        self.setWindowFlags(
            Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        dpr = pixmap.devicePixelRatioF() or 1.0
        logical_w = int(pixmap.width() / dpr)
        logical_h = int(pixmap.height() / dpr)
        self.setFixedSize(logical_w, logical_h)

        s = QApplication.primaryScreen()
        if s:
            g = s.availableGeometry()
            self.move((g.width() - logical_w) // 2,
                      (g.height() - logical_h) // 2)

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pixmap)
        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._drag = True
            self._last = event.globalPosition().toPoint()
        elif event.button() == Qt.RightButton:
            self.closed.emit(); self.close()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag:
            cur = event.globalPosition().toPoint()
            self.move(self.pos() + cur - self._last)
            self._last = cur

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag = False

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        self.closed.emit(); self.close()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.closed.emit(); self.close()


# ── Canvas window (independent of toolbar) ──

class CanvasWindow(QWidget):
    finished = Signal(QPixmap)
    cancelled = Signal()
    pin_requested = Signal(QPixmap)
    save_shortcut = Signal()
    copy_shortcut = Signal()
    pin_shortcut = Signal()
    undo_shortcut = Signal()
    ocr_region_selected = Signal(QRect)

    def __init__(self, pixmap: QPixmap, origin: QPoint):
        super().__init__()
        self._pixmap = pixmap
        self._origin = origin
        self._drag = False
        self._drag_last = QPoint()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        pw = pixmap.width()
        ph = pixmap.height()
        cw = max(1, int(pw * 0.8))
        ch = max(1, int(ph * 0.8))
        self.setFixedSize(cw, ch)
        self.move(origin)
        self.setFocus()

        self._canvas = EditorCanvas(pixmap, self)
        self._canvas.setGeometry(0, 0, cw, ch)

    def set_tool(self, t): self._canvas.set_tool(t)
    def set_color(self, c): self._canvas.set_color(c)
    def set_width(self, w): self._canvas.set_line_width(w)
    def undo(self): self._canvas.undo()
    def redo(self): self._canvas.redo()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._drag = True
            self._drag_last = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag:
            cur = event.globalPosition().toPoint()
            self.move(self.pos() + cur - self._drag_last)
            self._drag_last = cur

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag = False

    def keyPressEvent(self, event: QKeyEvent):
        mod = event.modifiers()
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            self.close()
        elif event.key() == Qt.Key_Z and mod & Qt.ControlModifier:
            self.undo_shortcut.emit()
        elif event.key() == Qt.Key_S and mod & Qt.ControlModifier:
            self.save_shortcut.emit()
        elif event.key() == Qt.Key_C and mod & Qt.ControlModifier:
            self.copy_shortcut.emit()
        elif event.key() == Qt.Key_P and mod & Qt.ControlModifier:
            self.pin_shortcut.emit()
        else:
            self._canvas.keyPressEvent(event)


class ToolbarWindow(QWidget):
    tool_changed = Signal(object)
    color_changed = Signal(QColor)
    width_changed = Signal(int)
    undo_requested = Signal()
    redo_requested = Signal()
    ocr_requested = Signal()
    save_requested = Signal()
    copy_requested = Signal()
    pin_requested = Signal()
    cancel_requested = Signal()
    save_dir_requested = Signal()
    font_changed = Signal(QFont)

    def __init__(self, near: QPoint):
        super().__init__()
        self._drag = False
        self._drag_last = QPoint()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setStyleSheet("background: #2a2a2e; border: 1px solid #444;")
        self.setFixedHeight(46)
        self.setMinimumWidth(620)
        self._tb = EditorToolbar()
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.addWidget(self._tb)
        self.adjustSize()

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = max(geo.left(), min(near.x(), geo.right() - self.width()))
            y = near.y() - self.height() - 5
            if y < geo.top():
                y = near.y() + 5
            self.move(x, y)

        self._tb.tool_changed.connect(self.tool_changed)
        self._tb.color_changed.connect(self.color_changed)
        self._tb.width_changed.connect(self.width_changed)
        self._tb.undo_requested.connect(self.undo_requested)
        self._tb.redo_requested.connect(self.redo_requested)
        self._tb.ocr_requested.connect(self.ocr_requested)
        self._tb.save_requested.connect(self.save_requested)
        self._tb.copy_requested.connect(self.copy_requested)
        self._tb.pin_requested.connect(self.pin_requested)
        self._tb.cancel_requested.connect(self.cancel_requested)
        self._tb.save_dir_requested.connect(self.save_dir_requested)
        self._tb.font_changed.connect(self.font_changed)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is None or child is self._tb:
                self._drag = True
                self._drag_last = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag:
            cur = event.globalPosition().toPoint()
            self.move(self.pos() + cur - self._drag_last)
            self._drag_last = cur

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag = False


class OCREngineWrapper:
    def __init__(self):
        self._engine = None
    def ensure(self):
        if self._engine is None:
            self._engine = OCREngine()
        return self._engine


# ── Plugin ───────────────────────────────────

class ScreenshotPlugin(BasePlugin):
    name = "screenshot"
    display_name = "Screenshot"
    icon = "📷"

    def __init__(self, config: dict):
        super().__init__(config)
        self._selector = None
        self._canvas_win = None
        self._toolbar_win = None
        self._pinned = []
        self._ocr = None
        self._ocr_preloaded = False
        self._save_dir = Path(config.get(
            "save_dir", str(Path.home() / "Pictures" / "Screenshots")))
        self._save_dir.mkdir(parents=True, exist_ok=True)

    def activate(self):
        # Pre-load OCR engine on first activation
        if not self._ocr_preloaded:
            self._preload_ocr()
        self._selector = ScreenshotSelector()
        self._selector.region_selected.connect(self._on_region)
        self._selector.cancelled.connect(self._cleanup)
        self._selector.showFullScreen()

    def _preload_ocr(self):
        if self._ocr is None:
            self._ocr = OCREngine()
            self._ocr.result_ready.connect(self._on_ocr_result)
            self._ocr.error_occurred.connect(
                lambda e: QMessageBox.warning(None, "OCR Error", e))
        self._ocr_preloaded = True
        # Trigger background init
        self._ocr.preload()

    def _on_region(self, rect: QRect):
        self._cleanup_selector()
        pixmap = QApplication.primaryScreen().grabWindow(
            0, rect.x(), rect.y(), rect.width(), rect.height()
        )
        origin = rect.topLeft()
        self._open_editor(pixmap, origin)

    def _open_editor(self, pixmap: QPixmap, origin: QPoint):
        # Canvas window at original position
        self._canvas_win = CanvasWindow(pixmap, origin)
        self._canvas_win.finished.connect(self._on_saved)
        self._canvas_win.cancelled.connect(self._cleanup)
        self._canvas_win.pin_requested.connect(self._on_pin)
        self._canvas_win._canvas.ocr_region_selected.connect(self._on_ocr_region)

        # Toolbar window floating nearby
        self._toolbar_win = ToolbarWindow(origin)

        # Wire toolbar -> canvas
        self._toolbar_win.tool_changed.connect(self._canvas_win.set_tool)
        self._toolbar_win.color_changed.connect(self._canvas_win.set_color)
        self._toolbar_win.width_changed.connect(self._canvas_win.set_width)
        self._toolbar_win.font_changed.connect(
            self._canvas_win._canvas.set_text_font)
        self._toolbar_win.undo_requested.connect(self._canvas_win.undo)
        self._toolbar_win.redo_requested.connect(self._canvas_win.redo)
        self._toolbar_win.ocr_requested.connect(lambda: self._run_ocr(pixmap))
        self._toolbar_win.save_requested.connect(
            lambda: self._canvas_win.finished.emit(
                self._canvas_win._canvas.get_result_pixmap()))
        self._toolbar_win.copy_requested.connect(lambda: self._on_copy())
        self._toolbar_win.pin_requested.connect(lambda: self._on_pin_from_canvas())
        self._toolbar_win.cancel_requested.connect(
            lambda: self._canvas_win.cancelled.emit())
        self._toolbar_win.save_dir_requested.connect(self._on_change_save_dir)

        # Wire keyboard shortcuts from canvas
        self._canvas_win.undo_shortcut.connect(self._canvas_win.undo)
        self._canvas_win.save_shortcut.connect(
            lambda: self._canvas_win.finished.emit(
                self._canvas_win._canvas.get_result_pixmap()))
        self._canvas_win.copy_shortcut.connect(lambda: self._on_copy())
        self._canvas_win.pin_shortcut.connect(lambda: self._on_pin_from_canvas())

        self._widget = self._canvas_win
        self._canvas_win.show()
        self._toolbar_win.show()

    def _on_ocr_region(self, rect: QRect):
        """Handle OCR region selection — crop and recognize"""
        if not self._canvas_win:
            return
        full_pixmap = self._canvas_win._pixmap
        canvas = self._canvas_win._canvas
        # Convert widget coords → pixmap coords
        dpr = full_pixmap.devicePixelRatioF() or 1.0
        sx = (full_pixmap.width() / dpr) / max(canvas.width(), 1)
        sy = (full_pixmap.height() / dpr) / max(canvas.height(), 1)
        px = max(0, int(rect.x() * sx * dpr))
        py = max(0, int(rect.y() * sy * dpr))
        pw = min(int(rect.width() * sx * dpr), full_pixmap.width() - px)
        ph = min(int(rect.height() * sy * dpr), full_pixmap.height() - py)
        if pw < 5 or ph < 5:
            return
        cropped = full_pixmap.copy(QRect(px, py, pw, ph))
        self._run_ocr(cropped)

    def _run_ocr(self, pixmap):
        if self._ocr is None:
            self._ocr = OCREngine()
            self._ocr.result_ready.connect(self._on_ocr_result)
            self._ocr.error_occurred.connect(
                lambda e: QMessageBox.warning(None, "OCR Error", e))
        # Show loading on canvas
        if self._canvas_win:
            self._canvas_win._canvas.set_ocr_running(True)
        tmp = os.path.join(tempfile.gettempdir(), "_screenshot_ocr.png")
        pixmap.save(tmp)
        self._ocr.recognize(tmp)

    def _on_ocr_result(self, results):
        # Hide loading
        if self._canvas_win:
            self._canvas_win._canvas.set_ocr_running(False)
        if not results:
            QMessageBox.information(None, "OCR", "No text found")
            return
        dlg = QDialog()
        dlg.setWindowTitle("OCR Result")
        dlg.resize(500, 350)
        dlg.setStyleSheet("QDialog{background:#2a2a2e;color:#ddd;}")
        lo = QVBoxLayout(dlg)
        lo.addWidget(QLabel(f"Found {len(results)} lines:"))
        te = QTextEdit()
        te.setFont(QFont("Microsoft YaHei", 12))
        te.setStyleSheet("background:#1e1e22;color:#ddd;border:1px solid #555;border-radius:6px;padding:8px;")
        te.setPlainText("\n".join(
            f"{r['text']}  [{r['confidence']:.2f}]" for r in results))
        lo.addWidget(te)
        br = QHBoxLayout()
        cp = QPushButton("Copy All")
        cp.setStyleSheet("background:#4a6fbf;color:#fff;border:none;border-radius:6px;padding:8px 20px;")
        cp.clicked.connect(lambda: QApplication.clipboard().setText(
            "\n".join(r["text"] for r in results)))
        br.addWidget(cp)
        cl = QPushButton("Close")
        cl.setStyleSheet("background:#555;color:#ddd;border:none;border-radius:6px;padding:8px 20px;")
        cl.clicked.connect(dlg.accept)
        br.addWidget(cl)
        br.addStretch()
        lo.addLayout(br)
        dlg.exec()

    def _on_saved(self, pixmap: QPixmap):
        fn = self._save_dir / f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        pixmap.save(str(fn))
        self._cleanup()

    def _on_change_save_dir(self):
        d = QFileDialog.getExistingDirectory(
            None, "选择截图保存文件夹", str(self._save_dir))
        if d:
            self._save_dir = Path(d)

    def _on_copy(self):
        if self._canvas_win:
            r = self._canvas_win._canvas.get_result_pixmap()
            QApplication.clipboard().setPixmap(r)

    def _on_pin(self, pixmap: QPixmap):
        pos = self._canvas_win.pos() if self._canvas_win else QPoint()
        w = PinnedScreenshot(pixmap)
        w.move(pos)
        w.closed.connect(lambda pw=w: self._pinned.remove(pw) if pw in self._pinned else None)
        self._pinned.append(w)
        w.show()
        self._cleanup()

    def _on_pin_from_canvas(self):
        if self._canvas_win:
            r = self._canvas_win._canvas.get_result_pixmap()
            self._canvas_win.pin_requested.emit(r)

    def _cleanup_selector(self):
        if self._selector:
            self._selector.close()
            self._selector.deleteLater()
            self._selector = None

    def _cleanup(self):
        self._cleanup_selector()
        if self._canvas_win:
            self._canvas_win.close()
            self._canvas_win.deleteLater()
            self._canvas_win = None
            self._widget = None
        if self._toolbar_win:
            self._toolbar_win.close()
            self._toolbar_win.deleteL