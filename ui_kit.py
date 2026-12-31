"""Shared pieces for PCTX's tool windows, so they look like the rest of the
app: a heading, lists of games drawn with their covers, and a side panel
with section cards like the game details panel."""
from __future__ import annotations

from typing import Callable, Dict, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QLabel, QListWidget,
                               QListWidgetItem, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QVBoxLayout, QWidget)

import theme

ROW_ROLE = Qt.UserRole + 40       # dict describing how a row looks
KEY_ROLE = Qt.UserRole            # whatever identifies the row (serial, save folder, ...)


def color(name: str) -> QColor:
    return QColor(theme.CLASSIC.get(name, name))


def rounded(src: QPixmap, w: int, h: int, radius: float, dpr: float = 1.0) -> QPixmap:
    """`src` scaled to fill w x h (cropping the overflow) with rounded corners."""
    out = QPixmap(int(w * dpr), int(h * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.transparent)
    if src is None or src.isNull():
        return out
    scaled = src.scaled(int(w * dpr), int(h * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = (scaled.width() - int(w * dpr)) // 2
    y = (scaled.height() - int(h * dpr)) // 2
    scaled = scaled.copy(x, y, int(w * dpr), int(h * dpr))
    scaled.setDevicePixelRatio(dpr)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, scaled)
    p.end()
    return out


class Covers:
    """Cover art for a serial at a given size, from the library's cover cache
    (the same art as the game grid), cached in memory per size."""

    def __init__(self, lib):
        self.lib = lib
        self._cache: Dict[Tuple[str, int, int, float], QPixmap] = {}

    def get(self, serial: str, w: int, h: int, dpr: float = 1.0, radius: float = 4) -> QPixmap:
        key = (serial, w, h, dpr)
        pm = self._cache.get(key)
        if pm is None:
            from main import GameEntry
            g = self.lib.games.get(serial) or GameEntry(serial=serial)
            src = self.lib._cover_pixmap(g, int(w * dpr * 1.5), int(h * dpr * 1.5)) if serial else QPixmap()
            pm = rounded(src, w, h, radius, dpr)
            self._cache[key] = pm
        return pm


# --------------------------------------------------------------------------- headings
def heading(title: str, subtitle: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    t = QLabel(title)
    f = t.font()
    f.setPointSizeF(f.pointSizeF() * 1.6)
    f.setWeight(QFont.DemiBold)
    t.setFont(f)
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setWordWrap(True)
        s.setObjectName(theme.OBJ_MUTED_LABEL)
        lay.addWidget(s)
    w.title_label = t
    return w


def section(title: str) -> Tuple[QFrame, QVBoxLayout]:
    """A card like the details panel's sections. Returns (card, body layout)."""
    box = QFrame()
    box.setObjectName("detailsSection")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(6)
    head = QLabel(title.upper())
    head.setObjectName("detailsHead")
    lay.addWidget(head)
    box.head = head
    return box, lay


def muted(text: str = "", wrap: bool = True) -> QLabel:
    l = QLabel(text)
    l.setObjectName(theme.OBJ_MUTED_LABEL)
    l.setWordWrap(wrap)
    return l


def stat(value: str, label: str) -> QLabel:
    """A big number with a small caption under it, like Play Time in the details panel."""
    l = QLabel()
    l.setTextFormat(Qt.RichText)
    l.set = lambda v, cap=label: l.setText(
        f"<div style='color:{theme.CLASSIC['muted']};font-size:8pt;font-weight:700;letter-spacing:1px'>"
        f"{cap.upper()}</div><div style='font-size:13pt;font-weight:600'>{v}</div>")
    l.set(value)
    return l


def button_grid(buttons: Sequence[QPushButton], columns: int = 2) -> QWidget:
    from PySide6.QtWidgets import QGridLayout
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(6)
    g.setVerticalSpacing(6)
    for i, b in enumerate(buttons):
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        b.setMinimumWidth(0)
        g.addWidget(b, i // columns, i % columns)
    for c in range(columns):
        g.setColumnStretch(c, 1)
    return w


def button(text: str, icon: str = "", slot: Optional[Callable] = None, primary: bool = False,
           tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if icon:
        from main import set_icon
        set_icon(b, icon)
    if primary:
        b.setObjectName(theme.OBJ_SUCCESS_BUTTON)
    if slot:
        b.clicked.connect(lambda _=False: slot())
    if tip:
        b.setToolTip(tip)
    return b


class Meter(QProgressBar):
    """A thin bar for how full something is."""

    def __init__(self):
        super().__init__()
        self.setTextVisible(False)
        self.setFixedHeight(6)
        self.setRange(0, 1000)
        c = theme.CLASSIC
        self.setStyleSheet(f"QProgressBar {{ background: {c['groove']}; border: none; border-radius: 3px; }}"
                           f"QProgressBar::chunk {{ background: {c['highlight']}; border-radius: 3px; }}")

    def set_fraction(self, f: float, warn_at: float = 0.9):
        self.setValue(int(max(0.0, min(1.0, f)) * 1000))
        c = theme.CLASSIC
        chunk = c["warning"] if f >= warn_at else c["highlight"]
        self.setStyleSheet(f"QProgressBar {{ background: {c['groove']}; border: none; border-radius: 3px; }}"
                           f"QProgressBar::chunk {{ background: {chunk}; border-radius: 3px; }}")


# --------------------------------------------------------------------------- side panel
class SidePanel(QFrame):
    """The right-hand panel of a tool window: a cover, a title, a line of
    details, then section cards. Styled like the game details panel."""

    def __init__(self, width: int = 340):
        super().__init__()
        self.setObjectName("detailsPanel")
        self.setFixedWidth(width)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(16, 16, 16, 16)
        self.lay.setSpacing(10)
        self.cover = QLabel()
        self.cover.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.cover)
        self.title = QLabel()
        self.title.setWordWrap(True)
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() * 1.35)
        f.setBold(True)
        self.title.setFont(f)
        self.lay.addWidget(self.title)
        self.meta = muted()
        self.meta.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lay.addWidget(self.meta)
        self.empty = muted("")
        self.empty.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.empty)
        self.content = QVBoxLayout()
        self.content.setSpacing(10)
        self.lay.addLayout(self.content)
        self.lay.addStretch(1)

    def set_cover(self, pm: Optional[QPixmap]):
        self.cover.setVisible(pm is not None and not pm.isNull())
        if pm is not None:
            self.cover.setPixmap(pm)

    def show_empty(self, text: str):
        self.empty.setText(text)
        self.empty.show()
        for w in (self.cover, self.title, self.meta):
            w.hide()
        for i in range(self.content.count()):
            it = self.content.itemAt(i)
            if it.widget():
                it.widget().hide()

    def show_content(self):
        self.empty.hide()
        self.title.show()
        self.meta.show()
        for i in range(self.content.count()):
            it = self.content.itemAt(i)
            if it.widget():
                it.widget().show()


# --------------------------------------------------------------------------- cover lists
class RichDelegate(QStyledItemDelegate):
    """Draws a row as: [checkbox] cover | title, subtitle, badges | value.

    A row's look comes from a dict in ROW_ROLE:
      title, sub, badges [(text, colour name or #hex)], value, value2,
      serial (for the cover), dim (draw greyed out)."""

    PAD = 8

    def __init__(self, covers: Covers, cover_w: int = 42, parent=None):
        super().__init__(parent)
        self.covers = covers
        self.cover_w = cover_w
        self.cover_h = int(cover_w * 4 / 3)

    def sizeHint(self, option, index):
        fm = QFontMetrics(option.font)
        text_h = int(fm.height() * 3.6) + 2 * self.PAD   # title, subtitle and a row of badges
        return QSize(200, max(self.cover_h + 2 * self.PAD + 4, text_h if not self.cover_w else 0))

    @staticmethod
    def _checkable(index) -> bool:
        return index.data(Qt.CheckStateRole) is not None

    @staticmethod
    def _on(index) -> bool:
        # PySide hands the state back as a plain int (2) rather than the enum.
        v = index.data(Qt.CheckStateRole)
        return getattr(v, "value", v) == Qt.Checked.value

    def _check_rect(self, rect: QRect) -> QRect:
        return QRect(rect.left() + 12, rect.center().y() - 9, 18, 18)

    def editorEvent(self, event, model, option, index):
        # Clicking anywhere on a checkable row toggles it (the whole row is the target).
        if not self._checkable(index):
            return False
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            if option.rect.contains(event.position().toPoint()):
                model.setData(index, Qt.Unchecked if self._on(index) else Qt.Checked, Qt.CheckStateRole)
                return True
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space:
            model.setData(index, Qt.Unchecked if self._on(index) else Qt.Checked, Qt.CheckStateRole)
            return True
        return False

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        d = index.data(ROW_ROLE) or {}
        c = theme.CLASSIC
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(4, 2, -4, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if selected:
            bg = QColor(c["highlight"])
            bg.setAlpha(70)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(r), 6, 6)
            p.setBrush(QColor(c["highlight"]))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3, r.height() - 16), 1.5, 1.5)
        elif hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 14) if theme.classic_variant != theme.THEME_LIGHT else QColor(0, 0, 0, 12))
            p.drawRoundedRect(QRectF(r), 6, 6)

        x = r.left() + self.PAD + 4
        if self._checkable(index):
            box = QRectF(self._check_rect(option.rect))
            on = self._on(index)
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(c["highlight"]))
            else:
                p.setPen(QColor(c["border"]))
                p.setBrush(QColor(c["base"]))
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
            if on:
                from PySide6.QtGui import QPen
                pen = QPen(QColor("#ffffff"), 2.0)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                tick = QPainterPath()
                tick.moveTo(box.left() + 4.5, box.center().y() + 0.5)
                tick.lineTo(box.left() + 7.8, box.bottom() - 5)
                tick.lineTo(box.right() - 4, box.top() + 5)
                p.setBrush(Qt.NoBrush)
                p.drawPath(tick)
            x = int(box.right()) + 12

        dim = d.get("dim")
        if dim:
            p.setOpacity(0.55)
        serial = d.get("serial")
        if serial is not None:
            dpr = option.widget.devicePixelRatioF() if option.widget else 1.0
            pm = self.covers.get(serial, self.cover_w, self.cover_h, dpr)
            p.drawPixmap(x, r.top() + (r.height() - self.cover_h) // 2, pm)
            x += self.cover_w + 12

        # right-hand value
        right = r.right() - 12
        f = QFont(option.font)
        if d.get("value"):
            fv = QFont(f)
            fv.setWeight(QFont.DemiBold)
            fm = QFontMetrics(fv)
            fs = QFont(f)
            fs.setPointSizeF(f.pointSizeF() * 0.9)
            w = max(fm.horizontalAdvance(d["value"]), QFontMetrics(fs).horizontalAdvance(d.get("value2", "")))
            vr = QRect(right - w, r.top(), w, r.height())
            p.setPen(QColor(c["text"]))
            p.setFont(fv)
            two = bool(d.get("value2"))
            p.drawText(vr.adjusted(0, 0, 0, -fm.height() // 2 - 1 if two else 0),
                       Qt.AlignRight | Qt.AlignVCenter, d["value"])
            if two:
                p.setFont(fs)
                p.setPen(QColor(c["muted"]))
                p.drawText(vr.adjusted(0, fm.height() // 2 + 2, 0, 0), Qt.AlignRight | Qt.AlignVCenter, d["value2"])
            right -= w + 16

        # title, subtitle, badges
        ft = QFont(f)
        ft.setPointSizeF(f.pointSizeF() * 1.05)
        ft.setWeight(QFont.DemiBold)
        fs = QFont(f)
        fs.setPointSizeF(f.pointSizeF() * 0.92)
        fmt, fms = QFontMetrics(ft), QFontMetrics(fs)
        badges = d.get("badges") or []
        bh = fms.height() + 4
        total = fmt.height() + (fms.height() + 2 if d.get("sub") else 0) + (bh + 4 if badges else 0)
        y = r.top() + (r.height() - total) // 2
        width = max(10, right - x)
        p.setFont(ft)
        p.setPen(QColor(c["text"]))
        p.drawText(QRect(x, y, width, fmt.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fmt.elidedText(d.get("title", ""), Qt.ElideRight, width))
        y += fmt.height() + 2
        if d.get("sub"):
            p.setFont(fs)
            p.setPen(QColor(c["muted"]))
            p.drawText(QRect(x, y, width, fms.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fms.elidedText(d["sub"], Qt.ElideRight, width))
            y += fms.height() + 4
        if badges:
            bx = x
            p.setFont(fs)
            for text, col in badges:
                qc = QColor(c.get(col, col))
                tw = fms.horizontalAdvance(text) + 14
                if bx + tw > x + width:
                    break
                fill = QColor(qc)
                fill.setAlpha(38)
                p.setPen(Qt.NoPen)
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(bx, y, tw, bh), bh / 2, bh / 2)
                p.setPen(qc)
                p.drawText(QRect(int(bx), y, tw, bh), Qt.AlignCenter, text)
                bx += tw + 6
        p.restore()


class RichList(QListWidget):
    """A list of rows drawn by RichDelegate."""

    def __init__(self, covers: Covers, cover_w: int = 42, multi: bool = False):
        super().__init__()
        self.setObjectName("richList")
        self.setItemDelegate(RichDelegate(covers, cover_w, self))
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
        self.setFrameShape(QFrame.NoFrame)
        self.setSpacing(0)
        c = theme.CLASSIC
        self.setStyleSheet(f"QListWidget#richList {{ background: {c['base']}; border: 1px solid {c['section_border']};"
                           f" border-radius: 6px; padding: 4px; outline: 0; }}"
                           f"QListWidget#richList::item {{ background: transparent; border: none; }}")

    def add(self, key, row: dict, checkable: bool = False, checked: bool = False) -> QListWidgetItem:
        it = QListWidgetItem()
        it.setData(KEY_ROLE, key)
        it.setData(ROW_ROLE, row)
        it.setData(Qt.DisplayRole, row.get("title", ""))   # type-to-search and accessibility
        if checkable:
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        else:
            it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)
        self.addItem(it)
        return it

    def keys(self, selected_only: bool = True) -> list:
        items = self.selectedItems() if selected_only else [self.item(i) for i in range(self.count())]
        return [it.data(KEY_ROLE) for it in items]

    def checked_keys(self) -> list:
        return [self.item(i).data(KEY_ROLE) for i in range(self.count())
                if self.item(i).checkState() == Qt.Checked and not self.item(i).isHidden()]

    def select_key(self, key) -> bool:
        for i in range(self.count()):
            if self.item(i).data(KEY_ROLE) == key:
                self.setCurrentRow(i)
                self.scrollToItem(self.item(i), QAbstractItemView.PositionAtCenter)
                return True
        return False


def empty_state(text: str) -> QLabel:
    l = muted(text)
    l.setAlignment(Qt.AlignCenter)
    l.setMinimumHeight(120)
    return l
