# Arquitetura — PAPERWORLDS 1.6.2

O programa é um loop único no processo principal. A única thread extra é a de conquista grande (`_ClaimTask`), e o resultado só entra no grid no começo do próximo `update`.

## Camadas

```
main.py
  estados: menu, seleção, partida, game over
  passo fixo de 1/60 s
        |
        v
GameSession                         HUD / menus / áudio / assets
  input, IA, movimento, trilha
  colisão, power-up, câmera, desenho
        |
        +-- World          grade, máscara, deslize, conquista
        +-- Player / Bot   Entity + Trail
        +-- brazil_maps    polígono do estado
        +-- collision      trilha alheia
        +-- powerups       itens e efeitos
        +-- particles      efeitos
        +-- camera         enquadramento
```

## Estados da aplicação

`main.py` guarda `state`:

| Constante | Tela | Quem desenha |
|-----------|------|----------------|
| `STATE_MENU` | Início | `MainMenu` |
| `STATE_SELECT` | Escolha da skin | `SkinSelect` |
| `STATE_LAN_LOBBY` | Lobby multiplayer | `LanLobbyScreen` |
| `STATE_PLAYING` | Partida | `GameSession.draw` + `HUD` |
| `STATE_GAMEOVER` | Fim ou vitória | `GameOverScreen` |

Ao confirmar a skin ou avançar de nível, `countdown` começa em 3. Enquanto for maior que zero, `session.update` não roda.

## Um tick de partida

1. `_join_pending_claim` aplica o claim da thread anterior, se houver.
2. `Player.handle_input` e velocidade (power-up de velocidade).
3. Para cada entidade viva: IA do bot, `World.resolve_motion`, trilha e claim via `GameSession._update_trail_async` (trilhas com ≥ 60 pontos vão para a thread `_ClaimTask`; menores são síncronas).
4. Novo `_join_pending_claim` antes de colisões, bombas e placar.
5. `check_collisions`. Morte transfere território (`transfer_owner`).
6. Power-ups, partículas, notificações, câmera.
7. Se a posse chegar a ≥ 99,5% da arena (`WIN_PERCENT`) ou restar um só sobrevivente, `_finish`.

Desenho (uma vez por quadro, depois da simulação): território em faixas, vazio, contorno do estado, trilhas, entidades, apelidos, marcador do jogador, HUD.

## Dados do mundo

`World` guarda:

| Campo | Tipo | Papel |
|-------|------|-------|
| `grid` | `bytearray` | Dono de cada célula (0 = livre) |
| `playable` | `bytearray` | 1 se a célula está dentro do estado |
| `outline` | lista de pontos | Contorno usado no deslize |
| `_counts` | dict | Células por dono (soma = células jogáveis; `_counts[0]` conta as livres) |
| `_buf_c` | `bytearray` | `wall_paint` pré-alocado do claim |

Célula = 6 px. Mundo = 764 × 764 células (4584 × 4584 px).

## Movimento

`resolve_motion` recebe posição, velocidade e `slide_sign`.

- Se o destino está livre e longe da borda, anda reto e pode zerar `slide_sign` só depois de `SLIDE_RELEASE_PX`.
- Se encosta, `_slide_on_outline` percorre o polígono (`_outline_hit` + `_outline_travel`) e coloca o corpo 8 px para dentro.
- Sem máscara, o deslize usa eixos do retângulo e `_walk_safe`.
- `GameSession` multiplica a velocidade por `WALL_SLIDE_SPEED_MULT` (1,5) quando `slide_sign != 0`.

## Conquista

`claim_enclosed_area` (flood em `src/systems/territory_fill.py`):

1. Rasteriza a trilha (`_rasterize_segment`).
2. Fecha a ponta se estiver perto do início.
3. Sela diagonais e liga as pontas ao território (`_seal_diagonal_gaps`, `_bridge_endpoints` — a ponte nunca atravessa terra inimiga).
4. Flood do exterior com parede = trilha espessada + território próprio + não-jogável; o interior inalcançável muda de dono. O halo externo do espessamento fica fora do claim.
5. Pinta também as células da trilha fina (não a faixa espessada).

Claims com 60 pontos ou mais vão para `_ClaimTask` (cópia dos pontos, thread daemon). Claims menores rodam no tick. O kill de captura usa as posições do instante do claim.

## Morte e respawn

Passar sobre o próprio rastro **não mata** (nem jogador nem bot). Quem corta a trilha alheia mata o DONO dela e fica com o território. Escudo no dono da trilha protege o dono contra o corte. Vitória: pintar ≥ 99,5% da área jogável ou ser o último sobrevivente. Cada entidade tem 4 vidas (`STARTING_LIVES`).

`random_unowned_point` só aceita um disco de raio `RESPAWN_CLEAR_RADIUS_CELLS` (4 células) livre e jogável, com varredura completa das células vazias (acha bolsos pequenos). Sem ponto, aquele personagem é eliminado: território limpo, morte contada.

## IA

`Bot.update_ai` escolhe, no intervalo do perfil: power-up, fuga, interceptação, caça, retorno ou expansão. O nível da partida sobe o perfil com `evolve_for_level` / `promote_tier` (fácil, médio, difícil). Amostragem uniforme de 6 px no `_strategic_turn`; retorno prefere o próprio território (`prefer_own`); evade com lookahead 28; `_steer_to` sem reversão de 180°.

## Multiplayer LAN (até 8 jogadores simultâneos)

Host autoritativo (`src/network/lan.py`, `src/ui/lan_lobby.py`): formatos FFA sem times — 1v1 (2 slots), 2v2 (4 slots), 4v4 (8 slots). O host escolhe o formato com a tecla **F** e os bots com a tecla **B** (Com Bots / Só PvP); bots preenchem os slots vazios. Seleção exclusiva de cores no lobby: cada jogador escolhe uma das 10 cores (`SKINS`, `skin_idx` 0–9, clique ou teclas 1–0); o host valida por ordem de chegada (`LanServer.request_skin()` sob lock), a troca usa a mensagem `skin`, o mapa `player_id → skin_idx` é propagado via `lobby_state`, trocar/sair libera a cor, e a partida usa as cores escolhidas (bots só com cores livres). Snapshot a ~20 Hz (diff RLE da grade, grade completa na 1ª transmissão, nomes, cores, score, power-ups, notificações e fim de partida); gap de `seq` no cliente pede a grade completa (`resync`). Desconexão vira eliminação (território neutro, morte contada); sem estados por 5 s, o cliente encerra por falta de heartbeat. Revanche volta ao lobby sem fechar os sockets. O cliente não simula nem semeia power-ups.

## Temas de interface

Configurações → Configurações de Interface: **Tema Padrão** (padrão inicial, sem sprites de background), **Arte - mapa do Brasil em papel, arte única** (com `bg.menu`, JPG estático), **Arte (GIF) - mapa do Brasil em papel, arte única** (a mesma arte em GIF animado, `bg.menu_gif`, 49 frames) e **Tema Natalino** (backgrounds natalinos no menu, seleção de skin, vitória e game over, com neve caindo e paleta natalina). Escolha salva em `save.json` (`interface_theme`).

## Arquivos por responsabilidade

| Caminho | Responsabilidade |
|---------|------------------|
| `main.py` | Janela, estados, 60 Hz, save, fullscreen, contagem |
| `src/config/game_config.py` | Números, cores, skins, direções |
| `src/config/difficulty.py` | Perfis dos bots |
| `src/config/sprite_config.py` | Chaves visuais |
| `src/core/game.py` | Partida |
| `src/core/brazil_maps.py` | Estados |
| `src/core/log_setup.py` | Logging |
| `src/entities/world.py` | Grade, física da borda, tinta |
| `src/entities/player.py` | Entidade e jogador |
| `src/entities/bot.py` | IA |
| `src/entities/trail.py` | Pontos da trilha |
| `src/systems/*` | Câmera, colisão, áudio, sprites, partículas, power-ups, flood fill (`territory_fill.py`) |
| `src/network/lan.py` | Servidor/cliente LAN, snapshot, resync, heartbeat |
| `src/ui/lan_lobby.py` | Lobby LAN |
| `src/ui/menus.py` | Menu, skins, fim |
| `src/ui/hud.py` | Placar, minimapa, pause |
