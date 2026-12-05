# Constantes e configuracoes do jogo.
import os

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Janela
SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720
FPS           = 60
WINDOW_TITLE  = "PAPERWORLDS"
GAME_VERSION  = "1.3.40"

# Mundo: area = 75% de 882x882 ( -25% area ). Escala linear = sqrt(0.75).
CELL_SIZE    = 6
_WORLD_BASE   = 882
_LINEAR_SCALE = (0.75) ** 0.5
WORLD_COLS   = int(round(_WORLD_BASE * _LINEAR_SCALE))  # 764
WORLD_ROWS   = int(round(_WORLD_BASE * _LINEAR_SCALE))  # 764
WORLD_WIDTH  = WORLD_COLS * CELL_SIZE
WORLD_HEIGHT = WORLD_ROWS * CELL_SIZE

# Power-ups / spawners
PU_MAX_ITEMS      = 14
PU_SPAWN_INTERVAL = 2.6
PU_SPAWN_BATCH    = 2
PU_MIN_SEPARATION = 88.0
PU_SPAWN_MARGIN   = 72.0
PU_SPAWN_ATTEMPTS = 16

# Jogador
PLAYER_SPEED      = 155.0
PLAYER_RADIUS     = 9
TRAIL_WIDTH       = 5
TRAIL_SAMPLE_DIST = 3.5
MIN_CLAIM_POINTS  = 10
CLOSE_THRESHOLD   = 22.0

# Ressurreicao: raio minimo de celulas livres (sem tinta) para renascer.
# O disco inteiro precisa estar jogavel e sem dono.
RESPAWN_CLEAR_RADIUS_CELLS = 4
RESPAWN_SEED_RADIUS_CELLS  = 4

# Vidas (player e bots)
STARTING_LIVES = 4

# Bots
BOT_SPEED_BASE  = 125.0
NUM_BOTS        = 8
AI_THINK_MIN    = 0.18
AI_THINK_MAX    = 0.45
AI_HUNT_RANGE   = 160.0
AI_DANGER_RANGE = 90.0

BOT_NAMES = [
    "Nova", "Blitz", "Shadow", "Pulse", "Vortex",
    "Echo", "Forge", "Drift",  "Pixel", "Quark",
    "Apex", "Rune",  "Flux",   "Spark", "Orbit", "Cipher",
]

# Colisao
KILL_RADIUS          = PLAYER_RADIUS + 2
SELF_IMMUNITY_POINTS = 22
MIN_SELF_TRAIL       = 24

# Camera
CAMERA_LERP = 0.15

# Cores
BG_COLOR   = (28,  32,  38)
GRID_COLOR = (38,  42,  50)
WHITE      = (255, 255, 255)
BLACK      = (0,   0,   0)
YELLOW     = (255, 220, 50)
RED        = (255, 70,  70)
GREEN      = (80,  220, 120)

# Direcoes
DIR_UP    = (0, -1)
DIR_DOWN  = (0,  1)
DIR_LEFT  = (-1, 0)
DIR_RIGHT = (1,  0)
DIRECTIONS = [DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT]

# Skins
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
    {"id": 10, "name": "Papai Noel",    "primary": (220, 45,  55),  "secondary": (150, 20,  30),  "accent": (250, 245, 240)},
    {"id": 11, "name": "Elfo",          "primary": (75,  195, 75),  "secondary": (35,  130, 45),  "accent": (230, 55,  65)},
    {"id": 12, "name": "Rena",          "primary": (185, 115, 65),  "secondary": (125, 70,  35),  "accent": (235, 50,  55)},
    {"id": 13, "name": "Boneco Neve",   "primary": (235, 245, 255), "secondary": (155, 195, 235), "accent": (255, 145, 50)},
]

# Persistencia (sempre relativo a raiz do projeto, independente do CWD)
SAVE_FILE = os.path.join(_PROJECT_ROOT, "territorio_save.json")
