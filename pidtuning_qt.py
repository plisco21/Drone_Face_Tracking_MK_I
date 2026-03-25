"""
PID Tuning Software  —  MK_I
PyQt6 professional refit
"""
import sys
import socket
import pickle
import threading
import time
import struct

import numpy as np
from scipy.spatial.transform import Rotation as R
import matplotlib.pyplot as plt

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QHBoxLayout, QVBoxLayout, QFrame, QLineEdit,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

# ═══════════════════════════════════════════════════════════════
#  PALETTE
# ═══════════════════════════════════════════════════════════════
C_BG     = "#0b0b0b"
C_PANEL  = "#131313"
C_CARD   = "#1c1c1c"
C_BORDER = "#262626"
C_ACCENT = "#ff4400"
C_TEXT   = "#e8e8e8"
C_MUTED  = "#424242"
C_OK     = "#00bb44"
C_ERR    = "#cc1100"

# ═══════════════════════════════════════════════════════════════
#  NETWORK CONFIG
# ═══════════════════════════════════════════════════════════════
HOST      = "0.0.0.0"
PORT_DATA = 9998
PORT_CMD  = 9997

# ═══════════════════════════════════════════════════════════════
#  GLOBAL STYLESHEET
# ═══════════════════════════════════════════════════════════════
QSS = f"""
QMainWindow, QWidget {{
    background: {C_BG};
    color: {C_TEXT};
    font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
    font-size: 12px;
}}
QPushButton {{
    background: {C_CARD};
    color: {C_TEXT};
    border: 1px solid {C_BORDER};
    border-radius: 5px;
    padding: 8px 22px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton:hover  {{ background: {C_ACCENT}; border-color: {C_ACCENT}; color: #fff; }}
QPushButton:pressed {{ background: #b83000; }}
QPushButton[role="primary"] {{ background: {C_ACCENT}; border-color: {C_ACCENT}; color: #fff; }}
QPushButton[role="primary"]:hover {{ background: #cc2a00; }}
QPushButton[role="danger"]  {{ border-color: {C_ERR}; color: #e03020; }}
QPushButton[role="danger"]:hover  {{ background: {C_ERR}; border-color: {C_ERR}; color: #fff; }}
QLineEdit {{
    background: #101010;
    color: {C_TEXT};
    border: 1px solid {C_BORDER};
    border-radius: 4px;
    padding: 6px 10px;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}}
QLineEdit:focus {{ border-color: {C_ACCENT}; }}
"""


# ═══════════════════════════════════════════════════════════════
#  SHARED WIDGETS
# ═══════════════════════════════════════════════════════════════
def _hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.HLine)
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {C_BORDER}; border: none;")
    return f

def _vline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.VLine)
    f.setFixedWidth(1)
    f.setStyleSheet(f"background: {C_BORDER}; border: none;")
    return f


class MetricCard(QFrame):
    """Bordered card with a label, a large live value and optional unit."""
    def __init__(self, label: str, unit: str = "", val_size: int = 30):
        super().__init__()
        self.setObjectName("MetricCard")
        self.setStyleSheet(f"""
            QFrame#MetricCard {{
                background: {C_CARD};
                border: 1px solid {C_BORDER};
                border-radius: 8px;
            }}
            QLabel {{ background: transparent; border: none; }}
        """)
        vb = QVBoxLayout(self)
        vb.setContentsMargins(14, 10, 14, 10)
        vb.setSpacing(2)

        tag = QLabel(label.upper())
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet(f"color: {C_MUTED}; font: bold 8px; letter-spacing: 3px;")
        vb.addWidget(tag)

        self._val = QLabel("—")
        self._val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._val.setStyleSheet(
            f"color: {C_ACCENT}; font: bold {val_size}px 'Consolas', monospace;"
        )
        vb.addWidget(self._val)

        if unit:
            u = QLabel(unit)
            u.setAlignment(Qt.AlignmentFlag.AlignCenter)
            u.setStyleSheet("color: #303030; font: 8px;")
            vb.addWidget(u)

    def set_value(self, val: float, fmt: str = "{:.1f}"):
        self._val.setText(fmt.format(val))


