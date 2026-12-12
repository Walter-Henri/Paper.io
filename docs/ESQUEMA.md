# Esquema do código — PAPERWORLDS 1.6.2

Catálogo de constantes, classes e funções. O diagrama correspondente está em [DIAGRAMAS.md](DIAGRAMAS.md).

## main.py

| Nome | Tipo | Papel |
|------|------|-------|
| `STATE_MENU` | const | Tela inicial |
| `STATE_SELECT` | const | Escolha de personagem |
| `STATE_PLAYING` | const | Partida |
| `STATE_GAMEOVER` | const | Fim |
| `TARGET_DT` | const | 1/60 s |
| `MAX_DT` | const | Teto do quadro acumulado |
| `_load_save()` | função | Lê `territorio_save.json` |
| `_write_save(data)` | função | Grava o save |
| `_quit()` | função | Encerra o pygame |
| `main()` | função | Loop de eventos, simulação e desenho |

## src/config/game_config.py

| Constante | Valor |
|-----------|-------|
| `SCREEN_WIDTH` / `SCREEN_HEIGHT` | 1280 / 720 |
| `FPS` | 60 |
| `WINDOW_TITLE` | PAPERWORLDS |
| `GAME_VERSION` | 1.6.2 |
| `CELL_SIZE` | 6 |
| `WORLD_COLS` / `WORLD_ROWS` | 764 / 764 |
| `WORLD_WIDTH` / `WORLD_HEIGHT` | 4584 / 4584 |
| `PLAYER_SPEED` | 155 |
| `PLAYER_RADIUS` | 9 |
| `TRAIL_WIDTH` | 5 |
| `TRAIL_SAMPLE_DIST` | 3.5 |
| `MIN_CLAIM_POINTS` | 10 |
| `CLOSE_THRESHOLD` | 22 |
| `RESPAWN_CLEAR_RADIUS_CELLS` | 4 |
| `RESPAWN_SEED_RADIUS_CELLS` | 4 |
| `STARTING_LIVES` | 4 |
| `WIN_PERCENT` | 99.5 |
| `BOT_SPEED_BASE` | 125 |
| `NUM_BOTS` | 8 (solo; na LAN, o nº de bots depende do formato) |
| `MATCH_FORMATS` | 1v1 = 2 slots, 2v2 = 4 slots, 4v4 = 8 slots (FFA, sem times) |
| `MAX_LAN_PLAYERS` | 8 |
| `PU_MAX_ITEMS` | 26 |
| `AI_THINK_MIN` / `AI_THINK_MAX` | 0.18 / 0.45 |
| `AI_HUNT_RANGE` | 160 |
| `AI_DANGER_RANGE` | 90 |
| `BOT_NAMES` | lista de apelidos |
| `KILL_RADIUS` | raio da cabeça contra a trilha |
| `SELF_IMMUNITY_POINTS` / `MIN_SELF_TRAIL` | legado; fase 7: o próprio rastro nunca mata |
| `CAMERA_LERP` | suavização da câmera |
| `BG_COLOR` `GRID_COLOR` `WHITE` `BLACK` `YELLOW` `RED` `GREEN` | cores |
| `DIR_UP` `DIR_DOWN` `DIR_LEFT` `DIR_RIGHT` `DIRECTIONS` | vetores unitários |
| `SKINS` | lista de personagens |
| `SAVE_FILE` | `territorio_save.json` |

## src/config/difficulty.py

Classe `DifficultyProfile` (dataclass congelada).

Campos: `name`, `speed_multiplier`, `think_interval`, `hunt_range_factor`, `danger_range_factor`, `max_trail_factor`, `intercept_prob`, `hunt_prob`, `powerup_max_dist`, `lookahead_steps`, `priority_types`.

| Nome | Tipo | Papel |
|------|------|-------|
| `DIFFICULTIES` | dict | Chave `dificil` |
| `DEFAULT_DIFFICULTY` | const | `dificil` |
| `_TIERS` | const | `("dificil",)` |
| `get_profile(name)` | função | Sempre retorna `DIFFICULTIES["dificil"]` |
| `promote_tier(name, level)` | função | Sempre retorna `"dificil"` |
| `evolve_for_level(profile, level)` | função | Interpola o perfil com o tier promovido |

