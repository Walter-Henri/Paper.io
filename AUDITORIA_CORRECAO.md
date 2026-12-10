# Auditoria e Correção — Multiplayer + Ordenação de Mapas

## Resultado
- Testes: **72 passed** (`python -m pytest tests/ -q`)
- Smoke host+cliente+bots (120 frames, localhost): **grid_diff_cells=0**, trails de todas as 10 entidades visíveis no cliente, score do host replicado.
- Ordem de mapas recalculada de `assets/data/state_outlines.json` e aplicada em todos os seletores.

## Parte 1 — Bugs (causa raiz)

| # | Bug | Onde | Por que passava despercebido |
|---|---|---|---|
| B1 | **Grade de território nunca era enviada.** Snapshot só tinha `entities/powerups/finished`. | `game.py:_lan_host_step` | Host via território normal; cliente via pontos se movendo. Nenhum teste de rede existia. |
| B2 | Snapshot delta-only + `seq` incrementava mesmo sem broadcast + `pop_latest_state` descartava intermediários. | `game.py`, `lan.py:LanClient` | Em LAN rápida parecia "lag", não perda de estado. |
| B3 | Cliente retornava cedo em `update()`: sem claim, colisão, score, powerups, respawn. HUD 0%. | `game.py:_lan_client_step` | Código local do cliente nunca executava a simulação; só interpolação. |
| B4 | Predição local `x += dir*speed` sem `resolve_motion` — atravessava paredes/contorno. | `game.py:_lan_client_step` | Reconciliação de 18px mascarava como "correção de lag". |
| B5 | Bots/nomes/cores divergiam: `random` local em cada lado, meta nunca enviada; remotos nasciam todos no centróide (`playable_spawn`). | `game.py:_init_lan_players`, `_spawn_bots` | IDs coincidiam por acaso (mesma ordem de spawn), então parecia "quase certo". |
| B6 | Nickname: sem sanitização única — `""`/`"   "` passava no servidor, `Player` hardcoded `"Você"`, truncamento diferente em 3 lugares, nome nunca reenviado no `state`. | `lan.py`, `lan_lobby.py`, `player.py` | Lobby mostrava o nome certo; dentro da partida, não. |
| B7 | Claim assíncrono com corrida: caminho sync não fazia `join` antes de `claim_polygon`; `draw()` lia `_grid_np` enquanto a thread escrevia — território piscava/parcial. `last_claimed_cells` iterado vivo. | `game.py`, `world.py` | Hitch era atribuído a performance, não a corrida. |
| B8 | `_reachable_local` morto referencia `self._buf_a` inexistente (`AttributeError` se chamado). `_inbox` do servidor nunca lido, crescia sem limite. `broadcast` com `sendall` bloqueante dentro do lock. | `world.py`, `lan.py` | Código morto / vazamento lento; cliente lento travava o host inteiro. |
| B9 | Fim de partida nunca chegava ao cliente: `finished` só era enviado no próximo `update()`, que retorna cedo quando `finished`; e `won` era relativo ao host (derrota travava o cliente). | `game.py:_finish`, `main.py` | Vitória do host funcionava por acaso; derrota, não. |
| B10 | Trail do cliente atribuída direto a `.points`: `min/max` obsoletos → culling em `Entity.draw` descartava trilha visível / desenhava fora da tela. | `game.py:_lan_client_step`, `trail.py` | Trilha "sumia" só para alguns jogadores/ângulos de câmera. |

## Correções aplicadas
- `src/core/game.py`: host envia **sempre (20 Hz, heartbeat)** `grid` por diff RLE (`full` na 1ª), `name/color/secondary/score/cells` por entidade, powerups, notificações, `finished+winner_id`; `seq` só avança no broadcast. Cliente aplica patch, meta (com `_refresh_entity_palette`), trail via `Trail.set_points()`, powerups, notificações, score; predição via `resolve_motion`; `_finish` transmite o snapshot final (com guarda anti-recursão). `_update_trail_async` faz `join` antes de qualquer claim; `draw()` faz `join` antes de `_sync_render_caches`; `_check_capture_kills` copia o set; remotos nascem separados (>400px).
- `src/entities/world.py`: `_net_dirty_bbox` separada da de renderização (que era consumida no draw), `grid_patch/grid_full_patch/apply_grid_patch` (RLE por linha, `_counts` por diferença), removido `_reachable_local` morto.
- `src/entities/trail.py`: `Trail.set_points()` recalcula bbox e `active`.
- `src/network/lan.py`: `sanitize_nickname()` único (strip, colapsa espaços, controles→espaço, máx. 16 caracteres, fallback, acentos preservados); removido `_inbox`; `broadcast` envia sem lock.
- `src/ui/lan_lobby.py`: usa `sanitize_nickname()` em host e cliente.
- `src/ui/menus.py`: removido fallback hardcoded com ordem antiga (SP em 1º); fonte única `src/core/brazil_maps.py`.

