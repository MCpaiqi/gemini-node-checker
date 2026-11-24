import csv
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path

from .models import Result

NOTE = "仅基于未登录 Gemini 页面内部地区标记初筛；非 CHN 不保证账号可对话。出口 IPv4 查询与 Gemini 实际所见地址可能不同。"


def _safe_cell(value):
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def export_csv(path: str | Path, results: list[Result]):
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["来源", "节点名称", "检测结果", "Gemini地区", "出口IPv4", "HTTP状态", "耗时毫秒", "说明", "检测时间", "已验证对话"])
        for item in results:
            writer.writerow([_safe_cell(value) for value in (
                item.source, item.name, item.label, item.region, item.exit_ipv4,
                item.http_status or "", item.elapsed_ms, item.detail, item.checked_at, "否")])


def export_json(path: str | Path, results: list[Result]):
    data = {"generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "method": "unsigned_gemini_html_region_hint", "note": NOTE,
            "results": [asdict(result) for result in results]}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