## src/config/sprite_config.py

`SPRITE_CONFIG`: dicionário. Cada chave tem `path`, `scale`, `width`, `height`, `opacity`, `frames`, `fps`, `loop`.

Chaves: `player.default`, `player.shield`, `bot.default`, `powerup.size_up`, `powerup.speed`, `powerup.bomb`, `powerup.shield`, `powerup.eagle`, `effect.explosion`, `effect.particle`, `ui.predator_badge`, `ui.btn_blue`, `ui.btn_green`, `ui.btn_red`, `ui.btn_yellow`, `ui.star`, `bg.menu`, `bg.game`, `player.idle`, `bot.idle`.

`path` None significa desenho procedural no `SpriteManager`.

## src/core/log_setup.py

| Nome | Papel |
|------|-------|
| `_ROOT` | pasta do projeto |
| `configure_logging(debug, log_file)` | console e arquivo |

## src/core/brazil_maps.py

| Nome | Papel |
|------|-------|
| `_DATA` | caminho do geojson embutido ou externo |
| `_load_outlines()` | carrega anéis lon/lat |
| `STATES` | dict nome → anel |
| `STATE_ORDER` | 27 unidades, ordem das fases |
| `get_state_polygon(name)` | anel cru |
| `project_polygon(polygon, screen_w, screen_h, margin)` | lon/lat → pixels do mundo |
| `_simplify_ring(ring)` | reduz vértices |
| `_angle_at(prev, curr, nxt)` | ângulo no vértice |
| `_chamfer_ring(ring)` | chanfra cantos agudos |
| `_smooth_polygon(pts)` | suaviza o anel projetado |
| `state_arena_polygon(name, world_w, world_h, margin)` | polígono jogável |
| `point_in_polygon(px, py, poly)` | ray casting |

## src/core/game.py

### `_ClaimTask`

| Método | Papel |
|--------|-------|
| `__init__` | thread, pontos, resultado |
| `start(world, points, owner_id)` | dispara `claim_polygon` |
| `join()` | espera e devolve células conquistadas |

### `GameSession`

| Método | Papel |
|--------|-------|
| `__init__(skin, level)` | mundo, player, bots, câmera, efeitos, estado da fase |
| `_spawn_player()` | território inicial do jogador |
| `_spawn_bots()` | cria os bots (solo: 8; LAN: conforme slots e humanos) |
| `_trim_or_fill_bots()` | ajusta bots ao formato após conhecer os humanos (LAN) |
| `_join_pending_claim()` | aplica claim pendente antes de ler o grid |
| `_async_claim(e, trail_points)` | agenda ou executa o claim |
| `update(dt, keys)` | um passo de simulação |
| `_update_trail_async(e)` | trilha; claim síncrono ou thread |
| `_ASYNC_CLAIM_THRESHOLD` | 60 pontos |
| `_should_claim_async(trail_points)` | decide a thread |
| `_respawn(entity)` | disco livre ou eliminação individual |
| `_eliminate(victim, killer, reason)` | caminho único de eliminação (causa, território, morte) |
| `_award_territory(killer, victim, kills)` | `transfer_owner` |
| `_player_on_edge()` | jogador fora da própria tinta |
| `_bomb_claim(cx, cy, radius)` | bomba do jogador |
| `_bot_bomb_claim(bot, cx, cy, radius)` | bomba do bot |
| `_lan_host_step(dt)` | host autoritativo: snapshot ~20 Hz |
| `_lan_client_step(dt, keys)` | cliente: aplica snapshot, resync, heartbeat |
| `_finish(won, winner_id, end_reason)` | encerra a partida |
| `cleanup(keep_lan)` | limpa a sessão (revanche preserva a LAN) |
| `_push_notif(text, color)` | fila de avisos |
| `draw(surface, assets, paused)` | quadro do mundo |
| `_draw_grid` | grade visível |
| `_draw_world_border` | borda |
| `_draw_territory` | faixas horizontais de tinta |
| `_eagle_camera` | enquadramento da visão de águia |
| `_draw_void` | células fora do estado |
| `_draw_state_outline` | contorno |
| `_draw_eagle_view` | mapa inteiro com trilhas |
| `_draw_player_marker` | círculo e seta por 2 s |
| `_draw_shield_vfx` | anel do escudo |