class StatusDot(QWidget):
    def __init__(self, label: str):
        super().__init__()
        hb = QHBoxLayout(self)
        hb.setContentsMargins(0, 0, 0, 0)
        hb.setSpacing(5)

        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color: {C_ERR}; font: 11px; background: transparent;")
        hb.addWidget(self._dot)

        self._lbl = QLabel(label)
        self._lbl.setStyleSheet("color: #3a3a3a; font: bold 9px; letter-spacing: 1px; background: transparent;")
        hb.addWidget(self._lbl)
        hb.addSpacing(14)

    def set_ok(self, ok: bool):
        c = C_OK if ok else C_ERR
        tc = "#888" if ok else "#3a3a3a"
        self._dot.setStyleSheet(f"color: {c}; font: 11px; background: transparent;")
        self._lbl.setStyleSheet(f"color: {tc}; font: bold 9px; letter-spacing: 1px; background: transparent;")


class TitleBar(QWidget):
    def __init__(self, title: str, parent: QMainWindow):
        super().__init__(parent)
        self._win = parent
        self._drag = None
        self.setFixedHeight(42)
        self.setStyleSheet(f"background: #080808; border-bottom: 1px solid {C_BORDER};")

        hb = QHBoxLayout(self)
        hb.setContentsMargins(14, 0, 8, 0)
        hb.setSpacing(10)

        # Orange accent bar
        bar = QFrame()
        bar.setFixedSize(3, 20)
        bar.setStyleSheet(f"background: {C_ACCENT}; border: none;")
        hb.addWidget(bar)

        lbl = QLabel(title)
        lbl.setStyleSheet(f"color: {C_TEXT}; font: bold 12px; letter-spacing: 2px; background: transparent;")
        hb.addWidget(lbl)
        hb.addStretch()

        for text, slot, danger in [("—", parent.showMinimized, False), ("✕", parent.close, True)]:
            btn = QPushButton(text)
            btn.setFixedSize(30, 26)
            hover = "#cc1100" if danger else "#333"
            btn.setStyleSheet(
                f"QPushButton{{background:#1a1a1a;color:#666;border:none;border-radius:4px;font:11px;}}"
                f"QPushButton:hover{{background:{hover};color:white;}}"
            )
            btn.clicked.connect(slot)
            hb.addWidget(btn)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self._win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag and e.buttons() == Qt.MouseButton.LeftButton:
            self._win.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


# ═══════════════════════════════════════════════════════════════
#  3-D DRONE CANVAS
# ═══════════════════════════════════════════════════════════════
class DroneCanvas(FigureCanvas):
    def __init__(self, w: int = 400, h: int = 360):
        fw, fh = w / 100, h / 100
        self._fig = Figure(figsize=(fw, fh), facecolor=C_PANEL)
        super().__init__(self._fig)
        self.setFixedSize(w, h)
        self._fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
        self.ax = self._fig.add_subplot(111, projection="3d")
        self._setup_axes()
        self._build_model()

    def _setup_axes(self):
        ax = self.ax
        ax.set_xlim([-0.65, 0.65])
        ax.set_ylim([-0.65, 0.65])
        ax.set_zlim([-0.35, 0.35])
        ax.set_box_aspect([1, 1, 0.55])
        ax.set_facecolor(C_PANEL)
        ax.tick_params(colors=C_PANEL)
        ax.xaxis.pane.fill = False
        ax.yaxis.pane.fill = False
        ax.zaxis.pane.fill = False
        ax.xaxis.pane.set_edgecolor(C_PANEL)
        ax.yaxis.pane.set_edgecolor(C_PANEL)
        ax.zaxis.pane.set_edgecolor(C_PANEL)
        ax.grid(False)
        ax.set_axis_off()
        ax.view_init(elev=26, azim=45)
        try:
            ax.dist = 8
        except Exception:
            pass

    def _build_model(self):
        ax = self.ax
        # Central hub
        ax.plot([0], [0], [0], "o", color="#2e2e2e", markersize=26, zorder=5)
        # Arms
        self._a1 = ax.plot([-0.5, 0.5], [0, 0], [0, 0], "-", color="#3a3a3a",
                           linewidth=7, solid_capstyle="round")[0]
        self._a2 = ax.plot([0, 0], [-0.5, 0.5], [0, 0], "-", color="#3a3a3a",
                           linewidth=7, solid_capstyle="round")[0]
        # Motor glow + core
        tips = [(0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5)]
        self._glow = [
            ax.plot([x], [y], [0], "o", color=C_ACCENT, markersize=30,
                    alpha=0.12, zorder=3)[0]
            for x, y in tips
        ]
        self._motors = [
            ax.plot([x], [y], [0], "o", color=C_ACCENT, markersize=15, zorder=4)[0]
            for x, y in tips
        ]
        self.draw()

    def update_attitude(self, roll: float, pitch: float):
        try:
            rot = R.from_euler("xyz", [roll, pitch, 0], degrees=True)
            a1 = rot.apply([[-0.5, 0, 0], [0.5, 0, 0]])
            a2 = rot.apply([[0, -0.5, 0], [0, 0.5, 0]])
            mp = rot.apply([[0.5, 0, 0], [-0.5, 0, 0], [0, 0.5, 0], [0, -0.5, 0]])
            self._a1.set_data(a1[:, 0], a1[:, 1]);  self._a1.set_3d_properties(a1[:, 2])
            self._a2.set_data(a2[:, 0], a2[:, 1]);  self._a2.set_3d_properties(a2[:, 2])
            for i in range(4):
                for line in (self._motors[i], self._glow[i]):
                    line.set_data([mp[i, 0]], [mp[i, 1]])
                    line.set_3d_properties([mp[i, 2]])
            self.draw_idle()
        except Exception as e:
            print("DroneCanvas:", e)


