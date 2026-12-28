#!/usr/bin/env bash
# =============================================================================
# iniciar.sh — Paper.io 2: Edição Brasil
# -----------------------------------------------------------------------------
# Instala as dependências em um ambiente virtual Python isolado e inicia o jogo.
# Compatível com Linux (Ubuntu 20.04+ e derivados, Fedora, Arch) e macOS.
#
# Uso:
#   chmod +x iniciar.sh   # (apenas na primeira vez)
#   ./iniciar.sh
#
# O que este script faz:
#   1. Verifica se há um Python compatível (3.9 a 3.13); se não houver,
#      instala automaticamente (apt/dnf/pacman no Linux, Homebrew no macOS),
#      avisando antes que a senha sudo será solicitada (Linux)
#   2. Verifica se há atualização do jogo no GitHub e atualiza
#      automaticamente, preservando o progresso do jogador (progresso/,
#      territorio_save.json, skin personalizada e .venv); sem internet,
#      segue com a versão local
#   3. Instala python3-venv se necessário (via apt)
#   4. Cria/reutiliza o ambiente virtual .venv/ na raiz do projeto
#   5. Instala pygame e numpy dentro do venv
#   6. Inicia o jogo
# =============================================================================

set -euo pipefail

# ── Cores para output ─────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'   # reset

# ── Diretório do script (funciona de qualquer CWD) ────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/.venv"
PYTHON_MIN_MAJOR=3
PYTHON_MIN_MINOR=9
PYTHON_MAX_MAJOR=3
PYTHON_MAX_MINOR=13
PYTHON_TARGET="3.12"

echo ""
echo -e "${BOLD}${CYAN}  Paper.io 2 — Edição Brasil${NC}"
echo -e "${CYAN}  ────────────────────────────────────────${NC}"
echo ""

# ── 1. Localizar Python compatível (instala se faltar) ────────────────────────
# Faixa compatível: 3.9 a 3.13 (pygame/numpy/Pillow têm wheels até o 3.13;
# um Python mais novo que isso quebraria no pip install, então conta como
# incompatível e o script instala uma versão compatível ao lado).
find_python() {
    for cmd in python3.12 python3.11 python3.10 python3.9 python3.13 python3; do
        if command -v "$cmd" &>/dev/null; then
            if "$cmd" -c "import sys; exit(0 if ($PYTHON_MIN_MAJOR, $PYTHON_MIN_MINOR) <= sys.version_info[:2] <= ($PYTHON_MAX_MAJOR, $PYTHON_MAX_MINOR) else 1)" &>/dev/null; then
                echo "$cmd"
                return 0
            fi
        fi
    done
    return 1
}

