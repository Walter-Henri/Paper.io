# Diagramas atômicos — PAPERWORLDS 1.3.17

Inventário gerado a partir do código-fonte. Cada módulo lista imports, constantes, classes, métodos, funções livres, bibliotecas e APIs usadas, chamadas e gatilhos.

Complementos: [ESQUEMA.md](ESQUEMA.md) · [ARQUITETURA.md](ARQUITETURA.md) · [BIBLIOTECAS.md](BIBLIOTECAS.md)

---

## 0. Resumo do jogo (regras e interação)

### 0.1 Vitória

| Condição | Onde | Efeito |
|----------|------|--------|
| `world.count_owned(e.id) >= arena_cells` | `GameSession.update` | `_finish(won=(e is player))` |
| Player pinta 100% da área jogável | idem | `won=True`, `finished=True` |
| Bot pinta 100% | idem | `won=False`, `finished=True` (derrota do player) |

### 0.2 Derrota / eliminação

| Condição | Onde | Efeito |
|----------|------|--------|
| Cabeça toca trilha **alheia** | `collision.check_collisions` | `victim.kill()`, território pode ir ao killer |
| Player sem espaço de respawn | `GameSession._respawn` | `permanent_out=True`, `_finish(won=False)` |
| Bot sem espaço de respawn | `_respawn` | `permanent_out=True` (só aquele bot); partida segue |
| Escudo ativo no player | `check_collisions` | ignora hit de trilha inimiga |

Autocolisão de trilha: **não mata** (regra em `collision.py`).

### 0.3 Níveis

| Item | Valor no código |
|------|-----------------|
| Nível inicial | `save["level"]` ou `1` |
| Teto de nível | **nenhum** (inteiro cresce a cada vitória) |
| Mapa do nível | `STATE_ORDER[(level-1) % len(STATE_ORDER)]` — **27 estados**, ciclo |
| Bots por partida | `NUM_BOTS = 8` |
| Dificuldade dos bots | `promote_tier` a cada 2 fases + `evolve_for_level` a cada fase |

### 0.4 Interação usuário ↔ computador

```mermaid
flowchart LR
  U[Usuário] -->|teclado mouse| PygameEvent
  PygameEvent --> MainLoop
  MainLoop -->|estado menu| MainMenu
  MainLoop -->|estado select| SkinSelect
  MainLoop -->|estado playing| GameSession
  MainLoop -->|estado gameover| GameOverScreen
  GameSession -->|simulação 60Hz| World
  GameSession -->|IA| Bot
  MainLoop -->|render| pygame_display
  pygame_display --> U
  MainLoop -->|save JSON| Disk
  Disk --> U
```

| Entrada | Gatilho | Ação |
|---------|---------|------|
| Clique / Enter em "Jogar" | `MainMenu.handle_event` | `STATE_SELECT` |
| Confirmar skin | `SkinSelect` → `confirm` | cria `GameSession`, `countdown=3` |
| Setas / WASD | `Player.handle_input` | `set_direction` |
| P | `KEYDOWN K_p` | pausa |
| Esc | `KEYDOWN K_ESCAPE` | volta ao menu |
| M | `KEYDOWN K_m` | `audio.toggle` |
| F11 / Alt+Enter | `KEYDOWN` | fullscreen |
| QUIT / Alt+F4 | `pygame.QUIT` | save + `sys.exit` |
| Fim de partida | `session.finished` | `STATE_GAMEOVER` |
| "Próximo nível" | `GameOverScreen` | `level+=1`, nova sessão, countdown |

### 0.5 Loop principal (gatilhos de frame)

```mermaid
sequenceDiagram
  participant CLK as clock.tick_busy_loop
  participant EV as pygame.event.get
  participant SIM as while _sim_acc >= TARGET_DT
  participant DRAW as draw + flip
  CLK->>EV: frame_dt
  EV->>EV: handle por estado
  SIM->>SIM: update FIXED_DT 1/60
  Note over SIM: countdown ou session.update
  DRAW->>DRAW: menu/select/session/hud/gameover
  DRAW->>DRAW: pygame.display.flip
```

---

## 1. Bibliotecas externas e padrão

### 1.1 Externas

