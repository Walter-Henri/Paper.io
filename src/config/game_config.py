# constantes e configurações do jogo, tudo concentrado aqui
import os

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# janela
SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720
FPS           = 60
WINDOW_TITLE  = "PAPERWORLD"
GAME_VERSION  = "1.6.2"
# Data da última atualização do jogo (DD/MM/AAAA), exibida nos
# Créditos da tela inicial. Atualizar a cada nova versão lançada.
LAST_UPDATE_DATE = "12/12/2026"

# mundo: área = 75% de 882x882 (-25% de área); escala linear = sqrt(0.75).
CELL_SIZE    = 6
_WORLD_BASE   = 882
_LINEAR_SCALE = (0.75) ** 0.5
WORLD_COLS   = int(round(_WORLD_BASE * _LINEAR_SCALE))  # sai 764
WORLD_ROWS   = int(round(_WORLD_BASE * _LINEAR_SCALE))  # idem aqui, 764
WORLD_WIDTH  = WORLD_COLS * CELL_SIZE
WORLD_HEIGHT = WORLD_ROWS * CELL_SIZE

# power-ups e quem faz eles nascerem (os spawners)
PU_MAX_ITEMS      = 26
PU_SPAWN_INTERVAL = 2.6
PU_SPAWN_BATCH    = 4
PU_MIN_SEPARATION = 88.0
PU_SPAWN_MARGIN   = 72.0
PU_SPAWN_ATTEMPTS = 16

# jogador — raio 11 (era 9): personagem um pouco maior pra skin ficar
# legível em partida; colisão, KILL_RADIUS e Expansão (x2) derivam daqui.
PLAYER_SPEED      = 155.0
PLAYER_RADIUS     = 11
TRAIL_WIDTH       = 6
TRAIL_SAMPLE_DIST = 3.5
MIN_CLAIM_POINTS  = 10
CLOSE_THRESHOLD   = 22.0

# respawn: raio mínimo de células livres (sem tinta) pra poder renascer.
# o disco inteiro tem que estar jogável e sem dono, senão não nasce ali.
RESPAWN_CLEAR_RADIUS_CELLS = 4
RESPAWN_SEED_RADIUS_CELLS  = 4

# vidas — vale pro player e pros bots
STARTING_LIVES = 4

# bots
BOT_SPEED_BASE  = 125.0
NUM_BOTS        = 8  # no solo são 8 bots; em LAN o nº sai do formato (ver logo abaixo).

# formatos do multiplayer — todos FFA (cada um por si, sem times).
# total = teto de participantes (humanos + bots). Pra adicionar formato
# novo é só pôr outra entrada aqui; spawns, colisões e vitória leem total_slots.
MATCH_FORMATS = {
    "1v1": {"label": "1 vs 1", "total": 2},
    "2v2": {"label": "2 vs 2", "total": 4},
    "4v4": {"label": "4 vs 4", "total": 8},
}
MATCH_FORMAT_KEYS = list(MATCH_FORMATS)
DEFAULT_MATCH_FORMAT = "1v1"
MAX_LAN_PLAYERS = 8
WIN_PERCENT = 99.5
AI_THINK_MIN    = 0.18
AI_THINK_MAX    = 0.45
AI_HUNT_RANGE   = 160.0
AI_DANGER_RANGE = 90.0

BOT_NAMES = [
    "Nova", "Blitz", "Shadow", "Pulse", "Vortex",
    "Echo", "Forge", "Drift",  "Pixel", "Quark",
    "Apex", "Rune",  "Flux",   "Spark", "Orbit", "Cipher",
]

# colisão
KILL_RADIUS          = PLAYER_RADIUS + 2
SELF_IMMUNITY_POINTS = 22
MIN_SELF_TRAIL       = 24

# câmera
CAMERA_LERP = 0.15

# cores
BG_COLOR   = (28,  32,  38)
GRID_COLOR = (38,  42,  50)
WHITE      = (255, 255, 255)
BLACK      = (0,   0,   0)
YELLOW     = (255, 220, 50)
RED        = (255, 70,  70)
GREEN      = (80,  220, 120)

# direções
DIR_UP    = (0, -1)
DIR_DOWN  = (0,  1)
DIR_LEFT  = (-1, 0)
DIR_RIGHT = (1,  0)
DIRECTIONS = [DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT]

# skins
SKINS = [
    {"id": 0, "name": "Azure",   "primary": (70,  170, 255), "secondary": (40,  100, 180), "accent": (200, 230, 255)},
    {"id": 1, "name": "Crimson", "primary": (255, 70,  70),  "secondary": (180, 30,  30),  "accent": (255, 200, 200)},
    {"id": 2, "name": "Emerald", "primary": (60,  220, 120), "secondary": (20,  140, 70),  "accent": (180, 255, 200)},
    {"id": 3, "name": "Amber",   "primary": (255, 180, 40),  "secondary": (200, 120, 20),  "accent": (255, 230, 150)},
    {"id": 4, "name": "Violet",  "primary": (180, 90,  255), "secondary": (110, 40,  180), "accent": (230, 200, 255)},
    {"id": 5, "name": "Rose",    "primary": (255, 100, 180), "secondary": (180, 40,  100), "accent": (255, 200, 230)},
    {"id": 6, "name": "Teal",    "primary": (50,  210, 210), "secondary": (20,  130, 140), "accent": (180, 255, 255)},
    {"id": 7, "name": "Gold",    "primary": (255, 215, 60),  "secondary": (180, 140, 20),  "accent": (255, 245, 180)},
    {"id": 8, "name": "Indigo",  "primary": (100, 120, 255), "secondary": (50,  60,  180), "accent": (200, 210, 255)},
    {"id": 9, "name": "Lime",    "primary": (160, 255, 50),  "secondary": (90,  160, 20),  "accent": (220, 255, 180)},
]

# save: caminho sempre a partir da raiz do projeto, não importa o CWD.
# territorio_save.json é o registro antigo (tema/volume/skin escolhida e
# fonte da migração); a memória persistente do progresso — recorde, nível
# e skin personalizada — vive em progresso/ (src/systems/progresso.py).
SAVE_FILE = os.path.join(_PROJECT_ROOT, "territorio_save.json")
PROGRESSO_DIR = os.path.join(_PROJECT_ROOT, "progresso")
