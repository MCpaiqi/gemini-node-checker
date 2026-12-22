"""Modern Fluent-inspired Light/Dark theme, custom icon, and table badge delegate."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import sys
from dataclasses import dataclass

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem


@dataclass(frozen=True)
class Palette:
    name: str
    is_dark: bool
    bg: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    success: str
    success_soft: str
    success_text: str
    warning: str
    warning_soft: str
    warning_text: str
    danger: str
    danger_hover: str
    danger_soft: str
    danger_text: str
    neutral_soft: str
    neutral_text: str
    selection_bg: str
    table_alt: str
    log_bg: str
    log_fg: str


LIGHT_PALETTE = Palette(
    name="light",
    is_dark=False,
    bg="#F3F6FB",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    surface_hover="#F1F5F9",
    border="#E2E8F0",
    border_strong="#CBD5E1",
    text="#0F172A",
    text_secondary="#475569",
    text_muted="#64748B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_soft="#EFF6FF",
    accent_text="#1D4ED8",
    success="#10B981",
    success_soft="#ECFDF5",
    success_text="#047857",
    warning="#D97706",
    warning_soft="#FFFBEB",
    warning_text="#B45309",
    danger="#E11D48",
    danger_hover="#BE123C",
    danger_soft="#FFF1F2",
    danger_text="#BE123C",
    neutral_soft="#F1F5F9",
    neutral_text="#475569",
    selection_bg="#DBEAFE",
    table_alt="#F8FAFC",
    log_bg="#F8FAFC",
    log_fg="#334155",
)

DARK_PALETTE = Palette(
    name="dark",
    is_dark=True,
    bg="#0B1120",
    surface="#111827",
    surface_alt="#1E293B",
    surface_hover="#243247",
    border="#1F2937",
    border_strong="#334155",
    text="#F1F5F9",
    text_secondary="#CBD5E1",
    text_muted="#94A3B8",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_soft="#172554",
    accent_text="#93C5FD",
    success="#10B981",
    success_soft="#064E3B",
    success_text="#6EE7B7",
    warning="#F59E0B",
    warning_soft="#451A03",
    warning_text="#FCD34D",
    danger="#F43F5E",
    danger_hover="#E11D48",
    danger_soft="#4C0519",
    danger_text="#FDA4AF",
    neutral_soft="#1E293B",
    neutral_text="#CBD5E1",
    selection_bg="#1E3A5F",
    table_alt="#0F172A",
    log_bg="#0F172A",
    log_fg="#CBD5E1",
)


def apply_windows_titlebar_theme(hwnd: int, dark: bool) -> None:
    """Apply native Windows 10/11 dark or light titlebar styling safely."""
    if os.name != "nt" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1 if dark else 0)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 20H1+ / Win11), 19 = older Win10 builds
        for attr in (20, 19):
            res = dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
            if res == 0:
                break
    except (AttributeError, OSError):
        pass


def resolve_icon_path() -> Path | None:
    """Locate the bundled application icon PNG in both frozen and source runs."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "icon.png")
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / "icon.png")
    for path in candidates:
        if path.is_file():
            return path
    return None


def create_app_icon(size: int = 64) -> QIcon:
    """Load the bundled application icon, falling back to a vector-drawn tile."""
    icon_path = resolve_icon_path()
    if icon_path is not None:
        source = QPixmap(str(icon_path))
        if not source.isNull():
            scaled = source.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            return QIcon(scaled)

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#2563EB"))
    grad.setColorAt(0.55, QColor("#4F46E5"))
    grad.setColorAt(1.0, QColor("#0EA5E9"))

    bg_path = QPainterPath()
    bg_path.addRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.24, size * 0.24)
    painter.fillPath(bg_path, grad)

    # 4-point star sparkle
    cx, cy = size * 0.5, size * 0.5
    outer = size * 0.30
    inner = size * 0.085
    star = QPainterPath()
    star.moveTo(cx, cy - outer)
    star.quadTo(cx + inner * 0.4, cy - inner * 0.4, cx + outer, cy)
    star.quadTo(cx + inner * 0.4, cy + inner * 0.4, cx, cy + outer)
    star.quadTo(cx - inner * 0.4, cy + inner * 0.4, cx - outer, cy)
    star.quadTo(cx - inner * 0.4, cy - inner * 0.4, cx, cy - outer)
    painter.fillPath(star, QColor("#FFFFFF"))

    painter.end()
    return QIcon(pixmap)


