# CodexMaintainsModel · 模型自动恢复

每轮结束时核对 Codex 所选模型、本轮记录、用量记录和末行型号署名。发现偏差时，尝试在同一会话临时切到 Sol Low，再切回原模型和推理强度。正常时静默。

## 安装

把这段话发给要安装的那台机器上的 Codex。使用远程项目时，在远程会话内安装。

> 请从 https://github.com/Yaro-lu/CodexMaintainsModel 安装 skills/model-bounce 到个人技能目录，检查后按本机系统启用 Stop 钩子，保留已有钩子。Linux 使用系统 Python 3，Windows 使用 PowerShell 7。

然后在同一台机器的 Codex CLI 输入 `/hooks`，审核并信任对应的 Stop 钩子，再开启新会话。[Codex 钩子说明](https://learn.chatgpt.com/docs/hooks)

| 平台 | 在已安装的 model-bounce 目录下启用 | 停用 |
| --- | --- | --- |
| Linux，Python 3.8+ 标准库 | `python3 -I -S scripts/model_bounce.py enable` | `python3 -I -S scripts/model_bounce.py disable` |
| Windows，PowerShell 7 | `./scripts/enable.ps1` | `./scripts/enable.ps1 -Disable` |

Linux 钩子运行 `model_bounce.py guard`，不需要 PowerShell 或 pip。Windows 钩子运行 `guard.ps1`。启用和停用会保留其他钩子，修改已有配置前会备份。如果当前机器已为本技能登记过其他版本的钩子，请先停用旧版，避免重复执行。

## 运行条件

需要本机会话记录、同一主机的会话设置接口、`codex queue` 和 Sol Low 权限。恢复会额外消耗模型用量。署名也可能写错，触发一次多余的恢复。工具只能检查客户端可见的信号，无法判定服务端隐藏路由或保证回答质量。

Linux 离线自测可在仓库根目录运行 `python3 -B -m unittest discover -s tests -v`。测试使用临时会话记录和模拟队列，不切换真实模型。
