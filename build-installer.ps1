$ErrorActionPreference = "Stop"

dotnet publish .\Radiator.SensorService\Radiator.SensorService.csproj -c Release -r win-x64 --self-contained true
dotnet publish .\Radiator.SensorService.Tray\Radiator.SensorService.Tray.csproj -c Release -r win-x64 --self-contained true

$trayPublish = ".\\Radiator.SensorService.Tray\\bin\\Release\\net8.0-windows\\win-x64\\publish"
$trayTarget = ".\\Radiator.SensorService\\bin\\Release\\net8.0\\win-x64\\publish\\Tray"
New-Item -ItemType Directory -Path $trayTarget -Force | Out-Null
Copy-Item -Path (Join-Path $trayPublish "*") -Destination $trayTarget -Recurse -Force

.\Radiator.SensorService.Installer\Generate-PublishFiles.ps1 -PublishDir .\Radiator.SensorService\bin\Release\net8.0\win-x64\publish -OutputPath .\Radiator.SensorService.Installer\PublishFiles.wxs
dotnet build .\Radiator.SensorService.Installer\Radiator.SensorService.Installer.wixproj -c Release
