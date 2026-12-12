@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM =============================================================================
REM iniciar.bat — Paper.io 2: Edição Brasil
REM -----------------------------------------------------------------------------
REM Verifica se há um Python compatível (3.9 a 3.13); se não houver, instala
REM o Python 3.12 automaticamente (winget ou instalador oficial do python.org).
REM Depois instala as dependências em um ambiente virtual isolado (.venv) e
REM inicia o jogo no Windows.
REM =============================================================================

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "VENV_PIP=%VENV_DIR%\Scripts\pip.exe"

echo.
echo   Paper.io 2 — Edição Brasil
echo   ----------------------------------------
echo.

REM ── 1. Localizar Python compatível (3.9 a 3.13) ────────────────────────────
REM Aceita qualquer Python já instalado dentro da faixa compatível com as
REM dependências (pygame/numpy/Pillow têm wheels até o 3.13; um Python mais
REM novo quebraria no pip install, então conta como incompatível). O stub da
REM Microsoft Store (o "python" que só abre a loja) é rejeitado sozinho: ele
REM não executa o teste de versão da sub-rotina e retorna código de erro.
set "PYTHON_CMD="
set "PY_INSTALLED="
call :localizar_python

if not defined PYTHON_CMD (
    echo   [AVISO] Python compatível ^(3.9 a 3.13^) não encontrado neste computador.
    echo   [-] Instalando o Python 3.12 automaticamente...
    echo.
    set "PY_INSTALLED=1"

    REM Tentativa 1: winget (gerenciador oficial da Microsoft), se existir.
    where winget >nul 2>&1
    if !errorlevel! equ 0 (
        echo   [-] Instalando via winget ^(Python.Python.3.12^)...
        winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements --scope user
        if !errorlevel! neq 0 echo   [AVISO] O winget não concluiu a instalação; tentando o instalador oficial...
        call :localizar_python
    )

    REM Tentativa 2: instalador oficial do python.org.
    if not defined PYTHON_CMD (
        set "PY_INSTALLER=%TEMP%\python-3.12.8-amd64.exe"
        set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
        if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" (
            set "PY_INSTALLER=%TEMP%\python-3.12.8-arm64.exe"
            set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8-arm64.exe"
        )
        if /i "%PROCESSOR_ARCHITECTURE%"=="x86" (
            set "PY_INSTALLER=%TEMP%\python-3.12.8.exe"
            set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8.exe"
        )
        echo   [-] Baixando o instalador oficial do Python 3.12 ^(python.org^)...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { Invoke-WebRequest -Uri '!PY_URL!' -OutFile '!PY_INSTALLER!' -UseBasicParsing } catch { exit 1 }"
        if !errorlevel! neq 0 (
            echo.
            echo   [ERRO] Falha ao baixar o instalador do Python. Verifique sua conexão com a internet.
            echo   Você também pode instalar manualmente em: https://www.python.org/downloads/
            pause
            exit /b 1
        )
        echo   [-] Instalando o Python 3.12 ^(só para o seu usuário, sem precisar de administrador^)...
        start /wait "" "!PY_INSTALLER!" /passive InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1
        set "PY_INST_RC=!errorlevel!"
        del "!PY_INSTALLER!" >nul 2>&1
        if !PY_INST_RC! neq 0 echo   [AVISO] O instalador retornou o código !PY_INST_RC!.
        call :localizar_python
    )
)

if not defined PYTHON_CMD (
    echo.
    echo   [ERRO] Não foi possível instalar um Python compatível ^(3.9 a 3.13^) automaticamente.
    echo   Instale manualmente em: https://www.python.org/downloads/
    echo   Durante a instalação, marque a opção "Add python.exe to PATH" e rode este script de novo.
    pause
    exit /b 1
)

REM A versão vai para um arquivo temporário porque PYTHON_CMD pode ser um
REM caminho entre aspas (logo após instalar), o que quebraria o for /f.
%PYTHON_CMD% -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" > "%TEMP%\paperworlds_pyver.txt" 2>nul
set /p PY_VER=<"%TEMP%\paperworlds_pyver.txt"
del "%TEMP%\paperworlds_pyver.txt" >nul 2>&1
if defined PY_INSTALLED (
    echo   [OK] Python %PY_VER% instalado e pronto ^(%PYTHON_CMD%^)
) else (
    echo   [OK] Python %PY_VER% encontrado ^(%PYTHON_CMD%^)
)