## Multiplayer LAN

### `src/network/lan.py`

Host autoritativo em TCP (framing de 4 bytes + JSON com zlib).

| Nome | Papel |
|------|-------|
| `sanitize_nickname(name, fallback)` | apelido único, máx. 16 caracteres, acentos preservados |
| `LanServer` | aceita clientes, aplica `input` em `_clients[cid]["dir"]`, broadcast, `pop_disconnected`, `pop_resync_requested` |
| `LanServer.start_match()` | inicia a partida e avisa os clientes |
| `LanServer.request_skin(cid, idx)` / `set_host_skin(idx)` | seleção exclusiva de cores: decide sob lock por ordem de chegada; rejeita cor ocupada por outro |
| `LanServer.reset_match()` | reabre o lobby sem fechar sockets (revanche) |
| `LanClient` | conecta por IP, thread de recepção, `send_input`, `pop_latest_state` |
| `LanClient.last_state_age()` | segundos desde o último `state` (heartbeat, 5 s) |
| `LanClient.send_resync()` | pede a grade completa ao host (máx. 1 vez a cada 0,5 s) |
| `LanClient.reset_match_state()` | volta a aguardar o host, sem desconectar |

Formatos FFA sem times: 1v1 (2 slots), 2v2 (4 slots), 4v4 (8 slots) — até 8 jogadores simultâneos. Seleção exclusiva de cores no lobby: 10 cores (`SKINS`, `skin_idx` 0–9); o host valida (`request_skin` sob lock, primeiro pedido vence), troca via mensagem `skin`, mapa propagado em `lobby_state`, trocar/sair libera a cor; bots só usam cores livres. O host envia snapshot a ~20 Hz (diff RLE da grade, grade completa na 1ª transmissão, nomes, cores, score, power-ups, notificações, fim de partida). Desconexão vira eliminação; `shutdown(SHUT_RDWR)` antes de `close()` para o par perceber a queda.

### `src/ui/lan_lobby.py`

| Nome | Papel |
|------|-------|
| `LanLobbyScreen` | criar sala / entrar por IP, lista de jogadores, formato, bots e seleção exclusiva de cores |
| Tecla `F` | troca o formato (1v1 → 2v2 → 4v4) |
| Teclas `1–0` / clique | escolhe a cor do jogador (ocupada fica indisponível) |
| Tecla `B` | alterna Com Bots / Só PvP |
| `reset(keep_lan)` / `reuse_for_rematch()` | revanche sem fechar sockets |

## src/entities/world.py

Constantes de módulo: `WALL_SLIDE_SPEED_MULT` 1.5, `SLIDE_MARGIN_PX` 1, `SLIDE_RELEASE_PX` 10, `SLIDE_ENTER_PX` 4, `_WALK_STEP_FAR` 4, `_WALK_STEP_NEAR` 1, `_WALK_NEAR_DIST` 6.

### `World`