## Parte 2 — Ordem dos mapas (menor → maior)
Método: shoelace sobre `(lon·cos(lat_média), lat)` de `state_outlines.json` (`scripts/compute_state_order.py`).
**Armadilha documentada no código:** não usar a área após `project_polygon()` — cada estado é escalado para caber no mundo 764×764, então DF (compacto) preencheria ~305k células e PE (fino) ~112k; a ordem por "arena ajustada" inverte o tamanho real (DF em 23º, PE em 1º).

| Nível | Estado | Área | Nível | Estado | Área |
|---|---|---|---|---|---|
| 1 | Distrito Federal | 0.4646 | 15 | Rondônia | 19.3145 |
| 2 | Sergipe | 1.7809 | 16 | São Paulo | 20.1102 |
| 3 | Alagoas | 2.2626 | 17 | Piauí | 20.4511 |
| 4 | Rio de Janeiro | 3.5325 | 18 | Rio Grande do Sul | 21.6796 |
| 5 | Espírito Santo | 3.7436 | 19 | Tocantins | 22.6140 |
| 6 | Rio Grande do Norte | 4.2823 | 20 | Maranhão | 26.8869 |
| 7 | Paraíba | 4.5860 | 21 | Goiás | 27.5722 |
| 8 | Santa Catarina | 7.6984 | 22 | Mato Grosso do Sul | 28.9257 |
| 9 | Pernambuco | 7.9678 | 23 | Bahia | 45.7718 |
| 10 | Amapá | 11.6072 | 24 | Minas Gerais | 47.5449 |
| 11 | Ceará | 12.1063 | 25 | Mato Grosso | 73.5362 |
| 12 | Acre | 12.4121 | 26 | Pará | 101.9732 |
| 13 | Paraná | 16.1653 | 27 | Amazonas | 127.7958 |
| 14 | Roraima | 18.2461 | | | |

Nota: RS/Tocantins invertem vs. área real do IBGE (281.730 vs 277.720 km²) — diferença <2% do contorno simplificado em `state_outlines.json`; a ordem segue o arquivo-fonte, como pedido. `STATE_ORDER` tem `assert` de ordenação; `SkinSelect`, lobby LAN e `GameSession` usam a mesma lista.

## Verificação
```bash
python -m pytest tests/ -q            # 72 passed (64 antigos + 8 novos)
python scripts/compute_state_order.py  # OK: STATE_ORDER == ordem por área
```
Novos testes: `tests/test_map_order.py` (ordem, DF 1º, AM 27º, menu==brazil_maps), `tests/test_lan_sync.py` (sanitize, `set_points`, roundtrip de patch de grade, host→cliente real em `127.0.0.1:50556` com nickname `Cliente_Çãõ` e claim replicado).
Manual: host + cliente + 8 bots, 2 máquinas na mesma LAN — cliente deve ver território, trails, kills e placar idênticos ao host; nickname com acento aparece sobre o player e no ranking; jogar Nível 1 (DF) → 27 (Amazonas) em sequência.

## Arquivos alterados
`src/core/brazil_maps.py`, `src/core/game.py`, `src/entities/world.py`, `src/entities/trail.py`, `src/network/lan.py`, `src/ui/lan_lobby.py`, `src/ui/menus.py` + novos `scripts/compute_state_order.py`, `tests/test_map_order.py`, `tests/test_lan_sync.py`, este relatório.

---

## Fase 2 — Estabilização + Formatos + Vitória/Derrota (2026-12-10)

### Bugs críticos encontrados (pyflakes + testes)
| # | Bug | Impacto |
|---|---|---|
| C1 | `GameSession._finish`: `winner_id if winner is not None` — `winner` inexistente | **NameError em TODA vitória/derrota** — nenhuma partida terminava. Não aparecia antes porque nenhum teste chamava `_finish`. |
| C2 | `payload: Dict[str, Any]` sem importar `Any` em `game.py` | Nome indefinido (anotação local não é avaliada, mas quebrava análise estática). |
| C3 | `GameOverScreen.__init__` não criava `_editor/_draw_btn_rect` (só em `set_stats`) | `AttributeError` se `handle_event` fosse chamado antes de `set_stats`. |
| C4 | `Assets` não tinha fonte `"medium"` (usada em `lan_lobby.py`) | Caía no fallback `body` silenciosamente — tamanho errado, sem crash. |
| C5 | `main.py`: criação de `GameSession` sem `try/except` em 4 pontos | Qualquer erro ao iniciar partida fechava o jogo. |

