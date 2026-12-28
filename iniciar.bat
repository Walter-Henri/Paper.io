@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM =============================================================================
REM iniciar.bat — Paper.io 2: Edição Brasil
REM -----------------------------------------------------------------------------
REM Verifica se há um Python compatível (3.9 a 3.13); se não houver, instala
REM o Python 3.12 automaticamente (winget ou instalador oficial do python.org).
REM Depois verifica se há atualização do jogo no GitHub e atualiza
REM automaticamente, preservando o progresso do jogador (progresso\,
REM territorio_save.json, a skin personalizada e a .venv); sem internet,
REM segue com a versão local. Por fim, instala as dependências em um
REM ambiente virtual isolado (.venv) e inicia o jogo no Windows.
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

REM ── 2. Verificar atualizações do jogo no GitHub ────────────────────────────
REM A cada execução, compara a versão local (arquivo VERSION) com a do GitHub.
REM Se houver versão nova — ou alteração no repositório, quando há .git —
REM atualiza automaticamente SEM perder o progresso do jogador: progresso\,
REM territorio_save.json, a skin personalizada e a .venv são preservados.
REM Sem internet ou em qualquer falha, avisa e segue com a versão local: a
REM atualização nunca impede de jogar, e acontece no máximo uma vez por
REM execução (após atualizar, o script reinicia uma única vez já na versão
REM nova; a variável PAPERWORLDS_ATUALIZADO é a trava contra loop).
if defined PAPERWORLDS_ATUALIZADO goto :atualizacao_fim
set "GAME_REPO=Walter-Henri/Paper.io"
set "UPDATE_VERSION_URL=https://raw.githubusercontent.com/%GAME_REPO%/main/VERSION"
set "UPDATE_ZIP_URL=https://codeload.github.com/%GAME_REPO%/zip/refs/heads/main"
set "LOCAL_VERSION="
if exist "%SCRIPT_DIR%\VERSION" set /p LOCAL_VERSION=<"%SCRIPT_DIR%\VERSION"
if not defined LOCAL_VERSION set "LOCAL_VERSION=desconhecida"
echo   [-] Verificando atualizações...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { Invoke-WebRequest -Uri '%UPDATE_VERSION_URL%' -OutFile '%TEMP%\paperworlds_remote_version.txt' -UseBasicParsing -TimeoutSec 10 } catch { exit 1 }"
if !errorlevel! neq 0 goto :atualizacao_offline
set "REMOTE_VERSION="
set /p REMOTE_VERSION=<"%TEMP%\paperworlds_remote_version.txt"
del "%TEMP%\paperworlds_remote_version.txt" >nul 2>&1
if not defined REMOTE_VERSION goto :atualizacao_offline
call :comparar_versoes "%LOCAL_VERSION%" "%REMOTE_VERSION%"
if "%VERSION_CMP%"=="1" goto :atualizacao_local_nova
set "HAS_GIT="
if exist "%SCRIPT_DIR%\.git" (
    where git >nul 2>&1
    if !errorlevel! equ 0 set "HAS_GIT=1"
)
if "%VERSION_CMP%"=="0" if not defined HAS_GIT goto :atualizacao_recente
if "%VERSION_CMP%"=="-1" echo   [-] Nova versão %REMOTE_VERSION% encontrada ^(atual: %LOCAL_VERSION%^), atualizando...
if defined HAS_GIT goto :atualizar_via_git
goto :atualizar_via_zip

