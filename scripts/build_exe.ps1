param(
  [switch]$Clean,
  [string]$DistPath = ".\dist"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($Clean) {
  Remove-Item -Recurse -Force ".\build", $DistPath -ErrorAction SilentlyContinue
}

python -m pip install -r .\requirements.txt pyinstaller
python -m PyInstaller .\CopyTraderAgent.spec --clean --noconfirm --distpath $DistPath

if (Test-Path ".\copy_trader_config.json") {
  Copy-Item ".\copy_trader_config.json" (Join-Path $DistPath "copy_trader_config.json") -Force
}

Write-Host ""
Write-Host "Built: $root\$DistPath\CopyTraderAgent.exe"
