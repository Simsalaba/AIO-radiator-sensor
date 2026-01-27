param(
    [Parameter(Mandatory = $true)]
    [string]$PublishDir,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath
)

$ErrorActionPreference = "Stop"

function Get-Id {
    param(
        [Parameter(Mandatory = $true)][string]$Prefix,
        [Parameter(Mandatory = $true)][string]$Value
    )

    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Value)
    $sha1 = [System.Security.Cryptography.SHA1]::Create()
    $hash = $sha1.ComputeHash($bytes)
    $hex = ($hash | ForEach-Object { $_.ToString("x2") }) -join ""
    return "$Prefix$($hex.Substring(0, 16))"
}

function Escape-Xml {
    param([string]$Value)
    return [System.Security.SecurityElement]::Escape($Value)
}

$publishRoot = (Resolve-Path $PublishDir).Path
if (-not (Test-Path $publishRoot)) {
    throw "Publish directory not found: $publishRoot"
}

$serviceExe = Join-Path $publishRoot "Radiator.SensorService.exe"

$root = [ordered]@{
    Name = ""
    Id = "INSTALLFOLDER"
    Children = @{}
    Files = @()
}

$files = Get-ChildItem -Path $publishRoot -File -Recurse | Where-Object { $_.FullName -ne $serviceExe }

foreach ($file in $files) {
    $relative = $file.FullName.Substring($publishRoot.Length).TrimStart('\', '/')
    $dirPart = Split-Path $relative -Parent
    $parts = @()
    if ($dirPart) {
        $parts = $dirPart -split '[\\/]' | Where-Object { $_ -ne "" }
    }

    $node = $root
    foreach ($part in $parts) {
        if (-not $node.Children.ContainsKey($part)) {
            $dirId = Get-Id -Prefix "DIR_" -Value ($node.Id + "\" + $part)
            $node.Children[$part] = [ordered]@{
                Name = $part
                Id = $dirId
                Children = @{}
                Files = @()
            }
        }
        $node = $node.Children[$part]
    }

    $node.Files += $file
}

$componentIds = New-Object System.Collections.Generic.List[string]
$sb = New-Object System.Text.StringBuilder

$null = $sb.AppendLine('<?xml version="1.0" encoding="UTF-8"?>')
$null = $sb.AppendLine('<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">')
$null = $sb.AppendLine('  <Fragment>')
$null = $sb.AppendLine('    <DirectoryRef Id="INSTALLFOLDER">')

function Write-Directory {
    param(
        [Parameter(Mandatory = $true)][hashtable]$Node,
        [Parameter(Mandatory = $true)][int]$Indent
    )

    $indentText = " " * $Indent

    foreach ($file in $Node.Files) {
        $componentId = Get-Id -Prefix "CMP_" -Value $file.FullName
        $fileId = Get-Id -Prefix "FIL_" -Value $file.FullName
        $componentIds.Add($componentId) | Out-Null

        $source = Escape-Xml $file.FullName
        $null = $script:sb.AppendLine("$indentText<Component Id=""$componentId"" Guid=""*"">")
        $null = $script:sb.AppendLine("$indentText  <File Id=""$fileId"" Source=""$source"" KeyPath=""yes"" />")
        $null = $script:sb.AppendLine("$indentText</Component>")
    }

    foreach ($child in $Node.Children.Values) {
        $dirName = Escape-Xml $child.Name
        $null = $script:sb.AppendLine("$indentText<Directory Id=""$($child.Id)"" Name=""$dirName"">")
        Write-Directory -Node $child -Indent ($Indent + 2)
        $null = $script:sb.AppendLine("$indentText</Directory>")
    }
}

Write-Directory -Node $root -Indent 6

$null = $sb.AppendLine('    </DirectoryRef>')
$null = $sb.AppendLine('  </Fragment>')
$null = $sb.AppendLine('  <Fragment>')
$null = $sb.AppendLine('    <ComponentGroup Id="PublishComponents">')
foreach ($id in $componentIds) {
    $null = $sb.AppendLine("      <ComponentRef Id=""$id"" />")
}
$null = $sb.AppendLine('    </ComponentGroup>')
$null = $sb.AppendLine('  </Fragment>')
$null = $sb.AppendLine('</Wix>')

$outputDir = Split-Path $OutputPath -Parent
if (-not (Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir | Out-Null
}

$sb.ToString() | Set-Content -Path $OutputPath -Encoding UTF8
