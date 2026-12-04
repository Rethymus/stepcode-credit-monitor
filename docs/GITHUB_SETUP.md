# 发布到 GitHub

以下步骤会把本地目录变成一个可分享的开源仓库。命令均在仓库根目录执行。

## 1. 创建 GitHub 仓库

在 GitHub 上新建一个公开仓库，例如：

```text
stepcode-credit-monitor
```

不要自动生成 README、LICENSE 或 .gitignore，本地已经包含这些文件。创建后，请把 `.github/ISSUE_TEMPLATE/config.yml` 中的 `your-name` 替换为你的 GitHub 用户名。

## 2. 检查本地状态

```powershell
git status --short
git log --oneline -5
```

如果还没有提交，先配置本仓库身份并创建首个提交：

```powershell
git config user.name "你的名字"
git config user.email "你的邮箱"
git add .
git commit -m "feat: initial public release"
```

## 3. 关联远程仓库

把 `<你的用户名>` 和 `<仓库名>` 替换为实际值：

```powershell
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git branch -M main
git push -u origin main
```

## 4. 开启 GitHub Actions

推送后，`.github/workflows/tests.yml` 会自动运行测试。Release 工作流会在推送 `v*` 标签时构建 ZIP。

## 5. 发布第一个版本

确认测试通过后：

```powershell
git tag v1.0.0
git push origin v1.0.0
```

GitHub Actions 会构建 `stepcode-credit-monitor-v1.0.0.zip` 并附加到 Release。

## 6. 推广建议

- 在 README 中保留“非官方”和“仅本人账号”声明。
- 分享 Release ZIP，不要分享任何登录态、日志或个人路径。
- 鼓励用户先运行 `doctor` 和 `doctor --test-notify`。
- 对接口兼容性问题，引导用户提交脱敏后的 `doctor` 输出。
