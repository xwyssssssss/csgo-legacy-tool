[CmdletBinding()]
param(
    [switch]$NoDeploy
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$base = Split-Path -Parent $root
$dist = Join-Path $root 'dist'
$work = Join-Path $root 'build'
$spec = Join-Path $root 'csgo_game.spec'
$env:PYTHONPYCACHEPREFIX = Join-Path $root '.cache\pycache'

function Invoke-Native {
    param([scriptblock]$Block, [string]$FailMessage)
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Block 2>&1 } finally { $ErrorActionPreference = $old }
    if ($LASTEXITCODE -ne 0 -and $FailMessage) { throw "$FailMessage (exit=$LASTEXITCODE)" }
}

Get-Process csgo_game -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 300

Write-Host "`n=== PyInstaller 打包 csgo_game ===" -ForegroundColor Cyan
Push-Location $root
try {
    Invoke-Native { python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work $spec } "打包失败" |
        Select-String -Pattern 'ERROR|error:|Build complete|completed successfully' |
        ForEach-Object { "    $_" }
} finally { Pop-Location }

$exe = Join-Path $dist 'csgo_game.exe'
if (-not (Test-Path $exe)) { throw "未生成 exe: $exe" }

Write-Host "`n=== exe 自检 ===" -ForegroundColor Cyan
$result = Invoke-Native { & $exe --selftest } "exe 自检失败"
$result | ForEach-Object { "    $_" }

if (-not $NoDeploy) {
    $target = Join-Path $base 'csgo_game.exe'
    Copy-Item $exe $target -Force
    Write-Host "`n已部署: $target" -ForegroundColor Green
    Write-Host ("大小: {0:N0} 字节" -f (Get-Item $target).Length) -ForegroundColor Green
}

Write-Host "`n完成。运行前请确认 csgo_gc 与 SourceMod 插件已安装在 csgo\ 下。" -ForegroundColor Yellow