def build_stylesheet(p: Palette) -> str:
    """Generate the full application QSS stylesheet for the given palette."""
    return f"""
    QMainWindow, QWidget#CentralRoot, QDialog#NodeDetails {{
        background-color: {p.bg};
        color: {p.text};
        font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
        font-size: 13px;
    }}

    QWidget {{
        color: {p.text};
        font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    }}

    /* Cards */
    QFrame#Card, QFrame#SidebarCard, QFrame#HeaderBar, QFrame#InspectorBar, QFrame#LogDrawer {{
        background-color: {p.surface};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}

    QFrame#HeaderBar {{
        border-radius: 0px;
        border-left: none;
        border-right: none;
        border-top: none;
        border-bottom: 1px solid {p.border};
    }}

    /* KPI Cards */
    QFrame[kpiCard="true"] {{
        background-color: {p.surface};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}
    QFrame[kpiCard="true"]:hover {{
        border-color: {p.border_strong};
        background-color: {p.surface_hover};
    }}
    QFrame[kpiCard="true"][active="true"] {{
        border: 2px solid {p.accent};
        background-color: {p.accent_soft};
    }}

    /* Labels */
    QLabel#AppTitle {{
        font-size: 17px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#AppSubtitle {{
        font-size: 12px;
        color: {p.text_muted};
    }}
    QLabel#SectionTitle {{
        font-size: 13px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#FieldLabel {{
        font-size: 12px;
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QLabel#MutedText {{
        font-size: 12px;
        color: {p.text_muted};
    }}
    QLabel#EvidenceNote {{
        background-color: {p.accent_soft};
        color: {p.accent_text};
        border-radius: 7px;
        padding: 9px;
        font-size: 11px;
    }}
    QLabel#SuccessToast {{
        color: {p.success_text};
        font-size: 12px;
        font-weight: 600;
    }}
    QWidget#FileChip {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
        border-radius: 6px;
    }}
    QWidget#FileChip QLabel {{
        color: {p.accent_text};
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#KpiLabel {{
        font-size: 12px;
        font-weight: 600;
        color: {p.text_muted};
    }}
    QLabel#KpiValue {{
        font-size: 22px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#KpiValueSuccess {{
        font-size: 22px;
        font-weight: 700;
        color: {p.success_text};
    }}
    QLabel#KpiValueWarning {{
        font-size: 22px;
        font-weight: 700;
        color: {p.warning_text};
    }}
    QLabel#KpiValueDanger {{
        font-size: 22px;
        font-weight: 700;
        color: {p.danger_text};
    }}
    QLabel#KpiSub {{
        font-size: 11px;
        color: {p.text_muted};
    }}

    /* Status Pill in Header */
    QPushButton#CoreBadgeOk {{
        background-color: {p.success_soft};
        color: {p.success_text};
        border: 1px solid transparent;
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#CoreBadgeOk:hover {{
        border-color: {p.success};
    }}
    QPushButton#CoreBadgeMissing {{
        background-color: {p.warning_soft};
        color: {p.warning_text};
        border: 1px solid transparent;
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#CoreBadgeMissing:hover {{
        border-color: {p.warning};
    }}

    /* Inputs */
    QLineEdit, QPlainTextEdit, QSpinBox {{
        background-color: {p.surface_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 6px 10px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
        border: 1.5px solid {p.accent};
        background-color: {p.surface};
    }}
    QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled {{
        color: {p.text_muted};
        background-color: {p.bg};
    }}
    QPlainTextEdit#UrlInput {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 12px;
        padding: 8px;
    }}
    QPlainTextEdit#LogView {{
        background-color: {p.log_bg};
        color: {p.log_fg};
        border: none;
        border-top: 1px solid {p.border};
        border-radius: 0px;
        border-bottom-left-radius: 11px;
        border-bottom-right-radius: 11px;
        font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace;
        font-size: 12px;
        padding: 8px 12px;
    }}

    QSpinBox::up-button, QSpinBox::down-button {{
        width: 20px;
        border: none;
        background: transparent;
    }}

    /* Checkbox */
    QCheckBox {{
        spacing: 7px;
        font-size: 12px;
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1.5px solid {p.border_strong};
        background-color: {p.surface_alt};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
    }}

    /* Buttons */
    QPushButton {{
        background-color: {p.surface_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {p.surface_hover};
        border-color: {p.border_strong};
    }}
    QPushButton:pressed {{
        background-color: {p.border};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background-color: {p.bg};
        border-color: {p.border};
    }}

    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 11px 18px;
        font-size: 14px;
        font-weight: 700;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: {p.border_strong};
        color: {p.text_muted};
    }}

    QPushButton#DangerButton {{
        background-color: {p.danger};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 11px 18px;
        font-size: 14px;
        font-weight: 700;
    }}
    QPushButton#DangerButton:hover {{
        background-color: {p.danger_hover};
    }}
    QPushButton#DangerButton:disabled {{
        background-color: {p.border_strong};
        color: {p.text_muted};
    }}

    QPushButton#GhostButton {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        padding: 4px 8px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#GhostButton:hover {{
        background-color: {p.surface_hover};
        color: {p.text};
    }}

    /* Preset / File Chips */
    QPushButton[chip="true"] {{
        background-color: {p.surface_alt};
        color: {p.text_secondary};
        border: 1px solid {p.border};
        border-radius: 11px;
        padding: 3px 7px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton[chip="true"]:hover {{
        background-color: {p.accent_soft};
        color: {p.accent_text};
        border-color: {p.accent};
    }}
    QPushButton[chip="true"][selected="true"] {{
        background-color: {p.accent_soft};
        color: {p.accent_text};
        border-color: {p.accent};
    }}

    /* Segmented Filter Buttons */
    QFrame#SegmentedBar {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 9px;
        padding: 2px;
    }}
    QPushButton[segment="true"] {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 7px;
        padding: 5px 10px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton[segment="true"]:hover {{
        color: {p.text};
        background-color: {p.surface_hover};
    }}
    QPushButton[segment="true"]:checked {{
        background-color: {p.accent};
        color: #FFFFFF;
        border: 1px solid {p.accent};
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: {p.surface_alt};
        border: none;
        border-radius: 4px;
        height: 7px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p.accent}, stop:1 {p.success});
        border-radius: 4px;
    }}

    /* Table */
    QTableWidget {{
        background-color: {p.surface};
        alternate-background-color: {p.table_alt};
        color: {p.text};
        border: none;
        gridline-color: transparent;
        selection-background-color: {p.selection_bg};
        selection-color: {p.text};
        outline: none;
    }}
    QTableWidget::item {{
        padding: 6px 10px;
        border-bottom: 1px solid {p.border};
    }}
    QTableWidget::item:selected {{
        background-color: {p.selection_bg};
        color: {p.text};
    }}
    QHeaderView::section {{
        background-color: {p.surface_alt};
        color: {p.text_secondary};
        font-size: 12px;
        font-weight: 700;
        padding: 9px 10px;
        border: none;
        border-bottom: 1px solid {p.border};
        border-right: none;
    }}
    QHeaderView::section:last {{
        border-right: none;
    }}
    QHeaderView::section:hover {{
        background-color: {p.surface_hover};
        color: {p.text};
    }}

    /* Splitter */
    QSplitter::handle {{
        background-color: transparent;
        width: 8px;
    }}

    /* ScrollArea & Scrollbars */
    QScrollArea, QScrollArea > QWidget > QWidget, QWidget#ScrollContent {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border_strong};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.border_strong};
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
    }}

    /* Context Menu */
    QMenu {{
        background-color: {p.surface};
        color: {p.text};
        border: 1px solid {p.border_strong};
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 16px;
        border-radius: 5px;
        font-size: 12px;
    }}
    QMenu::item:selected {{
        background-color: {p.accent_soft};
        color: {p.accent_text};
    }}
    """