| Método | Papel |
|--------|-------|
| `__init__` | grade, máscara cheia, buffers |
| `_idx(cx, cy)` | índice linear |
| `in_bounds_cell(cx, cy)` | limites |
| `world_to_cell(x, y)` | pixel → célula |
| `get_owner(x, y)` | dono no ponto |
| `set_owner_cell(cx, cy, owner_id)` | escreve e atualiza `_counts` |
| `is_playable_point(x, y)` | dentro do estado |
| `is_own_territory(x, y, owner_id)` | ponto é do dono |
| `count_owned(owner_id)` | células |
| `ownership_percent(owner_id)` | fração da arena |
| `transfer_owner(from_id, to_id)` | passa toda a tinta |
| `resolve_motion(...)` | passo livre ou deslize |
| `_slide_motion(...)` | escolhe contorno ou retângulo |
| `_slide_on_outline(...)` | avança no polígono e entra 8 px |
| `_outline_hit(x, y)` | segmento mais perto, tangente e normal |
| `_outline_travel(seg, along, delta)` | caminha o anel |
| `_near_wall(x, y, dist)` | parede a `dist` px |
| `_get_wall_axes(...)` | eixos quando não há deslize de anel |
| `_walk_safe(...)` | avança até bater na máscara |
| `_nudge_inward(...)` | empurra pouco para dentro |
| `_clamp_to_playable(...)` | não deixa a posição sair |
| `_rect_axes` / `_rect_axes_v` | tangente do retângulo |
| `_outline_axes_smooth` / `_outline_axes` | tangente suavizada nos cantos |
| `apply_arena_polygon(points)` | máscara e `outline` |
| `random_playable_point` | ponto aleatório jogável |
| `playable_spawn` | centroide jogável |
| `seed_starting_territory(...)` | disco inicial |
| `has_clear_respawn_space(cx, cy, radius)` | disco livre |
| `random_unowned_point(...)` | respawn válido |
| `clear_owner(owner_id)` | apaga um dono |
| `_rasterize_segment` | Bresenham supercover |
| `_seal_diagonal_gaps` | fecha vazamento diagonal |
| `_bridge_endpoints` | liga a trilha ao território (nunca atravessa terra inimiga) |
| `claim_enclosed_area(trail_points, owner_id)` | flood exterior + scanline; pinta trilha fina e interior |
| `claim_polygon` | alias de `claim_enclosed_area` |
| `grid_patch(bbox)` | diff RLE da grade (rede) |
| `grid_full_patch()` | grade completa (1ª transmissão) |
| `apply_grid_patch(patch)` | aplica patch do host (cliente) |
| `pop_net_dirty_bbox()` | região suja desde o último broadcast |

## src/entities/player.py

### `Entity`

| Membro | Papel |
|--------|-------|
| `_next_id` | contador de id |
| `_label_font` | fonte do apelido |
| `__init__(x, y, color, speed, name, secondary, accent)` | estado vivo, direção, trilha |
| `radius` | propriedade, cresce com power-up de tamanho |
| `set_direction(dx, dy)` | aceita 180 graus |
| `update_trail_and_claim(world)` | código morto (o caminho ativo é `GameSession._update_trail_async`) |
| `kill()` | morre, limpa trilha/efeitos, restaura speed, guarda `death_timer` |
| `draw(...)` | corpo e trilha |
| `draw_name_tag(...)` | apelido flutuante |

Campos de instância usados pelo resto do jogo: `id`, `x`, `y`, `direction`, `speed`, `alive`, `outside`, `drawing`, `trail`, `color`, `name`, `kills`, `cells_claimed_total`, `just_claimed`, `slide_sign`, `death_timer`, `permanent_out`.

### `Player(Entity)`

| Método | Papel |
|--------|-------|
| `__init__(x, y, skin)` | aplica a skin |
| `handle_keydown(key)` | buffer de direção; vale no countdown |
| `handle_input(keys)` | WASD e setas; toque de direção vence tecla segurada |

## src/entities/bot.py

### `Bot(Entity)`

| Membro | Papel |
|--------|-------|
| `_DEFAULT_PU_PRIORITY` | ordem padrão de power-up |
| `__init__(...)` | perfil, estado da FSM, timers |
| `profile` | perfil atual |
| `update_ai(dt, world, entities, powerup_items)` | decide o próximo ato |
| `_do_expand` | sai para desenhar |
| `_do_return` | volta para a própria tinta (prefere o próprio território) |
| `_do_evade` | foge de trilha próxima (lookahead 28) |
| `_best_powerup` | item dentro do alcance do perfil |
| `_find_hunt_target` | cabeça inimiga caçável |
| `_find_intercept` | ponto à frente da trilha inimiga (validado no mapa) |
| `_assess_danger` | risco imediato |
| `_threat_direction` | vetor para longe da ameaça |
| `_steer_to(tx, ty)` | escolhe um dos quatro eixos (sem reversão de 180°) |
| `_strategic_turn` | muda de eixo no território (amostragem uniforme de 6 px) |
| `_best_direction_toward_own` | volta para a base |
| `_force_unstick` | se o passo não anda (só perpendiculares) |
| `draw` | corpo do bot |
| `_trail_color_by_state` | cor da trilha conforme a FSM |

