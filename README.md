# 🌍 PAPERWORLDS

[![Version](https://img.shields.io/badge/Version-1.4.5-blue)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-≥3.9-green)](https://www.python.org/)
[![Pygame](https://img.shields.io/badge/Pygame-≥2.5.0-red)](https://www.pygame.org/)
[![Tests](https://img.shields.io/badge/Tests-165%20passed-brightgreen)](tests/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**PAPERWORLDS** é um jogo de ação e estratégia de captura de território desenvolvido em Python e Pygame. Inspirado em clássicos do gênero, o jogo se destaca por utilizar os contornos geográficos reais dos **27 estados brasileiros** como arenas. O objetivo é traçar trilhas, fechar polígonos e pintar o mapa, eliminando adversários e sobrevivendo até dominar a área jogável.

![Gameplay no Distrito Federal — jogador (azul) expandindo território contra 8 bots](docs/images/gameplay.png)

> 📊 **Acompanhe o progresso e atualizações do projeto:** https://status-weld-phi.vercel.app/

> 🗺️ **Arquitetura interativa do projeto:** https://arvore-paper.vercel.app/

---

## 📑 Índice

1. [✨ Destaques do Jogo](#-destaques-do-jogo)
2. [🚀 Como Executar](#-como-executar)
3. [🎮 Como Jogar](#-como-jogar)
4. [🖼️ Telas do Jogo](#️-telas-do-jogo)
5. [🎁 Itens Coletáveis](#-itens-coletáveis)
6. [🗺️ As 27 Fases](#️-as-27-fases)
7. [🌐 Multiplayer (LAN)](#-multiplayer-lan)
8. [🏗️ Arquitetura do Projeto](#️-arquitetura-do-projeto)
9. [📚 Tecnologias e Bibliotecas](#-tecnologias-e-bibliotecas)
10. [📖 Documentação Completa](#-documentação-completa)
11. [🗺️ Diagramas e Detalhes por Módulo](#️-diagramas-e-detalhes-por-módulo)
12. [📜 Histórico Recente (Changelog)](#-histórico-recente-changelog)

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
- 🧲 **6 Power-ups:** `EXPANSÃO`, `TURBO`, `BOMBA`, `ESCUDO`, `VISÃO` e o **`ÍMÃ`** — veja a tabela completa com efeitos e durações em [🎁 Itens Coletáveis](#-itens-coletáveis).
- 🌐 **Multiplayer (LAN):** até **8 jogadores simultâneos** em rede local, formatos **1v1 (2), 2v2 (4) e 4v4 (8)**, todos contra todos (FFA, sem times), com host autoritativo e sincronização da grade de território em tempo real.
- 🗺️ **Campanha solo em 27 níveis:** mapas dos estados em ordem crescente de área geográfica real (1 Distrito Federal → 27 Amazonas), com tela de vitória e "Próximo Nível".
- 🎨 **Temas de Interface:** Tema Padrão (padrão inicial, sem sprites de fundo), Arte (mapa do Brasil em papel), Arte (GIF) (a mesma arte animada) e Tema Natalino (backgrounds natalinos com neve), em Configurações → Configurações de Interface.

---

## 🚀 Como Executar

### Pré-requisitos
- Python 3.9 ou superior
- `pip` (gerenciador de pacotes do Python)

### Instalação
1. Clone este repositório:
```bash
   git clone https://github.com/Walter-Henri/Paper.io.git
   cd Paper.io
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

### Testes
```bash
   pip install pytest
   python -m pytest tests/ -v   # 165 testes passando
   python tests/run_tests.py    # runner sem dependência de pytest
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

5. **Combate:** Cortar a trilha de um inimigo o elimina (consome uma das suas vidas) e transfere todo o seu território para você. Passar sobre o **próprio rastro não mata** (regra do Paper.io) — só morre quem tem o rastro cortado por outro jogador ou bot.

6. **Power-ups:** 6 tipos de itens espalhados pelo mapa, com efeitos e durações em [🎁 Itens Coletáveis](#-itens-coletáveis).

### Condições de Vitória

A partida termina de duas formas:
- **Território:** Qualquer entidade (jogador ou bot) conquista ≥ **99,5%** das células jogáveis da arena.
- **Eliminação:** O jogador está vivo e **todos os adversários** foram permanentemente eliminados (`permanent_out`) — no solo, os 8 bots; na LAN, os demais jogadores e bots.

A condição de derrota individual (Game Over sem encerrar a partida) ocorre ao jogador consumir suas 4 vidas ou não haver espaço para renascer.

---

## 🖼️ Telas do Jogo

### Menu inicial — 4 temas de interface

A tela inicial muda conforme o tema escolhido em Configurações → Configurações de Interface. A escolha fica salva e vale para menu, seleção, vitória e game over.

| Tema Padrão | Arte | Tema Natalino |
| :---: | :---: | :---: |
| ![Menu do Tema Padrão: fundo escuro procedural com grade e botões do jogo](docs/images/menu_padrao.png) | ![Menu do tema Arte: mapa do Brasil em papel, arte única](docs/images/menu_arte.jpg) | ![Menu do Tema Natalino: arte de Natal com neve, árvore e Papai Noel](docs/images/menu_natalino.jpg) |
| Fundo procedural com grade e botões do jogo | Mapa do Brasil em papel, arte única | Arte de Natal com neve e flocos |

O tema **Arte (GIF)** usa a mesma arte do tema Arte, mas animada (GIF de 49 frames) — é o único background animado do jogo.

### Gameplay

![Partida no Distrito Federal: jogador azul expandindo território, bots disputando o mapa, HUD com vidas, placar e ranking](docs/images/gameplay.png)

Partida solo no nível 1 (Distrito Federal) contra 8 bots: o jogador desenha trilhas para fora do território e fecha polígonos para pintar o mapa. O HUD mostra vidas, porcentagem de território, ranking e os itens coletados.

### Seleção de personagem e skin

![Tela de seleção de personagem: 10 cores, card de skin personalizada, barra de nível e botões Voltar, Jogar e Multijogador](docs/images/selecao_skin.png)

Antes de jogar, o jogador escolhe uma das **10 cores** (Azure, Crimson, Emerald, Amber, Violet, Rose, Teal, Gold, Indigo, Lime) ou a skin **Personalizada** (id 99), desenhada no editor de skins ("Desenhar Skin", grade 16×16 com 12 cores). Na mesma tela, escolhe-se o nível da campanha (D / E ou as setas). No multiplayer LAN, a skin personalizada não entra: lá a cor é o `skin_idx` (0–9), exclusivo por jogador e validado pelo host.

### Tela de vitória

![Tela de vitória do nível 1: painel com território conquistado, eliminações e botões Próximo Nível, Jogar Novamente e Menu Principal](docs/images/vitoria.png)

Ao vencer um nível, a tela mostra o território conquistado e as eliminações, com os botões **Próximo Nível** (avança na campanha), **Jogar Novamente** (repete o nível) e **Menu Principal**. Vencer o nível 27 (Amazonas) encerra a campanha com "Campanha concluída!".

### Tela de derrota

![Tela de derrota: GAME OVER, território conquistado e eliminações, com botões Jogar Novamente e Menu Principal](docs/images/derrota.png)

Ao perder as 4 vidas (ou ficar sem espaço para renascer), aparece o **GAME OVER** com o território conquistado e as eliminações da partida, e os botões **Jogar Novamente** e **Menu Principal**. Na LAN, a derrota de um jogador não encerra a partida para os demais.

---

## 🎁 Itens Coletáveis

Os itens aparecem espalhados pela arena: **até 26 itens** simultâneos no mapa, com novos itens a cada **2,6 s**, em lotes de 4. Coletar o mesmo efeito de novo **reinicia o tempo** — os efeitos não acumulam. Bots e humanos remotos (LAN) também coletam e recebem os efeitos. Valores exatos de `POWERUP_DEFS` em `src/systems/powerups.py`.

| Ícone | Item | Duração | Efeito |
| :---: | :--- | :---: | :--- |
| <img src="docs/images/powerups/size_up.png" alt="Ícone do item Expansão" width="48"> | **EXPANSÃO** (`SIZE_UP`) | 4 s | Dobra o tamanho do personagem (raio ×2): trilha mais larga e área de coleta maior. |
| <img src="docs/images/powerups/speed.png" alt="Ícone do item Turbo" width="48"> | **TURBO** (`SPEED`) | 3 s | Velocidade dobrada (×2). |
| <img src="docs/images/powerups/bomb.png" alt="Ícone do item Bomba" width="48"> | **BOMBA** (`BOMB`) | instantâneo | Conquista uma área circular de **90 px de raio** ao redor do ponto da coleta para quem coletou. |
| <img src="docs/images/powerups/shield.png" alt="Ícone do item Escudo" width="48"> | **ESCUDO** (`SHIELD`) | 3 s | Protege a trilha do dono contra cortes: enquanto ativo, ninguém consegue cortar o seu rastro. |
| <img src="docs/images/powerups/eagle.png" alt="Ícone do item Visão" width="48"> | **VISÃO** (`EAGLE`) | 5 s | Câmera afastada (zoom 0,70, visão ~43% maior) com o jogador no centro — o "Eagle View". |
| <img src="docs/images/powerups/magnet.png" alt="Ícone do item Ímã" width="48"> | **ÍMÃ** (`MAGNET`) | 5 s | Atrai os itens próximos (raio de 240 px) para o jogador; também amplia em 1,6× o limiar de fechamento rápido da trilha. |

O HUD exibe os efeitos ativos e o painel **COLETADOS** conta quantos itens de cada tipo o jogador já pegou na partida.

---

## 🗺️ As 27 Fases

A campanha solo tem **27 fases**, uma para cada estado brasileiro. Os mapas usam os contornos geográficos reais dos estados, em **ordem crescente de área geográfica real** — do menor para o maior: o nível 1 é o Distrito Federal (menor) e o nível 27 é o Amazonas (maior). A ordem é calculada pela área do polígono (shoelace sobre lon·cos(lat)) em `src/core/brazil_maps.py` e travada por teste (`tests/test_map_order.py`).

| Nível | Estado | Nível | Estado | Nível | Estado |
| :---: | :--- | :---: | :--- | :---: | :--- |
| 1 | Distrito Federal | 10 | Amapá | 19 | Tocantins |
| 2 | Sergipe | 11 | Ceará | 20 | Maranhão |
| 3 | Alagoas | 12 | Acre | 21 | Goiás |
| 4 | Rio de Janeiro | 13 | Paraná | 22 | Mato Grosso do Sul |
| 5 | Espírito Santo | 14 | Roraima | 23 | Bahia |
| 6 | Rio Grande do Norte | 15 | Rondônia | 24 | Minas Gerais |
| 7 | Paraíba | 16 | São Paulo | 25 | Mato Grosso |
| 8 | Santa Catarina | 17 | Piauí | 26 | Pará |
| 9 | Pernambuco | 18 | Rio Grande do Sul | 27 | Amazonas |

Vencer um nível destrava o próximo; a vitória no nível 27 encerra a campanha. O progresso fica salvo e a campanha sempre recomeça do nível 1 para um save novo.

---

## 🌐 Multiplayer (LAN)

Até **8 jogadores simultâneos** em rede local, todos contra todos (FFA, sem times).

![Lobby LAN do host: jogadores conectados, formato 4v4 e seleção exclusiva de cores](docs/images/lobby.png)

### Como jogar
Menu principal → **Multijogador (LAN)** → **Criar Sala** (host) ou **Entrar em Sala** (cliente, pelo IP do host).

### Formatos

| Formato | Slots | Jogadores simultâneos |
| :--- | :---: | :--- |
| **1 vs 1** | 2 | 2 |
| **2 vs 2** | 4 | 4 |
| **4 vs 4** | 8 | 8 |

O host escolhe o formato no lobby (botão ou tecla **F**) e se a sala usa bots (botão ou tecla **B**: **Com Bots / Só PvP**). Slots vazios são preenchidos por bots quando os bots estão ativos; no modo Só PvP são necessários pelo menos 2 humanos. Sala cheia é recusada.

Cada jogador escolhe uma cor exclusiva no lobby (fileira de cores ou teclas **1–0**): a cor ocupada fica indisponível para os demais, trocar libera a anterior e sair da sala libera a cor. O host valida todas as escolhas.

### Sincronização e regras
- **Host autoritativo:** o host simula a partida e envia snapshots a ~20 Hz com o diff da grade de território (grade completa na primeira transmissão), nomes, cores, placar, power-ups e fim de partida.
- **Ressincronização:** se o cliente detecta um gap na sequência dos snapshots, pede a grade completa ao host e o jogo continua sem divergência.
- **Mesmas regras do solo:** próprio rastro não mata; cortar a trilha alheia elimina o dono; vitória por ≥ 99,5% do mapa ou último sobrevivente; 4 vidas por entidade.
- **Desconexão:** jogador que cai é eliminado de verdade — o território dele volta a ser neutro e a partida continua para os demais. Sem resposta do host por 5 s, o cliente encerra por desconexão.
- **Revanche:** "Jogar Novamente" volta ao lobby com a mesma sala, sem fechar os sockets.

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
│   │   ├── game.py           # GameSession, _ClaimTask, spawn, update, draw, claim assíncrono, LAN host/cliente
│   │   ├── brazil_maps.py    # Polígonos dos 27 estados + suavização (_simplify + _chamfer)
│   │   └── log_setup.py      # Configuração de logging (ativado com --debug)
│   │
│   ├── network/
│   │   └── lan.py            # LanServer / LanClient, protocolo JSON, sanitize_nickname, resync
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
│       ├── lan_lobby.py      # LanLobbyScreen: criar/entrar em sala, formato, bots
│       └── hud.py            # Barra superior (vidas/score), ranking, minimapa, COLETADOS
│
├── assets/
│   ├── audio/                # 6 arquivos .ogg (Kenney)
│   ├── fonts/                # Kenney Future, Kenney Future Narrow (.ttf)
│   ├── sprites/              # SVGs de player, bot, bots, powerups, ui_kenney
│   └── data/
│       └── sprites.json      # Mapeamento de chaves → caminhos de sprites
│
├── tests/                    # 165 testes (pytest)
│   ├── run_tests.py
│   ├── test_world.py
│   ├── test_collision.py
│   ├── test_trail.py
│   ├── test_difficulty.py
│   ├── test_sprite_manager.py
│   ├── test_lan_sync.py          # sincronização de grade host/cliente
│   ├── test_world_lan_fixes.py   # claim, respawn, desconexão, resync, heartbeat
│   ├── test_bot_logic_fixes.py   # IA: amostragem, retorno, evade, reversão
│   ├── test_self_trail_regression.py  # próprio rastro nunca mata
│   ├── test_level_progression.py # campanha 1 → 27
│   ├── test_map_order.py         # ordem dos estados por área real
│   ├── test_stability_formats.py # formatos 1v1/2v2/4v4
│   ├── test_powerups_lan.py      # coletáveis no multiplayer
│   ├── test_interface_theme.py   # Tema Padrão / Arte / Arte (GIF) / Tema Natalino
│   └── test_arte_gif_theme.py      # Arte (GIF): registro, animação, fallback
│
└── docs/
    ├── ARQUITETURA.md        # Fluxo da partida, estados e estrutura de dados
    ├── BIBLIOTECAS.md        # Detalhamento de cada dependência
    ├── ESQUEMA.md            # Esquema completo de constantes, classes e funções
    ├── DIAGRAMAS.md          # Índice dos diagramas
    ├── diagramas/            # Diagramas atomizados por responsabilidade (00–09)
    └── images/               # Imagens deste README (capturas reais do jogo)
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
| `NUM_BOTS` | 8 | Bots adversários por partida no solo (na LAN, conforme os slots do formato) |
| `MAX_LAN_PLAYERS` | 8 | Máximo de jogadores simultâneos no multiplayer LAN |
| `MATCH_FORMATS` | 1v1/2v2/4v4 | Formatos FFA: 2, 4 e 8 slots |
| `PU_MAX_ITEMS` | 26 | Máximo de power-ups simultâneos no mapa |
| `_ASYNC_CLAIM_THRESHOLD` | 60 pts | Trilhas com ≥ 60 pontos usam thread daemon; abaixo, execução síncrona |

---

## 📚 Tecnologias e Bibliotecas

| Pacote | Versão Mínima | Função no Projeto |
| :--- | :--- | :--- |
| **pygame** | `2.5.0` | Janela SCALED+DOUBLEBUF, eventos, superfícies, fontes, mixer (22050 Hz) e controle de FPS. |
| **numpy** | `1.24.0` | Grade de território (`int16`/`uint8`), paletas de renderização (`surfarray.blit_array`), algoritmos de preenchimento em `territory_fill.py` e síntese de áudio procedural em `audio.py`. |
| **Pillow** | `10.0.0` | Leitura dos frames do GIF animado do tema Arte (GIF) e carregamento da skin personalizada desenhada pelo jogador. |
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
| [docs/ESQUEMA.md](docs/ESQUEMA.md) | Esquema completo de classes e funções. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Arquitetura modular e fluxo de execução (em inglês). |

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

### **Auditoria completa de lógica de jogo — fases 1 a 7** (2026-12-10)
- **Multiplayer LAN:** host autoritativo com snapshot a ~20 Hz (diff RLE da grade), ressincronização por gap de sequência, desconexão como eliminação real, timeout de heartbeat de 5 s e revanche sem fechar sockets. Formatos FFA **1v1, 2v2 e 4v4** (até 8 jogadores).
- **Regra do Paper.io:** passar sobre o próprio rastro **não mata** (jogador, humano remoto ou bot). Só morre quem tem o rastro cortado por outro.
- **Território:** claim pinta a trilha fina (sem faixa extra), flood exclui o halo externo, ponte de claim não atravessa terra inimiga, respawn encontra bolsos pequenos, claim rápido não é mais descartado.
- **IA/bots:** amostragem uniforme, retorno preferindo o próprio território, evade com lookahead 28, sem reversão de 180°, intercept validado e anti-stuck corrigido. Jogador: toque de direção vence a tecla segurada; tecla vale no countdown.
- **Mapas e progressão:** 27 estados em ordem crescente de área geográfica real (1 DF → 27 Amazonas); campanha começa no nível 1; vitória no 27 encerra a campanha.
- **Temas de interface:** Tema Padrão (padrão), Arte (mapa do Brasil em papel, JPG estático), Arte (GIF) (a mesma arte animada, 49 frames) e Tema Natalino, com persistência em `save.json`.
- **Verificação:** **165 testes passando** (`pytest`), `pyflakes` limpo, boot headless de 6 s sem crash. Detalhes em [AUDITORIA_CORRECAO.md](AUDITORIA_CORRECAO.md).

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
- Deslize na barreira segue o contorno vetorial do estado (não a grade em escada). Sem saltos, sem inversão de lado; liberação apenas com folga e direção para o interior.
- Conquista por scanline: interior completo, sem retalhos inimigos e sem buracos.
- Reescrita completa de README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

### **v1.3.17** (2026-11-29)
- Deslize na barreira segue o contorno vetorial do estado (não a grade em escada). Sem saltos, sem inversão de lado; liberação apenas com folga e direção para o interior.
- Conquista por scanline: interior completo, sem retalhos inimigos e sem buracos.
- Reescrita completa de README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

---

## 📄 Licença

Este projeto está licenciado sob a **MIT License**. Sinta-se livre para estudar, modificar e contribuir com o desenvolvimento.

> Desenvolvido com ❤️ e Python.
