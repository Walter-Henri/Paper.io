# 🌍 PAPERWORLDS

[![Version](https://img.shields.io/badge/Version-1.3.41-blue)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-≥3.9-green)](https://www.python.org/)
[![Pygame](https://img.shields.io/badge/Pygame-≥2.5.0-red)](https://www.pygame.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**PAPERWORLDS** é um jogo de ação e estratégia de captura de território desenvolvido em Python e Pygame. Inspirado em clássicos do gênero, o jogo se destaca por utilizar os contornos geográficos reais dos **27 estados brasileiros** como arenas. O objetivo é traçar trilhas, fechar polígonos e pintar o mapa, eliminando adversários e sobrevivendo até dominar a área jogável.

> 📊 **Acompanhe o progresso e atualizações do projeto:** https://status-weld-phi.vercel.app/

---

## 📑 Índice

1. [✨ Destaques do Jogo](#-destaques-do-jogo)
2. [🚀 Como Executar](#-como-executar)
3. [🎮 Como Jogar](#-como-jogar)
4. [🏗️ Arquitetura do Projeto](#️-arquitetura-do-projeto)
5. [📚 Tecnologias e Bibliotecas](#-tecnologias-e-bibliotecas)
6. [📖 Documentação Completa](#-documentação-completa)
7. [🗺️ Diagramas e Detalhes por Módulo](#️-diagramas-e-detalhes-por-módulo)
8. [📜 Histórico Recente (Changelog)](#-histórico-recente-changelog)

---

## ✨ Destaques do Jogo

- 🗺️ **Mapas Geográficos Reais:** 27 arenas baseadas nos contornos dos estados do Brasil, com suavização inteligente de pontas agudas para garantir jogabilidade fluida.
- ⚡ **Loop com Timestep Fixo:** `clock.tick(FPS)` libera o scheduler do SO entre frames; acumulador `_sim_acc` garante simulação a passos fixos de 1/60 s sem hitch visual, com baixo uso de CPU.
- 🧵 **Conquista Assíncrona:** Trilhas com ≥ 60 pontos disparam `_ClaimTask` em thread daemon, eliminando hitches. Trilhas menores são processadas sincronamente (< 5 ms). Thread anterior é sempre finalizada antes de qualquer leitura de grid.
- 🎨 **Preenchimento Fiel ao Paper.io:** Módulo `territory_fill.py` combina *flood exterior* (parede = trilha + território próprio + área não-jogável) com *scanline* de reforço e fechamento de buracos internos em até 4 passagens. Zero retalhos inimigos no interior.
- 🖥️ **Renderização via `surfarray`:** Overlay do mundo e Eagle View renderizados com `pygame.surfarray.blit_array` sobre paleta NumPy pré-calculada, atualizando apenas o `dirty_bbox` modificado pelo claim. Ganho de **3,0×** no tempo total de frame.
- 🤖 **IA Progressiva:** Todos os bots usam o perfil máximo (`dificil`) com `evolve_for_level()`: a cada nível a IA reage mais rápido, caça mais longe e aceita trilhas mais longas — sem bônus artificial de velocidade.
- 🛡️ **Deslize na Barreira:** Mecânica de *wall-slide* suave a 1,5× de velocidade, seguindo o polígono vetorial do estado via `_outline_segs` pré-computados, com histerese (`SLIDE_RELEASE_PX = 10 px`) para eliminar o efeito serrote.
- ❤️ **Sistema de Vidas:** Cada entidade começa com 4 vidas (`STARTING_LIVES`). Mortes consomem uma vida; chegar a 0 resulta em eliminação permanente (`permanent_out`).
- 🧲 **6 Power-ups:** `EXPANSÃO`, `TURBO`, `BOMBA`, `ESCUDO`, `VISÃO` e o novo **`ÍMÃ`** — atrai itens próximos (240 px) e amplia o limiar de fechamento rápido de trilha em 1,6×.

---

## 🚀 Como Executar

### Pré-requisitos
- Python 3.9 ou superior
- `pip` (gerenciador de pacotes do Python)

### Instalação
1. Clone este repositório:
```bash
   git clone https://github.com/seu-usuario/paperworlds.git
   cd paperworlds
```
2. Crie e ative um ambiente virtual (recomendado):
```bash
   python -m venv venv
   source venv/bin/activate  # No Windows: venv\Scripts\activate
```
3. Instale as dependências:
```bash
   pip install -r requirements.txt
```
4. Execute o jogo:
```bash
   python main.py          # modo normal
   python main.py --debug  # ativa logging detalhado
```

---

## 🎮 Como Jogar

### Controles
| Tecla | Ação |
| :--- | :--- |
| **Setas** ou **WASD** | Mover o personagem (permite curvas de 180°) |
| **F11** ou **Alt + Enter** | Alternar modo Tela Cheia (sem reiniciar a partida) |
| **P** | Pausar o jogo |
| **Esc** | Voltar ao menu principal |
| **M** | Mutar/Desmutar o áudio |

### Mecânicas Principais

1. **Conquista:** Saia da sua área segura, desenhe uma trilha e retorne a ela. Ao fechar o polígono, toda a área interna (incluindo território inimigo capturado e quaisquer lacunas internas) será pintada com a sua cor.

2. **Sistema de Vidas:** Cada personagem começa com **4 vidas** (exibidas no HUD como corações ❤). Cada morte consome uma vida. Sem vidas restantes, o personagem é eliminado permanentemente (`permanent_out`).

3. **Ressurreição:** Para renascer, é necessário um disco de raio 4 células (`RESPAWN_CLEAR_RADIUS_CELLS`) totalmente livre e jogável. Se não houver espaço, aquele personagem específico recebe **Game Over**, mas a partida continua para os demais.

4. **Deslize na Barreira:** Ao encostar no contorno do estado, a velocidade aumenta em 1,5×. O movimento segue suavemente o polígono vetorial do estado. O personagem só se solta da parede quando aponta para o interior e há folga suficiente (`SLIDE_RELEASE_PX = 10 px`).

5. **Combate:** Cortar a trilha de um inimigo o elimina (consome uma das suas vidas) e transfere todo o seu território para você.

6. **Power-ups:** 6 tipos de itens espalhados pelo mapa:
   | Power-up | Label | Duração | Efeito |
   | :--- | :--- | :--- | :--- |
   | `SIZE_UP` | EXPANSÃO | 4 s | Dobra a área conquistada por fechamento |
   | `SPEED` | TURBO | 3 s | Dobra a velocidade de movimento |
   | `BOMB` | BOMBA | instantâneo | Explosão circular de tinta ao redor da posição |
   | `SHIELD` | ESCUDO | 3 s | Imunidade a cortes de trilha por inimigos |
   | `EAGLE` | VISÃO | 5 s | Zoom afastado (Eagle View) com câmera aérea |
   | `MAGNET` | ÍMÃ | 5 s | Atrai itens próximos (240 px); amplia fechamento rápido (1,6×) |

### Condições de Vitória

A partida termina de duas formas:
- **Território:** Qualquer entidade (jogador ou bot) conquista ≥ **99,5%** das células jogáveis da arena.
- **Eliminação:** O jogador está vivo e **todos os 8 bots** foram permanentemente eliminados (`permanent_out`).

A condição de derrota individual (Game Over sem encerrar a partida) ocorre ao jogador consumir suas 4 vidas ou não haver espaço para renascer.

---

## 🏗️ Arquitetura do Projeto

O código é modular, seguindo o princípio da responsabilidade única. O loop principal roda no processo principal com timestep fixo de 1/60 s, com uma única thread extra (`_ClaimTask`) para claims grandes de território.

```text
paperworlds/
├── main.py                   # Loop principal, máquina de estados, fullscreen, save/load
├── requirements.txt
├── territorio_save.json      # Persistência de highscore, skin e nível (criado em runtime)
│
├── src/
│   ├── config/
│   │   ├── game_config.py    # Todas as constantes (tela, mundo, física, cores, skins, PUs)
│   │   ├── difficulty.py     # DifficultyProfile + evolve_for_level() (perfil único: dificil)
│   │   └── sprite_config.py  # Fallback Python de sprites quando sprites.json indisponível
│   │
│   ├── core/
│   │   ├── game.py           # GameSession, _ClaimTask, spawn, update, draw, claim assíncrono
│   │   ├── brazil_maps.py    # Polígonos dos 27 estados + suavização (_simplify + _chamfer)
│   │   └── log_setup.py      # Configuração de logging (ativado com --debug)
│   │
│   ├── entities/
│   │   ├── world.py          # Ownership grid NumPy, física de borda, resolve_motion, claim
│   │   ├── player.py         # Entity base + Player; sistema de vidas; handle_input/keydown
│   │   ├── bot.py            # IA com FSM; update_ai; _do_expand/return/evade/hunt/intercept
│   │   └── trail.py          # Amostragem por dist mínima, filtro de deflexão, is_near_start
│   │
│   ├── systems/
│   │   ├── territory_fill.py # flood_exterior + scanline híbrido; fechamento de buracos (NumPy)
│   │   ├── camera.py         # Câmera com lerp; zoom Eagle Eye
│   │   ├── collision.py      # Detecção ponto-segmento trilha→cabeça; shield_blocks_out
│   │   ├── particles.py      # emit_claim, emit_burst, emit_ring, emit_death; culling de viewport
│   │   ├── powerups.py       # 6 power-ups; spawn em lote; seed inicial; efeitos em bots
│   │   ├── audio.py          # Música + 10 SFX .ogg; fallback procedural via NumPy
│   │   ├── assets.py         # Fontes Kenney Future TTF com fallback SysFont
│   │   └── sprite_manager.py # Cache SVG/PNG; is_real(); get_tinted(); get_tinted_rotated()
│   │
│   └── ui/
│       ├── menus.py          # MainMenu, SkinSelect, GameOverScreen (cache de superfícies)
│       └── hud.py            # Barra superior (vidas/score), ranking, minimapa, COLETADOS
│
├── assets/
│   ├── audio/                # 6 arquivos .ogg (Kenney)
│   ├── fonts/                # Kenney Future, Kenney Future Narrow (.ttf)
│   ├── sprites/              # SVGs de player, bot, bots, powerups, ui_kenney
│   └── data/
│       └── sprites.json      # Mapeamento de chaves → caminhos de sprites
│
├── tests/
│   ├── run_tests.py
│   ├── test_world.py
│   ├── test_collision.py
│   ├── test_trail.py
│   ├── test_difficulty.py
│   └── test_sprite_manager.py
│
└── docs/
    ├── ARQUITETURA.md        # Fluxo da partida, estados e estrutura de dados
    ├── BIBLIOTECAS.md        # Detalhamento de cada dependência
    ├── ESQUEMA.md            # Esquema completo de constantes, classes e funções
    ├── DIAGRAMAS.md          # Índice dos diagramas
    └── diagramas/            # Diagramas atomizados por responsabilidade (00–09)
```

> **Nota:** Os arquivos `__init__.py` nos subdiretórios são intencionalmente vazios, servindo apenas para declarar os namespaces dos pacotes Python.

### Parâmetros Fundamentais do Mundo

| Constante | Valor | Significado |
| :--- | :--- | :--- |
| `WORLD_COLS` / `WORLD_ROWS` | **764 × 764** | Grade de ownership (75% da área de 882²; escala linear √0,75) |
| `CELL_SIZE` | 6 px | Tamanho de cada célula em pixels → mundo de 4584 × 4584 px |
| `PLAYER_SPEED` | 155 px/s | Velocidade base do jogador |
| `BOT_SPEED_BASE` | 125 px/s | Velocidade base dos bots (multiplicada pelo perfil de dificuldade) |
| `WALL_SLIDE_SPEED_MULT` | 1,5× | Aceleração ao deslizar no contorno |
| `SLIDE_RELEASE_PX` | 10 px | Histerese para sair do wall-slide |
| `STARTING_LIVES` | 4 | Vidas iniciais de cada entidade |
| `RESPAWN_CLEAR_RADIUS_CELLS` | 4 | Raio mínimo de disco livre para renascer |
| `NUM_BOTS` | 8 | Bots adversários por partida |
| `PU_MAX_ITEMS` | 14 | Máximo de power-ups simultâneos no mapa |
| `_ASYNC_CLAIM_THRESHOLD` | 60 pts | Trilhas com ≥ 60 pontos usam thread daemon; abaixo, execução síncrona |

---

## 📚 Tecnologias e Bibliotecas

| Pacote | Versão Mínima | Função no Projeto |
| :--- | :--- | :--- |
| **pygame** | `2.5.0` | Janela SCALED+DOUBLEBUF, eventos, superfícies, fontes, mixer (22050 Hz) e controle de FPS. |
| **numpy** | `1.24.0` | Grade de território (`int16`/`uint8`), paletas de renderização (`surfarray.blit_array`), algoritmos de preenchimento em `territory_fill.py` e síntese de áudio procedural em `audio.py`. |
| **stdlib** | Python 3.9+ | `threading` (claim assíncrono), `math` (geometria/outline), `json` (save/sprites), `typing` (anotações), `collections.deque` (flood fill em `territory_fill.py`). |

---

## 📖 Documentação Completa

Para detalhes técnicos profundos, consulte os documentos especializados na raiz e na pasta `docs/` do repositório:

| Arquivo | Conteúdo |
| :--- | :--- |
| [DOCUMENTACAO.md](DOCUMENTACAO.md) | Regras detalhadas, controles e tabela de configurações. |
| [CHANGELOG.md](CHANGELOG.md) | Histórico completo de todas as versões e correções de bugs. |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Fluxo da partida, estados da aplicação e estrutura de dados. |
| [docs/BIBLIOTECAS.md](docs/BIBLIOTECAS.md) | Detalhamento de cada módulo da biblioteca padrão e externa utilizado. |
| [docs/ESQUEMA.md](docs/ESQUEMA.md) | Esquema completo de constantes, classes e funções. |

---

## 🗺️ Diagramas e Detalhes por Módulo

A pasta `docs/diagramas/` contém a documentação técnica atomizada, com diagramas de classes, sequências de execução e dependências divididos por responsabilidade:

| Arquivo | Conteúdo |
| :--- | :--- |
| [docs/diagramas/00-indice.md](docs/diagramas/00-indice.md) | **Índice principal** e ponto de entrada dos diagramas. |
| [docs/diagramas/01-regras-e-interacao.md](docs/diagramas/01-regras-e-interacao.md) | Vitória, derrota, vidas, níveis e input. |
| [docs/diagramas/02-bibliotecas.md](docs/diagramas/02-bibliotecas.md) | Detalhamento de pygame, numpy e stdlib. |
| [docs/diagramas/03-main.md](docs/diagramas/03-main.md) | Fluxo de `main.py` e estados da aplicação. |
| [docs/diagramas/04-config.md](docs/diagramas/04-config.md) | Configurações de jogo, dificuldade e sprites. |
| [docs/diagramas/05-core.md](docs/diagramas/05-core.md) | Loop principal, mapas do Brasil e logging. |
| [docs/diagramas/06-entities.md](docs/diagramas/06-entities.md) | `world`, `player`, `bot` e `trail`. |
| [docs/diagramas/07-systems.md](docs/diagramas/07-systems.md) | `territory_fill`, colisão, câmera, power-ups, áudio, partículas e sprites. |
| [docs/diagramas/08-ui.md](docs/diagramas/08-ui.md) | Menus, HUD e sistema de notificações. |
| [docs/diagramas/09-dependencias-e-gatilhos.md](docs/diagramas/09-dependencias-e-gatilhos.md) | Grafo de dependências e tabela de gatilhos. |

> 💡 **Dica:** Um site navegável com a árvore completa de diagramas está disponível na pasta `site/` na raiz do projeto (deploy via Vercel).

---

## 📜 Histórico Recente (Changelog)

### **v1.3.41** (2026-12-01)
- **Renderização:** Overlay do mundo e Eagle View migrados para superfícies 32-bit com `surfarray.blit_array`, atualizando apenas o `dirty_bbox` modificado. Ganho de **3,0×** no tempo total de frame e **8,9×** na média de `update()`.
- **Performance:** Grid `World` migrado para `numpy.ndarray` (`int16`/`uint8`), vetorizando `transfer_owner`, `clear_owner` e `claim_enclosed_area`. Contornos de estado pré-computados (`_outline_segs`).
- **Assets:** Corrigido carregamento de fontes Kenney e 6 arquivos `.ogg`; caminhos de sprites corrigidos para `.svg`; criados `player_default.svg`, `bot_default.svg`, `magnet.svg` e `star.svg`.
- **Novo power-up `ÍMÃ` (`PU_MAGNET`):** Atrai itens próximos (240 px) e amplia o limiar de fechamento de trilha em 1,6×. Funciona para jogador e bots.
- **Corrigido `EXPANSÃO` (`PU_SIZE_UP`):** Escala visual suave, hitbox correto e restauração limpa ao expirar.
- **Loop principal:** Troca de `tick_busy_loop` para `clock.tick(FPS)` (reduz uso ocioso de CPU); adicionado `GameSession.cleanup()` ao sair.
- **Cache de UI:** `HUD`, `MainMenu`, `SkinSelect` e `GameOverScreen` cacheiam superfícies estáticas para evitar re-renders.
- **Bugfix:** Crash ao pressionar seta direita (`K_RIGHT`) corrigido em `player.py`.

### **v1.3.22** (2026-12-01)
- Corrigido bug crítico NumPy: máscara `uint8` tratada como indexação inteira em vez de booleana — interior da conquista quase não pintava.
- Barreira da trilha espessada; ponte aos endpoints com caminho completo (até 32 células).
- Flood com parede = trilha + território próprio; trilha sempre vira do dono.
- Fechamento de buracos internos em várias passagens.

### **v1.3.21** (2026-12-01)
- Dificuldade fixa no máximo: perfis `fácil`/`médio` removidos; bots sempre usam `dificil` + `evolve_for_level()`.
- **Sistema de vidas:** 4 vidas para jogador e bots; perde 1 por morte; 0 vidas = eliminação permanente / Game Over do jogador.
- HUD: corações de vidas na barra superior; ranking exibe vidas restantes de cada entidade.

### **v1.3.20** (2026-11-30)
- Removida a mecânica Título do Predador (badge, stats, notificação e texto de ajuda).
- Minimapa sempre ativo na partida. Renderização mais leve (passo 16, sem painel Predador).

### **v1.3.19** (2026-11-30)
- Contadores individuais de coleta do jogador (`PowerUpManager.collected_counts`) + painel HUD "COLETADOS".
- Arena com **75% da área** da grade 882×882 (escala linear √0,75 → **764×764 células**).
- Spawn de power-ups: `PU_MAX_ITEMS=14`, lote de 2 a cada 2,6 s, seed inicial no começo da partida.

### **v1.3.18** (2026-11-30)
- **Novo módulo `src/systems/territory_fill.py`:** Flood exterior local (NumPy) unido a scanline de reforço e fechamento de buracos de 1 célula. Substitui scanline isolada que falhava em polígonos abertos.
- Arena do estado gerada por scanline NumPy (~20 ms em vez de travar com `point_in_polygon`).
- `World.claim_enclosed_area` delega ao novo módulo.

### **v1.3.17** (2026-11-29)
- Deslize na barreira segue o contorno vetorial do estado (não a grade em escada). Sem saltos, sem inversão de lado; liberação apenas com folga e direção para o interior.
- Conquista por scanline: interior completo, sem retalhos inimigos e sem buracos.
- Reescrita completa de README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

---

## 📄 Licença

Este projeto está licenciado sob a **MIT License**. Sinta-se livre para estudar, modificar e contribuir com o desenvolvimento.

> Desenvolvido com ❤️ e Python.
