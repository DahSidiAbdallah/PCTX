"""Regenerate the application icon files from the SVG sources.

    python tools/build_icons.py

Needs PySide6 (already a dependency) and Pillow (build-time only:
`pip install pillow`) -- Pillow is just used to write the multi-size .ico.

Outputs (repo root):
    app_icon.ico   multi-resolution Windows icon, used for the window/taskbar
    app_icon.png   512 px render of app_icon.svg (docs, non-Windows)
    logo.png       2x render of logo.svg (the README header)

The small sizes (16-48 px) come from tools/app_icon_small.svg: the same
letters with heavier strokes, so they stay readable on the taskbar.
"""
import os
import sys

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 16-48 px use the same mark with heavier strokes so the letters stay open.
SMALL_SVG = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon_small.svg"), encoding="utf-8").read()


def render(svg_bytes: bytes, size: int) -> QImage:
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    renderer.render(p)
    p.end()
    return img


def to_pil(img: QImage):
    from PIL import Image
    img = img.convertToFormat(QImage.Format_RGBA8888)
    ptr = img.constBits()
    return Image.frombuffer("RGBA", (img.width(), img.height()), bytes(ptr), "raw", "RGBA", img.bytesPerLine(), 1)


def main() -> int:
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    full_svg = open(os.path.join(ROOT, "app_icon.svg"), "rb").read()

    big = render(full_svg, 512)
    big.save(os.path.join(ROOT, "app_icon.png"))

    frames = {}
    for s in (16, 24, 32, 48):
        frames[s] = to_pil(render(SMALL_SVG.encode(), s))
    for s in (64, 128, 256):
        frames[s] = to_pil(render(full_svg, s))

    largest = frames[256]
    largest.save(
        os.path.join(ROOT, "app_icon.ico"),
        format="ICO",
        sizes=[(s, s) for s in sorted(frames)],
        append_images=[frames[s] for s in sorted(frames) if s != 256],
    )
    renderer = QSvgRenderer(QByteArray(open(os.path.join(ROOT, "logo.svg"), "rb").read()))
    size = renderer.defaultSize() * 2
    logo = QImage(size, QImage.Format_ARGB32)
    logo.fill(Qt.transparent)
    p = QPainter(logo)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    renderer.render(p)
    p.end()
    logo.save(os.path.join(ROOT, "logo.png"))
    print("wrote app_icon.png, logo.png and app_icon.ico with sizes", sorted(frames))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
