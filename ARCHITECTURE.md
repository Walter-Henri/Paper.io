# ARCHITECTURE.md — TerritórIO: Edição Brasil

Documentação da arquitetura modular do projeto.  
**Versão:** `1.4.5` &nbsp;|&nbsp; [Histórico de alterações →](CHANGELOG.md)

---

## Estrutura de diretórios

```
territorIO/
├── main.py                        ← Ponto de entrada; loop principal; máquina de estados
├── iniciar.sh                     ← Instalação e inicialização automática (Ubuntu/Linux)
├── requirements.txt               ← Dependências Python
├── territorio_save.json           ← Criado automaticamente ao jogar
│
├── README.md                      ← Apresentação do projeto
├── ARCHITECTURE.md                ← Este documento
├── DOCUMENTACAO.md                ← Documentação técnica completa em português
├── CHANGELOG.md                   ← Histórico de versões e correções de bugs
│
├── assets/
│   ├── data/
│   │   └── sprites.json           ← Configuração externa de sprites (JSON) ⭐
│   ├── fonts/
│   │   ├── Kenney Future.ttf      ← Fonte principal (CC0)
│   │   └── Kenney Future Narrow.ttf
│   ├── audio/
│   │   └── *.ogg                  ← SFX Kenney (CC0)
│   ├── animations/                ← Spritesheets de animação (futuro)
│   └── sprites/
│       ├── players/               ← Sprites do jogador (PNG opcional)
│       ├── bots/                  ← Sprites dos bots (PNG opcional)
│       ├── powerups/              ← 6 ícones SVG (size_up, speed, bomb, shield, eagle, magnet) ⭐
│       ├── effects/               ← Efeitos visuais (PNG opcional)
│       ├── backgrounds/           ← Fundos (PNG opcional)
│       └── ui_kenney/             ← Botões e ícones Kenney (CC0)
│
├── src/
│   ├── config/
│   │   ├── game_config.py         ← Todas as constantes do jogo
│   │   ├── sprite_config.py       ← Configuração Python de fallback dos sprites
│   │   └── difficulty.py          ← Perfis de dificuldade dos bots ⭐
│   │
│   ├── core/
│   │   ├── game.py                ← Núcleo da partida (GameSession)
│   │   ├── brazil_maps.py         ← Polígonos dos 27 estados brasileiros
│   │   └── log_setup.py           ← Configuração centralizada de logging ⭐
│   │
│   ├── entities/
│   │   ├── trail.py               ← Trilha das entidades
│   │   ├── world.py               ← Grade de território (ownership grid)
│   │   ├── player.py              ← Entity base + Player controlado
│   │   └── bot.py                 ← IA com FSM de 6 estados ⭐
│   │
│   ├── network/
│   │   └── lan.py                 ← Multiplayer LAN: LanServer, LanClient, sanitize_nickname ⭐
│   │
│   ├── systems/
│   │   ├── assets.py              ← Carregamento de fontes
│   │   ├── audio.py               ← SFX (arquivo + procedural via numpy)
│   │   ├── camera.py              ← Câmera suave + zoom Eagle Eye
│   │   ├── particles.py           ← Sistema de partículas visuais
│   │   ├── collision.py           ← Detecção de colisões trilha→cabeça
│   │   ├── powerups.py            ← Ciclo de vida dos power-ups
│   │   ├── territory_fill.py      ← Flood fill / scanline do claim ⭐
│   │   └── sprite_manager.py      ← Gerenciador centralizado de sprites ⭐
│   │
│   └── ui/
│       ├── hud.py                 ← HUD, ranking, minimapa, badge Predador
│       ├── lan_lobby.py           ← Lobby LAN: criar/entrar em sala, formato, bots, cores ⭐
│       └── menus.py               ← 5 telas de interface
│
└── tests/
    ├── __init__.py
    ├── run_tests.py               ← Runner sem dependência de pytest
    ├── test_world.py              ← World
    ├── test_trail.py              ← Trail
    ├── test_difficulty.py         ← DifficultyProfile
    ├── test_collision.py          ← collision (requer pytest)
    ├── test_sprite_manager.py     ← SpriteManager (requer pytest)
    ├── test_lan_sync.py           ← Sincronização host/cliente
    ├── test_powerups_lan.py       ← Coletáveis no multiplayer
    ├── test_map_order.py          ← Ordem dos mapas por área
    ├── test_level_progression.py  ← Progressão 1 → 27
    ├── test_interface_theme.py    ← Tema Padrão / Arte / Arte (GIF) / Tema Natalino
    ├── test_arte_gif_theme.py       ← Arte (GIF): registro, animação, fallback
    ├── test_christmas_theme.py    ← Tema Natalino: registro, persistência, assets
    ├── test_lan_color_selection.py ← Seleção exclusiva de cores no lobby LAN
    ├── test_menu_defects.py       ← Defeitos visuais do Tema Padrão
    ├── test_stability_formats.py  ← Formatos 1v1/2v2/4v4
    ├── test_self_trail_regression.py ← Próprio rastro não mata
    ├── test_bot_logic_fixes.py    ← IA e movimentação (fase 7)
    └── test_world_lan_fixes.py    ← Território e LAN (fase 7)
```

