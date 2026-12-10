# Regras, níveis e interação

## Vitória

| Condição | Onde | Efeito |
|----------|------|--------|
| Posse ≥ 99,5% da arena (`WIN_PERCENT`) | `GameSession.update` | `_finish(won=(e is player))` |
| Último sobrevivente | idem | `_finish(won=True)` para quem restou |
| Player 99,5% | idem | `won=True` |
| Bot 99,5% | idem | `won=False` (derrota do player) |

## Derrota / eliminação

| Condição | Onde | Efeito |
|----------|------|--------|
| Cabeça ∩ trilha alheia | `check_collisions` | `kill` + possível `transfer_owner` |
| Player sem respawn | `_respawn` | `permanent_out`, `_finish(won=False)` |
| Bot sem respawn | `_respawn` | só aquele bot sai |
| Sem espaço p/ respawn | `_respawn` | território limpo, morte contada |
| Escudo no dono da trilha | `check_collisions` | ignora o corte |
| Autocolisão (próprio rastro) | collision | **não mata** (nem jogador nem bot) |
| Desconexão (LAN) | `_lan_host_step` | eliminação: território neutro, morte contada |

## Níveis

| Item | Valor |
|------|-------|
| Inicial | 1 (Distrito Federal, menor mapa) |
| Teto | 27 (Amazonas); vitória no 27 = campanha concluída |
| Mapa | `STATE_ORDER[level-1]`, ordem crescente de área geográfica real |
| Bots | solo 8; LAN conforme formato e humanos |
| IA | `promote_tier` + `evolve_for_level` |

## Multiplayer LAN (até 8 jogadores simultâneos)

| Item | Valor |
|------|-------|
| Formatos (FFA, sem times) | 1v1 = 2 slots, 2v2 = 4 slots, 4v4 = 8 slots |
| Host | autoritativo, snapshot a ~20 Hz (diff RLE da grade) |
| Lobby | tecla **F** troca o formato; tecla **B** alterna Com Bots / Só PvP; teclas **1–0** escolhem a cor (exclusiva, validada pelo host) |
| Ressincronização | gap de `seq` no cliente pede a grade completa (`resync`) |
| Heartbeat | sem estados por 5 s, o cliente encerra por `disconnect` |
| Revanche | volta ao lobby sem fechar os sockets |

## Interação usuário ↔ PC

```mermaid
flowchart LR
  U[Usuário] -->|teclado/mouse| EV[pygame.event]
  EV --> ML[main loop]
  ML --> Menu
  ML --> Select
  ML --> Lobby
  ML --> Session
  ML --> GameOver
  Session --> World
  Session --> Bot
  ML -->|flip| U
```

| Entrada | Ação |
|---------|------|
| Jogar | STATE_SELECT |
| Multijogador (LAN) | STATE_LAN_LOBBY |
| Confirmar skin | GameSession + countdown 3s |
| WASD/setas | direção |
| P | pausa |
| Esc | menu |
| M | mute |
| F11 / Alt+Enter | fullscreen |
| F (lobby) | troca o formato 1v1 / 2v2 / 4v4 |
| B (lobby) | alterna Com Bots / Só PvP |
| 1–0 (lobby) | escolhe a cor do jogador (exclusiva; ocupada fica indisponível) |
| Próximo nível | level+1, nova sessão (só solo, níveis 1–26) |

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