## src/entities/trail.py

### `Trail`

| Método | Papel |
|--------|-------|
| `__init__(owner_id, color)` | lista vazia |
| `add_point(x, y, min_dist)` | amostra; recusa zigue-zague curto |
| `clear()` | zera |
| `is_near_start(x, y, threshold)` | fechou o laço |

Campos: `points`, `active`, `owner_id`, `color`.

## src/systems/camera.py

### `Camera`

| Método | Papel |
|--------|-------|
| `__init__` | offset zero |
| `follow(target_x, target_y, lerp)` | aproxima o centro da tela |
| `offset()` | `(ox, oy)` do desenho |

## src/systems/collision.py

| Função | Papel |
|--------|-------|
| `_point_to_segment_dist(px, py, ax, ay, bx, by)` | distância ponto-segmento |
| `check_collisions(entities, player_entity, shield_active)` | pares (killer, victim); ignora a própria trilha; escudo protege o jogador |

## src/systems/particles.py

### `Particle`

`__slots__`: posição, velocidade, vida, cor, tamanho, gravidade.

| Método | Papel |
|--------|-------|
| `__init__(...)` | cria |
| `update(dt)` | integra |
| `draw(surface, ox, oy)` | círculo |

### `ParticleSystem`

| Método | Papel |
|--------|-------|
| `__init__(max_particles)` | limite |
| `clear()` | esvazia |
| `_add(p)` | respeita o teto |
| `emit_burst(...)` | explosão |
| `emit_claim(points, color)` | brilho na trilha conquistada |
| `emit_death(x, y, color)` | morte |
| `update(dt)` | remove mortas |
| `draw(...)` | desenha todas |

## src/systems/powerups.py

Constantes: `PU_SIZE_UP`, `PU_SPEED`, `PU_BOMB`, `PU_SHIELD`, `PU_EAGLE`, `PU_MAGNET`, `SPAWN_INTERVAL`, `MAX_ITEMS` (= `PU_MAX_ITEMS` = 26; o 14 é só fallback), `ITEM_RADIUS`.

### `PowerUpItem`

`__init__(kind, x, y)`, `update(dt)`, `draw(...)`, `emit_particles()`.

### `ActiveEffect`

`__init__(kind, duration)`, `reset()`, `update(dt)`, `fraction_left()`, `seconds_left()`.

### `_PUParticle`

`__slots__`, `__init__(d)`, `update(dt)`, `draw(...)`.

### `PowerUpManager`

| Método | Papel |
|--------|-------|
| `__init__(world_width, world_height)` | listas e efeitos do jogador |
| `_try_spawn()` | novo item se couber |
| `update(...)` | spawn, coleta do jogador, dos bots e dos humanos remotos |
| `_apply(kind, px, py, claim_bomb_callback)` | efeito no jogador |
| `_apply_to_entity(...)` | efeito em bot ou humano remoto |
| `_apply_to_bot(...)` | alias de compatibilidade de `_apply_to_entity` |
| `update_bot_effects(dt, bots)` | timers dos bots e humanos remotos |
| `has(kind)` | efeito do jogador ativo |
| `speed_multiplier` | 1 ou dobro |
| `size_multiplier` | 1 ou 2 |
| `shield_active` | bool |
| `eagle_active` | bool |
| `draw_world` | itens no mapa |
| `draw_hud` | ícones ativos |

## src/systems/territory_fill.py