---

## Responsabilidade de cada módulo

| Módulo | Responsabilidade |
|---|---|
| `main.py` | Inicialização, loop 60 FPS, máquina de estados, integração de sistemas, encerramento seguro |
| `config/game_config.py` | Todas as constantes: resolução, velocidades, cores, skins, dimensões do mundo |
| `config/sprite_config.py` | Configuração Python de fallback dos sprites (usado quando JSON não carrega) |
| `config/difficulty.py` | Perfil de dificuldade dos bots (`dificil`) e evolução por nível |
| `core/game.py` | Partida completa: update, draw, colisões, power-ups, fim de jogo |
| `core/brazil_maps.py` | Polígonos geográficos dos 27 estados + projeção lon/lat → pixels |
| `core/log_setup.py` | Configuração do módulo nativo `logging` (ativado com `--debug`) |
| `entities/trail.py` | Armazenamento de pontos da trilha, distância mínima, is_near_start |
| `entities/world.py` | Grade de ownership, claim_polygon, contagem, seed, clear |
| `entities/player.py` | Classe `Entity` base (com `radius` como `@property`) + `Player` controlado |
| `entities/bot.py` | IA com FSM de 6 estados e integração com `DifficultyProfile` |
| `systems/assets.py` | Fontes Kenney com fallback para SysFont |
| `systems/audio.py` | SFX de arquivo (.ogg) + SFX procedurais sintetizados via NumPy |
| `systems/camera.py` | Seguimento suave (lerp) + offset de câmera |
| `systems/particles.py` | Partículas de burst, trilha capturada e morte |
| `systems/collision.py` | Detecção ponto-segmento, autocolisão ignorada para todos, proteção do escudo |
| `systems/powerups.py` | Spawn, coleta (jogador, bots e humanos remotos), efeitos ativos, bomba, renderização |
| `systems/territory_fill.py` | Flood fill e scanline do claim, buracos internos, máscara do polígono |
| `systems/sprite_manager.py` | Carregamento via JSON externo, cache, fallback, escalonamento, animações |
| `network/lan.py` | Servidor/cliente TCP LAN, snapshot a ~20 Hz, resync de grade, heartbeat |
| `ui/lan_lobby.py` | Lobby LAN: criar/entrar em sala, formato FFA, bots, seleção exclusiva de cores, início da partida |
| `ui/hud.py` | Barra superior, ranking em tempo real, painel de power-ups, Predador, notificações |
| `ui/menus.py` | Menu principal, skin select, pausa, game over, vitória |

---

## Fluxo de execução

