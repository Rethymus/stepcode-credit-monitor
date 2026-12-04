# Step Code Credit Monitor（非官方）

一个面向 **Step Code 桌面端用户本人账号** 的额度活动监控与自动领取工具。

> 本项目是社区工具，与 StepFun / Step Code 官方无关联，也未获得官方背书。使用前请确认当地活动规则允许自动化监控；仅可用于你自己的账号。禁止多账号、批量领取、绕过限流或分享登录凭证。

## 功能

- 监控 Step Code 桌面端“额度活动”
- 活动开放时自动领取
- 使用 `ListMyCreditGrants` 验证额度是否真正到账
- 领取成功后显示 Windows Toast 通知，失败回退托盘气球
- 支持只读查询、演练模式、仅监控模式
- 支持 Windows 登录后隐藏后台运行
- 只读取本机 Step Code 登录态，不向第三方发送凭证
- 纯 Python 标准库，无需安装第三方 Python 包

## 环境要求

- Windows 10 / 11
- Python 3.10 或更高版本
- 已登录 Step Code 桌面端，或已执行 `step login`

## 快速开始

### 1. 解压

将 ZIP 解压到任意目录，例如：

```text
C:\Tools\StepCodeCreditMonitor
```

### 2. 打开 PowerShell

在解压目录的空白处按住 `Shift` 右键，选择“在此处打开 PowerShell”。

### 3. 自检

```powershell
python .\stepcode-credit-monitor.py doctor
```

自检会只读查询活动和额度，不会领取。

如果通知没有把握，可以同时测试提醒：

```powershell
python .\stepcode-credit-monitor.py doctor --test-notify
```

应弹出一条标题为 **Step Code Credit Monitor 测试** 的通知。

### 4. 单次检查

```powershell
python .\stepcode-credit-monitor.py watch --once --no-claim
```

### 5. 启动监控

```powershell
python .\stepcode-credit-monitor.py watch --interval 30
```

出现可领取活动时会自动领取，到账后弹出提醒。按 `Ctrl-C` 停止。

## 隐藏后台运行

在解压目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-watch.ps1
```

安装器会：

1. 运行只读自检；
2. 创建当前用户的登录启动任务；
3. 使用 `pythonw.exe` 隐藏运行；
4. 日志写入：

```text
%LOCALAPPDATA%\StepCodeCreditMonitor\watch.log
```

自定义轮询间隔：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-watch.ps1 -Interval 60
```

卸载：

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall-watch.ps1
```

同时删除日志：

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall-watch.ps1 -RemoveLogs
```

## 常用命令

### 查看活动和额度

```powershell
python .\stepcode-credit-monitor.py status
```

### 单次领取

```powershell
python .\stepcode-credit-monitor.py claim
```

没有可领取活动时不会调用领取接口。

### 持续监控并自动领取

```powershell
python .\stepcode-credit-monitor.py watch --interval 30
```

### 只监控，不领取

```powershell
python .\stepcode-credit-monitor.py watch --interval 30 --no-claim
```

### 演练模式

```powershell
python .\stepcode-credit-monitor.py watch --interval 30 --dry-run
```

### 限定活动系列

```powershell
python .\stepcode-credit-monitor.py watch --series 2026-1213
```

### 限制运行时间

```powershell
python .\stepcode-credit-monitor.py watch --max-seconds 3600
python .\stepcode-credit-monitor.py watch --max-polls 120
```

### 关闭通知

```powershell
python .\stepcode-credit-monitor.py watch --no-notify
```

## 参数说明

| 参数 | 说明 |
| --- | --- |
| `doctor` | 只读自检登录态、活动、额度和通知脚本 |
| `--test-notify` | 配合 `doctor` 发送测试通知 |
| `--interval` | 监控间隔，默认 30 秒，最低 5 秒 |
| `--once` | 只执行一轮监控 |
| `--max-polls` | 最多轮询次数，0 表示不限 |
| `--max-seconds` | 最长运行秒数，0 表示不限 |
| `--no-claim` | 只监控，不领取 |
| `--dry-run` | 演练模式，不领取 |
| `--series` | 只处理指定活动系列 |
| `--claim-cooldown` | 同一活动领取尝试最小间隔，默认 30 秒，最低 5 秒 |
| `--verify-timeout` | 领取后等待额度到账时间，默认 120 秒 |
| `--verify-interval` | 领取后查询到账间隔，默认 5 秒 |
| `--notify` / `--no-notify` | 是否显示领取成功通知，默认开启 |
| `--quiet` | 减少常规输出 |
| `--json` | 输出原始 RPC 响应 |
| `--client` | 覆盖 `x-step-client` |
| `--client-version` | 覆盖 `x-step-client-version` |
| `--version` | 显示版本 |

## 通知问题

如果测试通知没有出现：

1. 打开 **Windows 设置 → 系统 → 通知**；
2. 确保“通知”已开启；
3. 允许 `PowerShell` 发送通知；
4. 关闭“专注助手 / 请勿打扰”；
5. 重新运行：

```powershell
python .\stepcode-credit-monitor.py doctor --test-notify
```

Toast 通知的应用名可能显示为 `PowerShell`。

## 常见问题

### 提示找不到登录态

请先登录 Step Code 桌面端，或执行：

```powershell
step login
```

然后重新运行 `doctor`。

### access token 已过期

脚本会尝试自动刷新。如果刷新失败，请重新登录桌面端或执行 `step login`。

### 活动显示已领取，但没有提醒

只有 `ListMyCreditGrants` 验证到账后才会发送提醒。可先运行：

```powershell
python .\stepcode-credit-monitor.py status
```

### 领取被限流

脚本会按服务端 `retry_after` 退避，请不要手动缩短轮询间隔。

### 其他系统能用吗

Python 脚本可在 macOS / Linux 运行查询和监控，但 Windows Toast 通知仅在 Windows 可用。后台安装助手面向 Windows。

## 安全与规则

- 仅用于你本人账号。
- 不要分享 `~/.stepcode` 中的任何文件。
- 不要将 `auth.json`、`step-login.json`、`device-id` 或日志打包发给别人。
- 本工具不会主动收集凭证，也不会把凭证发送到第三方服务器。
- 请遵守 Step Code 活动规则；如活动禁止自动化，请勿使用自动领取功能。

详见 [SECURITY.md](SECURITY.md) 和 [NOTICE.md](NOTICE.md)。

## 分享与推广

分享时只需发布 ZIP 或源码仓库，**不要包含任何个人登录态、日志、基线文件或收益总结**。

推荐分享文案：

> Step Code Credit Monitor 是一个非官方的额度活动监控工具，可在自己的 Windows 电脑上后台监控活动、自动领取并在到账后提醒。仅读取本机登录态，请仅用于本人账号并遵守活动规则。

## 开发验证

```powershell
python -m unittest discover -s tests -v
python -m py_compile .\stepcode-credit-monitor.py
python .\scripts\build_release.py --version 1.0.0 --output-dir dist
```

## 参与贡献

- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- 安全说明：[SECURITY.md](SECURITY.md)
- API 与架构：[docs/API.md](docs/API.md)
- GitHub 发布步骤：[docs/GITHUB_SETUP.md](docs/GITHUB_SETUP.md)

## 许可证

默认采用 MIT License，见 [LICENSE](LICENSE)。发布前可按需替换。
