
from __future__ import annotations
import random
import math
import threading
import time
import numpy as np
import pygame
from typing import Any, Dict, List, Optional, Tuple

from src.config.difficulty  import get_profile, evolve_for_level
from src.config.game_config import (
    RESPAWN_SEED_RADIUS_CELLS,
    SCREEN_WIDTH, SCREEN_HEIGHT, WORLD_WIDTH, WORLD_HEIGHT,
    CELL_SIZE, WORLD_COLS, WORLD_ROWS, BG_COLOR, GRID_COLOR,
    SKINS, NUM_BOTS, BOT_NAMES, PLAYER_RADIUS, PLAYER_SPEED,
    CAMERA_LERP, TRAIL_WIDTH, DIRECTIONS,
    MIN_CLAIM_POINTS, CLOSE_THRESHOLD, TRAIL_SAMPLE_DIST,
    MATCH_FORMATS, DEFAULT_MATCH_FORMAT, WIN_PERCENT, KILL_RADIUS,
    STARTING_LIVES,
)
from src.entities.world     import World, WALL_SLIDE_SPEED_MULT
from src.entities.player    import Player, Entity
from src.entities.bot       import Bot
from src.systems.camera     import Camera
from src.systems.collision  import check_collisions
from src.systems.particles  import ParticleSystem
from src.systems.powerups   import (
    PowerUpManager, PowerUpItem, POWERUP_DEFS, ActiveEffect,
    PU_SIZE_UP, PU_SPEED, PU_BOMB, PU_SHIELD, PU_EAGLE, PU_MAGNET,
    PU_RETURN, COMBO_DEFS, combo_colors,
)
from src.network.lan import sanitize_nickname
from src.systems.sprite_manager import sprite_manager
from src.core.brazil_maps   import STATE_ORDER, state_arena_polygon

# Pop-up rápido que ensina a consumir o Retorno: aparece ao guardar o
# item (coleta ou recompensa pelo líder) e ao apertar Espaço em casa.
# Só pro humano local — bot não vê, e no LAN cada cliente mostra o seu
# quando o snapshot diz que ele guardou (sem tráfego novo).
RETURN_POPUP_COLLECT_TEXT = (
    "Retorno guardado! Aperte Espaço fora do território "
    "para voltar fechando o rastro."
)
RETURN_POPUP_COLLECT_SECONDS = 3.5
RETURN_POPUP_HOME_TEXT = "Saia do território para usar o Retorno"
RETURN_POPUP_HOME_SECONDS = 2.0

# Banner de ativação de combo: rápido, pequeno, sem bloquear a
# partida (mesmo espírito do pop-up do Retorno). Um por vez, com
# fila curta pra dois combos no mesmo instante não se atropelarem.
COMBO_BANNER_SECONDS = 1.6
# Deslize Turbo: Turbo (2×) deslizando na barreira (1,5×) com o
# boost dobrado pelo combo = 6× a velocidade base colado na borda.
DESLIZE_TURBO_MULT = 6.0
# Âncora Blindada: onda de choque na chegada do Retorno com Escudo.
ANCORA_SHOCK_RADIUS = 150.0
ANCORA_PUSH_PX = 92.0


class _ClaimTask:
    """
    É o claim rodando numa thread à parte, pra não travar o frame.

    Numa área grande o claim_polygon leva de 4 a 37ms, e isso já
    aparece como engasgo a 60 FPS (o orçamento do frame é 16.7ms).

    Pra thread não virar bagunça, o esquema é este:
    · ela pega uma CÓPIA do que interessa (trail_points, owner_id),
      mas escreve DIRETO no grid e no _counts pelo claim_polygon,
      não é só pelo set_owner_cell.
    · REGRA de ouro: a thread principal dá join no claim pendente
      ANTES de escrever qualquer coisa no grid no mesmo frame
      (respawn no loop das entidades; colisões/eliminações; bombas
      de power-up; placar) e antes de ler o grid no draw. Sem isso
      bomba e claim mexiam na mesma célula e o _counts ia à deriva.
    · Dois claims juntos, nunca: o próximo só começa depois que o
      anterior fecha (_join_pending_claim).
    """
    __slots__ = ("thread", "done", "result")

    def __init__(self):
        self.thread: threading.Thread | None = None
        self.done   = True
        self.result = 0

    def start(self, world: "World", points, owner_id: int) -> None:
        """Dispara o claim em background. Assume que done=True."""
        self.done   = False
        self.result = 0

        def _run():
            self.result = world.claim_polygon(list(points), owner_id)
            self.done   = True

        self.thread = threading.Thread(target=_run, daemon=True)
        self.thread.start()

    def join(self) -> int:
        """Espera terminar e devolve quantas células foram pegas."""
        if self.thread and not self.done:
            self.thread.join()
        return self.result


