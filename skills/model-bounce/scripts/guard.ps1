# Codex SessionStart and Stop hooks. No transcript text is sent to other processes.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

function Get-ModelLabel([string]$text) {
    # Only a standalone final signature counts. Ignore mentions inside the answer.
    $last = ($text.TrimEnd() -split '\r?\n')[-1] -replace '[*_\x60]', ''
    if ($last -notmatch '^\s*当前模型\s*[：:]\s*(.+)$') { return }
    $label = $Matches[1].Trim()
    if ($label -match '[（(]\s*(gpt-[\w.-]+)\s*[)）]\s*$') { return $Matches[1] }
    if ($label -match '^(GPT-\d+(?:\.\d+)?)(?:[ -](Astra|Sol|Luna|Terra))?(?:\s*[（(]Codex[）)])?$') {
        if ($Matches[2]) { return "$($Matches[1])-$($Matches[2])" }
        return $Matches[1]
    }
}

function Test-ModelDrift($event) {
    if ($event.stop_hook_active -or $event.agent_type -eq 'subagent') { return }
    if ($event.hook_event_name -eq 'SessionStart' -and $event.source -eq 'startup') {
        return @{hookSpecificOutput = @{
            hookEventName = 'SessionStart'
            additionalContext = '本次新会话首次处理任务前，先按 $model-bounce 做一次只读 check。仅 recover 时暂停原任务，按技能核实后往返一次，恢复成功再续做未完成的部分。其他结果或无法核实时不切换。尊重用户改选和叫停。每轮末行如实写当前模型。'
        }}
    }
    if ($event.hook_event_name -ne 'Stop') { return }
    $id = [guid]::Parse($event.session_id).ToString()
    $turn = [guid]::Parse($event.turn_id).ToString()
    $path = $event.transcript_path
    if ([IO.Path]::GetFileName($path) -notlike "rollout-*-$id.jsonl") { return }
    . (Join-Path $PSScriptRoot 'routing.ps1')
    $state = Get-BounceState $path $id
    if ($state.turn.turn_id -ne $turn) { return }
    $target = $state.selected.model
    $effort = $state.selected.reasoning_effort
    $label = Get-ModelLabel $event.last_assistant_message
    if ((Get-BounceAction $state $label) -eq 'recover') {
        return @{
            decision = 'block'
            reason = '[bounce:auto] $model-bounce ' + "检测到本轮型号或署名偏离所选 $target/$effort。暂停原任务，核对仍为该设置后执行一次 Sol Low 往返。恢复后只续做未完成部分。若用户改选或叫停，跳过恢复。"
        }
    }
}

try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json -Depth 100
    $result = Test-ModelDrift $request
    if ($result) { $result | ConvertTo-Json -Compress } else { '{}' }
} catch { '{}' }
