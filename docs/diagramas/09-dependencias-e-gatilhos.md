# Dependências e gatilhos

```mermaid
flowchart TB
  main --> GameSession
  main --> UI
  GameSession --> World
  GameSession --> Player
  GameSession --> Bot
  GameSession --> systems
  Bot --> Player
  Player --> Trail
```

| Evento | Cadeia |
|--------|--------|
| Início nível | Session + countdown 3s |
| Movimento | input/AI → resolve_motion |
| Deslize | slide_sign × 1.5 |
| Pintar | claim scanline |
| Kill | collision → transfer |
| Respawn | disco livre ou permanent_out |
| Vitória | 100% arena |
| Save | quit / fim |
