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
#   2. Instala python3-venv se necessário (via apt)
#   3. Cria/reutiliza o ambiente virtual .venv/ na raiz do projeto
#   4. Instala pygame e numpy dentro do venv
#   5. Inicia o jogo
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

# ── 2. Garantir python3-venv ──────────────────────────────────────────────────
if ! "$PYTHON" -c "import venv" &>/dev/null; then
    echo -e "  ${YELLOW}→ Instalando python3-venv (requer sudo)...${NC}"
    if command -v apt-get &>/dev/null; then
        sudo apt-get install -y python3-venv python3-dev
    else
        echo -e "${RED}  ✗ apt-get não encontrado. Instale python3-venv manualmente.${NC}"
        exit 1
    fi
fi

# ── 3. Dependências de sistema para pygame (SDL2) ─────────────────────────────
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

# ── 4. Criar / reutilizar ambiente virtual ────────────────────────────────────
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

# ── 5. Instalar / atualizar pip ───────────────────────────────────────────────
echo -e "  ${CYAN}→ Verificando pip...${NC}"
"$VENV_PYTHON" -m pip install --upgrade pip --quiet

# ── 6. Instalar dependências do projeto ───────────────────────────────────────
REQUIREMENTS="$SCRIPT_DIR/requirements.txt"

install_if_missing() {
    local pkg="$1"
    local import_name="${2:-$1}"
    if ! "$VENV_PYTHON" -c "import $import_name" &>/dev/null; then
        echo -e "  ${CYAN}→ Instalando ${BOLD}$pkg${NC}${CYAN}...${NC}"
        "$VENV_PIP" install "$pkg" --quiet
        echo -e "  ${GREEN}✔${NC} $pkg instalado."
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
        esac
        install_if_missing "$line" "$import_name"
    done < "$REQUIREMENTS"
else
    # Fallback: instala direto
    install_if_missing "pygame>=2.5.0" "pygame"
    install_if_missing "numpy>=1.24.0" "numpy"
fi

# ── 7. Verificação final ──────────────────────────────────────────────────────
echo ""
echo -e "  ${CYAN}→ Verificando imports...${NC}"

if ! "$VENV_PYTHON" - << 'PYCHECK'
import pygame, numpy
print(f"    pygame {pygame.version.ver} | numpy {numpy.__version__}")
PYCHECK
then
    echo -e "${RED}  ✗ Falha na verificação. Tente rodar novamente.${NC}"
    exit 1
fi

echo -e "  ${GREEN}✔${NC} Tudo pronto!"
echo ""

# ── 8. Limpeza opcional de __pycache__ ────────────────────────────────────────
read -r -p "  Limpar pastas __pycache__ antes de iniciar? [s/N]: " CLEAN_CACHE
if [[ "$CLEAN_CACHE" =~ ^[sS]$ ]]; then
    find "$SCRIPT_DIR" -path "$VENV_DIR" -prune -o -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    echo -e "  ${GREEN}✔${NC} Pastas __pycache__ removidas."
fi
echo ""

# ── 9. Iniciar o jogo ─────────────────────────────────────────────────────────
echo -e "  ${BOLD}${GREEN}▶  Iniciando Paper.io 2 — Edição Brasil...${NC}"
echo -e "  ${CYAN}  (feche a janela do jogo ou pressione ESC → Sair para encerrar)${NC}"
echo ""

# Executa a partir do diretório do projeto para que os caminhos relativos
# de assets/ e src/ sejam encontrados corretamente.
cd "$SCRIPT_DIR"
exec "$VENV_PYTHON" main.py
# exec substitui o processo shell pelo Python — o terminal volta ao prompt
# apenas depois que o jogo encerrar completamente.