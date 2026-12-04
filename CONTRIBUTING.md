# 参与贡献

感谢你愿意为 Step Code Credit Monitor 做出贡献。

本项目是非官方社区工具，仅用于用户本人账号。贡献内容不得包含多账号、批量领取、绕过限流、凭证收集或其他滥用能力。

## 开发环境

- Python 3.10+
- Windows 10/11（Windows 通知与后台安装助手）
- 已登录 Step Code 桌面端，或执行过 `step login`

## 本地验证

```powershell
python -m unittest discover -s tests -v
python -m py_compile .\stepcode-credit-monitor.py
```

修改 PowerShell 脚本后，请同时检查语法：

```powershell
powershell -NoProfile -Command "[scriptblock]::Create((Get-Content -Raw -LiteralPath '.\notify.ps1')) | Out-Null"
```

## 提交规范

- 保持改动聚焦，避免顺带重构。
- 新增功能应补充测试。
- 涉及网络、凭证或通知的改动应更新安全说明。
- 提交信息建议使用 `feat:`、`fix:`、`docs:`、`test:` 等前缀。

## 安全问题

请勿在公开 Issue 中提交 Token、登录态、真实用户路径或未脱敏日志。请按照 [SECURITY.md](SECURITY.md) 的私有报告方式处理。

## 行为准则

参与本项目即表示你同意遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
