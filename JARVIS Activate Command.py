import sys
import os
import math
import time
import random
import subprocess
import queue
import threading
import speech_recognition as sr
import pyttsx3

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFrame, QTextEdit, QGraphicsDropShadowEffect,
    QProgressBar
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QRectF, QPointF
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QLinearGradient,
    QRadialGradient, QPainterPath
)

# ==========================================
# 1. THREAD-SAFE TEXT-TO-SPEECH QUEUE
# ==========================================
speech_queue = queue.Queue()

def speech_worker():
    engine = pyttsx3.init()
    voices = engine.getProperty('voices')
    engine.setProperty('voice', voices[0].id)
    engine.setProperty('rate', 175)
    while True:
        text = speech_queue.get()
        if text is None:
            break
        engine.say(text)
        engine.runAndWait()
        speech_queue.task_done()

threading.Thread(target=speech_worker, daemon=True).start()

# ==========================================
# 2. SIGNALS BRIDGE (BACKGROUND -> UI)
# ==========================================
class JarvisSignals(QObject):
    log_signal = pyqtSignal(str, str)        # (tag, message)
    status_signal = pyqtSignal(str, str)     # (status_text, hex_color)
    listening_signal = pyqtSignal(bool)      # True when mic actively capturing
    trigger_launch = pyqtSignal(str)         # Launch source label

signals = JarvisSignals()

def speak_and_log(text, tag="JARVIS"):
    signals.log_signal.emit(tag, text)
    speech_queue.put(text)

def get_script_directory() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

