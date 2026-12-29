# CodexMaintainsModel · 模型快切恢复

`model-bounce` 是一个适用于 Windows 本地 Codex 的技能。发现回复末尾的模型名称和预期不一致时，可以让 Codex 在**同一个会话**里临时切到 GPT-6.2 Sol / Low，发一条短消息，再切回原模型和推理强度，继续刚才的工作。

## 安装

把下面这句话发给 Codex：

> 请从 https://github.com/Yaro-lu/CodexMaintainsModel 安装 skills/model-bounce 技能，并检查本机是否支持模型切换和消息排队。

## 使用

在会话中输入：

> $model-bounce 切一下模型再切回来，继续刚才的任务。

也可以在当前会话提前授权：

> 如果你发现自己回复末尾的模型名称异常，自动用 $model-bounce 恢复一次。

需要 PowerShell 7、支持 `codex queue` 和会话模型切换的 Codex 环境，以及 GPT-6.2 Sol / Low 的使用权限。切换会产生额外的模型用量。技能只核对本地会话记录，无法验证服务端内部路由。
