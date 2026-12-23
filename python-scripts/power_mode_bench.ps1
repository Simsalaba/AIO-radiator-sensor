# Power Mode comparison: idle window plus 7-Zip single and multi thread benchmark per mode.
# Changes only the Windows Power Mode overlay and restores the starting overlay at the end.
# Writes a phase log with timestamps so HWiNFO rows can be matched to each phase.
# Usage: powershell -NoProfile -File power_mode_bench.ps1 [-IdleSeconds 180] [-Passes 2]
param(
    [int]$IdleSeconds = 180,
    [int]$SettleSeconds = 30,
    [int]$Passes = 2,
    [ValidateSet('cinebench', '7zip')][string]$Engine = 'cinebench',
    [string]$Cinebench = "$env:USERPROFILE\Downloads\Cinebench2024_win_x86_64\Cinebench.exe",
    [string]$SevenZip = 'C:\Program Files\7-Zip\7z.exe',
    [string]$OutDir = (Join-Path $PSScriptRoot '..\idle-logs')
)

$modes = [ordered]@{
    'BestPowerEfficiency' = '961cc777-2547-4f9d-8174-7d86181b8a7a'
    'Balanced'            = '00000000-0000-0000-0000-000000000000'
    'BestPerformance'     = 'ded574b5-45a0-4f42-8737-46345c09c238'
}
$key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes'
function Get-Overlay { $v = (Get-ItemProperty $key).ActiveOverlayAcPowerScheme; if (-not $v) { '00000000-0000-0000-0000-000000000000' } else { $v } }

$null = New-Item -ItemType Directory -Force -Path $OutDir
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$log = Join-Path $OutDir "powermode-$stamp.csv"
$start = Get-Overlay
function Add-Row($mode, $phase, $t0, $t1, $rating, $usage) {
    [pscustomobject]@{ Mode = $mode; Phase = $phase; Start = $t0.ToString('yyyy-MM-dd HH:mm:ss'); End = $t1.ToString('yyyy-MM-dd HH:mm:ss'); Engine = $Engine; Score = $rating; CpuUsagePct = $usage } |
        Export-Csv -Path $log -Append -NoTypeInformation
}
function Invoke-Bench($threadArg) {
    $t0 = Get-Date
    if ($Engine -eq 'cinebench') {
        # One pass per test. Cinebench prints "CB <score>" to the parent console.
        $test = if ($threadArg -eq '-mmt1') { 'g_CinebenchCpu1Test=true' } else { 'g_CinebenchCpuXTest=true' }
        $out = cmd /c "start /b /wait `"parentconsole`" `"$Cinebench`" $test g_CinebenchMinimumTestDuration=1" 2>&1
        $t1 = Get-Date
        $out | Out-File -FilePath ($log -replace '\.csv$', '-raw.txt') -Append
        $score = ($out | Select-String 'CB\s+([\d.]+)' | Select-Object -Last 1).Matches.Groups[1].Value
        return [pscustomobject]@{ T0 = $t0; T1 = $t1; Usage = $null; Rating = $score }
    }
    $out = & $SevenZip b $Passes $threadArg 2>&1
    $t1 = Get-Date
    # "Tot:" line holds average usage, rating per usage and total rating in MIPS.
    $tot = ($out | Select-String '^Tot:' | Select-Object -Last 1).Line -split '\s+'
    [pscustomobject]@{ T0 = $t0; T1 = $t1; Usage = $tot[1]; Rating = $tot[3] }
}

try {
    foreach ($name in $modes.Keys) {
        powercfg /overlaysetactive $modes[$name] | Out-Null
        Start-Sleep -Seconds 2
        if ((Get-Overlay) -ne $modes[$name]) { throw "Power Mode did not change to $name" }
        Start-Sleep -Seconds $SettleSeconds
        $t0 = Get-Date; Start-Sleep -Seconds $IdleSeconds; Add-Row $name 'idle' $t0 (Get-Date) $null $null
        $r = Invoke-Bench '-mmt1'; Add-Row $name 'single' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 20
        $r = Invoke-Bench '-mmt16'; Add-Row $name 'multi' $r.T0 $r.T1 $r.Rating $r.Usage
        Start-Sleep -Seconds 60
    }
}
finally {
    powercfg /overlaysetactive $start | Out-Null
    "restored overlay: $(Get-Overlay)"
    "log: $log"
}
