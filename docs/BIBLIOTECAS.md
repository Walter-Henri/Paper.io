# Bibliotecas — PAPERWORLDS 1.3.17

Dependências declaradas em `requirements.txt`:

| Pacote | Versão mínima | Uso no jogo |
|--------|----------------|-------------|
| pygame | 2.5.0 | Janela, eventos, desenho, fontes, mixer, relógio |
| numpy | 1.24.0 | Amostras do áudio sintético em `src/systems/audio.py` |

O restante é biblioteca padrão do Python.

## Biblioteca padrão

| Módulo | Onde entra | Função no projeto |
|--------|------------|-------------------|
| `sys` | `main.py`, `log_setup.py` | Caminho de importação, saída do log, encerrar |
| `os` | `main.py`, `assets.py`, `audio.py`, `brazil_maps.py`, `sprite_manager.py` | Caminhos de arquivos |
| `json` | `main.py`, `brazil_maps.py`, `sprite_manager.py` | Save e dados de mapa/sprite |
| `math` | movimento, trilha, colisão, menus, partículas, power-ups, mapas | Distância, seno, tangente, scanline |
| `random` | `game.py`, `bot.py`, `particles.py`, `powerups.py`, `menus.py` | Spawn, IA, efeitos, partículas do menu |
| `threading` | `game.py` | Claim grande em thread daemon (`_ClaimTask`) |
| `logging` | `log_setup.py`, `bot.py`, `sprite_manager.py` | Log de depuração |
| `pathlib.Path` | `log_setup.py`, `sprite_manager.py` | Pasta de log e raiz dos assets |
| `dataclasses` | `difficulty.py` | `DifficultyProfile` imutável |
| `collections.deque` | `world.py` | Fila do flood local (`_reachable_local`) |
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

## numpy — só áudio

`_tone` em `audio.py` monta um vetor de amostras (seno ou quadrada) e entrega ao mixer. Não entra na física nem no território.
