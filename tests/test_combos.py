"""Combos entre itens (1.8.0): os 8 combos, banner uma vez por
ativação, balanceamento do Aríete e reprodução no cliente LAN."""
import os, sys, time, math
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import SKINS, PLAYER_SPEED
from src.core.game import GameSession
from src.network.lan import LanServer, LanClient
from src.systems.collision import check_collisions
from src.systems.powerups import (
    PowerUpItem, PowerUpManager, ActiveEffect, COMBO_DEFS,
    PU_SIZE_UP, PU_SPEED, PU_BOMB, PU_SHIELD, PU_EAGLE, PU_MAGNET,
)


class _Keys:
    def __getitem__(self, k):
        return False


def _session(num_bots=0):
    s = GameSession(SKINS[0], 1, num_bots=num_bots)
    s.pu_manager.items = []
    return s


def _banner_texts(s):
    texts = []
    if s.combo_banner:
        texts.append(s.combo_banner["text"])
    texts += [f"COMBO: {COMBO_DEFS[c]['name']}"
              for c in s._combo_banner_queue]
    return texts


def _open_trail(s, e, size=180):
    x0, y0 = e.x + 42, e.y
    pts = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size),
           (x0 + size // 2, y0 + size)]
    dense = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        for i in range(8):
            dense.append((ax + (bx - ax) * i / 8, ay + (by - ay) * i / 8))
    dense.append(pts[-1])
    e.trail.set_points(dense)
    e.trail.active = True
    e.outside = True
    e.drawing = True
    e.x, e.y = pts[-1]
    return pts[0]


def test_combo_defs_cover_the_eight():
    assert set(COMBO_DEFS) == {
        "bomba_colossal", "deslize_turbo", "campo_gravitacional",
        "vortice", "ancora_blindada", "implosao", "visao_aguia",
        "ariete",
    }


def test_bomba_colossal_doubles_radius_and_announces():
    s = _session()
    try:
        px, py = s.player.x, s.player.y
        # célula a 150 px: fora do raio normal (90), dentro do colossal
        far_x, far_y = px + 150, py
        assert not s.world.is_own_territory(far_x, far_y, s.player.id)
        s.pu_manager.items = [PowerUpItem(PU_SIZE_UP, px, py),
                              PowerUpItem(PU_BOMB, px, py)]
        s.update(1 / 60, _Keys())
        assert s.world.is_own_territory(far_x, far_y, s.player.id)
        assert "COMBO: Bomba Colossal" in _banner_texts(s)
        assert s.pu_manager.bomb_anims[-1]["color2"] is not None
        assert s.pu_manager.bomb_anims[-1]["radius"] == 180.0
    finally:
        s.cleanup()


def test_deslize_turbo_is_six_times_base_speed():
    s = _session(num_bots=1)  # sem bot a partida "acaba" no 1o frame
    s.bots[0].x, s.bots[0].y = 400, 400
    try:
        p = s.player
        p.direction = (1, 0)
        # sem Turbo, deslizando: 1,5× a velocidade atual
        p.slide_sign = 1
        x0 = p.x
        s.update(0.1, _Keys())
        plain = p.x - x0
        assert abs(plain - PLAYER_SPEED * 1.5 * 0.1) < 2.0, plain
        # com Turbo: combo dobra o boost da barreira = 6× a base
        s.pu_manager.active[PU_SPEED] = ActiveEffect(PU_SPEED, 3.0)
        p.slide_sign = 1
        x0 = p.x
        s.update(0.1, _Keys())
        combo = p.x - x0
        assert abs(combo - PLAYER_SPEED * 6.0 * 0.1) < 2.0, combo
        # longe da barreira o resolve_motion zera o slide_sign; na
        # borda de verdade ele fica != 0 e o combo liga/anuncia
        p.slide_sign = 1
        s._update_combos(0.016)
        assert "deslize_turbo" in p.active_combos
        assert "COMBO: Deslize Turbo" in _banner_texts(s)
    finally:
        s.cleanup()


def test_campo_gravitacional_doubles_magnet_range():
    mgr = PowerUpManager(4584, 4584)
    mgr._apply(PU_MAGNET, 1000, 1000, None)
    item = PowerUpItem(PU_SHIELD, 1400, 1000)  # 400 px: fora dos 240
    mgr.items = [item]
    mgr.update(0.1, 1000, 1000, 11, False, player_alive=True)
    assert item.x == 1400  # ímã sozinho não alcança
    mgr._apply(PU_SIZE_UP, 1000, 1000, None)
    mgr.update(0.1, 1000, 1000, 22, False, player_alive=True)
    assert item.x < 1400  # Campo Gravitacional: alcance 480


def test_vortice_pulls_much_faster():
    def pulled(turbo):
        mgr = PowerUpManager(4584, 4584)
        mgr._apply(PU_MAGNET, 1000, 1000, None)
        if turbo:
            mgr._apply(PU_SPEED, 1000, 1000, None)
        item = PowerUpItem(PU_SHIELD, 1200, 1000)
        mgr.items = [item]
        mgr.update(0.1, 1000, 1000, 11, False, player_alive=True)
        return 1200 - item.x
    assert pulled(True) > pulled(False) * 2.0


def test_implosao_pulls_items_then_explodes():
    s = _session()
    try:
        px, py = s.player.x, s.player.y
        far = PowerUpItem(PU_SHIELD, px + 250, py)
        s.pu_manager.items = [PowerUpItem(PU_MAGNET, px, py),
                              PowerUpItem(PU_BOMB, px, py), far]
        s.update(1 / 60, _Keys())
        # item puxado pro centro e continua coletável no chão
        assert far in s.pu_manager.items
        assert far.x < px + 250 - 100
        assert "COMBO: Implosão" in _banner_texts(s)
    finally:
        s.cleanup()


def test_ancora_blindada_pushes_enemies_on_landing():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        start = _open_trail(s, s.player)
        s.pu_manager.active[PU_SHIELD] = ActiveEffect(PU_SHIELD, 3.0)
        s.player.stored_return = True
        # a oeste do pouso: fora do poligono do claim (sem captura),
        # dentro do raio da onda de choque
        bot.x, bot.y = start[0] - 100, start[1]
        bot.direction = (1, 0)
        before = math.hypot(bot.x - start[0], bot.y - start[1])
        s.player.handle_keydown(pygame.K_SPACE)
        s.update(1 / 60, _Keys())
        after = math.hypot(bot.x - start[0], bot.y - start[1])
        assert bot.alive  # empurrão não mata
        assert after > before + 25, (before, after)
        assert "COMBO: Âncora Blindada" in _banner_texts(s)
    finally:
        s.cleanup()


def test_visao_aguia_opens_zoom_and_returns_smoothly():
    s = _session()
    try:
        s.pu_manager.items = [PowerUpItem(PU_EAGLE, s.player.x, s.player.y),
                              PowerUpItem(PU_SPEED, s.player.x, s.player.y)]
        s.update(1 / 60, _Keys())
        assert "visao_aguia" in s.player.active_combos
        assert "COMBO: Visão de Águia" in _banner_texts(s)
        for _ in range(30):
            s._tick_eagle_scale(1 / 30)
        assert s._eagle_scale < 0.58
        del s.pu_manager.active[PU_SPEED]
        for _ in range(30):
            s._tick_eagle_scale(1 / 30)
        assert s._eagle_scale > 0.68  # volta suave pros 0,70
    finally:
        s.cleanup()


def test_ariete_pierces_shield_and_pays_half_then_full():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        # rastro do bot com escudo; jogador de Escudo+Turbo em cima dele
        bx, by = bot.x, bot.y
        bot.trail.set_points([(bx, by), (bx + 200, by)])
        bot.trail.active = True
        bot.outside = True
        bot.drawing = True
        bot.x, bot.y = bx + 300, by  # cabeca longe, rastro exposto
        bot.direction = (1, 0)
        bot.shield_active = True
        bot.bot_effects = {PU_SHIELD: ActiveEffect(PU_SHIELD, 3.0)}
        s.player.x, s.player.y = bx + 100, by
        s.player.direction = (0, 1)
        s.pu_manager.active[PU_SHIELD] = ActiveEffect(PU_SHIELD, 3.0)
        s.pu_manager.active[PU_SPEED] = ActiveEffect(PU_SPEED, 3.0)
        lives_before = bot.lives
        s.update(1 / 60, _Keys())
        assert bot.lives == lives_before - 1  # atravessou o escudo
        # preço: metade do tempo restante do escudo do cortador
        left = s.pu_manager.active[PU_SHIELD].seconds_left
        assert 1.2 < left < 1.6, left
        assert "COMBO: Aríete" in _banner_texts(s)
        # segundo corte na mesma ativação consome o escudo inteiro
        s._apply_ram_cost(s.player)
        assert PU_SHIELD not in s.pu_manager.active
        assert s.player.shield_active is False
    finally:
        s.cleanup()


def test_ariete_without_turbo_shield_still_blocks():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        bx, by = bot.x, bot.y
        bot.trail.set_points([(bx, by), (bx + 200, by)])
        bot.trail.active = True
        bot.shield_active = True
        s.player.x, s.player.y = bx + 100, by
        s.player.shield_active = True  # escudo sem turbo: sem Aríete
        s.player.turbo_active = False
        ram = []
        kills = check_collisions(s.entities, s.player, True,
                                 ram_hits_out=ram)
        assert kills == [] and ram == []
    finally:
        s.cleanup()


def test_banner_once_per_activation():
    s = _session(num_bots=1)
    s.bots[0].x, s.bots[0].y = 400, 400
    try:
        shown = []
        orig = s._show_combo_banner
        s._show_combo_banner = lambda cid: (shown.append(cid), orig(cid))
        s.pu_manager.items = [PowerUpItem(PU_MAGNET, s.player.x, s.player.y),
                              PowerUpItem(PU_SIZE_UP, s.player.x, s.player.y)]
        for _ in range(15):
            s.update(1 / 60, _Keys())
        assert shown.count("campo_gravitacional") == 1
        # desliga e religa: anuncia de novo (nova ativação)
        del s.pu_manager.active[PU_SIZE_UP]
        s.update(1 / 60, _Keys())
        s.pu_manager.active[PU_SIZE_UP] = ActiveEffect(PU_SIZE_UP, 4.0)
        s.combo_banner = None
        s._combo_banner_queue.clear()
        s.update(1 / 60, _Keys())
        assert shown.count("campo_gravitacional") == 2
    finally:
        s.cleanup()


def test_bot_activates_combo_without_banner():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        s.pu_manager.items = [PowerUpItem(PU_MAGNET, bot.x, bot.y)]
        s.update(1 / 60, _Keys())
        s.pu_manager.items = [PowerUpItem(PU_SIZE_UP, bot.x, bot.y)]
        s.update(1 / 60, _Keys())
        assert "campo_gravitacional" in bot.active_combos
        assert s.combo_banner is None  # banner é só do jogador local
    finally:
        s.cleanup()


def test_lan_combo_event_reproduced_on_client():
    srv = LanServer(host_name="Host", skin_idx=0, port=50583,
                    format_key="1v1", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1,
                       port=50583)[0]
    time.sleep(0.25)
    srv.start_match()
    time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format="1v1",
                       bots_enabled=False)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format="1v1",
                         bots_enabled=False)
    try:
        remote = [e for e in host.entities
                  if e.kind == "human" and e is not host.player][0]
        # remoto (jogador do cliente) pega Expansão e depois a Bomba:
        # Bomba Colossal decidida no host, banner reproduzido no cliente
        host.pu_manager.items = [PowerUpItem(PU_SIZE_UP, remote.x, remote.y)]
        for _ in range(4):
            host.update(1 / 60, _Keys())
        host.pu_manager.items = [PowerUpItem(PU_BOMB, remote.x, remote.y)]
        # cliente andando junto: snapshot novo sobrescreve o anterior
        # (mesmo padrao dos teletransportes), entao ele precisa
        # consumir o estado que carrega o evento de combo
        for _ in range(14):
            host.update(1 / 60, _Keys())
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.03)
        assert "COMBO: Bomba Colossal" in _banner_texts(client)
        assert len(client.particles.particles) > 0
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()
