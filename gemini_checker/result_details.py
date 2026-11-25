"""Grouped, on-demand node evidence without crowding the results table."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QFrame, QLabel,
    QScrollArea, QVBoxLayout, QWidget,
)

from .models import Result
from .ui_theme import Palette, build_stylesheet


class NodeDetailsDialog(QDialog):
    def __init__(self, result: Result, palette: Palette, parent=None):
        super().__init__(parent)
        self.result = result
        self.values: dict[str, QLabel] = {}
        self.setObjectName("NodeDetails")
        self.setWindowTitle("节点详情")
        self.resize(640, 620)
        self.setMinimumSize(470, 420)
        self.setStyleSheet(build_stylesheet(palette))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = self._label(result.name, "AppTitle")
        layout.addWidget(title)
        layout.addWidget(self._label(f"来源：{result.source}", "MutedText"))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        cards = QVBoxLayout(content)
        cards.setContentsMargins(0, 0, 6, 0)
        cards.setSpacing(12)
        quality = result.ip_quality
        self._card(cards, "Gemini 检测", [
            ("检测结果", result.label), ("Gemini 地区", result.region or "未知"),
            ("HTTP 状态", str(result.http_status) if result.http_status else "未获取"),
            ("总耗时", f"{result.elapsed_ms / 1000:.1f} 秒"),
            ("检测时间", result.checked_at or "未记录"),
        ], result.detail)
        note = quality.detail
        if quality.ip and result.exit_ipv4 and quality.ip != result.exit_ipv4:
            note += " IPPure 与 ipify 观察到不同出口；类型和风险分只对应 IPPure IP。"
        self._card(cards, "IP 类型与纯净度", [
            ("IPPure IP", quality.ip or "未获取"),
            ("ipify 出口 IPv4", result.exit_ipv4 or "未获取"),
            ("IP 类型", quality.type_label), ("IP 属性", quality.native_label),
            ("风险分", quality.score_label + "（越低越纯净）"),
        ], note.strip())
        self._card(cards, "网络归属", [
            ("国家", " / ".join(part for part in [quality.country, quality.country_code] if part) or "未知"),
            ("地区 / 城市", " / ".join(part for part in [quality.region, quality.city] if part) or "未知"),
            ("ASN", f"AS{quality.asn}" if quality.asn is not None else "未知"),
            ("机构", quality.organization or "未知"),
        ])
        cards.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(self.reject)
        copy = buttons.addButton("复制详情", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(self.copy_details)
        layout.addWidget(buttons)

    @staticmethod
    def _label(text, style=""):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if style:
            label.setObjectName(style)
        return label

    def _card(self, parent_layout, title, fields, note=""):
        card = QFrame()
        card.setObjectName("SidebarCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(self._label(title, "SectionTitle"))
        form = QFormLayout()
        form.setHorizontalSpacing(22)
        form.setVerticalSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for name, text in fields:
            value = self._label(text)
            self.values[name] = value
            form.addRow(self._label(name, "MutedText"), value)
        layout.addLayout(form)
        if note:
            explanation = self._label(note, "EvidenceNote")
            layout.addWidget(explanation)
        parent_layout.addWidget(card)

    def copy_details(self):
        text = [self.result.name, f"来源：{self.result.source}"]
        text.extend(f"{name}：{value.text()}" for name, value in self.values.items())
        text.extend(part for part in [self.result.detail, self.result.ip_quality.detail] if part)
        QApplication.clipboard().setText("\n".join(text))
