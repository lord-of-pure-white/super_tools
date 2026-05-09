"""录屏工具 —— 全屏/区域录制, 支持视频和GIF导出"""
import time
import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer, QRect
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPixmap, QMouseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QComboBox, QSpinBox, QFileDialog, QMessageBox, QApplication,
    QFrame, QCheckBox,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


class RegionSelector(QWidget):
    """录屏区域选择器"""
    region_selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._start = None
        self._end = None
        self._selecting = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        screen = QApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())
        self.setCursor(Qt.CrossCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))
        if self._start and self._end:
            r = QRect(self._start, self._end).normalized()
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            painter.fillRect(r, Qt.black)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            painter.setPen(QPen(QColor(80, 200, 120), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(r)
            painter.drawText(r.adjusted(4, 4, 0, 0), Qt.AlignTop | Qt.AlignLeft,
                           f"{r.width()} x {r.height()}")
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._start = event.position().toPoint()
            self._end = event.position().toPoint()
            self._selecting = True
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._selecting:
            self._end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._selecting:
            self._selecting = False
            if self._start and self._end:
                r = QRect(self._start, self._end).normalized()
                if r.width() > 10 and r.height() > 10:
                    self.hide()
                    self.region_selected.emit(r)
                    return
        self._start = None
        self._end = None
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            self.close()


class ScreenRecorderWidget(QWidget):
    """录屏工具主界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._recording = False
        self._frames: list = []
        self._record_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._region: QRect | None = None
        self._fps = 10
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("🎬 录屏工具")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        hint = QLabel("选择录制区域（全屏或自定义）· 支持 MP4/GIF 导出")
        hint.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(hint)

        # 模式选择
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("录制模式:"))
        self._mode_combo = QComboBox()
        self._mode_combo.addItems(["全屏", "自定义区域"])
        self._mode_combo.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
        mode_layout.addWidget(self._mode_combo)
        mode_layout.addStretch()
        layout.addLayout(mode_layout)

        # 区域选择按钮
        self._region_btn = QPushButton("📐 选择区域")
        self._region_btn.setStyleSheet("background:#3a6fbf; color:#fff; border:none; border-radius:4px; padding:6px 14px;")
        self._region_btn.clicked.connect(self._select_region)
        layout.addWidget(self._region_btn)

        self._region_label = QLabel("区域: 未选择")
        self._region_label.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(self._region_label)

        # 参数设置
        params_layout = QHBoxLayout()
        params_layout.addWidget(QLabel("帧率:"))
        self._fps_spin = QSpinBox()
        self._fps_spin.setRange(1, 60)
        self._fps_spin.setValue(10)
        self._fps_spin.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:2px 6px;")
        params_layout.addWidget(self._fps_spin)

        params_layout.addWidget(QLabel("格式:"))
        self._format_combo = QComboBox()
        self._format_combo.addItems(["GIF (轻量)", "MP4 (需要 ffmpeg)"])
        self._format_combo.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
        params_layout.addWidget(self._format_combo)
        params_layout.addStretch()
        layout.addLayout(params_layout)

        # 录制控制
        ctrl_layout = QHBoxLayout()
        self._record_btn = QPushButton("🔴 开始录制")
        self._record_btn.setStyleSheet("""
            QPushButton { background: #c44; color: #fff; border: none; border-radius: 6px; padding: 10px 24px; font-size: 14px; font-weight: bold; }
            QPushButton:hover { background: #d44; }
        """)
        self._record_btn.clicked.connect(self._toggle_record)
        ctrl_layout.addWidget(self._record_btn)

        self._save_btn = QPushButton("💾 保存")
        self._save_btn.setStyleSheet("background:#4caf50; color:#fff; border:none; border-radius:6px; padding:10px 20px; font-weight:bold;")
        self._save_btn.clicked.connect(self._save)
        self._save_btn.setEnabled(False)
        ctrl_layout.addWidget(self._save_btn)

        ctrl_layout.addStretch()
        layout.addLayout(ctrl_layout)

        # 状态
        self._status_label = QLabel("就绪")
        self._status_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(self._status_label)

        layout.addStretch()

    def _select_region(self) -> None:
        self._selector = RegionSelector()
        self._selector.region_selected.connect(self._on_region_selected)
        self._selector.cancelled.connect(lambda: self._selector.close())
        self._selector.showFullScreen()

    def _on_region_selected(self, rect: QRect) -> None:
        self._region = rect
        self._region_label.setText(f"区域: {rect.x()},{rect.y()} {rect.width()}x{rect.height()}")
        self._selector.close()

    def _toggle_record(self) -> None:
        if self._recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self) -> None:
        self._frames.clear()
        self._fps = self._fps_spin.value()
        self._stop_event.clear()
        self._recording = True
        self._record_btn.setText("⏹ 停止录制")
        self._save_btn.setEnabled(False)
        self._status_label.setText("🔴 录制中...")

        self._record_thread = threading.Thread(target=self._record_loop, daemon=True)
        self._record_thread.start()

    def _record_loop(self) -> None:
        interval = 1.0 / max(self._fps, 1)
        screen = QApplication.primaryScreen()
        while not self._stop_event.is_set():
            try:
                if self._region and self._mode_combo.currentText() == "自定义区域":
                    pix = screen.grabWindow(0, self._region.x(), self._region.y(),
                                           self._region.width(), self._region.height())
                else:
                    pix = screen.grabWindow(0)
                img = pix.toImage()
                # Store as bytes for efficiency
                from PySide6.QtCore import QByteArray, QBuffer, QIODevice
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.WriteOnly)
                img.save(buf, "PNG")
                self._frames.append(bytes(ba))
                if len(self._frames) > 3000:  # 限制内存
                    del self._frames[:500]
            except Exception:
                pass
            self._stop_event.wait(interval)
        self._status_label.setText(f"录制完成: {len(self._frames)} 帧")

    def _stop_recording(self) -> None:
        self._stop_event.set()
        self._recording = False
        self._record_btn.setText("🔴 开始录制")
        self._save_btn.setEnabled(len(self._frames) > 0)

    def _save(self) -> None:
        if not self._frames:
            return

        is_gif = self._format_combo.currentText().startswith("GIF")
        ext = "gif" if is_gif else "mp4"
        path, _ = QFileDialog.getSaveFileName(self, "保存录制", f"recording_{time.strftime('%Y%m%d_%H%M%S')}.{ext}",
                                               f"{ext.upper()} Files (*.{ext})")
        if not path:
            return

        self._status_label.setText("正在保存...")
        threading.Thread(target=self._do_save, args=(path, is_gif), daemon=True).start()

    def _do_save(self, path: str, is_gif: bool) -> None:
        try:
            if is_gif:
                self._save_gif(path)
            else:
                self._save_mp4(path)
            self._status_label.setText(f"已保存: {path}")
        except Exception as e:
            self._status_label.setText(f"保存失败: {e}")

    def _save_gif(self, path: str) -> None:
        """将帧序列保存为 GIF"""
        from PIL import Image
        import io
        images = []
        for frame_data in self._frames[-600:]:  # 最多 600 帧
            try:
                img = Image.open(io.BytesIO(frame_data))
                # Reduce size for GIF
                img = img.convert("P", palette=Image.ADAPTIVE, colors=128)
                images.append(img)
            except Exception:
                continue
        if images:
            duration = int(1000 / self._fps)
            images[0].save(path, save_all=True, append_images=images[1:],
                          duration=duration, loop=0, optimize=True)

    def _save_mp4(self, path: str) -> None:
        """导出 MP4 需要 ffmpeg"""
        import subprocess
        import tempfile
        import io
        from PIL import Image

        tmp_dir = tempfile.mkdtemp()
        frame_paths = []
        for i, frame_data in enumerate(self._frames[-600:]):
            fp = f"{tmp_dir}/frame_{i:04d}.png"
            with open(fp, "wb") as f:
                f.write(frame_data)
            frame_paths.append(fp)

        if frame_paths:
            subprocess.run([
                "ffmpeg", "-y", "-framerate", str(self._fps),
                "-i", f"{tmp_dir}/frame_%04d.png",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", path,
            ], capture_output=True)

        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)

    def closeEvent(self, event) -> None:
        if self._recording:
            self._stop_recording()
        event.accept()


class ScreenRecorderPlugin(BasePlugin):
    name = "screen_recorder"
    display_name = "录屏工具"
    icon = "🎬"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = ScreenRecorderWidget()
            self._window.setWindowTitle("录屏工具 - 万能工作台")
            self._window.resize(450, 400)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