class GameSession:
    """
    Uma partida inteira mora aqui: nasce, atualiza e desenha.
    Quem cria é a máquina de estados do main.py, ao entrar em PLAYING.
    """

    def __init__(self, skin: dict, level: int, audio=None, lan_server=None, lan_client=None,
                 match_format: str = DEFAULT_MATCH_FORMAT, bots_enabled: bool = True,
                 num_bots: Optional[int] = None, gpu=None):
        self.skin  = skin
        self.level = level
        self.audio = audio
        self.lan_server = lan_server
        self.lan_client = lan_client
        self.is_lan = lan_server is not None or lan_client is not None
        # No FFA, total_slots = humanos + bots. No solo o formato nem importa.
        self.match_format = match_format if match_format in MATCH_FORMATS else DEFAULT_MATCH_FORMAT
        self.total_slots = int(MATCH_FORMATS[self.match_format]["total"])
        self.bots_enabled = bool(bots_enabled)
        self._num_bots_override = num_bots
        self.end_reason: str = ""
        self.match_summary: List[dict] = []
        self.winner_name: str = "" 
        self._lan_sync_acc: float = 0.0
        # última direção que o cliente mandou pro host (None = força reenvio
        # no próximo passo, ex.: logo depois do snap de respawn)
        self._lan_last_dir: Optional[Tuple[float, float]] = None
        # número da virada enviada (fila no host); continua de onde a
        # sessão anterior parou (revanche com host velho, que não zera
        # o last_seq, continua jogável; host novo zera e aceita qualquer um)
        self._lan_input_seq: int = int(getattr(lan_client, "input_seq", 0) or 0)
        self._lan_paused: bool = False       # host: partida pausada (vai no snapshot)
        self._lan_host_paused: bool = False  # cliente: host avisou que pausou
        self._lan_players: Dict[int, Player] = {}
        self._lan_seq: int = 0
        self._lan_last_applied_seq: int = -1  # último seq que o cliente já aplicou
        self._lan_last_resync_ts: float = 0.0
        self._lan_last_ents: Dict[int, tuple] = {}
        self._lan_last_pus: Optional[list] = None
        self._lan_grid_full_sent: bool = False
        self._lan_meta_sent: set = set()
        self._lan_last_notifs: Optional[tuple] = None
        # Teletransportes do Retorno aguardando o próximo snapshot:
        # o cliente reproduz o efeito (saída/feixe/chegada) ao receber.
        self._lan_teleport_events: list = []
        # Ativações/eventos de combo aguardando o próximo snapshot:
        # o cliente reproduz partículas (e o banner, se for ele).
        self._lan_combo_events: list = []
        self._winner_id: Optional[int] = None
        self._in_finish_broadcast: bool = False
        self._lan_disconnected_cids: set = set()  # quedas já processadas nesta sessão
        self._lan_last_fx: set = set()  # fx do jogador local que já foram vistos (pra contar coleta)
        level = max(1, min(int(level), len(STATE_ORDER)))
        self.level = level  # badge/HUD leem daqui: sem clamp, nível fora da faixa vazava
        idx        = (level - 1) % len(STATE_ORDER)
        self.state_name = STATE_ORDER[idx]

        # Os sistemas da partida
        self.world     = World()
        self.world.apply_arena_polygon(state_arena_polygon(self.state_name))
        self.gpu = gpu
        self.particles = ParticleSystem(gpu=gpu)
        self.camera    = Camera()
        self.pu_manager = PowerUpManager(WORLD_WIDTH, WORLD_HEIGHT)
        self.pu_manager.on_combo_event = self._on_combo_event
        if lan_client is None:
            self.pu_manager.seed_initial_items(self.world)

        # Claim assíncrono, entrou na v1.3.16
        self._claim_task = _ClaimTask()
        self._claim_pending_entity = None   # quem está esperando o resultado do claim
        self._claim_pos_snapshot = None     # onde todo mundo estava quando o claim async começou
        self._pending_capture_killer = None  # kill de captura que o draw deixou pro update

        # As entidades
        Entity._next_id = 1
        self.entities:  List[Entity] = []
        self.player:    Player       = self._spawn_player()
        self.bots:      List[Bot]    = self._spawn_bots()
        if self.lan_server is not None or self.lan_client is not None:
            self._init_lan_players()
        if self.lan_client is not None:
            # Timeout de 5 s conta da criação da sessão, não da largada:
            # revanche com host já jogando/host velho sem heartbeat na
            # contagem não pode cair antes do primeiro snapshot.
            self.lan_client.note_session_started()

        # Cor de cada um (entity.id → color), pra pintar o território
        self._color_map: dict = {e.id: e.color for e in self.entities}

        # Cache do mundo renderizado (32-bit alinhado via surfarray, sem loop por célula)
        self._world_overlay: Optional[pygame.Surface] = None
        self._eagle_surf: Optional[pygame.Surface] = None
        self._view_bufs: Dict[Tuple[str, int, int], pygame.Surface] = {}
        self._shield_vfx_surf: Optional[pygame.Surface] = None
        self._shield_snd_cd: float = 0.0
        self._init_render_caches()

        # Câmera já nasce colada no jogador
        self.camera.follow(self.player.x, self.player.y, lerp=1.0)

        # Estado interno da partida
        self.finished  = False
        self.won       = False
        self._match_time: float = 0.0
        self.leader_id: Optional[int] = None
        self.last_bounty: Optional[tuple] = None  # (killer_id, kind, vida)
        self.notifications: List[dict] = []
        # Pop-up de ensino do Retorno: {"text", "life", "total"} ou None.
        self.return_popup: Optional[dict] = None
        # Banner de combo (só pro jogador local) + fila curta.
        self.combo_banner: Optional[dict] = None
        self._combo_banner_queue: List[str] = []
        self._combo_fx_acc: float = 0.0   # relógio dos efeitos contínuos
        self._ghost_acc: float = 0.0      # pós-imagens do Deslize Turbo
        self._ghosts: list = []           # (x, y, r, cor, vida, vida_max)
        self._eagle_scale: float = 0.70   # zoom atual da Visão (suave)
        self._vignette_surf: Optional[pygame.Surface] = None
        self.player_marker = 2.0

    def _play_sfx(self, name: str) -> None:
        if self.audio is not None:
            self.audio.play(name)

    def cleanup(self, keep_lan: bool = False) -> None:
        """Solta o que a partida segurou. keep_lan=True (revanche/gameover
        no LAN) mantém servidor/cliente de pé; False fecha tudo (menu/sair)."""
        self._join_pending_claim()
        self._claim_pending_entity = None
        self.particles.clear()
        self.notifications.clear()
        self.return_popup = None
        self.combo_banner = None
        self._combo_banner_queue.clear()
        self._ghosts.clear()
        self._lan_combo_events.clear()
        self.pu_manager.items.clear()
        self.pu_manager.particles.clear()
        self.pu_manager.bomb_anims.clear()
        self._view_bufs.clear()
        self._world_overlay = None
        self._eagle_surf = None
        self._shield_vfx_surf = None
        self.entities.clear()
        self.bots.clear()
        self._lan_paused = False
        self._lan_host_paused = False
        if not keep_lan:
            if self.lan_server is not None:
                self.lan_server.stop()
            if self.lan_client is not None:
                self.lan_client.disconnect()

    def _init_render_caches(self) -> None:
        cols, rows = self.world.cols, self.world.rows
        max_id = max((e.id for e in self.entities), default=1)

        has_disp = pygame.display.get_surface() is not None
        ov = pygame.Surface((cols, rows), pygame.SRCALPHA)
        self._world_overlay = ov.convert_alpha() if has_disp else ov
        eg = pygame.Surface((cols, rows))
        self._eagle_surf = eg.convert() if has_disp else eg

        # Paleta em uint32 empacotado pro blit_array (sem alpha = 0x00000000, transparente)
        self._overlay_pal = np.zeros(max_id + 2, dtype=np.uint32)
        self._overlay_pal[0] = 0  # transparente: aparece o fundo + a grade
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

        # Surface nova nasce em branco, então tem que repintar tudo.
        # No LAN isso aqui roda 2x no __init__ (_trim_or_fill_bots dentro do
        # _init_lan_players e depois o próprio __init__); a 1ª vez consumia
        # o dirty bbox cheio e a 2ª não sincronizava nada — overlay vazio e a
        # área inicial de spawn invisível pro anfitrião (no cliente o 1º
        # snapshot repintava via apply_grid_patch). Só dirty de render, tá:
        # não mexer no _net_dirty_bbox, que é o diff de rede do host.
        self.world._dirty_bbox = (0, 0, cols - 1, rows - 1)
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

    # Montando a partida
    def _spawn_player(self) -> Player:
        px, py = self.world.playable_spawn()
        p = Player(px, py, self.skin)
        self.world.seed_starting_territory(px, py, p.id, radius_cells=8)
        self.entities.append(p)
        return p

    def _find_spawn_point(self, min_dist: float = 400.0) -> Tuple[float, float]:
        """Um ponto jogável longe de TODAS as entidades, não só do jogador.
        Antes o bot só olhava a distância pro jogador e acabava nascendo
        em cima de outro bot. Devolve o melhor que achou, mesmo abaixo de min_dist."""
        best, best_d = self.world.playable_spawn(), -1.0
        for _ in range(300):
            tx, ty = self.world.random_playable_point(random, margin=70)
            d = min(((tx - o.x) ** 2 + (ty - o.y) ** 2 for o in self.entities), default=1e18) ** 0.5
            if d > best_d:
                best, best_d = (tx, ty), d
            if d >= min_dist:
                return tx, ty
        return best

    def _lan_roster_info(self) -> list:
        """Roster da largada: congelado no start_match dos dois lados.

        Host lê o roster congelado do servidor; cliente prefere o campo
        "entities" do start_match (host velho não manda: cai no
        "players" da largada). Ler a sala viva aqui divergia os IDs de
        entidade se alguém saía logo no início da partida."""
        try:
            if self.lan_server is not None:
                return self.lan_server.get_players_info()
            if self.lan_client is not None:
                roster = getattr(self.lan_client, "match_roster", None)
                return list(roster) if roster else list(self.lan_client.lobby_players)
        except Exception:
            pass
        return []

    def _lan_human_skin_ids(self) -> set:
        """Skins que os humanos do LAN já pegaram (host + clientes).

        Serve pra bot nunca nascer com a cor de um humano. Antes do
        _init_lan_players (bots criados no __init__) lê o roster; depois,
        olha os jogadores já registrados."""
        ids = set()
        infos = self._lan_roster_info()
        for p in infos:
            try:
                ids.add(SKINS[int(p.get("skin_idx", 0)) % len(SKINS)]["id"])
            except Exception:
                continue
        for ent in self._lan_players.values():
            try:
                ids.add(next(s["id"] for s in SKINS if s["primary"] == tuple(ent.color)))
            except Exception:
                continue
        return ids

    def _bot_count(self) -> int:
        if self._num_bots_override is not None:
            return max(0, int(self._num_bots_override))
        if not self.is_lan:
            return NUM_BOTS
        # Aqui no LAN os jogadores ainda nem foram registrados (ordem do
        # __init__: _spawn_bots vem antes do _init_lan_players); o número exato
        # quem acerta é o _init_lan_players, via _trim_or_fill_bots().
        return max(0, self.total_slots - 1) if self.bots_enabled else 0

    def _spawn_bots(self, count: Optional[int] = None) -> List[Bot]:
        n = self._bot_count() if count is None else max(0, int(count))
        bots       = []
        # No LAN foge também das cores dos humanos remotos (antes só fugia da
        # do jogador local — bot podia nascer com a mesma cor de um remoto).
        # E foge das cores dos bots que já existem: o preenchimento aos poucos
        # (_trim_or_fill_bots) chamava o _spawn_bots do zero e o bot novo
        # podia repetir a cor de um bot que já estava na partida.
        _by_primary = {s["primary"]: s["id"] for s in SKINS}
        used_skins = (
            {self.skin["id"]}
            | (self._lan_human_skin_ids() if self.is_lan else set())
            | {_by_primary[tuple(b.color)] for b in getattr(self, "bots", [])
               if tuple(b.color) in _by_primary}
        )
        names      = random.sample(BOT_NAMES, min(n, len(BOT_NAMES)))
        for i in range(n):
            bx, by = self._find_spawn_point()
            available = [s for s in SKINS if s["id"] not in used_skins] or SKINS
            skin      = random.choice(available)
            used_skins.add(skin["id"])
            profile = evolve_for_level(get_profile("dificil"), self.level)
            bot = Bot(bx, by, skin,
                      name=names[i % len(names)],
                      difficulty_profile=profile)
            self.world.seed_starting_territory(bx, by, bot.id, radius_cells=5)
            self.entities.append(bot)
            bots.append(bot)
        return bots

    def _trim_or_fill_bots(self) -> None:
        """Acerta a quantidade de bots depois de saber quem conectou.
        PvP: 0 bots. Com bots: completa os slots vazios até total_slots.
        FFA sempre — bot é inimigo de todo mundo, igualzinho a humano."""
        if not self.is_lan:
            return
        humans = max(1, len(self._lan_players))
        want = (self.total_slots - humans) if self.bots_enabled else 0
        want = max(0, want)
        if len(self.bots) > want:
            for bot in self.bots[want:]:
                self.world.clear_owner(bot.id)
                self.entities.remove(bot)
            del self.bots[want:]
        elif len(self.bots) < want:
            self.bots.extend(self._spawn_bots(want - len(self.bots)))
        self._color_map = {e.id: e.color for e in self.entities}
        self._init_render_caches()

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~
    #  Claim assíncrono                                                  ~
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~

    def _join_pending_claim(self, allow_combat: bool = True) -> None:
        """
        Espera o claim em background e credita o resultado na entidade.
        Tem que ser chamado logo no começo do update(), ANTES de ler
        o grid, senão um frame enxerga o grid pela metade.
        Com allow_combat=False (quem chama é o draw, até pausado), o
        kill de captura espera: morte e fim de partida não podem sair
        de dentro do draw nem com o jogo pausado — o próximo update resolve.
        Quem diz "tem claim pra coletar" é o _claim_pending_entity, não o
        task.done: claim rápido terminava antes do join e o teste antigo
        (done) jogava o resultado fora — nada de crédito de células,
        partículas/som nem kill de captura, e o last_claimed_cells
        ficava velho pro próximo claim síncrono.
        """
        e = self._claim_pending_entity
        if e is None:
            return
        # Limpa o pendente ANTES de creditar/combater: kill de captura que
        # fecha a partida reentrava aqui (broadcast final do LAN dentro do
        # _finish) e o mesmo claim era creditado em dobro.
        self._claim_pending_entity = None
        claimed = self._claim_task.join()
        if self.finished:
            # Partida encerrada não processa claim tardio: nada de crédito,
            # partícula, som ou kill depois do fim.
            return
        if claimed > 0:
            e.cells_claimed_total += claimed
            e.just_claimed = True
            trail_pts = getattr(e, "_claim_trail_snapshot", None) or [(e.x, e.y)]
            self.particles.emit_claim(trail_pts, e.color)
            self.particles.emit_burst(e.x, e.y, e.color, count=12, speed=80, life=0.5)
            self.particles.emit_ring(e.x, e.y, e.color, max_radius=46.0, life=0.35)
            if e is self.player:
                self._play_sfx("claim2" if claimed >= 150 else "claim")
            if allow_combat:
                self._check_capture_kills(e, self._claim_pos_snapshot)
            else:
                self._pending_capture_killer = e

    def _async_claim(self, e, trail_points) -> None:
        """
        Começa o claim em background se não tiver outro rodando.
        Se já tiver um no meio, espera ele acabar (dois juntos, jamais).
        """
        if self._claim_pending_entity is not None:
            self._join_pending_claim()
        e._claim_trail_snapshot = list(trail_points)
        e.just_claimed = False
        self._claim_pending_entity = e
        # Posições do começo do claim: o kill de captura usa essas, não as de
        # 1 frame depois — igual ao caminho síncrono, onde claim e kill
        # enxergam o mesmo instante.
        self._claim_pos_snapshot = {e2.id: (e2.x, e2.y) for e2 in self.entities}
        self._claim_task.start(self.world, trail_points, e.id)

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~
    #  Update                                                            ~
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~

    def update(self, dt: float, keys) -> None:
        if self.finished:
            return
        if self.lan_client is not None:
            self._lan_client_step(dt, keys)
            return

        # Fecha o claim assíncrono do frame passado (v1.3.16).
        # Tem que ser o PRIMEIRO passo do update, pro grid ficar consistente.
        self._join_pending_claim()
        # Kill de captura que o draw adiou: resolve aqui, nunca no draw.
        if self._pending_capture_killer is not None:
            _pk = self._pending_capture_killer
            self._pending_capture_killer = None
            self._check_capture_kills(_pk, self._claim_pos_snapshot)
            if self.finished:
                return

        # Teclado do jogador + os modificadores de power-up que estão ativos
        self.player.handle_input(keys)
        self.player.speed = PLAYER_SPEED * self.pu_manager.speed_multiplier
        self.player.size_multiplier = self.pu_manager.size_multiplier
        self.player.shield_active = self.pu_manager.shield_active
        self.player.magnet_active = self.pu_manager.magnet_active
        self.player.turbo_active = self.pu_manager.has(PU_SPEED)
        if self._shield_snd_cd > 0.0:
            self._shield_snd_cd = max(0.0, self._shield_snd_cd - dt)

        # Input do remoto ANTES do movimento, igual ao jogador local.
        # Antes era aplicado no fim do update (_lan_host_step): o remoto
        # virava um frame depois do anfitrião, sempre.
        if self.lan_server is not None:
            self._lan_paused = False
            self._lan_host_apply_inputs()

        # Passa por todas as entidades
        pu_items = self.pu_manager.items  # itens no chão que os bots podem pegar
        for e in self.entities:
            if not e.alive:
                if getattr(e, "permanent_out", False):
                    continue
                if e.death_timer > 0:
                    e.death_timer -= dt
                else:
                    # Respawn semeia território: join antes, senão a
                    # thread do claim e a semente escrevem juntas no grid.
                    self._join_pending_claim()
                    self._respawn(e)
                    if self.finished:
                        return
                continue
            if isinstance(e, Bot):
                e.update_ai(dt, self.world, self.entities, powerup_items=pu_items)
            e.update_visual(dt)

            # Velocidade de verdade neste frame:
            # - deslizando na barreira (slide_sign != 0): 1.5× a atual
            # - combo Deslize Turbo (Turbo + barreira): a barreira
            #   dobra o boost do Turbo — 6× a velocidade base
            # - solto: velocidade atual, sem firula
            if e.slide_sign != 0:
                if getattr(e, "turbo_active", False):
                    eff_speed = e.base_speed * DESLIZE_TURBO_MULT
                else:
                    eff_speed = e.speed * WALL_SLIDE_SPEED_MULT
            else:
                eff_speed = e.speed

            # Movimento — quem garante que a posição final é válida (dentro dos
            # limites do mapa) é o resolve_motion.
            e.x, e.y, e.slide_sign = self.world.resolve_motion(
                e.x, e.y,
                e.direction[0] * eff_speed,
                e.direction[1] * eff_speed,
                dt, e.radius, e.slide_sign,
            )
            # o update_trail_and_claim devolve o claimed pelo callback assíncrono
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

        # O claim da última entidade do loop pode ainda estar rodando:
        # join antes de colisões (transferência de território), bombas e
        # placar irem escrever/ler o grid neste frame.
        self._join_pending_claim()

        # Hora de checar as colisões
        shield_blocks: List[Entity] = []
        ram_hits: List[Entity] = []
        kills = check_collisions(
            self.entities,
            self.player,
            self.pu_manager.shield_active,
            shield_blocks_out=shield_blocks,
            ram_hits_out=ram_hits,
        )
        if shield_blocks and self.player in shield_blocks and self._shield_snd_cd <= 0.0:
            self._play_sfx("shield_hit")
            self._shield_snd_cd = 0.25

        # Congela a porcentagem de quem vai sair em definitivo ANTES de
        # transferir o território — depois da transferência a grade lê
        # 0.0% e era esse zero que ia pra tela de game over/recorde.
        for _killer, _victim in kills:
            if _victim.alive and _victim.lives <= 1:
                self._freeze_score(_victim)
        for killer, victim in kills:
            if not victim.alive:
                continue
            # O check_collisions nunca devolve (vítima, vítima): passar pelo
            # próprio rastro não mata, então todo corte aqui é trail_cut.
            reason = "trail_cut"
            stolen = self._award_territory(killer, victim, kills)
            self._eliminate(victim, killer, reason)
            if victim is self.player and stolen:
                self._push_notif(f"{killer.name} tomou seu território!", (255, 120, 80))
            if self.finished:
                return

        # Aríete: quem atravessou escudo alheio paga o preço no
        # próprio escudo (se sobreviveu ao tick).
        for head in dict.fromkeys(ram_hits):
            if head.alive:
                self._apply_ram_cost(head)

        # Retorno ativado neste tick resolve DEPOIS das colisões: se o
        # rastro já foi cortado e a morte já foi decidida, o teleporte
        # não salva ninguém (quem morreu nem consome o item).
        self._process_return_requests()
        if self.finished:
            return

        # Power-ups (jogador + bots + humanos remotos). Sem o `collectors`,
        # o remoto passava por cima do item e no host não acontecia nada.
        remote_humans = [e for e in self.entities
                         if e is not self.player and e.kind == "human" and e.alive]
        on_edge = self.player.alive and self._player_on_edge()
        self.pu_manager.update(
            dt,
            self.player.x, self.player.y,
            PLAYER_RADIUS * self.pu_manager.size_multiplier,
            on_edge,
            player_alive=self.player.alive,
            claim_bomb_callback=self._bomb_claim,
            bots=self.bots,
            bot_bomb_callback=self._bot_bomb_claim,
            world=self.world,
            on_player_collect=self._on_player_collect_pu,
            collectors=remote_humans,
            collector_bomb_callback=self._bot_bomb_claim,
            player_entity=self.player,
        )
        self.pu_manager.update_bot_effects(dt, self.bots + remote_humans)

        # Combos sustentados: ativação (banner/partículas/LAN) uma
        # vez por ligação + efeitos contínuos (espiral, anéis...).
        self._update_combos(dt)

        # Placar — a partida só termina quando alguém pinta o estado inteiro.
        # Quem já foi eliminado em definitivo mantém a porcentagem congelada
        # da eliminação (o território dele já foi transferido/limpo).
        for e in self.entities:
            if getattr(e, "final_score_percent", None) is None:
                e.score_percent = self.world.ownership_percent(e.id)
        self._match_time += dt
        self._update_leader()

        # Atualiza partículas e notificações
        self.particles.update(dt)
        for n in self.notifications:
            n["life"] -= dt
        self.notifications = [n for n in self.notifications if n["life"] > 0]
        self._tick_return_popup(dt)
        self._tick_combo_banner(dt)
        self._tick_eagle_scale(dt)

        if self.player_marker > 0.0:
            self.player_marker = max(0.0, self.player_marker - dt)
        if self.lan_server is not None:
            self._lan_host_step(dt)

        # Ajuste da câmera
        if self.player.alive:
            cam_lerp = 0.08 if self.pu_manager.eagle_active else CAMERA_LERP
            self.camera.follow(self.player.x, self.player.y, lerp=cam_lerp)

        # Como a partida acaba (só isso, sem empate nem trava):
        # 1. Pintou >= WIN_PERCENT% da área jogável, ganhou.
        # 2. Sobrou só você: todo o resto permanent_out (humanos+bots).
        # A derrota do jogador local já fecha em _eliminate/_respawn; o teste
        # abaixo é só uma rede de segurança pra caminho que deixar passar.
        if self.player.permanent_out:
            self._finish(won=False, end_reason=self.player.death_reason or "elimination")
            return
        arena = self.world.arena_cells or self.world.total_cells
        # ceil: com int() o limiar truncava e a vitória saía com menos de
        # 99,5% de verdade (ex.: arena 999 → 994 células = 99,499%).
        win_cells = max(1, math.ceil(arena * WIN_PERCENT / 100.0))
        for e in self.entities:
            if self.world.count_owned(e.id) >= win_cells:
                self._finish(won=(e is self.player), winner_id=e.id, end_reason="paint")
                return
        others_out = all(getattr(o, "permanent_out", False) for o in self.entities if o is not self.player)
        if self.entities and others_out and not self.player.permanent_out:
            self._finish(won=True, winner_id=self.player.id, end_reason="last_survivor")
            return

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~
    #  Retorno (âncora) + Recompensa pelo líder                          ~
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~

    def _process_return_requests(self) -> None:
        for e in list(self.entities):
            if getattr(e, "return_requested", False):
                e.return_requested = False
                self._activate_return(e)
                if self.finished:
                    return

    def _nearest_own_point(self, e, x: float, y: float):
        """Centro da célula própria mais perto de (x, y), ou None."""
        cx, cy = self.world.world_to_cell(x, y)
        for ring in range(0, 49):
            best = None
            best_d2 = None
            for gy in range(cy - ring, cy + ring + 1):
                for gx in range(cx - ring, cx + ring + 1):
                    if max(abs(gx - cx), abs(gy - cy)) != ring:
                        continue
                    if not self.world.in_bounds_cell(gx, gy):
                        continue
                    wx = (gx + 0.5) * CELL_SIZE
                    wy = (gy + 0.5) * CELL_SIZE
                    if self.world.is_own_territory(wx, wy, e.id):
                        d2 = (wx - x) ** 2 + (wy - y) ** 2
                        if best_d2 is None or d2 < best_d2:
                            best, best_d2 = (wx, wy), d2
            if best is not None:
                return best
        return None

    def _return_blocked_at_home(self, e) -> bool:
        """Tem Retorno guardado, mas está em casa/sem rastro: ativar
        agora não consumiria nada (mesma regra do _activate_return)."""
        if not getattr(e, "stored_return", False):
            return False
        if not e.outside or len(e.trail.points) < 2:
            return True
        return self.world.is_own_territory(e.x, e.y, e.id)

    def _activate_return(self, e) -> bool:
        """Usa o Retorno guardado: volta ao ponto de saída do rastro e
        fecha o loop como conquista normal. Dentro do território ou
        sem rastro aberto, não consome (clique errado não pune)."""
        if self.finished or not e.alive or not getattr(e, "stored_return", False):
            return False
        if not e.outside or len(e.trail.points) < 2:
            if e is self.player:
                self._show_return_popup(RETURN_POPUP_HOME_TEXT,
                                        RETURN_POPUP_HOME_SECONDS)
            return False
        if self.world.is_own_territory(e.x, e.y, e.id):
            if e is self.player:
                self._show_return_popup(RETURN_POPUP_HOME_TEXT,
                                        RETURN_POPUP_HOME_SECONDS)
            return False
        self._join_pending_claim()
        start = e.trail.points[0]
        trail_snap = list(e.trail.points)
        from_x, from_y = e.x, e.y  # saída do teletransporte (efeito)
        e.stored_return = False
        e.trail.clear()
        e.outside = False
        e.drawing = False
        e.x, e.y = start
        if e is self.player:
            self._play_sfx("powerup")
            self._push_notif("Retorno usado!", POWERUP_DEFS[PU_RETURN]["color"])
        if len(trail_snap) >= MIN_CLAIM_POINTS:
            trail_snap.append(start)
            if self._should_claim_async(trail_snap):
                self._async_claim(e, trail_snap)
            else:
                claimed = self.world.claim_polygon(trail_snap, e.id)
                e.cells_claimed_total += claimed
                e.just_claimed = claimed > 0
                e._last_claim_pts = trail_snap
                if claimed > 0:
                    self.particles.emit_claim(trail_snap, e.color)
                    if e is self.player:
                        self._play_sfx("claim2" if claimed >= 150 else "claim")
                    self._check_capture_kills(e)
        # Cabeça pousa dentro do próprio território (o ponto de saída é
        # a borda): sem isso o próximo frame já abria rastro novo.
        own_pt = self._nearest_own_point(e, e.x, e.y)
        if own_pt is not None:
            e.x, e.y = own_pt
        # Efeito de teletransporte: clarão/partículas na saída, feixe
        # ligando os dois pontos e clarão na chegada. No LAN o evento
        # vai no próximo snapshot (campo opcional) pra todos verem.
        self.particles.emit_teleport(
            from_x, from_y, e.x, e.y, POWERUP_DEFS[PU_RETURN]["color"])
        if self.lan_server is not None:
            self._lan_teleport_events.append({
                "id": e.id,
                "x1": round(from_x, 1), "y1": round(from_y, 1),
                "x2": round(e.x, 1), "y2": round(e.y, 1),
            })
        # Combo Âncora Blindada: Retorno usado com Escudo ativo gera
        # onda de choque na chegada que empurra inimigos próximos
        # pra longe do pouso. Só posição: não mata, não corta rastro
        # alheio e respeita os limites jogáveis do mapa.
        shield_on = (self.pu_manager.shield_active if e is self.player
                     else getattr(e, "shield_active", False))
        if shield_on:
            for other in self.entities:
                if other is e or not other.alive or other.permanent_out:
                    continue
                dx = other.x - e.x
                dy = other.y - e.y
                dist = math.hypot(dx, dy)
                if dist < 1.0 or dist > ANCORA_SHOCK_RADIUS:
                    continue
                push = ANCORA_PUSH_PX * (1.0 - dist / ANCORA_SHOCK_RADIUS) + 24.0
                for frac in (1.0, 0.66, 0.33):
                    nx = other.x + (dx / dist) * push * frac
                    ny = other.y + (dy / dist) * push * frac
                    if self.world.is_playable_point(nx, ny):
                        other.x, other.y = nx, ny
                        other.slide_sign = 0
                        break
            self._combo_fx("ancora_blindada", e, e.x, e.y,
                           radius=ANCORA_SHOCK_RADIUS)
        if e is self.player:
            self.camera.follow(e.x, e.y, lerp=1.0)
        return True

    # Coroa só com vantagem de verdade: 10 s de partida, pelo menos
    # 300 células e 25% a mais que o segundo. Empate/início: ninguém.
    LEADER_MIN_TIME = 10.0
    LEADER_MIN_CELLS = 300
    LEADER_MARGIN = 1.25

    def _update_leader(self) -> None:
        ranked = sorted(
            (e for e in self.entities if e.alive and not e.permanent_out),
            key=lambda e: self.world.count_owned(e.id), reverse=True)
        leader = None
        if self._match_time >= self.LEADER_MIN_TIME and len(ranked) >= 2:
            top_cells = self.world.count_owned(ranked[0].id)
            second_cells = self.world.count_owned(ranked[1].id)
            if (top_cells >= self.LEADER_MIN_CELLS
                    and top_cells > second_cells
                    and top_cells >= second_cells * self.LEADER_MARGIN):
                leader = ranked[0]
        self.leader_id = leader.id if leader is not None else None
        for e in self.entities:
            e.is_leader = leader is not None and e is leader

    def _grant_leader_reward(self, killer) -> None:
        """Recompensa por eliminar o líder: 1 coletável aleatório na
        hora (Retorno vai guardado; se já tem um, sorteia outro) e
        +1 vida garantida se estiver faltando (teto: vidas iniciais)."""
        kinds = list(POWERUP_DEFS.keys())
        if getattr(killer, "stored_return", False):
            kinds.remove(PU_RETURN)
        kind = random.choice(kinds)
        if killer is self.player:
            self.pu_manager._apply(kind, killer.x, killer.y,
                                   self._bomb_claim, entity=killer)
            self.pu_manager.collected_counts[kind] = \
                self.pu_manager.collected_counts.get(kind, 0) + 1
            self.pu_manager.collect_version += 1
        else:
            self.pu_manager._apply_to_entity(kind, killer,
                                             self._bot_bomb_claim)
        life_up = killer.lives < STARTING_LIVES
        if life_up:
            killer.lives += 1
        self.last_bounty = (killer.id, kind, life_up)
        label = POWERUP_DEFS[kind]["label"]
        extra = " +1 vida" if life_up else ""
        self._push_notif(f"Recompensa pelo líder: {label}{extra}",
                         POWERUP_DEFS[PU_RETURN]["color"])
        if killer is self.player and kind == PU_RETURN:
            # Ganhou o Retorno sem coletar do chão: ensina igual.
            self._show_return_popup(RETURN_POPUP_COLLECT_TEXT,
                                    RETURN_POPUP_COLLECT_SECONDS)
        self.particles.emit_burst(killer.x, killer.y,
                                  POWERUP_DEFS[PU_RETURN]["color"],
                                  count=20, speed=140, life=0.6)
        if killer is self.player:
            self._play_sfx("powerup")

    def _check_capture_kills(self, capturer: Entity, positions=None) -> None:
        """Só elimina quem ficou dentro da área que acabou de ser conquistada.

        positions: mapa id -> (x, y) de quando o claim rolou (caminho
        assíncrono). Sem ele, vale a posição atual (caminho síncrono).
        """
        # Cópia, porque o original é mutável e dividido com a thread do claim;
        # iterar o set vivo enquanto _join/clear esvazia ele perdia kills.
        newly_claimed = set(self.world.last_claimed_cells)
        if not newly_claimed:
            return
        for target in self.entities:
            if target is capturer or not target.alive:
                continue
            if positions is not None and target.id in positions:
                tx, ty = positions[target.id]
            else:
                tx, ty = target.x, target.y
            cx, cy = self.world.world_to_cell(tx, ty)
            if (cx, cy) not in newly_claimed:
                continue
            self._eliminate(target, capturer, "captured", direct_transfer_to=capturer.id)
            if target.permanent_out and target is self.player:
                newly_claimed.clear()
                return
        newly_claimed.clear()

    def _on_player_collect_pu(self, kind: str) -> None:
        self._play_sfx("bomb" if kind == PU_BOMB else "powerup")
        # Coleta com clarão/partículas aprimorados só no modo GPU
        # (no CPU quem anuncia a coleta são as partículas do item).
        if self.gpu is not None and getattr(self.gpu, "enabled", False):
            self.particles.emit_burst(
                self.player.x, self.player.y,
                POWERUP_DEFS[kind]["color"], count=26, speed=190,
                life=0.7)
            self.particles.emit_ring(
                self.player.x, self.player.y,
                POWERUP_DEFS[kind]["color"], max_radius=64.0,
                life=0.45)
        if kind == PU_RETURN:
            # Guardou sem ativar: ensina a consumir na hora, toda vez
            # que coletar (item raro, não vira spam).
            self._show_return_popup(RETURN_POPUP_COLLECT_TEXT,
                                    RETURN_POPUP_COLLECT_SECONDS)

    def _update_trail_async(self, e) -> int:
        """
        É o update_trail_and_claim, só que assíncrono.

        Claim pequeno (< _ASYNC_CLAIM_THRESHOLD células estimadas) vai
        síncrono mesmo, pra não pagar o custo de criar thread à toa.
        Claim grande é que vai pra background.

        Quem chamou (update) dá _join_pending_claim() no frame seguinte
        e pega o resultado antes de qualquer leitura do grid.
        """
        e.just_claimed = False
        if not e.alive:
            return 0
        # Antes só o caminho async dava join; o sync chamava claim_polygon
        # brigando com a thread do claim — grid/_counts/last_claimed
        # corrompidos e kills sumindo. Agora serializa sempre.
        if self._claim_pending_entity is not None:
            self._join_pending_claim()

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
                    return 0   # o resultado a gente coleta no próximo frame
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

    # A partir de quantos pontos na trilha vale ir de claim assíncrono.
    # Trilha com < 60 pontos costuma ser pequena (< 5ms), então vai sync.
    # Trilha com >= 60 pontos pode levar 10–37ms, aí vai async.
    _ASYNC_CLAIM_THRESHOLD = 60

    @staticmethod
    def _should_claim_async(trail_points) -> bool:
        return len(trail_points) >= GameSession._ASYNC_CLAIM_THRESHOLD

    def _respawn_avoid_trails(self, entity):
        """Predicado pro random_unowned_point: ponto longe de rastro inimigo.

        Antes o respawn só olhava célula sem dono e distância das cabeças:
        nascia em cima do rastro de outro e matava o dono do rastro no
        frame seguinte, sem ter feito nada.
        """
        trails = [
            (o.trail, o.trail.points)
            for o in self.entities
            if o is not entity and o.alive and o.drawing
            and len(o.trail.points) >= 2
        ]
        if not trails:
            return None
        safe = KILL_RADIUS + entity.radius + 6.0
        safe2 = safe * safe

        def clear(x: float, y: float) -> bool:
            for trail, pts in trails:
                if (x < trail.min_x - safe or x > trail.max_x + safe
                        or y < trail.min_y - safe or y > trail.max_y + safe):
                    continue
                ax, ay = pts[0]
                for bx, by in pts[1:]:
                    abx, aby = bx - ax, by - ay
                    apx, apy = x - ax, y - ay
                    len2 = abx * abx + aby * aby
                    t = 0.0 if len2 < 1e-6 else max(
                        0.0, min(1.0, (apx * abx + apy * aby) / len2))
                    dx = x - (ax + t * abx)
                    dy = y - (ay + t * aby)
                    if dx * dx + dy * dy < safe2:
                        return False
                    ax, ay = bx, by
            return True

        return clear

    def _respawn(self, entity) -> None:
        # Só renasce se tiver um espacinho livre mínimo; senão é game over só pra ele.
        if getattr(entity, "permanent_out", False):
            return
        spot = self.world.random_unowned_point(
            random,
            occupied=[
                (o.x, o.y, o.radius)
                for o in self.entities
                if o is not entity and o.alive and not getattr(o, "permanent_out", False)
            ],
            avoid=self._respawn_avoid_trails(entity),
        )
        if spot is None:
            entity.alive = False
            entity.death_timer = 0.0
            entity.permanent_out = True
            entity.death_reason = "no_space"
            # Sem killer, o território volta a ser neutro (igual morte
            # mútua) e a morte entra na conta — antes o eliminado continuava
            # com o território no placar e o deaths ficava em zero.
            entity.deaths += 1
            # Eliminação definitiva limpa vidas e efeitos igual ao kill():
            # antes sobravam vidas no placar e ímã/tamanho/efeitos ativos
            # num eliminado permanente.
            entity.lives = 0
            entity.size_multiplier = 1.0
            entity.shield_active = False
            entity.magnet_active = False
            entity.speed = entity.base_speed
            entity.slide_sign = 0
            _effs = getattr(entity, "bot_effects", None)
            if _effs is not None:
                _effs.clear()
            if entity is self.player:
                self.pu_manager.clear_active()
            self._freeze_score(entity)
            self.world.clear_owner(entity.id)
            entity.trail.clear()
            entity.drawing = False
            entity.outside = False
            if entity is self.player:
                self._push_notif("Sem espaco para renascer! GAME OVER", (255, 90, 90))
                self._finish(won=False, end_reason="no_space")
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
        if self.lan_server is not None:
            # virada enfileirada de antes da morte não vira o recém-nascido;
            # a direção que vale é a que o cliente reenviar depois do snap.
            for cid, ent in self._lan_players.items():
                if ent is entity and cid != 0:
                    self.lan_server.clear_client_queue(cid)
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
        """Quem mata fica com o território. Se o matador também cai, sobe a cadeia."""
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
        """Empurrãozinho de borda: encostou no contorno do estado (ou no retângulo)."""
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
        if not self.player.alive:
            return  # morto não estoura bomba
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
        """Bomba de tinta que um bot estourou: a área vai pro bot."""
        if not bot.alive:
            return  # morto não estoura bomba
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

    def _freeze_score(self, entity) -> float:
        """Congela a porcentagem real (0–100) da entidade neste instante.

        Chamado antes de transferir/limpar o território de quem sai em
        definitivo e no _finish pra quem termina a partida. Uma vez
        congelado, nenhum caminho relê a grade por cima (era o bug do
        game over sempre em 0.0%).
        """
        frozen = getattr(entity, "final_score_percent", None)
        if frozen is None:
            frozen = min(100.0, max(0.0, self.world.ownership_percent(entity.id)))
            entity.final_score_percent = frozen
        entity.score_percent = frozen
        return frozen

    @property
    def final_score_percent(self) -> float:
        """Porcentagem final do jogador local (congelada no fim)."""
        frozen = getattr(self.player, "final_score_percent", None)
        return self.player.score_percent if frozen is None else frozen

    def _build_summary(self) -> List[dict]:
        def _score(e):
            frozen = getattr(e, "final_score_percent", None)
            return e.score_percent if frozen is None else frozen
        ranked = sorted(self.entities,
                        key=lambda e: (not e.permanent_out, _score(e)),
                        reverse=True)
        return [e.to_summary() for e in ranked]

    def _finish(self, won: bool, winner_id: Optional[int] = None, end_reason: str = "") -> None:
        # BUG feio que tinha aqui: `winner` (não existia) dava NameError em
        # TODA chamada ao _finish — vitória/derrota nenhuma chegava ao fim.
        # Trava contra chamada dupla: o segundo _finish não pisa no primeiro.
        if self.finished:
            return
        self.finished = True
        # Fim de partida sai da pausa: cliente pausado que recebia o
        # finished ficava preso (o main só trata finished fora da pausa,
        # e a pausa dele espelha este flag). Snapshot final também sai
        # com paused=False pro outro lado destravar junto.
        self._lan_paused = False
        self._lan_host_paused = False
        self.won      = won
        self._winner_id = winner_id if winner_id is not None else (self.player.id if won else None)
        if end_reason:
            self.end_reason = end_reason
        for e in self.entities:
            if getattr(e, "final_score_percent", None) is not None:
                # Eliminado em definitivo: vale o congelado da eliminação,
                # não a grade já transferida/limpa (0.0%).
                e.score_percent = e.final_score_percent
            elif self.lan_client is not None:
                # Cliente: o score do snapshot do host é o autoritativo
                # (a grade local pode estar um diff atrás no fim).
                e.final_score_percent = min(100.0, max(0.0, e.score_percent))
            else:
                self._freeze_score(e)
        self.match_summary = self._build_summary()
        w = next((e for e in self.entities if e.id == self._winner_id), None)
        self.winner_name = w.name if w else ""
        # O update() volta cedo quando finished e o main faz cleanup no mesmo
        # frame — sem isso o snapshot final (finished/winner) nunca era enviado.
        if self.lan_server is not None and not self._in_finish_broadcast:
            self._in_finish_broadcast = True
            try:
                self._lan_sync_acc = 1.0
                self._lan_host_step(0.05)
            finally:
                self._in_finish_broadcast = False

    def _eliminate(self, victim, killer, reason: str, direct_transfer_to=None) -> int:
        """Eliminação passa toda por aqui: anota causa/killer, passa o
        território, avisa na tela e, se a vítima é o jogador local e as
        vidas acabaram, fecha a partida como derrota. Era pra não ter 3
        cópias desencontradas desse fluxo (colisão / captura / respawn)."""
        if not victim.alive:
            return 0
        if victim.lives <= 1:
            self._freeze_score(victim)
        was_leader = bool(getattr(victim, "is_leader", False))
        stolen = 0
        if direct_transfer_to is not None:
            stolen = self.world.transfer_owner(victim.id, direct_transfer_to)
        self.particles.emit_death(victim.x, victim.y, victim.color)
        victim.kill(killer=killer, reason=reason)
        if victim is self.player:
            self.pu_manager.clear_active()
            if not victim.permanent_out:
                self._play_sfx("death")
        if killer is not None and killer is not victim:
            killer.kills += 1
        victim.is_leader = False
        if self.leader_id == victim.id:
            self.leader_id = None
        if (was_leader and killer is not None and killer is not victim
                and killer.alive and not self.finished):
            self._grant_leader_reward(killer)
        if victim.permanent_out:
            if victim is self.player:
                cause = {"trail_cut": f"{killer.name} cortou sua trilha!",
                         "captured": f"{killer.name} engoliu você!",
                         "no_space": "Sem espaço para renascer!"}.get(reason, "Eliminado!")
                self._push_notif(f"Sem vidas! {cause}", (255, 90, 90))
                self._finish(won=False, winner_id=getattr(killer, "id", None), end_reason=reason)
            else:
                self._push_notif(f"{victim.name}: eliminado (sem vidas)!", (255, 160, 80))
        elif victim is self.player:
            self._push_notif(f"{killer.name if killer else '?'} eliminou você! ({reason})", (255, 120, 80))
        elif killer is self.player:
            extra = f"  +{stolen} células" if stolen else ""
            self._push_notif(f"Eliminou {victim.name}!{extra}", (100, 255, 100))
        return stolen

    def _push_notif(self, text: str,
                    color: tuple = (255, 255, 100)) -> None:
        self.notifications.append({"text": text, "color": color, "life": 2.5})

    def _show_return_popup(self, text: str, seconds: float) -> None:
        """Pop-up rápido do Retorno (um por vez: o novo substitui)."""
        self.return_popup = {"text": text, "life": seconds, "total": seconds}

    def _tick_return_popup(self, dt: float) -> None:
        if self.return_popup is not None:
            self.return_popup["life"] -= dt
            if self.return_popup["life"] <= 0:
                self.return_popup = None

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~
    #  Combos entre itens                                               ~
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ ~

    def _entity_kinds(self, e) -> set:
        """Efeitos temporários ativos da entidade (jogador local lê do
        pu_manager; bots/remotos, do bot_effects)."""
        if e is self.player:
            return set(self.pu_manager.active)
        return set(getattr(e, "bot_effects", None) or {})

    def _sustained_combos(self, e) -> set:
        """Combos sustentados ligados pra entidade agora."""
        if not e.alive:
            return set()
        kinds = self._entity_kinds(e)
        combos = set()
        if PU_SPEED in kinds and e.slide_sign != 0:
            combos.add("deslize_turbo")
        if PU_MAGNET in kinds and PU_SIZE_UP in kinds:
            combos.add("campo_gravitacional")
        if PU_SPEED in kinds and PU_MAGNET in kinds:
            combos.add("vortice")
        if PU_SHIELD in kinds and PU_SPEED in kinds:
            combos.add("ariete")
        # Visão de Águia é efeito de câmera: só faz sentido (e só
        # anuncia) pro jogador local de cada tela.
        if e is self.player and PU_EAGLE in kinds and PU_SPEED in kinds:
            combos.add("visao_aguia")
        return combos

    def _show_combo_banner(self, combo_id: str) -> None:
        """Banner rápido "COMBO: nome" só pro jogador local."""
        if self.combo_banner is None:
            self.combo_banner = {
                "combo": combo_id,
                "text": f"COMBO: {COMBO_DEFS[combo_id]['name']}",
                "colors": combo_colors(combo_id),
                "life": COMBO_BANNER_SECONDS,
                "total": COMBO_BANNER_SECONDS,
            }
        elif len(self._combo_banner_queue) < 3:
            self._combo_banner_queue.append(combo_id)

    def _tick_combo_banner(self, dt: float) -> None:
        if self.combo_banner is None:
            return
        self.combo_banner["life"] -= dt
        if self.combo_banner["life"] <= 0:
            self.combo_banner = None
            if self._combo_banner_queue:
                self._show_combo_banner(self._combo_banner_queue.pop(0))

    def _combo_fx(self, combo_id: str, e, x: float, y: float,
                  radius: float = 56.0, event: bool = True) -> None:
        """Assinatura visual do combo: partículas/anel nas cores dos
        dois itens, banner se for o jogador local e evento pro LAN
        (host decide; cliente reproduz, cliente velho ignora)."""
        color1, color2 = combo_colors(combo_id)
        self.particles.emit_combo(x, y, color1, color2, radius=radius,
                                  combo_id=combo_id)
        if e is self.player:
            self._show_combo_banner(combo_id)
        if self.lan_server is not None:
            self._lan_combo_events.append({
                "id": e.id, "combo": combo_id,
                "x": round(x, 1), "y": round(y, 1),
                "r": round(radius, 1), "event": event,
            })

    def _on_combo_event(self, combo_id: str, entity,
                        x: float, y: float, radius: float) -> None:
        """Combo de evento vindo do pu_manager (Bomba Colossal /
        Implosão): entity None é o jogador local (caminho legado)."""
        e = entity if entity is not None else self.player
        self._combo_fx(combo_id, e, x, y,
                       radius=max(56.0, radius), event=True)

    def _apply_ram_cost(self, head) -> None:
        """Preço do Aríete (balanceamento): atravessar o escudo alheio
        não consome o Escudo inteiro na primeira vez — só o primeiro
        corte de cada ativação é "grátis", e mesmo ele consome metade
        do tempo restante do Escudo. Corte seguinte na mesma ativação
        consome o Escudo por completo. Sem isso, Escudo+Turbo seria
        invencibilidade ofensiva sem custo."""
        if head is self.player:
            eff = self.pu_manager.active.get(PU_SHIELD)
        else:
            eff = (getattr(head, "bot_effects", None) or {}).get(PU_SHIELD)
        if eff is None:
            return
        if not getattr(head, "ram_used", False):
            eff.elapsed += eff.seconds_left / 2.0
            head.ram_used = True
        else:
            if head is self.player:
                self.pu_manager.active.pop(PU_SHIELD, None)
            else:
                head.bot_effects.pop(PU_SHIELD, None)
            head.shield_active = False
            head.ram_used = False
        self._combo_fx("ariete", head, head.x, head.y, event=True)

    def _update_combos(self, dt: float, entities=None,
                       local_only: bool = False) -> None:
        """Liga/desliga combos sustentados (banner e partículas uma
        vez por ativação, nunca por frame) e alimenta os efeitos
        contínuos: espiral do Vórtice, anéis do Campo Gravitacional
        e pós-imagens do Deslize Turbo."""
        if entities is None:
            entities = self.entities
        for e in entities:
            now = self._sustained_combos(e)
            before = getattr(e, "active_combos", set())
            for combo_id in sorted(now - before):
                if local_only:
                    color1, color2 = combo_colors(combo_id)
                    self.particles.emit_combo(e.x, e.y, color1, color2,
                                              combo_id=combo_id)
                    if e is self.player:
                        self._show_combo_banner(combo_id)
                else:
                    self._combo_fx(combo_id, e, e.x, e.y, event=False)
            e.active_combos = now
            if PU_SHIELD not in self._entity_kinds(e):
                e.ram_used = False

        # Efeitos contínuos com relógio próprio (não por frame):
        # custo fixo e pequeno mesmo com vários combos ligados.
        self._combo_fx_acc += dt
        if self._combo_fx_acc >= 0.06:
            self._combo_fx_acc = 0.0
            for e in entities:
                combos = getattr(e, "active_combos", set())
                if not e.alive:
                    continue
                if "vortice" in combos:
                    c1, c2 = combo_colors("vortice")
                    self.particles.emit_vortex(e.x, e.y, c1, c2)
                if "campo_gravitacional" in combos:
                    c1, c2 = combo_colors("campo_gravitacional")
                    self.particles.emit_ring(
                        e.x, e.y, c1, max_radius=92.0, life=0.38)
                    self.particles.emit_ring(
                        e.x, e.y, c2, max_radius=64.0, life=0.38)
        # Pós-imagens do Deslize Turbo
        self._ghost_acc += dt
        if self._ghost_acc >= 0.03:
            self._ghost_acc = 0.0
            for e in entities:
                if e.alive and "deslize_turbo" in getattr(
                        e, "active_combos", set()):
                    self._ghosts.append(
                        [e.x, e.y, e.radius, e.color, 0.25, 0.25])
            if len(self._ghosts) > 60:
                del self._ghosts[:-60]
        if self._ghosts:
            alive_ghosts = []
            for g in self._ghosts:
                g[4] -= dt
                if g[4] > 0:
                    alive_ghosts.append(g)
            self._ghosts = alive_ghosts

    def _tick_eagle_scale(self, dt: float) -> None:
        """Zoom da Visão: 0,70 sozinha; combo Visão de Águia (com
        Turbo) abre pra 0,55. Transição suave nos dois sentidos."""
        combo = (self.pu_manager.eagle_active
                 and self.pu_manager.has(PU_SPEED))
        target = 0.55 if combo else 0.70
        self._eagle_scale += (target - self._eagle_scale) * min(
            1.0, dt * 4.0)

    # Desenho na tela
    def _init_lan_players(self) -> None:
        """Cadastra os jogadores remotos do LAN na partida (host ou cliente).

        A lista é o roster congelado na largada, não quem continua
        conectado: quem saiu no início ainda nasce aqui (e é eliminado
        pela desconexão), pra ordem/contagem — e os IDs — baterem nos
        dois lados."""
        players_info = self._lan_roster_info()
        # Última trava anti-duplicata ao criar as entidades: se a sala mandar
        # a mesma cor duas vezes (servidor velho), o segundo jogador pega a
        # primeira cor livre — duplicar, nunca. Olha só a lista da sala, não
        # as cores das entidades: no cliente, o _lan_players[0] é o placeholder
        # local, não o host.
        seen_ids: set = set()
        for pinfo in players_info:
            cid = int(pinfo["id"])
            if cid == 0:
                seen_ids.add(int(pinfo.get("skin_idx", 0)) % len(SKINS))
                self.player.name = sanitize_nickname(pinfo.get("name"), self.player.name)
                self._lan_players[0] = self.player
                continue
            wanted = int(pinfo.get("skin_idx", 0)) % len(SKINS)
            if wanted in seen_ids:
                free = [s for s in SKINS if s["id"] not in seen_ids]
                wanted = free[0]["id"] if free else wanted
            seen_ids.add(wanted)
            sk = SKINS[wanted]
            # Antes era playable_spawn() = centróide: todo remoto nascia no mesmo
            # ponto, território em cima de território. Agora separa por distância.
            sx, sy = self.world.playable_spawn()
            for _ in range(200):
                tx, ty = self.world.random_playable_point(random, margin=70)
                if all((tx - o.x) ** 2 + (ty - o.y) ** 2 > 400 ** 2 for o in self.entities):
                    sx, sy = tx, ty
                    break
            remote_p = Player(sx, sy, sk)
            remote_p.name = sanitize_nickname(pinfo.get("name"), f"Jogador {cid}")
            self.world.seed_starting_territory(sx, sy, remote_p.id, radius_cells=6)
            self.entities.append(remote_p)
            self._lan_players[cid] = remote_p
            if self.lan_client is not None and cid == self.lan_client.client_id:
                self.player = remote_p
                self.camera.follow(self.player.x, self.player.y, lerp=1.0)
        # Bot que nasceu antes de conhecer os humanos remotos pode estar com
        # cor de humano: recolore pra primeira skin livre (cor, secondary,
        # accent e trilha). O _color_map é refeito logo ali embaixo.
        human_ids = self._lan_human_skin_ids()
        if human_ids:
            by_primary = {s["primary"]: s for s in SKINS}
            used_bot_ids: set = set()
            for bot in self.bots:
                cur = by_primary.get(tuple(bot.color))
                # Recolore se a cor é de humano OU se outro bot já está com ela.
                if cur is not None and (cur["id"] in human_ids or cur["id"] in used_bot_ids):
                    free = [s for s in SKINS if s["id"] not in human_ids and s["id"] not in used_bot_ids]
                    if free:
                        ns = free[0]
                        bot.color = ns["primary"]
                        bot.secondary = ns["secondary"]
                        bot.accent = ns["accent"]
                        bot.trail.color = ns["primary"]
                        used_bot_ids.add(ns["id"])
                        continue
                if cur is not None:
                    used_bot_ids.add(cur["id"])
        # Formato/bots vêm do host (servidor ou lobby do cliente) e valem pros
        # dois lados — sem isso host e cliente discordavam no nº de bots.
        src = self.lan_server if self.lan_server is not None else self.lan_client
        if src is not None:
            self.match_format = getattr(src, "format_key", self.match_format)
            self.bots_enabled = bool(getattr(src, "bots_enabled", True))
            self.total_slots = int(getattr(src, "total_slots", self.total_slots))
        self._trim_or_fill_bots()

    def _refresh_entity_palette(self, e) -> None:
        """Atualiza a cor da entidade no overlay/minimapa com a meta da rede.
        Antes cada lado sorteava a cor do bot localmente e ninguém
        sincronizava — host e cliente ficavam com cores trocadas pra sempre."""
        self._color_map[e.id] = e.color
        if self._world_overlay is None or e.id >= len(self._overlay_pal):
            self._init_render_caches()
            return
        col = e.color
        fc = (max(0, col[0] - 35), max(0, col[1] - 35), max(0, col[2] - 35), 255)
        self._overlay_pal[e.id] = np.uint32(self._world_overlay.map_rgb(fc) & 0xFFFFFFFF)
        ec = (max(0, col[0] - 30), max(0, col[1] - 30), max(0, col[2] - 30))
        self._eagle_pal[e.id] = np.uint32(self._eagle_surf.map_rgb(ec) & 0xFFFFFFFF)
        # Força repintar as células desse dono (a paleta mudou, o grid não).
        self.world._mark_dirty(0, 0, self.world.cols - 1, self.world.rows - 1)

    @staticmethod
    def _net_trail_points(points, cap: int = 600) -> list:
        """Pontos do rastro que vão no snapshot, sem amputar o começo.

        Antes era points[-120:]: amostrando a cada 3,5 px, o rastro que
        viajava tinha ~420 px no máximo; depois de ~2,7 s fora do
        território o cliente perdia o elo com a área conquistada e o
        rastro virava uma "cobrinha" solta. Agora vai o rastro inteiro,
        decimado com passo adaptativo se passar do teto (começo e fim
        sempre ficam; o passo só aumenta em rastro bem comprido)."""
        n = len(points)
        if n <= cap:
            chosen = points
        else:
            stride = -(-n // cap)  # arredonda pra cima
            chosen = points[::stride]
            if chosen[-1] is not points[-1]:
                chosen = chosen + [points[-1]]
        return [[round(px, 1), round(py, 1)] for px, py in chosen]

    def _lan_process_disconnects(self) -> None:
        assert self.lan_server is not None
        for cid in self.lan_server.pop_disconnected():
            if cid in self._lan_disconnected_cids:
                continue
            self._lan_disconnected_cids.add(cid)
            ent = self._lan_players.get(cid)
            if ent is None or ent.permanent_out:
                continue
            if ent.alive:
                # Desconectar é eliminação de verdade: o _eliminate anota
                # causa/morte e limpa a trilha; o território volta a ser
                # neutro. Antes o remoto ficava com território, trilha ativa
                # e deaths em zero. E não pode renascer: trava o permanent_out.
                self._freeze_score(ent)
                self.world.clear_owner(ent.id)
                self._eliminate(ent, None, "disconnect")
                ent.permanent_out = True
                ent.death_timer = 0.0
                self._push_notif(f"{ent.name} desconectou.", (255, 160, 80))
            else:
                # Desconectou durante a morte (esperando respawn): antes
                # a queda era ignorada porque ent.alive era False e o
                # personagem renascia zumbi, sem ninguém no controle.
                # Sem contar morte de novo (a que matou já contou): só
                # trava o respawn, limpa território/trilha e avisa.
                self._freeze_score(ent)
                self.world.clear_owner(ent.id)
                ent.permanent_out = True
                ent.death_timer = 0.0
                ent.death_reason = "disconnect"
                ent.trail.clear()
                ent.drawing = False
                ent.outside = False
                self._push_notif(f"{ent.name} desconectou.", (255, 160, 80))

    def _lan_host_apply_inputs(self) -> None:
        """Desconexões e viradas dos remotos, ANTES do movimento do frame
        (paridade com o handle_input do anfitrião, que roda antes também).
        Uma virada da fila por update: sequência rápida executa todas, em
        ordem, em vez de só a última sobrescrever as outras."""
        assert self.lan_server is not None
        self._lan_process_disconnects()

        for cid, ent in self._lan_players.items():
            if cid == 0:
                continue
            if self.lan_server.pop_client_return(cid) and ent.alive:
                ent.return_requested = True
            if not ent.alive:
                continue
            dx, dy = self.lan_server.pop_client_dir(cid)
            if dx != 0.0 or dy != 0.0:
                ent.direction = (dx, dy)

    def lan_host_heartbeat(self, dt: float, paused: bool = False) -> None:
        """Host pausado ou na contagem: continua transmitindo snapshot
        (~20 Hz). Sem isso o cliente ficava 5 s sem estado e caía por
        timeout de desconexão só porque o anfitrião pausou. Na contagem,
        o cliente já recebe o spawn de verdade em vez do sorteado local."""
        if self.lan_server is None:
            return
        self._lan_paused = bool(paused)
        self._lan_host_step(dt)

    def _lan_host_step(self, dt: float) -> None:
        """Host manda no jogo (~20 Hz, transmite sempre — é o heartbeat).
        Antes só mandava entidade com sig mudada, grade nunca, nome/cor/
        score nunca, o seq subia mesmo sem broadcast e só transmitia se
        algo mudasse. O cliente via uns pontinhos andando sobre um
        território congelado, com cor/nome/placar tudo errado.
        Agora vai grade em diff RLE (full na 1ª), meta, score, powerups,
        notificações, finished+winner_id — e o seq só anda no broadcast."""
        assert self.lan_server is not None
        # Desconexão que chegou no meio do frame também elimina aqui
        # (mundo pausado não: eliminação espera a retomada, igual ao resto).
        if not self._lan_paused:
            self._lan_process_disconnects()
        self._lan_sync_acc += dt
        if self._lan_sync_acc < 0.05:
            return
        self._lan_sync_acc = 0.0
        # Cliente perdeu diffs (pausa/engasgo): resync completo — grade
        # inteira E meta de todas as entidades, powerups e notificações.
        # Antes só a grade voltava: entidade que parou de mudar (morta,
        # pausada) nunca era reenviada e ficava apagada/velha na tela
        # do cliente, igual powerup/notificação do delta perdido.
        if self.lan_server.pop_resync_requested():
            self._lan_grid_full_sent = False
            self._lan_last_ents.clear()
            self._lan_meta_sent.clear()
            self._lan_last_pus = None
            self._lan_last_notifs = None
        self._join_pending_claim()  # grid consistente antes de montar o snapshot
        for e in self.entities:
            if getattr(e, "final_score_percent", None) is None:
                e.score_percent = self.world.ownership_percent(e.id)
            else:
                e.score_percent = e.final_score_percent

        if not self._lan_grid_full_sent:
            grid_patch = self.world.grid_full_patch()
            self.world.pop_net_dirty_bbox()
            self._lan_grid_full_sent = True
        else:
            grid_patch = self.world.grid_patch(self.world.pop_net_dirty_bbox())

        ents_state = []
        for e in self.entities:
            sig = (
                round(e.x, 1), round(e.y, 1),
                round(e.direction[0], 2), round(e.direction[1], 2),
                e.alive, e.permanent_out, e.lives, e.kills,
                e.shield_active, len(e.trail.points),
                round(e.score_percent, 1), e.cells_claimed_total,
                e.name, tuple(e.color), e.kind,
                tuple(sorted(self.pu_manager.active.keys())) if e is self.player
                else tuple(sorted(getattr(e, "bot_effects", {}) or {})),
                e.deaths, e.death_reason or "", e.last_killer_name,
                bool(getattr(e, "stored_return", False)),
                bool(getattr(e, "is_leader", False)),
            )
            if self._lan_last_ents.get(e.id) == sig and e.id in self._lan_meta_sent:
                continue
            self._lan_last_ents[e.id] = sig
            self._lan_meta_sent.add(e.id)
            ents_state.append({
                "id": e.id, "x": sig[0], "y": sig[1], "dx": sig[2], "dy": sig[3],
                "alive": e.alive, "permanent_out": e.permanent_out,
                "lives": e.lives, "kills": e.kills, "shield_active": e.shield_active,
                "score": sig[10], "cells": e.cells_claimed_total,
                "deaths": e.deaths, "death_reason": e.death_reason or "",
                "killer": e.last_killer_name,
                "name": e.name, "kind": e.kind, "fx": list(sig[15]),
                # campos opcionais novos: cliente velho ignora
                "ret": sig[19], "leader": sig[20],
                "color": list(e.color), "secondary": list(e.secondary),
                "trail": self._net_trail_points(e.trail.points),
            })

        pus_state = [
            {"kind": item.kind, "x": round(item.x, 1), "y": round(item.y, 1)}
            for item in self.pu_manager.items
        ]
        payload: Dict[str, Any] = {
            "type": "state",
            "seq": self._lan_seq,
            "entities": ents_state,
            "grid": grid_patch,
            "finished": self.finished,
            "paused": self._lan_paused,
            "won": self.won,
            "winner_id": self._winner_id,
            "end_reason": self.end_reason,
            # Powerups vão sempre: delta perdido apagava os itens da
            # tela do cliente até o próximo spawn/coletar mudar a lista.
            "powerups": pus_state,
        }
        self._lan_last_pus = pus_state
        notifs = tuple((n["text"], tuple(n["color"])) for n in self.notifications)
        if notifs != self._lan_last_notifs:
            self._lan_last_notifs = notifs
            payload["notifs"] = [{"text": t, "color": list(c)} for t, c in notifs]
        if self._lan_teleport_events:
            # Campo opcional: cliente velho ignora; o novo reproduz o
            # efeito de teletransporte do Retorno (saída/feixe/chegada).
            payload["teleports"] = self._lan_teleport_events
            self._lan_teleport_events = []
        if self._lan_combo_events:
            # Campo opcional: ativações/eventos de combo decididos no
            # host; o cliente reproduz partículas e o próprio banner.
            payload["combos"] = self._lan_combo_events
            self._lan_combo_events = []

        self._lan_seq += 1  # só anda quando tem broadcast (heartbeat conta)
        self.lan_server.broadcast(payload)

    def _apply_fx(self, ent, fx) -> None:
        """Aplica os efeitos ativos que vieram do host.
        Jogador local: espelha no pu_manager.active (é ele que manda em
        velocidade/tamanho/escudo/ímã/águia no cliente) e conta a coleta
        quando surge efeito novo. Nos outros: bot_effects + flags."""
        fx = set(fx or [])
        if ent is self.player:
            new = fx - self._lan_last_fx
            for kind in new:
                if kind in POWERUP_DEFS:
                    self.pu_manager.collected_counts[kind] = self.pu_manager.collected_counts.get(kind, 0) + 1
                    self.pu_manager.collect_version += 1
            self._lan_last_fx = fx
            for kind in list(self.pu_manager.active):
                if kind not in fx:
                    del self.pu_manager.active[kind]
            for kind in fx:
                if kind in POWERUP_DEFS and POWERUP_DEFS[kind]["duration"] > 0 \
                        and kind not in self.pu_manager.active:
                    self.pu_manager.active[kind] = ActiveEffect(kind, POWERUP_DEFS[kind]["duration"])
            ent.speed = PLAYER_SPEED * (2.0 if "SPEED" in fx else 1.0)
            ent.size_multiplier = self.pu_manager.size_multiplier
            ent.shield_active = "SHIELD" in fx
            ent.magnet_active = "MAGNET" in fx
            ent.turbo_active = "SPEED" in fx
            return
        effs = getattr(ent, "bot_effects", None)
        if effs is None:
            ent.bot_effects = effs = {}
        for kind in list(effs):
            if kind not in fx:
                del effs[kind]
        for kind in fx:
            if kind in POWERUP_DEFS and POWERUP_DEFS[kind]["duration"] > 0 and kind not in effs:
                effs[kind] = ActiveEffect(kind, POWERUP_DEFS[kind]["duration"])
        ent.size_multiplier = 2.0 if "SIZE_UP" in fx else 1.0
        ent.magnet_active = "MAGNET" in fx
        ent.turbo_active = "SPEED" in fx
        ent.speed = ent.base_speed * (2.0 if "SPEED" in fx else 1.0)

    def lan_frozen_step(self, dt: float, keys) -> None:
        """Cliente na contagem ou com a partida pausada: interpreta o
        teclado, manda a direção e aplica snapshot, mas ninguém se move.
        Sem isso o toque na contagem se perdia (update não roda nela) e,
        com o host pausado, o cliente ficava prevendo em cima de estado
        congelado até cair por timeout."""
        if self.lan_client is not None and not self.finished:
            self._lan_client_step(dt, keys, frozen=True)

    def _lan_client_step(self, dt: float, keys, frozen: bool = False) -> None:
        """Cliente: manda o input e aplica o snapshot que o host mandou.
        Antes o update() parava aqui, sem colisão/claim/score/powerups e
        sem grade — HUD em 0%, território congelado e a derrota nem chegava.
        Agora aplica grade, meta, trail, powerups, notificações e o fim."""
        assert self.lan_client is not None
        if not self.lan_client.connected:
            self._push_notif("Conexão perdida com o anfitrião.", (255, 90, 90))
            self._finish(won=False, end_reason="disconnect")
            return
        # Queda silenciosa: host parou sem fechar o socket (o SO_KEEPALIVE
        # padrão leva ~2 h). Ficou 5 s sem estado, a partida acaba por
        # desconexão, em vez de ficar prevendo em cima de estado congelado.
        # Vale mesmo sem primeiro snapshot: host que morre na largada
        # deixava o cliente esperando pra sempre (o relógio começa na
        # criação da sessão, ver note_session_started).
        if self.lan_client.last_state_age() > 5.0:
            self._push_notif("Conexão perdida com o anfitrião.", (255, 90, 90))
            self._finish(won=False, end_reason="disconnect")
            return

        frozen = frozen or self._lan_host_paused

        # Uma interpretação só de teclado: a direção que o handle_input
        # aplicou (buffer de toque + tecla do toque vencendo a segurada,
        # igualzinho ao anfitrião) é a que vai pro host, numerada pra
        # entrar na fila dele em ordem. Antes o envio tinha cadeia
        # própria com prioridade invertida entre eixos: segurar uma
        # horizontal e apertar uma vertical virava na predição e nunca
        # chegava ao host — e toque rápido solto antes da amostragem
        # sumia do mesmo jeito.
        self.player.handle_input(keys)
        if self.player.alive:
            dx = float(self.player.direction[0])
            dy = float(self.player.direction[1])
            if (dx, dy) != self._lan_last_dir:
                self._lan_last_dir = (dx, dy)
                self._lan_input_seq += 1
                self.lan_client.input_seq = self._lan_input_seq
                self.lan_client.send_input(dx, dy, seq=self._lan_input_seq)
        if getattr(self.player, "return_requested", False):
            self.player.return_requested = False
            if self.player.alive and not frozen:
                if self._return_blocked_at_home(self.player):
                    # Em casa o host nem consumiria: avisa aqui e não
                    # manda comando à toa.
                    self._show_return_popup(RETURN_POPUP_HOME_TEXT,
                                            RETURN_POPUP_HOME_SECONDS)
                else:
                    self._lan_input_seq += 1
                    self.lan_client.input_seq = self._lan_input_seq
                    self.lan_client.send_return(seq=self._lan_input_seq)

        # Predição local VIA resolve_motion (antes era x+=dir*speed na mão —
        # atravessava parede/contorno e divergia >18px a cada snapshot).
        # Deslizando na barreira vale a mesma conta do host (1,5×, ou
        # 6× a base no combo Deslize Turbo), senão a predição ficava
        # pra trás toda vez que encostava na borda.
        if self.player.alive and not frozen:
            if self.player.slide_sign != 0:
                if getattr(self.player, "turbo_active", False):
                    eff_speed = self.player.base_speed * DESLIZE_TURBO_MULT
                else:
                    eff_speed = self.player.speed * WALL_SLIDE_SPEED_MULT
            else:
                eff_speed = self.player.speed
            self.player.x, self.player.y, self.player.slide_sign = self.world.resolve_motion(
                self.player.x, self.player.y,
                self.player.direction[0] * eff_speed,
                self.player.direction[1] * eff_speed,
                dt, self.player.radius, self.player.slide_sign,
            )

        st = self.lan_client.pop_latest_state()
        if st is not None:
            seq = int(st.get("seq", -1))
            if seq >= self._lan_seq:  # joga fora pacote velho/duplicado; gap pode (heartbeat)
                # Gap de seq: estados do meio foram descartados e os diffs de grade
                # deles se perderam pra sempre — pede a grade completa pro host em
                # vez de ir divergindo calado.
                if self._lan_last_applied_seq >= 0 and seq > self._lan_last_applied_seq + 1:
                    self.lan_client.send_resync()
                # 1º snapshot: as posições locais são spawns aleatórios do próprio
                # cliente (a sessão nasce sem saber onde o host pôs cada um). Sem
                # snap, a correção aos poucos (35%/lerp) deixava a cabeça a centenas
                # de px do território inicial do host — área de spawn fora da tela
                # ("invisível") e cabeça longe do próprio rastro. No 1º estado,
                # posição = host, direto e sem rodeio.
                first_state = self._lan_last_applied_seq < 0
                self._lan_last_applied_seq = seq
                self._lan_seq = seq
                # Pausa do host vem no snapshot: congela predição e
                # interpolação aqui também, em vez de seguir andando
                # em cima de um mundo parado.
                host_paused = bool(st.get("paused", False))
                if host_paused and not self._lan_host_paused:
                    self._push_notif("Anfitrião pausou a partida.", (220, 230, 245))
                self._lan_host_paused = host_paused
                if st.get("grid"):
                    self.world.apply_grid_patch(st["grid"])
                by_id = {e.id: e for e in self.entities}
                for es in st.get("entities", []):
                    ent = by_id.get(es["id"])
                    if ent is None:
                        continue
                    tx, ty = float(es["x"]), float(es["y"])
                    if first_state:
                        ent.x, ent.y = tx, ty
                        ent._net_target = (tx, ty)
                        ent._net_ts = time.monotonic()
                        if ent is self.player:
                            # direção inicial também sincroniza: força o
                            # reenvio da direção aplicada no próximo passo
                            self._lan_last_dir = None
                        else:
                            ent.direction = (float(es["dx"]), float(es["dy"]))
                    elif ent is self.player:
                        dist = math.hypot(tx - ent.x, ty - ent.y)
                        if dist > 80.0:
                            # Respawn/teleporte do host: snap. A correção aos poucos
                            # fazia a cabeça "voar" pelo mapa, fora do território/
                            # rastro, até finalmente convergir. E força reenviar a
                            # direção atual: a de antes da morte não vale mais.
                            ent.x, ent.y = tx, ty
                            self._lan_last_dir = None
                            ent.x, ent.y = tx, ty
                        elif dist > 8.0:
                            # Correção mais firme (era >18 px / 35%): a cabeça
                            # predita ficava até ~23 px fora do rastro do host nas
                            # viradas. Andando em reta, a
                            # divergência fica em ~3 px, sem rubber-band.
                            ent.x += (tx - ent.x) * 0.5
                            ent.y += (ty - ent.y) * 0.5
                    else:
                        if math.hypot(tx - ent.x, ty - ent.y) > 160.0:
                            # Respawn/teleporte de remoto: snap, em vez de deslizar
                            # pelo mapa cortando o próprio rastro.
                            ent.x, ent.y = tx, ty
                        ent._net_target = (tx, ty)
                        ent._net_ts = time.monotonic()
                        ent.direction = (float(es["dx"]), float(es["dy"]))
                    ent.alive = bool(es["alive"])
                    ent.permanent_out = bool(es["permanent_out"])
                    ent.lives = int(es["lives"])
                    ent.kills = int(es["kills"])
                    # Mortes/causas vindas do host: sem elas o resumo pós-partida
                    # no cliente mostrava 0 mortes e causa nenhuma pra todo mundo.
                    if "deaths" in es:
                        ent.deaths = int(es["deaths"])
                    if "death_reason" in es:
                        ent.death_reason = es.get("death_reason") or None
                    if "killer" in es:
                        ent.last_killer_name = str(es.get("killer") or "")
                    ent.shield_active = bool(es["shield_active"])
                    if "ret" in es:
                        new_ret = bool(es["ret"])
                        if (ent is self.player and new_ret
                                and not getattr(ent, "stored_return", False)):
                            # Guardou (coleta ou recompensa): ensina a
                            # consumir, sem tráfego novo — o snapshot já
                            # dizia que ele guardou.
                            self._show_return_popup(
                                RETURN_POPUP_COLLECT_TEXT,
                                RETURN_POPUP_COLLECT_SECONDS)
                        ent.stored_return = new_ret
                    if "leader" in es:
                        ent.is_leader = bool(es["leader"])
                    ent.score_percent = float(es.get("score", ent.score_percent))
                    if ent.permanent_out:
                        ent.final_score_percent = min(
                            100.0, max(0.0, ent.score_percent))
                    ent.cells_claimed_total = int(es.get("cells", ent.cells_claimed_total))
                    self._apply_fx(ent, es.get("fx", []))
                    if es.get("kind") in ("human", "bot"):
                        ent.kind = es["kind"]
                    new_name = sanitize_nickname(es.get("name"), ent.name)
                    if new_name != ent.name:
                        ent.name = new_name
                        ent._tag_surf = None
                    new_color = tuple(es["color"]) if es.get("color") else ent.color
                    if new_color != ent.color:
                        ent.color = new_color
                        ent.secondary = tuple(es["secondary"]) if es.get("secondary") else ent.secondary
                        ent.trail.color = new_color
                        self._refresh_entity_palette(ent)
                    ent.trail.set_points(
                        [(float(p[0]), float(p[1])) for p in es.get("trail", [])]
                    )
                    ent.outside = ent.drawing = len(ent.trail.points) >= 2
                if first_state:
                    # A câmera já nasce sobre o spawn de verdade (o do host), com o
                    # território inicial aparecendo embaixo da cabeça.
                    self.camera.follow(self.player.x, self.player.y, lerp=1.0)
                if "powerups" in st:
                    self.pu_manager.items = [
                        PowerUpItem(p["kind"], float(p["x"]), float(p["y"]))
                        for p in st["powerups"] if p["kind"] in POWERUP_DEFS
                    ]
                for n in st.get("notifs", []):
                    txt = str(n["text"])
                    if not any(x["text"] == txt for x in self.notifications):
                        self.notifications.append(
                            {"text": txt, "color": tuple(n["color"]), "life": 2.5})
                for tp in st.get("teleports", []):
                    # Retorno usado no host (jogador, bot ou remoto):
                    # reproduz o teletransporte aqui também.
                    self.particles.emit_teleport(
                        float(tp["x1"]), float(tp["y1"]),
                        float(tp["x2"]), float(tp["y2"]),
                        POWERUP_DEFS[PU_RETURN]["color"])
                for cb in st.get("combos", []):
                    # Combo decidido no host: reproduz a assinatura
                    # visual. Ativação sustentada do próprio jogador
                    # já foi detectada localmente (banner não duplica);
                    # evento do próprio jogador anuncia aqui.
                    combo_id = cb.get("combo")
                    if combo_id not in COMBO_DEFS:
                        continue
                    is_self = int(cb.get("id", -1)) == self.player.id
                    if is_self and not cb.get("event"):
                        continue
                    color1, color2 = combo_colors(combo_id)
                    self.particles.emit_combo(
                        float(cb["x"]), float(cb["y"]), color1, color2,
                        radius=float(cb.get("r", 56.0)),
                        combo_id=combo_id)
                    if is_self:
                        self._show_combo_banner(combo_id)
                # Placar local batendo com a grade que chegou
                for e in self.entities:
                    if e.id not in {es["id"] for es in st.get("entities", [])} \
                            and getattr(e, "final_score_percent", None) is None:
                        e.score_percent = self.world.ownership_percent(e.id)
                if st.get("finished"):
                    self._finish(won=(st.get("winner_id") == self.player.id),
                                 winner_id=st.get("winner_id"),
                                 end_reason=str(st.get("end_reason") or ""))
                    return

        # Congelado (contagem ou host pausado): remoto não interpola nem
        # extrapola — o mundo do host tá parado, aqui para junto.
        if not frozen and not self._lan_host_paused:
            interp = min(1.0, dt * 16.0)
            now = time.monotonic()
            for ent in self.entities:
                if ent is not self.player and hasattr(ent, "_net_target"):
                    tx, ty = ent._net_target
                    # Extrapola o alvo pela idade do snapshot (teto de 0,1 s): sem
                    # isso o lerp puro deixava a cabeça ~10 px atrás do fim do
                    # rastro, cortando a esquina nas viradas (a tal da
                    # "cabeça torta" em relação ao rastro).
                    if ent.alive:
                        age = min(0.1, max(0.0, now - getattr(ent, "_net_ts", now)))
                        tx += ent.direction[0] * ent.speed * age
                        ty += ent.direction[1] * ent.speed * age
                    ent.x += (tx - ent.x) * interp
                    ent.y += (ty - ent.y) * interp

        # Timer dos efeitos do jogador local anda no cliente: o
        # pu_manager.update só roda no host/solo, então o HUD do cliente
        # mostrava o tempo congelado no valor da coleta. Expirar aqui é
        # só visual — quem manda no efeito continua sendo o host (fx).
        if not frozen and not self._lan_host_paused:
            for kind in [k for k, e in self.pu_manager.active.items()
                         if not e.update(dt)]:
                del self.pu_manager.active[kind]
        self.camera.follow(self.player.x, self.player.y, lerp=0.25)
        self.particles.update(dt)
        for n in self.notifications:
            n["life"] -= dt
        self.notifications = [n for n in self.notifications if n["life"] > 0]
        if not frozen and not self._lan_host_paused:
            # Pausado/contagem não come o tempo de leitura do pop-up.
            self._tick_return_popup(dt)
            self._tick_combo_banner(dt)
            self._tick_eagle_scale(dt)
            # Combos sustentados do jogador local: detectados aqui
            # (fx espelhado do host + predição da barreira).
            self._update_combos(dt, entities=[self.player],
                                local_only=True)
        if self.player_marker > 0.0:
            self.player_marker = max(0.0, self.player_marker - dt)

    def draw(self, surface: pygame.Surface,
             assets, paused: bool = False) -> None:
        # Antes o draw lia o _grid_np enquanto a thread do claim escrevia —
        # território piscando, pela metade. O join aqui fecha essa corrida.
        # Sem combate: o kill de captura fica pro próximo update.
        self._join_pending_claim(allow_combat=False)
        self._sync_render_caches()
        ox, oy = self.camera.offset()
        self._sync_gpu_frame_state(ox, oy)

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
            self._draw_combo_fx(surface, ox, oy)
            self._draw_player_marker(surface, self.player.x - ox, self.player.y - oy)

        if self.pu_manager.shield_active and not self.pu_manager.eagle_active:
            self._draw_shield_vfx(surface, ox, oy)

    def _sync_gpu_frame_state(self, ox: float, oy: float) -> None:
        """Alimenta a camada GPU com câmera/brilhos/vento do frame.
        Sem GPU ligada é um no-op barato (um getattr)."""
        gpu = self.gpu
        if gpu is None or not getattr(gpu, "enabled", False):
            return
        if self.pu_manager.eagle_active:
            scale, off_x, off_y = self._eagle_camera()
            gpu.set_camera((off_x, off_y), scale)
            # Vento forte só no combo Visão de Águia (zoom < 0,685);
            # Visão sozinha ganha uma vinheta leve.
            gpu.eagle_strength = (
                min(1.0, (0.70 - scale) / 0.15) if scale < 0.685
                else 0.25)
        else:
            gpu.set_camera((-ox, -oy), 1.0)
            gpu.eagle_strength = 0.0
        gpu.set_head_glows([
            (e.x, e.y, e.color, e.radius)
            for e in self.entities if e.alive
        ])
        deslize = "deslize_turbo" in getattr(
            self.player, "active_combos", set())
        gpu.speed_lines = 1.0 if deslize else max(
            0.0, gpu.speed_lines - 0.08)

    # Pedaços do draw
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
        # Só linha leve — nada de criar Surface do mapa inteiro (dava lag).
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
        """Zoom bem aberto, com o jogador sempre no meio da tela.
        Visão sozinha: 0,70. Combo Visão de Águia (com Turbo):
        0,55 — a transição é suave (_tick_eagle_scale)."""
        scale = self._eagle_scale
        view_w = SCREEN_WIDTH / scale
        view_h = SCREEN_HEIGHT / scale
        cam_x = self.player.x - view_w / 2.0
        cam_y = self.player.y - view_h / 2.0
        return scale, -cam_x * scale, -cam_y * scale

    def _draw_void(self, surface: pygame.Surface, ox: float, oy: float) -> None:
        # O void já sai junto com o _world_overlay no _draw_territory (um pass só)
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
                # O rastro vai até o centro da cabeça: o último ponto
                # amostrado/da rede fica atrás dela e o rastro parecia
                # desconectado da cabeça.
                trail_pts = list(e.trail.points)
                if e.alive:
                    trail_pts.append((e.x, e.y))
                pts = [
                    (int(p[0] * scale + off_x), int(p[1] * scale + off_y))
                    for p in trail_pts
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
        # Vinheta de vento do combo Visão de Águia: bordas escurecidas
        # em ciano com riscos de velocidade, força proporcional ao
        # quanto o zoom já abriu além dos 0,70 da Visão sozinha.
        if scale < 0.685:
            strength = min(1.0, (0.70 - scale) / 0.15)
            if self._vignette_surf is None:
                vig = pygame.Surface(
                    (SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
                for i in range(46):
                    alpha = int(150 * (1.0 - i / 46.0) ** 2)
                    pygame.draw.rect(
                        vig, (6, 26, 40, alpha),
                        (i, i, SCREEN_WIDTH - 2 * i,
                         SCREEN_HEIGHT - 2 * i), 1)
                rng = random.Random(42)
                for _ in range(26):
                    y = rng.randrange(SCREEN_HEIGHT)
                    x = rng.choice((rng.randrange(0, 190),
                                    rng.randrange(SCREEN_WIDTH - 190,
                                                  SCREEN_WIDTH)))
                    ln = rng.randrange(46, 130)
                    pygame.draw.line(
                        vig, (160, 230, 255, rng.randrange(50, 130)),
                        (x, y), (x + ln, y), 2)
                self._vignette_surf = vig
            self._vignette_surf.set_alpha(int(255 * strength))
            surface.blit(self._vignette_surf, (0, 0))

    def _draw_combo_fx(self, surface: pygame.Surface,
                       ox: float, oy: float) -> None:
        """Efeitos contínuos dos combos sustentados, por cima do
        mundo: pós-imagens e linhas de velocidade do Deslize Turbo,
        anéis de atração do Campo Gravitacional e anel ciano do
        Aríete armado (Escudo+Turbo)."""
        # Pós-imagens do Deslize Turbo (círculos desbotando atrás)
        for gx, gy, gr, gcolor, life, life_max in self._ghosts:
            sx, sy = int(gx - ox), int(gy - oy)
            if sx < -40 or sx > SCREEN_WIDTH + 40 or \
                    sy < -40 or sy > SCREEN_HEIGHT + 40:
                continue
            frac = max(0.0, life / life_max)
            ghost = pygame.Surface((gr * 2 + 2, gr * 2 + 2),
                                   pygame.SRCALPHA)
            pygame.draw.circle(
                ghost, (*gcolor, int(120 * frac)),
                (gr + 1, gr + 1), max(2, int(gr * (0.6 + 0.4 * frac))))
            surface.blit(ghost, (sx - gr - 1, sy - gr - 1))
        t = pygame.time.get_ticks() / 1000.0
        for e in self.entities:
            if not e.alive:
                continue
            combos = getattr(e, "active_combos", set())
            if not combos:
                # Cliente: remoto não tem active_combos local — deriva
                # dos flags espelhados do host.
                kinds = self._entity_kinds(e)
                combos = set()
                if PU_MAGNET in kinds and PU_SIZE_UP in kinds:
                    combos.add("campo_gravitacional")
                if PU_SHIELD in kinds and PU_SPEED in kinds:
                    combos.add("ariete")
            if not combos:
                continue
            sx, sy = int(e.x - ox), int(e.y - oy)
            if sx < -120 or sx > SCREEN_WIDTH + 120 or \
                    sy < -120 or sy > SCREEN_HEIGHT + 120:
                continue
            if "campo_gravitacional" in combos:
                c1, c2 = combo_colors("campo_gravitacional")
                pulse = 0.5 + 0.5 * math.sin(t * 6.0)
                pygame.draw.circle(
                    surface, c1, (sx, sy),
                    int(52 + 10 * pulse), 2)
                pygame.draw.circle(
                    surface, c2, (sx, sy),
                    int(38 + 7 * (1.0 - pulse)), 2)
            if "ariete" in combos:
                c_turbo = POWERUP_DEFS[PU_SPEED]["color"]
                pygame.draw.circle(
                    surface, c_turbo, (sx, sy), e.radius + 16, 2)
            if "deslize_turbo" in combos:
                # Linhas de velocidade atrás da cabeça, nas cores do
                # Turbo e da barreira.
                dx, dy = e.direction
                norm = math.hypot(dx, dy) or 1.0
                dx, dy = dx / norm, dy / norm
                px, py = -dy, dx
                c1, c2 = combo_colors("deslize_turbo")
                for i, off in enumerate((-14, -7, 0, 7, 14)):
                    ln = 54 - abs(off) * 2
                    x1 = sx - dx * (e.radius + 6) + px * off
                    y1 = sy - dy * (e.radius + 6) + py * off
                    pygame.draw.line(
                        surface, c1 if i % 2 else c2,
                        (int(x1), int(y1)),
                        (int(x1 - dx * ln), int(y1 - dy * ln)), 3)

    def _draw_player_marker(self, surface: pygame.Surface,
                            sx: float, sy: float) -> None:
        """Círculo piscando e setinha no jogador humano, por no máximo 2 segundos."""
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