# Instala um Python compatível pelo gerenciador de pacotes oficial do sistema.
# Encerra o script com erro (código != 0) se a instalação falhar.
install_python() {
    local os
    os="$(uname -s)"
    echo -e "${RED}  ✗ Python compatível ($PYTHON_MIN_MAJOR.$PYTHON_MIN_MINOR a $PYTHON_MAX_MAJOR.$PYTHON_MAX_MINOR) não encontrado neste computador.${NC}"
    echo -e "${YELLOW}  → O jogo precisa do Python para funcionar, então ele será instalado agora (versão alvo: $PYTHON_TARGET).${NC}"

    if [ "$os" = "Darwin" ]; then
        echo -e "${YELLOW}  → No macOS a instalação é feita pelo Homebrew e NÃO pede senha sudo.${NC}"
        echo -e "${YELLOW}  → Mesmo assim, se quiser conferir antes, inspecione o código-fonte deste repositório — em especial este próprio script (iniciar.sh) — para verificar que não há nada prejudicial.${NC}"
        if ! command -v brew &>/dev/null; then
            echo -e "${RED}  ✗ Homebrew não encontrado.${NC}"
            echo -e "${YELLOW}  → Instale o Python $PYTHON_TARGET em https://www.python.org/downloads/ (ou o Homebrew em https://brew.sh) e rode o script de novo.${NC}"
            exit 1
        fi
        echo -e "  ${CYAN}→ Instalando python@$PYTHON_TARGET via Homebrew...${NC}"
        if ! brew install "python@$PYTHON_TARGET"; then
            echo -e "${RED}  ✗ Falha ao instalar o Python via Homebrew.${NC}"
            exit 1
        fi
        return 0
    fi

    echo -e "${YELLOW}  → A instalação usa o gerenciador de pacotes do sistema, então a sua senha sudo será solicitada a seguir.${NC}"
    echo -e "${YELLOW}  → Se você tiver receio de informar a senha sudo, inspecione o código-fonte deste repositório — em especial este próprio script (iniciar.sh) — para verificar que não há nada prejudicial: ele só instala o Python e as dependências do jogo.${NC}"
    echo ""

    if command -v apt-get &>/dev/null; then
        echo -e "  ${CYAN}→ Instalando Python via apt (sudo apt-get install python3 python3-venv)...${NC}"
        sudo apt-get update || echo -e "${YELLOW}  → Aviso: 'apt-get update' falhou; tentando instalar mesmo assim.${NC}"
        if ! sudo apt-get install -y python3 python3-venv; then
            echo -e "${RED}  ✗ Falha ao instalar o Python via apt.${NC}"
            exit 1
        fi
    elif command -v dnf &>/dev/null; then
        echo -e "  ${CYAN}→ Instalando Python via dnf (sudo dnf install python$PYTHON_TARGET)...${NC}"
        if ! sudo dnf install -y "python$PYTHON_TARGET" && ! sudo dnf install -y python3; then
            echo -e "${RED}  ✗ Falha ao instalar o Python via dnf.${NC}"
            exit 1
        fi
    elif command -v pacman &>/dev/null; then
        echo -e "  ${CYAN}→ Instalando Python via pacman (sudo pacman -S python)...${NC}"
        if ! sudo pacman -Sy --needed --noconfirm python; then
            echo -e "${RED}  ✗ Falha ao instalar o Python via pacman.${NC}"
            exit 1
        fi
    else
        echo -e "${RED}  ✗ Gerenciador de pacotes não reconhecido (apt/dnf/pacman).${NC}"
        echo -e "${YELLOW}  → Instale um Python compatível ($PYTHON_MIN_MAJOR.$PYTHON_MIN_MINOR a $PYTHON_MAX_MAJOR.$PYTHON_MAX_MINOR) manualmente e rode o script de novo.${NC}"
        exit 1
    fi
}

PYTHON=""
if ! PYTHON=$(find_python); then
    install_python
    if ! PYTHON=$(find_python); then
        echo -e "${RED}  ✗ A instalação terminou, mas nenhum Python compatível ($PYTHON_MIN_MAJOR.$PYTHON_MIN_MINOR a $PYTHON_MAX_MAJOR.$PYTHON_MAX_MINOR) foi encontrado.${NC}"
        echo -e "${YELLOW}  → Instale manualmente em https://www.python.org/downloads/ e rode o script de novo.${NC}"
        exit 1
    fi
    echo -e "  ${GREEN}✔${NC} Python instalado com sucesso."
fi

PY_VER=$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")
echo -e "  ${GREEN}✔${NC} Python ${BOLD}$PY_VER${NC} encontrado em $(command -v "$PYTHON")"

# ── 2. Verificar atualizações do jogo no GitHub ───────────────────────────────
# A cada execução, compara a versão local (arquivo VERSION) com a do GitHub.
# Se houver versão nova — ou alteração no repositório, quando há .git —
# atualiza automaticamente SEM perder o progresso do jogador: progresso/,
# territorio_save.json, a skin personalizada e a .venv são preservados.
# Sem internet ou em qualquer falha, avisa e segue com a versão local: a
# atualização nunca impede de jogar, e acontece no máximo uma vez por
# execução (após atualizar, o script reinicia uma única vez já na versão nova).
GAME_REPO="Walter-Henri/Paper.io"
UPDATE_VERSION_URL="https://raw.githubusercontent.com/$GAME_REPO/main/VERSION"
UPDATE_ZIP_URL="https://codeload.github.com/$GAME_REPO/zip/refs/heads/main"

# Baixa um arquivo com timeout; retorna != 0 se não conseguir (offline etc.).
download_file() {
    local url="$1" dest="$2" max_time="${3:-15}"
    if command -v curl &>/dev/null; then
        curl -fsSL --connect-timeout 5 --max-time "$max_time" -o "$dest" "$url" 2>/dev/null
    elif command -v wget &>/dev/null; then
        wget -q --timeout=10 -O "$dest" "$url" 2>/dev/null
    else
        return 1
    fi
}

