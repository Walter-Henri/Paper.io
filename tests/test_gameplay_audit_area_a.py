"""Área A da auditoria (gameplay/bots/power-ups): regressão dos bugs reproduzidos.

Cobre: morto não coleta/ímã/bomba, anti-stuck não anulado pela FSM,
timeout/blacklist do collect_pu, return mirando o início da trilha com
histerese e sem reversão, respawn longe de rastro inimigo, finished
respeitado no join do claim, join sem crédito em dobro, contagem de
células consistente, no_space limpa vidas/efeitos, vitória só com
≥99,5% de verdade, corte simultâneo em duas trilhas, combo
Expansão+Bomba pra bot/remoto e independente da ordem no mesmo tick,
bot priorizando Ímã sobre Visão e deslize respeitando reversão.
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import math
import random
import pygame
pygame.init()
from src.config.game_config import (
    SKINS, DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT, KILL_RADIUS,
)
from src.core.game import GameSession
from src.entities.bot import Bot
from src.entities.player import Player
from src.entities.world import World
from src.systems.collision import check_collisions
from src.systems.powerups import (
    PowerUpManager, PowerUpItem, ActiveEffect,
    PU_BOMB, PU_SIZE_UP, PU_MAGNET, PU_EAGLE, PU_SPEED,
)


class _Keys(dict):
    def __missing__(self, k):
        return False


class FakeWorld:
    def __init__(self, playable=None, owner=None, own=None):
        self.playable = playable or (lambda x, y: True)
        self.owner = owner or (lambda x, y: 0)
        self.own = own or (lambda x, y, oid: False)

    def is_playable_point(self, x, y):
        return bool(self.playable(x, y))

    def get_owner(self, x, y):
        return self.owner(x, y)

    def is_own_territory(self, x, y, owner_id):
        return bool(self.own(x, y, owner_id))


def _bot(x=500.0, y=500.0, direction=DIR_RIGHT):
    b = Bot(x, y, SKINS[1], name="T")
    b.set_direction(*direction)
    return b


def _session(num_bots=0):
    s = GameSession(SKINS[0], 1, num_bots=num_bots)
    s.pu_manager.items.clear()
    return s


# ---------------------------------------------------------------- morto não coleta
def test_dead_player_does_not_collect_or_detonate_bomb():
    s = _session()
    p = s.player
    before = s.world.count_owned(p.id)
    s.pu_manager.items.append(PowerUpItem(PU_BOMB, p.x, p.y))
    p.alive = False
    p.death_timer = 5.0
    s.update(1 / 60, _Keys())
    assert len(s.pu_manager.items) == 1          # item continua no chão
    assert s.pu_manager.collected_counts[PU_BOMB] == 0
    assert s.world.count_owned(p.id) == before   # nada de território de graça


def test_dead_player_magnet_does_not_pull_items():
    s = _session()
    p = s.player
    item = PowerUpItem(PU_SPEED, p.x + 150.0, p.y)
    s.pu_manager.items.append(item)
    s.pu_manager.active[PU_MAGNET] = ActiveEffect(PU_MAGNET, 5.0)
    p.alive = False
    p.death_timer = 5.0
    s.update(1 / 60, _Keys())
    assert item.x == p.x + 150.0


def test_alive_player_still_collects():
    s = _session()
    p = s.player
    s.pu_manager.items.append(PowerUpItem(PU_SPEED, p.x, p.y))
    s.update(1 / 60, _Keys())
    assert s.pu_manager.collected_counts[PU_SPEED] == 1
    assert s.pu_manager.items == []


# ---------------------------------------------------------------- bots
def test_anti_stuck_not_overridden_by_fsm():
    # Trilha longa mandaria voltar pra direita (casa a leste), mas o
    # anti-stuck acabou de destravar: a FSM não pode desfazer a virada.
    b = _bot(direction=DIR_RIGHT)
    b.trail.set_points([(500.0 - i * 3.5, 500.0) for i in range(60)])
    b.outside = True
    b._last_pos = (b.x, b.y)
    b._stuck_timer = 1.45
    b._think_timer = 0.0
    w = FakeWorld(own=lambda x, y, oid: x > 560)
    b.update_ai(0.14, w, [b], powerup_items=[])
    assert b.direction in (DIR_UP, DIR_DOWN), b.direction


def test_collect_pu_timeout_blacklists_unreachable_item():
    # Bot parado mirando um item que nunca alcança: depois do timeout o
    # item entra na blacklist e ele volta a expandir (antes: 88 s preso).
    b = _bot(direction=DIR_RIGHT)
    item = PowerUpItem(PU_SPEED, b.x + 200.0, b.y)
    w = FakeWorld(own=lambda x, y, oid: True)
    for _ in range(60):
        b._think_timer = 0.0
        b.update_ai(0.14, w, [b], powerup_items=[item])
    assert b.state != "collect_pu"
    assert b._best_powerup([item], [b]) is None


def test_return_targets_trail_start_not_enemy_territory():
    # Casa reta a leste atravessando terra inimiga; o início da própria
    # trilha está a oeste. Return mira a trilha (sem reversão 180°),
    # não corre pra dentro do inimigo.
    b = _bot(x=1000.0, y=1000.0, direction=DIR_RIGHT)
    b.trail.set_points([(700.0 + i * 5.0, 1000.0) for i in range(61)])
    b.outside = True
    w = FakeWorld(
        owner=lambda x, y: 99 if x > 1000 else 0,
        own=lambda x, y, oid: x > 1300,
    )
    b._do_return(w)
    assert b.direction in (DIR_UP, DIR_DOWN), b.direction
    b._do_return(w)  # já perpendicular: agora pode apontar pro início da trilha
    assert b.direction == DIR_LEFT


def test_return_simulation_closes_without_reversals():
    b = _bot(x=1000.0, y=1000.0, direction=DIR_RIGHT)
    b.trail.set_points([(700.0 + i * 5.0, 1000.0) for i in range(61)])
    b.outside = True
    w = FakeWorld(own=lambda x, y, oid: math.hypot(x - 650.0, y - 1000.0) < 60.0)
    reversals = 0
    prev = b.direction
    for _ in range(40):
        if w.is_own_territory(b.x, b.y, b.id):
            break
        b._think_timer = 0.0
        b.update_ai(0.14, w, [b], powerup_items=[])
        if b.direction == (-prev[0], -prev[1]):
            reversals += 1
        prev = b.direction
        b.x += b.direction[0] * b.speed * 0.14
        b.y += b.direction[1] * b.speed * 0.14
    assert w.is_own_territory(b.x, b.y, b.id)
    assert reversals == 0


def test_bot_full_loop_claims_quickly():
    # Simulação completa (mundo real retangular): expandir, voltar e
    # fechar o loop em poucos segundos, sem reversões em série.
    random.seed(7)
    world = World()
    b = _bot(x=1000.0, y=1000.0, direction=DIR_RIGHT)
    world.seed_starting_territory(1000.0, 1000.0, b.id, radius_cells=8)
    claimed = 0
    reversals = 0
    prev = b.direction
    dt = 1 / 60
    for _frame in range(60 * 10):
        b.update_ai(dt, world, [b], powerup_items=[])
        if b.direction == (-prev[0], -prev[1]):
            reversals += 1
        prev = b.direction
        b.x, b.y, b.slide_sign = world.resolve_motion(
            b.x, b.y, b.direction[0] * b.speed, b.direction[1] * b.speed,
            dt, b.radius, b.slide_sign)
        claimed += b.update_trail_and_claim(world)
        if claimed > 0:
            break
    assert claimed > 0
    assert reversals <= 2


def test_bot_prioritizes_magnet_over_eagle():
    b = _bot()
    eagle = PowerUpItem(PU_EAGLE, b.x + 100.0, b.y)
    magnet = PowerUpItem(PU_MAGNET, b.x - 100.0, b.y)
    assert b._best_powerup([eagle, magnet], [b]) is magnet


# ---------------------------------------------------------------- respawn
def test_respawn_avoids_enemy_trail():
    # Único bolso livre do mapa, cruzado em cruz pelo rastro inimigo:
    # qualquer nascimento ali cairia em cima do rastro e mataria o dono.
    # Sem ponto seguro, não renasce ali (no_space) — nunca sobre o rastro.
    s = _session(num_bots=1)
    bot = s.bots[0]
    bot.x, bot.y = 3000.0, 3000.0
    bot.alive = True
    bot.drawing = True
    p = s.player
    ccx, ccy = s.world.world_to_cell(p.x, p.y)  # centro jogável da arena
    mx, my = (ccx + 0.5) * 6.0, (ccy + 0.5) * 6.0
    bot.trail.set_points(
        [(mx - 200.0 + i * 3.5, my) for i in range(115)]
        + [(mx, my - 200.0 + i * 3.5) for i in range(115)])
    s.world._grid_np[:] = 99
    for cy in range(ccy - 15, ccy + 16):
        for cx in range(ccx - 15, ccx + 16):
            if math.hypot(cx - ccx, cy - ccy) <= 8:
                s.world._grid_np[cy, cx] = 0
    p.alive = False
    s._respawn(p)
    if p.alive:
        for tx, ty in bot.trail.points:
            assert math.hypot(p.x - tx, p.y - ty) > KILL_RADIUS + p.radius
    # Sem o rastro, o mesmo bolso volta a ser respawn válido.
    bot.trail.clear()
    bot.drawing = False
    s.finished = False
    p.permanent_out = False
    p.lives = 4
    p.alive = False
    s._respawn(p)
    assert p.alive


def test_no_space_clears_lives_and_effects():
    s = _session()
    p = s.player
    s.world._grid_np[:] = 99
    s.world._counts = {0: 0, 99: s.world.total_cells}
    p.lives = 3
    p.magnet_active = True
    p.size_multiplier = 2.0
    p.bot_effects = {PU_SPEED: ActiveEffect(PU_SPEED, 3.0)}
    s.pu_manager.active[PU_MAGNET] = ActiveEffect(PU_MAGNET, 5.0)
    deaths = p.deaths
    s._respawn(p)
    assert p.permanent_out
    assert p.lives == 0
    assert p.magnet_active is False
    assert p.size_multiplier == 1.0
    assert not p.bot_effects
    assert s.pu_manager.active == {}
    assert p.deaths == deaths + 1


# ---------------------------------------------------------------- claim / fim de partida
def _pending_claim(s, result=500):
    s._claim_pending_entity = s.player
    s._claim_task.thread = None
    s._claim_task.done = True
    s._claim_task.result = result


def test_finished_match_does_not_credit_late_claim():
    s = _session()
    _pending_claim(s)
    s.finished = True
    s._join_pending_claim()
    assert s.player.cells_claimed_total == 0
    assert s._claim_pending_entity is None


def test_join_claim_no_double_credit_on_reentry():
    # Kill de captura que fecha a partida reentrava no join (broadcast
    # final do LAN) e creditava o mesmo claim duas vezes.
    s = _session()
    _pending_claim(s)
    calls = []
    def reenter(capturer, positions=None):
        calls.append(1)
        if len(calls) == 1:
            s._join_pending_claim()
    s._check_capture_kills = reenter
    s._join_pending_claim()
    assert s.player.cells_claimed_total == 500


def test_clear_owner_keeps_cell_counts_consistent():
    w = World()
    for cx in range(10):
        w.set_owner_cell(cx, 0, 3)
    w.clear_owner(3)
    assert w.count_owned(3) == 0
    assert w.count_owned(0) == w.total_cells
    assert sum(w._counts.values()) == w.total_cells


def test_win_requires_true_99_5_percent():
    s = _session(num_bots=1)
    s.world.arena_cells = 999  # 99,5% = 994,005 → precisa de 995 células
    s.world._counts[s.player.id] = 994
    s.update(1 / 60, _Keys())
    assert not s.finished
    s.world._counts[s.player.id] = 995
    s.update(1 / 60, _Keys())
    assert s.finished and s.won


def test_simultaneous_cut_of_two_trails_kills_both_owners():
    head = _bot(x=500.0, y=500.0)
    b1 = _bot(x=900.0, y=900.0)
    b1.trail.set_points([(400.0 + i * 10.0, 500.0) for i in range(21)])
    b1.drawing = True
    b2 = _bot(x=1200.0, y=1200.0)
    b2.trail.set_points([(500.0, 400.0 + i * 10.0) for i in range(21)])
    b2.drawing = True
    kills = check_collisions([head, b1, b2], head, False)
    assert {v.id for _k, v in kills} == {b1.id, b2.id}


# ---------------------------------------------------------------- combo Expansão+Bomba
def test_bomb_combo_applies_to_bot_and_remote():
    mgr = PowerUpManager(4000, 4000)
    for ent in (_bot(), Player(500.0, 500.0, SKINS[2])):
        radii = []
        mgr._apply_to_entity(PU_SIZE_UP, ent)
        mgr._apply_to_entity(PU_BOMB, ent,
                             bomb_callback=lambda e, cx, cy, r: radii.append(r))
        assert radii == [180.0], (ent.kind, radii)


def test_bomb_combo_same_tick_independent_of_item_order():
    # Bomba antes da Expansão na lista de itens, coletadas no mesmo tick:
    # o combo vale do mesmo jeito.
    mgr = PowerUpManager(4000, 4000)
    mgr.items.append(PowerUpItem(PU_BOMB, 500.0, 500.0))
    mgr.items.append(PowerUpItem(PU_SIZE_UP, 500.0, 500.0))
    radii = []
    mgr.update(1 / 60, 500.0, 500.0, 9, False,
               claim_bomb_callback=lambda cx, cy, r: radii.append(r))
    assert radii == [180.0]


# ---------------------------------------------------------------- deslize na borda
def test_slide_on_outline_respects_input_reversal():
    w = World()
    w.apply_arena_polygon([(100.0, 100.0), (2000.0, 100.0),
                           (2000.0, 2000.0), (100.0, 2000.0)])
    # Colado na borda de cima, deslizando pra leste (slide_sign=+1);
    # input pra oeste é reversão e tem que ser respeitado.
    nx, ny, sign = w.resolve_motion(1000.0, 101.0, -155.0, 0.0, 1 / 60, 9, 1)
    assert nx < 1000.0
    assert sign == -1
    # Controle: input a favor do deslize continua pra leste.
    nx2, _ny2, sign2 = w.resolve_motion(1000.0, 101.0, 155.0, 0.0, 1 / 60, 9, 1)
    assert nx2 > 1000.0
    assert sign2 == 1