REM ── 2. Criar / reutilizar ambiente virtual ──────────────────────────────────
if not exist "%VENV_PYTHON%" (
    echo   [-] Criando ambiente virtual em .venv\ ...
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if !errorlevel! neq 0 (
        echo   [ERRO] Falha ao criar o ambiente virtual.
        pause
        exit /b 1
    )
    echo   [OK] Ambiente virtual criado.
) else (
    echo   [OK] Ambiente virtual existente em .venv\
)

REM ── 3. Atualizar pip e instalar dependências ────────────────────────────────
echo   [-] Verificando pip e dependências...
"%VENV_PYTHON%" -m pip install --upgrade pip --quiet

if exist "%SCRIPT_DIR%\requirements.txt" (
    "%VENV_PIP%" install -r "%SCRIPT_DIR%\requirements.txt" --quiet
) else (
    "%VENV_PIP%" install "pygame>=2.5.0" "numpy>=1.24.0" --quiet
)

if !errorlevel! neq 0 (
    echo   [ERRO] Falha ao instalar dependências.
    pause
    exit /b 1
)

REM ── 4. Verificação final ────────────────────────────────────────────────────
"%VENV_PYTHON%" -c "import pygame, numpy; print(f'  [OK] pygame {pygame.version.ver} | numpy {numpy.__version__}')"
if !errorlevel! neq 0 (
    echo   [ERRO] Falha na verificação dos módulos.
    pause
    exit /b 1
)
echo.

REM ── 5. Limpeza opcional de __pycache__ ──────────────────────────────────────
set "CLEAN_CACHE="
set /p "CLEAN_CACHE=  Limpar pastas __pycache__ antes de iniciar? [s/N]: "
if /i "%CLEAN_CACHE%"=="s" (
    for /f "delims=" %%D in ('dir /b /s /ad "__pycache__" 2^>nul ^| findstr /i /v "\\.venv\\"') do (
        if exist "%%D" rd /s /q "%%D" 2>nul
    )
    echo   [OK] Pastas __pycache__ removidas.
)
echo.

REM ── 6. Iniciar o jogo ───────────────────────────────────────────────────────
echo   Iniciando Paper.io 2 — Edição Brasil...
echo   (feche a janela do jogo ou pressione ESC - Sair para encerrar)
echo.

"%VENV_PYTHON%" "%SCRIPT_DIR%\main.py"
if !errorlevel! neq 0 (
    echo.
    echo   [ERRO] O jogo encerrou com erro (codigo !errorlevel!).
    pause
)
endlocal

goto :eof

REM ── Sub-rotina: localizar um Python compatível ──────────────────────────────
REM Procura, nesta ordem: py launcher (3.12, 3.11, 3.10, 3.9, 3.13, qualquer
REM 3.x), python e python3 no PATH e, por fim, o caminho padrão de instalação
REM do Python 3.12 — útil logo após instalar, quando o PATH desta janela ainda
REM não foi atualizado. Define PYTHON_CMD se encontrar; senão, deixa vazio.
:localizar_python
set "PYTHON_CMD="
for %%C in ("py -3.12" "py -3.11" "py -3.10" "py -3.9" "py -3.13" "py -3" "python" "python3") do (
    if not defined PYTHON_CMD (
        %%~C -c "import sys; exit(0 if (3, 9) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>&1
        if !errorlevel! equ 0 (
            set "PYTHON_CMD=%%~C"
        )
    )
)
if not defined PYTHON_CMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYTHON_CMD if exist "%ProgramFiles%\Python312\python.exe" set PYTHON_CMD="%ProgramFiles%\Python312\python.exe"
if not defined PYTHON_CMD if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3.12
if defined PYTHON_CMD (
    %PYTHON_CMD% -c "import sys; exit(0 if (3, 9) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>&1
    if !errorlevel! neq 0 set "PYTHON_CMD="
)
exit /b 0