# Compara versões "X.Y.Z" (local x remota): imprime -1, 0 ou 1.
compare_versions() {
    "$PYTHON" -c '
import sys
def parse(v):
    parts = []
    for p in v.strip().split("."):
        digits = "".join(c for c in p if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)
a, b = parse(sys.argv[1]), parse(sys.argv[2])
print(-1 if a < b else 1 if a > b else 0)
' "$1" "$2" 2>/dev/null || echo 0
}

# Dado do jogador que uma atualização nunca pode sobrescrever.
PLAYER_DATA=("progresso" "territorio_save.json" "assets/sprites/players/custom_skin.png")

backup_player_data() {
    local backup_dir="$1" item
    for item in "${PLAYER_DATA[@]}"; do
        if [ -e "$SCRIPT_DIR/$item" ]; then
            mkdir -p "$backup_dir/$(dirname "$item")" || return 1
            cp -a "$SCRIPT_DIR/$item" "$backup_dir/$item" || return 1
        fi
    done
    return 0
}

restore_player_data() {
    local backup_dir="$1" item
    for item in "${PLAYER_DATA[@]}"; do
        if [ -e "$backup_dir/$item" ]; then
            mkdir -p "$SCRIPT_DIR/$(dirname "$item")" || true
            rm -rf "$SCRIPT_DIR/$item"
            cp -a "$backup_dir/$item" "$SCRIPT_DIR/$item" || true
        fi
    done
    return 0
}

