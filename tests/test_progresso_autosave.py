"""Progresso persistente (progresso/) + bugs 0.0% / recorde 100% (1.5.0).

- Game over mostrava sempre 0.0%: a porcentagem era relida da grade
  depois de transferir/limpar o território do eliminado. Agora congela
  no instante da eliminação definitiva/fim da partida.
- Recorde preso em 100%: o territorio_save.json versionado trazia
  high_score 100.0 e a derrota (0.0%) nunca atualizava. Unidade única:
  porcentagem 0–100, sem multiplicar por 100 de novo.
- progresso/: recorde.json, nivel_atual.json e skin_personalizada/,
  com migração do save/skin antigos e ícone de autosave (~2 s).
"""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import GAME_VERSION, SKINS
from src.core.game import GameSession
from src.systems import progresso
from src.systems.assets import Assets
from src.ui import autosave, menus, skin_editor
from src.ui.menus import MainMenu
from src.ui.skin_editor import CustomSkinEditor, custom_skin_is_drawn


def _paint(session, entity, fraction):
    cells = int(session.world.arena_cells * fraction)
    for y, x in np.argwhere(session.world._play_np)[:cells]:
        session.world.set_owner_cell(int(x), int(y), entity.id)
    return session.world.ownership_percent(entity.id)


# --- Bug 0.0%: porcentagem congelada ------------------------------------

def test_defeat_freezes_percent_before_territory_transfer():
    s = GameSession(SKINS[0], 1)
    try:
        real = _paint(s, s.player, 0.143)
        assert real > 14.0
        s.player.lives = 1
        killer = s.bots[0]
        s._eliminate(s.player, killer, "trail_cut", direct_transfer_to=killer.id)
        assert s.finished and not s.won
        assert s.world.ownership_percent(s.player.id) == 0.0  # grade limpa
        assert s.final_score_percent == real                   # exibido: real
        row = next(r for r in s.match_summary if r["id"] == s.player.id)
        assert row["score"] == round(real, 1) != 0.0
    finally:
        s.cleanup()


def test_no_space_defeat_freezes_percent():
    s = GameSession(SKINS[0], 1)
    try:
        real = _paint(s, s.player, 0.20)
        s.world.random_unowned_point = lambda *a, **k: None
        s._respawn(s.player)
        assert s.finished and s.end_reason == "no_space"
        assert s.final_score_percent == real
    finally:
        s.cleanup()


def test_victory_last_survivor_freezes_percent():
    s = GameSession(SKINS[0], 1)
    try:
        real = _paint(s, s.player, 0.35)
        for b in s.bots:
            b.permanent_out = True
        s.update(1 / 60, pygame.key.get_pressed())
        assert s.finished and s.won and s.end_reason == "last_survivor"
        assert s.final_score_percent >= real
    finally:
        s.cleanup()


def test_lan_client_finish_keeps_snapshot_score():
    # Cliente LAN: grade local já limpa pelo host, score do snapshot manda.
    s = GameSession(SKINS[0], 1)
    try:
        s.lan_client = object()  # só o ramo cliente do _finish importa aqui
        s.player.score_percent = 14.3
        s.player.permanent_out = True
        s.world.clear_owner(s.player.id)
        s._finish(won=False, end_reason="trail_cut")
        assert s.final_score_percent == 14.3
        row = next(r for r in s.match_summary if r["id"] == s.player.id)
        assert row["score"] == 14.3
    finally:
        s.lan_client = None
        s.cleanup()


def test_non_permanent_death_does_not_freeze():
    s = GameSession(SKINS[0], 1)
    try:
        _paint(s, s.player, 0.10)
        assert s.player.lives > 1
        s._eliminate(s.player, s.bots[0], "trail_cut",
                     direct_transfer_to=s.bots[0].id)
        assert not s.finished
        assert s.player.final_score_percent is None
    finally:
        s.cleanup()


# --- Bug recorde 100%: unidade e normalização ---------------------------

