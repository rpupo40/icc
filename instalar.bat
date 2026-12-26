@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   CORTES VIRAIS - instalacao das dependencias
echo ============================================================
echo.

rem --- 1. localizar um Python 3.10+ do sistema (precisa ser o oficial python.org)
set "PYEXE="
for %%P in (py.exe) do if not defined PYEXE if exist "%%~$PATH:P" (
  py -3 -c "import sys" >nul 2>&1 && set "PYEXE=py -3"
)
if not defined PYEXE (
  python -c "import sys; print(sys.version)" >nul 2>&1 && set "PYEXE=python"
)
if not defined PYEXE (
  echo [ERRO] Python nao encontrado.
  echo.
  echo Instale o Python 3.11 ou superior em https://www.python.org/downloads/
  echo IMPORTANTE: marque a opcao "Add python.exe to PATH" durante a instalacao.
  echo.
  pause
  exit /b 1
)
echo Python encontrado: %PYEXE%
echo.

rem --- 2. criar o ambiente isolado (.venv) - nao mexe no Python do sistema
rem     IMPORTANTE: use "python -m venv" (nunca "uv venv"). Nesta maquina o Smart App
rem     Control bloqueia o launcher nao assinado que o uv cria dentro do .venv
rem     (erro 4551: "Uma politica de Controle de Aplicativo bloqueou este arquivo").
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -V >nul 2>&1 || (
    echo [AVISO] O ambiente .venv existe mas nao executa ^(provavelmente criado com "uv venv"^).
    echo         Recriando do zero com "python -m venv"...
    rmdir /s /q .venv
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo Criando ambiente isolado em .venv ...
  %PYEXE% -m venv .venv || (echo [ERRO] falha ao criar o ambiente & pause & exit /b 1)
)

rem --- 3. instalar as bibliotecas
echo Baixando as bibliotecas (yt-dlp, faster-whisper, numpy)...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || (
  echo [ERRO] falha ao instalar as bibliotecas. Verifique sua conexao.
  pause
  exit /b 1
)

rem --- 3b. aceleracao por placa de video (opcional) ---
rem Estas bibliotecas NAO estao no requirements.txt de proposito: sao ~1,5 GB e so
rem servem para placas NVIDIA. Sem elas o programa funciona, apenas transcreve na CPU.
rem Sem esta etapa, um ambiente recriado perde a aceleracao sem ninguem notar.
where nvidia-smi >nul 2>&1
if errorlevel 1 (
  echo Nenhuma placa NVIDIA detectada: a transcricao vai rodar na CPU.
) else (
  echo Placa NVIDIA detectada. Instalando a aceleracao por GPU ^(pode demorar^)...
  ".venv\Scripts\python.exe" -m pip install --quiet nvidia-cublas-cu12 nvidia-cudnn-cu12 || (
    echo [AVISO] Nao consegui instalar a aceleracao por GPU. O programa funciona sem ela,
    echo         so transcreve mais devagar. Para tentar de novo mais tarde:
    echo         .venv\Scripts\python.exe -m pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
  )
)

rem --- 4. checar o FFmpeg
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo.
  echo [ATENCAO] O FFmpeg nao foi encontrado no PATH.
  echo Baixe a versao "full" em https://www.gyan.dev/ffmpeg/builds/
  echo e copie ffmpeg.exe e ffprobe.exe para a pasta "bin" deste programa,
  echo ou instale pelo winget:  winget install Gyan.FFmpeg
  echo.
) else (
  echo FFmpeg OK.
)

echo.
echo ============================================================
echo   Instalacao concluida! Abra o programa pelo arquivo:
echo   "Cortes Virais.bat"
echo ============================================================
pause
