"""Regressão daquele bug de "jogador sempre morrendo" (fase 5).

O problema: check_collisions() olhava a auto-trilha do ponto 22 até o FIM dela.
Só que a cabeça está sempre em cima do último pedaço que acabou de desenhar
(amostra a cada ~3.5 px) — com 24 pontos, morria andando reto, sem cruzar
nada, a cada ~106 frames, até gastar as 4 vidas (valia no solo e no LAN).
Antes do conserto foi medido: 68 mortes self_trail em 7200 frames.
"""
import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import SKINS
from src.core.game import GameSession
from src.network.lan import LanServer, LanClient
from src.systems.collision import check_collisions

class _Keys:
    def __getitem__(self, k): return False

def _count_deaths(session, frames):
    reasons = []
    orig = GameSession._eliminate
    def spy(self, victim, killer, reason, direct_transfer_to=None):
        reasons.append(reason)
        return orig(self, victim, killer, reason, direct_transfer_to)
    GameSession._eliminate = spy
    try:
        for _ in range(frames):
            if session.finished:
                break
            session.update(1 / 60, _Keys())
    finally:
        GameSession._eliminate = orig
    return reasons

def test_player_survives_straight_line_600_frames():
    # Sem apertar nada, o jogador segue reto e a trilha fica exposta:
    # um bot pode cortar ela (trail_cut é regra do Paper.io, tá valendo).
    # O bug era outro: self_trail matando em linha reta, sem cruzar nada.
    s = GameSession(SKINS[0], 1)
    try:
        reasons = _count_deaths(s, 600)
        assert "self_trail" not in reasons, reasons
        assert s.end_reason != "self_trail"
        assert not any(b.permanent_out for b in s.bots)
    finally:
        s.cleanup()

def test_no_self_trail_deaths_in_60_seconds():
    s = GameSession(SKINS[0], 1)
    try:
        reasons = _count_deaths(s, 3600)
        assert "self_trail" not in reasons, reasons
    finally:
        s.cleanup()

def test_head_at_trail_end_does_not_die():
    s = GameSession(SKINS[0], 1)
    try:
        p = s.player
        p.trail.set_points([(p.x + i * 3.5, p.y) for i in range(100)])
        p.x, p.y = p.x + 99 * 3.5, p.y  # cabeça bem no fim da própria trilha
        kills = check_collisions(s.entities, p, False)
        assert not any(v is p for _, v in kills), kills
    finally:
        s.cleanup()

def test_stuck_head_on_bunched_trail_does_not_die():
    s = GameSession(SKINS[0], 1)
    try:
        p = s.player
        # trilha toda amontoada num quadradinho de 8 px (cabeça travada na borda):
        # ponto antigo a <11 px, mas a cabeça nem saiu do lugar — não houve cruzamento
        pts = [(p.x + (i % 3) * 3.0, p.y + (i % 2) * 3.0) for i in range(100)]
        p.trail.set_points(pts)
        p.x, p.y = pts[-1]
        kills = check_collisions(s.entities, p, False)
        assert not any(v is p for _, v in kills), kills
    finally:
        s.cleanup()

def test_remote_human_does_not_die_by_self_trail_lan():
    srv = LanServer(host_name="Host", skin_idx=0, port=50580, format_key="1v1", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1, port=50580)[0]
    time.sleep(0.25)
    srv.start_match(); time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format="1v1", bots_enabled=False)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format="1v1", bots_enabled=False)
    try:
        reasons = _count_deaths(host, 600)
        assert "self_trail" not in reasons, reasons
        remote = [e for e in host.entities if e is not host.player][0]
        assert remote.alive and remote.deaths == 0
        assert host.player.alive and host.player.deaths == 0
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()
