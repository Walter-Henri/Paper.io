import os, sys, time, random, math
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import SKINS, STARTING_LIVES
from src.core.game import GameSession
from src.network.lan import LanServer, LanClient
from src.systems.powerups import (
    PowerUpItem, PowerUpManager, POWERUP_DEFS, PU_RETURN, SPAWN_WEIGHTS,
)


class _Keys:
    def __getitem__(self, k):
        return False


def _session(num_bots=0):
    return GameSession(SKINS[0], 1, num_bots=num_bots)


def _open_trail(s, e, size=180):
    """Rastro retangular aberto a partir da borda do território."""
    x0, y0 = e.x + 42, e.y
    pts = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size),
           (x0 + size // 2, y0 + size)]
    # densifica pra passar do MIN_CLAIM_POINTS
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


def test_return_collect_stores_and_does_not_stack():
    s = _session()
    try:
        s.pu_manager.items = [PowerUpItem(PU_RETURN, s.player.x, s.player.y)]
        s.update(1 / 60, _Keys())
        assert s.player.stored_return is True
        assert PU_RETURN not in s.pu_manager.active  # guardado, não ativo
        # segundo Retorno com um guardado: fica no chão
        item2 = PowerUpItem(PU_RETURN, s.player.x, s.player.y)
        s.pu_manager.items = [item2]
        s.update(1 / 60, _Keys())
        assert item2 in s.pu_manager.items
    finally:
        s.cleanup()


def test_return_activation_closes_claim_and_lands_home():
    s = _session()
    try:
        before = s.world.count_owned(s.player.id)
        _open_trail(s, s.player)
        s.player.stored_return = True
        s.player.handle_keydown(pygame.K_SPACE)
        assert s.player.return_requested is True
        s.update(1 / 60, _Keys())
        assert s.player.stored_return is False
        assert s.world.count_owned(s.player.id) > before
        assert s.world.is_own_territory(s.player.x, s.player.y, s.player.id)
        assert len(s.player.trail.points) == 0
    finally:
        s.cleanup()


def test_return_not_consumed_inside_territory():
    s = _session()
    try:
        s.player.stored_return = True
        assert s.world.is_own_territory(s.player.x, s.player.y, s.player.id)
        s.player.handle_keydown(pygame.K_SPACE)
        s.update(1 / 60, _Keys())
        assert s.player.stored_return is True  # clique errado não pune
    finally:
        s.cleanup()


def test_return_does_not_save_decided_death():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        _open_trail(s, s.player)
        s.player.stored_return = True
        # bot já em cima do rastro: morte decidida neste tick
        mx, my = s.player.trail.points[10]
        bot.x, bot.y = mx, my
        bot.direction = (1, 0)
        s.player.handle_keydown(pygame.K_SPACE)
        s.update(1 / 60, _Keys())
        assert s.player.alive is False
        assert s.player.stored_return is False  # perdeu ao morrer
    finally:
        s.cleanup()


def test_return_spawn_is_rare_and_single_on_ground():
    assert SPAWN_WEIGHTS[PU_RETURN] < min(
        w for k, w in SPAWN_WEIGHTS.items() if k != PU_RETURN)
    random.seed(7)
    mgr = PowerUpManager(4584, 4584)
    kinds = []
    for _ in range(600):
        mgr.items = []
        if mgr._try_spawn(None):
            kinds.append(mgr.items[0].kind)
    frac = kinds.count(PU_RETURN) / max(1, len(kinds))
    assert frac < 0.08, frac
    # teto de 1 no chão
    mgr.items = [PowerUpItem(PU_RETURN, 500, 500)]
    for _ in range(200):
        mgr._try_spawn(None)
        assert sum(1 for it in mgr.items if it.kind == PU_RETURN) <= 1


def test_bot_uses_return_under_threat():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        _open_trail(s, bot)
        bot.stored_return = True
        bot._think_timer = 0.0
        # jogador colado no rastro do bot = ameaça
        mx, my = bot.trail.points[10]
        s.player.x, s.player.y = mx + 30, my
        bot.update_ai(0.016, s.world, s.entities, powerup_items=[])
        assert bot.return_requested is True
    finally:
        s.cleanup()


def _give_cells(s, e, n):
    cx, cy = s.world.world_to_cell(e.x, e.y)
    side = int(math.ceil(math.sqrt(n)))
    for gy in range(cy, cy + side):
        for gx in range(cx, cx + side):
            s.world.set_owner_cell(gx, gy, e.id)


def test_leader_crown_rules():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        _give_cells(s, s.player, 1600)
        s._match_time = 5.0
        s._update_leader()
        assert s.leader_id is None  # cedo demais
        s._match_time = 11.0
        s._update_leader()
        assert s.leader_id == s.player.id and s.player.is_leader
        assert not bot.is_leader
        # empate de verdade: sem coroa
        _give_cells(s, bot, 1600)
        # iguala contagens limpando o excesso do jogador
        while s.world.count_owned(s.player.id) > s.world.count_owned(bot.id):
            cx, cy = s.world.world_to_cell(s.player.x, s.player.y)
            s.world.set_owner_cell(cx, cy, 0)
            break
        s.world.clear_owner(s.player.id)
        s.world.clear_owner(bot.id)
        _give_cells(s, s.player, 900)
        _give_cells(s, bot, 900)
        s._update_leader()
        assert s.leader_id is None
    finally:
        s.cleanup()


def test_bounty_reward_item_and_life():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        bot.is_leader = True
        s.leader_id = bot.id
        s.player.lives = STARTING_LIVES - 1
        random.seed(3)
        s._eliminate(bot, s.player, "trail_cut")
        assert s.last_bounty is not None
        killer_id, kind, life_up = s.last_bounty
        assert killer_id == s.player.id and kind in POWERUP_DEFS
        assert life_up is True and s.player.lives == STARTING_LIVES
        assert (s.player.stored_return or kind in s.pu_manager.active
                or kind == "BOMB")
        assert any("Recompensa pelo líder" in n["text"]
                   for n in s.notifications)
    finally:
        s.cleanup()


def test_no_bounty_for_non_leader():
    s = _session(num_bots=1)
    try:
        s._eliminate(s.bots[0], s.player, "trail_cut")
        assert s.last_bounty is None
    finally:
        s.cleanup()


def test_return_and_crown_draw_smoke():
    s = _session(num_bots=1)
    try:
        surf = pygame.Surface((1280, 720))
        item = PowerUpItem(PU_RETURN, 100, 100)
        item.draw(surf, 0, 0)
        s.player.is_leader = True
        s.player.draw(surf, (s.player.x - 640, s.player.y - 360))
        font = pygame.font.Font(None, 18)
        s.pu_manager.draw_hud(surf, font, font, 1280, 720,
                              stored_return=True)
    finally:
        s.cleanup()


def test_lan_return_and_leader_sync():
    srv = LanServer(host_name="Host", skin_idx=0, port=50581,
                    format_key="1v1", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1,
                       port=50581)[0]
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
        start = _open_trail(host, remote)
        remote.stored_return = True
        host._match_time = 11.0
        # células longe do rastro pra coroar sem pintar por cima dele
        hcx, hcy = host.world.world_to_cell(host.player.x, host.player.y)
        for gy in range(hcy - 20, hcy + 20):
            for gx in range(hcx - 20, hcx + 20):
                host.world.set_owner_cell(gx, gy, remote.id)
        for _ in range(5):
            host.update(1 / 60, _Keys())
        assert remote.is_leader
        for _ in range(10):
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.03)
        assert client.player.stored_return is True
        assert client.player.is_leader is True
        # cliente aperta Espaço: host executa, teleporte sincroniza
        client.player.handle_keydown(pygame.K_SPACE)
        for _ in range(8):
            client._lan_client_step(0.016, _Keys())
            host.update(1 / 60, _Keys())
            time.sleep(0.03)
        assert remote.stored_return is False
        assert math.hypot(remote.x - start[0], remote.y - start[1]) < 90
        for _ in range(10):
            host.update(1 / 60, _Keys())
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.03)
        assert client.player.stored_return is False
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()
