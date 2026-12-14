# 打成单文件 exe：dist\DeskPet.exe
# 用法：powershell -ExecutionPolicy Bypass -File tools\build_exe.ps1
#        加 -Onedir 出一个文件夹版（启动更快、便于替换素材）
param(
    [switch]$Onedir
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# 用装了 PyInstaller 的那个 Python 打。
# 注意别用 PATH 里的 python：某些环境（沙箱 / 商店版）会先命中一个没装包的，
# 这里按「用户装的 Python 3.12/3.13 → PATH」的顺序找，找不到再报错。
$cands = @(
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
)
$py = $cands | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $py) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $py = $cmd.Source }
}
if (-not (Test-Path $py)) { throw "没找到 python.exe：$py" }

& $py -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) { throw "没装 PyInstaller：先跑 $py -m pip install pyinstaller" }

$mode = if ($Onedir) { "--onedir" } else { "--onefile" }
$pyArgs = @(
    "-m", "PyInstaller", "--noconfirm", "--clean", $mode, "--windowed",
    "--name", "DeskPet", "--add-data", "assets;assets", "main.py"
)
Write-Host "打包中（首次约 1 分钟）…"
& $py @pyArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败，看上面的日志" }

$out = Join-Path $root "dist\DeskPet.exe"
if (-not (Test-Path $out)) { throw "没生成 $out" }
$mb = [math]::Round((Get-Item $out).Length / 1MB, 1)
Write-Host "完成：$out（$mb MB）"
Write-Host "启动方式：双击 dist\DeskPet.exe，或双击 启动向导桌宠.vbs（它会优先找 exe）"
