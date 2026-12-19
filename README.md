# Gemini 节点地区检测

在 Windows 或 macOS 本地运行。填入 Clash / Mihomo YAML 订阅后，逐个节点请求未登录的 Gemini 页面，显示 `CHN`、`TWN`、`USA` 等地区标记，以及出口 IPv4、IP 类型和纯净度风险分。支持多份订阅、名称筛选、并发检测、取消、复制候选节点和 CSV / JSON 导出。

**这是地区初筛工具。非 CHN 只表示当前页面的地区标记，不代表已验证 Google 账号能对话或生成内容。**

## 直接使用 Windows 程序

1. 双击 `GeminiNodeChecker.exe`，无需安装 Python，也不需要管理员权限。
2. 在“订阅链接”里粘贴链接，每行一条。请使用服务商提供的 **Clash / Clash Meta / Mihomo 格式**。也可以导入下载好的 `.yaml` / `.yml`。
3. 程序会自动识别本机已安装的 Clash / Mihomo 内核（支持 Clash Verge / Clash Verge Rev、Mihomo Party / Clash Party、Clash Nyanpasu、FlClash、Clash for Windows、Scoop / Chocolatey、`PATH`、程序同级及 `bin/` 目录、Windows 卸载注册表自定义安装路径，以及 `GEMINI_NODE_CHECKER_CORE` / `CLASH_CORE` / `MIHOMO_CORE` 环境变量），也可以随时点击“自动识别”或“浏览…”指定。未安装的电脑可从 [Mihomo 官方 Releases](https://github.com/MetaCubeX/mihomo/releases) 获取适合本机架构的内核，解压成 `mihomo.exe` 放在本程序旁边。发行包不附带内核。
4. 下载订阅需要代理时，展开“订阅下载代理”设置并勾选。支持 HTTP / HTTPS 代理，本机示例为 `http://127.0.0.1:7897`；没有运行这个代理时请取消勾选，或改成实际端口。
5. 名称筛选留空会测全部节点。只测台湾可填 `TW|台湾`，只测固定线路可填 `Fixed`。这是不区分大小写的正则表达式。下方国家快捷按钮支持多选，再次点击可移除；选择快捷按钮会替换自定义正则。
6. 点击“开始检测”。默认并发 3、单次页面请求超时 20 秒，默认开启“IP 类型与纯净度（IPPure IPv4）”；只需要地区时可取消勾选。可以筛选“非 CHN 候选”“仅 CHN”“未知 / 失败”，双击或按 Enter 查看节点详情，按 Ctrl+C 复制所选结果，或通过“导出 CSV / JSON”菜单导出全部已完成结果。

## 直接使用 macOS 程序

1. 下载 GitHub Release 中的 `GeminiNodeChecker-macos-arm64.zip`，解压后将 `GeminiNodeChecker.app` 拖到“应用程序”文件夹，再双击启动。该版本面向 Apple Silicon Mac。
2. 程序会自动尝试识别 PATH、`~/.local/bin`、Clash Verge 应用包和常见的 Mihomo 安装位置。如果没有找到，再从 [Mihomo 官方 Releases](https://github.com/MetaCubeX/mihomo/releases) 下载适合 macOS 和本机架构的 `mihomo`，在程序的“Mihomo 内核”一栏选择它。发行包不附带内核。
3. 首次打开时，macOS 可能提示无法验证开发者。请在“系统设置 → 隐私与安全性”中允许打开，或在 Finder 中右键应用并选择“打开”。发行包使用 PyInstaller 的 ad-hoc 签名，没有 Apple 公证。

建议先筛选少量节点验证，再检测完整订阅。每个节点会下载 Gemini 页面，节点很多时会消耗时间和订阅流量。避免短时间高并发反复请求，以免触发 Google 流量验证。

## 怎样看结果

| 结果 | 含义 |
| --- | --- |
| 非 CHN 候选（未验证对话） | 成功获取 Gemini 页面，观察到唯一的非 CHN 三字母地区标记。可以切到该节点后，用自己的账号手动验证。 |
| CHN | 页面内部地区标记为 CHN，单独列出供排查。 |
| 未知地区 | 没找到标记、标记冲突，或页面过大。不会把 HTTP 200 当作可用。 |
| 页面受限 / HTTP 异常 | HTTP 非 200，或跳转到账号、同意、流量验证等页面。 |
| 连接失败 | 节点连接、TLS、DNS 或请求超时。可检查节点是否可连接，并提高超时重测。 |

Google 的这个地区标记不是公开稳定 API。当前识别的是 HTML 中形如 `,2,1,200,"TWN"` 的结构，并容忍空格和 HTML 引号转义；Google 修改页面结构后可能全部显示未知，需要更新解析器。

主表的出口 IPv4 优先显示 IPPure 观察到的地址；IPPure 不可用时显示 ipify 结果，具体来源见单元格提示。节点详情会分别列出这两个地址，**不等于 Gemini 必然看见同一个地址**。上游代理可能按目的地分流、使用 IPv6、负载均衡或更换出口。账号所属地区、年龄、组织权限等也不在本工具验证范围内。每次检测都是当时的快照。

## IP 类型与纯净度

通过每个节点自己的代理请求 [IPPure 我的 IP 信息 API](https://ippure.com/MyIP-Info-API.html)，无需填写 API Key。接口识别本次请求的出口，类型和风险分均对应 **IPPure IP**。主表将“IP 类型”和“IP 属性”分列显示，用数字和比例条展示原始风险分；它与 ipify 的出口 IPv4 不同时，会在提示和节点详情中说明。

IPPure 检测固定使用 **IPv4 目标连接**：先通过该节点向 Google Public DNS 查询接口域名的 A 记录，再通过同一节点连接此 IPv4，保留原域名的 Host、TLS SNI 和证书校验。这样可避免上游代理优先使用 IPv6 导致类型、风险分大量缺失；仅在本地内核禁用 IPv6 并不能约束上游代理的域名解析。解析失败会单独报错，不会改用本机直连或悄悄退回 IPv6，也不会修改系统 IPv6 设置。

| 新增结果 | 含义 |
| --- | --- |
| 住宅 IP / 机房 IP | 接口 `isResidential` 的分类。缺失或异常时显示“未知类型”。 |
| 原生 IP / 广播 IP | 接口 `isBroadcast` 的分类；`true` 为广播，`false` 为原生，缺失时显示“属性未知”。 |
| 纯净度风险分 | 原始 `fraudScore`，范围 **0–100，越低越纯净**。0 分是有效分数；未知、未检测和查询失败均不会按 0 分处理。点击表头可按数值排序。 |

主表仅保留节点名称、Gemini 地区、出口 IPv4、IP 类型、IP 属性和风险分六列。双击、按 Enter 或右键“查看节点详情”，可按分组查看 HTTP 状态、耗时、两个出口 IP、国家、城市、ASN 和机构，也可复制完整详情。搜索支持 IP、住宅 / 机房、原生 / 广播、国家和机构。CSV / JSON 仍保留全部字段；JSON 的 IP 信息位于每条结果的 `ip_quality` 对象中。

IPPure 的 DNS 解析和 API 请求合计最长 8 秒（不超过设置的单次超时），不自动重试。限流、超时或格式异常会单独说明，不会覆盖 Gemini 地区结果；Gemini 请求失败时也会继续尝试 IP 查询。[IPPure 说明](https://ippure.com/faq.html)指出 IPv6 不计算风险分；若接口仍返回 IPv6，会明确显示“IPv6 无评分”。该接口仍处于测试阶段，字段可能变化。IP 类型和风险分是第三方参考信息，不保证某个平台的账号可用性。

## 隔离和隐私

- 每次启动一个自己的临时 Mihomo 进程，每个节点有固定独立的 HTTP 监听；监听仅绑定 `127.0.0.1`，并使用随机认证密码。
- 只提取订阅里的 `proxies`，不执行订阅的规则、脚本、控制器设置或远程 provider。不会修改现有 Clash / OpenClash 配置、系统代理、路由器设置或当前选中的节点。
- 请求不读取系统代理环境变量，不会在节点失败后自动退回电脑当前的 HTTP 代理。操作系统级 TUN / VPN 仍可能接管底层连接；需要严格比较出口时，请确保这些工具的路由符合预期。
- 订阅链接不保存到设置、日志或导出报告。节点凭据只在内存和临时内核配置中使用；正常结束、取消或关闭窗口时会停止自己的内核并删除临时配置。请正常关闭；强制结束进程或断电不保证清理。
- 程序会直接向订阅服务商下载订阅，通过各节点向 Google、ipify 和 IPPure（启用时）发检测请求；IPPure 启用时还会通过各节点向 Google Public DNS 查询固定接口域名的 IPv4 地址。没有自建上传服务器。CSV / JSON 含节点名称、地区、出口 IP 和 IP 类型 / 风险信息，分享前请自行检查这些信息。

## 支持范围

- 支持根级含 `proxies:` 列表的完整 Clash 配置和 provider YAML。
- 同名节点会保留，来自多份订阅时显示为“订阅1”“订阅2”。
- 不支持 Base64 / 单条 `ss://` 等 URI 列表，不会把订阅传给在线转换网站。
- 不自动展开只有 `proxy-providers:` 的配置。请填实际服务商订阅链接或导入 provider 缓存文件。
- 暂不支持含 `dialer-proxy` 的链式节点。其他协议是否支持取决于选用的 Mihomo 版本；推荐新版内核。若内核无法加载某个节点配置，本轮会提示启动失败。
- 单份文件最大 5 MiB、最多 2000 个节点；Gemini 页面最大 8 MiB。

## 从源码运行

需要 Python 3.10+、PyQt6 及 Mihomo：

```powershell
python -m pip install -r requirements.txt
python -m gemini_checker --gui
```

也可以双击 `start.cmd`。若依赖未安装或启动失败，请在终端使用上述命令查看信息。

命令行示例（用本地 YAML 避免把私人订阅令牌写入命令历史）：

```powershell
python -m gemini_checker --subscription-file .\subscription.yaml --filter "TW|台湾" --workers 3 --timeout 20 --output .\results.csv
```

可以重复传入 `--subscription-file` 或 `--url`；订阅下载代理用 `--download-proxy http://127.0.0.1:7897`；内核路径用 `--core "D:\Clash Verge\verge-mihomo.exe"`。按 Ctrl+C 会取消检测并清理内核，已完成结果仍会导出。

命令行同样默认检测 IP 类型与纯净度，添加 `--skip-ip-quality` 可跳过 IPPure 查询。

## 开发验证和打包

```powershell
python -m pip install pytest pyinstaller
python -m pytest -q
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

脚本会在 `release/` 下生成 `GeminiNodeChecker.exe`、`GeminiNodeChecker-windows-x64.zip` 及 `SHA256SUMS.txt`。

在 macOS 上可以使用仓库里的脚本构建应用包。脚本会优先使用已安装 PyInstaller 的 `python3.12` 或 `python3`，也可以通过 `PYTHON` 指定解释器：

```bash
python3 -m pip install -r requirements.txt pyinstaller pytest
python3 -m pytest -q
./scripts/build_macos.sh
```

脚本会在 `release/` 下生成 `GeminiNodeChecker-macos-arm64.zip` 及对应的 SHA-256 文件。构建机是 Intel Mac 时，文件名会自动使用 `x86_64`。

测试包括真实 Mihomo 与两个受控本地上游的端到端路由隔离（含 IPPure 查询）、取消与资源清理、同名节点、保守地区分类、IPPure 零分 / 缺失字段 / 无效数据 / IPv6、接口失败独立处理、令牌错误信息脱敏、CSV 公式处理。找不到 Mihomo 时，两项内核集成测试会跳过，其他测试仍运行。

Mihomo 监听器的固定 `proxy` 字段参见 [官方文档](https://wiki.metacubex.one/config/inbound/listeners/)。