:atualizar_via_git
set "GIT_TERMINAL_PROMPT=0"
git -C "%SCRIPT_DIR%" rev-parse --abbrev-ref HEAD > "%TEMP%\paperworlds_branch.txt" 2>nul
set "BRANCH_ATUAL="
set /p BRANCH_ATUAL=<"%TEMP%\paperworlds_branch.txt"
del "%TEMP%\paperworlds_branch.txt" >nul 2>&1
if not "%BRANCH_ATUAL%"=="main" goto :atualizacao_falhou_git
git -C "%SCRIPT_DIR%" fetch origin main --quiet >nul 2>&1
if !errorlevel! neq 0 goto :atualizacao_falhou_git
git -C "%SCRIPT_DIR%" rev-parse HEAD > "%TEMP%\paperworlds_head.txt" 2>nul
git -C "%SCRIPT_DIR%" rev-parse origin/main > "%TEMP%\paperworlds_remote_head.txt" 2>nul
set "HEAD_LOCAL="
set "HEAD_REMOTO="
set /p HEAD_LOCAL=<"%TEMP%\paperworlds_head.txt"
set /p HEAD_REMOTO=<"%TEMP%\paperworlds_remote_head.txt"
del "%TEMP%\paperworlds_head.txt" >nul 2>&1
del "%TEMP%\paperworlds_remote_head.txt" >nul 2>&1
if not defined HEAD_REMOTO goto :atualizacao_falhou_git
if "%HEAD_LOCAL%"=="%HEAD_REMOTO%" goto :atualizacao_recente
if "%VERSION_CMP%"=="0" echo   [-] Alterações encontradas no repositório, atualizando...
call :backup_progresso
REM territorio_save.json e a skin espelho são rastreados pelo Git, mas são
REM dado do jogador: voltam ao estado do repositório só para o pull
REM fast-forward não travar neles; o backup restaura logo depois.
git -C "%SCRIPT_DIR%" checkout -- territorio_save.json assets/sprites/players/custom_skin.png >nul 2>&1
git -C "%SCRIPT_DIR%" pull --ff-only origin main --quiet >nul 2>&1
set "PULL_RC=!errorlevel!"
call :restaurar_progresso
if !PULL_RC! neq 0 goto :atualizacao_falhou_git
goto :atualizacao_ok

:atualizar_via_zip
echo   [-] Baixando a atualização do GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { Invoke-WebRequest -Uri '%UPDATE_ZIP_URL%' -OutFile '%TEMP%\paperworlds_update.zip' -UseBasicParsing -TimeoutSec 180 } catch { exit 1 }"
if !errorlevel! neq 0 goto :atualizacao_falhou_zip
if exist "%TEMP%\paperworlds_update" rd /s /q "%TEMP%\paperworlds_update" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Expand-Archive -Path '%TEMP%\paperworlds_update.zip' -DestinationPath '%TEMP%\paperworlds_update' -Force } catch { exit 1 }"
if !errorlevel! neq 0 goto :atualizacao_falhou_zip
if not exist "%TEMP%\paperworlds_update\Paper.io-main\VERSION" goto :atualizacao_falhou_zip
call :backup_progresso
REM Copia por cima sem apagar arquivos locais (.venv excluída; progresso\
REM não está no zip); o backup restaura o dado do jogador por cima.
robocopy "%TEMP%\paperworlds_update\Paper.io-main" "%SCRIPT_DIR%" /E /XD .venv /NFL /NDL /NJH /NJS /NP >nul 2>&1
set "ROBO_RC=!errorlevel!"
call :restaurar_progresso
rd /s /q "%TEMP%\paperworlds_update" >nul 2>&1
del "%TEMP%\paperworlds_update.zip" >nul 2>&1
if !ROBO_RC! geq 8 goto :atualizacao_falhou_zip
goto :atualizacao_ok

:atualizacao_offline
echo   [AVISO] Não foi possível verificar atualizações ^(sem conexão com o GitHub^). Iniciando a versão local ^(%LOCAL_VERSION%^).
goto :atualizacao_fim

:atualizacao_local_nova
echo   [OK] A versão local ^(%LOCAL_VERSION%^) é mais recente que a do GitHub ^(%REMOTE_VERSION%^); seguindo com a local.
goto :atualizacao_fim

:atualizacao_recente
echo   [OK] Você já está na versão mais recente ^(%LOCAL_VERSION%^).
goto :atualizacao_fim

:atualizacao_falhou_git
echo   [AVISO] Não foi possível atualizar automaticamente ^(alterações locais ou atualização não direta^). Seguindo com a versão local ^(%LOCAL_VERSION%^).
goto :atualizacao_fim

:atualizacao_falhou_zip
echo   [AVISO] Não foi possível baixar/aplicar a atualização. Seguindo com a versão local ^(%LOCAL_VERSION%^).
goto :atualizacao_fim

:atualizacao_ok
set "NEW_VERSION=%REMOTE_VERSION%"
if exist "%SCRIPT_DIR%\VERSION" set /p NEW_VERSION=<"%SCRIPT_DIR%\VERSION"
echo   [OK] Jogo atualizado para a versão %NEW_VERSION%.
echo   [-] Reiniciando o script para usar a versão nova...
set "PAPERWORLDS_ATUALIZADO=1"
call "%SCRIPT_DIR%\iniciar.bat" %* & exit /b !errorlevel!

:atualizacao_fim