### O que mudou
- **Entidades padronizadas:** `Entity.kind` (`human`|`bot`), `is_human/is_bot`, `death_reason`, `last_killer_id/name`, `deaths`, `to_summary()`; `kill(killer, reason)` único. Snapshot LAN inclui `kind`.
- **Formatos (FFA, sem times):** `MATCH_FORMATS` em `game_config.py` — 1v1 (2), 2v2 (4), 4v4 (8), modular. Lobby do host: botão Formato [F] + Com Bots/Só PvP [B]; bots preenchem slots vazios até o total; PvP sem bots exige ≥2 humanos para iniciar; sala cheia é recusada com mensagem. Cliente recebe formato/bots do host.
- **Spawns:** `_find_spawn_point()` — distância de TODAS as entidades (antes só do jogador); bots não nascem mais uns sobre os outros.
- **Vitória/derrota:** `_finish` com guarda anti-dupla, `end_reason` (`paint` ≥99.5% / `last_survivor` / `trail_cut` / `self_trail` / `captured` / `no_space` / `disconnect`), `match_summary` ranqueado, `winner_name`, `placement`. `_eliminate()` centraliza colisão/captura (antes 3 fluxos divergentes). **Auto-trilha:** humano que cruza a própria trilha longe do início (imunidade nos 22 primeiros pontos) morre; **bots são isentos** — a IA avalia a cada 0.18–0.45 s e não evita a própria trilha com justiça; matá-los por isso seria morte injusta, como pedido em §2. `end_reason` viaja no snapshot; cliente termina com o mesmo motivo/vencedor.
- **Pós-partida:** `GameOverScreen` exibe vencedor, colocação, ranking top 5, % e eliminações; em LAN não há "Próximo Nível" e "Jogar Novamente" volta ao lobby **com a mesma sala** (`cleanup(keep_lan=True)` + `server.reset_match()` / `client.reset_match_state()`), sem fechar sockets.
- **Robustez:** `_safe_session()` em `main.py`; `update`/`draw` da partida com `try/except` + log (volta ao menu, não crasha); `SO_KEEPALIVE` nos sockets LAN; `pyflakes` limpo em todo o projeto (exceto 1 aviso inofensivo em `audio.py`).
- **Decisão documentada:** não há tempo limite — vitória é por pintura ou último sobrevivente; sem empate possível (sempre há um vencedor ou derrota do jogador local).

### Verificação (fase 2)
```bash
python -m pyflakes main.py src/   # limpo
python -m pytest tests/ -q        # 80 passed (72 + 8 novos: test_stability_formats.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # abre, roda 6 s sem crash (exit 124 = timeout)
```
Smoke LAN 4v4: 8 entidades nos dois lados, `grid_diff=0` em 120 frames; vitória por pintura replicada no cliente (`end_reason=paint`, vencedor Host); desconexão do remoto → host vence por `last_survivor` em ~0.3 s; revanche mantém `server.running` e `client.connected`.

### Como rodar
```bash
pip install pygame numpy
python3 main.py   # Menu → Multijogador (LAN) → Criar Sala (host) ou Entrar (IP do host)
```

---

## Fase 3 — Configurações de Interface: Tema Padrão / Tema Atual (2026-12-10)

### O que foi feito
- **Novo botão em Configurações:** "Configurações de Interface" (primeiro item do painel, em `MainMenu._draw_settings`), abre a tela de escolha com os dois temas, rádio de seleção, descrição de cada um e botão Voltar. Teclado: Setas + Enter, Esc volta.
- **Temas (`src/systems/theme_manager.py`):**
  - `padrao` — **Tema Padrão, padrão inicial**: renderização limpa, sem sprites de background (`show_bg=False`).
  - `atual` — **Tema Atual**: visual atual, com sprites de background (`show_bg=True`, `bg.menu`).
  - `set_interface_theme()` normaliza qualquer valor (desconhecido/`None` → `padrao`); `set_theme()` antigo ignorava o argumento e fixava `padrao` — agora aplica. `toggle_bg()` mantido por compatibilidade.
- **Persistência (`main.py`):** carrega `save_data["interface_theme"]` (fallback para a chave antiga `"theme"`); sem preferência salva → `padrao`. A troca é gravada em `save.json` assim que muda e em todos os pontos de saída; `theme_manager` é singleton, então a escolha sobrevive à navegação e às partidas.
- **Escopo honesto:** o único sprite de background usado pelo código é `bg.menu` (menu principal); `bg.select`/`bg.victory`/`bg.gameover` só entram em `is_christmas()` (sempre `False`). O tema, portanto, muda o fundo do menu; nas demais telas/partidas a escolha apenas persiste — não inventei efeitos em telas que não usam background.

### Bug latente exposto pelo Tema Padrão (e corrigido)
- `MainMenu.draw`: `"Multijogador (LAN)"` estava em `_options` mas **faltava em `btn_styles`** → `KeyError` no ramo limpo. Nunca aparecia antes porque o ramo com sprite de background retornava antes do loop de botões. Com o padrão agora limpo, o jogo crashava ao abrir. Adicionado o estilo (amarelo, igual a Configurações).

