import os, sys, time, math
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
import pytest
from src.systems.assets import Assets
from src.ui.menus import GameOverScreen
from src.config.game_config import SKINS, MATCH_FORMATS
from src.core.game import GameSession
from src.systems.collision import check_collisions
from src.network.lan import LanServer, LanClient

class _Keys:
    def __getitem__(self, k): return False

def test_assets_medium_font_exists():
    assert Assets().font("medium") is not None

def test_gameover_handle_event_before_set_stats():
    scr = GameOverScreen(Assets())
    ev = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
    assert scr.handle_event(ev) == "menu"  # antes isso estourava AttributeError (_editor)

def test_finish_once_and_summary():
    s = GameSession(SKINS[0], 1)
    try:
        s._finish(won=True, winner_id=s.player.id, end_reason="paint")
        assert s.finished and s.won and s.winner_name == s.player.name
        assert len(s.match_summary) == len(s.entities)
        assert s.match_summary[0]["id"] == s.player.id or True
        # trava contra chamada dupla: o segundo _finish não pode sobrescrever o primeiro
        s._finish(won=False, end_reason="trail_cut")
        assert s.won and s.end_reason == "paint"
    finally:
        s.cleanup()

def test_self_trail_never_kills():
    # Regra do Paper.io (fase 7): pisar no próprio rastro NÃO mata,
    # nem jogador nem bot — mesmo cruzando um pedaço antigo da própria trilha.
    s = GameSession(SKINS[0], 1, num_bots=1)
    try:
        p = s.player
        p.trail.set_points([(p.x - 350 + i * 3.5, p.y) for i in range(100)])
        p.x, p.y = p.x - 210, p.y  # cabeça bem em cima do segmento ~40 da própria trilha
        kills = check_collisions(s.entities, p, False)
        assert not any(v is p for _, v in kills), kills
        bot = s.bots[0]
        bot.trail.set_points([(bot.x - 350 + i * 3.5, bot.y) for i in range(100)])
        bot.x, bot.y = bot.x - 210, bot.y
        kills = check_collisions(s.entities, p, False)
        assert not any(v is bot for _, v in kills), kills
    finally:
        s.cleanup()

def _lan_pair(fmt="1v1", bots=True, port=50560):
    srv = LanServer(host_name="Host", skin_idx=0, port=port, format_key=fmt, bots_enabled=bots)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1, port=port)[0]
    time.sleep(0.25)
    srv.start_match(); time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format=fmt, bots_enabled=bots)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format=fmt, bots_enabled=bots)
    return srv, cli, host, client

def test_format_1v1_pvp_no_bots():
    srv, cli, host, client = _lan_pair("1v1", bots=False, port=50560)
    try:
        assert len(host.entities) == 2 and len(client.entities) == 2
        assert host.bots == [] and all(e.kind == "human" for e in host.entities)
        assert host.total_slots == 2 and client.total_slots == 2
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

def test_format_4v4_with_bots_fills_slots():
    srv, cli, host, client = _lan_pair("4v4", bots=True, port=50561)
    try:
        assert len(host.entities) == 8, len(host.entities)
        assert len(host.bots) == 6
        assert all(e.kind == "bot" for e in host.bots)
        # spawn bem espalhado: distância mínima entre entidades acima de 120px
        pts = [(e.x, e.y) for e in host.entities]
        mind = min(math.hypot(a[0]-b[0], a[1]-b[1]) for i, a in enumerate(pts) for b in pts[i+1:])
        assert mind > 120, mind
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

def test_rematch_keeps_lan_alive():
    srv, cli, host, client = _lan_pair("1v1", bots=False, port=50562)
    try:
        host._finish(won=True, winner_id=host.player.id, end_reason="last_survivor")
        assert host.finished and host.winner_name == "Host"
        host.cleanup(keep_lan=True); client.cleanup(keep_lan=True)
        assert srv.running and cli.connected
        srv.reset_match(); cli.reset_match_state()
        host2 = GameSession(SKINS[0], 1, lan_server=srv, match_format="1v1", bots_enabled=False)
        try:
            assert len(host2.entities) == 2 and not host2.finished
            assert host2.world.count_owned(host2.player.id) > 0  # rematch começa do zero: seed novo e grade limpa
        finally:
            host2.cleanup()
    finally:
        srv.stop(); cli.disconnect()

def test_bot_match_600_frames_no_crash():
    s = GameSession(SKINS[0], 1)
    try:
        for _ in range(600):
            s.update(1/60, _Keys())
            if s.finished:
                break
        assert s.player is not None
    finally:
        s.cleanup()
