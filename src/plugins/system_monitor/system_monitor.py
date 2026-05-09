"""系统监控 —— CPU/内存/磁盘/进程实时监控（后台采集、UI 不卡）"""
import psutil
from PySide6.QtCore import Qt, Signal, QThread, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTreeWidget, QTreeWidgetItem, QFrame, QProgressBar,
)
from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


# ── 后台数据采集线程 ──────────────────────────

class MonitorWorker(QThread):
    """在后台线程采集系统数据，避免阻塞 UI"""
    data_ready = Signal(dict)

    def __init__(self):
        super().__init__()
        self._running = True

    def run(self):
        while self._running:
            data = {}
            try:
                # CPU（非阻塞采样）
                data["cpu_percent"] = psutil.cpu_percent(interval=None)
                data["cpu_per_core"] = psutil.cpu_percent(interval=None, percpu=True)

                # 内存
                mem = psutil.virtual_memory()
                data["mem_percent"] = mem.percent
                data["mem_used_gb"] = round(mem.used / 1024**3, 1)
                data["mem_total_gb"] = round(mem.total / 1024**3, 1)

                # 磁盘（只采集主要分区）
                disks = []
                for part in psutil.disk_partitions():
                    try:
                        usage = psutil.disk_usage(part.mountpoint)
                        disks.append({
                            "mount": part.mountpoint,
                            "percent": usage.percent,
                            "used_gb": round(usage.used / 1024**3, 1),
                            "total_gb": round(usage.total / 1024**3, 1),
                        })
                    except Exception:
                        pass
                data["disks"] = disks

                # 进程 Top 20（降低频率，每 3 个周期采集一次）
                procs = []
                for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'status']):
                    try:
                        procs.append(proc.info)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                procs.sort(key=lambda p: p.get('cpu_percent', 0) or 0, reverse=True)
                data["processes"] = procs[:20]

            except Exception:
                pass

            self.data_ready.emit(data)
            self.msleep(2000)  # 每 2 秒刷新一次

    def stop(self):
        self._running = False


# ── 微型折线图 ────────────────────────────────

class MiniChart(QWidget):
    def __init__(self, color: QColor, max_points: int = 40, parent=None):
        super().__init__(parent)
        self._data: list[float] = []
        self._color = color
        self._max_points = max_points
        self.setMinimumHeight(70)
        self.setMaximumHeight(70)

    def push(self, value: float):
        self._data.append(value)
        if len(self._data) > self._max_points:
            self._data = self._data[-self._max_points:]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        h, w = self.height(), self.width()

        # 网格线
        painter.setPen(QPen(QColor(40, 43, 48), 1))
        for i in range(1, 4):
            y = int(h * i / 4)
            painter.drawLine(0, y, w, y)

        if len(self._data) < 2:
            painter.end()
            return

        step = w / max(self._max_points - 1, 1)
        max_val = max(max(self._data), 1)

        # 填充区域
        path = QPainterPath()
        for i, val in enumerate(self._data):
            x = i * step
            y = h - (val / max_val) * h
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo((len(self._data) - 1) * step, h)
        fill.lineTo(0, h)
        fill.closeSubpath()
        c = QColor(self._color)
        c.setAlpha(25)
        painter.fillPath(fill, c)

        # 折线
        painter.setPen(QPen(self._color, 2))
        painter.drawPath(path)

        # 当前值
        painter.setPen(QColor(220, 220, 220))
        painter.setFont(QFont("Consolas", 10))
        painter.drawText(6, 16, f"{self._data[-1]:.0f}%")
        painter.end()


# ── 主界面 ────────────────────────────────────

class SystemMonitorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._monitoring = True
        self._process_tick = 0

        # 后台采集线程
        self._worker = MonitorWorker()
        self._worker.data_ready.connect(self._on_data)
        self._worker.start()

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        title = QLabel("System Monitor")
        title.setStyleSheet("color: #a0d0ff; font-size: 15px; font-weight: bold;")
        layout.addWidget(title)

        # ── CPU ──
        cpu = QFrame()
        cpu.setStyleSheet("background: #252529; border-radius: 8px; padding: 8px;")
        cl = QVBoxLayout(cpu)
        ch = QHBoxLayout()
        cpu_label = QLabel("CPU")
        cpu_label.setStyleSheet("color:#aaa;")
        ch.addWidget(cpu_label)
        self._cpu_pct = QLabel("--")
        self._cpu_pct.setStyleSheet("color:#5af; font-size:22px; font-weight:bold;")
        ch.addWidget(self._cpu_pct)
        ch.addStretch()
        core_label = QLabel(f"Cores: {psutil.cpu_count(logical=False)}P/{psutil.cpu_count()}L")
        core_label.setStyleSheet("color:#555;")
        ch.addWidget(core_label)
        cl.addLayout(ch)
        self._cpu_chart = MiniChart(QColor(80, 160, 255))
        cl.addWidget(self._cpu_chart)

        # 核心条（只显示前 8 个）
        bars = QWidget()
        bars_layout = QHBoxLayout(bars)
        bars_layout.setSpacing(1)
        bars_layout.setContentsMargins(0, 0, 0, 0)
        self._core_bars = []
        for _ in range(psutil.cpu_count()):
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(14)
            bar.setStyleSheet("QProgressBar{background:#1a1a1e;border:none;border-radius:2px;} QProgressBar::chunk{background:#4a8fcf;border-radius:2px;}")
            self._core_bars.append(bar)
            bars_layout.addWidget(bar)
        cl.addWidget(bars)
        layout.addWidget(cpu)

        # ── Memory ──
        mem = QFrame()
        mem.setStyleSheet("background: #252529; border-radius: 8px; padding: 8px;")
        ml = QVBoxLayout(mem)
        mh = QHBoxLayout()
        mem_label = QLabel("Memory")
        mem_label.setStyleSheet("color:#aaa;")
        mh.addWidget(mem_label)
        self._mem_pct = QLabel("--")
        self._mem_pct.setStyleSheet("color:#5f5; font-size:18px; font-weight:bold;")
        mh.addWidget(self._mem_pct)
        mh.addStretch()
        self._mem_detail = QLabel()
        self._mem_detail.setStyleSheet("color:#555;")
        mh.addWidget(self._mem_detail)
        ml.addLayout(mh)
        self._mem_chart = MiniChart(QColor(80, 220, 80))
        ml.addWidget(self._mem_chart)
        layout.addWidget(mem)

        # ── Disk ──
        disk = QFrame()
        disk.setStyleSheet("background: #252529; border-radius: 8px; padding: 8px;")
        dl = QVBoxLayout(disk)
        disk_label = QLabel("Disk")
        disk_label.setStyleSheet("color:#aaa;")
        dl.addWidget(disk_label)
        self._disk_container = QVBoxLayout()
        dl.addLayout(self._disk_container)
        layout.addWidget(disk)

        # ── 进程列表 ──
        proc_title = QLabel("Top Processes (CPU)")
        proc_title.setStyleSheet("color:#777; font-weight:bold;")
        layout.addWidget(proc_title)

        self._proc_tree = QTreeWidget()
        self._proc_tree.setHeaderLabels(["Name", "PID", "CPU%", "Mem%"])
        self._proc_tree.setStyleSheet("""
            QTreeWidget{background:#1e1e22;color:#ddd;border:1px solid #3a3a3e;border-radius:6px;font-size:12px;}
            QTreeWidget::item{padding:2px;}
            QHeaderView::section{background:#2a2a2e;color:#777;border:none;padding:3px;}
        """)
        self._proc_tree.setColumnWidth(0, 220)
        self._proc_tree.setColumnWidth(1, 65)
        self._proc_tree.setColumnWidth(2, 55)
        self._proc_tree.setColumnWidth(3, 55)
        self._proc_tree.setMaximumHeight(200)
        layout.addWidget(self._proc_tree)

        kill_btn = QPushButton("Kill Selected Process")
        kill_btn.setStyleSheet("background:#a44;color:#fff;border:none;border-radius:4px;padding:4px 12px;font-size:11px;")
        kill_btn.clicked.connect(self._kill_selected)
        kill_btn.setMaximumWidth(160)
        layout.addWidget(kill_btn)

    # ── 后台数据回调（主线程安全）──────────────

    def _on_data(self, data: dict):
        if not self._monitoring:
            return

        # CPU
        cpu = data.get("cpu_percent", 0)
        self._cpu_pct.setText(f"{cpu:.0f}%")
        self._cpu_chart.push(cpu)

        per_core = data.get("cpu_per_core", [])
        for i, bar in enumerate(self._core_bars):
            if i < len(per_core):
                bar.setValue(int(per_core[i]))
            else:
                bar.setValue(0)

        # Memory
        mem_pct = data.get("mem_percent", 0)
        self._mem_pct.setText(f"{mem_pct:.0f}%")
        self._mem_detail.setText(f"{data.get('mem_used_gb',0)} / {data.get('mem_total_gb',0)} GB")
        self._mem_chart.push(mem_pct)

        # Disk
        self._refresh_disk_bars(data.get("disks", []))

        # Processes（后台已排序 top 20）
        procs = data.get("processes", [])
        self._proc_tree.clear()
        for p in procs:
            item = QTreeWidgetItem(self._proc_tree)
            item.setText(0, p.get("name", "?"))
            item.setText(1, str(p.get("pid", "")))
            cpu_v = p.get("cpu_percent") or 0
            item.setText(2, f"{cpu_v:.1f}")
            item.setText(3, f"{p.get('memory_percent', 0):.1f}")
            if cpu_v > 30:
                item.setForeground(2, QColor(255, 100, 100))

    def _refresh_disk_bars(self, disks: list):
        # 清除旧控件
        while self._disk_container.count():
            item = self._disk_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_sub(item.layout())
        # 重建
        for d in disks:
            row = QHBoxLayout()
            lbl = QLabel(d["mount"])
            lbl.setStyleSheet("color:#777;font-size:11px;")
            row.addWidget(lbl)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(d["percent"]))
            bar.setFormat(f'{d["percent"]:.0f}% ({d["used_gb"]}/{d["total_gb"]}G)')
            bar.setTextVisible(True)
            danger = d["percent"] > 90
            color = "#e55" if danger else ("#fa0" if d["percent"] > 70 else "#5a5")
            bar.setStyleSheet(f"QProgressBar{{background:#1a1a1e;border:none;border-radius:4px;height:22px;text-align:center;font-size:11px;}} QProgressBar::chunk{{background:{color};border-radius:4px;}}")
            row.addWidget(bar, 1)
            self._disk_container.addLayout(row)

    @staticmethod
    def _clear_sub(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _kill_selected(self):
        item = self._proc_tree.currentItem()
        if item:
            try:
                psutil.Process(int(item.text(1))).terminate()
            except Exception:
                pass

    def closeEvent(self, event):
        self._monitoring = False
        self._worker.stop()
        self._worker.wait(1000)
        event.accept()


class SystemMonitorPlugin(BasePlugin):
    name = "system_monitor"
    display_name = "System"
    icon = "📊"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self):
        if self._window is None:
            self._window = SystemMonitorWidget()
            self._window.setWindowTitle("System Monitor - SuperTools")
            self._window.resize(650, 720)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