### Verificação
```bash
python -m pytest tests/ -q        # 87 passed (80 + 7 novos: test_interface_theme.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # Tema Padrão: roda 6 s sem crash (exit 124 = timeout)
```
Testes novos cobrem: padrão inicial sem sprites, fallback de valor inválido, `atual` liga `show_bg`, clique Configurações → Interface → Tema Atual → Voltar, seleção por teclado, e roundtrip do save (`interface_theme` + save antigo com `theme`).

---

## Fase 4 — Correção dos 3 defeitos do Tema Padrão + coletáveis no multiplayer (2026-12-10)

### Defeitos do Tema Padrão (renderização exata, confirmados em screenshot)

1. **Rótulos transbordando o botão** (`src/ui/menus.py`, `MainMenu.draw`): os rótulos eram renderizados com `font.render` direto (body 28 px). "MULTIJOGADOR (LAN)" (376 px) e "CONFIGURAÇÕES" não cabiam no botão de 290 px. Correção: `fit_text(..., box.width - 24)` no rótulo e na sombra, com cache por `(label, cor, largura)`.
2. **Título/subtítulo sobrepostos nos cartões** (Interface, Configurações e GameOver): título de 56 px começando em `card.y+20` (base ~y+76) com subtítulo em `y+64` (GameOver: título centrado em y+68, subtítulo em y+108). Correção: subtítulo para `y+88` (GameOver `y+128`), botões/stats descidos (`start_y` 104→128; GameOver `stats_rect` 146→166) e cartão do GameOver crescido em 24 px.
3. **Texto cortado "…AR SKIN" no canto superior esquerdo**: `MainMenu._draw_btn_rect` era `(0,0,0,0)` e `draw_button` desenhava o texto "Desenhar Skin" centrado em (0,0). Correção: retângulo real no canto inferior direito (`SCREEN_WIDTH-210, SCREEN_HEIGHT-56, 184, 38`, igual ao SkinSelect) + guarda em `draw_button` (`src/ui/ui_theme.py`): retângulo vazio não desenha nada.

### Coletáveis (power-ups) no multiplayer — bugs encontrados

1. **Humano remoto não coletava nada (bug principal).** `PowerUpManager.update()` só verificava o jogador local (`player_x/y`) e os bots. O remoto passava por cima do item e nada acontecia — o item ficava no mapa para sempre e o remoto nunca recebia efeito. Correção: `GameSession.update` (host) passa os humanos remotos como `collectors` para `pu_manager.update`; coleta com o mesmo raio/regra dos bots, efeito aplicado à própria entidade (`_apply_to_entity`, ex-`_apply_to_bot`, alias mantido), bomba reivindica território do coletor (`collector_bomb_callback=_bot_bomb_claim`), e `update_bot_effects` passa a receber `bots + remote_humans` (expiração de TURBO/EXPANSÃO/ESCUDO/ÍMÃ).
2. **Ímã arrastava item para fora da arena.** A atração magnética (jogador, bots) movia o item sem checar o contorno — podia parar no void, inalcançável. Correção: o passo do ímã só é aplicado se `world.is_playable_point(nx, ny)` (também para coletores remotos).
3. **Cliente semeava itens próprios.** `GameSession.__init__` chamava `seed_initial_items` também no cliente; até o 1º snapshot, o cliente exibia itens aleatórios que não existiam no host. Correção: seed só quando `lan_client is None` (host é autoritativo).
4. **Efeitos do remoto não chegavam ao cliente.** O snapshot não enviava efeitos ativos por entidade. Correção: `fx` (lista de efeitos ativos: `pu_manager.active` para o jogador local, `bot_effects` para os demais) entra no `ents_state` (índice 15 do sig) e no payload; `_lan_client_step` aplica via `_apply_fx`: no jogador local espelha em `pu_manager.active` (velocidade/tamanho/escudo/ímã/águia + contagem de coleta no HUD, sem dupla contagem via `_lan_last_fx`); nas demais entidades, `bot_effects` + flags (`size_multiplier`, `magnet_active`, `speed = base_speed * 2` se TURBO). `Entity` ganhou `base_speed` para reverter o TURBO.

Não-bugs confirmados na auditoria: spawn inicial e periódico só em ponto jogável (`is_playable_point`, até 16 tentativas, separação mínima de 88 px); teto real de itens é 26 (`PU_MAX_ITEMS`, não 14 do fallback); snapshot só envia powerups quando a lista muda; cliente nunca spawna nem coleta localmente (host autoritativo).

### Verificação
```bash
python -m pytest tests/ -q        # 96 passed (87 + 9 novos: test_menu_defects.py, test_powerups_lan.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # boot Tema Padrão: 6 s sem crash (exit 124 = timeout)
```
Testes novos cobrem: rótulos cabem no botão (largura ajustada), sem texto "Desenhar Skin" no (0,0), sem overlap título/subtítulo, cliente começa sem itens, remoto coleta no host (ESCUDO), coleta sincroniza no cliente (TURBO: `pu_manager.active` + velocidade + contagem), ímã nunca tira item da arena, todos os itens spawnados são jogáveis e o teto de 26 é respeitado. Screenshots pós-correção em `workspace/your_files/temas/*_padrao2.png`.