class BadgeDelegate(QStyledItemDelegate):
    """Semantic pills shared by region, IP type and native/broadcast columns."""

    STATUS_ROLE = Qt.ItemDataRole.UserRole + 10
    TONE_ROLE = Qt.ItemDataRole.UserRole + 11

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.palette = palette

    def set_palette(self, palette: Palette) -> None:
        self.palette = palette

    def _colors(self, tone):
        p = self.palette
        if tone in ("success", "candidate"):
            return p.success_soft, p.success_text, p.success
        if tone in ("warning", "chn"):
            return p.warning_soft, p.warning_text, p.warning
        if tone in ("danger", "error", "page_error"):
            return p.danger_soft, p.danger_text, p.danger
        if tone == "accent":
            return p.accent_soft, p.accent_text, p.accent
        return p.neutral_soft, p.neutral_text, p.text_muted

    def _background(self, painter, option, index):
        painter.setClipRect(option.rect)
        selected = option.state & QStyle.StateFlag.State_Selected
        background = self.palette.selection_bg if selected else (
            self.palette.table_alt if index.row() % 2 else self.palette.surface)
        painter.fillRect(option.rect, QColor(background))
        painter.setPen(QPen(QColor(self.palette.border), 1))
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())

    def _pill(self, painter, option, text, tone, available=None):
        bg, fg, _ = self._colors(tone)
        font = QFont(option.font)
        font.setPointSize(9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        width = min(available or option.rect.width() - 20, metrics.horizontalAdvance(text) + 18)
        width = max(0, width)
        rect = QRectF(option.rect.left() + 10, option.rect.center().y() - 11, width, 22)
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        painter.fillPath(path, QColor(bg))
        painter.setPen(QColor(fg))
        label = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(0, int(width) - 14))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        return rect

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._background(painter, option, index)
        tone = index.data(self.TONE_ROLE) or index.data(self.STATUS_ROLE) or "neutral"
        self._pill(painter, option, str(index.data() or "未知"), tone)
        painter.restore()


class RiskDelegate(BadgeDelegate):
    """Original numeric risk plus a proportional bar; unknown has no bar."""

    VALUE_ROLE = Qt.ItemDataRole.UserRole + 12

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._background(painter, option, index)
        value = index.data(self.VALUE_ROLE)
        text = str(index.data() or "未知")
        if value is None:
            painter.setFont(option.font)
            painter.setPen(QColor(self.palette.text_muted))
            painter.drawText(option.rect.adjusted(12, 0, -10, 0),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        else:
            tone = "success" if value < 25 else ("warning" if value < 70 else "danger")
            pill = self._pill(painter, option, text, tone, available=64)
            left = pill.right() + 16
            width = max(0, option.rect.right() - left - 12)
            track = QRectF(left, option.rect.center().y() - 3, width, 6)
            path = QPainterPath()
            path.addRoundedRect(track, 3, 3)
            painter.fillPath(path, QColor(self.palette.border))
            if value > 0 and width > 0:
                fill = QRectF(left, track.top(), width * min(value, 100) / 100, 6)
                path = QPainterPath()
                path.addRoundedRect(fill, 3, 3)
                painter.fillPath(path, QColor(self._colors(tone)[2]))
        painter.restore()
