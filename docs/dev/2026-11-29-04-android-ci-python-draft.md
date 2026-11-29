# GitHub 上国际版设备测试里的「Python 命令确认」用例要稳定通过（29-01、29-03 没做到的部分）

- 状态：待实现
- 日期：2026-11-29
- 上一份：[2026-11-29-03-android-packages-fixes](2026-11-29-03-android-packages-fixes.md)、[2026-11-29-01-android-python](2026-11-29-01-android-python.md)
- 涉及：安卓

## 现在的样子

29-01 新加的设备测试 `pythonDraftRunsOnlyAfterConfirmation`（「问 AI」生成的 Python 命令要用户确认后才运行，只运行一次）在本地模拟器 Waddle_API_35 上一直通过：29-03 验收时，两种发行版共跑了 6 次完整套，都通过。但在 GitHub 上已经连续两次失败，都只在**国际版 allow 组**：

- `2a25b287`（[Android 运行](https://github.com/wu-zhonghua/Waddle/actions/runs/46263932731)）：`Command editor did not receive focus`。
- `2277b349`（[Android 运行](https://github.com/wu-zhonghua/Waddle/actions/runs/46273461524)）：29-03 改了等编辑框的方式以后，报 `Editor ai-command did not become ready (focus=true)`。

国际版 deny 组、国内版两组都通过。国际版账号页那两条失败（找不到「AI 模型 · 配置 Key 和模型」）是老问题，由 [2026-11-24-01](2026-11-24-01-android-ci-green-international.md) 处理，不在这份里。

## 要做什么

让这条用例在 GitHub 的四组设备测试里都稳定通过，并且仍然检查它本来要检查的事：生成和编辑命令时不运行，用户确认后只运行一次，工作目录和 Shell 状态能延续。要先弄清楚为什么只在 CI 的国际版 allow 组失败，修真正的原因；不能靠跳过、放宽断言或者只在 CI 上关掉它来让检查变绿。如果原因在 App 本身（比如国际版在通知允许时，命令编辑框确实会丢焦点），就修 App。

## 不做

- 国际版账号页那两条老失败（归 2026-11-24-01）。
- Python、pip、pkg 的功能本身，已经在 29-01、29-02、29-03 验收过。

## 怎样算做好

- 推到 GitHub 后，Android checks 里四组设备测试中，`pythonDraftRunsOnlyAfterConfirmation` 和 `pythonTracebackDiagnosisRunsEditedFixAfterConfirmation` 都通过。除了 2026-11-24-01 负责的账号页两条，没有其他失败。
- 实现说明里写清楚：只在国际版 allow 组失败的原因是什么，改了什么。
- 在安卓模拟器 `Waddle_API_35` 上（不要用 `Youzai_API_35`），国际版、国内版的「问 AI」都照常：生成的命令可以编辑，按回车或点「运行命令」只运行一次。
- 两种发行版的构建、单测、lint、本地设备测试照常通过。

---

## 实现说明（实现者填写）

## 验收记录（验收者填写）