---

## Fase 5 — Jogador e bots sempre morrendo (2026-12-10)

### Causa raiz (reproduzida, não presumida)

`src/systems/collision.py`, checagem de auto-trilha: ignorava só o INÍCIO da trilha (primeiros `SELF_IMMUNITY_POINTS=22` pontos) e checava do ponto 22 até o FIM. A cabeça está sempre sobre o último segmento que acabou de desenhar (amostragem ~3.5 px) — assim que a trilha atingia `MIN_SELF_TRAIL=24` pontos, o jogador morria por `self_trail` em linha reta, sem cruzar nada. Reproduzido em solo, sem input: morte a cada ~106 frames, 4 vidas em 384 frames (6,4 s), `end_reason=self_trail`. Em LAN, o humano remoto cai no mesmo caminho (`is_human`, simulado no host). Medido antes da correção: **68 mortes `self_trail` em 7200 frames (120 s)**. Bots nunca morriam por auto-trilha (isentos por design); as mortes de bots eram `trail_cut`/`captured`, que são regras do Paper.io.

### Correção (`src/systems/collision.py`)

A auto-trilha agora só checa o MEIO da trilha, por índice e por arco:
- início ignorado (primeiros 22 pontos): fechar o loop não mata;
- cauda fresca ignorada: só são checados segmentos com **ARC_SKIP=200 px** de percurso ao longo da trilha até a cabeça. Com 100 px, a cabeça presa deslizando na borda ainda morria: a trilha acompanha o contorno do estado e a cabeça volta a ficar a <11 px de um trecho desenhado há ~108 px, sem ter cruzado nada — morte forçada pela geometria do mapa. Retorno curto (<200 px) é resolvido pelo fechamento do loop (`is_near_start` fecha o claim e limpa a trilha antes da colisão);
- guarda de cabeça presa: se os últimos ~30 pontos (~100 px de percurso) cabem num quadrado de 25 px, a cabeça está oscilando parada num canto/borda sobre a trilha empilhada — não é cruzamento, não morre.
- Cruzamento real continua letal: cabeça sobre segmento antigo, com arco ≥200 px e percurso recente amplo. Docstrings corrigidas (diziam que "quem toca a trilha alheia morre"; a regra real do código e do Paper.io é o inverso: quem corta a trilha mata o DONO dela).

### Segundo bug encontrado no caminho (`src/entities/trail.py`)

`Trail.add_point()` com `min_dist=0` (fechamento de claim) e cabeça parada no mesmo ponto (`dist=0`) caía em `ZeroDivisionError` no cálculo do cosseno anti-serrote — o `update()` abortava e a partida terminava abruptamente. Correção: retorno antecipado quando `dist < 1e-9`.

### Não alterado (regras do Paper.io, confirmadas)

- `trail_cut`: quem corta a trilha alheia mata o dono dela e fica com o território. Mortes restantes nas simulações são só dessa regra (e `captured` ao engolir alguém no claim) — ~1 morte a cada 20 s por entidade num cenário sem input, com 4 vidas e respawn.
- `_check_capture_kills`: `last_claimed_cells` é limpo a cada claim, sem kills por células velhas.
- Bots isentos de auto-trilha (decisão da fase 2, mantida).

### Verificação
```bash
python -m pytest tests/ -q        # 101 passed (96 + 5 novos: test_self_trail_regression.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # boot: 6 s sem crash (exit 124 = timeout)
```
Simulações headless (sem input, 120 s): **0 mortes `self_trail`** em 3 rodadas (antes: 68); jogador com 4 vidas intactas em 600 frames; smoke LAN 4v4: 8 entidades nos dois lados, 0 mortes em 120 frames. Teste `test_self_trail_kills_human_only` atualizado para trilha realista (3.5 px entre pontos, cruzamento com arco ~210 px) — cruzamento de verdade continua matando.

---

## Fase 6 — Progressão por níveis em ordem crescente (2026-12-10)

### O que estava errado

O fluxo de vitória existia, mas não seguia a ordem crescente a partir do nível 1:
1. **O jogo não começava no nível 1.** `main.py` carregava `level` do save (`territorio_save.json` tinha `level: 8`, resto de testes) e "Jogar" abria a seleção nesse nível. O jogador começava em Santa Catarina, não no Distrito Federal.
2. **"Jogar Novamente" voltava ao nível errado.** `skin_select.level` nunca era atualizado ao avançar: vencer o 1, avançar para o 2 e perder mandava rejogar o 1 (o seletor ficava no nível da 1ª confirmação).
3. **Nível 27 não tinha fim.** Ao vencer o Amazonas, `level` virava 28 e `GameSession` fazia `(28-1) % 27 = 0` — voltava silenciosamente para o Distrito Federal, com o placar mostrando "Nível 27 concluído" errado. A tecla `N` retornava `"next_level"` mesmo sem botão na tela.
4. **Subtítulo confuso.** A tela de vitória recebia o nível já incrementado e mostrava `level - 1` como concluído.

