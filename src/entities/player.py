
from __future__ import annotations
import os
from typing import Tuple, Optional
import pygame

from src.config.game_config import (
    STARTING_LIVES, SCREEN_WIDTH, SCREEN_HEIGHT,
    PLAYER_SPEED, PLAYER_RADIUS, TRAIL_WIDTH, TRAIL_SAMPLE_DIST,
    DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT,
    MIN_CLAIM_POINTS, CLOSE_THRESHOLD,
)
from src.entities.trail         import Trail
from src.systems.sprite_manager import sprite_manager

_FONT_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts", "Kenney Future Narrow.ttf")
)


class Entity:
    _next_id = 1
    _label_font = None
    _shield_ring_cache: dict[int, pygame.Surface] = {}

    def __init__(self, x: float, y: float,
                 color:     Tuple[int, int, int],
                 speed:     float,
                 name:      str = "",
                 secondary: Optional[Tuple[int, int, int]] = None,
                 accent:    Optional[Tuple[int, int, int]] = None):
        self.id        = Entity._next_id
        Entity._next_id += 1
        self.x         = x
        self.y         = y
        self.color     = color
        self.secondary = secondary or tuple(max(0, c - 50) for c in color)
        self.accent    = accent    or (255, 255, 255)
        self.speed     = speed
        self.base_speed = speed  # guardado pra desfazer o TURBO (SPEED) depois
        self.name      = name or f"P{self.id}"
        self.alive     = True
        self.direction = DIR_RIGHT
        self.trail     = Trail(self.id, color)
        self.outside   = False
        self.score_percent        = 0.0
        # Porcentagem congelada no instante da eliminação definitiva/fim
        # da partida (0–100). Depois dela o território é transferido ou
        # limpo, então reler a grade daria 0.0% — é este valor que a
        # tela de game over, o ranking e o recorde exibem.
        self.final_score_percent: Optional[float] = None
        self.kills                = 0
        self.cells_claimed_total  = 0
        self.drawing   = False
        self.just_claimed = False
        self.death_timer  = 0.0
        self.slide_sign   = 0
        self.permanent_out = False
        self.lives = STARTING_LIVES
        self.kind: str = "human"  # "human" ou "bot" — mesma cara pro HUD, pra rede e pro resumo
        self.death_reason: Optional[str] = None  # trail_cut, captured, no_space ou disconnect
        self.last_killer_id: Optional[int] = None
        self.last_killer_name: str = ""
        self.deaths: int = 0
        self.size_multiplier: float = 1.0
        self.shield_active: bool = False
        self.magnet_active: bool = False
        # Combos: Turbo ativo (Deslize/Vórtice/Águia/Aríete), corte
        # grátis do Aríete já usado nesta ativação do Escudo e o
        # conjunto de combos sustentados ligados agora.
        self.turbo_active: bool = False
        self.ram_used: bool = False
        self.active_combos: set = set()
        # Retorno guardado (coletável raro): fica na manga até o dono
        # ativar fora do território; morrer perde o item, igual efeito.
        self.stored_return: bool = False
        self.return_requested: bool = False
        # Líder do ranque com vantagem clara: coroa sobre a cabeça e
        # recompensa pra quem eliminar (quem decide é a GameSession).
        self.is_leader: bool = False
        self._vis_radius: float = float(PLAYER_RADIUS)
        self._glow_cache: dict[int, pygame.Surface] = {}
        self._tag_surf: Optional[pygame.Surface] = None
        self._tag_name: str = ""
        self.last_net_seq: int = -1
        self.last_net_ts: float = 0.0

    def update_visual(self, dt: float) -> None:
        target = float(self.radius)
        if abs(self._vis_radius - target) > 0.1:
            self._vis_radius += (target - self._vis_radius) * min(1.0, dt * 12.0)
        else:
            self._vis_radius = target

    @staticmethod
    def _dir_angle(direction: Tuple[int, int]) -> int:
        # quem manda é o eixo maior: numa diagonal de bot/remoto (vetor
        # já normalizado) com |dy| > |dx|, ele ainda apontava pra leste/oeste
        # e o sprite ficava torto vs. o movimento e o rastro.
        dx, dy = direction
        if abs(dx) >= abs(dy):
            if dx > 0: return 0
            if dx < 0: return 180
        else:
            if dy < 0: return 90
            if dy > 0: return 270
        return 0

    # raio que vale pra colidir
    @property
    def radius(self) -> int:
        """Raio lógico usado nas colisões e pra sentir quem tá perto."""
        return max(1, int(PLAYER_RADIUS * self.size_multiplier))

    # pra onde tá indo
    def set_direction(self, dx: int, dy: int) -> None:
        # pode virar 180° mesmo, voltar pelo caminho que veio.
        if dx == 0 and dy == 0:
            return
        self.direction = (dx, dy)

    # andando por aí

    # rastro e fechamento da área
    def update_trail_and_claim(self, world) -> int:
        """Devolve quantas células a gente capturou neste frame."""
        self.just_claimed = False
        if not self.alive:
            return 0

        own = world.is_own_territory(self.x, self.y, self.id)

        if own:
            if self.outside and len(self.trail.points) >= MIN_CLAIM_POINTS:
                self.trail.add_point(self.x, self.y, min_dist=0)
                claimed = world.claim_polygon(self.trail.points, self.id)
                self.cells_claimed_total += claimed
                self.trail.clear()
                self.outside      = False
                self.drawing      = False
                self.just_claimed = claimed > 0
                return claimed
            else:
                self.trail.clear()
                self.outside = False
                self.drawing = False
        else:
            # fechando o loop chegando perto de onde o rastro começou
            if (self.outside
                    and len(self.trail.points) >= MIN_CLAIM_POINTS
                    and self.trail.is_near_start(self.x, self.y, CLOSE_THRESHOLD)):
                self.trail.add_point(self.x, self.y, min_dist=0)
                self.trail.points.append(self.trail.points[0])
                claimed = world.claim_polygon(self.trail.points, self.id)
                self.cells_claimed_total += claimed
                self.trail.clear()
                self.outside      = False
                self.drawing      = False
                self.just_claimed = claimed > 0
                return claimed

            self.outside = True
            self.drawing = True
            self.trail.add_point(self.x, self.y, TRAIL_SAMPLE_DIST)

        return 0

    @property
    def is_human(self) -> bool:
        return self.kind == "human"

    @property
    def is_bot(self) -> bool:
        return self.kind == "bot"

    def to_summary(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind,
                "alive": self.alive, "permanent_out": self.permanent_out,
                "score": round(self.final_score_percent
                               if self.final_score_percent is not None
                               else self.score_percent, 1),
                "kills": self.kills,
                "lives": self.lives, "deaths": self.deaths,
                "death_reason": self.death_reason, "killer": self.last_killer_name}

    # quando morre
    def kill(self, killer=None, reason: Optional[str] = None) -> None:
        if killer is not None:
            self.last_killer_id = getattr(killer, "id", None)
            self.last_killer_name = getattr(killer, "name", "") or ""
        if reason:
            self.death_reason = reason
        self.deaths += 1
        self.alive        = False
        self.stored_return = False
        self.return_requested = False
        self.is_leader = False
        self.trail.clear()
        self.trail.active = False
        self.outside      = False
        self.drawing      = False
        self.death_timer  = 0.8
        self.size_multiplier = 1.0
        self.shield_active   = False
        self.magnet_active   = False
        self.turbo_active    = False
        self.ram_used        = False
        self.active_combos   = set()
        # power-up não sobrevive à morte: antes, o humano remoto já morto
        # continuava com bot_effects e speed dobrada, e no cliente aparecia
        # escudo/tamanho/ímã que no host já tinham sumido.
        _effs = getattr(self, "bot_effects", None)
        if _effs is not None:
            _effs.clear()
        self.speed = self.base_speed
        self._vis_radius     = float(PLAYER_RADIUS)
        if self.lives > 0:
            self.lives -= 1
        if self.lives <= 0:
            self.permanent_out = True
            self.death_timer   = 0.0

    def _get_glow_surf(self, r: int, alpha: int = 55) -> pygame.Surface:
        surf = self._glow_cache.get(r)
        if surf is None:
            gr = r + 6
            surf = pygame.Surface((gr * 2 + 2, gr * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*self.color[:3], alpha), (gr + 1, gr + 1), gr)
            self._glow_cache[r] = surf
        return surf

    @classmethod
    def _get_shield_ring(cls, r: int) -> pygame.Surface:
        ring = cls._shield_ring_cache.get(r)
        if ring is None:
            sr = r + 8
            ring = pygame.Surface((sr * 2 + 4, sr * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(ring, (100, 255, 130, 175), (sr + 2, sr + 2), sr, 2)
            cls._shield_ring_cache[r] = ring
        return ring

    # desenhando na tela
    def draw(self, surface: pygame.Surface,
             camera_offset: Tuple[float, float]) -> None:
        ox, oy = camera_offset

        # rastro só de quem tá vivo; de eliminado, nada de mostrar
        if self.alive and len(self.trail.points) >= 2:
            t = self.trail
            pad = TRAIL_WIDTH + 32  # conta também o pedacinho até a cabeça
            if (t.max_x >= ox - pad and t.min_x <= ox + SCREEN_WIDTH + pad
                    and t.max_y >= oy - pad and t.min_y <= oy + SCREEN_HEIGHT + pad):
                # leva o rastro até o meio da cabeça: o último ponto amostrado
                # (local) ou que veio no snapshot (remoto/predição) fica pra trás
                # dela — sem esse trecho, o rastro parecia
                # solto/torto em relação a ela.
                pts = [(int(p[0] - ox), int(p[1] - oy)) for p in t.points]
                pts.append((int(self.x - ox), int(self.y - oy)))
                pygame.draw.lines(surface, self.secondary, False, pts, TRAIL_WIDTH + 4)
                pygame.draw.lines(surface, self.color,     False, pts, TRAIL_WIDTH)
                core = tuple(min(255, c + 50) for c in self.color)
                pygame.draw.lines(surface, core, False, pts, max(1, TRAIL_WIDTH - 2))

        if not self.alive:
            return

        sx = int(self.x - ox)
        sy = int(self.y - oy)
        r  = max(1, int(round(self._vis_radius)))
        if sx < -r - 40 or sx > SCREEN_WIDTH + r + 40 or sy < -r - 40 or sy > SCREEN_HEIGHT + r + 40:
            return

        if self.size_multiplier > 1.0:
            pygame.draw.circle(surface, (255, 175, 40), (sx, sy), r + 6, 2)
        if self.magnet_active:
            pygame.draw.circle(surface, (255, 110, 220), (sx, sy), r + 9, 1)

        # tenta o sprite SVG de verdade, tingido com a cor da skin e girado; se não rolar, desenha na mão
        if getattr(self, "skin_name", "") == "Personalizada" and sprite_manager.is_real("skin.custom"):
            # mesmo diâmetro do sprite padrão (r*2+6): antes era r*2 e a
            # skin desenhada aparecia menor que todas as outras.
            diam = max(4, int(r * 2 + 6))
            scaled = sprite_manager.get_scaled("skin.custom", diam, diam)
            circ = pygame.Surface((diam, diam), pygame.SRCALPHA)
            pygame.draw.circle(circ, (255, 255, 255, 255), (diam // 2, diam // 2), diam // 2)
            masked = scaled.copy()
            masked.blit(circ, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            surface.blit(masked, (sx - diam // 2, sy - diam // 2))
            self._draw_crown(surface, sx, sy, r)
            self.draw_name_tag(surface, sx, sy, r,
                               extra_lift=14 if self.is_leader else 0)
            return
        if sprite_manager.is_real("player.default"):
            diam   = r * 2 + 6
            ang    = self._dir_angle(self.direction)
            scaled = sprite_manager.get_tinted_rotated("player.default", self.color, diam, diam, ang)
            surface.blit(scaled, (sx - diam // 2, sy - diam // 2))
        else:
            gr = r + 6
            surface.blit(self._get_glow_surf(r, 55), (sx - gr - 1, sy - gr - 1),
                         special_flags=pygame.BLEND_ALPHA_SDL2)
            pygame.draw.circle(surface, self.secondary, (sx, sy), r + 3)
            pygame.draw.circle(surface, self.color,     (sx, sy), r)
            pygame.draw.circle(surface, self.accent,    (sx, sy), r, 2)
            pygame.draw.circle(surface, self.accent,    (sx - 2, sy - 2), max(2, r // 3))
            dx, dy = self.direction
            offset = max(4, int(r * 0.55))
            pygame.draw.circle(surface, (255, 255, 255),
                               (sx + int(dx * offset), sy + int(dy * offset)), 3)

        self._draw_crown(surface, sx, sy, r)
        self.draw_name_tag(surface, sx, sy, r,
                           extra_lift=14 if self.is_leader else 0)

    def _draw_crown(self, surface: pygame.Surface,
                    sx: int, sy: int, radius: int) -> None:
        """Coroa dourada do líder, desenhada com primitivas sobre a cabeça."""
        if not self.is_leader or not self.alive:
            return
        w = max(28, radius * 2 + 6)
        h = max(15, radius + 4)
        x0 = sx - w // 2
        y1 = sy - radius - 4          # base da coroa
        y0 = y1 - h                   # pontas
        pts = [(x0, y1), (x0, y0 + h // 3), (x0 + w // 4, y0 + h // 2),
               (sx, y0), (x0 + 3 * w // 4, y0 + h // 2),
               (x0 + w, y0 + h // 3), (x0 + w, y1)]
        pygame.draw.polygon(surface, (120, 82, 0),
                            [(px + 1, py + 2) for px, py in pts])
        pygame.draw.polygon(surface, (255, 200, 40), pts)
        pygame.draw.polygon(surface, (90, 60, 0), pts, 2)
        pygame.draw.rect(surface, (255, 226, 110),
                         (x0, y1 - 3, w, 3))
        for cx in (x0 + 2, sx, x0 + w - 2):
            pygame.draw.circle(surface, (255, 240, 170), (cx, y0 + 1), 2)

    def draw_name_tag(self, surface: pygame.Surface,
                      sx: int, sy: int, radius: int,
                      extra_lift: int = 0) -> None:
        """Nomezinho flutuando em cima da entidade (fica em cache)."""
        if not self.alive or not self.name:
            return
        if self._tag_surf is None or self._tag_name != self.name:
            if Entity._label_font is None:
                if os.path.isfile(_FONT_PATH):
                    Entity._label_font = pygame.font.Font(_FONT_PATH, 14)
                else:
                    Entity._label_font = pygame.font.Font(None, 18)
            text = Entity._label_font.render(self.name, True, (245, 248, 255))
            tw, th = text.get_size()
            pad = 3
            tag = pygame.Surface((tw + pad * 2, th + 2), pygame.SRCALPHA)
            tag.fill((8, 10, 16, 175))
            tag.blit(text, (pad, 1))
            self._tag_surf = tag
            self._tag_name = self.name
        tw, th = self._tag_surf.get_size()
        lx = sx - tw // 2
        ly = sy - radius - th - 5 - extra_lift
        surface.blit(self._tag_surf, (lx, ly))


class Player(Entity):
    """O jogador que o humano controla."""

    _KEY_DIR_MAP = {
        pygame.K_UP: DIR_UP,    pygame.K_w: DIR_UP,
        pygame.K_DOWN: DIR_DOWN, pygame.K_s: DIR_DOWN,
        pygame.K_LEFT: DIR_LEFT, pygame.K_a: DIR_LEFT,
        pygame.K_RIGHT: DIR_RIGHT, pygame.K_d: DIR_RIGHT,
    }

    def __init__(self, x: float, y: float, skin: dict):
        super().__init__(
            x, y,
            skin["primary"],
            PLAYER_SPEED,
            name="Você",
            secondary=skin["secondary"],
            accent=skin["accent"],
        )
        self.kind      = "human"
        self.skin_id   = skin["id"]
        self.skin_name = skin["name"]
        # fila de toques de direção (era 1 slot só): dois toques rápidos no
        # mesmo frame executam os dois, um por update — igual à fila de
        # comandos que o host guarda pro jogador remoto.
        self._buffered_dirs: list = []
        # tecla do último toque de direção: enquanto ela tiver segurada,
        # é ela que manda, não as outras que também tão apertadas.
        self._override_key: Optional[int] = None

    def handle_keydown(self, key: int) -> None:
        if key == pygame.K_SPACE:
            # Ativa o Retorno guardado (se tiver). Quem resolve é a
            # GameSession depois das colisões do tick: morte já decidida
            # não é salva pelo teleporte.
            self.return_requested = True
            return
        d = self._KEY_DIR_MAP.get(key)
        if d is not None and len(self._buffered_dirs) < 8:
            self._buffered_dirs.append((d, key))

    def handle_input(self, keys) -> None:
        if self._buffered_dirs:
            d, key = self._buffered_dirs.pop(0)
            self.set_direction(*d)
            self._override_key = key
            return
        # segurando DIREITA e dando um toque em CIMA: antes o toque só
        # durava 1 frame e a tecla segurada retomava no frame seguinte. Hoje
        # a direção do toque vale enquanto a tecla dela tiver pressionada.
        if self._override_key is not None:
            if keys[self._override_key]:
                return
            self._override_key = None
        if   keys[pygame.K_UP]    or keys[pygame.K_w]: self.set_direction(*DIR_UP)
        elif keys[pygame.K_DOWN]  or keys[pygame.K_s]: self.set_direction(*DIR_DOWN)
        elif keys[pygame.K_LEFT]  or keys[pygame.K_a]: self.set_direction(*DIR_LEFT)
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]: self.set_direction(*DIR_RIGHT)