```
python main.py [--debug]
│
├── configure_logging(debug)          ← log_setup.py
├── pygame.init() + mixer.init()
├── Assets(), AudioManager()
├── sprite_manager.preload([...])     ← carrega JSON + sprites em cache
├── MainMenu, SkinSelect, GameOverScreen, HUD
│
└── LOOP PRINCIPAL — clock.tick_busy_loop(60)
    │
    ├── dt = raw_dt clampeado a MAX_DT
    │
    ├── EVENTOS pygame.event.get()
    │   ├── QUIT → _write_save() → _quit() → sys.exit(0)
    │   ├── K_F4 + KMOD_ALT → mesmo caminho acima
    │   ├── K_m → audio.toggle()
    │   └── eventos por estado (menu/select/playing/gameover)
    │
    ├── UPDATE por estado
    │   ├── menu      → MainMenu.update(dt)
    │   ├── select    → (passivo)
    │   ├── playing   → GameSession.update(dt, keys)
    │   │               ├── _join_pending_claim (claim da thread anterior)
    │   │               ├── Player.handle_input + speed *= pu_manager.speed_multiplier
    │   │               ├── Bot.update_ai(dt, world, entities, powerup_items)
    │   │               │   └── FSM: evade → return → collect_pu → intercept → hunt → expand
    │   │               ├── World.resolve_motion (todos) + Entity.update_visual
    │   │               ├── GameSession._update_trail_async → World.claim_polygon
    │   │               │   └── trilhas com ≥ 60 pontos vão para _ClaimTask (thread)
    │   │               ├── _join_pending_claim (antes de colisões/bombas/placar)
    │   │               ├── collision.check_collisions(entities, player, shield)
    │   │               ├── PowerUpManager.update(dt, ..., bots, bot_bomb_callback, collectors)
    │   │               │   ├── coleta pelo jogador → _apply()
    │   │               │   └── coleta por bots e humanos remotos → _apply_to_entity()
    │   │               ├── PowerUpManager.update_bot_effects(dt, bots + remote_humans)
    │   │               ├── Entity.score_percent = World.ownership_percent
    │   │               ├── ParticleSystem.update(dt)
    │   │               ├── LAN host → _lan_host_step (snapshot ~20 Hz)
    │   │               ├── LAN cliente → _lan_client_step (aplica snapshot)
    │   │               └── Camera.follow(player.x, player.y, lerp)
    │   └── gameover  → (passivo)
    │
    ├── DRAW por estado
    │   ├── menu      → MainMenu.draw(screen)
    │   ├── select    → SkinSelect.draw(screen)
    │   ├── playing   → GameSession.draw(screen, assets, paused)
    │   │               └── HUD.draw(screen, session, paused)
    │   └── gameover  → GameOverScreen.draw(screen)
    │
    └── pygame.display.flip()
```

---

## Comunicação entre módulos

```
main.py
  │ cria
  ├─► Assets, AudioManager, sprite_manager (global)
  ├─► MainMenu, SkinSelect, GameOverScreen, HUD
  └─► GameSession(skin, level)
        │ contém
        ├─► World
        ├─► Camera
        ├─► ParticleSystem
        ├─► PowerUpManager(world_w, world_h)
        ├─► Player(x, y, skin)  ──────────────► Trail, sprite_manager
        └─► [Bot(x, y, skin, difficulty_profile)]
              │                                  Trail, sprite_manager
              └─► DifficultyProfile (somente leitura)

GameSession.update()
  ├─► _join_pending_claim() (claim da thread anterior)
  ├─► Bot.update_ai(dt, world, entities, powerup_items)
  ├─► World.resolve_motion(x, y, vx, vy, dt, radius, slide_sign)
  ├─► GameSession._update_trail_async(e) ──► World.claim_polygon (síncrono)
  │                                     └─► _ClaimTask (thread, se ≥ 60 pontos)
  ├─► _join_pending_claim() (antes de colisões/bombas/placar)
  ├─► collision.check_collisions(entities, player, shield_active)
  ├─► PowerUpManager.update(..., bots, bot_bomb_callback, collectors)
  ├─► PowerUpManager.update_bot_effects(dt, bots + remote_humans)
  ├─► _lan_host_step(dt)      (só host: snapshot ~20 Hz)
  └─► _lan_client_step(dt)    (só cliente: aplica snapshot do host)

Entity.update_trail_and_claim(world) existe em player.py mas é código
morto: nenhum caminho ativo a chama. O caminho ativo de trilha/claim é
GameSession._update_trail_async.

GameSession.draw()
  ├─► Entity.draw(surface, camera_offset) ──► sprite_manager.get(key)
  ├─► PowerUpManager.draw_world(surface, ox, oy)
  └─► HUD.draw(surface, session, paused)
        ├─► PowerUpManager.draw_hud(...)
        ├─► _draw_predator_badge()
        └─► _draw_minimap(session)
```

