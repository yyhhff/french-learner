@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title ѽѽ���� - HTTPS (手机录音)

REM ============================================================
REM ѽѽ���� HTTPS һ����ڣרΪ手机录音
REM   origin 非 localhost 的 http 页面浏览器不给麦克风；HTTPS 恢复。
REM   证书自签（backend/start_https.py 自动生成，SAN 含当前局域网 IP），
REM   手机首次访问点「高级 → 继续前往」信任即可，无需装 CA。
REM   默认端口 8443，可用 YAYA_HTTPS_PORT 改。
REM   音频链路不变：8443 -> 127.0.0.1:8011 Whisper，不出本机。
REM   ASR 语音服务由后端按需懒启动，本脚本无需单独拉起。
REM ============================================================

set "PY="
if defined YAYA_PYTHON if exist "%YAYA_PYTHON%" (
  "%YAYA_PYTHON%" -c "import fastapi, uvicorn" >nul 2>nul && set "PY=%YAYA_PYTHON%"
)
if not defined PY (
  for /d %%v in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if not defined PY if exist "%%v\python.exe" (
      "%%v\python.exe" -c "import fastapi, uvicorn" >nul 2>nul && set "PY=%%v\python.exe"
    )
  )
)
if not defined PY (
  python -c "import fastapi, uvicorn" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [FAIL] δ���ҵ���� fastapi+uvicorn �� Python����ȷΪ YAYA_PYTHON ָȫ·����
  pause
  exit /b 1
)

echo.
echo ============================================
echo   ѽѽ���� YaYa French - HTTPS 模式
echo ============================================
echo.
echo ʹ˵https 端口启动后端，手机浏览器即可正常使用麦克风。
echo.

cd /d "%~dp0backend"
"%PY%" start_https.py

echo.
echo HTTPS 服务已退出。
pause
