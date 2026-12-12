# Bibliotecas — PAPERWORLDS 1.5.0

Dependências declaradas em `requirements.txt`:

| Pacote | Versão mínima | Uso no jogo |
|--------|----------------|-------------|
| pygame | 2.5.0 | Janela, eventos, desenho, fontes, mixer, relógio |
| numpy | 1.24.0 | Grade, flood e claim do território (`world.py`, `territory_fill.py`) e amostras do áudio sintético em `src/systems/audio.py` |

O restante é biblioteca padrão do Python.

## Biblioteca padrão

| Módulo | Onde entra | Função no projeto |
|--------|------------|-------------------|
| `sys` | `main.py`, `log_setup.py` | Caminho de importação, saída do log, encerrar |
| `os` | `main.py`, `assets.py`, `audio.py`, `brazil_maps.py`, `sprite_manager.py` | Caminhos de arquivos |
| `json` | `main.py`, `brazil_maps.py`, `sprite_manager.py`, `lan.py` | Save, dados de mapa/sprite e mensagens LAN |
| `math` | movimento, trilha, colisão, menus, partículas, power-ups, mapas | Distância, seno, tangente, scanline |
| `random` | `game.py`, `bot.py`, `particles.py`, `powerups.py`, `menus.py` | Spawn, IA, efeitos, partículas do menu |
| `threading` | `game.py`, `lan.py` | Claim grande em thread daemon (`_ClaimTask`); loops de rede (accept, cliente, recepção) |
| `socket` | `lan.py` | TCP do multiplayer |
| `struct` | `lan.py` | Framing de 4 bytes das mensagens |
| `zlib` | `lan.py` | Compressão JSON dos snapshots |
| `logging` | `log_setup.py`, `bot.py`, `sprite_manager.py`, `lan.py`, `world.py` | Log de depuração |
| `pathlib.Path` | `log_setup.py`, `sprite_manager.py` | Pasta de log e raiz dos assets |
| `dataclasses` | `difficulty.py` | `DifficultyProfile` imutável |
| `collections.deque` | `world.py`, `territory_fill.py` | BFS da ponte de claim e flood |
| `typing` | quase todos os módulos | Anotações `List`, `Tuple`, `Dict`, `Optional`, `Set`, `Callable` |
| `__future__.annotations` | módulos com tipos adiados | Adia avaliação das anotações |

## pygame — superfícies e loop

| API | Arquivo | Papel |
|-----|---------|-------|
| `pygame.init` / `display.set_mode` / `display.flip` | `main.py` | Janela, tela cheia, quadro |
| `pygame.time.Clock.tick_busy_loop` | `main.py` | Trava o quadro em 60 Hz |
| `pygame.event` / `key.get_pressed` | `main.py`, menus, `Player.handle_input` | Teclado e mouse |
| `pygame.font` | `Assets` | Fontes Kenney |
| `pygame.draw` | entidades, HUD, menus, partículas, power-ups, `game.draw` | Círculos, retângulos, linhas |
| `pygame.Surface` / `SRCALPHA` | desenho com transparência | Escudo, overlay da contagem, partículas |
| `pygame.mixer` | `AudioManager` | Reproduz sons |
| `pygame.image` | `SpriteManager` | Carrega PNG quando o caminho existe |

## numpy — território e áudio

`_tone` em `audio.py` monta um vetor de amostras (seno ou quadrada) e entrega ao mixer. No território, `world.py` guarda a grade e os contadores em arrays NumPy (`_grid_np`, `_play_np`, `_counts`) e `territory_fill.py` faz o flood, o scanline e a máscara do claim com operações vetorizadas — incluindo o diff RLE da grade enviado ao cliente LAN.
