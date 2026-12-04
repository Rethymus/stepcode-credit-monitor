# 安全说明

## 数据访问范围

Step Code Credit Monitor 只读取当前用户本机的 Step Code 登录态：

- Windows 默认：`%USERPROFILE%\.stepcode\step-login.json`
- CLI 回退：`%USERPROFILE%\.stepcode\auth.json`
- device id：`%USERPROFILE%\.stepcode\device-id`

可通过以下环境变量覆盖：

- `STEPCODE_STORAGE_ROOT_DIR`
- `STEPCODE_LOGIN_STATE_PATH`
- `STEPCODE_AUTH_PATH`
- `STEP_DEVCENTER_BASE`
- `X_STEP_CLIENT`
- `X_STEP_CLIENT_VERSION`

## 网络行为

脚本只向 StepFun 官方平台发送请求：

- `https://platform.stepfun.com`
- `https://platform.stepfun.ai`

除非用户显式设置 `STEP_DEVCENTER_BASE`，否则不会向第三方地址发送登录态。

## 凭证处理

- Token 不会打印到控制台或日志。
- Token 不会写入发布包。
- Token 刷新只更新进程内存，不修改本机登录态文件。
- 请勿分享 `.stepcode` 目录、`auth.json`、`step-login.json`、`device-id` 或包含敏感信息的日志。

## 内置保护

- 仅支持当前用户本人账号，不提供多账号管理。
- 不支持绕过实名、资格、限流或活动规则。
- 轮询间隔最低 5 秒，领取冷却最低 5 秒。
- 领取被限流时按服务端 `retry_after` 退避。
- 领取后必须通过 `ListMyCreditGrants` 验证，避免重复领取。

## 漏洞报告

如果发现安全问题，请勿公开包含 Token 的日志。请通过项目维护者指定的私有渠道报告，并附上：

- 版本号；
- 操作系统；
- 脱敏后的复现步骤；
- 不含凭证的报错信息。
