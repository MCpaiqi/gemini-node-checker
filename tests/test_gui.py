import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from gemini_checker.gui import MainWindow
from gemini_checker.models import IPQuality, Result


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyle("Fusion")
    return instance


@pytest.fixture
def window(app):
    instance = MainWindow()
    instance.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    yield instance
    if getattr(instance, "_details_dialog", None):
        instance._details_dialog.close()
    instance.close()


def column(window, title):
    titles = [window.table.horizontalHeaderItem(i).text() for i in range(window.table.columnCount())]
    assert title in titles
    return titles.index(title)


def sample(name="TW-01", source="订阅1", score=0):
    return Result(source, name, "candidate", "TWN", "203.0.113.20", http_status=200,
                  detail="未验证对话。", ip_quality=IPQuality(
                      status="ok", ip="203.0.113.10", fraud_score=score,
                      is_residential=True, is_broadcast=False, asn=3462, organization="Example ISP"))


def test_compact_table_separates_attributes_and_preserves_ip_provenance(window):
    window.results = [sample()]
    window.refresh_table()
    assert window.table.item(0, column(window, "IP 类型")).text() == "住宅 IP"
    assert window.table.item(0, column(window, "IP 属性")).text() == "原生 IP"
    ip_item = window.table.item(0, column(window, "出口 IPv4"))
    assert ip_item.text() == "203.0.113.10"
    assert "IPPure" in ip_item.toolTip()
    assert window.table.item(0, column(window, "纯净度风险分")).text() == "0 分"


def test_sorting_same_name_nodes_keeps_copy_and_details_attached_to_selected_result(window, app):
    window.results = [sample("Same", "订阅1", 75), sample("Same", "订阅2", 9),
                      Result("订阅3", "Unknown", "error")]
    window.refresh_table()
    risk_column = column(window, "纯净度风险分")
    window.table.sortItems(risk_column, Qt.SortOrder.AscendingOrder)
    assert [window.table.item(row, risk_column).text() for row in range(3)] == ["9 分", "75 分", "未检测"]
    window.table.selectRow(0)
    assert window._selected_result().source == "订阅2"
    window.copy_selected_row()
    assert app.clipboard().text().startswith("订阅2\tSame\t")
    window.show_node_details()
    assert window._details_dialog.result is window.results[1]
    assert "203.0.113.20" in window._details_dialog.values["ipify 出口 IPv4"].text()
    assert "203.0.113.10" in window._details_dialog.values["IPPure IP"].text()


def test_multiple_country_presets_can_be_combined_and_removed(window):
    window._toggle_preset("TW|台湾")
    window._toggle_preset("US|美国")
    assert window.pattern_edit.text() == "TW|台湾|US|美国"
    selected = {button.text() for button in window.preset_buttons if button.property("selected")}
    assert selected == {"台湾", "美国"}
    window._toggle_preset("TW|台湾")
    assert window.pattern_edit.text() == "US|美国"


def test_ipify_fallback_is_identified_and_failed_quality_stays_failed(window):
    window.results = [Result("S1", "Failed API", "page_error", exit_ipv4="203.0.113.20",
                             ip_quality=IPQuality(status="error", detail="IPPure 查询超时。"))]
    window.refresh_table()
    assert "ipify" in window.table.item(0, column(window, "出口 IPv4")).toolTip()
    assert window.table.item(0, column(window, "纯净度风险分")).text() == "查询失败"
    assert window.table.item(0, column(window, "Gemini 地区")).text() == "页面受限"


def test_auto_detect_core_button_populates_core_path(window, monkeypatch, tmp_path):
    fake_core = tmp_path / "verge-mihomo.exe"
    fake_core.write_bytes(b"core")
    monkeypatch.setattr("gemini_checker.gui.discover_core", lambda: str(fake_core))
    window.core_edit.setText("")
    window.auto_detect_core()
    assert window.core_edit.text() == str(fake_core)
    assert "已就绪" in window.core_badge_btn.text()
