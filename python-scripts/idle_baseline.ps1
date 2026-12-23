# Idle baseline logger. Read-only, no admin, no window focus changes.
# Samples Windows performance counters and writes two CSV files:
#   idle-<stamp>-system.csv    one row per sample (utility, C-state time, wakeups, interrupts)
#   idle-<stamp>-process.csv   per-process CPU as percent of the whole CPU, rows above -MinPct
# Usage: powershell -NoProfile -File idle_baseline.ps1 -Minutes 10 -Interval 5
param(
    [int]$Minutes = 10,
    [int]$Interval = 5,
    [double]$MinPct = 0.05,
    [string]$OutDir = (Join-Path $PSScriptRoot '..\idle-logs')
)

$null = New-Item -ItemType Directory -Force -Path $OutDir
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$sysFile = Join-Path $OutDir "idle-$stamp-system.csv"
$procFile = Join-Path $OutDir "idle-$stamp-process.csv"
$n = [Environment]::ProcessorCount

$sysCounters = [ordered]@{
    UtilityPct      = '\Processor Information(_Total)\% Processor Utility'
    BusyTimePct     = '\Processor Information(_Total)\% Processor Time'
    C1Pct           = '\Processor Information(_Total)\% C1 Time'
    C2Pct           = '\Processor Information(_Total)\% C2 Time'
    C2TransPerSec   = '\Processor Information(_Total)\C2 Transitions/sec'
    InterruptsPerSec = '\Processor Information(_Total)\Interrupts/sec'
    DpcPct          = '\Processor Information(_Total)\% DPC Time'
    InterruptPct    = '\Processor Information(_Total)\% Interrupt Time'
    PerfPct         = '\Processor Information(_Total)\% Processor Performance'
    CtxSwitchPerSec = '\System\Context Switches/sec'
}
$paths = @($sysCounters.Values) + '\Process(*)\% Processor Time'
$samples = [int]($Minutes * 60 / $Interval)

Get-Counter -Counter $paths -SampleInterval $Interval -MaxSamples $samples -ErrorAction SilentlyContinue | ForEach-Object {
    $t = $_.Timestamp.ToString('yyyy-MM-dd HH:mm:ss')
    $row = [ordered]@{ Time = $t }
    $byPath = @{}
    foreach ($s in $_.CounterSamples) { $byPath[$s.Path.ToLower()] = $s }
    foreach ($k in $sysCounters.Keys) {
        $hit = $byPath.Keys | Where-Object { $_.EndsWith($sysCounters[$k].ToLower()) } | Select-Object -First 1
        $row[$k] = if ($hit) { [math]::Round($byPath[$hit].CookedValue, 2) } else { $null }
    }
    [pscustomobject]$row | Export-Csv -Path $sysFile -Append -NoTypeInformation
    $_.CounterSamples | Where-Object { $_.Path -like '*\process(*' -and $_.InstanceName -notin '_total', 'idle' } |
        Group-Object InstanceName | ForEach-Object {
            $pct = ($_.Group | Measure-Object CookedValue -Sum).Sum / $n
            if ($pct -ge $MinPct) { [pscustomobject]@{ Time = $t; Process = $_.Name; Instances = $_.Count; PctOfCpu = [math]::Round($pct, 3) } }
        } | Export-Csv -Path $procFile -Append -NoTypeInformation
}
"system:  $sysFile"
"process: $procFile"
