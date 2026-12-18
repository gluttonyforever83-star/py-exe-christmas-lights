"""
Новогодний оверлей для Windows: гирлянда по панели задач + ёлка из огоньков над треем.

Установка и запуск (в cmd / PowerShell, в папке со скриптом):
    pip install PyQt6
    pythonw christmas_lights.py

Выход: правый клик по иконке в трее -> «Выход».
"""
import sys
import math
import random
import time
import ctypes

from PyQt6.QtCore import Qt, QTimer, QRect, QPointF
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QPixmap, QRadialGradient, QBrush, QIcon, QPolygonF
)
from PyQt6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu

PALETTE = [
    (60, 255, 70),    # зелёный
    (255, 55, 65),    # красный
    (80, 175, 255),   # голубой
    (255, 215, 90),   # жёлтый
]
TREE_PALETTE = PALETTE + [(255, 70, 220), (255, 255, 255)]

# ---- WinAPI: держим окно поверх панели задач --------------------------------
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010


def force_topmost(hwnd: int):
    try:
        ctypes.windll.user32.SetWindowPos(
            hwnd, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    except Exception:
        pass


# ---- Кэш спрайтов свечения --------------------------------------------------
_glow_cache = {}


def glow_sprite(rgb, radius):
    key = (rgb, radius)
    pm = _glow_cache.get(key)
    if pm is None:
        size = radius * 2
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        g = QRadialGradient(radius, radius, radius)
        g.setColorAt(0.0, QColor(*rgb, 255))
        g.setColorAt(0.25, QColor(*rgb, 170))
        g.setColorAt(0.6, QColor(*rgb, 45))
        g.setColorAt(1.0, QColor(*rgb, 0))
        p = QPainter(pm)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(0, 0, size, size)
        p.end()
        _glow_cache[key] = pm
    return pm


class Light:
    __slots__ = ("x", "y", "angle", "rgb", "phase", "speed", "size", "leaf")

    def __init__(self, x, y, angle, rgb, size, leaf):
        self.x, self.y, self.angle = x, y, angle
        self.rgb = rgb
        self.size = size
        self.leaf = leaf
        self.phase = random.uniform(0, math.tau)
        self.speed = random.uniform(1.2, 3.0)

    def brightness(self, t):
        # плавное мигание 0.2 .. 1.0
        return 0.2 + 0.8 * (0.5 + 0.5 * math.sin(t * self.speed + self.phase))


class Overlay(QWidget):
    WAVE_AMP = 6
    WAVE_LEN = 260
    TREE_H = 175
    TREE_W = 100

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._layout_key = None
        self.garland, self.tree = [], []
        self.wire = QPolygonF()
        self.taskbar_top = 0
        self.garland_rect = QRect()
        self.tree_rect = QRect()
        self.t0 = time.perf_counter()
        self.t = 0.0

        self.relayout()
        self.show()
        force_topmost(int(self.winId()))

        self.anim = QTimer(self)
        self.anim.timeout.connect(self.tick)
        self.anim.start(33)

        self.keeper = QTimer(self)
        self.keeper.timeout.connect(self.keep_on_top)
        self.keeper.start(1000)

    # ---- геометрия -----------------------------------------------------------
    def wave_y(self, x):
        return self.taskbar_top + 3 + self.WAVE_AMP * math.sin(x / self.WAVE_LEN * math.tau)

    def relayout(self):
        screen = QApplication.primaryScreen()
        geo, avail = screen.geometry(), screen.availableGeometry()
        key = (geo.getRect(), avail.getRect())
        if key == self._layout_key:
            return
        self._layout_key = key

        self.setGeometry(geo)
        W = geo.width()
        if avail.bottom() < geo.bottom():            # панель задач снизу
            self.taskbar_top = avail.bottom() + 1 - geo.top()
        else:                                        # скрыта / сбоку — берём 48px
            self.taskbar_top = geo.height() - 48

        rnd = random.Random(2027)

        # провод гирлянды
        self.wire = QPolygonF([QPointF(x, self.wave_y(x)) for x in range(0, W + 4, 4)])

        # лампочки-листики на проводе
        self.garland = []
        x = 20
        while x < W:
            y = self.wave_y(x)
            slope = math.atan(
                self.WAVE_AMP * math.tau / self.WAVE_LEN
                * math.cos(x / self.WAVE_LEN * math.tau))
            side = rnd.choice((-1, 1)) * rnd.randint(5, 9)
            ang = math.degrees(slope) + rnd.choice((-55, -35, 35, 55))
            self.garland.append(
                Light(x, y + side, ang, rnd.choice(PALETTE), rnd.randint(13, 16), True))
            x += rnd.randint(70, 125)

        # ёлка из огоньков
        cx = W - 62
        top = self.taskbar_top - self.TREE_H - 4
        self.tree = []
        n = 330
        for i in range(n):
            tt = (i / n) ** 0.85
            half = tt * self.TREE_W / 2 + 2
            ang = i * 2.399963                       # золотой угол
            px = cx + math.sin(ang) * half * rnd.uniform(0.55, 1.0)
            py = top + tt * self.TREE_H + rnd.uniform(-2, 2)
            self.tree.append(Light(px, py, 0, rnd.choice(TREE_PALETTE),
                                   rnd.choice((4, 5, 5, 6)), False))

        self.garland_rect = QRect(0, self.taskbar_top - 30, W, 70)
        self.tree_rect = QRect(int(cx - self.TREE_W / 2 - 20), int(top - 14),
                               self.TREE_W + 40, self.TREE_H + 50)
        self.update()

    # ---- служебное -----------------------------------------------------------
    def keep_on_top(self):
        self.relayout()
        force_topmost(int(self.winId()))

    def tick(self):
        self.t = time.perf_counter() - self.t0
        self.update(self.garland_rect)
        self.update(self.tree_rect)

    # ---- отрисовка -------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        region = event.rect()
        t = self.t

        # провод
        p.setPen(QPen(QColor(55, 55, 55, 220), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(self.wire)
        p.setPen(Qt.PenStyle.NoPen)

        # гирлянда
        for l in self.garland:
            if not region.intersects(QRect(int(l.x) - 30, int(l.y) - 30, 60, 60)):
                continue
            b = l.brightness(t)
            p.setOpacity(b * 0.8)
            r = l.size * 2
            p.drawPixmap(int(l.x - r), int(l.y - r), glow_sprite(l.rgb, r))
            p.setOpacity(0.35 + 0.65 * b)
            p.save()
            p.translate(l.x, l.y)
            p.rotate(l.angle)
            c = QColor(*l.rgb)
            p.setBrush(c)
            p.drawEllipse(QPointF(0, 0), l.size / 2, l.size / 4.2)
            p.setBrush(QColor(255, 255, 255, 140))
            p.drawEllipse(QPointF(-l.size * 0.12, -l.size * 0.07),
                          l.size / 6, l.size / 14)
            p.restore()

        # ёлка
        for l in self.tree:
            if not region.contains(int(l.x), int(l.y)):
                continue
            b = l.brightness(t)
            p.setOpacity(b * 0.85)
            r = l.size * 2
            p.drawPixmap(int(l.x - r), int(l.y - r), glow_sprite(l.rgb, r))
            p.setOpacity(0.5 + 0.5 * b)
            p.setBrush(QColor(*l.rgb))
            p.drawEllipse(QPointF(l.x, l.y), l.size / 3.2, l.size / 3.2)

        p.end()


def make_tray_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPixmap(0, 0, glow_sprite((255, 215, 90), 32))
    p.setBrush(QColor(255, 80, 80))
    p.drawEllipse(QPointF(32, 34), 12, 16)
    p.setBrush(QColor(70, 70, 70))
    p.drawRect(26, 10, 12, 8)
    p.end()
    return QIcon(pm)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    overlay = Overlay()

    tray = QSystemTrayIcon(make_tray_icon(), app)
    tray.setToolTip("Новогодняя гирлянда")
    menu = QMenu()
    menu.addAction("Выход", app.quit)
    tray.setContextMenu(menu)
    tray.show()

    app._keep = (overlay, tray, menu)   # чтобы объекты не собрал GC
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