# ==========================================
# 3. CUSTOM COSMIC-TECH HUD SHELL PAINTER
# ==========================================
class CosmicHudShell(QFrame):
    """Deep space-obsidian HUD canvas with floating neon particles, light streaks & brackets."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.phase = 0.0
        random.seed(58)

        self.particles = []
        for _ in range(75):
            zone = random.random()
            if zone < 0.30:
                x = random.uniform(0.02, 0.32)
                y = random.uniform(0.35, 0.85)
                col = random.choice([
                    QColor(255, 115, 45, 165),
                    QColor(244, 63, 94, 150),
                    QColor(0, 245, 255, 140)
                ])
                is_horiz = random.random() < 0.45
            elif zone < 0.65:
                x = random.uniform(0.74, 0.97)
                y = random.uniform(0.22, 0.72)
                col = random.choice([
                    QColor(217, 70, 239, 175),
                    QColor(168, 85, 247, 165),
                    QColor(56, 189, 248, 130)
                ])
                is_horiz = False
            else:
                x = random.uniform(0.32, 0.68)
                y = random.uniform(0.68, 0.98)
                col = random.choice([
                    QColor(16, 255, 160, 155),
                    QColor(0, 245, 255, 150),
                    QColor(192, 72, 255, 155)
                ])
                is_horiz = False

            self.particles.append({
                "x": x,
                "y": y,
                "r": random.uniform(1.5, 4.0),
                "vy": random.uniform(0.0004, 0.0015),
                "color": col,
                "streak": random.random() < 0.48,
                "horiz": is_horiz
            })

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.tick)
        self.anim_timer.start(30)

    def tick(self):
        self.phase += 0.04
        for p in self.particles:
            p["y"] -= p["vy"]
            if p["y"] < 0.02:
                p["y"] = 0.98
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        g_center = QRadialGradient(QPointF(w * 0.48, h * 0.40), w * 0.36)
        g_center.setColorAt(0.0, QColor(0, 215, 255, 42))
        g_center.setColorAt(0.55, QColor(124, 58, 237, 24))
        g_center.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), g_center)

        g_right = QRadialGradient(QPointF(w * 0.86, h * 0.34), w * 0.28)
        g_right.setColorAt(0.0, QColor(168, 85, 247, 42))
        g_right.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), g_right)

        g_left = QRadialGradient(QPointF(w * 0.16, h * 0.56), w * 0.24)
        g_left.setColorAt(0.0, QColor(234, 88, 12, 24))
        g_left.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), g_left)

        for p in self.particles:
            px, py = p["x"] * w, p["y"] * h
            c = QColor(p["color"])
            c_fade = QColor(c)
            c_fade.setAlpha(0)
            if p["streak"]:
                if p["horiz"]:
                    grad = QLinearGradient(px - 18, py, px + 18, py)
                    grad.setColorAt(0.0, c_fade)
                    grad.setColorAt(0.5, c)
                    grad.setColorAt(1.0, c_fade)
                    painter.setPen(QPen(QBrush(grad), p["r"] * 0.85))
                    painter.drawLine(QPointF(px - 18, py), QPointF(px + 18, py))
                else:
                    grad = QLinearGradient(px, py - 15, px, py + 15)
                    grad.setColorAt(0.0, c_fade)
                    grad.setColorAt(0.5, c)
                    grad.setColorAt(1.0, c_fade)
                    painter.setPen(QPen(QBrush(grad), p["r"] * 0.85))
                    painter.drawLine(QPointF(px, py - 15), QPointF(px, py + 15))
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(c))
                painter.drawEllipse(QPointF(px, py), p["r"], p["r"])

        b_len = 28
        m = 10
        painter.setPen(QPen(QColor(0, 245, 255, 230), 2.2))
        painter.drawLine(m, m, m + b_len, m)
        painter.drawLine(m, m, m, m + b_len)
        painter.drawLine(w - m, m, w - m - b_len, m)
        painter.drawLine(w - m, m, w - m, m + b_len)

        painter.setPen(QPen(QColor(168, 85, 247, 230), 2.2))
        painter.drawLine(m, h - m, m + b_len, h - m)
        painter.drawLine(m, h - m, m, h - m - b_len)
        painter.drawLine(w - m, h - m, w - m - b_len, h - m)
        painter.drawLine(w - m, h - m, w - m, h - m - b_len)

# ==========================================
# 3B. ADVANCED CYBER PANEL BACKGROUNDS (LEFT / RIGHT / BOTTOM)
# ==========================================
class CyberSideCard(QFrame):
    """Advanced holographic background for Left, Right, and Bottom panels without touching center."""
    def __init__(self, theme="left", parent=None):
        super().__init__(parent)
        self.theme = theme  # "left", "right", or "bottom"
        self.t = random.uniform(0, 10)
        random.seed(99 if theme == "left" else (199 if theme == "right" else 299))

        self.nodes = [
            {
                "x": random.uniform(0.06, 0.94),
                "y": random.uniform(0.08, 0.92),
                "speed": random.uniform(0.002, 0.006),
                "len": random.uniform(14, 34),
                "alpha": random.randint(35, 95)
            }
            for _ in range(18 if theme != "bottom" else 28)
        ]

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(35)

    def step(self):
        self.t += 0.06
        for n in self.nodes:
            if self.theme == "bottom":
                n["x"] += n["speed"]
                if n["x"] > 1.0:
                    n["x"] = 0.0
            else:
                n["y"] += n["speed"]
                if n["y"] > 1.0:
                    n["y"] = 0.0
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 14, 14)
        painter.setClipPath(clip)

        if self.theme == "left":
            grad = QRadialGradient(QPointF(w * 0.25, h * 0.55), max(w, h) * 0.85)
            grad.setColorAt(0.0, QColor(0, 220, 255, 32))
            grad.setColorAt(0.6, QColor(14, 116, 144, 16))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(self.rect(), grad)

            painter.setPen(QPen(QColor(0, 245, 255, 24), 1.0))
            for gx in range(16, w, 26):
                painter.drawLine(gx, 0, gx, h)
            for gy in range(16, h, 26):
                painter.drawLine(0, gy, w, gy)

            painter.setPen(QPen(QColor(56, 189, 248, 52), 1.3))
            pcb1 = QPainterPath()
            pcb1.moveTo(14, h * 0.48)
            pcb1.lineTo(w * 0.42, h * 0.48)
            pcb1.lineTo(w * 0.56, h * 0.56)
            pcb1.lineTo(w - 16, h * 0.56)
            painter.drawPath(pcb1)

            pcb2 = QPainterPath()
            pcb2.moveTo(w - 18, h * 0.64)
            pcb2.lineTo(w * 0.52, h * 0.64)
            pcb2.lineTo(w * 0.36, h * 0.71)
            pcb2.lineTo(18, h * 0.71)
            painter.drawPath(pcb2)

            painter.setBrush(QBrush(QColor(0, 245, 255, 130)))
            painter.drawEllipse(QPointF(w - 16, h * 0.56), 2.6, 2.6)
            painter.drawEllipse(QPointF(18, h * 0.71), 2.6, 2.6)

            wave = QPainterPath()
            wy_base = h * 0.60
            for sx in range(16, w - 16, 3):
                norm = (sx - 16) / max(1, (w - 32))
                env = math.sin(norm * math.pi)
                wy = wy_base + math.sin(sx * 0.11 + self.t * 2.2) * 11.0 * env
                if sx == 16:
                    wave.moveTo(sx, wy)
                else:
                    wave.lineTo(sx, wy)
            painter.setPen(QPen(QColor(0, 245, 255, 85), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(wave)

            for n in self.nodes:
                nx, ny = n["x"] * w, n["y"] * h
                painter.setPen(QPen(QColor(0, 245, 255, n["alpha"]), 1.4))
                painter.drawLine(QPointF(nx, ny), QPointF(nx, ny + n["len"]))

        elif self.theme == "right":
            grad = QRadialGradient(QPointF(w * 0.72, h * 0.52), max(w, h) * 0.85)
            grad.setColorAt(0.0, QColor(192, 38, 211, 36))
            grad.setColorAt(0.55, QColor(124, 58, 237, 20))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(self.rect(), grad)

            painter.setPen(QPen(QColor(192, 72, 255, 22), 1.0))
            for offset in range(-h, w + h, 28):
                painter.drawLine(offset, 0, offset - h, h)

            painter.setPen(QPen(QColor(217, 70, 239, 55), 1.3))
            r_pcb = QPainterPath()
            r_pcb.moveTo(18, h * 0.66)
            r_pcb.lineTo(w * 0.45, h * 0.66)
            r_pcb.lineTo(w * 0.60, h * 0.74)
            r_pcb.lineTo(w - 18, h * 0.74)
            painter.drawPath(r_pcb)

            painter.setBrush(QBrush(QColor(232, 121, 249, 140)))
            painter.drawEllipse(QPointF(w - 18, h * 0.74), 2.8, 2.8)

            wave_p = QPainterPath()
            wy_base = h * 0.80
            for sx in range(18, w - 18, 3):
                norm = (sx - 18) / max(1, (w - 36))
                env = math.sin(norm * math.pi)
                wy = wy_base + math.cos(sx * 0.10 - self.t * 2.0) * 10.0 * env
                if sx == 18:
                    wave_p.moveTo(sx, wy)
                else:
                    wave_p.lineTo(sx, wy)
            painter.setPen(QPen(QColor(217, 70, 239, 90), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(wave_p)

            for idx, n in enumerate(self.nodes):
                nx, ny = n["x"] * w, n["y"] * h
                col = QColor(217, 70, 239, n["alpha"]) if idx % 2 == 0 else QColor(56, 189, 248, n["alpha"])
                painter.setPen(QPen(col, 1.5))
                painter.drawLine(QPointF(nx, ny), QPointF(nx, ny + n["len"]))

        elif self.theme == "bottom":
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0.0, QColor(0, 220, 255, 22))
            grad.setColorAt(0.5, QColor(16, 185, 129, 28))
            grad.setColorAt(1.0, QColor(168, 85, 247, 24))
            painter.fillRect(self.rect(), grad)

            painter.setPen(QPen(QColor(56, 189, 248, 18), 1.0))
            for gx in range(20, w, 32):
                painter.drawLine(gx, 0, gx, h)
            for gy in range(18, h, 24):
                painter.drawLine(0, gy, w, gy)

            for idx, n in enumerate(self.nodes):
                nx, ny = n["x"] * w, n["y"] * h
                col = QColor(16, 255, 176, n["alpha"]) if idx % 3 == 0 else (
                    QColor(0, 245, 255, n["alpha"]) if idx % 3 == 1 else QColor(192, 72, 255, n["alpha"])
                )
                painter.setPen(QPen(col, 1.4))
                painter.drawLine(QPointF(nx, ny), QPointF(nx + n["len"] * 1.4, ny))

        tick = 10
        accent = QColor(0, 245, 255, 150) if self.theme != "right" else QColor(217, 70, 239, 160)
        painter.setPen(QPen(accent, 1.6))
        painter.drawLine(4, 4, 4 + tick, 4)
        painter.drawLine(4, 4, 4, 4 + tick)
        painter.drawLine(w - 4, h - 4, w - 4 - tick, h - 4)
        painter.drawLine(w - 4, h - 4, w - 4, h - 4 - tick)

# ==========================================
# 4. HOLOGRAPHIC WAVEFORM ARC REACTOR WIDGET
# ==========================================
class ArcReactorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(500, 305)
        self.angle_outer = 0.0
        self.angle_mid = 0.0
        self.angle_inner = 0.0
        self.wave_phase = 0.0
        self.is_listening = False
        self.is_activating = False

        random.seed(108)
        self.halo_dots = [
            (random.uniform(0, 360), random.uniform(0.95, 1.28), random.uniform(1.0, 2.5), random.random() < 0.65)
            for _ in range(130)
        ]

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(20)

    def set_listening(self, state: bool):
        self.is_listening = state

    def set_activating(self, state: bool):
        self.is_activating = state

    def animate(self):
        mult = 3.4 if self.is_activating else (1.9 if self.is_listening else 1.0)
        self.angle_outer = (self.angle_outer + 0.65 * mult) % 360
        self.angle_mid = (self.angle_mid - 1.3 * mult) % 360
        self.angle_inner = (self.angle_inner + 2.2 * mult) % 360
        self.wave_phase += 0.15 * mult
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        radius = min(w * 0.28, h * 0.45)

        if self.is_activating:
            c_cyan = QColor(16, 255, 176)
            c_violet = QColor(56, 189, 248)
            c_core = QColor(225, 255, 240)
        else:
            c_cyan = QColor(0, 245, 255)
            c_violet = QColor(192, 72, 255)
            c_core = QColor(235, 252, 255)

        aura = QRadialGradient(QPointF(cx, cy), radius * 1.42)
        aura.setColorAt(0.0, QColor(c_cyan.red(), c_cyan.green(), c_cyan.blue(), 95))
        aura.setColorAt(0.55, QColor(c_violet.red(), c_violet.green(), c_violet.blue(), 40))
        aura.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(aura))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), radius * 1.42, radius * 1.42)

        for deg, r_mult, dot_r, is_c in self.halo_dots:
            ang = math.radians(deg + self.angle_outer * 0.25)
            px = cx + math.cos(ang) * radius * r_mult
            py = cy + math.sin(ang) * radius * r_mult
            col = QColor(c_cyan if is_c else c_violet)
            col.setAlpha(155)
            painter.setBrush(QBrush(col))
            painter.drawEllipse(QPointF(px, py), dot_r, dot_r)

        wave_span = w * 0.47
        amp_scale = 28.0 if (self.is_listening or self.is_activating) else 16.0
        for col, freq, phase_off, width_pen in [
            (QColor(0, 245, 255, 210), 0.048, 0.0, 2.3),
            (QColor(192, 72, 255, 185), 0.064, 1.9, 1.9),
            (QColor(125, 211, 252, 130), 0.034, 3.5, 1.3),
        ]:
            path = QPainterPath()
            steps = 150
            for s in range(steps + 1):
                t = (s / steps) * 2.0 - 1.0
                x = cx + t * wave_span
                envelope = math.cos(t * math.pi * 0.5) ** 1.5
                y = cy + math.sin(x * freq + self.wave_phase + phase_off) * amp_scale * envelope
                if s == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(col, width_pen))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

        brk_dist = radius * 1.44
        brk_h = radius * 0.46
        painter.setPen(QPen(QColor(0, 245, 255, 210), 2.0))
        painter.drawLine(QPointF(cx - brk_dist, cy - brk_h), QPointF(cx - brk_dist, cy + brk_h))
        painter.drawLine(QPointF(cx - brk_dist, cy - brk_h), QPointF(cx - brk_dist + 10, cy - brk_h - 6))
        painter.drawLine(QPointF(cx - brk_dist, cy + brk_h), QPointF(cx - brk_dist + 10, cy + brk_h + 6))

        painter.drawLine(QPointF(cx + brk_dist, cy - brk_h), QPointF(cx + brk_dist, cy + brk_h))
        painter.drawLine(QPointF(cx + brk_dist, cy - brk_h), QPointF(cx + brk_dist - 10, cy - brk_h - 6))
        painter.drawLine(QPointF(cx + brk_dist, cy + brk_h), QPointF(cx + brk_dist - 10, cy + brk_h + 6))

        painter.setFont(QFont("Consolas", 6))
        painter.setPen(QColor(125, 211, 252, 165))
        painter.drawText(QRectF(cx + radius * 1.15, cy - radius * 0.85, 110, 45),
                         Qt.AlignmentFlag.AlignLeft,
                         "SYNC // 0x4F9A\nNEURAL_LINK: OK\nFREQ: 432.8 HZ")
        painter.drawText(QRectF(cx + radius * 1.15, cy + radius * 0.45, 110, 45),
                         Qt.AlignmentFlag.AlignLeft,
                         "CORE_TEMP: 34.2C\nMATRIX: LOCKED\nSTATUS: READY")

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle_outer * 0.35)
        for deg in range(0, 360, 4):
            rad = math.radians(deg)
            major = (deg % 30 == 0)
            r1 = radius * (0.96 if major else 1.00)
            r2 = radius * 1.07
            painter.setPen(QPen(c_cyan if major else QColor(148, 163, 184, 105), 1.6 if major else 1.0))
            painter.drawLine(
                QPointF(math.cos(rad) * r1, math.sin(rad) * r1),
                QPointF(math.cos(rad) * r2, math.sin(rad) * r2)
            )
        painter.restore()

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle_outer)
        r_out = radius * 0.91
        rect_out = QRectF(-r_out, -r_out, r_out * 2, r_out * 2)
        for i in range(6):
            pen_o = QPen(c_cyan if i % 2 == 0 else c_violet, 3.4)
            pen_o.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_o)
            painter.drawArc(rect_out, i * 60 * 16, 44 * 16)
        painter.restore()

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle_mid)
        r_mid = radius * 0.75
        rect_mid = QRectF(-r_mid, -r_mid, r_mid * 2, r_mid * 2)
        for i in range(4):
            pen_m = QPen(c_violet if i % 2 == 0 else QColor(56, 189, 248), 2.6)
            painter.setPen(pen_m)
            painter.drawArc(rect_mid, i * 90 * 16, 65 * 16)
        painter.restore()

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle_inner)
        r_in = radius * 0.58
        rect_in = QRectF(-r_in, -r_in, r_in * 2, r_in * 2)
        pen_in = QPen(c_core, 3.8)
        pen_in.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_in)
        for i in range(3):
            painter.drawArc(rect_in, i * 120 * 16, 92 * 16)
        painter.restore()

        core_r = radius * 0.48
        disc_grad = QRadialGradient(QPointF(cx, cy), core_r)
        disc_grad.setColorAt(0.0, QColor(12, 34, 58, 240))
        disc_grad.setColorAt(0.8, QColor(6, 16, 32, 248))
        disc_grad.setColorAt(1.0, QColor(0, 245, 255, 200))
        painter.setBrush(QBrush(disc_grad))
        painter.setPen(QPen(c_cyan, 2.2))
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        painter.setPen(QColor(255, 255, 255))
        painter.setFont(QFont("Bahnschrift", 15, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 80, cy - 20, 160, 24), Qt.AlignmentFlag.AlignCenter, "J.A.R.V.I.S")
        painter.setPen(QColor(186, 230, 253))
        painter.setFont(QFont("Cascadia Code", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 80, cy + 5, 160, 18), Qt.AlignmentFlag.AlignCenter, "MARK LVIII // AI")

# ==========================================
# 5. VOICE RECOGNITION BACKGROUND WORKER
# ==========================================
def voice_listener_loop():
    r = sr.Recognizer()
    r.dynamic_energy_threshold = True

    try:
        with sr.Microphone() as source:
            signals.log_signal.emit("SYS", "Calibrating ambient acoustic sensors...")
            r.adjust_for_ambient_noise(source, duration=1)
            signals.log_signal.emit("SYS", "Neural voice matrix online. Awaiting wake phrase...")

            while True:
                signals.listening_signal.emit(True)
                signals.status_signal.emit("LISTENING FOR VOICE COMMAND ...", "#00F5FF")
                try:
                    audio = r.listen(source, timeout=6, phrase_time_limit=7)
                    signals.listening_signal.emit(False)
                    signals.status_signal.emit("ANALYZING VOCAL SIGNATURE ...", "#FACC15")

                    command = r.recognize_google(audio).lower()
                    signals.log_signal.emit("VOICE", f"Captured: '{command}'")

                    if (
                        "hey jarvis wake up" in command
                        or "wake up jarvis home" in command
                        or ("jarvis" in command and "wake" in command)
                    ):
                        signals.trigger_launch.emit(f"VOICE: {command.upper()}")
                        break

                except sr.WaitTimeoutError:
                    signals.listening_signal.emit(False)
                except sr.UnknownValueError:
                    signals.listening_signal.emit(False)
                except sr.RequestError:
                    signals.listening_signal.emit(False)
                    signals.status_signal.emit("OFFLINE MODE - USE HUD MODULES", "#FB7185")
                    time.sleep(3)
    except Exception as e:
        signals.log_signal.emit("ERR", f"Mic sensor offline ({e}). Manual HUD active.")
        signals.status_signal.emit("MANUAL HUD MODE ACTIVE", "#FACC15")

# ==========================================
# 6. MAIN FUTURISTIC HUD WINDOW
# ==========================================
class JarvisHUDWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.launched = False
        self.is_borderless_fs = False
        self.normal_geom = None
        self.setWindowTitle("MARK LVIII // J.A.R.V.I.S NEURAL LAUNCHER")
        self.resize(1160, 730)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.drag_pos = None

        self.init_ui()
        self.connect_signals()
        self.start_telemetry()

        speak_and_log("Mark 58 Neural Interface online. Speak wake phrase or select a command module.")
        threading.Thread(target=voice_listener_loop, daemon=True).start()

    def init_ui(self):
        self.shell = CosmicHudShell(self)
        self.shell.setObjectName("MainShell")
        self.setCentralWidget(self.shell)

        main_layout = QVBoxLayout(self.shell)
        main_layout.setContentsMargins(24, 18, 24, 22)
        main_layout.setSpacing(14)

        top_bar = QHBoxLayout()
        title_lbl = QLabel("✦   STARK INDUSTRIES  //  MARK LVIII NEURAL LAUNCHER")
        title_lbl.setObjectName("HeaderTitle")
        self.apply_glow(title_lbl, QColor(0, 245, 255, 140), 18)

        self.status_badge = QLabel("●  LISTENING FOR VOICE COMMAND ...")
        self.status_badge.setObjectName("StatusBadge")

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("WinCtrlBtn")
        self.min_btn.setFixedSize(32, 28)
        self.min_btn.clicked.connect(self.showMinimized)

        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("WinCtrlBtn")
        self.max_btn.setFixedSize(32, 28)
        self.max_btn.clicked.connect(self.toggle_fullscreen)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("WinCloseBtn")
        self.close_btn.setFixedSize(32, 28)
        self.close_btn.clicked.connect(self.close_app)

        top_bar.addWidget(title_lbl)
        top_bar.addStretch()
        top_bar.addWidget(self.status_badge)
        top_bar.addSpacing(10)
        top_bar.addWidget(self.min_btn)
        top_bar.addWidget(self.max_btn)
        top_bar.addWidget(self.close_btn)
        main_layout.addLayout(top_bar)

        body_layout = QHBoxLayout()
        body_layout.setSpacing(16)

        left_panel = CyberSideCard(theme="left")
        left_panel.setObjectName("LeftGlassCard")
        left_panel.setFixedWidth(262)
        left_vbox = QVBoxLayout(left_panel)
        left_vbox.setContentsMargins(18, 16, 18, 16)
        left_vbox.setSpacing(10)

        lbl_sys = QLabel("SYSTEM TELEMETRY")
        lbl_sys.setObjectName("CardHeader")
        left_vbox.addWidget(lbl_sys)

        self.lbl_cpu = QLabel("CPU CORE LOAD   :  34%")
        self.lbl_cpu.setObjectName("TelemetryText")
        self.bar_cpu = QProgressBar()
        self.bar_cpu.setObjectName("NeonProgressCyan")
        self.bar_cpu.setRange(0, 100)
        self.bar_cpu.setValue(34)
        self.bar_cpu.setTextVisible(False)
        self.bar_cpu.setFixedHeight(7)

        self.lbl_ram = QLabel("MEMORY ALLOC    :  50%")
        self.lbl_ram.setObjectName("TelemetryText")
        self.bar_ram = QProgressBar()
        self.bar_ram.setObjectName("NeonProgressViolet")
        self.bar_ram.setRange(0, 100)
        self.bar_ram.setValue(50)
        self.bar_ram.setTextVisible(False)
        self.bar_ram.setFixedHeight(7)

        self.lbl_priv = QLabel("CLEARANCE       :  ADMIN [OK]")
        self.lbl_target = QLabel("TARGET CORE     :  J.A.R.V.I.S")
        self.lbl_clock = QLabel("LOCAL TIME      :  --:--:--")

        left_vbox.addWidget(self.lbl_cpu)
        left_vbox.addWidget(self.bar_cpu)
        left_vbox.addSpacing(2)
        left_vbox.addWidget(self.lbl_ram)
        left_vbox.addWidget(self.bar_ram)
        left_vbox.addSpacing(6)

        for lbl in [self.lbl_priv, self.lbl_target, self.lbl_clock]:
            lbl.setObjectName("TelemetryText")
            left_vbox.addWidget(lbl)

        left_vbox.addStretch()

        hint_box = QLabel(
            "VOICE WAKE TRIGGERS\n"
            "▸ \"Hey Jarvis wake up\"\n"
            "▸ \"Wake up Jarvis home\"\n\n"
            "INSTANT OVERRIDE\n"
            "Use command cards on right +"
        )
        hint_box.setObjectName("HintBox")
        left_vbox.addWidget(hint_box)

        center_panel = QFrame()
        center_panel.setObjectName("CenterStageCard")
        center_vbox = QVBoxLayout(center_panel)
        center_vbox.setContentsMargins(20, 12, 20, 14)
        center_vbox.setSpacing(8)

        center_vbox.addStretch(1)

        self.reactor = ArcReactorWidget()
        center_vbox.addWidget(self.reactor, alignment=Qt.AlignmentFlag.AlignCenter)

        center_vbox.addSpacing(4)

        self.voice_instruction_lbl = QLabel(
            "PLEASE SPEAK \"HEY JARVIS WAKE UP\"\n"
            "OR \"WAKE UP JARVIS HOME\" TO LAUNCH JARVIS"
        )
        self.voice_instruction_lbl.setObjectName("VoiceInstructionBanner")
        self.voice_instruction_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.voice_instruction_lbl.setWordWrap(True)
        self.apply_glow(self.voice_instruction_lbl, QColor(0, 245, 255, 235), 36)
        center_vbox.addWidget(self.voice_instruction_lbl)

        center_vbox.addSpacing(6)

        self.sub_prompt = QLabel("❖   NEURAL VOICE SENSOR ARMED  //  AWAITING BIOMETRIC ACTIVATION")
        self.sub_prompt.setObjectName("SubPrompt")
        self.sub_prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        center_vbox.addWidget(self.sub_prompt)

        center_vbox.addStretch(1)

        right_panel = CyberSideCard(theme="right")
        right_panel.setObjectName("RightGlassCard")
        right_panel.setFixedWidth(308)
        right_vbox = QVBoxLayout(right_panel)
        right_vbox.setContentsMargins(18, 16, 18, 16)
        right_vbox.setSpacing(14)

        lbl_cmd = QLabel("DIRECT LAUNCH PROTOCOLS")
        lbl_cmd.setObjectName("CardHeader")
        right_vbox.addWidget(lbl_cmd)

        desc_cmd = QLabel("Bypass acoustic wait and initialize J.A.R.V.I.S mainframe immediately.")
        desc_cmd.setWordWrap(True)
        desc_cmd.setObjectName("MutedText")
        right_vbox.addWidget(desc_cmd)

        self.btn_wake1 = QPushButton("⚡   HEY JARVIS WAKE UP\n       PRIMARY NEURAL PROTOCOL")
        self.btn_wake1.setObjectName("ModernActionBtnCyan")
        self.btn_wake1.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_wake1.setMinimumHeight(76)
        self.btn_wake1.clicked.connect(lambda: self.activate_jarvis("CLICK: HEY JARVIS WAKE UP"))
        self.apply_glow(self.btn_wake1, QColor(0, 245, 255, 185), 28)

        self.btn_wake2 = QPushButton("🏠   WAKE UP JARVIS HOME\n       HOME BASE COMMAND SUITE")
        self.btn_wake2.setObjectName("ModernActionBtnViolet")
        self.btn_wake2.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_wake2.setMinimumHeight(76)
        self.btn_wake2.clicked.connect(lambda: self.activate_jarvis("CLICK: WAKE UP JARVIS HOME"))
        self.apply_glow(self.btn_wake2, QColor(217, 70, 239, 185), 28)

        right_vbox.addWidget(self.btn_wake1)
        right_vbox.addWidget(self.btn_wake2)
        right_vbox.addStretch()

        self.shortcut_lbl = QLabel("KEYS: [1] Wake Up  •  [2] Home  •  [F11] Fullscreen")
        self.shortcut_lbl.setObjectName("MutedText")
        self.shortcut_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_vbox.addWidget(self.shortcut_lbl)

        body_layout.addWidget(left_panel)
        body_layout.addWidget(center_panel, stretch=1)
        body_layout.addWidget(right_panel)
        main_layout.addLayout(body_layout, stretch=1)

        log_frame = CyberSideCard(theme="bottom")
        log_frame.setObjectName("BottomGlassCard")
        log_frame.setFixedHeight(128)
        log_vbox = QVBoxLayout(log_frame)
        log_vbox.setContentsMargins(16, 10, 16, 10)
        log_vbox.setSpacing(6)

        log_hdr = QLabel("NEURAL EVENT STREAM // LIVE DIAGNOSTICS")
        log_hdr.setObjectName("CardHeader")
        log_vbox.addWidget(log_hdr)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setObjectName("ConsoleLog")
        log_vbox.addWidget(self.log_box)
        main_layout.addWidget(log_frame)

        self.apply_stylesheet()

    def toggle_fullscreen(self):
        if not self.is_borderless_fs:
            self.normal_geom = self.geometry()
            self.is_borderless_fs = True
            self.min_btn.hide()
            self.max_btn.hide()
            self.close_btn.hide()
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.shell.setStyleSheet("""
                #MainShell {
                    background-color: qlineargradient(
                        x1:0, y1:0, x2:1, y2:1,
                        stop:0 #030610, stop:0.5 #070E20, stop:1 #03050D
                    );
                    border: none;
                    border-radius: 0px;
                }
            """)
            self.setGeometry(self.screen().geometry())
            self.showFullScreen()
        else:
            self.is_borderless_fs = False
            self.showNormal()
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.shell.setStyleSheet("")
            self.apply_stylesheet()
            self.min_btn.show()
            self.max_btn.show()
            self.close_btn.show()
            if self.normal_geom:
                self.setGeometry(self.normal_geom)

    def apply_glow(self, widget, color, blur=26):
        glow = QGraphicsDropShadowEffect(self)
        glow.setBlurRadius(blur)
        glow.setColor(color)
        glow.setOffset(0, 0)
        widget.setGraphicsEffect(glow)

    def apply_stylesheet(self):
        self.setStyleSheet("""
            #MainShell {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #030610, stop:0.5 #070E20, stop:1 #03050D
                );
                border: 1.5px solid rgba(0, 245, 255, 145);
                border-radius: 18px;
            }
            #HeaderTitle {
                color: #F8FAFC;
                font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
                font-size: 16px;
                font-weight: bold;
                letter-spacing: 2.6px;
            }
            #StatusBadge {
                color: #38BDF8;
                background-color: rgba(8, 20, 40, 210);
                border: 1.5px solid #00F5FF;
                border-radius: 13px;
                padding: 5px 16px;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 1.1px;
            }
            #WinCtrlBtn, #WinCloseBtn {
                background-color: rgba(15, 23, 42, 165);
                color: #CBD5E1;
                border: 1px solid rgba(148, 163, 184, 75);
                border-radius: 7px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
                font-weight: bold;
            }
            #WinCtrlBtn:hover {
                background-color: rgba(0, 245, 255, 65);
                color: #FFFFFF;
                border-color: #00F5FF;
            }
            #WinCloseBtn:hover {
                background-color: rgba(244, 63, 94, 195);
                color: #FFFFFF;
                border-color: #FB7185;
            }
            #LeftGlassCard {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(7, 20, 38, 205),
                    stop:0.5 rgba(9, 26, 46, 185),
                    stop:1 rgba(6, 15, 30, 210)
                );
                border: 1.2px solid rgba(0, 245, 255, 95);
                border-radius: 14px;
            }
            #RightGlassCard {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(16, 14, 38, 205),
                    stop:0.5 rgba(24, 16, 48, 185),
                    stop:1 rgba(10, 14, 32, 210)
                );
                border: 1.2px solid rgba(192, 72, 255, 100);
                border-radius: 14px;
            }
            #BottomGlassCard {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(7, 18, 36, 205),
                    stop:0.5 rgba(8, 24, 42, 190),
                    stop:1 rgba(16, 14, 38, 205)
                );
                border: 1.2px solid rgba(56, 189, 248, 90);
                border-radius: 14px;
            }
            #CenterStageCard {
                background-color: qradialgradient(
                    cx:0.5, cy:0.38, radius:0.82,
                    fx:0.5, fy:0.38,
                    stop:0 rgba(0, 210, 255, 36),
                    stop:0.55 rgba(147, 51, 234, 20),
                    stop:1 rgba(6, 11, 24, 165)
                );
                border: 1px solid rgba(56, 189, 248, 85);
                border-radius: 14px;
            }
            #CardHeader {
                color: #38BDF8;
                font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
                font-size: 12.5px;
                font-weight: bold;
                letter-spacing: 1.8px;
                padding-bottom: 4px;
            }
            #TelemetryText {
                color: #E2E8F0;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 11.5px;
            }
            #NeonProgressCyan, #NeonProgressViolet {
                background-color: rgba(15, 23, 42, 225);
                border: 1px solid rgba(56, 189, 248, 70);
                border-radius: 3px;
            }
            #NeonProgressCyan::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #00F5FF);
                border-radius: 2px;
            }
            #NeonProgressViolet::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #C084FC);
                border-radius: 2px;
            }
            #HintBox {
                color: #CBD5E1;
                background-color: rgba(10, 22, 42, 185);
                border: 1px solid rgba(56, 189, 248, 80);
                border-left: 3px solid #00F5FF;
                border-radius: 8px;
                padding: 10px;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 10.5px;
            }
            #VoiceInstructionBanner {
                color: #FFFFFF;
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(2, 132, 199, 155),
                    stop:0.5 rgba(0, 225, 255, 215),
                    stop:1 rgba(2, 132, 199, 155)
                );
                border: 2.5px solid #7CEEFF;
                border-radius: 12px;
                padding: 14px 24px;
                font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
                font-size: 17.5px;
                font-weight: bold;
                letter-spacing: 1.5px;
            }
            #SubPrompt {
                color: #CBD5E1;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 10.5px;
                letter-spacing: 1.4px;
            }
            #MutedText {
                color: #CBD5E1;
                font-family: 'Segoe UI', sans-serif;
                font-size: 11.5px;
            }
            #ModernActionBtnCyan {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(0, 225, 255, 215),
                    stop:0.65 rgba(14, 116, 144, 195),
                    stop:1 rgba(245, 158, 11, 185)
                );
                color: #FFFFFF;
                border: 2px solid #5CE1E6;
                border-radius: 12px;
                text-align: left;
                padding-left: 16px;
                font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
                font-size: 13.5px;
                font-weight: bold;
                letter-spacing: 0.9px;
            }
            #ModernActionBtnCyan:hover {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00F5FF,
                    stop:0.75 #0284C7,
                    stop:1 #FBBF24
                );
            }
            #ModernActionBtnCyan:pressed {
                background-color: #00F5FF;
                color: #030610;
            }
            #ModernActionBtnViolet {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(217, 70, 239, 195),
                    stop:0.5 rgba(126, 34, 206, 185),
                    stop:1 rgba(88, 28, 135, 195)
                );
                color: #FFFFFF;
                border: 2px solid #E879F9;
                border-radius: 12px;
                text-align: left;
                padding-left: 16px;
                font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
                font-size: 13.5px;
                font-weight: bold;
                letter-spacing: 0.9px;
            }
            #ModernActionBtnViolet:hover {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #F0ABFC,
                    stop:1 #9333EA
                );
            }
            #ModernActionBtnViolet:pressed {
                background-color: #E879F9;
                color: #030610;
            }
            #ConsoleLog {
                background-color: transparent;
                border: none;
                color: #E2E8F0;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 11.5px;
            }
        """)

    def connect_signals(self):
        signals.log_signal.connect(self.append_log)
        signals.status_signal.connect(self.update_status)
        signals.listening_signal.connect(self.reactor.set_listening)
        signals.trigger_launch.connect(self.activate_jarvis)

    def start_telemetry(self):
        self.tele_timer = QTimer(self)
        self.tele_timer.timeout.connect(self.update_telemetry)
        self.tele_timer.start(1000)
        self.update_telemetry()

    def update_telemetry(self):
        now_str = time.strftime("%H:%M:%S")
        self.lbl_clock.setText(f"LOCAL TIME      :  {now_str}")
        if HAS_PSUTIL:
            cpu = int(psutil.cpu_percent(interval=None))
            ram = int(psutil.virtual_memory().percent)
            self.lbl_cpu.setText(f"CPU CORE LOAD   :  {cpu}%")
            self.bar_cpu.setValue(cpu)
            self.lbl_ram.setText(f"MEMORY ALLOC    :  {ram}%")
            self.bar_ram.setValue(ram)

    def append_log(self, tag, msg):
        ts = time.strftime("%H:%M:%S")
        color_map = {
            "JARVIS": "#34D399",
            "VOICE": "#38BDF8",
            "SYS": "#C084FC",
            "ERR": "#FB7185"
        }
        c = color_map.get(tag, "#38BDF8")
        self.log_box.append(f'<span style="color:#64748B;">[{ts}]</span> <b style="color:{c};">[{tag}]</b> {msg}')

    def update_status(self, text, color):
        if not self.launched:
            self.status_badge.setText(f"●  {text}")
            self.status_badge.setStyleSheet(f"""
                color: {color};
                background-color: rgba(8, 20, 40, 210);
                border: 1.5px solid {color};
                border-radius: 13px;
                padding: 5px 16px;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 1.1px;
            """)

    def activate_jarvis(self, source_label):
        if self.launched:
            return
        self.launched = True

        self.reactor.set_activating(True)
        self.btn_wake1.setEnabled(False)
        self.btn_wake2.setEnabled(False)
        self.voice_instruction_lbl.setText("COMMAND VERIFIED // LAUNCHING J.A.R.V.I.S...")
        self.voice_instruction_lbl.setStyleSheet("""
            color: #FFFFFF;
            background-color: qlineargradient(
                x1:0, y1:0, x2:1, y2:0,
                stop:0 rgba(5, 150, 105, 165),
                stop:0.5 rgba(16, 185, 129, 215),
                stop:1 rgba(5, 150, 105, 165)
            );
            border: 2.5px solid #34D399;
            border-radius: 12px;
            padding: 14px 24px;
            font-family: 'Bahnschrift', 'Segoe UI', sans-serif;
            font-size: 17.5px;
            font-weight: bold;
            letter-spacing: 1.5px;
        """)
        self.apply_glow(self.voice_instruction_lbl, QColor(52, 211, 153, 230), 34)
        self.sub_prompt.setText("❖   ACCESS GRANTED  //  INITIALIZING J.A.R.V.I.S MAINFRAME...")
        self.status_badge.setText("●  ACCESS GRANTED - LAUNCHING")
        self.status_badge.setStyleSheet("""
            color: #030610;
            background-color: #34D399;
            border: 1.5px solid #34D399;
            border-radius: 13px;
            padding: 5px 16px;
            font-family: 'Cascadia Code', 'Consolas', monospace;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 1.1px;
        """)

        speak_and_log(f"Command verified via {source_label}. Launching main.py from current directory.")

        script_dir = get_script_directory()
        main_script = os.path.join(script_dir, "main.py")

        if not os.path.isfile(main_script):
            signals.log_signal.emit("ERR", f"main.py not found in directory: {script_dir}")
            return

        pythonw_exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pythonw_exe):
            pythonw_exe = "pythonw"

        try:
            subprocess.Popen(
                [pythonw_exe, main_script],
                cwd=script_dir,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
            signals.log_signal.emit("SYS", f"Launched {main_script} silently via {pythonw_exe}.")
        except Exception as e:
            signals.log_signal.emit("ERR", f"Launch error: {e}")

        QTimer.singleShot(3200, self.close_app)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_1:
            self.activate_jarvis("KEY 1: HEY JARVIS WAKE UP")
        elif event.key() == Qt.Key.Key_2:
            self.activate_jarvis("KEY 2: WAKE UP JARVIS HOME")
        elif event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_Escape:
            if self.is_borderless_fs:
                self.toggle_fullscreen()
            else:
                self.close_app()

    def mousePressEvent(self, event):
        if not self.is_borderless_fs and event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if not self.is_borderless_fs and self.drag_pos is not None and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None

    def close_app(self):
        os._exit(0)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    hud = JarvisHUDWindow()
    hud.show()
    sys.exit(app.exec())