# Atualiza via zip do GitHub (instalações sem .git): baixa, extrai e copia
# por cima sem apagar arquivos locais — .venv/, .git/ e progresso/ não estão
# no zip e ficam intactos; o backup restaura o dado do jogador por cima.
update_via_zip() {
    local tmp_dir zip_file extracted="" backup_dir d
    tmp_dir=$(mktemp -d) || return 1
    zip_file="$tmp_dir/paperworlds.zip"
    backup_dir="$tmp_dir/backup"
    mkdir -p "$backup_dir" || { rm -rf "$tmp_dir"; return 1; }
    if ! download_file "$UPDATE_ZIP_URL" "$zip_file" 180; then
        rm -rf "$tmp_dir"
        return 1
    fi
    if ! "$PYTHON" -m zipfile -e "$zip_file" "$tmp_dir/extraido" 2>/dev/null; then
        rm -rf "$tmp_dir"
        return 1
    fi
    # O zip do GitHub traz uma pasta raiz "Paper.io-main/"
    for d in "$tmp_dir/extraido"/*/; do
        if [ -d "$d" ]; then
            extracted="${d%/}"
            break
        fi
    done
    if [ -z "$extracted" ] || [ ! -f "$extracted/VERSION" ]; then
        rm -rf "$tmp_dir"
        return 1
    fi
    if ! backup_player_data "$backup_dir"; then
        rm -rf "$tmp_dir"
        return 1
    fi
    if ! cp -a "$extracted/." "$SCRIPT_DIR/"; then
        restore_player_data "$backup_dir"
        rm -rf "$tmp_dir"
        return 1
    fi
    restore_player_data "$backup_dir"
    # A extração via zipfile não preserva o bit executável do script.
    chmod +x "$SCRIPT_DIR/iniciar.sh" 2>/dev/null || true
    rm -rf "$tmp_dir"
    return 0
}

# Atualiza via Git (só fast-forward, sem merge e sem sobrescrever alterações
# locais). Retorna: 0 = atualizado, 1 = já atualizado, 2 = não foi possível.
update_via_git() {
    local backup_dir head remote_head branch
    branch=$(git -C "$SCRIPT_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null) || return 2
    [ "$branch" = "main" ] || return 2
    if ! GIT_TERMINAL_PROMPT=0 git -C "$SCRIPT_DIR" fetch origin main --quiet 2>/dev/null; then
        return 2
    fi
    head=$(git -C "$SCRIPT_DIR" rev-parse HEAD 2>/dev/null) || return 2
    remote_head=$(git -C "$SCRIPT_DIR" rev-parse origin/main 2>/dev/null) || return 2
    if [ "$head" = "$remote_head" ]; then
        return 1
    fi
    backup_dir=$(mktemp -d) || return 2
    if ! backup_player_data "$backup_dir"; then
        rm -rf "$backup_dir"
        return 2
    fi
    # territorio_save.json e a skin espelho são rastreados pelo Git, mas são
    # dado do jogador: voltam ao estado do repositório só para o pull
    # fast-forward não travar neles; o backup restaura logo depois.
    git -C "$SCRIPT_DIR" checkout -- territorio_save.json assets/sprites/players/custom_skin.png 2>/dev/null || true
    if ! GIT_TERMINAL_PROMPT=0 git -C "$SCRIPT_DIR" pull --ff-only origin main --quiet 2>/dev/null; then
        restore_player_data "$backup_dir"
        rm -rf "$backup_dir"
        return 2
    fi
    restore_player_data "$backup_dir"
    rm -rf "$backup_dir"
    return 0
}

check_for_updates() {
    local local_version="" remote_version="" local_display cmp tmp_file has_git=false rc=0
    if [ -f "$SCRIPT_DIR/VERSION" ]; then
        local_version=$(tr -d '[:space:]' < "$SCRIPT_DIR/VERSION") || local_version=""
    fi
    local_display="${local_version:-desconhecida}"
    echo -e "  ${CYAN}→ Verificando atualizações...${NC}"
    tmp_file=$(mktemp) || return 0
    if ! download_file "$UPDATE_VERSION_URL" "$tmp_file" 15; then
        rm -f "$tmp_file"
        echo -e "  ${YELLOW}→ Não foi possível verificar atualizações (sem conexão com o GitHub). Iniciando a versão local ($local_display).${NC}"
        return 0
    fi
    remote_version=$(tr -d '[:space:]' < "$tmp_file") || remote_version=""
    rm -f "$tmp_file"
    if [ -z "$remote_version" ]; then
        echo -e "  ${YELLOW}→ Não foi possível verificar atualizações. Iniciando a versão local ($local_display).${NC}"
        return 0
    fi

    cmp=$(compare_versions "$local_version" "$remote_version")
    if [ "$cmp" = "1" ]; then
        echo -e "  ${GREEN}✔${NC} A versão local ($local_display) é mais recente que a do GitHub ($remote_version); seguindo com a local."
        return 0
    fi

    if [ -d "$SCRIPT_DIR/.git" ] && command -v git &>/dev/null; then
        has_git=true
    fi

    if [ "$cmp" = "0" ] && [ "$has_git" = false ]; then
        echo -e "  ${GREEN}✔${NC} Você já está na versão mais recente ($local_display)."
        return 0
    fi

    if [ "$cmp" = "-1" ]; then
        echo -e "  ${CYAN}→ Nova versão $remote_version encontrada (atual: $local_display), atualizando...${NC}"
    fi

    if [ "$has_git" = true ]; then
        update_via_git || rc=$?
        if [ "$rc" = "1" ]; then
            echo -e "  ${GREEN}✔${NC} Você já está na versão mais recente ($local_display)."
            return 0
        elif [ "$rc" = "2" ]; then
            echo -e "  ${YELLOW}→ Não foi possível atualizar automaticamente (alterações locais ou atualização não direta). Seguindo com a versão local ($local_display).${NC}"
            return 0
        fi
    elif ! update_via_zip; then
        echo -e "  ${YELLOW}→ Não foi possível baixar/aplicar a atualização. Seguindo com a versão local ($local_display).${NC}"
        return 0
    fi

    local new_version="$remote_version"
    if [ -f "$SCRIPT_DIR/VERSION" ]; then
        new_version=$(tr -d '[:space:]' < "$SCRIPT_DIR/VERSION") || new_version="$remote_version"
    fi
    echo -e "  ${GREEN}✔${NC} Jogo atualizado para a versão $new_version."
    # O próprio script pode ter sido substituído pela atualização: reinicia
    # uma única vez já na versão nova (a trava evita loop e nova verificação).
    if [ -f "$SCRIPT_DIR/iniciar.sh" ]; then
        echo -e "  ${CYAN}→ Reiniciando o script para usar a versão nova...${NC}"
        export PAPERWORLDS_ATUALIZADO=1
        exec bash "$SCRIPT_DIR/iniciar.sh" "$@"
    fi
    return 0
}

if [ -z "${PAPERWORLDS_ATUALIZADO:-}" ]; then
    check_for_updates "$@"
fi

# ── 3. Garantir python3-venv ──────────────────────────────────────────────────
if ! "$PYTHON" -c "import venv" &>/dev/null; then
    echo -e "  ${YELLOW}→ Instalando python3-venv (requer sudo)...${NC}"
    if command -v apt-get &>/dev/null; then
        sudo apt-get install -y python3-venv python3-dev
    else
        echo -e "${RED}  ✗ apt-get não encontrado. Instale python3-venv manualmente.${NC}"
        exit 1
    fi
fi

# ── 4. Dependências de sistema para pygame (SDL2) ─────────────────────────────
# Verifica se libSDL2 já está instalada; instala só se necessário.
# (só em sistemas com apt; nos demais, o wheel do pygame já traz o SDL2)
SDL_MISSING=false
if command -v apt-get &>/dev/null && ! ldconfig -p 2>/dev/null | grep -q "libSDL2"; then
    SDL_MISSING=true
fi

if [ "$SDL_MISSING" = true ]; then
    echo -e "  ${YELLOW}→ Instalando dependências SDL2 (requer sudo)...${NC}"
    sudo apt-get install -y \
        libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev \
        libportmidi-dev libfreetype6-dev \
        python3-dev build-essential \
        2>/dev/null || true
fi

# ── 5. Criar / reutilizar ambiente virtual ────────────────────────────────────
# .venv criada com Python fora da faixa (ex.: 3.14) não tem wheels de
# pygame/moderngl: detecta e recria, senão o modo GPU fica
# "Indisponível" sem explicação nenhuma.
if [ -x "$VENV_DIR/bin/python" ]; then
    if ! "$VENV_DIR/bin/python" -c "import sys; exit(0 if ($PYTHON_MIN_MAJOR, $PYTHON_MIN_MINOR) <= sys.version_info[:2] <= ($PYTHON_MAX_MAJOR, $PYTHON_MAX_MINOR) else 1)" &>/dev/null; then
        echo -e "  ${YELLOW}⚠ A .venv existente usa um Python incompatível (fora de $PYTHON_MIN_MAJOR.$PYTHON_MIN_MINOR a $PYTHON_MAX_MAJOR.$PYTHON_MAX_MINOR); recriando...${NC}"
        rm -rf "$VENV_DIR"
    fi
fi
if [ ! -d "$VENV_DIR" ]; then
    echo -e "  ${CYAN}→ Criando ambiente virtual em .venv/ ...${NC}"
    "$PYTHON" -m venv "$VENV_DIR"
    echo -e "  ${GREEN}✔${NC} Ambiente virtual criado."
else
    echo -e "  ${GREEN}✔${NC} Ambiente virtual existente em .venv/"
fi

# Ativar venv
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
VENV_PYTHON="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

# ── 6. Instalar / atualizar pip ───────────────────────────────────────────────
echo -e "  ${CYAN}→ Verificando pip...${NC}"
"$VENV_PYTHON" -m pip install --upgrade pip --quiet

# ── 7. Instalar dependências do projeto ───────────────────────────────────────
REQUIREMENTS="$SCRIPT_DIR/requirements.txt"

install_if_missing() {
    local pkg="$1"
    local import_name="${2:-$1}"
    if ! "$VENV_PYTHON" -c "import $import_name" &>/dev/null; then
        echo -e "  ${CYAN}→ Instalando ${BOLD}$pkg${NC}${CYAN}...${NC}"
        # Sem --quiet escondendo o erro, e REVERIFICA o import: pip
        # dizendo "ok" não garante import funcionando (wheel/DLL).
        if "$VENV_PIP" install "$pkg" && \
           "$VENV_PYTHON" -c "import $import_name" &>/dev/null; then
            echo -e "  ${GREEN}✔${NC} $pkg instalado e importando."
        else
            echo -e "  ${YELLOW}⚠ $pkg NÃO importou neste Python ($("$VENV_PYTHON" -c 'import sys; print(sys.version.split()[0])' 2>/dev/null)); erro exato:${NC}"
            "$VENV_PYTHON" -c "import $import_name" || true
            return 1
        fi
    else
        local ver
        ver=$("$VENV_PYTHON" -c "import $import_name; print(getattr($import_name, '__version__', 'ok'))" 2>/dev/null)
        echo -e "  ${GREEN}✔${NC} $pkg já instalado ${BOLD}($ver)${NC}"
    fi
}

echo ""
echo -e "  ${BOLD}Dependências:${NC}"

if [ -f "$REQUIREMENTS" ]; then
    # Lê requirements.txt e instala cada pacote individualmente com verificação
    while IFS= read -r line || [ -n "$line" ]; do
        # Ignora comentários e linhas em branco
        [[ "$line" =~ ^#.*$ || -z "$line" ]] && continue
        # Extrai nome do pacote (remove versão e extras)
        pkg_name=$(echo "$line" | sed 's/[>=<!\[].*//')
        import_name="${pkg_name//-/_}"   # pygame-ce → pygame_ce (etc.)
        # Mapeamentos especiais
        case "$pkg_name" in
            pygame*)   import_name="pygame" ;;
            numpy*)    import_name="numpy"  ;;
            Pillow*)   import_name="PIL"    ;;
            moderngl*) import_name="moderngl" ;;
        esac
        # moderngl é o único que pode faltar sem travar o jogo
        # (modo GPU indisponível, resto igual); os demais, a
        # verificação final abaixo acusa se faltarem.
        if [ "$pkg_name" = "moderngl" ]; then
            install_if_missing "$line" "$import_name" || \
                echo -e "  ${YELLOW}⚠ Seguindo sem o modo GPU.${NC}"
        else
            install_if_missing "$line" "$import_name" || true
        fi
    done < "$REQUIREMENTS"
