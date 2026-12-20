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


def draw_anchor(surface: pygame.Surface, cx: int, cy: int, r: int,
                color: tuple = (40, 32, 8)) -> None:
    """Âncora do Retorno desenhada com primitivas (sem sprite no pack)."""
    lw = max(2, r // 5)
    top = cy - int(r * 0.62)
    bot = cy + int(r * 0.62)
    pygame.draw.circle(surface, color, (cx, top), max(2, r // 4), lw)
    pygame.draw.line(surface, color, (cx, top), (cx, bot), lw)
    bar_y = cy - int(r * 0.28)
    pygame.draw.line(surface, color,
                     (cx - int(r * 0.45), bar_y), (cx + int(r * 0.45), bar_y), lw)
    # garras da âncora: arco aberto pra cima com pontas
    arc = pygame.Rect(cx - int(r * 0.72), cy - int(r * 0.1),
                      int(r * 1.44), int(r * 0.95))
    pygame.draw.arc(surface, color, arc, math.pi * 1.08, math.pi * 1.92, lw)
    for sgn in (-1, 1):
        tip_x = cx + sgn * int(r * 0.72)
        tip_y = cy + int(r * 0.28)
        pygame.draw.polygon(surface, color, [
            (tip_x, tip_y - int(r * 0.34)),
            (tip_x - sgn * int(r * 0.3), tip_y + int(r * 0.08)),
            (tip_x + sgn * int(r * 0.12), tip_y + int(r * 0.1)),
        ])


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
            if self.kind == PU_RETURN:
                draw_anchor(surface, sx, sy_b, r)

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
        def _mag_pull(x: float, y: float) -> None:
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
        mag_range = 240.0
        mag_speed = 190.0 * dt
        # Morto não atrai: sem o player_alive, o cadáver puxava item,
        # coletava e estourava bomba — território de graça até a vitória
        # por pintura com o jogador morto.
        if self.magnet_active and player_alive:
            _mag_pull(player_x, player_y)
        if bots:
            for bot in bots:
                if bot.alive and getattr(bot, "magnet_active", False):
                    _mag_pull(bot.x, bot.y)
        if collectors:
            for c in collectors:
                if c.alive and getattr(c, "magnet_active", False):
                    _mag_pull(c.x, c.y)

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

        if kind == PU_BOMB and claim_bomb_callback:
            bomb_r = 90.0 * self.size_multiplier
            claim_bomb_callback(px, py, bomb_r)
            self.bomb_anims.append({
                "cx": px, "cy": py,
                "radius": bomb_r,
                "color": POWERUP_DEFS[PU_BOMB]["color"],
                "t": 0.0,
            })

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
        elif kind == PU_SIZE_UP and d["duration"] > 0:
            ent.size_multiplier = 2.0
        elif kind == PU_SHIELD and d["duration"] > 0:
            ent.shield_active = True
        elif kind == PU_MAGNET and d["duration"] > 0:
            ent.magnet_active = True

        if kind == PU_BOMB and bomb_callback:
            # Combo Expansão+Bomba vale pra bot e remoto também, não só
            # pro jogador local (antes o raio aqui era fixo em 90).
            bomb_r = 90.0 * getattr(ent, "size_multiplier", 1.0)
            bomb_callback(ent, ent.x, ent.y, bomb_r)
            self.bomb_anims.append({
                "cx": ent.x, "cy": ent.y,
                "radius": bomb_r,
                "color": POWERUP_DEFS[PU_BOMB]["color"],
                "t": 0.0,
            })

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
                elif k == PU_SIZE_UP:
                    bot.size_multiplier = 1.0
                elif k == PU_SHIELD:
                    bot.shield_active = False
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
        # Explosão da bomba (reaproveitando a scratch surface 200x200)
        if self.bomb_anims:
            if self._bomb_surf is None:
                self._bomb_surf = pygame.Surface((200, 200), pygame.SRCALPHA)
            for b in self.bomb_anims:
                cx    = int(b["cx"] - ox)
                cy    = int(b["cy"] - oy)
                r     = int(b["radius"] * b["t"])
                if r <= 0 or cx < -r or cx > SCREEN_WIDTH + r or cy < -r or cy > SCREEN_HEIGHT + r:
                    continue
                alpha = int(255 * (1.0 - b["t"]))
                bs = self._bomb_surf
                bs.fill((0, 0, 0, 0))
                pygame.draw.circle(bs, (*b["color"], alpha // 4), (100, 100), min(98, r))
                pygame.draw.circle(bs, (*b["color"], alpha),      (100, 100), min(98, r), 4)
                surface.blit(bs, (cx - 100, cy - 100))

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
                 stored_return: bool = False) -> None:
        slots = [(k, e) for k, e in self.active.items()]
        if stored_return or self.stored_return:
            slots.insert(0, (PU_RETURN, None))
        if self.edge_boost_on:
            slots.append(("EDGE", None))
        if not slots:
            return

        bar_w = 96
        bar_h = 7
        gap   = 104
        x0    = 186
        y_base = screen_h - 32

        if self._hud_panel_bg is None:
            self._hud_panel_bg = pygame.Surface((bar_w + 6, 48), pygame.SRCALPHA)
            self._hud_panel_bg.fill((15, 15, 25, 195))

        for i, (kind, eff) in enumerate(slots):
            x = x0 + i * gap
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

            surface.blit(self._hud_panel_bg, (x - 3, y_base - 24))

            lbl_x = x
            if kind == PU_RETURN:
                draw_anchor(surface, x + 7, y_base - 12, 8, color=color)
                lbl_x = x + 17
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
