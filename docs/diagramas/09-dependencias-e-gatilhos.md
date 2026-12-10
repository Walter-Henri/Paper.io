# Dependências e gatilhos

```mermaid
flowchart TB
  main --> GameSession
  main --> UI
  main --> LanLobbyScreen
  GameSession --> World
  GameSession --> Player
  GameSession --> Bot
  GameSession --> systems
  GameSession --> lan
  Bot --> Player
  Player --> Trail
```

| Evento | Cadeia |
|--------|--------|
| Início nível | Session + countdown 3s |
| Movimento | input/AI → resolve_motion |
| Deslize | slide_sign × 1.5 |
| Pintar | claim flood + scanline |
| Kill | collision → transfer |
| Respawn | disco livre ou permanent_out |
| Vitória | 99,5% arena ou último sobrevivente |
| Snapshot LAN | host ~20 Hz → cliente aplica grade e entidades |
| Gap de seq | cliente pede resync → host reenvia grade completa |
| Desconexão | eliminação, território neutro |
| Save | quit / fim |