### Correção

- **Campanha solo começa no nível 1** (`main.py`): "Jogar" zera a campanha para o nível 1 (Distrito Federal, menor mapa). O jogador ainda pode mudar o nível nas setas da tela de seleção, se quiser. O save continua registrando o progresso como registro.
- **`level` agora é o nível concluído**: o incremento saiu do bloco de fim de partida; a tela de vitória mostra "Nível N concluído • {estado}" com o N certo.
- **"Próximo Nível"** (`main.py`, ação `next_level`): `level = min(level + 1, 27)`, sincroniza `skin_select.level` e abre a sessão no mapa seguinte da ordem (`STATE_ORDER`: 1 DF → 2 Sergipe → 3 Alagoas → ... → 27 Amazonas). Funciona por clique, Enter/Espaço e tecla `N`.
- **"Jogar Novamente" repete o nível jogado**: o seletor é sincronizado com `level` (o nível da partida que acabou) antes de voltar à seleção — derrota no 2 rejoga o 2; vitória no 1 e "novamente" rejoga o 1.
- **Fim da campanha**: vitória no nível 27 mostra "Campanha concluída! Todos os 27 estados conquistados." e o botão "Próximo Nível" some (lista de ações, desenho e tecla `N` — os três caminhos). `GameSession` trava o nível em 1..27 como defesa.
- **Detalhe**: o botão exibia "Próximo Nível ▶" com o glifo ▶ fora da fonte (quadrado vazio). Texto ajustado para "Próximo Nível".
- LAN inalterada: vitória na LAN não tem "Próximo Nível" (o próximo mapa é escolhido no lobby) nem incrementa `level`.

### Verificação
```bash
python -m pytest tests/ -q        # 110 passed (101 + 9 novos: test_level_progression.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # boot: 6 s sem crash (exit 124 = timeout)
```
Testes novos cobrem: ordem 1 DF → 2 Sergipe → 27 Amazonas; nível 28 não volta para o DF; botão "Próximo Nível" existe e funciona por clique e tecla N nos níveis 1–26; não existe no 27 (nem por tecla N), na derrota, nem na LAN; sequência de avanço 1→5 confere os mapas. Screenshots das telas de vitória (nível 1 e 27) em `workspace/your_files/temas/vitoria_n1.png` e `vitoria_n27.png`.

---

## Fase 7 — Auditoria completa de lógica de jogo (Paper.io) (2026-12-10)

Auditoria em 3 frentes (território, IA/movimentação, eliminação/LAN), com
reprodução empírica dos achados críticos. Comentários nas áreas tocadas
padronizados em PT-BR no formato ` # <texto>`.

### 7.1 Bug crítico — auto-trilha (regra do Paper.io)

- **Decisão nova, que substitui a fase 5:** passar sobre o **próprio rastro
  NÃO mata**, nem jogador nem bot. A fase 5 mantinha a morte por auto-trilha
  para humanos (cruzamento "real" com arco ≥ 200 px); a regra do Paper.io
  pedida nesta fase é a ausência total de morte por auto-trilha.
- Correção (`src/systems/collision.py`): bloco inteiro de auto-trilha
  removido (checagem por índice/arco, `ARC_SKIP`, guarda de cabeça presa);
  imports `MIN_SELF_TRAIL`/`SELF_IMMUNITY_POINTS` removidos do módulo
  (as constantes seguem em `game_config.py` por compatibilidade).
  `game.py`: `reason` do loop de kills é sempre `"trail_cut"`; texto
  `"self_trail"` removido do mapa de causas e de `main.py`;
  `Entity.death_reason` documenta só `trail_cut|captured|no_space|disconnect`.
- Teste `test_self_trail_kills_human_only` invertido para
  `test_self_trail_never_kills` (jogador e bot cruzando a própria trilha
  não morrem). Só morre quem tem o rastro cortado por OUTRO.

### 7.2 Território / flood fill (`world.py`, `territory_fill.py`)

1. **Over-claim sistemático (médio).** `compute_claim_mask` usava a barreira
   ESPESSADA como máscara de pintura (faixa de 3 células ao longo da trilha)
   e o `by_flood` incluía as células da parede (o flood nunca as alcança).
   Todo claim ganhava ~2 células extras por célula de trilha (em loops
   pequenos, dobrava o ganho). Correção: `trail_mask` usa a trilha fina
   (`barrier_local`) e `by_flood` exclui o halo externo (halo com vizinho
   do exterior); o halo interno continua sendo área fechada e é conquistado.
