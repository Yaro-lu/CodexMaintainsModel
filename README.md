# CodexMaintainsModel · 模型自动恢复

给 Windows 版 Codex 加一层自动检查。安装并信任后，每轮回复结束时，`model-bounce` 会对照本轮开始时选定的模型，检查运行记录、最近一次用量记录和回复末尾的「当前模型」署名。正常时静默结束，无需输入口令。

发现偏差时，Codex 会尝试在同一会话切到 **GPT-6.2 Sol / Low**，发一条短消息，再切回原模型和推理强度。每次异常只尝试一次。你主动换模型时，以新选择为准。

## 安装一次

把下面这段发给 Windows 本地 Codex：

> 请从 https://github.com/Yaro-lu/CodexMaintainsModel 安装 skills/model-bounce 到个人技能目录，检查脚本并用 PowerShell 7 运行安装目录里的 scripts/enable.ps1，保留已有钩子。

在 Codex 的 `/hooks` 里审核并信任指向 `guard.ps1` 的 Stop 钩子，然后开启新会话。停用时运行 `scripts/enable.ps1 -Disable`。[Codex 钩子说明](https://learn.chatgpt.com/docs/hooks)

## 运行条件

需要本地会话记录、会话设置接口、`codex queue` 和 Sol Low 的使用权限。恢复会额外消耗模型用量。署名也可能写错，触发一次多余的恢复。工具只能检查客户端可见的信号，无法判定服务端隐藏路由或保证回答质量。
