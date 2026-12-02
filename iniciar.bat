@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM =============================================================================
REM iniciar.bat — Paper.io 2: Edição Brasil
REM -----------------------------------------------------------------------------
REM Instala as dependências em um ambiente virtual Python isolado (.venv) e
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

REM ── 1. Localizar Python 3.9+ ────────────────────────────────────────────────
set "PYTHON_CMD="
for %%C in ("py -3" "python" "python3") do (
    if not defined PYTHON_CMD (
        %%~C -c "import sys; exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
        if !errorlevel! equ 0 (
            set "PYTHON_CMD=%%~C"
        )
    )
)

if not defined PYTHON_CMD (
    echo   [ERRO] Python 3.9+ não encontrado no PATH.
    echo   Instale em: https://www.python.org/downloads/
    pause
    exit /b 1
)

for /f "delims=" %%V in ('%PYTHON_CMD% -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"') do set "PY_VER=%%V"
echo   [OK] Python %PY_VER% encontrado (%PYTHON_CMD%)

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
