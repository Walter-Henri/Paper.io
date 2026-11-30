# Bibliotecas

## Externas

| Lib | Onde | APIs usadas |
|-----|------|-------------|
| pygame | main, game, UI, systems, entities | init, display, event, key, draw, font, Surface, Clock.tick_busy_loop, mixer, image, transform, FULLSCREEN |
| numpy | audio | buffers de som |

## Padrão

| Módulo | Onde | Uso |
|--------|------|-----|
| sys | main | path, exit |
| os | main, maps, sprites | paths |
| json | save, maps, sprites | load/dump |
| math | vários | hypot, sin, cos, ceil |
| random | game, bot, menus | spawn, IA |
| threading | game | claim async |
| logging | log_setup | logs |
| pathlib | sprite_manager | Path |
| dataclasses | difficulty | Profile |
| collections | world | deque |
| typing | vários | anotações |
