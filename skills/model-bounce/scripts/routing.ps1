# Shared by the read-only startup check, Stop and both queue steps. PowerShell 7.
function Get-BounceState([string]$Path, [string]$Id) {
    $context = $setting = $initial = $reported = $pending = $null
    $changed = $transition = $false
    $number = 0
    $firstSettingLine = -1
    $reader = [IO.StreamReader]::new([IO.File]::Open($Path,'Open','Read','ReadWrite, Delete'))
    try {
        while ($null -ne ($line = $reader.ReadLine())) {
            $number++
            # Ignore tool results and other large records without JSON decoding.
            $head = $line.Substring(0, [Math]::Min($line.Length, 256))
            if ($head -match '"response_item"') {
                if ($head -notmatch '"user"' -or !$line.Contains('[bounce:')) { continue }
            } elseif ($head -notmatch '"(turn_context|token_usage_record|thread_settings_applied|task_started|user_message)"') {
                continue
            }
            $item = $line | ConvertFrom-Json -Depth 100
            $data = $item.payload
            if ($item.type -eq 'event_msg' -and $data.type -eq 'task_started') {
                $pending = $data.turn_id
                $transition = $false
            } elseif ($item.type -eq 'event_msg' -and $data.type -eq 'thread_settings_applied') {
                if ($data.thread_id -ne $Id) { throw '会话不符' }
                $setting = $data.thread_settings
                if ($number -eq $firstSettingLine) { $initial = $setting }
                if ($setting.model -ne $initial.model -or $setting.reasoning_effort -ne $initial.reasoning_effort) {
                    $changed = $true
                }
            } elseif ($item.type -eq 'turn_context') {
                if (!$context -and !$setting -and (!$pending -or $pending -eq $data.turn_id)) {
                    # Only the line immediately following the first context is a startup selection.
                    $firstSettingLine = $number + 1
                }
                if (!$context -or $context.turn_id -ne $data.turn_id) {
                    $initial = $setting
                    $reported = $null
                    $changed = $false
                    $transition = ($pending -eq $data.turn_id -and $transition)
                }
                $pending = $null
                $context = $data
            } elseif ($context -and $item.type -eq 'token_usage_record') {
                if ($data.turn_id -eq $context.turn_id -and $data.thread_id -eq $Id -and $data.model) {
                    $reported = $data.model
                }
            } elseif ($item.type -eq 'event_msg' -and $data.type -eq 'user_message') {
                if ($data.message -match '^\[bounce:(back|done|auto)\]') { $transition = $true }
            } elseif ($item.type -eq 'response_item' -and $data.role -eq 'user') {
                if ($data.content.text -match '^\[bounce:(back|done|auto)\]') { $transition = $true }
            }
        }
    } finally { $reader.Dispose() }
    if ($pending -or !$context.turn_id -or $setting.model -cnotmatch '^gpt-[a-z0-9.-]+$' -or
        $setting.reasoning_effort -notin @('low','medium','high','xhigh','max','ultra')) {
        throw '缺少本轮上下文或有效的会话设置'
    }
    [pscustomobject]@{
        turn = $context; selected = $setting; initial = $initial; usage = $reported
        skip = (!$context.model -or $changed -or $transition -or
            ($setting.model -eq 'gpt-6.2-sol' -and $setting.reasoning_effort -eq 'low'))
    }
}

function Get-BounceAction($State, [string]$Label) {
    if ($State.skip) { return 'skip' }
    foreach ($value in $State.turn.model, $State.usage, $Label) {
        if ($value -and $value -ne $State.selected.model) { return 'recover' }
    }
    return 'continue'
}