---

## Multiplayer LAN (até 8 jogadores simultâneos)

Host autoritativo em TCP na rede local (`src/network/lan.py`,
`src/ui/lan_lobby.py`, `src/core/game.py`).

| Item | Valor |
|------|-------|
| Formatos (FFA, sem times) | 1v1 = 2 slots, 2v2 = 4 slots, 4v4 = 8 slots |
| Máximo simultâneo | 8 jogadores (humanos + bots) |
| Entrada | Menu → Multijogador (LAN) → Criar Sala / Entrar em Sala (IP do host) |
| Lobby do host | Tecla **F** troca o formato; tecla **B** alterna Com Bots / Só PvP |
| Bots na LAN | Preenchem os slots vazios até `total_slots`; PvP sem bots exige 2+ humanos |
| Snapshot do host | ~20 Hz, sempre como heartbeat: diff RLE da grade (grade completa na 1ª transmissão), nome, cor, score, células, power-ups, notificações, `finished`/`winner_id`/`end_reason`, `deaths`/`death_reason`/`killer` |
| Ressincronização | Cliente detecta gap de `seq` e pede a grade completa (`resync`); host reenvia no próximo broadcast |
| Desconexão | Remoto desconectado vira eliminação (`_eliminate`, razão `disconnect`): território volta a neutro, morte contada, sem respawn |
| Heartbeat | Sem estados por 5 s, o cliente encerra por `disconnect` |
| Revanche | Volta ao lobby sem fechar os sockets (`reset_match` / `reset_match_state`) |
| Cliente | Não simula nem semeia power-ups: aplica grade, entidades, trilhas e efeitos do host, com predição local via `World.resolve_motion` |

### Seleção exclusiva de cores no lobby (1.4.4)

Cada jogador escolhe uma cor exclusiva antes da partida, na fileira com as 10 cores dos personagens (`SKINS`, `skin_idx` 0–9) no lobby LAN — clique ou teclas **1–0**. A cor própria aparece com borda dourada e check; as ocupadas, com X e o nome do jogador na lista.

| Item | Valor |
|------|-------|
| Autoridade | Host: `LanServer.request_skin()` / `set_host_skin()` decidem sob lock, por ordem de chegada — o primeiro pedido vence, o outro mantém a cor anterior |
| Mensagens | `join` já leva `skin_idx` (ocupada → host atribui a primeira livre e informa no `welcome`); troca usa a mensagem `skin`; o mapa `player_id → skin_idx` é propagado a todos via `lobby_state` |
| Cliente | Nunca aplica cor otimista: só muda quando o `lobby_state` confirmar |
| Liberação | Trocar libera a cor anterior; sair/desconectar remove a entrada do mapa e o host retransmite o lobby |
| Partida | `start_match` leva as cores; `_init_lan_players()` cria cada entidade com a cor escolhida, com desempate final anti-duplicata; bots usam só as cores livres restantes (nunca cor de humano) |
| Limite | 10 cores para no máximo 8 jogadores LAN (`MAX_LAN_PLAYERS = 8`), então sempre há cor livre; a skin Personalizada (id 99) não participa do lobby LAN |

