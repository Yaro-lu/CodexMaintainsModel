# Codex Stop hook. No transcript text is sent to other processes.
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
    if ($event.hook_event_name -ne 'Stop' -or $event.stop_hook_active -or $event.agent_type -eq 'subagent') { return }
    $id = [guid]::Parse($event.session_id).ToString()
    $turn = [guid]::Parse($event.turn_id).ToString()
    $path = $event.transcript_path
    if ([IO.Path]::GetFileName($path) -notlike "rollout-*-$id.jsonl") { return }
    $reader = [IO.StreamReader]::new([IO.File]::Open($path,'Open','Read','ReadWrite, Delete'))
    try {
        while ($null -ne ($line = $reader.ReadLine())) {
            if ($line -match '^\{"timestamp":"[^"]+",(?:"ordinal":\d+,)?"type":"event_msg","payload":\{"type":"thread_settings_applied",') {
                $item = ($line | ConvertFrom-Json -Depth 100).payload
                if ($item.thread_id -ne $id) { return }
                $setting = $item.thread_settings
                if ($active -and ($setting.model -ne $target -or $setting.reasoning_effort -ne $effort)) { return }
            } elseif ($line -match '^\{"timestamp":"[^"]+",(?:"ordinal":\d+,)?"type":"turn_context",') {
                $ctx = ($line | ConvertFrom-Json -Depth 100).payload
                if ($ctx.turn_id -ne $turn) {
                    if ($active) { return }
                    continue
                }
                if (!$active) {
                    $target = $setting.model
                    $effort = $setting.reasoning_effort
                    $active = $true
                }
            } elseif ($active -and $line -match '^\{"timestamp":"[^"]+",(?:"ordinal":\d+,)?"type":"token_usage_record",') {
                $usage = ($line | ConvertFrom-Json).payload
                if ($usage.turn_id -eq $turn -and $usage.thread_id -eq $id -and $usage.model) { $reported = $usage.model }
            } elseif ($active -and $line -match '"(text|message)":"\[bounce:(back|done|auto)\]') {
                return
            }
        }
    } finally { $reader.Dispose() }
    if (!$active -or !$ctx.model -or $target -notmatch '^gpt-[a-z0-9.-]+$' -or
        $effort -notin @('low','medium','high','xhigh','max','ultra')) { return }
    if ($target -eq 'gpt-6.2-sol' -and $effort -eq 'low') { return }
    $label = Get-ModelLabel $event.last_assistant_message
    if ($ctx.model -ne $target -or ($reported -and $reported -ne $target) -or ($label -and $label -ne $target)) {
        return @{
            decision = 'block'
            reason = '[bounce:auto] $model-bounce ' + "检测到本轮型号或署名偏离所选 $target/$effort。核对仍为该设置后自动执行一次 Sol Low 往返，原任务已完成则仅恢复。若用户改选或叫停，跳过恢复。"
        }
    }
}

try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json -Depth 100
    $result = Test-ModelDrift $request
    if ($result) { $result | ConvertTo-Json -Compress } else { '{}' }
} catch { '{}' }
