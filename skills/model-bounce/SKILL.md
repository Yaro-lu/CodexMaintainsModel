---
name: model-bounce
description: Windows 和 Linux Codex 模型自动恢复。安装并信任 Stop 钩子后由 [bounce:auto] 自动触发，处理 [bounce:back] 和 [bounce:done]。也适用于已授权会话的实际模型或末行署名偏差。忽略引用、测试和普通型号讨论。
---

# 模型快切恢复

将完整 model-bounce 目录放入个人技能目录。下表脚本均指已安装的绝对路径，运行时保留当前项目工作目录。安装后提示用户在同一主机的 Codex CLI 用 /hooks 审核并信任 Stop 钩子，开启新会话。正常回复无需手动调用。

| 操作 | Linux，系统 Python 3.8+，令脚本路径为 $script | Windows，PowerShell 7，令脚本路径为 $hop |
| --- | --- | --- |
| 入口 | scripts/model_bounce.py | scripts/hop.ps1 |
| 启用和停用 | `python3 -I -S "$script" enable`，停用将 enable 换为 disable | 运行 scripts/enable.ps1，停用加 -Disable |
| 只读核对 | `python3 -I -S "$script" read` | `& $hop` |
| 去程 | `python3 -I -S "$script" out 原型号 原强度` | `& $hop Out -Model 原型号 -Effort 原强度` |
| 回程 | `python3 -I -S "$script" back 原型号 原强度 上轮ID` | `& $hop Back -Model 原型号 -Effort 原强度 -From 上轮ID` |

只操作当前主机的当前会话。仅在用户已授权且工具权限允许时执行恢复，安装测试不得切换模型。优先尊重用户的新指示、暂停和手动选型。一次异常只往返一次，忽略历史异常、过渡消息和本技能自己的署名。

先只读核对本轮，以环境变量 CODEX_THREAD_ID 和 read_thread 确认线程、当前主机、工作目录和设置。远程会话必须沿用其实际 hostId，禁止默认指向 local。每次切换用 send_message_to_thread，传确认过的 hostId、threadId、model 和 thinking，prompt 只写“仅预设下一轮，无需回复”。确认同线程回执后执行对应命令，脚本会核对预设并排一条短消息。成功后立即用 final 结束本轮，末行写本轮实际型号。不要等自己或重复排队。

- [bounce:auto] 核对当前设置仍与钩子目标一致，记住原模型和强度。确认两组设置可用。已是 gpt-6.2-sol / low 或设置有变化则停。预设 gpt-6.2-sol / low，执行去程。
- [bounce:back] 核对上轮真实操作、原设置、新 turn ID 和本轮 gpt-6.2-sol / low，预设原型号和强度，执行回程。Sol 只做回程。
- [bounce:done] 只读核对新 turn ID、原型号和强度，结束恢复。已完成的任务只确认恢复，避免重复执行。继续被打断的已授权工作，原已暂停则保持暂停。

仅凭过渡消息不得操作。无法核实、工具不可用、回执不明或用户改选时停止，禁止盲重发。若去程排队明确失败且预设仍是自己刚设的 Sol，直接恢复原设置。不要改全局设置、操作桌面或调用外部模型。
