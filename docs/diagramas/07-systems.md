# src/systems

| Módulo | API principal |
|--------|----------------|
| collision | `check_collisions` |
| camera | `update`, `world_to_screen` |
| particles | `emit_*`, `update`, `draw` |
| powerups | `PowerUpManager` (speed, shield, eagle, bomb) |
| assets | `font` |
| audio | `play`, `toggle` |
| sprite_manager | `get`, `get_scaled` |

```mermaid
flowchart LR
  GameSession --> collision
  GameSession --> camera
  GameSession --> particles
  GameSession --> powerups
  main --> assets
  main --> audio
  assets --> sprite_manager
```
