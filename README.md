# Step Code Credit Monitor（非官方）

一个用于监控 Step Code 桌面端“额度活动”并在活动开放时自动领取的工具。领取后会通过 `ListMyCreditGrants` 验证额度是否到账，并在 Windows 上显示提醒。

> 本项目仅供学习参考使用，与 StepFun / Step Code 官方无关联，也未获得官方背书。请仅将本工具用于你自己的账号，并遵守平台活动规则。

## 主要功能

- 监控额度活动，出现可领取状态时自动领取
- 领取后验证额度是否真正到账
- 领取成功后显示 Windows Toast 通知，失败时回退托盘气球
- 支持只读查询、演练模式和仅监控模式
- 支持 Windows 登录后隐藏后台运行
- 只读取本机 Step Code 登录态，不向第三方发送凭证
- 纯 Python 标准库实现，无需安装第三方 Python 包

## 环境要求

- Windows 10 / 11
- Python 3.10 或更高版本
- 已登录 Step Code 桌面端，或已执行 `step login`

## 使用方法

### 1. 获取项目

可以通过 GitHub 下载 ZIP 并解压，也可以克隆仓库：

```powershell
git clone https://github.com/Rethymus/stepcode-credit-monitor.git
cd stepcode-credit-monitor
```

### 2. 打开 PowerShell

在项目目录中打开 PowerShell。

### 3. 运行自检

```powershell
python .\stepcode-credit-monitor.py doctor
```

自检只会查询登录态、活动和额度，不会领取。

需要测试通知时：

```powershell
python .\stepcode-credit-monitor.py doctor --test-notify
```

### 4. 启动监控

```powershell
python .\stepcode-credit-monitor.py watch --interval 30
```

出现可领取活动时会自动领取，到账后显示提醒。按 `Ctrl-C` 停止。

如果只想查看当前状态：

```powershell
python .\stepcode-credit-monitor.py status
```

### 5. 隐藏后台运行

在项目目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-watch.ps1
```

安装器会运行自检、创建当前用户的登录启动任务，并使用 `pythonw.exe` 隐藏运行。

自定义轮询间隔：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-watch.ps1 -Interval 60
```

日志位置：

```text
%LOCALAPPDATA%\StepCodeCreditMonitor\watch.log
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

| 命令 | 作用 |
| --- | --- |
| `python .\stepcode-credit-monitor.py doctor` | 只读自检 |
| `python .\stepcode-credit-monitor.py status` | 查看活动和额度 |
| `python .\stepcode-credit-monitor.py claim` | 单次领取 |
| `python .\stepcode-credit-monitor.py watch --interval 30` | 持续监控并自动领取 |
| `python .\stepcode-credit-monitor.py watch --interval 30 --no-claim` | 只监控，不领取 |
| `python .\stepcode-credit-monitor.py watch --interval 30 --dry-run` | 演练模式，不领取 |
| `python .\stepcode-credit-monitor.py watch --once --no-claim` | 单次检查 |
| `python .\stepcode-credit-monitor.py watch --no-notify` | 关闭领取通知 |

更多参数可通过以下命令查看：

```powershell
python .\stepcode-credit-monitor.py --help
```

## 注意事项

- 如果没有收到通知，请检查 **Windows 设置 → 系统 → 通知**，允许 `PowerShell` 发送通知，并关闭“专注助手 / 请勿打扰”。
- 如果提示找不到登录态，请先登录 Step Code 桌面端，或执行 `step login`。
- 如果 access token 过期，脚本会尝试自动刷新；刷新失败时请重新登录。
- 领取被限流时，脚本会按服务端提示自动退避，请不要手动缩短轮询间隔。
- 不要分享 `auth.json`、`step-login.json`、`device-id` 或包含敏感信息的日志。

## 免责声明

本项目仅供学习参考使用，按“现状”提供，不保证可用性、准确性或持续兼容性。使用本工具产生的一切后果由使用者自行承担。

使用者应确保：

- 仅将本工具用于本人账号；
- 遵守当地法律法规和平台活动规则；
- 不利用本工具进行多账号、批量领取、绕过限流、作弊或其他滥用行为；
- 在活动规则不允许自动化时停止使用自动领取功能。

如本项目中涉及任何侵权内容，请联系开发者，我们会及时处理。

## 联系开发者

如有问题、建议或侵权反馈，欢迎通过 GitHub Issues 联系开发者。

## 许可证

本项目采用 MIT License，详见 [LICENSE](LICENSE)。