def test_normalize_percent_never_multiplies_by_100():
    assert progresso.normalize_percent(14.3) == 14.3
    assert progresso.normalize_percent(0.143) == 0.1  # fração não vira %
    assert progresso.normalize_percent(250) == 100.0
    assert progresso.normalize_percent(-5) == 0.0
    assert progresso.normalize_percent(float("nan")) == 0.0
    assert progresso.normalize_percent("abc") == 0.0
    assert progresso.normalize_percent(True) == 0.0
    assert progresso.normalize_percent(None) == 0.0


def test_shipped_legacy_save_has_no_fake_record():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    with open(os.path.join(root, "territorio_save.json"), encoding="utf-8") as f:
        assert json.load(f)["high_score"] == 0.0


def test_menu_record_draws_zero_and_real():
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.high_score = 0.0
    menu.draw(surf)  # 0.0% visível, sem crash
    menu.high_score = 14.3
    menu.draw(surf)


# --- progresso/: criação, migração, recorde, nível -----------------------

def test_ensure_progresso_creates_defaults(tmp_path):
    state = progresso.ensure_progresso(None, base_dir=tmp_path)
    assert state["recorde_percent"] == 0.0
    assert state["nivel_atual"] == 1
    assert (tmp_path / "recorde.json").is_file()
    assert (tmp_path / "nivel_atual.json").is_file()
    assert (tmp_path / "skin_personalizada").is_dir()


def test_ensure_progresso_migrates_legacy_save(tmp_path):
    legacy = {"high_score": 37.5, "level": 5, "skin_id": 3}
    state = progresso.ensure_progresso(legacy, base_dir=tmp_path)
    assert state["recorde_percent"] == 37.5
    assert state["nivel_atual"] == 5
    # Segunda abertura: progresso/ manda, save antigo não sobrescreve.
    state = progresso.ensure_progresso({"high_score": 99.0, "level": 27},
                                       base_dir=tmp_path)
    assert state["recorde_percent"] == 37.5
    assert state["nivel_atual"] == 5


def test_progresso_corrupt_files_fall_back(tmp_path):
    (tmp_path / "recorde.json").write_text("{quebrado", encoding="utf-8")
    (tmp_path / "nivel_atual.json").write_text("[1,2]", encoding="utf-8")
    state = progresso.ensure_progresso({"high_score": 50.0, "level": 9},
                                       base_dir=tmp_path)
    assert state["recorde_percent"] == 0.0
    assert state["nivel_atual"] == 1


def test_save_recorde_only_when_beaten(tmp_path):
    progresso.ensure_progresso(None, base_dir=tmp_path)
    assert progresso.save_recorde(14.34, {"nivel": 1}, base_dir=tmp_path) == (14.3, True)
    assert progresso.save_recorde(10.0, base_dir=tmp_path) == (14.3, False)
    assert progresso.save_recorde(14.3, base_dir=tmp_path) == (14.3, False)
    data = progresso.load_recorde(tmp_path)
    assert data["recorde_percent"] == 14.3
    assert data["unidade"] == "porcentagem_0_100"
    assert data["estatisticas"] == {"nivel": 1}
    assert not list(tmp_path.glob("*.tmp"))


def test_save_and_load_nivel(tmp_path):
    progresso.ensure_progresso(None, base_dir=tmp_path)
    assert progresso.save_nivel(2, ultimo_nivel_conquistado=1, base_dir=tmp_path)
    assert progresso.load_nivel(tmp_path) == {
        "nivel_atual": 2, "ultimo_nivel_conquistado": 1}
    # Mesmo valor de novo: nada a gravar (sem ícone à toa).
    assert not progresso.save_nivel(2, ultimo_nivel_conquistado=1, base_dir=tmp_path)
    # Conquistado não regride; nível clampa em 1–27.
    progresso.save_nivel(99, ultimo_nivel_conquistado=0, base_dir=tmp_path)
    assert progresso.load_nivel(tmp_path) == {
        "nivel_atual": 27, "ultimo_nivel_conquistado": 1}


# --- Skin personalizada em progresso/ -----------------------------------

def _save_png(path, color):
    surf = pygame.Surface((16, 16), pygame.SRCALPHA)
    surf.fill(color)
    pygame.image.save(surf, str(path))


