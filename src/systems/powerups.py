# Pra que serve este arquivo:
# cuidar da criação, do spawn, da coleta, dos efeitos e do desenho dos power-ups.
# São os 7 itens coletáveis (o Retorno é guardado e ativado na mão)
# mais o buff passivo de velocidade nas bordas.
# Movimento de entidade, colisão e câmera não moram aqui.

from __future__ import annotations
from collections import deque
import pygame
import random
import math
from typing import Deque, List, Dict, Optional, Callable

from src.config.game_config import SCREEN_WIDTH, SCREEN_HEIGHT
from src.systems.sprite_manager import sprite_manager

# IDs de cada tipo
PU_SIZE_UP = "SIZE_UP"
PU_SPEED   = "SPEED"
PU_BOMB    = "BOMB"
PU_SHIELD  = "SHIELD"
PU_EAGLE   = "EAGLE"
PU_MAGNET  = "MAGNET"
PU_RETURN  = "RETURN"

POWERUP_DEFS: Dict[str, dict] = {
    PU_SIZE_UP: {"duration": 4.0,  "color": (255, 165,  0), "label": "EXPANSÃO", "sprite": "powerup.size_up"},
    PU_SPEED:   {"duration": 3.0,  "color": (0,   220, 255), "label": "TURBO",    "sprite": "powerup.speed"},
    PU_BOMB:    {"duration": 0.0,  "color": (255,  60,  60), "label": "BOMBA",    "sprite": "powerup.bomb"},
    PU_SHIELD:  {"duration": 3.0,  "color": (100, 255, 100), "label": "ESCUDO",   "sprite": "powerup.shield"},
    PU_EAGLE:   {"duration": 5.0,  "color": (200, 150, 255), "label": "VISÃO",    "sprite": "powerup.eagle"},
    PU_MAGNET:  {"duration": 5.0,  "color": (255, 110, 220), "label": "ÍMÃ",      "sprite": "powerup.magnet"},
    # Retorno: não ativa na coleta — fica guardado (1 por vez) e o dono
    # aperta Espaço fora do território pra voltar à borda fechando o
    # rastro como conquista. duration 0 = sem efeito temporário.
    PU_RETURN:  {"duration": 0.0,  "color": (255, 200,  40), "label": "RETORNO",  "sprite": "powerup.return"},
}

# Peso de spawn de cada tipo: os comuns pesam 10, o Retorno pesa 2
# (~3,2% de cada sorteio) e no máximo 1 fica no chão por vez — item
# raro de verdade, não mais um buff qualquer.
SPAWN_WEIGHTS: Dict[str, int] = {k: 10 for k in POWERUP_DEFS}
SPAWN_WEIGHTS[PU_RETURN] = 2

# De preferência as constantes vêm do game_config; se faltarem, usa o fallback local.
try:
    from src.config.game_config import (
        PU_MAX_ITEMS, PU_SPAWN_INTERVAL, PU_SPAWN_BATCH,
        PU_MIN_SEPARATION, PU_SPAWN_MARGIN, PU_SPAWN_ATTEMPTS,
    )
    SPAWN_INTERVAL = PU_SPAWN_INTERVAL
    MAX_ITEMS = PU_MAX_ITEMS
    SPAWN_BATCH = PU_SPAWN_BATCH
    MIN_SEPARATION = PU_MIN_SEPARATION
    SPAWN_MARGIN = PU_SPAWN_MARGIN
    SPAWN_ATTEMPTS = PU_SPAWN_ATTEMPTS
except Exception:
    SPAWN_INTERVAL = 2.6
    MAX_ITEMS = 14
    SPAWN_BATCH = 2
    MIN_SEPARATION = 88.0
    SPAWN_MARGIN = 72.0
    SPAWN_ATTEMPTS = 16

ITEM_RADIUS = 14

# Números base das mecânicas que os combos mexem
BOMB_RADIUS = 90.0        # raio da Bomba de Tinta (dobra com Expansão)
MAGNET_RANGE = 240.0      # alcance do Ímã (dobra no Campo Gravitacional)
MAGNET_PULL_SPEED = 190.0  # px/s que o item anda puxado pelo Ímã
VORTEX_PULL_SPEED = 430.0  # Turbo + Ímã: varre o caminho bem mais rápido
IMPLOSION_RANGE = 340.0   # Bomba + Ímã puxa coletáveis desse raio
EDGE_COMBO_KIND = "EDGE"  # "item" virtual do Deslize Turbo (a barreira)

