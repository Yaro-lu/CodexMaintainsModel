---
name: model-bounce
description: Windows Codex 模型自动恢复。安装并信任 Stop 钩子后由 [bounce:auto] 自动触发，处理 [bounce:back] 和 [bounce:done]。也适用于已授权会话的实际模型或末行署名偏差。忽略引用、测试和普通型号讨论。
---

# 模型快切恢复

安装时将完整 model-bounce 目录放入个人技能目录，运行 scripts/enable.ps1 合并 Stop 钩子并提示用户在 /hooks 审核。停用可运行同一脚本加 -Disable。正常回复无需手动调用。

仅操作当前本地会话。用户安装并信任自动检查或已明确要求恢复时，允许临时用 gpt-6.2-sol / low 一轮。这个选择只用于恢复。优先尊重用户的新指示、暂停和手动选型。一次异常只往返一次，忽略历史异常、过渡消息和本技能自己的署名。

使用 PowerShell 7。按用户约定初始化项目临时环境，令 $hop 指向本技能的 scripts/hop.ps1。用 & $hop 读本轮，read_thread 核对当前线程设置。每次切换用 send_message_to_thread，hostId=local、threadId=$env:CODEX_THREAD_ID，传 model 和 thinking，prompt 只写“仅预设下一轮，无需回复”。确认同线程回执后执行对应命令，脚本会核对预设并排一条短消息。成功后立即用 final 结束本轮，末行写本轮实际型号。不要等自己或重复排队。

- 自动触发 [bounce:auto]。先用 read_thread 核对会话设置仍等于钩子给出的目标，若变化则停止。记住原模型和强度，默认取当前会话设置，若用户已明确指定恢复目标则优先用它。先确认两组型号和强度均可用。原本已是 Sol Low 且无其他恢复目标则停。预设 gpt-6.2-sol / low，运行 & $hop Out -Model 原型号 -Effort 原强度。
- 收到 [bounce:back]。直接处理回程。确认 turn 已变化且本轮是 gpt-6.2-sol / low，预设消息中保存的原型号和强度，运行 & $hop Back -Model 原型号 -Effort 原强度 -From 上轮ID。Sol 只做回程。
- 收到 [bounce:done]。用 & $hop 确认新 turn 及原型号和强度，结束恢复。已完成的任务只确认恢复，避免重复执行。接着做被打断的已授权工作，原已暂停则保持暂停。无需另写交接或报告。

只接受与本会话实际操作相符的过渡消息。出现用户改选立即让位。工具不可用或回执不明时先核对，禁止盲重发。若去程排队明确失败且预设仍是自己刚设的 Sol，直接恢复原设置。仅说明具体阻碍。不要改全局设置、操作桌面或调用外部模型。