# ═══════════════════════════════════════════════════════════════
#  NETWORK WORKER
# ═══════════════════════════════════════════════════════════════
class NetworkWorker(QObject):
    data_received  = pyqtSignal(float, float, float, float, float)
    data_connected = pyqtSignal(bool)
    cmd_connected  = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.conn_data = self.conn_cmd = None
        self._running = True
        self._log: list = []
        self._log_lock = threading.Lock()

    def _accept(self, port: int, tag: str):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((HOST, port))
        srv.listen(1)
        print(f"[{tag}] Listening :{port}")
        conn, addr = srv.accept()
        print(f"[{tag}] Connected {addr}")
        return conn

    def start_connections(self):
        self.conn_data = self._accept(PORT_DATA, "DATA")
        self.data_connected.emit(True)
        threading.Thread(target=self._loop_data, daemon=True).start()
        self.conn_cmd = self._accept(PORT_CMD, "CMD")
        self.cmd_connected.emit(True)

    def _loop_data(self):
        while self._running:
            try:
                raw = self.conn_data.recv(4)
                if len(raw) < 4:
                    break
                n = struct.unpack("!I", raw)[0]
                buf = b""
                while len(buf) < n:
                    chunk = self.conn_data.recv(n - len(buf))
                    if not chunk:
                        break
                    buf += chunk
                if len(buf) != n:
                    continue
                info = pickle.loads(buf)
                pitch = float(info.get("roll",  0))
                roll  = float(info.get("pitch", 0))
                P     = float(info.get("P", 0))
                Iv    = float(info.get("I", 0))
                D     = float(info.get("D", 0))
                with self._log_lock:
                    self._log.append((time.time(), roll, pitch))
                self.data_received.emit(roll, pitch, P, Iv, D)
            except Exception as e:
                print("Data recv:", e)
                break
        self.data_connected.emit(False)

    def send_command(self, msg: str):
        try:
            if self.conn_cmd:
                self.conn_cmd.sendall(msg.encode())
        except Exception as e:
            print("Cmd send:", e)

    def send_pid_value(self, name: str, value: str):
        try:
            self.send_command(f"{name} {float(value):.4f}")
        except ValueError:
            print(f"Bad PID value for {name}: {value}")

    def get_log(self):
        with self._log_lock:
            return list(self._log)

    def clear_log(self):
        with self._log_lock:
            self._log.clear()