## Temas de interface (1.4.3)

Configurações → Configurações de Interface, com persistência em `save.json` (`interface_theme`) via `src/systems/theme_manager.py` (`INTERFACE_THEMES`, `is_christmas()`, `get_palette()`):

| Tema | Comportamento |
|------|---------------|
| `padrao` — Tema Padrão | Padrão inicial, sem sprites de background; fundo procedural com grade e partículas |
| `atual` — Arte - mapa do Brasil em papel, arte única | Com `bg.menu` (imagem `menu_paperworlds.jpg`, estática) |
| `arte_gif` — Arte (GIF) - mapa do Brasil em papel, arte única | A mesma arte em GIF animado (`bg.menu_gif` → `menu_paperworlds.gif`, 49 frames, único background animado do jogo), via `get_animated()`; se o GIF faltar, o menu cai no JPG estático sem crash |
| `natalino` — Tema Natalino | Background do menu com arte PaperWorld de Natal (`bg.menu_natal` — `interface_natal.png`, substituído em 2026-12-11 mantendo o nome do arquivo) e demais backgrounds recuperados da versão antiga (`bg.select`, `bg.gameover`, `bg.victory` — `selecao_natal.jpeg`, `vitoria_natal.jpeg`, `eliminado_natal.jpeg`), neve caindo (`draw_snow`, 45 flocos) e paleta natalina; `bg.game` (`fundo_natal.jpeg`) está registrado, mas a arena continua procedural — nenhum código desenha fundo nela |

O botão Background (`toggle_bg()`): de Natalino volta para Padrão; de Padrão vai para Atual. Sem o asset natalino, o menu cai no fundo procedural, sem crash. Skins natalinas não existem como arquivos (só `path: null` no `sprites.json` antigo); o tema cobre backgrounds, neve e paleta, não skins.

---

## Hierarquia de classes das entidades

```
Entity  (src/entities/player.py)
│   ├── id, x, y, color, speed, direction
│   ├── trail: Trail
│   ├── alive, outside, drawing, kills, score_percent
│   ├── @property radius → PLAYER_RADIUS
│   ├── set_direction(dx, dy)              ← permite virar 180°
│   ├── update_visual(dt)
│   ├── update_trail_and_claim(world)      ← código morto (ver acima)
│   ├── kill()                             ← limpa trilha/efeitos, restaura speed
│   └── draw(surface, camera_offset)
│
├── Player(Entity)  (src/entities/player.py)
│   ├── skin_id, skin_name
│   ├── handle_keydown(key)                ← buffer de direção; vale no countdown
│   └── handle_input(keys)                 ← toque de direção vence tecla segurada
│
└── Bot(Entity)  (src/entities/bot.py)
    ├── _profile: DifficultyProfile
    ├── difficulty: float
    ├── state: str  ("expand"|"return"|"collect_pu"|"intercept"|"hunt"|"evade")
    ├── bot_effects: dict
    ├── update_ai(dt, world, entities, powerup_items)
    ├── _do_expand / _do_return / _do_evade
    ├── _best_powerup(items, entities) → utilidade
    ├── _find_hunt_target / _find_intercept
    ├── _assess_danger / _threat_direction
    ├── _steer_to / _strategic_turn / _best_direction_toward_own
    ├── _force_unstick
    └── draw(surface, camera_offset)
```

---

## Sistema de Sprites

### Pipeline de carregamento

```
assets/data/sprites.json          ← fonte primária (JSON externo)
         │  falha/ausente
         ▼
src/config/sprite_config.py       ← fonte secundária (Python fallback)
         │
         ▼
SpriteManager._load_surface(path, cfg)
         │  arquivo não encontrado ou corrompido
         ▼
SpriteManager._get_fallback()     ← círculo cinza 28×28 px (nunca trava o jogo)
         │
         ▼
SpriteManager._cache[key]         ← armazenado; reutilizado em chamadas seguintes
```