REM ── 3. Criar / reutilizar ambiente virtual ──────────────────────────────────
REM .venv criada com Python fora da faixa (ex.: 3.14 de uma instalação
REM antiga) não tem wheels de pygame/moderngl: detecta e recria, senão
REM o modo GPU fica "Indisponível" sem explicação nenhuma.
if exist "%VENV_PYTHON%" (
    "%VENV_PYTHON%" -c "import sys; exit(0 if (3, 9) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>&1
    if !errorlevel! neq 0 (
        echo   [AVISO] A .venv existente usa um Python incompativel ^(fora de 3.9 a 3.13^); recriando...
        rd /s /q "%VENV_DIR%" 2>nul
    )
)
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

REM ── 4. Atualizar pip e instalar dependências ────────────────────────────────
echo   [-] Verificando pip e dependências...
"%VENV_PYTHON%" -m pip install --upgrade pip --quiet

if exist "%SCRIPT_DIR%\requirements.txt" (
    "%VENV_PIP%" install -r "%SCRIPT_DIR%\requirements.txt" --quiet
) else (
    "%VENV_PIP%" install "pygame>=2.5.0" "numpy>=1.24.0" "Pillow>=10.0.0" --quiet
)

if !errorlevel! neq 0 (
    REM A lista completa inclui o moderngl (GPU): se ele falhar (sem
    REM rede, sem wheel), o essencial ainda entra e o jogo abre.
    echo   [AVISO] A instalacao completa falhou; instalando o essencial...
    "%VENV_PIP%" install "pygame>=2.5.0" "numpy>=1.24.0" "Pillow>=10.0.0" --quiet
    if !errorlevel! neq 0 (
        echo   [ERRO] Falha ao instalar dependências.
        pause
        exit /b 1
    )
)

REM moderngl (efeitos na placa de vídeo/GPU): instala SEM esconder o
REM erro e REVERIFICA o import depois — pip dizendo "ok" nao garante
REM que o import funciona (DLL/wheel incompativel), e era assim que o
REM modo GPU aparecia "Indisponivel" sem motivo. O Python que importa
REM aqui e o mesmo .venv que roda o jogo logo abaixo.
"%VENV_PYTHON%" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" > "%TEMP%\paperworlds_venv_pyver.txt" 2>nul
set /p VENV_PY_VER=<"%TEMP%\paperworlds_venv_pyver.txt"
del "%TEMP%\paperworlds_venv_pyver.txt" >nul 2>&1
"%VENV_PYTHON%" -c "import moderngl" >nul 2>&1
if !errorlevel! neq 0 (
    echo   [-] Instalando moderngl ^(efeitos na GPU^) no Python !VENV_PY_VER! da .venv...
    "%VENV_PIP%" install "moderngl>=5.8"
    "%VENV_PYTHON%" -c "import moderngl" >nul 2>&1
    if !errorlevel! neq 0 (
        echo   [AVISO] moderngl NAO importou no Python !VENV_PY_VER! ^(%VENV_PYTHON%^).
        echo   [AVISO] O modo GPU fica indisponivel; o erro exato e este:
        "%VENV_PYTHON%" -c "import moderngl"
        echo   [AVISO] O jogo segue normalmente sem o modo GPU.
    ) else (
        echo   [OK] moderngl instalado e importando ^(modo GPU disponivel^).
    )
) else (
    echo   [OK] moderngl ja instalado e importando ^(modo GPU disponivel^).
)

REM ── 5. Verificação final ────────────────────────────────────────────────────
"%VENV_PYTHON%" -c "import pygame, numpy; print(f'  [OK] pygame {pygame.version.ver} | numpy {numpy.__version__}')"
"%VENV_PYTHON%" -c "import moderngl; print(f'  [OK] moderngl {moderngl.__version__} (modo GPU disponivel)')" 2>nul
if !errorlevel! neq 0 echo   [AVISO] moderngl ausente neste Python; modo GPU indisponivel ^(o jogo abre normal^).
if !errorlevel! neq 0 (
    echo   [ERRO] Falha na verificação dos módulos.
    pause
    exit /b 1
)
echo.

REM ── 6. Limpeza opcional de __pycache__ ──────────────────────────────────────
set "CLEAN_CACHE="
set /p "CLEAN_CACHE=  Limpar pastas __pycache__ antes de iniciar? [s/N]: "
if /i "%CLEAN_CACHE%"=="s" (
    for /f "delims=" %%D in ('dir /b /s /ad "__pycache__" 2^>nul ^| findstr /i /v "\\.venv\\"') do (
        if exist "%%D" rd /s /q "%%D" 2>nul
    )
    echo   [OK] Pastas __pycache__ removidas.
)
echo.

