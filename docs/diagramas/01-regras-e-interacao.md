# Regras, níveis e interação

## Vitória

| Condição | Onde | Efeito |
|----------|------|--------|
| `count_owned(e.id) >= arena_cells` | `GameSession.update` | `_finish(won=(e is player))` |
| Player 100% | idem | `won=True` |
| Bot 100% | idem | `won=False` (derrota do player) |

## Derrota / eliminação

| Condição | Onde | Efeito |
|----------|------|--------|
| Cabeça ∩ trilha alheia | `check_collisions` | `kill` + possível `transfer_owner` |
| Player sem respawn | `_respawn` | `permanent_out`, `_finish(won=False)` |
| Bot sem respawn | `_respawn` | só aquele bot sai |
| Escudo no player | `check_collisions` | ignora hit |
| Autocolisão | collision | **não mata** |

## Níveis

| Item | Valor |
|------|-------|
| Inicial | save ou 1 |
| Teto | nenhum |
| Mapa | `STATE_ORDER[(level-1) % 27]` |
| Bots | 8 |
| IA | `promote_tier` + `evolve_for_level` |

## Interação usuário ↔ PC

```mermaid
flowchart LR
  U[Usuário] -->|teclado/mouse| EV[pygame.event]
  EV --> ML[main loop]
  ML --> Menu
  ML --> Select
  ML --> Session
  ML --> GameOver
  Session --> World
  Session --> Bot
  ML -->|flip| U
```

| Entrada | Ação |
|---------|------|
| Jogar | STATE_SELECT |
| Confirmar skin | GameSession + countdown 3s |
| WASD/setas | direção |
| P | pausa |
| Esc | menu |
| M | mute |
| F11 / Alt+Enter | fullscreen |
| Próximo nível | level+1, nova sessão |

## Loop de frame

```mermaid
sequenceDiagram
  participant C as tick_busy_loop 60
  participant E as event.get
  participant S as sim 1/60
  participant D as draw+flip
  C->>E: frame
  E->>S: update
  S->>D: render
```
