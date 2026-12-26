@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "LOG=%~dp0log-atalho.txt"
rem Usa SEMPRE os utilitarios do Windows (System32): se houver Git/MSYS no PATH,
rem "find" ou "ping" de outra origem estragam as verificacoes abaixo.
set "SYS=%SystemRoot%\System32"
echo [%date% %time%] atalho iniciado (cwd=%CD%) >> "%LOG%"

rem 1) O ambiente existe E executa? (um .venv criado com "uv venv" fica bloqueado
rem    pelo Smart App Control e responde "Permission denied")
".venv\Scripts\python.exe" -V >nul 2>&1
if errorlevel 1 (
  echo [%date% %time%] ambiente ausente ou bloqueado; chamando instalar.bat >> "%LOG%"
  echo Preparando o ambiente do programa...
  call instalar.bat
)
".venv\Scripts\python.exe" -V >nul 2>&1
if errorlevel 1 goto :falhou

rem 2) Abre a janela (sem console: pythonw)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app.py"
echo [%date% %time%] start enviado >> "%LOG%"

rem 3) Espera o programa subir e confere se ficou de pe
"%SYS%\ping.exe" -n 5 127.0.0.1 >nul
"%SYS%\tasklist.exe" /FI "IMAGENAME eq pythonw.exe" /NH 2>nul | "%SYS%\find.exe" /I "pythonw.exe" >nul
if not errorlevel 1 (
  echo [%date% %time%] janela em execucao >> "%LOG%"
  exit /b 0
)

:falhou
echo.
echo ==================================================================
echo    A janela do programa nao abriu.
echo ==================================================================
if exist "%~dp0log-app.txt" (
  echo.
  echo --- detalhes tecnicos ---
  type "%~dp0log-app.txt"
  echo --- fim dos detalhes ---
)
echo.
echo Registro do atalho: %LOG%
echo Se nao souber resolver, envie o conteudo desses arquivos para quem instalou.
echo.
pause
