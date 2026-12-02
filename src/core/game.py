
from __future__ import annotations
import random
import math
import threading
import numpy as np
import pygame
from typing import Dict, List, Optional, Tuple

from src.config.difficulty  import get_profile, promote_tier, evolve_for_level
from src.config.game_config import (
    RESPAWN_SEED_RADIUS_CELLS,
    SCREEN_WIDTH, SCREEN_HEIGHT, WORLD_WIDTH, WORLD_HEIGHT,
    CELL_SIZE, WORLD_COLS, WORLD_ROWS, BG_COLOR, GRID_COLOR,
    SKINS, NUM_BOTS, BOT_NAMES, PLAYER_RADIUS, PLAYER_SPEED,
    CAMERA_LERP, TRAIL_WIDTH, DIRECTIONS,
    MIN_CLAIM_POINTS, CLOSE_THRESHOLD, TRAIL_SAMPLE_DIST,
)
from src.entities.world     import World, WALL_SLIDE_SPEED_MULT
from src.entities.player    import Player, Entity
from src.entities.bot       import Bot
from src.systems.camera     import Camera
from src.systems.collision  import check_collisions
from src.systems.particles  import ParticleSystem
from src.systems.powerups   import PowerUpManager, PU_BOMB
from src.systems.sprite_manager import sprite_manager
from src.core.brazil_maps   import STATE_ORDER, state_arena_polygon


class _ClaimTask:
    """
    Tarefa de conquista executada em thread separada.

    O claim_polygon pode levar 4–37ms para áreas grandes — o suficiente
    para causar hitch visível a 60 FPS (frame budget = 16.7ms).

    Estratégia de threading segura:
    · A thread de claim trabalha sobre uma CÓPIA dos dados relevantes
      (trail_points, owner_id) e modifica apenas self.world.grid/counts
      via set_owner_cell, que é o único ponto de escrita compartilhada.
    · A thread principal aguarda a conclusão no início do próximo frame
      ANTES de qualquer leitura de grid (_join_pending_claim).
    · Isso garante que renderização e colisão nunca lêem dados parcialmente
      escritos pela thread de claim.
    · Nunca há dois claims simultâneos: um novo claim só é iniciado após
      o anterior ter sido concluído (_join_pending_claim).
    """
    __slots__ = ("thread", "done", "result")

    def __init__(self):
        self.thread: threading.Thread | None = None
        self.done   = True
        self.result = 0

    def start(self, world: "World", points, owner_id: int) -> None:
        """Inicia o claim em background. Pressupõe que done=True."""
        self.done   = False
        self.result = 0

        def _run():
            self.result = world.claim_polygon(list(points), owner_id)
            self.done   = True

        self.thread = threading.Thread(target=_run, daemon=True)
        self.thread.start()

    def join(self) -> int:
        """Aguarda a conclusão e retorna as células reclamadas."""
        if self.thread and not self.done:
            self.thread.join()
        return self.result


