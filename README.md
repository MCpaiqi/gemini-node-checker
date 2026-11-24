# Gemini 节点地区检测

在 Windows 本地运行。填入 Clash / Mihomo YAML 订阅后，逐个节点请求未登录的 Gemini 页面，显示 `CHN`、`TWN`、`USA` 等地区标记，以及单独查询的出口 IPv4。支持多份订阅、名称筛选、并发检测、取消、复制候选节点和 CSV / JSON 导出。

**这是地区初筛工具。非 CHN 只表示当前页面的地区标记，不代表已验证 Google 账号能对话或生成内容。**

## 直接使用 Windows 程序

1. 双击 `GeminiNodeChecker.exe`，无需安装 Python，也不需要管理员权限。
2. 在“订阅链接”里粘贴链接，每行一条。请使用服务商提供的 **Clash / Clash Meta / Mihomo 格式**。也可以导入下载好的 `.yaml` / `.yml`。
3. 程序会自动寻找 Mihomo。已安装 Clash Verge 的电脑可以选择其安装目录里的 `verge-mihomo.exe`。未安装的电脑可从 [Mihomo 官方 Releases](https://github.com/MetaCubeX/mihomo/releases) 获取适合本机架构的内核，解压成 `mihomo.exe` 放在本程序旁边，或点“选择”指定。发行包不附带内核。
4. 下载订阅需要代理时，勾选“订阅下载代理”。支持 HTTP / HTTPS 代理，本机示例为 `http://127.0.0.1:7897`；没有运行这个代理时请取消勾选，或改成实际端口。
5. 名称筛选留空会测全部节点。只测台湾可填 `TW|台湾`，只测固定线路可填 `Fixed`。这是不区分大小写的正则表达式。
6. 点击“开始检测”。默认并发 3、单次页面请求超时 20 秒。可以筛选“非 CHN 候选”“仅 CHN”“未知 / 失败”，双击一行复制，或导出全部已完成结果。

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

出口 IPv4 来自 `api.ipify.org`，**不等于 Gemini 必然看见同一个地址**。上游代理可能按目的地分流、使用 IPv6、负载均衡或更换出口。账号所属地区、年龄、组织权限等也不在本工具验证范围内。每次检测都是当时的快照。

## 隔离和隐私

- 每次启动一个自己的临时 Mihomo 进程，每个节点有固定独立的 HTTP 监听；监听仅绑定 `127.0.0.1`，并使用随机认证密码。
- 只提取订阅里的 `proxies`，不执行订阅的规则、脚本、控制器设置或远程 provider。不会修改现有 Clash / OpenClash 配置、系统代理、路由器设置或当前选中的节点。
- 请求不读取系统代理环境变量，不会在节点失败后自动退回电脑当前的 HTTP 代理。操作系统级 TUN / VPN 仍可能接管底层连接；需要严格比较出口时，请确保这些工具的路由符合预期。
- 订阅链接不保存到设置、日志或导出报告。节点凭据只在内存和临时内核配置中使用；正常结束、取消或关闭窗口时会停止自己的内核并删除临时配置。请正常关闭；强制结束进程或断电不保证清理。
- 程序会直接向订阅服务商下载订阅，向 Google 和 ipify 发检测请求；没有自建上传服务器。CSV / JSON 含节点名称、地区和出口 IP，分享前请自行检查这些信息。

## 支持范围

- 支持根级含 `proxies:` 列表的完整 Clash 配置和 provider YAML。
- 同名节点会保留，来自多份订阅时显示为“订阅1”“订阅2”。
- 不支持 Base64 / 单条 `ss://` 等 URI 列表，不会把订阅传给在线转换网站。
- 不自动展开只有 `proxy-providers:` 的配置。请填实际服务商订阅链接或导入 provider 缓存文件。
- 暂不支持含 `dialer-proxy` 的链式节点。其他协议是否支持取决于选用的 Mihomo 版本；推荐新版内核。若内核无法加载某个节点配置，本轮会提示启动失败。
- 单份文件最大 5 MiB、最多 2000 个节点；Gemini 页面最大 8 MiB。

## 从源码运行

需要 Python 3.10+（带 Tkinter）及 Mihomo：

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

## 开发验证和打包

```powershell
python -m pip install pytest pyinstaller
python -m pytest -q
python -m PyInstaller --noconfirm --onefile --windowed --name GeminiNodeChecker --distpath release --workpath build/pyinstaller --specpath build run_gui.pyw
```

测试包括真实 Mihomo 与两个受控本地上游的端到端路由隔离、取消与资源清理、同名节点、保守地区分类、令牌错误信息脱敏、CSV 公式处理。找不到 Mihomo 时，两项内核集成测试会跳过，其他测试仍运行。

Mihomo 监听器的固定 `proxy` 字段参见 [官方文档](https://wiki.metacubex.one/config/inbound/listeners/)。
