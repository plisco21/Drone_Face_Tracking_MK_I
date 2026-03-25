"""
Ground Station  —  MK_I
PyQt6 professional refit
"""
import sys
import socket
import pickle
import threading
import struct

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QPixmap, QImage, QIcon
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QHBoxLayout, QVBoxLayout, QFrame, QGridLayout,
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
HOST       = "0.0.0.0"
PORT_VIDEO = 9999
PORT_DATA  = 9998
PORT_CMD   = 9997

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
    padding: 9px 22px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton:hover   {{ background: {C_ACCENT}; border-color: {C_ACCENT}; color: #fff; }}
QPushButton:pressed {{ background: #b83000; }}
QPushButton[role="primary"] {{ background: {C_ACCENT}; border-color: {C_ACCENT}; color: #fff; }}
QPushButton[role="primary"]:hover {{ background: #cc2a00; }}
QPushButton[role="danger"]  {{ border-color: {C_ERR}; color: #e03020; }}
QPushButton[role="danger"]:hover  {{ background: {C_ERR}; border-color: {C_ERR}; color: #fff; }}
QPushButton[role="icon"] {{
    background: {C_CARD};
    border: 1px solid {C_BORDER};
    border-radius: 5px;
    padding: 9px 14px;
    min-width: 44px;
}}
QPushButton[role="icon"]:hover {{ background: {C_ACCENT}; border-color: {C_ACCENT}; }}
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
    def __init__(self, label: str, unit: str = "", val_size: int = 28):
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
        vb.setContentsMargins(12, 9, 12, 9)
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
            u.setStyleSheet("color: #2e2e2e; font: 8px;")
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
        c  = C_OK if ok else C_ERR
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
            hcol = "#cc1100" if danger else "#333"
            btn.setStyleSheet(
                f"QPushButton{{background:#1a1a1a;color:#666;border:none;border-radius:4px;font:11px;}}"
                f"QPushButton:hover{{background:{hcol};color:white;}}"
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
    def __init__(self, w: int = 360, h: int = 310):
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
        ax.plot([0], [0], [0], "o", color="#2e2e2e", markersize=22, zorder=5)
        self._a1 = ax.plot([-0.5, 0.5], [0, 0], [0, 0], "-", color="#3a3a3a",
                           linewidth=6, solid_capstyle="round")[0]
        self._a2 = ax.plot([0, 0], [-0.5, 0.5], [0, 0], "-", color="#3a3a3a",
                           linewidth=6, solid_capstyle="round")[0]
        tips = [(0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5)]
        self._glow = [
            ax.plot([x], [y], [0], "o", color=C_ACCENT, markersize=28,
                    alpha=0.12, zorder=3)[0] for x, y in tips
        ]
        self._motors = [
            ax.plot([x], [y], [0], "o", color=C_ACCENT, markersize=14, zorder=4)[0]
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
                for ln in (self._motors[i], self._glow[i]):
                    ln.set_data([mp[i, 0]], [mp[i, 1]])
                    ln.set_3d_properties([mp[i, 2]])
            self.draw_idle()
        except Exception as e:
            print("DroneCanvas:", e)


# ═══════════════════════════════════════════════════════════════
#  NETWORK WORKER
# ═══════════════════════════════════════════════════════════════
class NetworkWorker(QObject):
    data_received   = pyqtSignal(float, float, float)   # roll, pitch, throttle
    frame_received  = pyqtSignal(object)                # numpy BGR
    video_connected = pyqtSignal(bool)
    data_connected  = pyqtSignal(bool)
    cmd_connected   = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.conn_video = self.conn_data = self.conn_cmd = None
        self._running = True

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
        self.conn_video = self._accept(PORT_VIDEO, "VIDEO")
        self.video_connected.emit(True)
        threading.Thread(target=self._loop_video, daemon=True).start()
        self.conn_data = self._accept(PORT_DATA, "DATA")
        self.data_connected.emit(True)
        threading.Thread(target=self._loop_data, daemon=True).start()
        self.conn_cmd = self._accept(PORT_CMD, "CMD")
        self.cmd_connected.emit(True)

    def _loop_video(self):
        while self._running:
            try:
                hdr = self.conn_video.recv(4)
                if len(hdr) < 4:
                    break
                length = int.from_bytes(hdr, "big")
                buf = b""
                while len(buf) < length:
                    chunk = self.conn_video.recv(length - len(buf))
                    if not chunk:
                        break
                    buf += chunk
                if len(buf) != length:
                    continue
                arr = np.frombuffer(buf, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    self.frame_received.emit(frame)
            except Exception as e:
                print("Video recv:", e)
                break
        self.video_connected.emit(False)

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
                self.data_received.emit(
                    float(info.get("roll",     0)),
                    float(info.get("pitch",    0)),
                    float(info.get("throttle", 0)),
                )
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


# ═══════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════════
class GroundStationWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("GROUNDSTATION | MKI")
        self.setWindowIcon(QIcon("icons/drone.ico"))

        self._roll = self._pitch = self._throttle = 0.0
        self._last_frame = None
        self._frame_lock = threading.Lock()

        self._build_ui()
        self._start_networking()

        QTimer(self, timeout=self._tick_gui,   interval=40).start()
        QTimer(self, timeout=self._tick_drone, interval=50).start()

    # ── UI ──────────────────────────────────────────────────────────────
    def _build_ui(self):
        self.setStyleSheet(QSS)
        root = QWidget()
        self.setCentralWidget(root)
        vbox = QVBoxLayout(root)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        vbox.addWidget(TitleBar("GROUNDSTATION  |  MK_I", self))
        vbox.addWidget(self._make_status_bar())
        vbox.addWidget(_hline())

        # ── Main row ──
        mid = QWidget()
        mid.setStyleSheet(f"background: {C_BG};")
        hrow = QHBoxLayout(mid)
        hrow.setContentsMargins(12, 12, 12, 10)
        hrow.setSpacing(12)
        hrow.addWidget(self._make_video_panel(), stretch=3)
        hrow.addWidget(self._make_attitude_panel(), stretch=2)
        vbox.addWidget(mid)

        vbox.addWidget(_hline())
        vbox.addWidget(self._make_cmd_bar())
        vbox.addWidget(_hline())
        vbox.addWidget(self._make_footer())

    def _make_status_bar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet("background: #080808;")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 0, 14, 0)
        self._dot_video = StatusDot("VIDEO :9999")
        self._dot_data  = StatusDot("DATA  :9998")
        self._dot_cmd   = StatusDot("CMD   :9997")
        for d in (self._dot_video, self._dot_data, self._dot_cmd):
            hb.addWidget(d)
        hb.addStretch()
        ver = QLabel("MK_I  v1.0")
        ver.setStyleSheet("color: #232323; font: 9px; background: transparent;")
        hb.addWidget(ver)
        return bar

    def _make_video_panel(self) -> QFrame:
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

        tag = QLabel("LIVE FEED")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet(f"color: {C_MUTED}; font: bold 8px; letter-spacing: 4px;")
        vb.addWidget(tag)

        self._video_lbl = QLabel("Waiting for video stream…")
        self._video_lbl.setFixedSize(520, 295)
        self._video_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._video_lbl.setStyleSheet(
            "background: #060606; border-radius: 6px; border: 1px solid #1e1e1e;"
            f"color: {C_MUTED}; font: 11px;"
        )
        vb.addWidget(self._video_lbl, alignment=Qt.AlignmentFlag.AlignCenter)
        vb.addStretch()
        return panel

    def _make_attitude_panel(self) -> QFrame:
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
        vb.setContentsMargins(10, 12, 10, 12)
        vb.setSpacing(8)

        tag = QLabel("3D ATTITUDE")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet(f"color: {C_MUTED}; font: bold 8px; letter-spacing: 4px;")
        vb.addWidget(tag)

        self._canvas = DroneCanvas(w=360, h=300)
        vb.addWidget(self._canvas, alignment=Qt.AlignmentFlag.AlignCenter)

        vb.addWidget(_hline())

        # Telemetry cards row
        cards_w = QWidget()
        cards_w.setStyleSheet("background: transparent;")
        hcards = QHBoxLayout(cards_w)
        hcards.setContentsMargins(0, 0, 0, 0)
        hcards.setSpacing(8)
        self._c_roll     = MetricCard("ROLL",     "°", val_size=22)
        self._c_pitch    = MetricCard("PITCH",    "°", val_size=22)
        self._c_throttle = MetricCard("THROTTLE", "μs", val_size=22)
        for c in (self._c_roll, self._c_pitch, self._c_throttle):
            hcards.addWidget(c)
        vb.addWidget(cards_w)
        vb.addStretch()
        return panel

    def _make_cmd_bar(self) -> QWidget:
        bar = QWidget()
        bar.setStyleSheet(f"background: {C_PANEL};")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 9, 14, 9)
        hb.setSpacing(8)

        buttons = [
            ("TAKEOFF",       "icons/takeoff.png",  "TAKEOFF",  "primary"),
            ("TRACKING MODE", "icons/tracking.png", "TRACKING", ""),
            ("",              "icons/up.png",        "PLUS",     "icon"),
            ("",              "icons/down.png",      "MINUS",    "icon"),
            ("",              "icons/OFF.png",       "OFF",      "danger"),
        ]
        for label, icon_path, cmd, role in buttons:
            btn = QPushButton(label)
            if role:
                btn.setProperty("role", role)
                btn.setStyle(btn.style())
            try:
                btn.setIcon(QIcon(icon_path))
            except Exception:
                pass
            btn.clicked.connect(lambda _, c=cmd: self._worker.send_command(c))
            hb.addWidget(btn)

        hb.addStretch()
        return bar

    def _make_footer(self) -> QLabel:
        lbl = QLabel(
            "Designed and Developed by: Davide Placidi & Kenneth John Miravalles Gomez  |  2025"
        )
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: #222; font: 9px 'Segoe UI'; padding: 6px; background: #070707;")
        return lbl

    # ── Networking ───────────────────────────────────────────────────────
    def _start_networking(self):
        self._worker = NetworkWorker()
        self._worker.data_received.connect(self._on_data)
        self._worker.frame_received.connect(self._on_frame)
        self._worker.video_connected.connect(self._dot_video.set_ok)
        self._worker.data_connected.connect(self._dot_data.set_ok)
        self._worker.cmd_connected.connect(self._dot_cmd.set_ok)
        threading.Thread(target=self._worker.start_connections, daemon=True).start()

    # ── Slots ────────────────────────────────────────────────────────────
    def _on_data(self, roll: float, pitch: float, throttle: float):
        self._roll, self._pitch, self._throttle = roll, pitch, throttle

    def _on_frame(self, frame):
        with self._frame_lock:
            self._last_frame = frame.copy()

    def _tick_gui(self):
        self._c_roll.set_value(self._roll)
        self._c_pitch.set_value(self._pitch)
        self._c_throttle.set_value(self._throttle, fmt="{:.0f}")

        with self._frame_lock:
            if self._last_frame is not None:
                try:
                    rgb = cv2.cvtColor(self._last_frame, cv2.COLOR_BGR2RGB)
                    h, w, c = rgb.shape
                    qimg = QImage(rgb.data, w, h, w * c, QImage.Format.Format_RGB888)
                    pix = QPixmap.fromImage(qimg).scaled(
                        520, 295,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self._video_lbl.setPixmap(pix)
                    self._video_lbl.setStyleSheet(
                        "background: #060606; border-radius: 6px; border: 1px solid #1e1e1e;"
                    )
                except Exception as e:
                    print("Video display:", e)

    def _tick_drone(self):
        self._canvas.update_attitude(self._roll, self._pitch)


# ═══════════════════════════════════════════════════════════════
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = GroundStationWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