2. **Ponte atravessava terra inimiga (baixo).** `_bridge_endpoints` fazia BFS
   por qualquer célula e pintava o caminho (até 32 células) quando a base
   era roubada entre sair e voltar. Correção: BFS só atravessa célula
   jogável sem dono ou própria.
3. **Respawn sem espaço indevido (médio).** `random_unowned_point` varria o
   fallback em lattice de 4 em 4 e perdia bolsos pequenos fora da grade →
   `no_space` com espaço livre real. Correção: varredura completa das
   células vazias e jogáveis via NumPy.
4. **Corrida claim assíncrono × escritas da thread principal (médio).**
   A thread de claim escreve direto no grid/`_counts` (o docstring de
   `_ClaimTask` afirmava o contrário) enquanto o mesmo frame rodava
   respawn (`seed_starting_territory`), kills (`transfer_owner`/
   `clear_owner`), bombas (`set_owner_cell`) e placar. Correção: join do
   claim pendente após o loop de entidades (antes de colisões/bombas/
   placar) e antes de cada `_respawn`; docstring corrigido.
5. **Claim rápido descartado (crítico, achado na verificação).**
   `_join_pending_claim` testava `task.done`: um claim que terminava antes
   do join tinha o resultado descartado — sem crédito de células, sem
   partículas/som, sem kill de captura, e `last_claimed_cells` ficava
   obsoleto para o próximo claim. Correção: o sinal de "há claim a
   coletar" é `_claim_pending_entity`, não `task.done`.
6. **`_counts[0]` negativo (baixo).** `_counts` começava vazio e a primeira
   pintura de célula vazia o deixava negativo. Correção: inicializado com
   o total de células jogáveis, recalculado em `apply_arena_polygon`, e
   piso `max(0, …)` em `set_owner_cell`, `apply_grid_patch` e no claim.
7. **Normal invertida em istmo fino (baixo).** A normal inward era testada
   a 12 px de cada lado; em feição < 24 px os dois lados eram não-jogáveis
   e a normal invertia, empurrando a entidade para fora do contorno.
   Correção: testa os dois lados a 6 px e a 12 px; sem lado decisivo,
   mantém a normal em vez de inverter no escuro.
8. **Túnel por fenda fina (baixo).** `resolve_motion` testava só o centro de
   destino; fenda não-jogável mais fina que o passo (~3 px) era atravessada
   sem detecção. Correção: testa também o ponto médio do passo. O raio do
   corpo continua sem margem extra (a trilha cola na borda como no original).
9. **`apply_arena_polygon` falhava em silêncio (baixo).** Polígono com
   < 32 células mantinha a máscara anterior sem sinal. Correção: `logger.warning`.

### 7.3 IA / movimentação (`bot.py`, `player.py`, `trail.py`, `main.py`)

1. **Amostragem do `_strategic_turn` (médio).** O passo era multiplicado
   pelo índice (amostras a 6, 18, 36, 60, 90, 126 px) e uma parede a 24 px
   caía entre duas amostras. Correção: passo uniforme de 6 px.
2. **Retorno à base empurrava para fora (médio).** Sem raio reto até casa
   (mapa côncavo), o fallback `_strategic_turn` premiava célula sem dono
   (+0,5) e penalizava a própria (−0,1) — o bot em retorno, com a trilha
   exposta, continuava expandindo até morrer. Correção: modo `prefer_own`
   (própria +0,5, sem dono −0,1) usado pelo `_do_return`.
3. **Evade com lookahead 3× menor (médio).** `_do_evade` usava lookahead 12
   (144 px) contra 28 do retorno (336 px): casa a 150–336 px não era vista
   e o bot fugia para longe em vez de voltar. Correção: 28 nos dois.
4. **Toque de direção durava 1 frame (médio).** Segurando DIREITA e tocando
   CIMA, o buffer era consumido e a tecla segurada voltava a mandar no
   frame seguinte — o toque era ignorado. Correção: a tecla do último
   toque (`_override_key`) manda enquanto estiver pressionada.
5. **`_steer_to` permitia reversão de 180° (baixo).** O docstring prometia
   excluir, o código incluía — o bot voltava sobre a própria trilha e o
   polígono de claim ficava degenerado. Correção: reversão excluída dos
   candidatos.
6. **Anti-serrote cortava curvas (baixo).** `_JITTER_DIST = 6 px` fazia uma
   curva legítima de 90° (ponto a ~3,5 px) ser substituída por uma
   diagonal — o polígono de claim perdia o canto. Correção: limite 2 px
   (só micro-tremor).
7. **BBox obsoleta após o replace (baixo).** `_expand_bbox` só cresce; o
   ponto substituído podia ser o extremo da caixa. Correção:
   `_recompute_bbox()` após substituir.
8. **Anti-stuck sorteava a direção atual (baixo).** O fallback incluía a
   direção atual (empurrar a parede) e a reversão, e as perpendiculares
   só eram testadas a 30 px. Correção: testa perpendiculares a 12 px e
   30 px; sorteio só entre perpendiculares.
