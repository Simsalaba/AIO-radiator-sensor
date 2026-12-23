# Boost mode test: sets "Processor performance boost mode" (AC) on the active plan to each
# value in -Modes, records an idle window and a 7-Zip single and 16-thread benchmark,
# then restores the starting value. Phase log matches HWiNFO rows by timestamp.
# Boost mode values: 0 disabled, 1 enabled, 2 aggressive, 3 efficient enabled, 4 efficient aggressive.
param(
    [int[]]$Modes = @(0),
    [int]$IdleSeconds = 180,
    [int]$SettleSeconds = 30,
    [int]$Passes = 2,
    [string]$SevenZip = 'C:\Program Files\7-Zip\7z.exe',
    [string]$OutDir = (Join-Path $PSScriptRoot '..\idle-logs')
)

function Get-Boost { [Convert]::ToInt32(((powercfg /qh SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE | Select-String 'Current AC').Line -replace '.*0x', ''), 16) }
function Set-Boost($v) { powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE $v | Out-Null; powercfg /setactive SCHEME_CURRENT | Out-Null }

$null = New-Item -ItemType Directory -Force -Path $OutDir
$log = Join-Path $OutDir "boostmode-$(Get-Date -Format 'yyyyMMdd-HHmmss').csv"
$start = Get-Boost
function Add-Row($mode, $phase, $t0, $t1, $score, $usage) {
    [pscustomobject]@{ Mode = "boost$mode"; Phase = $phase; Start = $t0.ToString('yyyy-MM-dd HH:mm:ss'); End = $t1.ToString('yyyy-MM-dd HH:mm:ss'); Engine = '7zip'; Score = $score; CpuUsagePct = $usage } |
        Export-Csv -Path $log -Append -NoTypeInformation
}
function Invoke-Bench($threadArg) {
    $t0 = Get-Date
    $out = & $SevenZip b $Passes $threadArg 2>&1
    $t1 = Get-Date
    $tot = ($out | Select-String '^Tot:' | Select-Object -Last 1).Line -split '\s+'
    [pscustomobject]@{ T0 = $t0; T1 = $t1; Usage = $tot[1]; Rating = $tot[3] }
}

try {
    foreach ($m in $Modes) {
        Set-Boost $m
        if ((Get-Boost) -ne $m) { throw "Boost mode did not change to $m" }
        Start-Sleep -Seconds $SettleSeconds
        $t0 = Get-Date; Start-Sleep -Seconds $IdleSeconds; Add-Row $m 'idle' $t0 (Get-Date) $null $null
        $r = Invoke-Bench '-mmt1'; Add-Row $m 'single' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 20
        $r = Invoke-Bench '-mmt16'; Add-Row $m 'multi' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 30
    }
}
finally {
    Set-Boost $start
    "restored boost mode: $(Get-Boost) (start was $start)"
    "log: $log"
}