### Como adicionar um sprite (3 passos)

**1.** Coloque o PNG em `assets/sprites/<categoria>/meu_sprite.png`

**2.** Registre em `assets/data/sprites.json`:
```json
"player.skin_nova": {
    "descricao": "Minha skin personalizada",
    "path":      "assets/sprites/players/meu_sprite.png",
    "scale":     1.0,
    "width":     null,
    "height":    null,
    "opacity":   255,
    "frames":    1,
    "fps":       0,
    "loop":      false,
    "categoria": "player"
}
```

**3.** Use em qualquer módulo:
```python
from src.systems.sprite_manager import sprite_manager
surf = sprite_manager.get("player.skin_nova")
surface.blit(surf, (x, y))
```

Nenhum outro arquivo precisa ser alterado.

### Métodos públicos do SpriteManager

| Método | Descrição |
|---|---|
| `get(key)` | Retorna Surface do sprite; usa cache; fallback se ausente |
| `get_scaled(key, w, h)` | Retorna Surface redimensionada; cache por dimensão |
| `get_animation(key)` | Retorna `AnimationState` para sprites animados |
| `preload(keys)` | Pré-carrega lista de sprites antes do loop principal |
| `invalidate(key)` | Remove do cache (força recarregamento) |
| `reload_config()` | Relê JSON e limpa cache (hot-reload em desenvolvimento) |
| `list_sprites(categoria)` | Lista chaves registradas, com filtro opcional |

---

## Sistema de Dificuldade dos Bots

Todos os bots utilizam o perfil máximo (`"dificil"`), evoluindo progressivamente por nível via `evolve_for_level`:

```
Partida solo (8 bots; na LAN o nº de bots depende do formato e dos humanos)
└── DifficultyProfile("dificil")
        speed_multiplier=1.08, think_interval=0.14s, hunt_prob=45%, intercept_prob=40%
```

A diferença está na **qualidade das decisões**:
- Bots reavaliam cerca de 7× por segundo (`think_interval=0.14s`) e escalam com o nível do estado.
- Bots difíceis preveem 4 passos à frente na interceptação vs 1 passo dos fáceis
- Bots difíceis buscam power-ups até 260 px de distância vs 110 px dos fáceis

---

## Grafo de dependências (sem circulares)

```
game_config    ←── todos os módulos
sprite_config  ←── sprite_manager (fallback)
difficulty     ←── bot, game
log_setup      ←── main
trail          ←── player
world          ←── player, bot, game
territory_fill ←── world
player         ←── bot (herda Entity), game, collision
bot            ←── game
collision      ←── game
camera         ←── game
particles      ←── game
powerups       ←── game
brazil_maps    ←── game
sprite_manager ←── player, bot, powerups
assets         ←── hud, menus, main
audio          ←── main
hud            ←── main
menus          ←── main
lan            ←── game, lan_lobby
lan_lobby      ←── main
```

---

## Correções de bugs por versão

| Versão | Bug | Arquivo | Correção |
|---|---|---|---|
| **1.3.1** | `AttributeError: 'Bot' object has no attribute 'radius'` | `entities/player.py` | Adicionado `@property radius` na classe `Entity` |

---

## Executando o projeto

```bash
# Ubuntu/Linux (recomendado — cria venv automaticamente)
chmod +x iniciar.sh && ./iniciar.sh

# Manual (qualquer SO)
pip install pygame>=2.5.0 numpy>=1.24.0
python main.py

# Com logging verbose
python main.py --debug

# Testes (sem pytest)
python tests/run_tests.py

# Testes completos (com pytest) — 165 passed
pip install pytest && python -m pytest tests/ -v
```

**Controles:** `WASD` / Setas → mover &nbsp;|&nbsp; `P` → pausar &nbsp;|&nbsp; `M` → mute &nbsp;|&nbsp; `ESC` → menu
