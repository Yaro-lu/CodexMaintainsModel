# Run this once from the installed skill directory. PowerShell 7.
param([switch]$Disable)
$ErrorActionPreference = 'Stop'
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$path = Join-Path $root 'hooks.json'
$guard = Join-Path $PSScriptRoot 'guard.ps1'
if (!(Test-Path -LiteralPath $guard -PathType Leaf)) { throw '缺少 guard.ps1' }
if ($guard -match '["$\x60%!\r\n]') { throw '请使用不包含 shell 特殊字符的目录' }
$command = 'pwsh -NoLogo -NoProfile -NonInteractive -File "' + $guard + '"'
$exists = Test-Path -LiteralPath $path
if ($exists) {
    $original = [IO.File]::ReadAllText($path)
    $config = $original | ConvertFrom-Json -AsHashtable -Depth 100
    if ($config -isnot [Collections.IDictionary]) { throw '请检查现有 hooks.json' }
} else { $config = @{} }
if (!$config.Contains('hooks')) { $config.hooks = @{} }
$changed = $false
foreach ($eventName in 'Stop','SessionStart') {
    $groups = @()
    $found = $false
    foreach ($group in $config.hooks[$eventName]) {
        $other = @($group.hooks | Where-Object { $_.type -ne 'command' -or $_.command -ne $command })
        if ($other.Count -eq $group.hooks.Count) { $groups += $group; continue }
        $found = $true
        if ($Disable -and $other.Count) { $group.hooks = $other; $groups += $group }
    }
    if ($found -eq (!$Disable)) { continue }
    if (!$Disable) {
        $entry = @{hooks=@(@{type='command';command=$command;timeout=10})}
        if ($eventName -eq 'SessionStart') { $entry.matcher = 'startup' }
        $groups += $entry
    }
    $config.hooks[$eventName] = $groups
    $changed = $true
}
if (!$changed) { '无需变更'; return }
$json = $config | ConvertTo-Json -Depth 100 -WarningAction Stop
[void][IO.Directory]::CreateDirectory($root)
if ($exists -and ([IO.File]::ReadAllText($path) -cne $original)) { throw '配置已变化，请重新检查' }
if ($exists) { [IO.File]::Copy($path, "$path.before-model-bounce-$([guid]::NewGuid()).bak") }
$temp = Join-Path $root ("hooks-" + [guid]::NewGuid() + '.tmp')
[IO.File]::WriteAllText($temp,$json,[Text.UTF8Encoding]::new($false))
[IO.File]::Move($temp,$path,$exists)
if ($Disable) { '已移除自动检查。' } else { '已登记 SessionStart 和 Stop 钩子。请在 Codex /hooks 中审核并信任后开启新会话。' }