| Biblioteca | Módulos que importam | APIs usadas no projeto |
|------------|----------------------|------------------------|
| **pygame** | main, game, player, bot, menus, hud, assets, audio, camera, particles, powerups, sprite_manager | `init`, `quit`, `display.set_mode`, `set_caption`, `flip`, `Surface`, `SRCALPHA`, `draw.rect/circle/line/polygon`, `font.Font`, `event.get`, `KEYDOWN`, `QUIT`, `MOUSEBUTTONDOWN`, `key.get_pressed`, `key.get_mods`, `K_*`, `KMOD_*`, `FULLSCREEN`, `SCALED`, `DOUBLEBUF`, `time.Clock`, `tick_busy_loop`, `mixer`, `image.load`, `transform.scale`, `Rect` |
| **numpy** | audio | arrays para buffer de som sintético |

### 1.2 Biblioteca padrão

| Módulo | Usado em | Uso |
|--------|----------|-----|
| `sys` | main | `path`, `exit` |
| `os` | main, brazil_maps, sprite_manager, assets | paths |
| `json` | main, brazil_maps, sprite_manager | save/load, outlines, sprites |
| `math` | vários | `hypot`, `sin`, `cos`, `ceil`, `radians`, `sqrt` |
| `random` | game, menus, bot | spawns, nomes, IA |
| `threading` | game | claim assíncrono |
| `logging` | log_setup, sprite_manager | logs |
| `pathlib.Path` | sprite_manager | paths |
| `dataclasses` | difficulty | `@dataclass` |
| `collections.deque` | world | filas |
| `typing` | vários | anotações |

---

## 2. main.py

### Imports

```
sys, os, json, math, pygame
src.core.log_setup.configure_logging
src.config.game_config: SCREEN_WIDTH, SCREEN_HEIGHT, FPS, WINDOW_TITLE, SKINS, SAVE_FILE
src.systems.assets.Assets
src.systems.audio.AudioManager
src.systems.sprite_manager.sprite_manager
src.core.game.GameSession
src.ui.hud.HUD
src.ui.menus: MainMenu, SkinSelect, GameOverScreen
```

### Constantes

`STATE_MENU`, `STATE_SELECT`, `STATE_PLAYING`, `STATE_GAMEOVER`, `TARGET_DT=1/60`, `MAX_DT`

### Funções

| Função | Chama | Quando |
|--------|------|--------|
| `_load_save()` | `open`, `json.load` | início de `main` |
| `_write_save(data)` | `open`, `json.dump` | quit / checkpoints |
| `_quit()` | `pygame.quit`, `sys.exit` | fechar |
| `main()` | loop completo | `__main__` |

### Máquina de estados

```mermaid
stateDiagram-v2
  [*] --> menu
  menu --> select: Jogar
  menu --> menu: Tela Cheia / Como Jogar
  menu --> [*]: Sair
  select --> menu: back
  select --> playing: confirm + countdown 3s
  playing --> menu: Esc
  playing --> gameover: session.finished
  gameover --> select: restart
  gameover --> menu: menu
  gameover --> playing: next_level + countdown
```

---

## 3. src/config/game_config.py

Constantes exportadas (sem imports de projeto):

`SCREEN_WIDTH`, `SCREEN_HEIGHT`, `FPS`, `WINDOW_TITLE`, `GAME_VERSION`, `CELL_SIZE`, `WORLD_COLS`, `WORLD_ROWS`, `WORLD_WIDTH`, `WORLD_HEIGHT`, `PLAYER_SPEED`, `PLAYER_RADIUS`, `TRAIL_WIDTH`, `TRAIL_SAMPLE_DIST`, `MIN_CLAIM_POINTS`, `CLOSE_THRESHOLD`, `RESPAWN_CLEAR_RADIUS_CELLS`, `RESPAWN_SEED_RADIUS_CELLS`, `BOT_SPEED_BASE`, `NUM_BOTS`, `AI_THINK_*`, `AI_HUNT_RANGE`, `AI_DANGER_RANGE`, `BOT_NAMES`, `KILL_RADIUS`, `CAMERA_LERP`, cores, `DIR_*`, `SKINS`, `SAVE_FILE`.

Valores-chave: mapa **882×882** células, **6 px**, **8 bots**, player **155** px/s, respawn raio **4**.

---

## 4. src/config/difficulty.py

**Imports:** `dataclasses.dataclass`, `typing.List`

**Classe `DifficultyProfile`:** `name`, `speed_multiplier`, `think_interval`, `hunt_range_factor`, `danger_range_factor`, `max_trail_factor`, `intercept_prob`, `hunt_prob`, `powerup_max_dist`, `lookahead_steps`, `priority_types`

