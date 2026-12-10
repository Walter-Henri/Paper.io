# main.py

## Imports

`sys`, `os`, `json`, `math`, `pygame`  
`configure_logging`, `game_config`, `Assets`, `AudioManager`, `sprite_manager`, `GameSession`, `HUD`, `MainMenu`, `SkinSelect`, `GameOverScreen`, `LanLobbyScreen`

## Constantes

`STATE_MENU`, `STATE_SELECT`, `STATE_PLAYING`, `STATE_GAMEOVER`, `TARGET_DT=1/60`, `MAX_DT`

## Funções

| Função | Papel |
|--------|-------|
| `_load_save` | JSON |
| `_write_save` | JSON |
| `_quit` | pygame.quit + exit |
| `main` | loop |

## Estados

```mermaid
stateDiagram-v2
  [*] --> menu
  menu --> select: Jogar
  menu --> lobby: Multijogador (LAN)
  lobby --> playing: start_match
  lobby --> menu: voltar
  select --> playing: confirm
  playing --> gameover: finished
  gameover --> select: restart
  gameover --> menu: menu
  gameover --> playing: next_level
  gameover --> lobby: revanche (LAN)
  playing --> menu: Esc
```