class GameSession:
    """
    Encapsula uma única partida: criação, update e draw.
    Instanciada pela máquina de estados em main.py ao entrar no estado PLAYING.
    """

    def __init__(self, skin: dict, level: int, audio=None):
        self.skin  = skin
        self.level = level
        self.audio = audio
        idx        = (level - 1) % len(STATE_ORDER)
        self.state_name = STATE_ORDER[idx]

        # Sistemas
        self.world     = World()
        self.world.apply_arena_polygon(state_arena_polygon(self.state_name))
        self.particles = ParticleSystem()
        self.camera    = Camera()
        self.pu_manager = PowerUpManager(WORLD_WIDTH, WORLD_HEIGHT)
        self.pu_manager.seed_initial_items(self.world)

        # Claim assíncrono (v1.3.16)
        self._claim_task = _ClaimTask()
        self._claim_pending_entity = None   # entidade aguardando o resultado

        # Entidades
        Entity._next_id = 1
        self.entities:  List[Entity] = []
        self.player:    Player       = self._spawn_player()
        self.bots:      List[Bot]    = self._spawn_bots()

        # Mapa de cores (entity.id → color) para renderização do território
        self._color_map: dict = {e.id: e.color for e in self.entities}

        # Cache de renderização de mundo (32-bit alinhado via surfarray, zero loop por célula)
        self._world_overlay: Optional[pygame.Surface] = None
        self._eagle_surf: Optional[pygame.Surface] = None
        self._view_bufs: Dict[Tuple[str, int, int], pygame.Surface] = {}
        self._shield_vfx_surf: Optional[pygame.Surface] = None
        self._shield_snd_cd: float = 0.0
        self._init_render_caches()

        # Câmera imediata no jogador
        self.camera.follow(self.player.x, self.player.y, lerp=1.0)

        # Estado interno
        self.finished  = False
        self.won       = False
        self.notifications: List[dict] = []
        self.player_marker = 2.0

    def _play_sfx(self, name: str) -> None:
        if self.audio is not None:
            self.audio.play(name)

    def cleanup(self) -> None:
        """Libera recursos da partida (threads, superfícies, entidades, partículas)."""
        self._join_pending_claim()
        self._claim_pending_entity = None
        self.particles.clear()
        self.notifications.clear()
        self.pu_manager.items.clear()
        self.pu_manager.particles.clear()
        self.pu_manager.bomb_anims.clear()
        self._view_bufs.clear()
        self._world_overlay = None
        self._eagle_surf = None
        self._shield_vfx_surf = None
        self.entities.clear()
        self.bots.clear()

    def _init_render_caches(self) -> None:
        cols, rows = self.world.cols, self.world.rows
        max_id = max((e.id for e in self.entities), default=1)

        has_disp = pygame.display.get_surface() is not None
        ov = pygame.Surface((cols, rows), pygame.SRCALPHA)
        self._world_overlay = ov.convert_alpha() if has_disp else ov
        eg = pygame.Surface((cols, rows))
        self._eagle_surf = eg.convert() if has_disp else eg

        # Paleta packed uint32 para blit_array (sem alpha = 0x00000000 transparente)
        self._overlay_pal = np.zeros(max_id + 2, dtype=np.uint32)
        self._overlay_pal[0] = 0  # transparente (exibe fundo + grade)
        self._eagle_pal = np.zeros(max_id + 2, dtype=np.uint32)
        self._eagle_pal[0] = np.uint32(self._eagle_surf.map_rgb(BG_COLOR) & 0xFFFFFFFF)

        self._void_overlay_px = np.uint32(self._world_overlay.map_rgb((8, 10, 16, 255)) & 0xFFFFFFFF)
        self._void_eagle_px = np.uint32(self._eagle_surf.map_rgb((8, 10, 16)) & 0xFFFFFFFF)

        for eid, col in self._color_map.items():
            if 0 < eid < len(self._overlay_pal):
                fc = (max(0, col[0] - 35), max(0, col[1] - 35), max(0, col[2] - 35), 255)
                self._overlay_pal[eid] = np.uint32(self._world_overlay.map_rgb(fc) & 0xFFFFFFFF)
                ec = (max(0, col[0] - 30), max(0, col[1] - 30), max(0, col[2] - 30))
                self._eagle_pal[eid] = np.uint32(self._eagle_surf.map_rgb(ec) & 0xFFFFFFFF)

        self._sync_render_caches()

    def _sync_render_caches(self) -> None:
        if self._world_overlay is None:
            return
        bbox = self.world.consume_dirty_bbox()
        if bbox is None:
            return
        x0, y0, x1, y1 = bbox
        g = self.world._grid_np[y0:y1 + 1, x0:x1 + 1]
        ov_arr = self._overlay_pal[g]
        if self.world.has_mask:
            p = self.world._play_np[y0:y1 + 1, x0:x1 + 1]
            ov_arr = ov_arr.copy()
            ov_arr[p == 0] = self._void_overlay_px
        sub_ov = self._world_overlay.subsurface((x0, y0, x1 - x0 + 1, y1 - y0 + 1))
        pygame.surfarray.blit_array(sub_ov, ov_arr.T)

        if self._eagle_surf is not None:
            eg_arr = self._eagle_pal[g]
            if self.world.has_mask:
                p = self.world._play_np[y0:y1 + 1, x0:x1 + 1]
                eg_arr = eg_arr.copy()
                eg_arr[(g == 0) & (p == 0)] = self._void_eagle_px
            sub_eg = self._eagle_surf.subsurface((x0, y0, x1 - x0 + 1, y1 - y0 + 1))
            pygame.surfarray.blit_array(sub_eg, eg_arr.T)

    # Inicialização
    def _spawn_player(self) -> Player:
        px, py = self.world.playable_spawn()
        p = Player(px, py, self.skin)
        self.world.seed_starting_territory(px, py, p.id, radius_cells=8)
        self.entities.append(p)
        return p

    def _spawn_bots(self) -> List[Bot]:
        bots       = []
        px, py     = self.player.x, self.player.y
        used_skins = {self.skin["id"]}
        names      = random.sample(BOT_NAMES, min(NUM_BOTS, len(BOT_NAMES)))

        for i in range(NUM_BOTS):
            bx, by = px, py
            for _ in range(300):
                bx, by = self.world.random_playable_point(random, margin=70)
                if abs(bx - px) > 400 or abs(by - py) > 400:
                    break
            available = [s for s in SKINS if s["id"] not in used_skins] or SKINS
            skin      = random.choice(available)
            used_skins.add(skin["id"])
            # Sempre dificuldade maxima
            profile = evolve_for_level(get_profile("dificil"), self.level)
            bot = Bot(bx, by, skin,
                      name=names[i % len(names)],
                      difficulty_profile=profile)
            self.world.seed_starting_territory(bx, by, bot.id, radius_cells=5)
            self.entities.append(bot)
            bots.append(bot)
        return bots

    # ------------------------------------------------------------------ #
    #  Claim assíncrono                                               #
    # ------------------------------------------------------------------ #

    def _join_pending_claim(self) -> None:
        """
        Aguarda o claim em background e aplica o resultado na entidade.
        Deve ser chamado no início de update(), ANTES de qualquer leitura
        do grid — garante consistência de dados entre frames.
        """
        if self._claim_task.done:
            return
        claimed = self._claim_task.join()
        e = self._claim_pending_entity
        if e and claimed > 0:
            e.cells_claimed_total += claimed
            e.just_claimed = True
            trail_pts = getattr(e, "_claim_trail_snapshot", None) or [(e.x, e.y)]
            self.particles.emit_claim(trail_pts, e.color)
            self.particles.emit_burst(e.x, e.y, e.color, count=12, speed=80, life=0.5)
            self.particles.emit_ring(e.x, e.y, e.color, max_radius=46.0, life=0.35)
            if e is self.player:
                self._play_sfx("claim2" if claimed >= 150 else "claim")
            self._check_capture_kills(e)
        self._claim_pending_entity = None

    def _async_claim(self, e, trail_points) -> None:
        """
        Inicia o claim em background se não houver um em andamento.
        Caso já haja um em andamento, aguarda (nunca dois simultâneos).
        """
        if not self._claim_task.done:
            self._join_pending_claim()
        e._claim_trail_snapshot = list(trail_points)
        e.just_claimed = False
        self._claim_pending_entity = e
        self._claim_task.start(self.world, trail_points, e.id)

    # ------------------------------------------------------------------ #
    #  Update                                                             #
    # ------------------------------------------------------------------ #

    def update(self, dt: float, keys) -> None:
        if self.finished:
            return

        # Finaliza claim assíncrono do frame anterior (v1.3.16)
        # Deve ser o PRIMEIRO passo do update — garante grid consistente
        self._join_pending_claim()

        # Input do jogador + modificadores ativos de power-up
        self.player.handle_input(keys)
        self.player.speed = PLAYER_SPEED * self.pu_manager.speed_multiplier
        self.player.size_multiplier = self.pu_manager.size_multiplier
        self.player.shield_active = self.pu_manager.shield_active
        self.player.magnet_active = self.pu_manager.magnet_active
        if self._shield_snd_cd > 0.0:
            self._shield_snd_cd = max(0.0, self._shield_snd_cd - dt)

        # Atualiza todas as entidades
        pu_items = self.pu_manager.items  # lista de itens disponíveis para os bots
        for e in self.entities:
            if not e.alive:
                if getattr(e, "permanent_out", False):
                    continue
                if e.death_timer > 0:
                    e.death_timer -= dt
                else:
                    self._respawn(e)
                continue
            if isinstance(e, Bot):
                e.update_ai(dt, self.world, self.entities, powerup_items=pu_items)
            e.update_visual(dt)

            # Calcula velocidade efetiva:
            # - Deslizando pela barreira (slide_sign != 0): 1.5× a velocidade base
            # - Livre: velocidade base normal
            if e.slide_sign != 0:
                eff_speed = e.speed * WALL_SLIDE_SPEED_MULT
            else:
                eff_speed = e.speed

            # Movimento — resolve_motion garante que a posição final
            # seja sempre válida (dentro dos limites do mapa).
            e.x, e.y, e.slide_sign = self.world.resolve_motion(
                e.x, e.y,
                e.direction[0] * eff_speed,
                e.direction[1] * eff_speed,
                dt, e.radius, e.slide_sign,
            )
            # update_trail_and_claim retorna claimed via callback assíncrono
            claimed = self._update_trail_async(e)
            if claimed > 0 and e.just_claimed:
                trail_pts = getattr(e, "_last_claim_pts", None) or [(e.x, e.y)]
                self.particles.emit_claim(trail_pts, e.color)
                self.particles.emit_burst(e.x, e.y, e.color,
                                          count=12, speed=80, life=0.5)
                self.particles.emit_ring(e.x, e.y, e.color, max_radius=38.0, life=0.30)
                if e is self.player:
                    self._play_sfx("claim2" if claimed >= 150 else "claim")
                self._check_capture_kills(e)
                if self.finished:
                    return

        # Colisões
        shield_blocks: List[Entity] = []
        kills = check_collisions(
            self.entities,
            self.player,
            self.pu_manager.shield_active,
            shield_blocks_out=shield_blocks,
        )
        if shield_blocks and self.player in shield_blocks and self._shield_snd_cd <= 0.0:
            self._play_sfx("shield_hit")
            self._shield_snd_cd = 0.25

        for killer, victim in kills:
            if not victim.alive:
                continue
            self.particles.emit_death(victim.x, victim.y, victim.color)
            stolen = self._award_territory(killer, victim, kills)
            victim.kill()
            if victim is self.player:
                self.pu_manager.clear_active()
                if not victim.permanent_out:
                    self._play_sfx("death")
            if victim.permanent_out:
                if victim is self.player:
                    self._push_notif("Sem vidas! GAME OVER", (255, 90, 90))
                    self._finish(won=False)
                    return
                else:
                    self._push_notif(
                        f"{victim.name}: eliminado (sem vidas)!", (255, 160, 80),
                    )
            if killer is not victim:
                killer.kills += 1
                if killer is self.player:
                    self._play_sfx("kill")
                    extra = f"  +{stolen} células" if stolen else ""
                    self._push_notif(f"Eliminou {victim.name}!{extra}", (100, 255, 100))
                elif victim is self.player and stolen:
                    self._push_notif(
                        f"{killer.name} tomou seu território!", (255, 120, 80),
                    )

        # Power-ups (jogador + bots)
        on_edge = self._player_on_edge()
        self.pu_manager.update(
            dt,
            self.player.x, self.player.y,
            PLAYER_RADIUS * self.pu_manager.size_multiplier,
            on_edge,
            claim_bomb_callback=self._bomb_claim,
            bots=self.bots,
            bot_bomb_callback=self._bot_bomb_claim,
            world=self.world,
            on_player_collect=self._on_player_collect_pu,
        )
        self.pu_manager.update_bot_effects(dt, self.bots)

        # Pontuação — a partida só acaba quando alguém pinta o estado inteiro
        for e in self.entities:
            e.score_percent = self.world.ownership_percent(e.id)

        # Partículas e notificações
        self.particles.update(dt)
        for n in self.notifications:
            n["life"] -= dt
        self.notifications = [n for n in self.notifications if n["life"] > 0]

        if self.player_marker > 0.0:
            self.player_marker = max(0.0, self.player_marker - dt)

        # Câmera
        if self.player.alive:
            cam_lerp = 0.08 if self.pu_manager.eagle_active else CAMERA_LERP
            self.camera.follow(self.player.x, self.player.y, lerp=cam_lerp)

        # Condição de vitória (estilo Paper.io):
        # 1. Pintar >= 99.5% da área jogável (evita travamento em 1-2 células de borda)
        # 2. Ou eliminar permanentemente todos os bots adversários
        arena = self.world.arena_cells or self.world.total_cells
        win_cells = max(1, int(arena * 0.995))
        for e in self.entities:
            if self.world.count_owned(e.id) >= win_cells:
                self._finish(won=(e is self.player))
                return
        if self.player.alive and self.bots and all(getattr(b, "permanent_out", False) for b in self.bots):
            self._finish(won=True)
            return

    def _check_capture_kills(self, capturer: Entity) -> None:
        """Elimina apenas entidades dentro da área RECÉM-conquistada nesta jogada."""
        newly_claimed = self.world.last_claimed_cells
        if not newly_claimed:
            return
        for target in self.entities:
            if target is capturer or not target.alive:
                continue
            cx, cy = self.world.world_to_cell(target.x, target.y)
            if (cx, cy) not in newly_claimed:
                continue
            self.particles.emit_death(target.x, target.y, target.color)
            stolen = self.world.transfer_owner(target.id, capturer.id)
            target.kill()
            capturer.kills += 1
            if target is self.player:
                self.pu_manager.clear_active()
                if not target.permanent_out:
                    self._play_sfx("death")
                if target.permanent_out:
                    self._push_notif("Sem vidas! GAME OVER", (255, 90, 90))
                    self._finish(won=False)
                    newly_claimed.clear()
                    return
                self._push_notif(f"{capturer.name} engoliu você!", (255, 120, 80))
            elif capturer is self.player:
                self._play_sfx("kill")
                extra = f"  +{stolen} células" if stolen else ""
                self._push_notif(f"Engoliu {target.name}!{extra}", (100, 255, 100))
        newly_claimed.clear()

    def _on_player_collect_pu(self, kind: str) -> None:
        self._play_sfx("bomb" if kind == PU_BOMB else "powerup")

    def _update_trail_async(self, e) -> int:
        """
        Versão assíncrona de update_trail_and_claim.

        Para claims pequenos (< _ASYNC_CLAIM_THRESHOLD células estimadas)
        executa sincronamente — evita overhead de threading.
        Para claims grandes, dispara em background.

        O caller (update) chama _join_pending_claim() no próximo frame
        para coletar o resultado antes de qualquer leitura do grid.
        """
        e.just_claimed = False
        if not e.alive:
            return 0

        own = self.world.is_own_territory(e.x, e.y, e.id)

        if own:
            if e.outside and len(e.trail.points) >= MIN_CLAIM_POINTS:
                e.trail.add_point(e.x, e.y, min_dist=0)
                trail_snap = list(e.trail.points)
                e.trail.clear()
                e.outside = False
                e.drawing = False
                if self._should_claim_async(trail_snap):
                    self._async_claim(e, trail_snap)
                    return 0   # resultado será coletado no próximo frame
                else:
                    claimed = self.world.claim_polygon(trail_snap, e.id)
                    e.cells_claimed_total += claimed
                    e.just_claimed = claimed > 0
                    e._last_claim_pts = trail_snap
                    return claimed
            else:
                e.trail.clear()
                e.outside = False
                e.drawing = False
        else:
            close_thresh = CLOSE_THRESHOLD * (1.6 if getattr(e, "magnet_active", False) else 1.0)
            if (e.outside
                    and len(e.trail.points) >= MIN_CLAIM_POINTS
                    and e.trail.is_near_start(e.x, e.y, close_thresh)):
                e.trail.add_point(e.x, e.y, min_dist=0)
                e.trail.points.append(e.trail.points[0])
                trail_snap = list(e.trail.points)
                e.trail.clear()
                e.outside = False
                e.drawing = False
                if self._should_claim_async(trail_snap):
                    self._async_claim(e, trail_snap)
                    return 0
                else:
                    claimed = self.world.claim_polygon(trail_snap, e.id)
                    e.cells_claimed_total += claimed
                    e.just_claimed = claimed > 0
                    e._last_claim_pts = trail_snap
                    return claimed
            e.outside = True
            e.drawing = True
            e.trail.add_point(e.x, e.y, TRAIL_SAMPLE_DIST)

        return 0

    # Limiar de pontos na trilha acima do qual usa claim assíncrono.
    # Trilhas com < 60 pontos são tipicamente pequenas (< 5ms) → sync.
    # Trilhas com >= 60 pontos podem levar 10–37ms → async.
    _ASYNC_CLAIM_THRESHOLD = 60

    @staticmethod
    def _should_claim_async(trail_points) -> bool:
        return len(trail_points) >= GameSession._ASYNC_CLAIM_THRESHOLD

    def _respawn(self, entity) -> None:
        # Renasce so se houver espaco livre minimo; senao e game over so para ele.
        if getattr(entity, "permanent_out", False):
            return
        spot = self.world.random_unowned_point(
            random,
            occupied=[
                (o.x, o.y, o.radius)
                for o in self.entities
                if o is not entity and o.alive and not getattr(o, "permanent_out", False)
            ],
        )
        if spot is None:
            entity.alive = False
            entity.death_timer = 0.0
            entity.permanent_out = True
            entity.trail.clear()
            entity.drawing = False
            entity.outside = False
            if entity is self.player:
                self._push_notif("Sem espaco para renascer! GAME OVER", (255, 90, 90))
                self._finish(won=False)
            else:
                self._push_notif(
                    f"{entity.name}: sem espaco — eliminado!", (255, 160, 80),
                )
            return
        x, y = spot
        entity.alive = True
        entity.permanent_out = False
        entity.x = x
        entity.y = y
        entity.death_timer = 0.0
        entity.outside = False
        entity.drawing = False
        entity.just_claimed = False
        entity.trail.clear()
        entity.slide_sign = 0
        entity.direction = random.choice(DIRECTIONS)
        self.world.seed_starting_territory(
            x, y, entity.id,
            radius_cells=RESPAWN_SEED_RADIUS_CELLS,
            only_empty=True,
        )
        if entity is self.player:
            self.camera.follow(x, y, lerp=1.0)
            self.player_marker = 2.0
            self._play_sfx("respawn")

    def _award_territory(self, killer, victim, kills) -> int:
        """Quem elimina fica com o território. Se o algoz também morre, sobe a cadeia."""
        dying = {v.id for _, v in kills}
        beneficiary = {v.id: k.id for k, v in kills}

        def final_owner(vid: int, guard: int = 0) -> int:
            kid = beneficiary.get(vid)
            if kid is None or kid == vid or guard > 8:
                return 0
            if kid not in dying:
                return kid
            return final_owner(kid, guard + 1)

        dest = final_owner(victim.id)
        if not dest:
            self.world.clear_owner(victim.id)
            return 0
        return self.world.transfer_owner(victim.id, dest)

    def _player_on_edge(self) -> bool:
        """Impulso de borda: encostar no contorno do estado (ou no retângulo)."""
        x, y = self.player.x, self.player.y
        reach = self.player.radius + 6
        if self.world.has_mask:
            for dx, dy in ((reach, 0), (-reach, 0), (0, reach), (0, -reach),
                           (reach, reach), (reach, -reach), (-reach, reach), (-reach, -reach)):
                if not self.world.is_playable_point(x + dx, y + dy):
                    return True
            return False
        m = PLAYER_RADIUS + 4
        return (x <= m or x >= WORLD_WIDTH - m or
                y <= m or y >= WORLD_HEIGHT - m)

    def _bomb_claim(self, cx: float, cy: float, radius: float) -> None:
        min_gx = max(0,            int((cx - radius) / CELL_SIZE))
        max_gx = min(WORLD_COLS-1, int((cx + radius) / CELL_SIZE) + 1)
        min_gy = max(0,            int((cy - radius) / CELL_SIZE))
        max_gy = min(WORLD_ROWS-1, int((cy + radius) / CELL_SIZE) + 1)
        r2     = radius * radius
        for gx in range(min_gx, max_gx + 1):
            for gy in range(min_gy, max_gy + 1):
                wx = (gx + 0.5) * CELL_SIZE
                wy = (gy + 0.5) * CELL_SIZE
                if (wx - cx)**2 + (wy - cy)**2 <= r2:
                    self.world.set_owner_cell(gx, gy, self.player.id)
        self.particles.emit_burst(cx, cy, (255, 80, 60),
                                  count=25, speed=160, life=0.6)
        self.particles.emit_ring(cx, cy, (255, 110, 70), max_radius=radius, life=0.4)
        self._push_notif("BOMBA DE TINTA!", (255, 80, 60))

    def _bot_bomb_claim(self, bot, cx: float, cy: float, radius: float) -> None:
        """Bomba de tinta explodida por um bot: conquista área para o bot."""
        min_gx = max(0,            int((cx - radius) / CELL_SIZE))
        max_gx = min(WORLD_COLS-1, int((cx + radius) / CELL_SIZE) + 1)
        min_gy = max(0,            int((cy - radius) / CELL_SIZE))
        max_gy = min(WORLD_ROWS-1, int((cy + radius) / CELL_SIZE) + 1)
        r2 = radius * radius
        for gx in range(min_gx, max_gx + 1):
            for gy in range(min_gy, max_gy + 1):
                wx = (gx + 0.5) * CELL_SIZE
                wy = (gy + 0.5) * CELL_SIZE
                if (wx - cx)**2 + (wy - cy)**2 <= r2:
                    self.world.set_owner_cell(gx, gy, bot.id)
        self.particles.emit_burst(cx, cy, bot.color, count=20, speed=160, life=0.5)

    def _finish(self, won: bool) -> None:
        self.finished = True
        self.won      = won

    def _push_notif(self, text: str,
                    color: tuple = (255, 255, 100)) -> None:
        self.notifications.append({"text": text, "color": color, "life": 2.5})

    # Renderização
    def draw(self, surface: pygame.Surface,
             assets, paused: bool = False) -> None:
        self._sync_render_caches()
        ox, oy = self.camera.offset()

        if self.pu_manager.eagle_active:
            self._draw_eagle_view(surface, assets)
        else:
            surface.fill(BG_COLOR)
            self._draw_grid(surface, ox, oy)
            self._draw_territory(surface, ox, oy)
            if not self.world.has_mask:
                self._draw_world_border(surface, ox, oy)
            if self.world.has_mask:
                self._draw_state_outline(surface, ox, oy)
            for e in self.entities:
                if e.alive or e.death_timer > 0:
                    e.draw(surface, (ox, oy))
            self.particles.draw(surface, ox, oy)
            self.pu_manager.draw_world(surface, ox, oy)
            self._draw_player_marker(surface, self.player.x - ox, self.player.y - oy)

        if self.pu_manager.shield_active and not self.pu_manager.eagle_active:
            self._draw_shield_vfx(surface, ox, oy)

    # Componentes de draw
    def _draw_grid(self, surface: pygame.Surface,
                   ox: float, oy: float) -> None:
        step    = CELL_SIZE * 4
        start_x = int(ox) - (int(ox) % step)
        start_y = int(oy) - (int(oy) % step)
        for x in range(start_x, int(ox) + SCREEN_WIDTH + step, step):
            sx = x - int(ox)
            pygame.draw.line(surface, GRID_COLOR, (sx, 0), (sx, SCREEN_HEIGHT))
        for y in range(start_y, int(oy) + SCREEN_HEIGHT + step, step):
            sy = y - int(oy)
            pygame.draw.line(surface, GRID_COLOR, (0, sy), (SCREEN_WIDTH, sy))

    def _draw_world_border(self, surface: pygame.Surface,
                            ox: float, oy: float) -> None:
        # Só linhas leves — sem criar Superfícies do mapa inteiro (causava lag).
        x0 = int(-ox) + 2
        y0 = int(-oy) + 2
        w  = WORLD_WIDTH  - 4
        h  = WORLD_HEIGHT - 4
        pygame.draw.rect(surface, (50, 85, 180), (x0, y0, w, h), 5)
        pygame.draw.rect(surface, (90, 130, 255), (x0, y0, w, h), 2)
        cl = 24
        cc = (160, 200, 255)
        for cx2, cy2 in [(x0, y0), (x0 + w, y0), (x0, y0 + h), (x0 + w, y0 + h)]:
            dx2 = 1 if cx2 == x0 else -1
            dy2 = 1 if cy2 == y0 else -1
            pygame.draw.line(surface, cc, (cx2, cy2), (cx2 + dx2 * cl, cy2), 3)
            pygame.draw.line(surface, cc, (cx2, cy2), (cx2, cy2 + dy2 * cl), 3)

    def _get_view_buf(self, tag: str, w: int, h: int, alpha: bool) -> pygame.Surface:
        key = (tag, w, h)
        buf = self._view_bufs.get(key)
        if buf is None:
            if len(self._view_bufs) >= 12:
                self._view_bufs.clear()
            has_disp = pygame.display.get_surface() is not None
            if alpha:
                raw = pygame.Surface((w, h), pygame.SRCALPHA)
                buf = raw.convert_alpha() if has_disp else raw
            else:
                raw = pygame.Surface((w, h))
                buf = raw.convert() if has_disp else raw
            self._view_bufs[key] = buf
        return buf

    def _draw_territory(self, surface: pygame.Surface,
                         ox: float, oy: float) -> None:
        if self._world_overlay is None:
            return
        sc = max(0, int(ox // CELL_SIZE) - 1)
        ec = min(WORLD_COLS, int((ox + SCREEN_WIDTH)  // CELL_SIZE) + 2)
        sr = max(0, int(oy // CELL_SIZE) - 1)
        er = min(WORLD_ROWS, int((oy + SCREEN_HEIGHT) // CELL_SIZE) + 2)
        cw = ec - sc
        ch = er - sr
        if cw <= 0 or ch <= 0:
            return
        sub = self._world_overlay.subsurface((sc, sr, cw, ch))
        dw, dh = cw * CELL_SIZE, ch * CELL_SIZE
        dest = self._get_view_buf("ov", dw, dh, alpha=True)
        pygame.transform.scale(sub, (dw, dh), dest)
        surface.blit(dest, (sc * CELL_SIZE - int(ox), sr * CELL_SIZE - int(oy)))

    def _eagle_camera(self) -> tuple[float, float, float]:
        """Zoom afastado com o jogador sempre no centro da tela."""
        scale = 0.70
        view_w = SCREEN_WIDTH / scale
        view_h = SCREEN_HEIGHT / scale
        cam_x = self.player.x - view_w / 2.0
        cam_y = self.player.y - view_h / 2.0
        return scale, -cam_x * scale, -cam_y * scale

    def _draw_void(self, surface: pygame.Surface, ox: float, oy: float) -> None:
        # Void já é renderizado junto com _world_overlay em _draw_territory (pass único)
        return

    def _draw_state_outline(self, surface: pygame.Surface,
                            ox: float, oy: float, scale: float = 1.0,
                            off_x: float | None = None, off_y: float | None = None) -> None:
        outline = self.world.outline
        if len(outline) < 3:
            return
        if off_x is None:
            pts = [(int(x - ox), int(y - oy)) for x, y in outline]
        else:
            pts = [(int(x * scale + off_x), int(y * scale + off_y)) for x, y in outline]
        pygame.draw.lines(surface, (30, 48, 80), True, pts, 6)
        pygame.draw.lines(surface, (150, 198, 255), True, pts, 3)

    def _draw_eagle_view(self, surface: pygame.Surface, assets=None) -> None:
        scale, off_x, off_y = self._eagle_camera()
        surface.fill((8, 10, 16))

        if self._eagle_surf is not None:
            cell_px_f = CELL_SIZE * scale
            sc = max(0, int((-off_x) // cell_px_f) - 1)
            ec = min(WORLD_COLS, int((SCREEN_WIDTH - off_x) // cell_px_f) + 2)
            sr = max(0, int((-off_y) // cell_px_f) - 1)
            er = min(WORLD_ROWS, int((SCREEN_HEIGHT - off_y) // cell_px_f) + 2)
            cw = ec - sc
            ch = er - sr
            if cw > 0 and ch > 0:
                sub = self._eagle_surf.subsurface((sc, sr, cw, ch))
                dw = max(1, int(round(cw * cell_px_f)))
                dh = max(1, int(round(ch * cell_px_f)))
                dest = self._get_view_buf("eg", dw, dh, alpha=False)
                pygame.transform.scale(sub, (dw, dh), dest)
                surface.blit(dest, (int(round(sc * cell_px_f + off_x)), int(round(sr * cell_px_f + off_y))))

        if self.world.has_mask:
            self._draw_state_outline(surface, 0, 0, scale, off_x, off_y)
        else:
            pygame.draw.rect(
                surface, (90, 130, 255),
                (int(off_x), int(off_y), int(WORLD_WIDTH * scale), int(WORLD_HEIGHT * scale)),
                3,
            )

        for e in self.entities:
            if len(e.trail.points) >= 2 and (e.alive or e.death_timer > 0):
                pts = [
                    (int(p[0] * scale + off_x), int(p[1] * scale + off_y))
                    for p in e.trail.points
                ]
                width = max(2, int(TRAIL_WIDTH * scale) + 1)
                pygame.draw.lines(surface, e.secondary, False, pts, width + 2)
                pygame.draw.lines(surface, e.color, False, pts, width)

        for e in self.entities:
            if not e.alive:
                continue
            sx = int(e.x * scale + off_x)
            sy = int(e.y * scale + off_y)
            r = max(5, int(e.radius * scale * 1.5))
            pygame.draw.circle(surface, (20, 20, 30), (sx, sy), r + 2)
            pygame.draw.circle(surface, e.color, (sx, sy), r)
            if e is self.player:
                pygame.draw.circle(surface, (255, 255, 255), (sx, sy), r, 2)
            if e.shield_active:
                pygame.draw.circle(surface, (100, 255, 100), (sx, sy), r + 4, 2)
            if e.name:
                e.draw_name_tag(surface, sx, sy, r)

        for item in self.pu_manager.items:
            sx = int(item.x * scale + off_x)
            sy = int(item.y * scale + off_y)
            if sprite_manager.is_real(item._sprite_key):
                icon = sprite_manager.get_scaled(item._sprite_key, 16, 16)
                surface.blit(icon, (sx - 8, sy - 8))
            else:
                pygame.draw.circle(surface, item.color, (sx, sy), 7)
                pygame.draw.circle(surface, (255, 255, 255), (sx, sy), 7, 1)

        if self.pu_manager.shield_active and self.player.alive:
            sx = int(self.player.x * scale + off_x)
            sy = int(self.player.y * scale + off_y)
            pygame.draw.circle(surface, (100, 255, 100), (sx, sy), max(8, int(18 * scale)), 2)

        self._draw_player_marker(
            surface,
            self.player.x * scale + off_x,
            self.player.y * scale + off_y,
        )

    def _draw_player_marker(self, surface: pygame.Surface,
                            sx: float, sy: float) -> None:
        """Círculo pulsante e seta no jogador humano, no máximo 2 segundos."""
        if self.player_marker <= 0.0 or not self.player.alive:
            return
        pulse = 0.5 + 0.5 * math.sin((2.0 - self.player_marker) * 14.0)
        blink = 0.45 + 0.55 * pulse
        r = int(self.player.radius + 14 + 8 * pulse)
        color = (255, int(210 + 40 * blink), 70)
        pygame.draw.circle(surface, color, (int(sx), int(sy)), r, 3)
        tip_y = int(sy) - r - 6
        base_y = tip_y - 16
        pygame.draw.polygon(
            surface, color,
            [(int(sx), tip_y), (int(sx) - 9, base_y), (int(sx) + 9, base_y)],
        )

    def _draw_shield_vfx(self, surface: pygame.Surface,
                          ox: float, oy: float) -> None:
        t  = pygame.time.get_ticks() / 300.0
        r  = self.player.radius + 11 + int(math.sin(t) * 4)
        sx = int(self.player.x - ox)
        sy = int(self.player.y - oy)
        alpha = int(155 + 65 * math.sin(t))
        if self._shield_vfx_surf is None:
            self._shield_vfx_surf = pygame.Surface((80, 80), pygame.SRCALPHA)
        ss = self._shield_vfx_surf
        ss.fill((0, 0, 0, 0))
        c = 40
        pygame.draw.circle(ss, (100, 255, 100, alpha),      (c, c), min(38, r),     3)
        pygame.draw.circle(ss, (100, 255, 100, alpha // 3), (c, c), max(2, min(34, r - 4)), 2)
        surface.blit(ss, (sx - c, sy - c))
