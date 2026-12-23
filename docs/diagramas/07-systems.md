# src/systems

| Módulo | API principal |
|--------|----------------|
| collision | `check_collisions` (próprio rastro nunca mata) |
| camera | `follow`, `offset` |
| particles | `emit_*`, `update`, `draw` |
| powerups | `PowerUpManager` (size_up, speed, bomb, shield, eagle, magnet; teto 26) |
| territory_fill | `compute_claim_mask`, `flood_exterior_local` |
| assets | `font` |
| audio | `play`, `toggle` |
| sprite_manager | `get`, `get_scaled` |
| theme_manager | `INTERFACE_THEMES` (padrao/atual/arte_gif), `normalize_interface_theme`, `get_palette` |

```mermaid
flowchart LR
  GameSession --> collision
  GameSession --> camera
  GameSession --> particles
  GameSession --> powerups
  GameSession --> territory_fill
  main --> assets
  main --> audio
  assets --> sprite_manager
```
