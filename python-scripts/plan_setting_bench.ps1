# Generic power plan setting test. Sets one processor setting (AC) on the active plan to each
# value in -Values, records an idle window and a 7-Zip single and 16-thread benchmark,
# then restores the starting value. Phase log matches HWiNFO rows by timestamp.
# Example: plan_setting_bench.ps1 -Setting PERFEPP -Values 0,33,60
param(
    [Parameter(Mandatory)][string]$Setting,
    [Parameter(Mandatory)][int[]]$Values,
    [int]$IdleSeconds = 180,
    [int]$SettleSeconds = 30,
    [int]$Passes = 2,
    [string]$SevenZip = 'C:\Program Files\7-Zip\7z.exe',
    [string]$OutDir
)
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\idle-logs' }

function Get-Value { [Convert]::ToInt32(((powercfg /qh SCHEME_CURRENT SUB_PROCESSOR $Setting | Select-String 'Current AC').Line -replace '.*0x', ''), 16) }
function Set-Value($v) { powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR $Setting $v | Out-Null; powercfg /setactive SCHEME_CURRENT | Out-Null }

$null = New-Item -ItemType Directory -Force -Path $OutDir
$log = Join-Path $OutDir "$($Setting.ToLower())-$(Get-Date -Format 'yyyyMMdd-HHmmss').csv"
$start = Get-Value
function Add-Row($mode, $phase, $t0, $t1, $score, $usage) {
    [pscustomobject]@{ Mode = "$Setting=$mode"; Phase = $phase; Start = $t0.ToString('yyyy-MM-dd HH:mm:ss'); End = $t1.ToString('yyyy-MM-dd HH:mm:ss'); Engine = '7zip'; Score = $score; CpuUsagePct = $usage } |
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
    foreach ($m in $Values) {
        Set-Value $m
        if ((Get-Value) -ne $m) { throw "$Setting did not change to $m" }
        Start-Sleep -Seconds $SettleSeconds
        $t0 = Get-Date; Start-Sleep -Seconds $IdleSeconds; Add-Row $m 'idle' $t0 (Get-Date) $null $null
        $r = Invoke-Bench '-mmt1'; Add-Row $m 'single' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 20
        $r = Invoke-Bench '-mmt16'; Add-Row $m 'multi' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 30
    }
}
finally {
    Set-Value $start
    "restored ${Setting}: $(Get-Value) (start was $start)"
    "log: $log"
}