# ═══════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════════
class PIDTuningWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("PID TUNING SOFTWARE")
        self._roll = self._pitch = self._P = self._I = self._D = 0.0
        self._build_ui()
        self._start_networking()
        QTimer(self, timeout=self._tick_drone, interval=50).start()

    # ── UI ──────────────────────────────────────────────────────────────
    def _build_ui(self):
        self.setStyleSheet(QSS)
        root = QWidget()
        self.setCentralWidget(root)
        vbox = QVBoxLayout(root)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        vbox.addWidget(TitleBar("PID TUNING SOFTWARE", self))
        vbox.addWidget(self._make_status_bar())
        vbox.addWidget(_hline())

        # ── Main row ──
        mid = QWidget()
        mid.setStyleSheet(f"background: {C_BG};")
        hrow = QHBoxLayout(mid)
        hrow.setContentsMargins(12, 12, 12, 10)
        hrow.setSpacing(12)
        hrow.addWidget(self._make_drone_panel(), stretch=0)
        hrow.addWidget(self._make_telemetry_panel(), stretch=1)
        vbox.addWidget(mid)

        vbox.addWidget(_hline())
        vbox.addWidget(self._make_cmd_bar())
        vbox.addWidget(_hline())
        vbox.addWidget(self._make_pid_bar())
        vbox.addWidget(_hline())
        vbox.addWidget(self._make_footer())

    def _make_status_bar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet(f"background: #080808;")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 0, 14, 0)

        self._dot_data = StatusDot("DATA  :9998")
        self._dot_cmd  = StatusDot("CMD   :9997")
        hb.addWidget(self._dot_data)
        hb.addWidget(self._dot_cmd)
        hb.addStretch()

        ver = QLabel("MK_I  v1.0")
        ver.setStyleSheet("color: #232323; font: 9px; background: transparent;")
        hb.addWidget(ver)
        return bar

    def _make_drone_panel(self) -> QFrame:
        panel = QFrame()
        panel.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border: 1px solid {C_BORDER};
                border-radius: 8px;
            }}
            QLabel {{ background: transparent; border: none; }}
        """)
        vb = QVBoxLayout(panel)
        vb.setContentsMargins(0, 12, 0, 10)
        vb.setSpacing(6)

        tag = QLabel("3D ATTITUDE")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet(f"color: {C_MUTED}; font: bold 8px; letter-spacing: 4px;")
        vb.addWidget(tag)

        self._canvas = DroneCanvas(w=400, h=360)
        vb.addWidget(self._canvas, alignment=Qt.AlignmentFlag.AlignCenter)
        return panel

    def _make_telemetry_panel(self) -> QFrame:
        panel = QFrame()
        panel.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border: 1px solid {C_BORDER};
                border-radius: 8px;
            }}
            QFrame#MetricCard {{
                background: {C_CARD};
                border: 1px solid {C_BORDER};
                border-radius: 8px;
            }}
            QLabel {{ background: transparent; border: none; }}
        """)
        vb = QVBoxLayout(panel)
        vb.setContentsMargins(16, 16, 16, 16)
        vb.setSpacing(14)

        # ── FLIGHT DATA ──
        sec1 = self._section_label("FLIGHT DATA")
        vb.addWidget(sec1)

        row1 = QWidget()
        row1.setStyleSheet("background: transparent;")
        hb1 = QHBoxLayout(row1)
        hb1.setContentsMargins(0, 0, 0, 0)
        hb1.setSpacing(10)
        self._c_pitch = MetricCard("PITCH", "°", val_size=34)
        self._c_roll  = MetricCard("ROLL",  "°", val_size=34)
        hb1.addWidget(self._c_pitch)
        hb1.addWidget(self._c_roll)
        vb.addWidget(row1)

        vb.addWidget(_hline())

        # ── PID GAINS ──
        sec2 = self._section_label("PID GAINS")
        vb.addWidget(sec2)

        row2 = QWidget()
        row2.setStyleSheet("background: transparent;")
        hb2 = QHBoxLayout(row2)
        hb2.setContentsMargins(0, 0, 0, 0)
        hb2.setSpacing(10)
        self._c_P = MetricCard("P", "", val_size=26)
        self._c_I = MetricCard("I", "", val_size=26)
        self._c_D = MetricCard("D", "", val_size=26)
        hb2.addWidget(self._c_P)
        hb2.addWidget(self._c_I)
        hb2.addWidget(self._c_D)
        vb.addWidget(row2)
        vb.addStretch()
        return panel

    def _make_cmd_bar(self) -> QWidget:
        bar = QWidget()
        bar.setStyleSheet(f"background: {C_PANEL};")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 9, 14, 9)
        hb.setSpacing(8)

        self._graph_btn = QPushButton("MOSTRA GRAFICO")
        self._graph_btn.setProperty("role", "primary")
        self._graph_btn.setStyle(self._graph_btn.style())
        self._graph_btn.clicked.connect(self._show_plot)
        hb.addWidget(self._graph_btn)

        hb.addWidget(_vline())
        hb.addSpacing(4)

        tkoff = QPushButton("TAKEOFF")
        tkoff.clicked.connect(lambda: self._worker.send_command("TAKEOFF"))
        hb.addWidget(tkoff)

        off = QPushButton("OFF")
        off.setProperty("role", "danger")
        off.setStyle(off.style())
        off.clicked.connect(lambda: self._worker.send_command("OFF"))
        hb.addWidget(off)

        pid = QPushButton("SET NEW PID")
        pid.clicked.connect(lambda: self._worker.send_command("SETTING"))
        hb.addWidget(pid)
        hb.addStretch()
        return bar

    def _make_pid_bar(self) -> QWidget:
        bar = QWidget()
        bar.setStyleSheet(f"background: {C_PANEL};")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 10, 14, 10)
        hb.setSpacing(8)

        lbl = QLabel("SET GAINS")
        lbl.setStyleSheet(f"color: {C_MUTED}; font: bold 8px; letter-spacing: 3px; background: transparent;")
        hb.addWidget(lbl)
        hb.addWidget(_vline())
        hb.addSpacing(8)

        self._pid_widgets: dict[str, tuple[QLineEdit, QPushButton]] = {}
        for label, cmd in [("P", "SET_P"), ("I", "SET_I"), ("D", "SET_D")]:
            name_lbl = QLabel(label)
            name_lbl.setStyleSheet(
                f"color: {C_ACCENT}; font: bold 14px 'Consolas'; background: transparent;"
            )
            hb.addWidget(name_lbl)

            entry = QLineEdit()
            entry.setFixedWidth(90)
            entry.setPlaceholderText("0.0000")
            hb.addWidget(entry)

            btn = QPushButton("INVIA")
            btn.setFixedHeight(32)
            hb.addWidget(btn)
            hb.addSpacing(10)

            self._pid_widgets[cmd] = (entry, btn)

        hb.addStretch()
        return bar

    def _make_footer(self) -> QLabel:
        lbl = QLabel(
            "Designed and Developed by: Davide Placidi & Kenneth John Miravalles Gomez  |  2025"
        )
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: #222; font: 9px 'Segoe UI'; padding: 6px; background: #070707;")
        return lbl

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color: {C_ACCENT}; font: bold 8px; letter-spacing: 3px; "
            "background: transparent; border: none;"
        )
        return lbl

    # ── Networking ───────────────────────────────────────────────────────
    def _start_networking(self):
        self._worker = NetworkWorker()
        self._worker.data_received.connect(self._on_data)
        self._worker.data_connected.connect(self._dot_data.set_ok)
        self._worker.cmd_connected.connect(self._dot_cmd.set_ok)
        for cmd, (entry, btn) in self._pid_widgets.items():
            btn.clicked.connect(
                lambda _, n=cmd, e=entry: self._worker.send_pid_value(n, e.text())
            )
        threading.Thread(target=self._worker.start_connections, daemon=True).start()

    # ── Slots ────────────────────────────────────────────────────────────
    def _on_data(self, roll: float, pitch: float, P: float, I: float, D: float):
        self._roll, self._pitch, self._P, self._I, self._D = roll, pitch, P, I, D
        self._c_pitch.set_value(pitch)
        self._c_roll.set_value(roll)
        self._c_P.set_value(P, fmt="{:.3f}")
        self._c_I.set_value(I, fmt="{:.3f}")
        self._c_D.set_value(D, fmt="{:.3f}")

    def _tick_drone(self):
        self._canvas.update_attitude(self._roll, self._pitch)

    # ── Flight plot ──────────────────────────────────────────────────────
    def _show_plot(self):
        log = self._worker.get_log()
        if not log:
            return
        t0 = log[0][0]
        ts = [e[0] - t0 for e in log]
        rs = [e[1] for e in log]
        ps = [e[2] for e in log]

        fig, ax = plt.subplots(figsize=(10, 4))
        fig.patch.set_facecolor(C_BG)
        ax.set_facecolor(C_CARD)
        ax.plot(ts, rs, color=C_ACCENT,   label="Roll",  linewidth=1.8)
        ax.plot(ts, ps, color="#3399ff",   label="Pitch", linewidth=1.8)
        ax.set_xlabel("Tempo (s)", color="#666")
        ax.set_ylabel("Angolo (°)", color="#666")
        ax.set_title("Risposta PID", color=C_TEXT, fontsize=13, fontweight="bold", pad=12)
        ax.tick_params(colors="#555")
        for s in ax.spines.values():
            s.set_color(C_BORDER)
        ax.legend(facecolor=C_CARD, labelcolor=C_TEXT, edgecolor=C_BORDER)
        ax.grid(True, color="#1e1e1e", linewidth=1)
        fig.canvas.mpl_connect("close_event", lambda _: self._worker.clear_log())
        plt.tight_layout()
        plt.show()


# ═══════════════════════════════════════════════════════════════
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = PIDTuningWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
