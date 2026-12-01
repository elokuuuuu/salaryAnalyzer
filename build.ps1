# 一键打包：生成 dist\SalaryInsight\SalaryInsight.exe
# 用法：在项目根目录执行  powershell -ExecutionPolicy Bypass -File .\build.ps1
# 注意：本文件必须保存为 UTF-8 with BOM，否则 Windows PowerShell 5.1 会把中文读成乱码。
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$pi = Join-Path $PSScriptRoot '.venv\Scripts\pyinstaller.exe'
$spec = Join-Path $PSScriptRoot 'SalaryInsight.spec'
$dist = Join-Path $PSScriptRoot 'dist\SalaryInsight'

if (-not (Test-Path -LiteralPath $py)) { throw "找不到虚拟环境：$py" }

# 原生程序输出走 stderr 时，$ErrorActionPreference='Stop' 会误判为异常，统一用 Start-Process 调用。
# PyInstaller 会往 stderr 打“不建议以管理员运行”的弃用提示，因此输出统一重定向到日志文件。
function Invoke-Native([string]$exe, [string[]]$argv, [string]$logName) {
    $logDir = Join-Path $PSScriptRoot 'build'
    if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
    $out = Join-Path $logDir "$logName.out.log"
    $err = Join-Path $logDir "$logName.err.log"
    $p = Start-Process -FilePath $exe -ArgumentList $argv -NoNewWindow -PassThru -Wait `
        -RedirectStandardOutput $out -RedirectStandardError $err
    if ($p.ExitCode -ne 0) {
        Write-Host "---- $logName stderr ----"
        if (Test-Path -LiteralPath $err) { Get-Content -LiteralPath $err -Tail 30 | Write-Host }
        throw ("{0} 退出码 {1}" -f (Split-Path $exe -Leaf), $p.ExitCode)
    }
}

if (-not (Test-Path -LiteralPath $pi)) {
    Write-Host '未安装 PyInstaller，正在安装...'
    Invoke-Native $py @('-m', 'pip', 'install', '--upgrade', 'pyinstaller')
}

if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'app.ico'))) {
    Write-Host '生成图标 app.ico ...'
    Invoke-Native $py @((Join-Path $PSScriptRoot 'tools\make_icon.py'))
}

# msedgedriver.exe 被 .gitignore 排除（20MB 二进制），换机器克隆后需自己放回根目录
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'msedgedriver.exe'))) {
    Write-Warning '缺少 msedgedriver.exe：exe 仍可打包，但 Selenium 抓取会退化到自动下载驱动。'
}

Write-Host '开始打包（首次约 1-3 分钟）...'
Invoke-Native $pi @('--noconfirm', '--clean', '--log-level', 'WARN', $spec)

$exe = Join-Path $dist 'SalaryInsight.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "打包失败：未生成 $exe" }

$size = (Get-ChildItem -LiteralPath $dist -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("打包完成：{0}（{1:N0} MB）" -f $exe, $size)
Write-Host '自检命令：dist\SalaryInsight\SalaryInsight.exe --selftest'