# Combos entre itens: quando as duas propriedades estão ativas juntas,
# o combo liga com assinatura visual própria (banner + anel/partículas
# nas cores dos dois + slots do HUD pulsando juntos). Os de evento
# (Bomba Colossal, Implosão, Âncora Blindada) disparam no instante do
# uso; os sustentados valem enquanto os dois efeitos durarem.
COMBO_DEFS: Dict[str, dict] = {
    "bomba_colossal":      {"name": "Bomba Colossal",      "kinds": (PU_SIZE_UP, PU_BOMB)},
    "deslize_turbo":       {"name": "Deslize Turbo",       "kinds": (PU_SPEED, EDGE_COMBO_KIND)},
    "campo_gravitacional": {"name": "Campo Gravitacional", "kinds": (PU_MAGNET, PU_SIZE_UP)},
    "vortice":             {"name": "Vórtice",             "kinds": (PU_SPEED, PU_MAGNET)},
    "ancora_blindada":     {"name": "Âncora Blindada",     "kinds": (PU_SHIELD, PU_RETURN)},
    "implosao":            {"name": "Implosão",            "kinds": (PU_BOMB, PU_MAGNET)},
    "visao_aguia":         {"name": "Visão de Águia",      "kinds": (PU_EAGLE, PU_SPEED)},
    "ariete":              {"name": "Aríete",              "kinds": (PU_SHIELD, PU_SPEED)},
}
# Combos que ficam ligados enquanto os dois efeitos duram (banner uma
# vez por ativação); os outros são de evento, no instante do uso.
SUSTAINED_COMBOS = frozenset({
    "deslize_turbo", "campo_gravitacional", "vortice",
    "visao_aguia", "ariete",
})


def combo_colors(combo_id: str) -> tuple:
    """As duas cores da assinatura visual do combo."""
    colors = []
    for kind in COMBO_DEFS[combo_id]["kinds"]:
        if kind == EDGE_COMBO_KIND:
            colors.append((255, 220, 0))  # amarelo do slot BORDA
        else:
            colors.append(POWERUP_DEFS[kind]["color"])
    return tuple(colors)

# Largura do slot do Retorno no HUD de efeitos: ícone + "RETORNO" +
# "ESPAÇO" na mesma linha precisam de mais que os 96 px dos efeitos
# temporários (antes os dois textos se sobrepunham).
RETURN_HUD_SLOT_W = 188


