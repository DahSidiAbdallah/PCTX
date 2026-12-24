"""Small region flags, the way PCSX2's game list shows a game's region.

Drawn as simple SVGs (no image files to ship), all on the same 30x20 canvas
so they line up. Both the desktop window and Big Picture use them."""
import math
from typing import Dict

_W, _H = 30, 20


def _svg(body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_W} {_H}" width="{_W}" height="{_H}">'
            f'<clipPath id="r"><rect width="{_W}" height="{_H}" rx="2"/></clipPath><g clip-path="url(#r)">{body}</g>'
            f'<rect x=".5" y=".5" width="{_W - 1}" height="{_H - 1}" rx="1.6" fill="none" stroke="rgba(0,0,0,.25)"/></svg>')


def _usa() -> str:
    stripe = _H / 13
    s = f'<rect width="{_W}" height="{_H}" fill="#fff"/>'
    s += "".join(f'<rect y="{i * stripe:.3f}" width="{_W}" height="{stripe:.3f}" fill="#b22234"/>' for i in range(0, 13, 2))
    s += f'<rect width="12" height="{stripe * 7:.3f}" fill="#3c3b6e"/>'
    for row in range(4):
        for col in range(5 if row % 2 == 0 else 4):
            x = 1.3 + col * 2.35 + (1.17 if row % 2 else 0)
            s += f'<circle cx="{x:.2f}" cy="{1.4 + row * 2.4:.2f}" r=".55" fill="#fff"/>'
    return _svg(s)


def _europe() -> str:
    s = f'<rect width="{_W}" height="{_H}" fill="#003399"/>'
    for i in range(12):
        a = i * math.pi / 6
        s += f'<circle cx="{15 + 6 * math.sin(a):.2f}" cy="{10 - 6 * math.cos(a):.2f}" r=".85" fill="#ffcc00"/>'
    return _svg(s)


def _japan() -> str:
    return _svg(f'<rect width="{_W}" height="{_H}" fill="#fff"/><circle cx="15" cy="10" r="6" fill="#bc002d"/>')


def _korea() -> str:
    s = f'<rect width="{_W}" height="{_H}" fill="#fff"/>'
    # the taegeuk: red over blue, with the two small swirls
    s += ('<g transform="rotate(33.7 15 10)">'
          '<path d="M10 10 a5 5 0 0 1 10 0 z" fill="#cd2e3a"/><path d="M10 10 a5 5 0 0 0 10 0 z" fill="#0047a0"/>'
          '<circle cx="12.5" cy="10" r="2.5" fill="#cd2e3a"/><circle cx="17.5" cy="10" r="2.5" fill="#0047a0"/></g>')
    # the four trigrams, as short bars in each corner
    for cx, cy, ang in ((5.2, 4.4, -56.3), (24.8, 15.6, -56.3), (24.8, 4.4, 56.3), (5.2, 15.6, 56.3)):
        bars = "".join(f'<rect x="-2.4" y="{-1.6 + k * 1.2:.2f}" width="4.8" height=".75" fill="#000"/>' for k in range(3))
        s += f'<g transform="translate({cx} {cy}) rotate({ang + 90})">{bars}</g>'
    return _svg(s)


FLAGS: Dict[str, str] = {"NTSC-U": _usa(), "PAL": _europe(), "NTSC-J": _japan(), "NTSC-K": _korea()}
COUNTRY = {"NTSC-U": "USA", "PAL": "Europe", "NTSC-J": "Japan", "NTSC-K": "Korea"}


def flag_svg(region: str) -> str:
    """The flag for a region label such as "NTSC-U" ('' if unknown)."""
    return FLAGS.get(region or "", "")


def flag_pixmap(region: str, height: int = 14):
    """The flag as a QPixmap for the desktop window (None if unknown)."""
    svg = flag_svg(region)
    if not svg:
        return None
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPainter, QPixmap, QGuiApplication
    from PySide6.QtSvg import QSvgRenderer
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    w = round(height * _W / _H)
    pm = QPixmap(round(w * ratio), round(height * ratio))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm
