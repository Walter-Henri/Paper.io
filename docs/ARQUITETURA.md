# Arquitetura — PAPERWORLDS 1.3.17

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
| `STATE_PLAYING` | Partida | `GameSession.draw` + `HUD` |
| `STATE_GAMEOVER` | Fim ou vitória | `GameOverScreen` |

Ao confirmar a skin ou avançar de nível, `countdown` começa em 3. Enquanto for maior que zero, `session.update` não roda.

## Um tick de partida

1. `_join_pending_claim` aplica o claim da thread anterior, se houver.
2. `Player.handle_input` e velocidade (power-up de velocidade).
3. Para cada entidade viva: IA do bot, `World.resolve_motion`, trilha e claim.
4. `check_collisions`. Morte transfere território (`transfer_owner`).
5. Power-ups, partículas, notificações, câmera.
6. Se a posse chegar a 100% da arena, `_finish`.

Desenho (uma vez por quadro, depois da simulação): território em faixas, vazio, contorno do estado, trilhas, entidades, apelidos, marcador do jogador, HUD.

## Dados do mundo

`World` guarda:

| Campo | Tipo | Papel |
|-------|------|-------|
| `grid` | `bytearray` | Dono de cada célula (0 = livre) |
| `playable` | `bytearray` | 1 se a célula está dentro do estado |
| `outline` | lista de pontos | Contorno usado no deslize |
| `_counts` | dict | Células por dono |
| `_buf_a`, `_buf_b`, `_buf_c` | `bytearray` | Buffers reutilizados pelo flood antigo |

Célula = 6 px. Mundo = 882 × 882.

## Movimento

`resolve_motion` recebe posição, velocidade e `slide_sign`.

- Se o destino está livre e longe da borda, anda reto e pode zerar `slide_sign` só depois de `SLIDE_RELEASE_PX`.
- Se encosta, `_slide_on_outline` percorre o polígono (`_outline_hit` + `_outline_travel`) e coloca o corpo 8 px para dentro.
- Sem máscara, o deslize usa eixos do retângulo e `_walk_safe`.
- `GameSession` multiplica a velocidade por `WALL_SLIDE_SPEED_MULT` (1,5) quando `slide_sign != 0`.

## Conquista

`claim_enclosed_area`:

1. Rasteriza a trilha (`_rasterize_segment`).
2. Fecha a ponta se estiver perto do início.
3. Sela diagonais e liga as pontas ao território (`_seal_diagonal_gaps`, `_bridge_endpoints`).
4. Scanline par-ímpar no polígono fechado: cada célula jogável do interior muda de dono.
5. Pinta também as células da barreira.

Claims com 60 pontos ou mais vão para `_ClaimTask` (cópia dos pontos, thread daemon). Claims menores rodam no tick.

## Morte e respawn

Colisão ignora a própria trilha. Trilha alheia mata, salvo escudo do jogador.

`random_unowned_point` só aceita um disco de raio `RESPAWN_CLEAR_RADIUS_CELLS` livre e jogável. Sem ponto, aquele personagem encerra. Os outros seguem até 100%.

## IA

`Bot.update_ai` escolhe, no intervalo do perfil: power-up, fuga, interceptação, caça, retorno ou expansão. O nível da partida sobe o perfil com `evolve_for_level` / `promote_tier` (fácil, médio, difícil).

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
| `src/systems/*` | Câmera, colisão, áudio, sprites, partículas, power-ups |
| `src/ui/menus.py` | Menu, skins, fim |
| `src/ui/hud.py` | Placar, minimapa, pause |