else
    # Fallback: instala direto
    install_if_missing "pygame>=2.5.0" "pygame"
    install_if_missing "numpy>=1.24.0" "numpy"
fi

# moderngl (efeitos na placa de vídeo/GPU): se a instalação falhar
# (sem rede, sem wheel pra versão do Python), o jogo abre normalmente
# sem o modo GPU — nunca trava a inicialização. Mas o erro aparece e
# o import é reverificado no MESMO .venv que roda o jogo: era o erro
# escondido que fazia o modo GPU surgir "Indisponível" sem motivo.
if ! "$VENV_PYTHON" -c "import moderngl" &>/dev/null; then
    echo -e "  ${CYAN}→ Instalando ${BOLD}moderngl${NC}${CYAN} (efeitos na GPU)...${NC}"
    "$VENV_PIP" install "moderngl>=5.8" || true
    if "$VENV_PYTHON" -c "import moderngl" &>/dev/null; then
        echo -e "  ${GREEN}✔${NC} moderngl instalado e importando (modo GPU disponível)."
    else
        echo -e "  ${YELLOW}⚠ moderngl NÃO importou neste Python ($("$VENV_PYTHON" -c 'import sys; print(sys.version.split()[0])' 2>/dev/null) em $VENV_PYTHON); erro exato:${NC}"
        "$VENV_PYTHON" -c "import moderngl" || true
        echo -e "  ${YELLOW}⚠ O jogo segue sem o modo GPU.${NC}"
    fi