9. **Tecla perdida no countdown (baixo).** `KEYDOWN` durante os 3 s era
   descartado. Correção: entra no buffer e vale no início da partida.
10. **Intercept mirava fora do mapa (baixo).** O ponto previsto do inimigo
    (~87 px à frente) não era validado e guiava o bot para a parede.
    Correção: ponto fora do mapa vira a posição atual do inimigo.

### 7.4 Eliminação / LAN (`game.py`, `lan.py`, `player.py`)

1. **Cliente perdia diffs de grade para sempre (crítico).** O host consome
   o dirty bbox ao enviar e o cliente descarta estados intermediários
   (1 `pop` por frame; pausa/hitch > 50 ms). Nada reenviava os patches
   perdidos. Reprodução: 1 s pausado com 5 blocos pintados → 256 células
   divergentes, 4 de 5 blocos perdidos. Correção: cliente detecta gap de
   `seq` e envia `{"type": "resync"}`; servidor marca o pedido e o host
   reenvia a grade completa no próximo broadcast.
2. **Desconexão não era eliminação (médio).** O remoto recebia flags
   diretas, sem `_eliminate`: mantinha 113 células, `deaths=0`,
   `death_reason=None` e trilha ativa. Correção: `_eliminate(ent, None,
   "disconnect")` + `clear_owner` + `permanent_out` (sem respawn).
3. **Respawn `no_space` sem contabilizar (médio).** Mantinha o território
   no placar, `deaths` em 0, e chamava `_finish` no meio do loop de
   entidades (o `update` continuava simulando o resto do frame).
   Correção: `deaths += 1`, `clear_owner`, e `return` por `finished`
   após o respawn no loop.
4. **Efeitos obsoletos após a morte (baixo).** `Entity.kill` não limpava
   `bot_effects` nem restaurava `speed` (só `Bot.kill` fazia): humano
   remoto morto com SHIELD+SPEED ficava com `speed=310` e o cliente
   exibia escudo que o host não tinha. Correção: limpeza em
   `Entity.kill` (com guarda `getattr`, pois o atributo é criado sob
   demanda); `Bot.kill` removido por redundância.
5. **Snapshot sem mortes/causas (baixo).** `ents_state` não enviava
   `deaths`/`death_reason`/`last_killer_name`: o resumo pós-partida do
   cliente mostrava 0 mortes para todos. Correção: os três campos viajam
   no snapshot (e entram no `sig`) e são aplicados no cliente.
6. **Kill de captura 1 frame atrasado (baixo).** No caminho assíncrono, o
   kill usava a posição atual do alvo, 1 frame depois do claim.
   Correção: `_async_claim` registra o snapshot de posições e
   `_check_capture_kills` usa as posições do instante do claim.
7. **Morte dentro do `draw()` / pausado (baixo).** O join do claim no
   `draw()` podia eliminar e encerrar a partida com o jogo pausado.
   Correção: `draw()` faz join com `allow_combat=False` e o kill de
   captura é adiado para o próximo `update()`.
8. **Sem timeout de heartbeat (baixo).** Host silencioso sem fechar o
   socket deixava o cliente prevendo para sempre (`SO_KEEPALIVE` ~2 h).
   Correção: sem estados por 5 s (após o primeiro aplicado), derrota
   por `disconnect`.
9. **Desconexão nunca detectada (crítico, achado na verificação).**
   `close()` sozinho não interrompe o `recv()` bloqueado na thread de
   recepção nem envia o FIN — o par nunca ficava sabendo da queda.
   Reprodução: cliente desconecta e o servidor segue com o cliente na
   lista por 3+ s. Correção: `shutdown(SHUT_RDWR)` antes de `close()`
   em `LanClient.disconnect()` e `LanServer.stop()` (incluindo os
   sockets dos clientes).

### Verificação
```bash
python -m pytest tests/ -q        # 134 passed (110 + 24 novos)
python -m pyflakes main.py src/   # limpo (exceto aviso inofensivo em audio.py)
SDL_VIDEODRIVER=dummy timeout 6 python3 main.py  # boot: 6 s sem crash (exit 124 = timeout)
```
Testes novos: `tests/test_bot_logic_fixes.py` (11: amostragem uniforme,
retorno/evade, reversão, intercept, anti-stuck, input do jogador, cantos
e bbox da trilha) e `tests/test_world_lan_fixes.py` (13: trilha fina,
ponte, bolso de respawn, `_counts`, kill limpo, consistência de
contadores em 300 frames, `no_space`, kill adiado do draw, claim rápido
não descartado, ressincronização após pausa, desconexão real, mortes no
resumo do cliente, timeout de heartbeat). Os 3 testes de integração LAN
reproduzem os cenários dos auditores (pausa de 1 s com 5 blocos,
desconexão 1v1, eliminação 4v4) com sockets reais em localhost.
