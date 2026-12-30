# CodexMaintainsModel · 模型自动恢复

用于发现 Codex 的后台路由可能偏离所选模型的情况。新会话开工前先核对型号，每轮结束时再检查本轮记录、用量记录和末行署名。型号一致就继续工作。发现偏差时暂停原任务，尝试切回原模型和推理强度，再从中断处继续。

## 工作方式

1. `SessionStart` 只在新会话启动时提供一次检查提示。此时可能还没有本轮记录，Codex 收到第一条请求后先运行只读 `check`，保留原请求。恢复旧会话、压缩上下文、派生会话不会触发这一步。
2. `Stop` 检查每轮回复，也识别桌面端先记录本轮型号、再紧接着记录首次选择的顺序。末行署名示例为“当前模型：GPT-6.3 Astra（gpt-6.3-astra）”。
3. 检出偏差并核实授权后，Codex 在同一会话临时切到 Sol Low，随后切回原设置。核实恢复后只续做未完成的工作。用户手动改选或叫停时尊重用户指示。队列只传递恢复步骤、型号、强度和上一轮 ID。

## 安装

把这段话发给要安装的那台机器上的 Codex。使用远程项目时，在远程会话内安装。

> 请从 https://github.com/Yaro-lu/CodexMaintainsModel 安装完整 skills/model-bounce 到个人技能目录，检查后按本机系统启用 SessionStart 和 Stop 钩子，保留已有钩子。Linux 使用系统 Python 3，Windows 使用 PowerShell 7。

升级时更新完整目录并重新执行启用命令。原路径下已有的 Stop 会保留原位。然后在同一台机器的 Codex CLI 输入 `/hooks`，审核并信任对应的 SessionStart 和 Stop 钩子，再开启新会话。[Codex 钩子说明](https://learn.chatgpt.com/docs/hooks)

| 平台 | 在已安装的 model-bounce 目录下启用 | 停用 |
| --- | --- | --- |
| Linux，Python 3.8+ 标准库 | `python3 -I -S scripts/model_bounce.py enable` | `python3 -I -S scripts/model_bounce.py disable` |
| Windows，PowerShell 7 | `./scripts/enable.ps1` | `./scripts/enable.ps1 -Disable` |

Linux 钩子运行 `model_bounce.py guard`，不需要 PowerShell 或 pip。Windows 钩子运行 `guard.ps1`。启用和停用会保留其他钩子，修改已有配置前会备份。如果当前机器已为本技能登记过其他版本的钩子，请先停用旧版，避免重复执行。

## 运行条件

首次检查由 Codex 按钩子提示执行。自动恢复需要用户授权、本机会话记录、同一主机的会话设置接口、`codex queue` 和 Sol Low 权限。无法核实时不自动切换。恢复会额外消耗模型用量。署名也可能写错，触发一次多余的恢复。工具只能检查客户端可见的信号，无法判定服务端隐藏路由或保证回答质量。

Linux 离线自测可在仓库根目录运行 `python3 -B -m unittest discover -s tests -v`。若 PATH 中有 PowerShell 7 的 `pwsh`，也会对 PowerShell 脚本运行同一组测试。测试使用临时会话记录和模拟队列，不切换真实模型。
