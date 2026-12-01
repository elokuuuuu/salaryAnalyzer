@echo off
rem One-click build wrapper: runs build.ps1 (must stay ASCII-only, cmd parses ANSI).
setlocal
chcp 65001 >nul
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
if errorlevel 1 goto fail

echo.
echo [OK] dist\SalaryInsight\SalaryInsight.exe
pause
exit /b 0

:fail
echo.
echo [FAIL] see build\*.err.log
pause
exit /b 1
