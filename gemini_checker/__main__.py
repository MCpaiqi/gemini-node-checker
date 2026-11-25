import argparse
from pathlib import Path
import sys
import threading

from .core import CoreError, discover_core
from .report import export_csv, export_json
from .scanner import run_scan
from .subscription import SubscriptionError, download_subscription, filter_nodes, parse_subscription


def main():
    parser = argparse.ArgumentParser(description="独立检测 Clash/Mihomo 节点的 Gemini 页面地区；非 CHN 不保证账号可对话。")
    parser.add_argument("--gui", action="store_true", help="打开图形窗口")
    parser.add_argument("--url", action="append", default=[], help="Clash/Mihomo YAML 订阅，可重复；注意命令行历史可能记录令牌")
    parser.add_argument("--subscription-file", action="append", default=[], help="本地订阅 YAML，可重复")
    parser.add_argument("--core", default=discover_core(), help="Mihomo 可执行文件路径")
    parser.add_argument("--download-proxy", default="", help="仅用于下载订阅的代理，例如 http://127.0.0.1:7897")
    parser.add_argument("--filter", default="", help="按名称正则筛选，例如 TW|台湾")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--skip-ip-quality", action="store_true", help="跳过默认启用的 IPPure IP 类型与纯净度查询")
    parser.add_argument("--output", default="gemini-results.json", help="导出 .json 或 .csv")
    args = parser.parse_args()
    if args.gui or (not args.url and not args.subscription_file):
        from .gui import main as gui_main
        gui_main()
        return 0
    cancel, results = threading.Event(), []
    error_message = []

    def work():
        try:
            nodes = []
            for index, (kind, value) in enumerate([("url", u) for u in args.url] + [("file", p) for p in args.subscription_file], 1):
                if cancel.is_set():
                    return
                if kind == "url":
                    text = download_subscription(value, args.download_proxy, cancel=cancel)
                else:
                    if Path(value).stat().st_size > 5 * 1024 * 1024:
                        raise ValueError("订阅文件超过 5 MiB。")
                    text = Path(value).read_text(encoding="utf-8-sig")
                nodes.extend(parse_subscription(text, f"订阅{index}"))
            nodes = filter_nodes(nodes, args.filter)
            if not nodes:
                raise ValueError("没有符合条件的节点。")
            print(f"准备检测 {len(nodes)} 个节点。", flush=True)

            def on_result(result):
                results.append(result)
                quality = result.ip_quality
                print(f"[{len(results)}/{len(nodes)}] {result.name} | {result.label} | {result.region or '-'} | "
                      f"ipify {result.exit_ipv4 or '-'} | IPPure {quality.ip or '-'} | "
                      f"{quality.type_label} / {quality.native_label} | 风险分 {quality.score_label}（越低越纯净）", flush=True)

            run_scan(nodes, args.core, cancel, on_result, args.workers, args.timeout, print,
                     check_ip_quality=not args.skip_ip_quality)
        except (ValueError, SubscriptionError, CoreError) as error:
            error_message.append(str(error))
        except (OSError, UnicodeError):
            error_message.append("无法读取文件或启动内核，请检查路径与权限。")
        except Exception:
            error_message.append("检测异常退出，请检查配置与网络。")

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(0.2)
    except KeyboardInterrupt:
        cancel.set()
        print("正在取消并清理…", flush=True)
        while worker.is_alive():
            try:
                worker.join(0.2)
            except KeyboardInterrupt:
                cancel.set()
    if error_message:
        print(error_message[0], file=sys.stderr)
    if results:
        try:
            (export_csv if Path(args.output).suffix.lower() == ".csv" else export_json)(args.output, results)
            print(f"已导出 {len(results)} 条结果。")
        except OSError:
            print("报告写入失败，请检查输出路径。", file=sys.stderr)
            return 1
    return 130 if cancel.is_set() else (1 if error_message else 0)


if __name__ == "__main__":
    raise SystemExit(main())
