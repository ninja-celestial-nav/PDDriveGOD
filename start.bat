@echo off
chcp 65001 >nul
setlocal
REM PB Drive AI 一鍵啟動（Windows）
REM   start.bat        開發模式：後端 :8000 + 前端 :5173（各開一個視窗）
REM   start.bat prod   單一埠模式：build 前端後由後端在 :8000 提供
REM   start.bat public 公開模式：同 prod，再用 Cloudflare Tunnel 產生公開網址（需設定存取密碼）
cd /d "%~dp0"
set "ROOT=%cd%"
set "MODE=%~1"
if "%MODE%"=="" set "MODE=dev"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>nul
if errorlevel 1 (
  echo [X] 需要 Python 3.10 以上，請至 https://www.python.org/downloads/ 安裝（勾選 Add to PATH）
  pause & exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo [X] 找不到 Node.js / npm，請至 https://nodejs.org/ 安裝 Node 18+
  pause & exit /b 1
)

set "VENV=%ROOT%\backend\.venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo [*] 建立 Python 虛擬環境...
  %PY% -m venv "%VENV%"
)
set "VPY=%VENV%\Scripts\python.exe"
if not exist "%VENV%\.req-installed" (
  echo [*] 安裝後端依賴（首次安裝 PyTorch 需要數分鐘）...
  "%VPY%" -m pip install --upgrade pip
  "%VPY%" -m pip install -r "%ROOT%\backend\requirements.txt" || (pause & exit /b 1)
  echo ok> "%VENV%\.req-installed"
)
if not exist "%ROOT%\frontend\node_modules" (
  echo [*] 安裝前端依賴...
  pushd "%ROOT%\frontend" & call npm install & popd
)

if /i "%MODE%"=="public" goto public
if /i "%MODE%"=="prod" (
  pushd "%ROOT%\frontend" & call npm run build & popd
  start "" "http://127.0.0.1:8000"
  pushd "%ROOT%\backend"
  "%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  popd
  exit /b 0
)

echo [*] 啟動後端 http://127.0.0.1:8000
start "PB Drive AI - Backend" cmd /k "cd /d "%ROOT%\backend" && "%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
echo [*] 啟動前端 http://127.0.0.1:5173
start "PB Drive AI - Frontend" cmd /k "cd /d "%ROOT%\frontend" && npm run dev -- --host 127.0.0.1 --port 5173"
timeout /t 5 /nobreak >nul
start "" "http://127.0.0.1:5173"
echo [OK] 已啟動。關閉兩個服務視窗即可結束。
endlocal
exit /b 0

:public
set "PWFILE=%ROOT%\backend\data\.access_password"
if not defined PBD_ACCESS_PASSWORD if exist "%PWFILE%" (
  set /p PBD_ACCESS_PASSWORD=<"%PWFILE%"
  echo [*] 使用上次設定的存取密碼（要更換請刪除 backend\data\.access_password）
)
:askpw
if not defined PBD_ACCESS_PASSWORD (
  set /p PBD_ACCESS_PASSWORD=[?] 設定網站存取密碼（別人用這組密碼登入）：
  goto askpw
)
if not exist "%ROOT%\backend\data" mkdir "%ROOT%\backend\data"
if not exist "%PWFILE%" (<nul set /p "=%PBD_ACCESS_PASSWORD%"> "%PWFILE%")

set "CF=cloudflared"
where cloudflared >nul 2>nul
if errorlevel 1 (
  set "CF=%ROOT%\backend\models\bin\cloudflared.exe"
  if not exist "%ROOT%\backend\models\bin\cloudflared.exe" (
    echo [*] 下載 cloudflared...
    if not exist "%ROOT%\backend\models\bin" mkdir "%ROOT%\backend\models\bin"
    curl -fsSL -o "%ROOT%\backend\models\bin\cloudflared.exe" https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe || (echo [X] 下載失敗 & pause & exit /b 1)
  )
)

pushd "%ROOT%\frontend" & call npm run build & popd
start "PB Drive AI - Server" cmd /k "cd /d "%ROOT%\backend" && "%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
echo.
echo [*] 建立公開網址中，請在下方找 https://xxxx.trycloudflare.com 那一行（每次啟動都不同）
echo     電腦要保持開機、兩個視窗都不要關。關閉視窗即可結束。
echo.
"%CF%" tunnel --no-autoupdate --url http://127.0.0.1:8000
endlocal