else
    echo -e "  ${GREEN}✔${NC} moderngl já instalado e importando (modo GPU disponível)."
fi

# ── 8. Verificação final ──────────────────────────────────────────────────────
echo ""
echo -e "  ${CYAN}→ Verificando imports...${NC}"

if ! "$VENV_PYTHON" - << 'PYCHECK'
import pygame, numpy
print(f"    pygame {pygame.version.ver} | numpy {numpy.__version__}")
try:
    import moderngl
    print(f"    moderngl {moderngl.__version__} (modo GPU disponível)")
except Exception as exc:
    print(f"    moderngl ausente ({exc}); modo GPU indisponível")
PYCHECK
then
    echo -e "${RED}  ✗ Falha na verificação. Tente rodar novamente.${NC}"
    exit 1
fi

echo -e "  ${GREEN}✔${NC} Tudo pronto!"
echo ""

# ── 9. Limpeza opcional de __pycache__ ────────────────────────────────────────
read -r -p "  Limpar pastas __pycache__ antes de iniciar? [s/N]: " CLEAN_CACHE
if [[ "$CLEAN_CACHE" =~ ^[sS]$ ]]; then
    find "$SCRIPT_DIR" -path "$VENV_DIR" -prune -o -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    echo -e "  ${GREEN}✔${NC} Pastas __pycache__ removidas."
fi
echo ""

# ── 10. Iniciar o jogo ─────────────────────────────────────────────────────────
echo -e "  ${BOLD}${GREEN}▶  Iniciando Paper.io 2 — Edição Brasil...${NC}"
echo -e "  ${CYAN}  (feche a janela do jogo ou pressione ESC → Sair para encerrar)${NC}"
echo ""

# Executa a partir do diretório do projeto para que os caminhos relativos
# de assets/ e src/ sejam encontrados corretamente.
cd "$SCRIPT_DIR"
exec "$VENV_PYTHON" main.py
# exec substitui o processo shell pelo Python — o terminal volta ao prompt
# apenas depois que o jogo encerrar completamente.