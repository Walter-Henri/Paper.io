# Bibliotecas

## Externas

| Lib | Onde | APIs usadas |
|-----|------|-------------|
| pygame | main, game, UI, systems, entities | init, display, event, key, draw, font, Surface, Clock.tick_busy_loop, mixer, image, transform, FULLSCREEN |
| numpy | audio, world, territory_fill | buffers de som; grade, flood e claim do território |

## Padrão

| Módulo | Onde | Uso |
|--------|------|-----|
| sys | main | path, exit |
| os | main, maps, sprites | paths |
| json | save, maps, sprites | load/dump |
| math | vários | hypot, sin, cos, ceil |
| random | game, bot, menus | spawn, IA |
| threading | game, lan | claim async; loops de rede (accept, cliente, recepção) |
| socket | lan | TCP do multiplayer |
| struct | lan | framing de 4 bytes das mensagens |
| zlib | lan | compressão JSON dos snapshots |
| logging | log_setup, lan, world | logs |
| pathlib | sprite_manager | Path |
| dataclasses | difficulty | Profile |
| collections | world, territory_fill | deque (BFS da ponte, flood) |
| typing | vários | anotações |
