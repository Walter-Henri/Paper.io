# src/core

## log_setup.py

`configure_logging(debug)` — início do main.

## brazil_maps.py

| Função | Papel |
|--------|-------|
| `_load_outlines` | JSON |
| `get_state_polygon` | bruto |
| `project_polygon` | escala |
| `_simplify_ring` / `_chamfer_ring` / `_smooth_polygon` | suaviza |
| `state_arena_polygon` | final |
| `point_in_polygon` | ray-cast |

`STATE_ORDER`: 27 estados em ordem crescente de área geográfica real (1 Distrito Federal … 27 Amazonas).

## game.py

**Classes:** `_ClaimTask`, `GameSession`

| Método sessão | Papel |
|---------------|-------|
| `__init__` | mundo + entidades |
| `update` | tick completo |
| `draw` | render |
| `_respawn` / `_award_territory` / `_finish` / `_eliminate` | ciclo de vida |
| `_bomb_claim` | power-up |
| `_lan_host_step` | host: snapshot ~20 Hz |
| `_lan_client_step` | cliente: aplica snapshot, resync, heartbeat |

```mermaid
flowchart TD
  join[_join_pending_claim] --> input
  input --> motion[resolve_motion]
  motion --> trail
  trail --> col[check_collisions]
  col --> win{99,5% arena ou último sobrevivente?}
  win -->|sim| finish
```
