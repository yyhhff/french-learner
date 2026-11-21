@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title 呀呀法语 - 一键停止

REM ============================================================
REM 呀呀法语 一键停止脚本（TASK-0090 C1，配合 start.bat 使用）
REM 行为：
REM   1) 后端：扫描 8000-8019（跳过 8011 语音端口），仅当监听进程的
REM      命令行含 app:app（呀呀 uvicorn 后端）时才结束
REM   2) 语音：扫描 8011，仅当命令行含 asr_service 时才结束
REM   3) 兜底：关闭残留的 YaYa-Backend / YaYa-ASR 命令行窗口
REM 端口被其他程序占用时只提示不处理，绝不误杀无关进程。
REM ============================================================

set "KILLED=0"

echo.
echo 正在停止呀呀法语服务 ...

REM ---------- 后端 8000-8019（跳过 8011 语音端口） ----------
for /l %%i in (8000,1,8019) do (
  if not "%%i"=="8011" call :kill_on_port %%i "app:app" "后端"
)

REM ---------- 语音服务 8011 ----------
call :kill_on_port 8011 "asr_service" "语音"

REM ---------- 兜底：残留的 cmd 窗口（服务进程已由上面按端口处理） ----------
REM /t 连带结束子进程树，覆盖窗口内残留的孤儿进程
taskkill /f /t /fi "WINDOWTITLE eq YaYa-Backend*" >nul 2>nul
taskkill /f /t /fi "WINDOWTITLE eq YaYa-ASR*" >nul 2>nul

echo.
if "%KILLED%"=="0" (
  echo 当前没有呀呀法语服务在运行。
) else (
  echo 已全部停止。
)
echo.
pause
exit /b 0

:kill_on_port
REM %1=端口 %2=命令行特征（findstr 关键字） %3=服务名
REM 只结束命令行匹配的进程；读不到命令行或特征不符则跳过（防误杀）
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%1 .*LISTENING"') do (
  set "CL="
  for /f "usebackq delims=" %%c in (`powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter 'ProcessId=%%p').CommandLine"`) do set "CL=%%c"
  if "!CL!"=="" (
    echo   [SKIP] 端口 %1 的进程 %%p 无法读取命令行，跳过不处理
  ) else (
    echo !CL! | findstr /i "%~2" >nul 2>nul
    if errorlevel 1 (
      echo   [SKIP] 端口 %1 被其他程序占用（PID %%p），未处理
    ) else (
      taskkill /f /pid %%p >nul 2>nul
      echo   [OK] %~3 服务已停止（端口 %1，PID %%p）
      set /a KILLED+=1
    )
  )
)
exit /b 0
