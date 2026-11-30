# src/entities

## trail.py

`Trail.add_point` · `clear` · `is_near_start`

## player.py

`Entity`: direção, trilha, kill, draw  
`Player.handle_input` ← WASD/setas (180° permitido)

## bot.py

`Bot.update_ai` — FSM explore / claim / hunt / flee + `DifficultyProfile`

## world.py

`WALL_SLIDE_SPEED_MULT = 1.5`

| API | Papel |
|-----|-------|
| `resolve_motion` | livre ou deslize |
| `claim_polygon` | scanline |
| `transfer_owner` | pós-kill |
| `apply_arena_polygon` | máscara estado |
| respawn helpers | disco livre raio 4 |

```mermaid
flowchart TD
  RM[resolve_motion] --> livre?
  livre? -->|não| outline[_slide_on_outline]
  outline --> inset[inset para dentro]
```

```mermaid
flowchart TD
  claim --> raster --> seal --> bridge --> scanline --> paint
```
