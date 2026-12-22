"""Modern native desktop GUI built with PyQt6. Only the Qt main thread touches widgets."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import os
from pathlib import Path
import sys
import threading

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent, QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .core import CoreError, discover_core
from .models import Result
from .report import export_csv, export_json
from .result_details import NodeDetailsDialog
from .scanner import run_scan
from .subscription import SubscriptionError, download_subscription, filter_nodes, parse_subscription
from .ui_theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    BadgeDelegate,
    Palette,
    RiskDelegate,
    apply_windows_titlebar_theme,
    build_stylesheet,
    create_app_icon,
)

PRESET_FILTERS = [
    ("台湾", "TW|台湾"),
    ("美国", "US|美国"),
    ("日本", "JP|日本"),
    ("新加坡", "SG|新加坡"),
    ("香港", "HK|香港"),
]

FILTER_ALL = "all"
FILTER_CANDIDATE = "candidate"
FILTER_CHN = "chn"
FILTER_OTHER = "other"


class ScanBridge(QObject):
    """Thread-safe signal bridge from background scan thread to Qt GUI thread."""

    log = pyqtSignal(str)
    error = pyqtSignal(str)
    total = pyqtSignal(int)
    result = pyqtSignal(object)
    done = pyqtSignal()


class NumericTableItem(QTableWidgetItem):
    """QTableWidgetItem that sorts numerically using a stored float/int key."""

    SORT_ROLE = Qt.ItemDataRole.UserRole + 20

    def __lt__(self, other: QTableWidgetItem) -> bool:
        left = self.data(self.SORT_ROLE)
        right = other.data(self.SORT_ROLE)
        if left is not None and right is not None:
            return left < right
        return super().__lt__(other)


class KpiCard(QFrame):
    """Clickable KPI summary card."""

    clicked = pyqtSignal(str)

    def __init__(self, filter_key: str, title: str, value_style: str = "KpiValue", parent=None):
        super().__init__(parent)
        self.filter_key = filter_key
        self.setProperty("kpiCard", True)
        self.setProperty("active", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(2)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("KpiLabel")
        self.value_label = QLabel("0")
        self.value_label.setObjectName(value_style)
        self.sub_label = QLabel("—")
        self.sub_label.setObjectName("KpiSub")

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.sub_label)

    def set_data(self, value: str, sub: str) -> None:
        self.value_label.setText(value)
        self.sub_label.setText(sub)

    def set_active(self, active: bool) -> None:
        if self.property("active") != active:
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.filter_key)
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gemini 节点地区检测")
        self.setWindowIcon(create_app_icon(64))
        self.setAcceptDrops(True)

        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(1320, max(1080, avail.width() - 120))
            h = min(820, max(700, avail.height() - 100))
            self.resize(w, h)
        else:
            self.resize(1240, 820)
        self.setMinimumSize(1020, 680)

        self.palette_theme: Palette = LIGHT_PALETTE
        self.cancel_event = threading.Event()
        self.running = False
        self.closing = False
        self.results: list[Result] = []
        self.files: list[str] = []
        self.total = 0
        self.current_filter = FILTER_ALL
        self.log_expanded = False
        self._details_dialog = None

        self.bridge = ScanBridge(self)
        self.bridge.log.connect(self._append_log)
        self.bridge.error.connect(self._on_scan_error)
        self.bridge.total.connect(self._on_scan_total)
        self.bridge.result.connect(self._on_scan_result)
        self.bridge.done.connect(self._on_scan_done)

        self._build_ui()
        self._apply_theme(LIGHT_PALETTE)
        self._refresh_core_badge()
        self._update_url_count()
        self._update_kpis()
        self._update_empty_state()

        # Copy shortcut on table
        copy_shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        copy_shortcut.activated.connect(self.copy_selected_row)
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), self.table)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.show_node_details)

    # ------------------------------------------------------------------ UI Build
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("CentralRoot")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_header())

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(16, 14, 16, 14)
        body_layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_sidebar())
        splitter.addWidget(self._build_workspace())
        splitter.setSizes([300, 980])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        body_layout.addWidget(splitter)
        outer.addWidget(body, 1)

        self.config_widgets = [
            self.urls_edit,
            self.clear_urls_btn,
            self.import_btn,
            self.clear_files_btn,
            self.core_edit,
            self.auto_detect_core_btn,
            self.browse_core_btn,
            self.proxy_check,
            self.proxy_edit,
            self.pattern_edit,
            self.workers_spin,
            self.timeout_spin,
            self.ip_quality_check,
            self.proxy_options_btn,
            *self.preset_buttons,
        ]

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(56)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 0, 20, 0)
        layout.setSpacing(12)

        icon_label = QLabel()
        icon_label.setPixmap(create_app_icon(34).pixmap(34, 34))
        layout.addWidget(icon_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_col.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Gemini 节点地区检测")
        title.setObjectName("AppTitle")
        subtitle = QLabel("逐节点独立内核隔离 · 地区标记初筛 · IP 类型与纯净度")
        subtitle.setObjectName("AppSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        layout.addLayout(title_col)

        layout.addStretch(1)

        self.core_badge_btn = QPushButton("内核状态")
        self.core_badge_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.core_badge_btn.setToolTip("点击选择 Clash / Mihomo 内核可执行文件")
        self.core_badge_btn.clicked.connect(self.choose_core)
        layout.addWidget(self.core_badge_btn)

        self.theme_btn = QPushButton("深色模式")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self.toggle_theme)
        layout.addWidget(self.theme_btn)

        return header

    def _build_sidebar(self) -> QWidget:
        panel = QWidget()
        panel.setMinimumWidth(276)
        panel.setMaximumWidth(380)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 8, 0)
        panel_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)

        scroll_content = QWidget()
        scroll_content.setObjectName("ScrollContent")
        scroll_content.setAutoFillBackground(False)
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 2, 0)
        scroll_layout.setSpacing(12)

        # ---- Card 1: Subscription Sources ----
        src_card = QFrame()
        src_card.setObjectName("SidebarCard")
        src_layout = QVBoxLayout(src_card)
        src_layout.setContentsMargins(12, 12, 12, 12)
        src_layout.setSpacing(8)

        src_hdr = QHBoxLayout()
        src_title = QLabel("订阅来源")
        src_title.setObjectName("SectionTitle")
        self.url_count_label = QLabel("0 条链接")
        self.url_count_label.setObjectName("MutedText")
        self.clear_urls_btn = QPushButton("清空")
        self.clear_urls_btn.setObjectName("GhostButton")
        self.clear_urls_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_urls_btn.clicked.connect(self._clear_urls)
        src_hdr.addWidget(src_title)
        src_hdr.addStretch(1)
        src_hdr.addWidget(self.url_count_label)
        src_hdr.addWidget(self.clear_urls_btn)
        src_layout.addLayout(src_hdr)

        self.urls_edit = QPlainTextEdit()
        self.urls_edit.setObjectName("UrlInput")
        self.urls_edit.setPlaceholderText("每行粘贴一条 Clash / Mihomo YAML 订阅链接…\n（链接不会写入日志或导出报告）")
        self.urls_edit.setFixedHeight(74)
        self.urls_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.urls_edit.textChanged.connect(self._update_url_count)
        src_layout.addWidget(self.urls_edit)

        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        self.import_btn = QPushButton("导入本地 YAML…")
        self.import_btn.setToolTip("选择 YAML 文件，也可以直接拖入窗口")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.clicked.connect(self.import_files)
        self.clear_files_btn = QPushButton("清除")
        self.clear_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_files_btn.clicked.connect(self.clear_files)
        self.clear_files_btn.setVisible(False)
        file_row.addWidget(self.import_btn, 1)
        file_row.addWidget(self.clear_files_btn)
        src_layout.addLayout(file_row)

        self.file_hint_label = QLabel("支持直接将 .yaml / .yml 文件拖入窗口")
        self.file_hint_label.setObjectName("MutedText")
        self.file_hint_label.setWordWrap(True)
        self.file_hint_label.setVisible(False)
        src_layout.addWidget(self.file_hint_label)

        self.file_chips_container = QWidget()
        self.file_chips_layout = QVBoxLayout(self.file_chips_container)
        self.file_chips_layout.setContentsMargins(0, 2, 0, 0)
        self.file_chips_layout.setSpacing(5)
        self.file_chips_container.setVisible(False)
        src_layout.addWidget(self.file_chips_container)

        scroll_layout.addWidget(src_card)

        # ---- Card 2: Runtime Settings ----
        cfg_card = QFrame()
        cfg_card.setObjectName("SidebarCard")
        cfg_layout = QVBoxLayout(cfg_card)
        cfg_layout.setContentsMargins(12, 12, 12, 12)
        cfg_layout.setSpacing(8)

        cfg_title = QLabel("检测配置")
        cfg_title.setObjectName("SectionTitle")
        cfg_layout.addWidget(cfg_title)

        # Clash / Mihomo core
        core_lbl = QLabel("Clash / Mihomo 内核（自动识别）")
        core_lbl.setObjectName("FieldLabel")
        cfg_layout.addWidget(core_lbl)

        core_row = QHBoxLayout()
        core_row.setSpacing(6)
        self.core_edit = QLineEdit(discover_core())
        self.core_edit.setPlaceholderText(
            "选择 mihomo / verge-mihomo" if os.name != "nt" else "自动识别或选择 mihomo.exe / verge-mihomo.exe"
        )
        self.core_edit.textChanged.connect(self._refresh_core_badge)
        self.auto_detect_core_btn = QPushButton("自动识别")
        self.auto_detect_core_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_detect_core_btn.setToolTip("自动查找本机安装的 Clash / Mihomo 内核")
        self.auto_detect_core_btn.clicked.connect(self.auto_detect_core)
        self.browse_core_btn = QPushButton("浏览…")
        self.browse_core_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_core_btn.clicked.connect(self.choose_core)
        core_row.addWidget(self.core_edit, 1)
        core_row.addWidget(self.auto_detect_core_btn)
        core_row.addWidget(self.browse_core_btn)
        cfg_layout.addLayout(core_row)

        # Subscription proxy settings stay available without filling the sidebar.
        self.proxy_options_btn = QPushButton("▸ 订阅下载代理 · 已启用")
        self.proxy_options_btn.setObjectName("GhostButton")
        self.proxy_options_btn.setCheckable(True)
        self.proxy_options_btn.setToolTip("展开设置订阅下载代理；默认 http://127.0.0.1:7897")
        cfg_layout.addWidget(self.proxy_options_btn)
        self.proxy_options = QWidget()
        proxy_layout = QVBoxLayout(self.proxy_options)
        proxy_layout.setContentsMargins(0, 0, 0, 0)
        proxy_layout.setSpacing(6)
        self.proxy_options.setVisible(False)
        self.proxy_options_btn.toggled.connect(self._toggle_proxy_options)
        self.proxy_check = QCheckBox("订阅下载代理")
        self.proxy_check.setChecked(True)
        self.proxy_check.toggled.connect(self._on_proxy_toggled)
        proxy_layout.addWidget(self.proxy_check)

        self.proxy_edit = QLineEdit("http://127.0.0.1:7897")
        self.proxy_edit.setPlaceholderText("例如 http://127.0.0.1:7897")
        proxy_layout.addWidget(self.proxy_edit)

        proxy_hint = QLabel("仅用于下载订阅；节点检测走各自独立代理")
        proxy_hint.setObjectName("MutedText")
        proxy_hint.setWordWrap(True)
        proxy_layout.addWidget(proxy_hint)
        cfg_layout.addWidget(self.proxy_options)

        # Regex Filter + Presets
        filter_lbl = QLabel("名称筛选（正则表达式，留空测全部）")
        filter_lbl.setObjectName("FieldLabel")
        cfg_layout.addWidget(filter_lbl)

        self.pattern_edit = QLineEdit()
        self.pattern_edit.setClearButtonEnabled(True)
        self.pattern_edit.setPlaceholderText("例如 TW|台湾 或 Fixed")
        self.pattern_edit.textChanged.connect(self._sync_preset_chips)
        cfg_layout.addWidget(self.pattern_edit)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(5)
        self.preset_buttons: list[QPushButton] = []
        for label, regex in PRESET_FILTERS:
            btn = QPushButton(label)
            btn.setProperty("chip", True)
            btn.setProperty("selected", False)
            btn.setProperty("regex", regex)
            btn.setToolTip(f"填入筛选正则：{regex}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, r=regex: self._toggle_preset(r))
            preset_row.addWidget(btn)
            self.preset_buttons.append(btn)
        preset_row.addStretch(1)
        cfg_layout.addLayout(preset_row)

        self.ip_quality_check = QCheckBox("IP 类型与纯净度（IPPure IPv4）")
        self.ip_quality_check.setChecked(True)
        self.ip_quality_check.setToolTip("通过每个节点固定使用 IPv4 查询 IPPure，解析和查询合计最长 8 秒；失败不影响 Gemini 地区结果。")
        cfg_layout.addWidget(self.ip_quality_check)
        quality_hint = QLabel("风险分 0–100，越低越纯净；住宅 / 机房、原生 / 广播属性仅供参考")
        quality_hint.setObjectName("MutedText")
        quality_hint.setWordWrap(True)
        cfg_layout.addWidget(quality_hint)

        # Concurrency & Timeout
        num_row = QHBoxLayout()
        num_row.setSpacing(12)

        w_col = QVBoxLayout()
        w_col.setSpacing(4)
        w_lbl = QLabel("并发数 (1–10)")
        w_lbl.setObjectName("FieldLabel")
        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(1, 10)
        self.workers_spin.setValue(3)
        w_col.addWidget(w_lbl)
        w_col.addWidget(self.workers_spin)

        t_col = QVBoxLayout()
        t_col.setSpacing(4)
        t_lbl = QLabel("单次超时 (秒)")
        t_lbl.setObjectName("FieldLabel")
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(3, 120)
        self.timeout_spin.setValue(20)
        self.timeout_spin.setSuffix(" s")
        t_col.addWidget(t_lbl)
        t_col.addWidget(self.timeout_spin)

        num_row.addLayout(w_col, 1)
        num_row.addLayout(t_col, 1)
        cfg_layout.addLayout(num_row)

        safety_note = QLabel("独立检测，不改动系统代理或当前节点。\n非 CHN 仅为地区候选，仍需手动验证对话。")
        safety_note.setObjectName("EvidenceNote")
        safety_note.setWordWrap(True)
        cfg_layout.addWidget(safety_note)

        scroll_layout.addWidget(cfg_card)
        scroll_layout.addStretch(1)
        scroll.setWidget(scroll_content)
        panel_layout.addWidget(scroll, 1)

        # ---- Pinned Primary CTA ----
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.start_btn = QPushButton("开始检测")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start_scan)

        self.cancel_btn = QPushButton("取消检测")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_scan)

        action_row.addWidget(self.start_btn, 1)
        action_row.addWidget(self.cancel_btn, 1)
        panel_layout.addLayout(action_row)

        return panel

    def _build_workspace(self) -> QWidget:
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(10)

        # ---- KPI Row ----
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_total = KpiCard(FILTER_ALL, "检测进度", "KpiValue")
        self.kpi_candidate = KpiCard(FILTER_CANDIDATE, "非 CHN 候选", "KpiValueSuccess")
        self.kpi_chn = KpiCard(FILTER_CHN, "CHN 节点", "KpiValueWarning")
        self.kpi_other = KpiCard(FILTER_OTHER, "未知 / 失败", "KpiValueDanger")

        self.kpi_cards = {
            FILTER_ALL: self.kpi_total,
            FILTER_CANDIDATE: self.kpi_candidate,
            FILTER_CHN: self.kpi_chn,
            FILTER_OTHER: self.kpi_other,
        }
        for card in self.kpi_cards.values():
            card.clicked.connect(self._set_filter)
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        # ---- Progress Bar ----
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)

        # ---- Main Table Card ----
        table_card = QFrame()
        table_card.setObjectName("Card")
        tc_layout = QVBoxLayout(table_card)
        tc_layout.setContentsMargins(12, 10, 12, 10)
        tc_layout.setSpacing(10)

        # Toolbar inside table card
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        seg_frame = QFrame()
        seg_frame.setObjectName("SegmentedBar")
        seg_layout = QHBoxLayout(seg_frame)
        seg_layout.setContentsMargins(2, 2, 2, 2)
        seg_layout.setSpacing(2)

        self.seg_group = QButtonGroup(self)
        self.seg_group.setExclusive(True)
        self.seg_buttons: dict[str, QPushButton] = {}
        for key, label in [
            (FILTER_ALL, "全部"),
            (FILTER_CANDIDATE, "非 CHN 候选"),
            (FILTER_CHN, "仅 CHN"),
            (FILTER_OTHER, "未知 / 失败"),
        ]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("segment", True)
            btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self.seg_group.addButton(btn)
            seg_layout.addWidget(btn)
            self.seg_buttons[key] = btn
        self.seg_buttons[FILTER_ALL].setChecked(True)
        toolbar.addWidget(seg_frame)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索节点、IP、住宅 / 机房…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(90)
        self.search_edit.textChanged.connect(self.refresh_table)
        toolbar.addWidget(self.search_edit, 1)

        self.copy_cand_btn = QPushButton("复制候选")
        self.copy_cand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_cand_btn.clicked.connect(self.copy_candidates)
        self.export_btn = QPushButton("导出 CSV / JSON")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_menu = QMenu(self.export_btn)
        export_menu.addAction("导出 CSV…", lambda: self.export_results("csv"))
        export_menu.addAction("导出 JSON…", lambda: self.export_results("json"))
        self.export_btn.setMenu(export_menu)

        toolbar.addWidget(self.copy_cand_btn)
        toolbar.addWidget(self.export_btn)
        tc_layout.addLayout(toolbar)

        # Stacked widget: Empty State vs Table
        self.table_stack = QStackedWidget()

        empty_widget = QWidget()
        empty_layout = QVBoxLayout(empty_widget)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(6)
        self.empty_title = QLabel("尚无检测结果")
        self.empty_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_sub = QLabel("在左侧填入订阅链接或拖入本地 YAML 文件，点击「开始检测」开始逐节点扫描")
        self.empty_sub.setObjectName("MutedText")
        self.empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_sub)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["节点名称", "Gemini 地区", "出口 IPv4", "IP 类型", "IP 属性", "纯净度风险分"])
        self.table.horizontalHeaderItem(1).setToolTip("未登录 Gemini 页面的地区标记，非 CHN 未验证账号可对话。")
        self.table.horizontalHeaderItem(2).setToolTip("优先显示 IPPure 观察到的出口；不可用时显示 ipify，具体来源见提示及节点详情。")
        self.table.horizontalHeaderItem(3).setToolTip("IPPure 的住宅 / 机房分类，缺失字段显示未知。")
        self.table.horizontalHeaderItem(4).setToolTip("IPPure 的原生 / 广播属性，缺失字段显示未知。")
        self.table.horizontalHeaderItem(5).setToolTip("IPPure 原始风险分 0–100，越低越纯净。点击按数值排序；未知不代表低风险。")
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_table_menu)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self.show_node_details())
        self.table.setToolTip("双击或按 Enter 查看节点详情；Ctrl+C 复制所选结果；右键查看更多操作。")

        self.badge_delegate = BadgeDelegate(self.palette_theme, self.table)
        self.table.setItemDelegateForColumn(1, self.badge_delegate)
        self.table.setItemDelegateForColumn(3, self.badge_delegate)
        self.table.setItemDelegateForColumn(4, self.badge_delegate)
        self.risk_delegate = RiskDelegate(self.palette_theme, self.table)
        self.table.setItemDelegateForColumn(5, self.risk_delegate)

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in [(1, 106), (2, 160), (3, 94), (4, 94), (5, 182)]:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(column, width)
        self.table.sortItems(5, Qt.SortOrder.AscendingOrder)
        self.table.viewport().installEventFilter(self)

        self.table_stack.addWidget(empty_widget)
        self.table_stack.addWidget(self.table)
        tc_layout.addWidget(self.table_stack, 1)

        layout.addWidget(table_card, 1)

        self.toast_label = QLabel("")
        self.toast_label.setObjectName("SuccessToast")
        self.toast_label.setVisible(False)

        # ---- Collapsible Log Drawer ----
        log_drawer = QFrame()
        log_drawer.setObjectName("LogDrawer")
        ld_layout = QVBoxLayout(log_drawer)
        ld_layout.setContentsMargins(0, 0, 0, 0)
        ld_layout.setSpacing(0)

        log_hdr = QHBoxLayout()
        log_hdr.setContentsMargins(12, 6, 10, 6)
        log_hdr.setSpacing(8)
        self.log_toggle_btn = QPushButton("▸ 运行日志")
        self.log_toggle_btn.setObjectName("GhostButton")
        self.log_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.log_toggle_btn.clicked.connect(self._toggle_log)

        self.log_preview_label = QLabel("就绪")
        self.log_preview_label.setObjectName("MutedText")
        self.log_preview_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.clear_log_btn = QPushButton("清空")
        self.clear_log_btn.setObjectName("GhostButton")
        self.clear_log_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_log_btn.setVisible(False)
        self.clear_log_btn.clicked.connect(self._clear_log)

        log_hdr.addWidget(self.log_toggle_btn)
        log_hdr.addWidget(self.log_preview_label, 1)
        log_hdr.addWidget(self.toast_label)
        log_hdr.addWidget(self.clear_log_btn)
        ld_layout.addLayout(log_hdr)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(112)
        self.log_view.setVisible(False)
        ld_layout.addWidget(self.log_view)
        layout.addWidget(log_drawer)

        return right

    # ------------------------------------------------------------------ Theme
    def eventFilter(self, watched, event):
        if watched is self.table.viewport() and event.type() == QEvent.Type.Resize:
            compact = event.size().width() < 800
            widths = (90, 134, 76, 76, 120) if compact else (106, 160, 94, 94, 182)
            for column, width in enumerate(widths, 1):
                self.table.setColumnWidth(column, width)
        return super().eventFilter(watched, event)

    def _apply_theme(self, palette: Palette) -> None:
        self.palette_theme = palette
        self.setStyleSheet(build_stylesheet(palette))
        self.badge_delegate.set_palette(palette)
        self.risk_delegate.set_palette(palette)
        self.table.viewport().update()
        self.theme_btn.setText("浅色模式" if palette.is_dark else "深色模式")
        apply_windows_titlebar_theme(int(self.winId()), palette.is_dark)

    def toggle_theme(self) -> None:
        self._apply_theme(LIGHT_PALETTE if self.palette_theme.is_dark else DARK_PALETTE)

    # ------------------------------------------------------------------ Config Helpers
    def _refresh_core_badge(self) -> None:
        path = self.core_edit.text().strip()
        ok = bool(path) and Path(path).is_file()
        if ok:
            self.core_badge_btn.setObjectName("CoreBadgeOk")
            self.core_badge_btn.setText("● Clash / Mihomo 已就绪")
            self.core_badge_btn.setToolTip(path)
        else:
            self.core_badge_btn.setObjectName("CoreBadgeMissing")
            self.core_badge_btn.setText("● 未找到 Clash / Mihomo 内核")
        self.core_badge_btn.style().unpolish(self.core_badge_btn)
        self.core_badge_btn.style().polish(self.core_badge_btn)

    def _update_url_count(self) -> None:
        urls = [line.strip() for line in self.urls_edit.toPlainText().splitlines() if line.strip()]
        self.url_count_label.setText(f"{len(urls)} 条链接 · {len(self.files)} 个文件")

    def _clear_urls(self) -> None:
        self.urls_edit.clear()

    def _on_proxy_toggled(self, checked: bool) -> None:
        self.proxy_edit.setEnabled(checked and not self.running)
        self._toggle_proxy_options(self.proxy_options_btn.isChecked())

    def _toggle_proxy_options(self, expanded: bool) -> None:
        self.proxy_options.setVisible(expanded)
        state = "已启用" if self.proxy_check.isChecked() else "未启用"
        self.proxy_options_btn.setText(f"{'▾' if expanded else '▸'} 订阅下载代理 · {state}")

    def _toggle_preset(self, regex: str) -> None:
        known = {part for _, preset in PRESET_FILTERS for part in preset.split("|")}
        parts = [part for part in self.pattern_edit.text().strip().split("|") if part]
        # Complex handwritten expressions stay intact until a preset is chosen.
        if any(part not in known for part in parts):
            parts = []
        target = regex.split("|")
        if all(part in parts for part in target):
            parts = [part for part in parts if part not in target]
        else:
            parts.extend(part for part in target if part not in parts)
        self.pattern_edit.setText("|".join(parts))

    def _sync_preset_chips(self) -> None:
        parts = self.pattern_edit.text().strip().split("|")
        for btn in self.preset_buttons:
            selected = all(part in parts for part in btn.property("regex").split("|"))
            if btn.property("selected") != selected:
                btn.setProperty("selected", selected)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

    def import_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "选择 Clash / Mihomo 订阅 YAML",
            "",
            "YAML 文件 (*.yaml *.yml);;所有文件 (*.*)",
        )
        self._add_files(paths)

    def _add_files(self, paths: list[str]) -> None:
        added = 0
        for path in paths:
            if path and path not in self.files:
                self.files.append(path)
                added += 1
        if added:
            self._rebuild_file_chips()
            self._show_toast(f"已添加 {added} 个本地 YAML 文件")

    def _remove_file(self, path: str) -> None:
        if self.running:
            return
        if path in self.files:
            self.files.remove(path)
            self._rebuild_file_chips()

    def clear_files(self) -> None:
        self.files.clear()
        self._rebuild_file_chips()

    def _rebuild_file_chips(self) -> None:
        self._update_url_count()
        self.clear_files_btn.setVisible(bool(self.files))
        while self.file_chips_layout.count():
            item = self.file_chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not self.files:
            self.file_chips_container.setVisible(False)
            self.file_hint_label.setText("支持直接将 .yaml / .yml 文件拖入窗口")
            return

        self.file_hint_label.setText(f"已导入 {len(self.files)} 个本地 YAML 文件：")
        for path in self.files:
            row = QWidget()
            row.setObjectName("FileChip")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 3, 4, 3)
            rl.setSpacing(6)
            lbl = QLabel(Path(path).name)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setToolTip(path)
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            rm = QPushButton("×")
            rm.setObjectName("GhostButton")
            rm.setFixedSize(22, 22)
            rm.setCursor(Qt.CursorShape.PointingHandCursor)
            rm.setToolTip("移除此文件")
            rm.clicked.connect(lambda _c=False, p=path: self._remove_file(p))
            rl.addWidget(lbl, 1)
            rl.addWidget(rm)
            self.file_chips_layout.addWidget(row)
        self.file_chips_container.setVisible(True)

    def auto_detect_core(self) -> None:
        if self.running:
            return
        detected = discover_core()
        if detected:
            self.core_edit.setText(detected)
            self._show_toast(f"已自动识别内核：{Path(detected).name}")
        else:
            self._show_toast("未找到 Clash / Mihomo 内核，请点击“浏览…”手动选择")

    def choose_core(self) -> None:
        if self.running:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Clash / Mihomo 内核",
            "",
            "Windows 程序 (*.exe);;所有文件 (*.*)" if os.name == "nt" else "可执行文件 (*);;所有文件 (*.*)",
        )
        if path:
            self.core_edit.setText(path)

    # ------------------------------------------------------------------ Drag & Drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self.running and event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in {".yaml", ".yml"}:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if self.running:
            return
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in {".yaml", ".yml"}
        ]
        if paths:
            self._add_files(paths)
            event.acceptProposedAction()

    # ------------------------------------------------------------------ Scan Lifecycle
    def _set_inputs_enabled(self, enabled: bool) -> None:
        for widget in self.config_widgets:
            widget.setEnabled(enabled)
        if enabled:
            self.proxy_edit.setEnabled(self.proxy_check.isChecked())

    def start_scan(self) -> None:
        if self.running:
            return
        urls = [line.strip() for line in self.urls_edit.toPlainText().splitlines() if line.strip()]
        files = list(self.files)
        core_path = self.core_edit.text().strip()
        pattern = self.pattern_edit.text()
        workers = self.workers_spin.value()
        timeout = float(self.timeout_spin.value())
        check_ip_quality = self.ip_quality_check.isChecked()

        try:
            if not urls and not files:
                raise ValueError("请填入至少一条订阅链接，或导入本地 YAML。")
            if not core_path or not Path(core_path).is_file():
                example = "Clash Verge 安装目录里的 verge-mihomo.exe" if os.name == "nt" else "mihomo 或 verge-mihomo"
                raise ValueError(f"请选择 Mihomo 内核（例如 {example}）。")
            if not 1 <= workers <= 10 or not 3 <= timeout <= 120:
                raise ValueError("并发应为 1–10，超时应为 3–120 秒。")
            filter_nodes([], pattern)
        except ValueError as error:
            QMessageBox.warning(self, "检查输入", str(error))
            return

        self.cancel_event.clear()
        self.results.clear()
        self.total = 0
        self.refresh_table()
        self.running = True

        self._set_inputs_enabled(False)
        self.start_btn.setVisible(False)
        self.cancel_btn.setVisible(True)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("正在检测… 点击停止")

        self.progress.setRange(0, 0)  # indeterminate while fetching subscriptions
        self.kpi_total.set_data("读取中…", "正在解析订阅")
        self._append_log("开始新一轮检测。订阅链接不会写入日志或报告。")

        proxy = self.proxy_edit.text().strip() if self.proxy_check.isChecked() else ""
        args = (urls, files, core_path, proxy, pattern, workers, timeout, check_ip_quality)
        threading.Thread(target=self._worker, args=args, daemon=True).start()

    def _worker(self, urls, files, core, proxy, pattern, workers, timeout, check_ip_quality) -> None:
        try:
            nodes = []
            errors = []
            sources = [("url", value) for value in urls] + [("file", value) for value in files]
            for index, (kind, value) in enumerate(sources, 1):
                if self.cancel_event.is_set():
                    return
                source = f"订阅{index}"
                try:
                    if kind == "url":
                        text = download_subscription(value, proxy, cancel=self.cancel_event)
                    else:
                        if Path(value).stat().st_size > 5 * 1024 * 1024:
                            raise SubscriptionError("文件超过 5 MiB。")
                        text = Path(value).read_text(encoding="utf-8-sig")
                    parsed = parse_subscription(text, source)
                    self.bridge.log.emit(f"{source}：读取到 {len(parsed)} 个节点。")
                    nodes.extend(parsed)
                except (SubscriptionError, OSError, UnicodeError) as error:
                    message = str(error) if isinstance(error, SubscriptionError) else "本地文件无法读取。"
                    errors.append(f"{source}：{message}")
                    self.bridge.log.emit(f"{source}：{message}")

            nodes = filter_nodes(nodes, pattern)
            if self.cancel_event.is_set():
                return
            if not nodes:
                if errors:
                    raise ValueError(f"没有可检测节点（{'；'.join(errors)}）。")
                raise ValueError("没有可检测节点。请检查订阅格式、下载代理和名称筛选。")

            self.bridge.total.emit(len(nodes))
            run_scan(
                nodes,
                core,
                self.cancel_event,
                lambda item: self.bridge.result.emit(item),
                workers,
                timeout,
                lambda msg: self.bridge.log.emit(msg),
                check_ip_quality=check_ip_quality,
            )
        except (CoreError, ValueError) as error:
            self.bridge.error.emit(str(error))
        except Exception:
            self.bridge.error.emit("检测异常退出；请检查内核、订阅格式和网络后重试。")
        finally:
            self.bridge.done.emit()

    def cancel_scan(self) -> None:
        self.cancel_event.set()
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText("正在取消…")
        self._append_log("正在取消并清理；若在下载订阅，请等待当前网络请求结束。")

    def _on_scan_total(self, total: int) -> None:
        self.total = total
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(0)
        self._append_log(f"筛选后 {total} 个节点；正在启动独立内核。")
        self._update_kpis()

    def _on_scan_result(self, result: Result) -> None:
        index = len(self.results)
        self.results.append(result)
        if self._matches_filter(result):
            sorting = self.table.isSortingEnabled()
            self.table.setSortingEnabled(False)
            self._append_table_row(index, result)
            self.table.setSortingEnabled(sorting)
        self.progress.setValue(len(self.results))
        self._update_kpis()
        self._update_empty_state()

    def _on_scan_error(self, message: str) -> None:
        self._append_log(message)
        if not self.closing:
            QMessageBox.critical(self, "检测未完成", message)

    def _on_scan_done(self) -> None:
        self.running = False
        if self.progress.maximum() == 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
        self._set_inputs_enabled(True)
        self.cancel_btn.setVisible(False)
        self.start_btn.setVisible(True)
        self._update_kpis()
        self._update_empty_state()
        self._append_log("已取消，临时内核已清理。" if self.cancel_event.is_set() else "本轮已结束，临时内核已清理。")
        if self.closing:
            self.close()

    # ------------------------------------------------------------------ Table & Filtering
    def _set_filter(self, filter_key: str) -> None:
        self.current_filter = filter_key
        if filter_key in self.seg_buttons:
            self.seg_buttons[filter_key].setChecked(True)
        for key, card in self.kpi_cards.items():
            card.set_active(key == filter_key)
        self.refresh_table()

    def _matches_filter(self, result: Result) -> bool:
        if self.current_filter == FILTER_CANDIDATE and result.status != "candidate":
            return False
        if self.current_filter == FILTER_CHN and result.status != "chn":
            return False
        if self.current_filter == FILTER_OTHER and result.status in {"candidate", "chn"}:
            return False

        query = self.search_edit.text().strip().lower()
        if query:
            quality = result.ip_quality
            haystack = (f"{result.source} {result.name} {result.label} {result.region} {result.exit_ipv4} "
                        f"{quality.ip} {quality.type_label} {quality.native_label} {quality.country} "
                        f"{quality.country_code} {quality.region} {quality.city} {quality.asn} {quality.organization}").lower()
            return query in haystack
        return True

    def _append_table_row(self, result_index: int, result: Result) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)

        mono_font = QFont("Cascadia Mono", 9)
        mono_font.setStyleHint(QFont.StyleHint.Monospace)

        name_item = QTableWidgetItem(result.name)
        name_item.setData(Qt.ItemDataRole.UserRole, result_index)
        name_item.setToolTip(f"{result.name}\n来源：{result.source}\n双击查看节点详情")
        name_font = QFont(self.table.font())
        name_font.setWeight(QFont.Weight.DemiBold)
        name_item.setFont(name_font)

        region_text = result.region or {"page_error": "页面受限", "error": "连接失败",
                                        "cancelled": "已取消"}.get(result.status, "未知地区")
        prefix = "✓ " if result.status == "candidate" else ("△ " if result.status == "chn" else "")
        region_item = QTableWidgetItem(prefix + region_text)
        region_item.setData(BadgeDelegate.STATUS_ROLE, result.status)
        region_item.setToolTip(f"{result.label}\n{result.detail}")

        quality = result.ip_quality
        quality_ipv4 = quality.ip if quality.ip and ":" not in quality.ip else ""
        display_ip = quality_ipv4 or result.exit_ipv4
        ip_item = QTableWidgetItem(display_ip or "—")
        ip_item.setFont(mono_font)
        ip_source = "IPPure" if quality_ipv4 else "ipify"
        ip_tip = f"{ip_source} 观察到的出口 IPv4：{display_ip}" if display_ip else "尚未获取出口 IPv4"
        if quality.ip and result.exit_ipv4 and quality.ip != result.exit_ipv4:
            ip_tip += "\nIPPure 与 ipify 出口不同，双击查看两个地址。"
        ip_item.setToolTip(ip_tip)

        type_item = QTableWidgetItem(quality.type_label if quality.ip else quality.score_label)
        type_item.setData(BadgeDelegate.TONE_ROLE, "success" if quality.is_residential else "neutral")
        native_item = QTableWidgetItem(quality.native_label if quality.ip else quality.score_label)
        native_item.setData(BadgeDelegate.TONE_ROLE, "neutral" if quality.is_broadcast is None else
                            ("warning" if quality.is_broadcast else "accent"))
        score_text = f"{quality.fraud_score:g} 分" if quality.fraud_score is not None else quality.score_label
        score_item = NumericTableItem(score_text)
        score_item.setData(NumericTableItem.SORT_ROLE, quality.fraud_score if quality.fraud_score is not None else 101)
        score_item.setData(RiskDelegate.VALUE_ROLE, quality.fraud_score)
        quality_tip = f"IPPure IP：{quality.ip or '未知'}\n风险分 0–100，越低越纯净。"
        if quality.detail:
            quality_tip += f"\n{quality.detail}"
        if quality.ip and result.exit_ipv4 and quality.ip != result.exit_ipv4:
            quality_tip += "\nIPPure 与 ipify 出口不同；类型和风险分仅对应 IPPure IP。"
        for item in (type_item, native_item, score_item):
            item.setToolTip(quality_tip)

        for column, item in enumerate((name_item, region_item, ip_item, type_item, native_item, score_item)):
            self.table.setItem(row, column, item)

    def refresh_table(self) -> None:
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for index, result in enumerate(self.results):
            if self._matches_filter(result):
                self._append_table_row(index, result)
        self.table.setSortingEnabled(sorting)
        self._update_empty_state()

    def _update_empty_state(self) -> None:
        has_rows = self.table.rowCount() > 0
        self.table_stack.setCurrentIndex(1 if has_rows else 0)
        if not has_rows:
            if self.results:
                self.empty_title.setText("当前筛选条件下无匹配结果")
                self.empty_sub.setText("尝试切换顶部分类标签或清空搜索关键词")
            else:
                self.empty_title.setText("尚无检测结果")
                self.empty_sub.setText("在左侧填入订阅链接或拖入本地 YAML 文件，点击「开始检测」开始逐节点扫描")

    def _update_kpis(self) -> None:
        counts = Counter(r.status for r in self.results)
        done = len(self.results)
        cand = counts["candidate"]
        chn = counts["chn"]
        other = done - cand - chn

        if self.running:
            state_txt = f"检测中 ({int(done * 100 / self.total)}%)" if self.total else "正在解析订阅…"
        elif self.cancel_event.is_set() and (done or self.total):
            state_txt = "已取消"
        elif done:
            state_txt = "检测已完成"
        else:
            state_txt = "等待检测"

        self.kpi_total.set_data(f"{done} / {self.total}", state_txt)
        cand_pct = f"占比 {cand * 100 / done:.0f}%" if done else "点击筛选"
        chn_pct = f"占比 {chn * 100 / done:.0f}%" if done else "点击筛选"
        other_pct = f"占比 {other * 100 / done:.0f}%" if done else "点击筛选"

        self.kpi_candidate.set_data(str(cand), cand_pct)
        self.kpi_chn.set_data(str(chn), chn_pct)
        self.kpi_other.set_data(str(other), other_pct)

        self.copy_cand_btn.setText("复制候选")
        self.copy_cand_btn.setToolTip(f"复制全部 {cand} 个非 CHN 候选节点")

        for key, card in self.kpi_cards.items():
            card.set_active(key == self.current_filter)

    # ------------------------------------------------------------------ Selection, Copy & Export
    def _selected_result(self) -> Result | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int) and 0 <= idx < len(self.results):
            return self.results[idx]
        return None

    def show_node_details(self) -> None:
        result = self._selected_result()
        if result is None:
            return
        if self._details_dialog is not None:
            self._details_dialog.close()
        dialog = NodeDetailsDialog(result, self.palette_theme, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.finished.connect(lambda _: setattr(self, "_details_dialog", None))
        self._details_dialog = dialog
        dialog.open()

    def _show_table_menu(self, pos) -> None:
        index = self.table.indexAt(pos)
        if index.isValid():
            self.table.selectRow(index.row())
        result = self._selected_result()
        if result is None:
            return
        menu = QMenu(self)
        act_details = QAction("查看节点详情", self)
        act_details.triggered.connect(self.show_node_details)
        act_name = QAction("复制节点名称", self)
        act_row = QAction("复制整行结果", self)
        primary_ip = result.ip_quality.ip if ":" not in result.ip_quality.ip else ""
        primary_ip = primary_ip or result.exit_ipv4
        act_ip = QAction("复制表格出口 IPv4", self)
        act_ip.setEnabled(bool(primary_ip))
        act_cand = QAction("复制全部非 CHN 候选", self)

        act_name.triggered.connect(lambda: self._copy_text(result.name, "已复制节点名称"))
        act_row.triggered.connect(self.copy_selected_row)
        act_ip.triggered.connect(lambda: self._copy_text(primary_ip, "已复制出口 IPv4"))
        act_cand.triggered.connect(self.copy_candidates)

        menu.addAction(act_details)
        menu.addSeparator()
        menu.addAction(act_name)
        menu.addAction(act_row)
        menu.addAction(act_ip)
        menu.addSeparator()
        menu.addAction(act_cand)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _copy_text(self, text: str, feedback: str) -> None:
        QApplication.clipboard().setText(text)
        self._show_toast(feedback)
        self._append_log(feedback + "。")

    def copy_selected_row(self) -> None:
        result = self._selected_result()
        if result is None:
            return
        quality = result.ip_quality
        line = (f"{result.source}\t{result.name}\t{result.label}\t{result.region}\t{result.exit_ipv4}\t"
                f"{quality.ip}\t{quality.type_label}\t{quality.native_label}\t"
                f"风险分 {quality.score_label}（越低越纯净）")
        self._copy_text(line, "已复制所选节点结果")

    def copy_candidates(self) -> None:
        candidates = [
            (f"{r.source}\t{r.name}\t{r.region}\t{r.exit_ipv4}\t{r.ip_quality.ip}\t"
             f"{r.ip_quality.type_label}\t{r.ip_quality.native_label}\t"
             f"风险分 {r.ip_quality.score_label}（越低越纯净）")
            for r in self.results
            if r.status == "candidate"
        ]
        if candidates:
            self._copy_text("\n".join(candidates), f"已复制 {len(candidates)} 个非 CHN 候选节点")
        else:
            QMessageBox.information(self, "没有候选节点", "当前结果中没有非 CHN 候选节点。")

    def export_results(self, kind: str) -> None:
        if not self.results:
            QMessageBox.information(self, "没有结果", "请先完成节点检测。")
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出全部已完成结果",
            f"gemini-results.{kind}",
            f"{kind.upper()} 文件 (*.{kind})",
        )
        if not path:
            return
        try:
            (export_csv if kind == "csv" else export_json)(path, list(self.results))
            msg = f"已导出 {len(self.results)} 条结果"
            self._show_toast(msg)
            self._append_log(f"{msg}至 {Path(path).name}。")
        except OSError:
            QMessageBox.critical(self, "导出失败", "无法写入文件，请检查位置、权限或文件是否被 Excel 占用。")

    # ------------------------------------------------------------------ Log & Toast
    def _toggle_log(self) -> None:
        self.log_expanded = not self.log_expanded
        self.log_view.setVisible(self.log_expanded)
        self.clear_log_btn.setVisible(self.log_expanded)
        self.log_toggle_btn.setText("▾ 运行日志" if self.log_expanded else "▸ 运行日志")

    def _clear_log(self) -> None:
        self.log_view.clear()
        self.log_preview_label.setText("日志已清空")

    def _append_log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {message}")
        self.log_preview_label.setText(f"[{stamp}] {message}")

    def _show_toast(self, message: str) -> None:
        self.toast_label.setText(f"✓ {message}")
        self.toast_label.setVisible(True)
        QTimer.singleShot(2600, lambda: self.toast_label.setVisible(False))

    # ------------------------------------------------------------------ Window Close
    def closeEvent(self, event) -> None:
        if self.running:
            self.closing = True
            self.cancel_scan()
            self.setWindowTitle("Gemini 节点地区检测 — 正在清理退出…")
            event.ignore()
        else:
            event.accept()


def main() -> None:
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("com.mcpaiqi.geminodechecker")
        except Exception:
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("GeminiNodeChecker")
    app.setWindowIcon(create_app_icon(128))
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    app.exec()