def draw_anchor(surface: pygame.Surface, cx: int, cy: int, r: int,
                color: tuple = (255, 200, 40)) -> None:
    """Âncora do Retorno desenhada com primitivas (sem sprite no pack).

    Traço grosso com juntas redondas e garras bem abertas: legível do
    tamanho do ícone do HUD (r=8) até o item no mundo e o pop-up.
    """
    lw = max(2, round(r * 0.24))
    top = cy - int(r * 0.66)
    bot = cy + int(r * 0.58)
    # argola do topo (anel com furo de verdade)
    pygame.draw.circle(surface, color, (cx, top), max(3, round(r * 0.3)), lw)
    # haste vertical com ponta arredondada embaixo
    pygame.draw.line(surface, color, (cx, top), (cx, bot), lw)
    pygame.draw.circle(surface, color, (cx, bot), max(2, lw // 2))
    # travessão com pontas redondas
    bar_y = cy - int(r * 0.3)
    bar_x = int(r * 0.52)
    pygame.draw.line(surface, color, (cx - bar_x, bar_y), (cx + bar_x, bar_y), lw)
    for sgn in (-1, 1):
        pygame.draw.circle(surface, color, (cx + sgn * bar_x, bar_y),
                           max(2, lw // 2))
    # garras: arco aberto pra cima com pontas triangulares
    arc = pygame.Rect(cx - int(r * 0.78), cy - int(r * 0.12),
                      int(r * 1.56), int(r * 1.0))
    pygame.draw.arc(surface, color, arc, math.pi * 1.06, math.pi * 1.94, lw)
    for sgn in (-1, 1):
        tip_x = cx + sgn * int(r * 0.78)
        tip_y = cy + int(r * 0.3)
        pygame.draw.polygon(surface, color, [
            (tip_x, tip_y - int(r * 0.42)),
            (tip_x - sgn * int(r * 0.36), tip_y + int(r * 0.1)),
            (tip_x + sgn * int(r * 0.14), tip_y + int(r * 0.12)),
        ])


# Disco com gradiente+brilho da placa do Retorno, em cache por raio
# (o minimapa e o slot do HUD desenham o ícone a cada frame).
_return_disc_cache: Dict[int, pygame.Surface] = {}


def _return_disc(r: int) -> pygame.Surface:
    disc = _return_disc_cache.get(r)
    if disc is not None:
        return disc
    disc = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
    c = r + 1
    top_c = (38, 74, 138)
    bot_c = (10, 22, 52)
    for yy in range(r * 2 + 2):
        t = yy / max(1, r * 2 + 1)
        col = tuple(int(top_c[i] + (bot_c[i] - top_c[i]) * t)
                    for i in range(3))
        half = math.sqrt(max(0.0, r * r - (yy - c) ** 2))
        if half >= 1:
            pygame.draw.line(disc, col, (c - half, yy), (c + half, yy))
    # faixa de brilho no topo, recortada pelo disco
    gloss = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
    pygame.draw.ellipse(gloss, (255, 255, 255, 52),
                        (c - int(r * 0.72), c - int(r * 0.94),
                         int(r * 1.44), int(r * 0.78)))
    gloss.blit(disc, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    disc.blit(gloss, (0, 0))
    _return_disc_cache[r] = disc
    return disc


def draw_return_icon(surface: pygame.Surface, cx: int, cy: int, r: int,
                     color: tuple = (255, 200, 40)) -> None:
    """O desenho exato do item Retorno: placa azul-marinho com
    gradiente e brilho, moldura dourada em camadas e âncora dourada
    com sombrinha. É a MESMA função que desenha o item no mundo —
    HUD, COLETADOS, pop-up, minimapa e Como Jogar só mudam escala e
    posição, sem versão simplificada do ícone."""
    disc = _return_disc(r)
    surface.blit(disc, (cx - r - 1, cy - r - 1))
    # moldura dourada em camadas: anel grosso + filete interno
    pygame.draw.circle(surface, (120, 84, 10), (cx, cy), r + 2,
                       max(1, round(r * 0.2)))
    pygame.draw.circle(surface, color, (cx, cy), r + 1,
                       max(1, round(r * 0.13)))
    pygame.draw.circle(surface, (255, 226, 130), (cx, cy),
                       max(2, r - 3), 1)
    # âncora dourada com sombrinha
    draw_anchor(surface, cx + max(1, round(r * 0.07)),
                cy + max(1, round(r * 0.13)), int(r * 0.92),
                color=(6, 12, 30))
    draw_anchor(surface, cx, cy + max(1, round(r * 0.07)),
                int(r * 0.92), color=color)


# O item que dá pra coletar
class PowerUpItem:
    _halo_cache: Dict[tuple, pygame.Surface] = {}

    def __init__(self, kind: str, x: float, y: float):
        self.kind   = kind
        self.x      = x
        self.y      = y
        self.radius = ITEM_RADIUS
        self.alive  = True
        self._pulse = 0.0
        d           = POWERUP_DEFS[kind]
        self.color  = d["color"]
        self.label  = d["label"]
        self._sprite_key = d["sprite"]

    @classmethod
    def _get_halo(cls, color: tuple, r: int) -> pygame.Surface:
        key = (color, r)
        surf = cls._halo_cache.get(key)
        if surf is None:
            size = r * 2 + 16
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            c = size // 2
            pygame.draw.circle(surf, (*color, 55), (c, c), r + 6)
            pygame.draw.circle(surf, (14, 16, 26, 175), (c, c), r + 2)
            cls._halo_cache[key] = surf
        return surf

    def update(self, dt: float) -> None:
        self._pulse += dt * 3.5

    def _draw_return_item(self, surface: pygame.Surface,
                          sx: int, sy: int, r: int) -> None:
        """Retorno no mundo: placa azul-marinho com moldura dourada e
        âncora dourada — mesma família visual do pop-up e do botão de
        Créditos, reconhecível como o item raro entre os orbes comuns."""
        # sombra no chão (separa do fundo e vende a flutuação)
        shadow = pygame.Surface((r * 2 + 8, 10), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
        surface.blit(shadow, (sx - r - 4, sy + r - 2))
        # placa+moldura+âncora: o mesmo desenho de todos os ícones
        draw_return_icon(surface, sx, sy, r, color=self.color)
        # faíscas orbitando devagar: sinal de item raro
        for i in range(3):
            ang = self._pulse * 0.55 + i * math.tau / 3.0
            px = sx + int(math.cos(ang) * (r + 7))
            py = sy + int(math.sin(ang) * (r + 7) * 0.82)
            s = 3 if i else 4
            pygame.draw.line(surface, (255, 236, 170),
                             (px - s, py), (px + s, py), 2)
            pygame.draw.line(surface, (255, 236, 170),
                             (px, py - s), (px, py + s), 2)

    def draw(self, surface: pygame.Surface,
             ox: float, oy: float) -> None:
        sx = int(self.x - ox)
        sy = int(self.y - oy)
        if sx < -40 or sx > SCREEN_WIDTH + 40 or sy < -40 or sy > SCREEN_HEIGHT + 40:
            return
        t  = math.sin(self._pulse) * 0.14 + 1.0
        bob = int(math.sin(self._pulse * 1.1) * 2.5)
        r  = max(10, int(self.radius * t))
        sy_b = sy + bob

        if self.kind == PU_RETURN:
            # flutua um pouco mais e pulsa o halo: item raro se anuncia
            r = max(13, int(self.radius * 1.12 * t))
            sy_b = sy + int(math.sin(self._pulse * 1.1) * 3.5)
            halo = self._get_halo(self.color, r + 3)
            hw, hh = halo.get_size()
            surface.blit(halo, (sx - hw // 2, sy_b - hh // 2))
            self._draw_return_item(surface, sx, sy_b, r)
            return

        # Se tiver sprite SVG de verdade, usa ele; senão desenha na mão (procedural)
        if sprite_manager.is_real(self._sprite_key):
            halo = self._get_halo(self.color, r)
            hw, hh = halo.get_size()
            surface.blit(halo, (sx - hw // 2, sy_b - hh // 2))
            diam = r * 2
            scaled = sprite_manager.get_scaled(self._sprite_key, diam, diam)
            surface.blit(scaled, (sx - r, sy_b - r))
        else:
            halo = self._get_halo(self.color, r)
            hw, hh = halo.get_size()
            surface.blit(halo, (sx - hw // 2, sy_b - hh // 2))
            pygame.draw.circle(surface, (25, 25, 38), (sx, sy_b), r + 2)
            pygame.draw.circle(surface, self.color,   (sx, sy_b), r)
            hi = tuple(min(255, c + 90) for c in self.color)
            pygame.draw.circle(surface, hi, (sx - r // 3, sy_b - r // 3), max(2, r // 3))

    def emit_particles(self) -> List[dict]:
        pts = []
        for _ in range(14):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(55, 160)
            pts.append({
                "x": self.x, "y": self.y,
                "vx": math.cos(angle) * speed,
                "vy": math.sin(angle) * speed,
                "life": random.uniform(0.4, 0.75),
                "max_life": 0.75,
                "color": self.color,
                "size": random.randint(3, 7),
                "gravity": 20.0,
            })
        return pts


# Efeito que está valendo
class ActiveEffect:
    def __init__(self, kind: str, duration: float):
        self.kind     = kind
        self.duration = duration
        self.elapsed  = 0.0

    def reset(self) -> None:
        self.elapsed = 0.0

    def update(self, dt: float) -> bool:
        """True enquanto o efeito ainda estiver valendo."""
        if self.duration <= 0:
            return False
        self.elapsed += dt
        return self.elapsed < self.duration

    @property
    def fraction_left(self) -> float:
        if self.duration <= 0:
            return 0.0
        return max(0.0, 1.0 - self.elapsed / self.duration)

    @property
    def seconds_left(self) -> float:
        if self.duration <= 0:
            return 0.0
        return max(0.0, self.duration - self.elapsed)


# Particulazinha auxiliar, só uso interno
class _PUParticle:
    __slots__ = ("x","y","vx","vy","life","max_life","color","size","gravity")

    def __init__(self, d: dict):
        self.x        = d["x"];      self.y        = d["y"]
        self.vx       = d["vx"];     self.vy       = d["vy"]
        self.life     = d["life"];   self.max_life = d["max_life"]
        self.color    = d["color"];  self.size     = d["size"]
        self.gravity  = d.get("gravity", 0.0)

    def update(self, dt: float) -> bool:
        self.x  += self.vx * dt
        self.y  += self.vy * dt
        self.vy += self.gravity * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surface: pygame.Surface,
             ox: float, oy: float) -> None:
        sx = int(self.x - ox)
        sy = int(self.y - oy)
        if sx < -12 or sx > SCREEN_WIDTH + 12 or sy < -12 or sy > SCREEN_HEIGHT + 12:
            return
        t  = max(0.0, self.life / self.max_life)
        r  = max(1, int(self.size * (0.3 + 0.7 * t)))
        pygame.draw.circle(surface, self.color, (sx, sy), r)


# Quem gerencia tudo isso
class PowerUpManager:
    """
    Cuida da vida inteira dos power-ups:
    nasce (spawn) → alguém coleta → efeito vale → expira.
    """

    def __init__(self, world_width: float, world_height: float):
        self.ww = world_width
        self.wh = world_height
        self.items:      List[PowerUpItem]       = []
        self.active:     Dict[str, ActiveEffect] = {}
        self.particles:  Deque[_PUParticle]      = deque(maxlen=300)
        self.bomb_anims: List[dict]              = []
        self._spawn_timer    = 0.0
        self._edge_linger    = 0.0
        self.edge_boost_on   = False
        # Contagem separada só do que o PLAYER pegou nesta partida.
        self.collected_counts: Dict[str, int] = {k: 0 for k in POWERUP_DEFS}
        self.collect_version: int = 0  # pro HUD cachear, se quiser
        # Retorno guardado do jogador local quando quem chama não passa
        # a entidade (caminho legado/teste); no jogo vale o da entidade.
        self.stored_return: bool = False
        # Aviso de combo de evento (Bomba Colossal/Implosão): quem
        # monta a partida liga aqui pra banner/partículas/LAN.
        # Assinatura: fn(combo_id, entity_ou_None, x, y, raio).
        self.on_combo_event: Optional[Callable] = None
        self._world = None  # arena do último update (implosão respeita)
        self._hud_panel_bg: Optional[pygame.Surface] = None
        self._hud_label_cache: Dict[tuple, pygame.Surface] = {}
        self._hud_secs_cache: Dict[str, pygame.Surface] = {}
        self._bomb_surf: Optional[pygame.Surface] = None

    # Spawn dos itens
    def _try_spawn(self, world=None) -> bool:
        """Tenta largar 1 item em área jogável, longe dos outros. True se nasceu."""
        if len(self.items) >= MAX_ITEMS:
            return False
        margin = SPAWN_MARGIN
        kinds = list(POWERUP_DEFS.keys())
        weights = [SPAWN_WEIGHTS.get(k, 10) for k in kinds]
        for _ in range(SPAWN_ATTEMPTS):
            kind = random.choices(kinds, weights=weights, k=1)[0]
            if kind == PU_RETURN and any(it.kind == PU_RETURN for it in self.items):
                continue  # no máximo 1 Retorno no chão por vez
            x = random.uniform(margin, max(margin + 1.0, self.ww - margin))
            y = random.uniform(margin, max(margin + 1.0, self.wh - margin))
            if world is not None and hasattr(world, "is_playable_point"):
                if not world.is_playable_point(x, y):
                    continue
            # Não deixa item empilhar em cima do outro
            too_close = False
            for it in self.items:
                if math.hypot(it.x - x, it.y - y) < MIN_SEPARATION:
                    too_close = True
                    break
            if too_close:
                continue
            self.items.append(PowerUpItem(kind, x, y))
            return True
        return False

    def seed_initial_items(self, world=None, count: int | None = None) -> None:
        """Enche o mapa logo no começo da partida (mais spawners ativos)."""
        n = count if count is not None else min(MAX_ITEMS, max(6, MAX_ITEMS // 2 + 2))
        for _ in range(n):
            if not self._try_spawn(world):
                break

    # Update geral
    def update(self, dt: float,
               player_x: float, player_y: float,
               player_radius: float,
               player_on_edge: bool,
               claim_bomb_callback: Optional[Callable] = None,
               bots: Optional[list] = None,
               bot_bomb_callback: Optional[Callable] = None,
               world=None,
               on_player_collect: Optional[Callable[[str], None]] = None,
               collectors: Optional[list] = None,
               collector_bomb_callback: Optional[Callable] = None,
               player_alive: bool = True,
               player_entity=None) -> None:
        """
        bots                – entidades Bot da lista (pra IA também coletar)
        bot_bomb_callback   – função(ent, cx, cy, radius) chamada quando um bot pega bomba
        world               – World, pra só spawnar em área jogável
        collectors          – humanos remotos (LAN): ANTES só quem jogava local e
                              os bots coletavam — o remoto andava por cima do
                              item e não acontecia nada (o item ficava lá pra sempre).
        collector_bomb_callback – função(ent, cx, cy, radius) pra bomba de coletor
        """

        # Spawn periódico em lote (mais densidade, sem estourar o MAX_ITEMS)
        self._spawn_timer += dt
        if self._spawn_timer >= SPAWN_INTERVAL:
            self._spawn_timer = 0.0
            for _ in range(SPAWN_BATCH):
                if not self._try_spawn(world):
                    break

        # ÍMÃ puxando item pro jogador, pros bots e pros coletores remotos.
        # Antes o ímã arrastava sem olhar a arena — o item podia
        # parar fora do contorno do estado (void), inalcançável pra sempre.
        self._world = world

        def _mag_pull(x: float, y: float,
                      mag_range: float, mag_speed: float) -> None:
            for item in self.items:
                dx = x - item.x
                dy = y - item.y
                d2 = dx * dx + dy * dy
                if 1.0 < d2 < mag_range * mag_range:
                    d = math.sqrt(d2)
                    nx = item.x + (dx / d) * mag_speed
                    ny = item.y + (dy / d) * mag_speed
                    if world is not None and hasattr(world, "is_playable_point"):
                        if not world.is_playable_point(nx, ny):
                            continue
                    item.x, item.y = nx, ny

        def _mag_params(size_on: bool, turbo_on: bool):
            # Campo Gravitacional (Ímã+Expansão): alcance dobra.
            # Vórtice (Turbo+Ímã): puxa bem mais rápido, varrendo o
            # caminho em velocidade. Os dois juntos acumulam.
            mag_range = MAGNET_RANGE * (2.0 if size_on else 1.0)
            pull = VORTEX_PULL_SPEED if turbo_on else MAGNET_PULL_SPEED
            return mag_range, pull * dt

        # Morto não atrai: sem o player_alive, o cadáver puxava item,
        # coletava e estourava bomba — território de graça até a vitória
        # por pintura com o jogador morto.
        if self.magnet_active and player_alive:
            _mag_pull(player_x, player_y,
                      *_mag_params(self.has(PU_SIZE_UP),
                                   self.has(PU_SPEED)))
        for group in (bots, collectors):
            if not group:
                continue
            for ent in group:
                if ent.alive and getattr(ent, "magnet_active", False):
                    effs = getattr(ent, "bot_effects", None) or {}
                    _mag_pull(ent.x, ent.y,
                              *_mag_params(PU_SIZE_UP in effs,
                                           PU_SPEED in effs))

        # Coleta do jogador (só aqui conta — bot não entra no painel)
        collected_by_player = []
        pickup_r_pad = player_radius + 6
        for item in self.items:
            item.update(dt)
            dx = player_x - item.x
            dy = player_y - item.y
            r_sum = pickup_r_pad + item.radius
            if player_alive and dx * dx + dy * dy < r_sum * r_sum:
                # Já tem Retorno guardado: não empilha nem desperdiça —
                # o item fica no chão pra outro (ou pra depois).
                if item.kind == PU_RETURN and (
                        getattr(player_entity, "stored_return", False)
                        or (player_entity is None and self.stored_return)):
                    continue
                collected_by_player.append(item)

        # Combo Expansão+Bomba no mesmo tick independe da ordem dos itens
        # no chão: a Expansão aplica primeiro, a bomba já sai ampliada.
        collected_by_player.sort(key=lambda it: 0 if it.kind == PU_SIZE_UP else 1)
        for item in collected_by_player:
            if item not in self.items:
                continue
            self.items.remove(item)
            # Contador individual — soma uma vez por coleta
            self.collected_counts[item.kind] = self.collected_counts.get(item.kind, 0) + 1
            self.collect_version += 1
            for d in item.emit_particles():
                self.particles.append(_PUParticle(d))
            self._apply(item.kind, player_x, player_y, claim_bomb_callback,
                        entity=player_entity)
            if on_player_collect is not None:
                on_player_collect(item.kind)

        # Coleta dos bots (efeito aplicado por dentro, via bot_effects)
        if bots and self.items:
            for bot in bots:
                if not bot.alive:
                    continue
                for i, item in enumerate(self.items):
                    if item.kind == PU_RETURN and getattr(bot, "stored_return", False):
                        continue
                    dx = bot.x - item.x
                    dy = bot.y - item.y
                    r_sum = bot.radius + item.radius + 4
                    if dx * dx + dy * dy < r_sum * r_sum:
                        self.items.pop(i)
                        for d in item.emit_particles():
                            self.particles.append(_PUParticle(d))
                        self._apply_to_bot(item.kind, bot, bot_bomb_callback)
                        break   # um item por bot a cada tick

        # Coleta dos humanos remotos (LAN, lado do host): mesmo raio/regra
        # dos bots, efeito aplicado na própria entidade (bot_effects genérico).
        if collectors and self.items:
            for ent in collectors:
                if not ent.alive:
                    continue
                for i, item in enumerate(self.items):
                    if item.kind == PU_RETURN and getattr(ent, "stored_return", False):
                        continue
                    dx = ent.x - item.x
                    dy = ent.y - item.y
                    r_sum = ent.radius + item.radius + 4
                    if dx * dx + dy * dy < r_sum * r_sum:
                        self.items.pop(i)
                        for d in item.emit_particles():
                            self.particles.append(_PUParticle(d))
                        self._apply_to_entity(
                            item.kind, ent,
                            collector_bomb_callback or bot_bomb_callback)
                        break  # um item por coletor a cada tick

        # Efeitos que estão ativos
        expired = [k for k, e in self.active.items() if not e.update(dt)]
        for k in expired:
            del self.active[k]

        # Buff de borda: ×1.5 enquanto estiver na borda + 1.5s de linger
        if player_on_edge:
            self._edge_linger  = 1.5
            self.edge_boost_on = True
        else:
            if self._edge_linger > 0:
                self._edge_linger -= dt
                self.edge_boost_on = True
            else:
                self.edge_boost_on = False

        # Partículas da coleta (deque em O(n), sem realocar lista)
        for _ in range(len(self.particles)):
            p = self.particles.popleft()
            if p.update(dt):
                self.particles.append(p)

        # Animação da explosão da bomba
        if self.bomb_anims:
            for b in self.bomb_anims:
                b["t"] += dt * 2.5
            self.bomb_anims = [b for b in self.bomb_anims if b["t"] < 1.0]

    def _implode_items(self, cx: float, cy: float) -> int:
        """Implosão (Bomba+Ímã): puxa os coletáveis ao redor pro
        centro da explosão antes de ela estourar. Item puxado continua
        coletável normalmente depois; nada é arrastado pra fora da
        arena. Devolve quantos itens foram puxados."""
        pulled = 0
        for item in self.items:
            dx = cx - item.x
            dy = cy - item.y
            d = math.hypot(dx, dy)
            if d < 24.0 or d > IMPLOSION_RANGE:
                continue
            # Fecha 65% do caminho: junta tudo perto do centro sem
            # empilhar todos no mesmo pixel.
            nx = item.x + dx * 0.65
            ny = item.y + dy * 0.65
            if self._world is not None and hasattr(
                    self._world, "is_playable_point"):
                if not self._world.is_playable_point(nx, ny):
                    continue
            item.x, item.y = nx, ny
            pulled += 1
            # Partículas voando pro centro: a implosão se anuncia
            # antes da explosão.
            for _ in range(3):
                self.particles.append(_PUParticle({
                    "x": nx, "y": ny,
                    "vx": (dx / d) * 260.0, "vy": (dy / d) * 260.0,
                    "life": 0.32, "max_life": 0.32,
                    "color": POWERUP_DEFS[PU_MAGNET]["color"],
                    "size": 4, "gravity": 0.0,
                }))
        return pulled

    def _fire_bomb(self, entity, px: float, py: float,
                   size_mult: float, magnet_on: bool,
                   claim_callback: Callable) -> None:
        """Explosão da Bomba com os combos dela: Expansão ativa vira
        Bomba Colossal (raio dobrado + onda de choque em duas cores)
        e Ímã ativo vira Implosão (puxa os itens antes de explodir)."""
        bomb_r = BOMB_RADIUS * size_mult
        colossal = size_mult > 1.0
        if magnet_on:
            self._implode_items(px, py)
        claim_callback(px, py, bomb_r)
        anim = {
            "cx": px, "cy": py,
            "radius": bomb_r,
            "color": POWERUP_DEFS[PU_BOMB]["color"],
            "t": 0.0,
        }
        if colossal:
            anim["color2"] = POWERUP_DEFS[PU_SIZE_UP]["color"]
        if magnet_on:
            anim["implode_color"] = POWERUP_DEFS[PU_MAGNET]["color"]
        self.bomb_anims.append(anim)
        if self.on_combo_event is not None:
            if magnet_on:
                self.on_combo_event("implosao", entity, px, py, bomb_r)
            if colossal:
                self.on_combo_event("bomba_colossal", entity,
                                    px, py, bomb_r)

    def _apply(self, kind: str, px: float, py: float,
               claim_bomb_callback: Optional[Callable],
               entity=None) -> None:
        if kind == PU_RETURN:
            # Guardado, não ativado: quem aperta Espaço é o dono.
            if entity is not None:
                entity.stored_return = True
            else:
                self.stored_return = True
            return
        d = POWERUP_DEFS[kind]
        if d["duration"] > 0:
            if kind in self.active:
                self.active[kind].reset()   # zera o timer, não acumula tempo
            else:
                self.active[kind] = ActiveEffect(kind, d["duration"])
        if entity is not None:
            if kind == PU_SPEED:
                entity.turbo_active = True
            elif kind == PU_SHIELD:
                # Escudo (re)ativado: o Aríete ganha o corte grátis
                # de novo nesta ativação.
                entity.ram_used = False

        if kind == PU_BOMB and claim_bomb_callback:
            self._fire_bomb(entity, px, py, self.size_multiplier,
                            self.magnet_active, claim_bomb_callback)

    def _apply_to_entity(self, kind: str, ent,
                         bomb_callback: Optional[Callable] = None) -> None:
        """Aplica o efeito do power-up num bot ou humano remoto.
        EAGLE não ganha flag na entidade (é efeito de câmera do dono) — só
        anota a duração, pro snapshot sincronizar o fx."""
        if not getattr(ent, "alive", True):
            return  # morto não coleta nem estoura bomba
        if kind == PU_RETURN:
            ent.stored_return = True
            return
        if not hasattr(ent, "bot_effects") or ent.bot_effects is None:
            ent.bot_effects = {}

        d = POWERUP_DEFS[kind]
        if d["duration"] > 0:
            if kind in ent.bot_effects:
                ent.bot_effects[kind].reset()
            else:
                ent.bot_effects[kind] = ActiveEffect(kind, d["duration"])

        base_speed = getattr(ent, "base_speed", ent.speed)
        if kind == PU_SPEED and d["duration"] > 0:
            ent.speed = base_speed * 2.0
            ent.turbo_active = True
        elif kind == PU_SIZE_UP and d["duration"] > 0:
            ent.size_multiplier = 2.0
        elif kind == PU_SHIELD and d["duration"] > 0:
            ent.shield_active = True
            ent.ram_used = False  # corte grátis do Aríete renovado
        elif kind == PU_MAGNET and d["duration"] > 0:
            ent.magnet_active = True

        if kind == PU_BOMB and bomb_callback:
            # Combos da Bomba valem pra bot e remoto também, não só
            # pro jogador local.
            self._fire_bomb(
                ent, ent.x, ent.y,
                getattr(ent, "size_multiplier", 1.0),
                bool(getattr(ent, "magnet_active", False)),
                lambda cx, cy, r: bomb_callback(ent, cx, cy, r))

    def _apply_to_bot(self, kind: str, bot,
                      bot_bomb_callback: Optional[Callable] = None) -> None:
        """Compatibilidade: só repassa pro _apply_to_entity."""
        self._apply_to_entity(kind, bot, bot_bomb_callback)

    def update_bot_effects(self, dt: float, bots: list) -> None:
        """Atualiza os efeitos temporários dos bots e desfaz quando expiram."""
        for bot in bots:
            # Efeito expira mesmo morto: pular o morto congelava o timer e
            # o efeito voltava junto no respawn por qualquer caminho que
            # não passasse pelo kill().
            if not hasattr(bot, "bot_effects") or not bot.bot_effects:
                continue
            expired = []
            for kind, eff in bot.bot_effects.items():
                if not eff.update(dt):
                    expired.append(kind)
            for k in expired:
                del bot.bot_effects[k]
                if k == PU_SPEED:
                    bot.speed = getattr(bot, "base_speed", bot.speed)
                    bot.turbo_active = False
                elif k == PU_SIZE_UP:
                    bot.size_multiplier = 1.0
                elif k == PU_SHIELD:
                    bot.shield_active = False
                    bot.ram_used = False
                elif k == PU_MAGNET:
                    bot.magnet_active = False

    def clear_active(self) -> None:
        self.active.clear()
        self.stored_return = False
        self._edge_linger = 0.0
        self.edge_boost_on = False

    # Propriedades dos modificadores
    def has(self, kind: str) -> bool:
        return kind in self.active

    @property
    def speed_multiplier(self) -> float:
        m = 1.0
        if self.has(PU_SPEED):
            m *= 2.0
        if self.edge_boost_on:
            m *= 1.5
        return m

    @property
    def size_multiplier(self) -> float:
        return 2.0 if self.has(PU_SIZE_UP) else 1.0

    @property
    def shield_active(self) -> bool:
        return self.has(PU_SHIELD)

    @property
    def eagle_active(self) -> bool:
        return self.has(PU_EAGLE)

    @property
    def magnet_active(self) -> bool:
        return self.has(PU_MAGNET)

    # Desenho no mundo
    def draw_world(self, surface: pygame.Surface,
                   ox: float, oy: float) -> None:
        # Explosão da bomba. A scratch acompanha o raio: a Colossal
        # (180 px) era cortada nos 98 px da surface fixa antiga.
        if self.bomb_anims:
            for b in self.bomb_anims:
                cx    = int(b["cx"] - ox)
                cy    = int(b["cy"] - oy)
                full_r = int(b["radius"])
                r     = int(b["radius"] * b["t"])
                if r <= 0 or cx < -full_r or cx > SCREEN_WIDTH + full_r \
                        or cy < -full_r or cy > SCREEN_HEIGHT + full_r:
                    continue
                alpha = int(255 * (1.0 - b["t"]))
                size = full_r * 2 + 8
                if self._bomb_surf is None or \
                        self._bomb_surf.get_width() < size:
                    self._bomb_surf = pygame.Surface(
                        (size, size), pygame.SRCALPHA)
                bs = self._bomb_surf
                bs.fill((0, 0, 0, 0))
                c = bs.get_width() // 2
                pygame.draw.circle(bs, (*b["color"], alpha // 4), (c, c), r)
                pygame.draw.circle(bs, (*b["color"], alpha), (c, c), r, 4)
                if b.get("color2"):
                    # Onda de choque da Bomba Colossal: segundo anel
                    # na cor da Expansão, um pouco atrás do primeiro.
                    r2 = max(2, int(r * 0.82))
                    pygame.draw.circle(bs, (*b["color2"], alpha),
                                       (c, c), r2, 3)
                if b.get("implode_color"):
                    # Anel convergente da Implosão: nasce grande e
                    # fecha pro centro, na cor do Ímã.
                    ri = max(2, int(full_r * (1.0 - b["t"] * 0.85)))
                    pygame.draw.circle(bs, (*b["implode_color"], alpha),
                                       (c, c), ri, 3)
                surface.blit(bs, (cx - c, cy - c))

        # Partículas soltas
        for p in self.particles:
            p.draw(surface, ox, oy)

        # Itens no chão
        for item in self.items:
            item.draw(surface, ox, oy)

    # Painel do HUD com os efeitos ativos
    def draw_hud(self, surface: pygame.Surface,
                 font_sm: pygame.font.Font,
                 font_xs: pygame.font.Font,
                 screen_w: int, screen_h: int,
                 stored_return: bool = False,
                 combo_kinds: frozenset = frozenset(),
                 pulse_t: float = 0.0) -> None:
        slots = [(k, e) for k, e in self.active.items()]
        if stored_return or self.stored_return:
            slots.insert(0, (PU_RETURN, None))
        if self.edge_boost_on:
            slots.append(("EDGE", None))
        if not slots:
            return

        # Slot do Retorno é mais largo: ícone + "RETORNO" + "ESPAÇO"
        # na mesma linha não cabiam nos 96 px dos efeitos temporários
        # e os dois textos se sobrepunham (texto embaralhado no HUD).
        bar_h = 7
        x = 186
        y_base = screen_h - 32

        if self._hud_panel_bg is None:
            self._hud_panel_bg = {}
        panel_bgs = self._hud_panel_bg

        for kind, eff in slots:
            bar_w = RETURN_HUD_SLOT_W if kind == PU_RETURN else 96
            if kind == "EDGE":
                color = (255, 220, 0)
                label = "BORDA"
                frac  = 1.0
                secs  = ""
                icon_key = None
            elif kind == PU_RETURN:
                color = POWERUP_DEFS[PU_RETURN]["color"]
                label = "RETORNO"
                frac  = 1.0
                secs  = "ESPAÇO"
                icon_key = None
            else:
                d     = POWERUP_DEFS[kind]
                color = d["color"]
                label = d["label"]
                frac  = eff.fraction_left
                secs  = f"{eff.seconds_left:.1f}s"
                icon_key = d["sprite"]

            bg = panel_bgs.get(bar_w)
            if bg is None:
                bg = pygame.Surface((bar_w + 6, 48), pygame.SRCALPHA)
                bg.fill((15, 15, 25, 195))
                panel_bgs[bar_w] = bg
            surface.blit(bg, (x - 3, y_base - 24))
            if kind in combo_kinds:
                # Slot em combo: moldura pulsante na cor do item —
                # os dois slots do combo pulsam juntos (mesmo relógio).
                pulse = 0.5 + 0.5 * math.sin(pulse_t * 9.0)
                frame = tuple(int(c * (0.55 + 0.45 * pulse))
                              for c in color)
                pygame.draw.rect(
                    surface, frame,
                    (x - 3, y_base - 24, bar_w + 6, 48),
                    2, border_radius=4)

            lbl_x = x
            if kind == PU_RETURN:
                # ícone exato do item no mundo, só em escala menor
                draw_return_icon(surface, x + 8, y_base - 12, 9,
                                 color=color)
                lbl_x = x + 21
            elif icon_key and sprite_manager.is_real(icon_key):
                icon = sprite_manager.get_scaled(icon_key, 14, 14)
                surface.blit(icon, (x, y_base - 20))
                lbl_x = x + 17

            lkey = (label, color)
            lbl = self._hud_label_cache.get(lkey)
            if lbl is None:
                lbl = font_xs.render(label, True, color)
                self._hud_label_cache[lkey] = lbl
            surface.blit(lbl, (lbl_x, y_base - 20))

            pygame.draw.rect(surface, (55, 55, 70),
                             (x, y_base + 2, bar_w, bar_h), border_radius=3)
            if frac > 0:
                fw = max(2, int(bar_w * frac))
                pygame.draw.rect(surface, color,
                                 (x, y_base + 2, fw, bar_h), border_radius=3)
            if secs:
                ts = self._hud_secs_cache.get(secs)
                if ts is None:
                    ts = font_xs.render(secs, True, (210, 210, 210))
                    if len(self._hud_secs_cache) > 128:
                        self._hud_secs_cache.clear()
                    self._hud_secs_cache[secs] = ts
                secs_y = y_base - 20 if kind == PU_RETURN else y_base - 4
                surface.blit(ts, (x + bar_w - ts.get_width(), secs_y))
            x += bar_w + 8
