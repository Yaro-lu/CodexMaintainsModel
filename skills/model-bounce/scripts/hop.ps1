# PowerShell 7. Read only this thread's routing fields. No-argument mode is read-only.
param(
    [Parameter(Position=0)][ValidateSet('Read','Check','Out','Back')][string]$Step = 'Read',
    [ValidatePattern('^[a-zA-Z0-9._-]+$')][string]$Model,
    [ValidateSet('low','medium','high','xhigh','max','ultra')][string]$Effort,
    [guid]$From
)
$ErrorActionPreference = 'Stop'
$id = [guid]::Parse($env:CODEX_THREAD_ID).ToString()
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$sessions = Join-Path $root 'sessions'
$logs = @()
if ($id[14] -eq '7') {
    $created = [DateTimeOffset]::FromUnixTimeMilliseconds([Convert]::ToInt64($id.Replace('-','').Substring(0,12),16))
    $day = Join-Path $sessions $created.LocalDateTime.ToString('yyyy/MM/dd')
    $logs = @(Get-ChildItem -LiteralPath $day -Filter "rollout-*-$id.jsonl" -File -ErrorAction SilentlyContinue)
}
if ($logs.Count -eq 0) {
    $logs = @(Get-ChildItem -LiteralPath $sessions -Filter "rollout-*-$id.jsonl" -Recurse -File)
}
if ($logs.Count -ne 1) { throw '无法定位当前会话' }
. (Join-Path $PSScriptRoot 'routing.ps1')
$state = Get-BounceState $logs[0].FullName $id
$turn = $state.turn
$selected = $state.selected
if ($turn.cwd -ne (Get-Location).Path) { throw '当前项目目录不符' }
$report = [ordered]@{thread=$id; turn=([guid]$turn.turn_id).ToString(); model=$turn.model; effort=$turn.effort; selected=$selected.model; selectedEffort=$selected.reasoning_effort}
if ($Step -eq 'Check') {
    $report.usageModel = $state.usage
    $report.action = Get-BounceAction $state
}
$report | ConvertTo-Json -Compress
if ($Step -in 'Read','Check') { return }
if (!$Model -or !$Effort -or ($Model -eq 'gpt-6.2-sol' -and $Effort -eq 'low')) { throw '请核对原设置' }
if ($Step -eq 'Out') {
    if ($state.initial.model -ne $Model -or $state.initial.reasoning_effort -ne $Effort) { throw '原设置不符' }
    $target = 'gpt-6.2-sol'
    $level = 'low'
    $tag = 'back'
    $action = '只切回原设置，排一次回程核验。'
} else {
    if (!$From -or $From -eq [guid]$turn.turn_id -or $turn.model -ne 'gpt-6.2-sol' -or $turn.effort -ne 'low') { throw '未核实 Sol 新轮' }
    if ($state.initial.model -ne 'gpt-6.2-sol' -or $state.initial.reasoning_effort -ne 'low') { throw '未核实 Sol 预设' }
    $target = $Model
    $level = $Effort
    $tag = 'done'
    $action = '核实已恢复后，接着完成因快切暂停的工作。已做过的步骤不重做，用户叫停则保持暂停。'
}
if ($selected.model -ne $target -or $selected.reasoning_effort -ne $level) { throw '预设尚未生效或已更改' }
$message = "[bounce:$tag] " + '$model-bounce' + " 原设置 $Model/$Effort，上一轮 $($turn.turn_id)。$action"
$marker = Join-Path ([IO.Path]::GetTempPath()) ("model-bounce-{0}-{1}.sent" -f $id,([guid]$turn.turn_id))
try {
    [IO.File]::Open($marker,'CreateNew','Write','None').Dispose()
} catch [IO.IOException] {
    throw '当前轮已提交或无法登记，请先核对队列'
}
& codex queue --thread $id --message $message
if ($LASTEXITCODE -ne 0) { throw '排队未确认，先核对，勿重发' }
