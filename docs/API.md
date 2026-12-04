# API 与架构说明

## 架构

`stepcode-credit-monitor.py` 是唯一 Python 入口，包含：

1. 登录态加载：读取桌面端或 CLI 的本机 Step Code 登录态。
2. Dashboard RPC 客户端：使用 Connect-protocol JSON 调用官方接口。
3. 活动监控：轮询 `GetCreditCampaigns`。
4. 自动领取：出现 `state=1` 时调用 `ClaimCreditCampaign`。
5. 到账验证：轮询 `ListMyCreditGrants`，按 `series_code` 匹配。
6. 通知：调用 `notify.ps1`，Toast 优先、NotifyIcon 回退。
7. Windows 后台运行：通过计划任务启动 `run-watch.ps1`。

## RPC 端点

所有 Dashboard RPC 使用：

```text
POST {base}/api/step.openapi.devcenter.Dashboard/{Action}
Content-Type: application/json
Connect-Protocol-Version: 1
```

主要 Action：

| Action | 作用 | 请求体 |
| --- | --- | --- |
| `GetCreditCampaigns` | 查询当前活动 | `{}` |
| `ListMyCreditGrants` | 查询额度 grant | `{}` |
| `ClaimCreditCampaign` | 领取当前合格活动 | `{}` |
| `QueryAccountBalance` | 查询账户余额 | `{}` |
| `GetStepPlanStatus` | 查询套餐状态 | `{}` |
| `ListStepPlanResetCards` | 查询重置卡 | `{}` |
| `GetCampaignPageTemplate` | 查询活动页模板 | `{"pageTemplateId":"cpt_xxx"}` |

Token 刷新使用：

```text
POST {base}/passport/proto.api.passport.v1.PassportService/RefreshToken
```

## 活动状态

| 值 | 含义 |
| --- | --- |
| 1 | 可领取 |
| 2 | 等待/未开抢 |
| 3 | 已领取 |
| 4 | 未验证/不符合资格 |

## Grant 状态

| 值 | 含义 |
| --- | --- |
| 1 | 待发放 |
| 2 | 生效中 |
| 3 | 已用完但未过期 |
| 4 | 已过期 |

## 兼容性说明

接口和字段来自桌面端 web host 的实际调用，可能随客户端版本变化。脚本提供 `--client` 和 `--client-version` 覆盖参数。若接口变更，请先运行 `doctor` 确认，再提交 issue。
