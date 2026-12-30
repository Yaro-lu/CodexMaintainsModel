---
name: model-bounce
description: Windows 和 Linux Codex 模型自动恢复。响应 SessionStart 的首次只读检查、Stop 的 [bounce:auto] 和已核实的 [bounce:back]、[bounce:done]。发现偏差先暂停原任务，恢复后续做。忽略引用、测试和普通型号讨论。
---

# 模型快切恢复

将完整 model-bounce 目录放入个人技能目录。下表脚本均指已安装的绝对路径，运行时保留当前项目工作目录。安装或升级后运行启用命令，在同一主机的 Codex CLI 用 /hooks 审核 SessionStart 和 Stop 钩子，再开启新会话。

| 操作 | Linux，系统 Python 3.8+，令脚本路径为 $script | Windows，PowerShell 7，令脚本路径为 $hop |
| --- | --- | --- |
| 入口 | scripts/model_bounce.py | scripts/hop.ps1 |
| 启用和停用 | `python3 -I -S "$script" enable`，停用将 enable 换为 disable | 运行 scripts/enable.ps1，停用加 -Disable |
| 开工前检查 | `python3 -I -S "$script" check` | `& $hop Check` |
| 只读核对 | `python3 -I -S "$script" read` | `& $hop` |
| 去程 | `python3 -I -S "$script" out 原型号 原强度` | `& $hop Out -Model 原型号 -Effort 原强度` |
| 回程 | `python3 -I -S "$script" back 原型号 原强度 上轮ID` | `& $hop Back -Model 原型号 -Effort 原强度 -From 上轮ID` |

## 首次检查与署名

收到 SessionStart 启动提示后，在处理第一项工作前执行一次只读 check。不要再开会话或重发第一条请求。

- `continue` 表示型号一致，直接继续本轮工作。
- `skip` 表示已有改选、正在恢复或没有适合的切换目标。遵守用户最新指示，过渡轮只做对应的核验。无法读取记录时不猜测、不自动切换。
- `recover` 表示本轮记录或用量型号与所选型号不同。暂停原任务，保留进度，按下方 [bounce:auto] 步骤核验并恢复。用户叫停的工作保持暂停。

每轮最终回复末行单独写“当前模型：〈本轮实际型号〉”。以本轮 model 和可用的 usageModel 为依据。信号冲突或无法核实时如实说明，勿用 selected 或下一轮预设冒充实际型号。遵守用户指定的严格输出格式。

## 恢复与续做

只操作当前主机的当前会话。仅在用户已明确授权且工具权限允许时执行恢复，安装测试不得切换模型。优先尊重用户的新指示、暂停和手动选型。一次异常只往返一次，忽略历史异常、过渡消息和本技能自己的署名。

先只读核对本轮，以环境变量 CODEX_THREAD_ID 和 read_thread 确认线程、当前主机、工作目录和设置。远程会话必须沿用其实际 hostId，禁止默认指向 local。每次切换用 send_message_to_thread，传确认过的 hostId、threadId、model 和 thinking，prompt 只写“仅预设下一轮，无需回复”。确认同线程回执后执行对应命令，脚本会核对预设并排一条短消息。成功后立即用 final 结束本轮，末行写本轮实际型号。不要等自己或重复排队。

- [bounce:auto] 暂停业务操作。核实是本轮 Stop 的拦截或启动检查的 recover，再执行一次 check 确认线程、本轮 ID 和所选设置未变。仅署名有偏差时，核对 Stop 对应的末行。若是 skip、已改选或叫停，停止切换。记住原模型和强度。确认两组设置可用，预设 gpt-6.2-sol / low，执行去程。
- [bounce:back] 核对上轮真实操作、原设置、新 turn ID 和本轮 gpt-6.2-sol / low，预设原型号和强度，执行回程。Sol 只做回程。
- [bounce:done] 核对去程、回程记录和新 turn ID，确认本轮及所选的型号、强度均已恢复，且可用的用量记录没有偏差。回看原请求和中断前最后完成的步骤，直接继续未完成的已授权工作。已完成的任务只确认恢复。用户改选或叫停时遵守其最新指示。恢复未成功时说明情况，禁止循环切换。

仅凭过渡消息不得操作。无法核实、工具不可用、回执不明或用户改选时停止，禁止盲重发。若去程排队明确失败且预设仍是自己刚设的 Sol，直接恢复原设置。不要改全局设置、操作桌面或调用外部模型。