| Função | Comportamento |
|--------|----------------|
| `get_profile(name)` | facil / medio / dificil |
| `promote_tier(name, level)` | sobe tier a cada 2 níveis |
| `evolve_for_level(profile, level)` | afia atributos por fase |

**Gatilho:** `GameSession.__init__` por bot.

---

## 5. src/config/sprite_config.py

Exporta `SPRITE_CONFIG` (fallback). Consumido por `SpriteManager`.

---

## 6. src/core/log_setup.py

`configure_logging(debug=False)` → `logging.basicConfig`. Gatilho: início de `main` (`--debug`).

---

## 7. src/core/brazil_maps.py

**Imports:** `json`, `math`, `os`, `typing`, `WORLD_WIDTH`, `WORLD_HEIGHT`

| Função | Papel |
|--------|-------|
| `_load_outlines` | JSON dos contornos |
| `get_state_polygon` | polígono bruto |
| `project_polygon` | escala no mundo |
| `_simplify_ring` | remove microsegmentos |
| `_angle_at` | ângulo no vértice |
| `_chamfer_ring` | corta pontas agudas |
| `_smooth_polygon` | pipeline |
| `state_arena_polygon` | polígono final |
| `point_in_polygon` | ray-casting |

`STATE_ORDER`: **27** estados (ciclo de mapas).

**Gatilho:** `GameSession.__init__` → `apply_arena_polygon`.

---

## 8. src/core/game.py

**Imports:** `random`, `math`, `threading`, `pygame`, difficulty, game_config, World, Player, Bot, brazil_maps, Camera, collision, particles, powerups, `WALL_SLIDE_SPEED_MULT`

### `_ClaimTask`

`start(world, points, owner_id)` → thread → `claim_polygon`; sincronizado em `_join_pending_claim`.

### `GameSession`

| Método | Papel / gatilho |
|--------|-----------------|
| `__init__(skin, level)` | monta mundo, player, 8 bots, PU, câmera |
| `update(dt, keys)` | tick 1/60 completo |
| `draw(...)` | render da partida |
| `_update_trail_async` | trilha + claim |
| `_join_pending_claim` | aplica claim da thread |
| `_async_claim` | inicia thread se trilha longa |
| `_respawn` | renasce ou `permanent_out` |
| `_award_territory` | `transfer_owner` pós-kill |
| `_finish(won)` | encerra partida |
| `_player_on_edge` | detecção de borda |
| `_bomb_claim` / `_bot_bomb_claim` | tinta em disco |
| `_push_notif` | HUD |

```mermaid
flowchart TD
  A[_join_pending_claim] --> B[handle_input]
  B --> C[speed * PU]
  C --> D[entities loop]
  D --> E{alive?}
  E -->|não| F[_respawn ou skip]
  E -->|sim| G[update_ai se Bot]
  G --> H[resolve_motion *1.5 se slide]
  H --> I[trilha / claim]
  I --> J[check_collisions]
  J --> K[award + kill]
  K --> L[PU + particles]
  L --> M{owned >= arena?}
  M -->|sim| N[_finish]
```

---

## 9. src/entities/trail.py

`Trail`: `add_point`, `clear`, `is_near_start` (+ filtro de jitter).

---

## 10. src/entities/player.py

**Imports:** `pygame`, game_config, `Trail`

**Entity:** `set_direction`, `update_trail_and_claim`, `kill`, `draw`, `draw_name_tag`  
**Player(Entity):** `handle_input(keys)` ← WASD/setas

---

## 11. src/entities/bot.py

**Bot(Entity):** `update_ai(dt, world, entities, powerup_items)` — FSM explore / claim / hunt / flee; usa `DifficultyProfile`.

---

## 12. src/entities/world.py

**Export:** `WALL_SLIDE_SPEED_MULT = 1.5`

**Público:** `resolve_motion`, `claim_enclosed_area`, `claim_polygon`, `transfer_owner`, `clear_owner`, `apply_arena_polygon`, `seed_starting_territory`, `has_clear_respawn_space`, `random_unowned_point`, `is_playable_point`, `set_owner_cell`, `count_owned`, …

**Deslize interno:** `_near_wall`, `_slide_motion`, `_slide_on_outline`, `_outline_hit`, `_outline_travel`, `_walk_safe`, `_nudge_inward`, `_clamp_to_playable`, `_outline_axes_smooth`, `_rect_axes*`

