@echo off
rem Diagnostico: registra cada passo do atalho num arquivo, para ver onde para.
cd /d "%~dp0"
set LOG=%~dp0diagnostico-atalho.txt
echo [%date% %time%] inicio do atalho > "%LOG%"

".venv\Scripts\python.exe" -V >> "%LOG%" 2>&1
echo [%date% %time%] python.exe respondeu com errorlevel %errorlevel% >> "%LOG%"

if exist ".venv\Scripts\pythonw.exe" (
  echo [%date% %time%] pythonw existe, iniciando a janela >> "%LOG%"
  start "" ".venv\Scripts\pythonw.exe" "app.py"
  echo [%date% %time%] start retornou errorlevel %errorlevel% >> "%LOG%"
) else (
  echo [%date% %time%] pythonw NAO existe >> "%LOG%"
  start "" ".venv\Scripts\python.exe" "app.py"
)

echo [%date% %time%] fim do atalho >> "%LOG%"