def test_legacy_skin_migrates_to_progresso(tmp_path, monkeypatch):
    legacy = tmp_path / "assets" / "custom_skin.png"
    legacy.parent.mkdir(parents=True)
    _save_png(legacy, (255, 0, 0, 255))
    target = tmp_path / "progresso" / "skin_personalizada" / "custom_skin.png"
    monkeypatch.setattr(skin_editor, "CUSTOM_SKIN_PATH", target)
    monkeypatch.setattr(skin_editor, "LEGACY_CUSTOM_SKIN_PATH", legacy)
    assert skin_editor.ensure_custom_skin_migrated() is True
    assert custom_skin_is_drawn(target)
    assert target.read_bytes() == legacy.read_bytes()
    # Já migrada: não copia de novo nem pisa no desenho atual.
    assert skin_editor.ensure_custom_skin_migrated() is False


def test_undrawn_legacy_skin_does_not_migrate(tmp_path, monkeypatch):
    legacy = tmp_path / "custom_skin.png"
    _save_png(legacy, (0, 0, 0, 0))
    target = tmp_path / "progresso" / "custom_skin.png"
    monkeypatch.setattr(skin_editor, "CUSTOM_SKIN_PATH", target)
    monkeypatch.setattr(skin_editor, "LEGACY_CUSTOM_SKIN_PATH", legacy)
    assert skin_editor.ensure_custom_skin_migrated() is False
    assert not custom_skin_is_drawn(target)  # fallback: skin padrão


def test_editor_save_writes_progresso_and_notifies(tmp_path, monkeypatch):
    target = tmp_path / "progresso" / "skin_personalizada" / "custom_skin.png"
    monkeypatch.setattr(skin_editor, "CUSTOM_SKIN_PATH", target)
    monkeypatch.setattr(skin_editor, "LEGACY_CUSTOM_SKIN_PATH",
                        tmp_path / "nao_existe.png")
    autosave.reset_autosave()
    editor = CustomSkinEditor(Assets())
    editor.surface.fill((40, 130, 205, 255))
    editor.save()
    assert custom_skin_is_drawn(target)
    assert autosave.autosave_visible()
    autosave.reset_autosave()


def test_invalid_progresso_skin_falls_back(tmp_path, monkeypatch):
    broken = tmp_path / "custom_skin.png"
    broken.write_bytes(b"isto nao e um png")
    monkeypatch.setattr(menus, "CUSTOM_SKIN_PATH", broken)
    screen = menus.SkinSelect(Assets())
    assert screen._visible_skins()[-1]["name"] == "Personalizada"
    assert not screen._custom_skin_drawn()
    assert screen._custom_card_surf(56) is None


# --- Ícone de autosave ----------------------------------------------------

def test_autosave_icon_shows_two_seconds_and_restarts():
    autosave.reset_autosave()
    surf = pygame.Surface((1280, 720))
    assert not autosave.draw_autosave_icon(surf, now_ms=1000)
    autosave.notify_autosave(now_ms=1000)
    assert autosave.autosave_visible(now_ms=1000)
    assert autosave.autosave_visible(now_ms=2999)
    assert not autosave.autosave_visible(now_ms=3000)
    # Salvar de novo durante a exibição reinicia o tempo.
    autosave.notify_autosave(now_ms=2500)
    assert autosave.autosave_visible(now_ms=4499)
    assert not autosave.autosave_visible(now_ms=4500)
    # Desenho de verdade no canto inferior direito (acima do quadro
    # de Créditos: ícone de 40 em y de H-132 a H-92).
    autosave.notify_autosave(now_ms=5000)
    before = surf.get_at((1280 - 34, 720 - 112))[:3]
    assert autosave.draw_autosave_icon(surf, now_ms=5000)
    assert surf.get_at((1280 - 34, 720 - 112))[:3] != before
    autosave.reset_autosave()


# --- Versão ---------------------------------------------------------------

def test_version_1_6_2_everywhere():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    with open(os.path.join(root, "VERSION"), encoding="utf-8") as f:
        assert f.read().strip() == "1.7.2"
    assert GAME_VERSION == "1.7.2"
