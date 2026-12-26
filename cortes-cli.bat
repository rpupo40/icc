@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "LOG=%~dp0log-atalho.txt"
echo [%date% %time%] atalho (linha de comando) iniciado (cwd=%CD%) >> "%LOG%"

".venv\Scripts\python.exe" -V >nul 2>&1
if errorlevel 1 (
  echo Preparando o ambiente do programa...
  call instalar.bat
)
".venv\Scripts\python.exe" -V >nul 2>&1
if errorlevel 1 (
  echo.
  echo [ERRO] Nao consegui executar ".venv\Scripts\python.exe".
  echo Apague a pasta ".venv" e abra este atalho novamente.
  echo.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" "cortes.py" %*
echo.
pause
