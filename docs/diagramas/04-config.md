# src/config

## game_config.py

Constantes: janela 1280×720, `GAME_VERSION` 1.4.5, mundo 764×764, célula 6, player 155, 4 vidas, vitória 99,5%, respawn raio 4, skins, cores, `SAVE_FILE`. Bots: solo 8 (`NUM_BOTS`); na LAN, conforme o formato. Multiplayer: `MATCH_FORMATS` 1v1 = 2, 2v2 = 4, 4v4 = 8 slots (FFA, sem times), `MAX_LAN_PLAYERS` 8. Seleção de cores no lobby LAN: 10 cores (`SKINS`), exclusividade validada pelo host. Power-ups: `PU_MAX_ITEMS` 26. Temas: 4 opções (`padrao`, `atual`, `arte_gif`, `natalino`); `bg.menu_gif` é o GIF animado do mapa do Brasil (49 frames, único background animado).

## difficulty.py

**Classe** `DifficultyProfile`  
**Funções** `get_profile`, `promote_tier`, `evolve_for_level`  
Dificuldade fixa no máximo (`dificil`), evoluindo por nível via `evolve_for_level`.

## sprite_config.py

`SPRITE_CONFIG` fallback para `SpriteManager`.