REM ── 7. Iniciar o jogo ───────────────────────────────────────────────────────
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

REM ── Sub-rotina: comparar versões "X.Y.Z" (local x remota) ───────────────────
REM Define VERSION_CMP: -1 (local menor), 0 (iguais) ou 1 (local maior).
REM O prefixo "1" nos números evita a leitura octal do set /a (ex.: "08").
:comparar_versoes
set "VERSION_CMP=0"
set "LV1=0"
set "LV2=0"
set "LV3=0"
set "RV1=0"
set "RV2=0"
set "RV3=0"
for /f "tokens=1-3 delims=." %%a in ("%~1") do (
    set "LV1=%%a"
    set "LV2=%%b"
    set "LV3=%%c"
)
for /f "tokens=1-3 delims=." %%a in ("%~2") do (
    set "RV1=%%a"
    set "RV2=%%b"
    set "RV3=%%c"
)
set "LV1N=10"
set "LV2N=10"
set "LV3N=10"
set "RV1N=10"
set "RV2N=10"
set "RV3N=10"
set /a LV1N=1%LV1% 2>nul
set /a LV2N=1%LV2% 2>nul
set /a LV3N=1%LV3% 2>nul
set /a RV1N=1%RV1% 2>nul
set /a RV2N=1%RV2% 2>nul
set /a RV3N=1%RV3% 2>nul
if !LV1N! lss !RV1N! (
    set "VERSION_CMP=-1"
    exit /b 0
)
if !LV1N! gtr !RV1N! (
    set "VERSION_CMP=1"
    exit /b 0
)
if !LV2N! lss !RV2N! (
    set "VERSION_CMP=-1"
    exit /b 0
)
if !LV2N! gtr !RV2N! (
    set "VERSION_CMP=1"
    exit /b 0
)
if !LV3N! lss !RV3N! (
    set "VERSION_CMP=-1"
    exit /b 0
)
if !LV3N! gtr !RV3N! (
    set "VERSION_CMP=1"
    exit /b 0
)
exit /b 0

REM ── Sub-rotina: backup do dado do jogador ────────────────────────────────────
REM Copia progresso\, territorio_save.json e a skin personalizada para uma
REM pasta temporária, para a atualização nunca sobrescrever o progresso.
:backup_progresso
set "BACKUP_DIR=%TEMP%\paperworlds_backup_progresso"
if exist "%BACKUP_DIR%" rd /s /q "%BACKUP_DIR%" >nul 2>&1
mkdir "%BACKUP_DIR%" >nul 2>&1
if exist "%SCRIPT_DIR%\progresso" robocopy "%SCRIPT_DIR%\progresso" "%BACKUP_DIR%\progresso" /E /NFL /NDL /NJH /NJS /NP >nul 2>&1
if exist "%SCRIPT_DIR%\territorio_save.json" copy /y "%SCRIPT_DIR%\territorio_save.json" "%BACKUP_DIR%\territorio_save.json" >nul 2>&1
if exist "%SCRIPT_DIR%\assets\sprites\players\custom_skin.png" (
    mkdir "%BACKUP_DIR%\assets\sprites\players" >nul 2>&1
    copy /y "%SCRIPT_DIR%\assets\sprites\players\custom_skin.png" "%BACKUP_DIR%\assets\sprites\players\custom_skin.png" >nul 2>&1
)
exit /b 0

REM ── Sub-rotina: restaurar o dado do jogador ──────────────────────────────────
:restaurar_progresso
if exist "%BACKUP_DIR%\progresso" robocopy "%BACKUP_DIR%\progresso" "%SCRIPT_DIR%\progresso" /E /NFL /NDL /NJH /NJS /NP >nul 2>&1
if exist "%BACKUP_DIR%\territorio_save.json" copy /y "%BACKUP_DIR%\territorio_save.json" "%SCRIPT_DIR%\territorio_save.json" >nul 2>&1
if exist "%BACKUP_DIR%\assets\sprites\players\custom_skin.png" copy /y "%BACKUP_DIR%\assets\sprites\players\custom_skin.png" "%SCRIPT_DIR%\assets\sprites\players\custom_skin.png" >nul 2>&1
if exist "%BACKUP_DIR%" rd /s /q "%BACKUP_DIR%" >nul 2>&1
exit /b 0