| Nome | Papel |
|------|-------|
| `compute_claim_mask(...)` | claim = interior fechado + trilha fina (flood exclui halo externo) |
| `flood_exterior_local(wall)` | flood 4-conectado por scanlines a partir das bordas |
| `scanline_fill_local(...)` | preenchimento par-ímpar do polígono |
| `find_enclosed_territory_holes(...)` | buracos internos cercados pelo território |
| `thicken_barrier_local(barrier)` | espessa a barreira 1 célula (parede do flood) |
| `fill_one_cell_holes(owner_mask, playable)` | fecha buracos de 1 célula |
| `barrier_to_local(...)` | barreira global → janela local |
| `polygon_mask_world(...)` | máscara da arena a partir do polígono |
| `closed_polygon(points, eps)` | fecha o anel da trilha |

## src/systems/assets.py

| Nome | Papel |
|------|-------|
| `_ROOT` `_FONTS_DIR` | pastas |
| `Assets.__init__` | carrega fontes |
| `Assets._load_fonts` | Kenney Future Narrow: title, body, small, tiny |
| `Assets.font(name)` | devolve a fonte |

## src/systems/audio.py

| Nome | Papel |
|------|-------|
| `_ROOT` `_AUDIO_DIR` | pastas |
| `_tone(freq, duration, volume, sample_rate, wave, decay)` | amostra numpy |
| `AudioManager.__init__` | mixer e cache |
| `_load` | gera os nomes usados pelo jogo |
| `play(name)` | toca se não estiver mudo |
| `set_volume(v)` | 0 a 1 |
| `toggle()` | mute |

Nomes usados: `click`, `start`, `death`, `victory` e os efeitos de coleta.

## src/systems/sprite_manager.py

| Nome | Papel |
|------|-------|
| `_ROOT` `_JSON_CONFIG` | raiz e json opcional |
| `SpriteManager.__init__` | cache vazio |
| `load_config()` | lê json se existir |
| `_get_fallback(key)` | superfície procedural |
| `_load_surface(path, cfg)` | PNG ou fallback |
| `get(key)` | superfície |
| `get_scaled(key, width, height)` | cópia em escala |
| `preload(keys)` | aquece o cache |

Instância global: `sprite_manager`.

## src/ui/hud.py

### `HUD`

| Método | Papel |
|--------|-------|
| `__init__(assets)` | fontes |
| `draw(surface, session, paused)` | compõe o HUD |
| `_draw_top_bar` | porcentagem e nível |
| `_draw_ranking` | ordem de posse |
| `_draw_powerup_panel` | delega ao manager |
| `_draw_state_badge` | nome do estado |
| `_draw_predator_badge` | modo predador |
| `_draw_minimap` | miniatura da posse |
| `_draw_predator_stats` | números extras |
| `_draw_danger` | aviso de trilha |
| `_draw_shield_indicator` | escudo |
| `_draw_notifications` | fila |
| `_draw_pause` | overlay de pause |

## src/ui/menus.py

### `MainMenu`

| Método | Papel |
|--------|-------|
| `__init__(assets)` | opções e partículas |
| `update(dt)` | animação |
| `handle_event(event)` | teclado e clique |
| `_activate(index)` | Jogar, tela cheia, ajuda, sair |
| `draw(surface)` | título PAPERWORLDS e `GAME_VERSION` |
| `_draw_help` | texto de como jogar |

### `SkinSelect`

| Método | Papel |
|--------|-------|
| `__init__` | índice |
| `handle_event` | esquerda, direita, confirmar, voltar |
| `get_skin` | skin escolhida |
| `draw` | cartões |

### `GameOverScreen`

| Método | Papel |
|--------|-------|
| `__init__` | |
| `set_stats(score, kills, won, level, state_name, reason)` | preenche o fim |
| `handle_event` | recomeçar, menu, próximo nível |
| `draw` | vitória ou derrota |

## Pacotes vazios

`src/__init__.py`, `src/config/__init__.py`, `src/core/__init__.py`, `src/entities/__init__.py`, `src/systems/__init__.py` e `src/ui/__init__.py` não declaram símbolos.