**Claim interno:** `_rasterize_segment`, `_seal_diagonal_gaps`, `_bridge_endpoints`, scanline

```mermaid
flowchart TD
  RM[resolve_motion] --> N{livre?}
  N -->|sim| FREE
  N -->|não| SM[_slide_motion]
  SM --> O{outline?}
  O -->|sim| SO[_slide_on_outline → hit → travel → inset]
  O -->|não| WS[_walk_safe]
```

```mermaid
flowchart TD
  CP[claim_polygon] --> R[raster]
  R --> S[seal]
  S --> B[bridge]
  B --> SC[scanline]
  SC --> P[set_owner_cell]
```

---

## 13. src/systems/collision.py

`_point_to_segment_dist` · `check_collisions(entities, player, shield_active)` → lista `(killer, victim)`.

---

## 14–19. Demais systems

| Módulo | Classe / API | Gatilho |
|--------|--------------|---------|
| camera.py | `Camera.update`, `world_to_screen` | cada tick / draw |
| particles.py | `emit_claim/death/burst`, `update`, `draw` | claim, kill, bomba |
| powerups.py | `PowerUpManager.update`, multipliers, shield/eagle | coleta por proximidade |
| assets.py | `Assets.font` | UI |
| audio.py | `play`, `toggle` | menus e eventos |
| sprite_manager.py | `get`, `get_scaled`, `preload` | skins / ícones |

---

## 20. src/ui/menus.py

| Classe | Métodos | Saídas de ação |
|--------|---------|----------------|
| `MainMenu` | `update`, `handle_event`, `draw`, `_draw_help` | play, quit, fullscreen, help |
| `SkinSelect` | `handle_event`, `get_skin`, `draw` | confirm, back |
| `GameOverScreen` | `set_stats`, `handle_event`, `draw` | restart, menu, next_level |

Home mostra `GAME_VERSION`.

---

## 21. src/ui/hud.py

`HUD.draw` → `_draw_top_bar`, `_draw_ranking`, `_draw_powerup_panel`, `_draw_state_badge`, `_draw_predator_badge`, `_draw_minimap`, `_draw_predator_stats`, `_draw_danger`, `_draw_shield_indicator`, `_draw_notifications`, `_draw_pause`.

---

## 22. Dependências de import (projeto)

```mermaid
flowchart TB
  main --> log_setup
  main --> game_config
  main --> Assets
  main --> AudioManager
  main --> sprite_manager
  main --> GameSession
  main --> HUD
  main --> MainMenu
  main --> SkinSelect
  main --> GameOverScreen
  GameSession --> World
  GameSession --> Player
  GameSession --> Bot
  GameSession --> brazil_maps
  GameSession --> Camera
  GameSession --> check_collisions
  GameSession --> ParticleSystem
  GameSession --> PowerUpManager
  GameSession --> difficulty
  Bot --> Player
  Player --> Trail
  collision --> Player
  Assets --> sprite_manager
  sprite_manager --> sprite_config
```

---

## 23. Tabela global de gatilhos

| Evento | Condição | Cadeia |
|--------|----------|--------|
| Início de nível | confirm / next_level | `GameSession.__init__` + `countdown=3` |
| Fim contagem | `countdown<=0` | libera `session.update` |
| Movimento | tecla ou IA | `set_direction` → `resolve_motion` |
| Deslize | borda do mapa | `slide_sign≠0`, velocidade ×1.5 |
| Pintar | trilha fecha | `claim_polygon` scanline |
| Eliminação | cabeça ∩ trilha alheia | `check_collisions` → `kill` → `transfer_owner` |
| Respawn | timer de morte | `_respawn` ou `permanent_out` |
| Vitória | owned ≥ 100% arena | `_finish` |
| Game over player | sem respawn ou bot 100% | `STATE_GAMEOVER` |
| Power-up | overlap | timers / bomba |
| Save | quit / fim | `_write_save` |

---

## 24. Interação por estado da UI

| Estado | Input | Saída |
|--------|-------|-------|
| menu | setas, enter, clique, F11, M | menu + versão |
| select | setas, enter, esc | skins |
| playing + countdown | — | overlay 3-2-1 |
| playing | WASD, P, Esc, M | mundo + HUD |
| paused | P, Esc | overlay pausa |
| gameover | restart / menu / next | stats + reason |

---

*Alinhado ao código 1.3.17. Atualizar junto com o CHANGELOG quando o código mudar.*
