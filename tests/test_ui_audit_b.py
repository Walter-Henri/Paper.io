"""Regressões da área B (UI/estados): menu sem clique invisível, save
robusto, HUD sem vazamento e melhorias pontuais da auditoria."""
import os
import sys
import json
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

import pytest

from src.config.game_config import SKINS
from src.systems.assets import Assets
from src.systems.theme_manager import theme_manager, INTERFACE_THEMES
from src.ui import ui_theme
from src.ui.hud import HUD
from src.ui.lan_lobby import LanLobbyScreen
from src.ui.menus import MainMenu, SkinSelect, GameOverScreen
from src.ui.skin_editor import CustomSkinEditor


@pytest.fixture(autouse=True)
def _reset_theme():
    theme_manager.set_interface_theme("padrao")
    yield
    theme_manager.set_interface_theme("padrao")


def _click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def _key(k, **kw):
    return pygame.event.Event(pygame.KEYDOWN, key=k, **kw)


class _FakeEditor:
    def __init__(self, result="saved"):
        self.result = result

    def handle_event(self, event):
        return self.result

    def draw(self, surface):
        surface.fill((1, 2, 3))


# 1. Salvar skin pelo menu/game over sem crash
def test_menu_editor_saved_does_not_crash():
    menu = MainMenu(Assets())
    menu._editor = _FakeEditor("saved")
    assert menu.handle_event(_key(pygame.K_RETURN)) == ""
    assert menu._editor is None


def test_gameover_editor_saved_does_not_crash_and_button_visible():
    scr = GameOverScreen(Assets())
    scr.set_stats(10.0, 1, won=False, level=1, state_name="Distrito Federal")
    assert scr._draw_btn_rect.width > 0 and scr._draw_btn_rect.x > 1000
    surf = pygame.Surface((1280, 720))
    scr.draw(surf)
    assert scr.handle_event(_click(scr._draw_btn_rect.center)) == ""
    assert scr._editor is not None
    scr._editor = _FakeEditor("saved")
    assert scr.handle_event(_key(pygame.K_RETURN)) == ""
    assert scr._editor is None


def test_editor_drawn_on_top_in_arte_and_gameover():
    theme_manager.set_interface_theme("atual")
    menu = MainMenu(Assets())
    menu._editor = _FakeEditor()
    surf = pygame.Surface((1280, 720))
    menu.draw(surf)
    assert surf.get_at((640, 360))[:3] == (1, 2, 3)
    scr = GameOverScreen(Assets())
    scr._editor = _FakeEditor()
    scr.draw(surf)
    assert surf.get_at((640, 360))[:3] == (1, 2, 3)


# 2. Clique/teclado só onde há botão visível
def test_padrao_no_invisible_click_zones():
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.draw(surf)
    assert menu.handle_event(_click((200, 20))) == ""       # ex-_start_rect
    assert menu.handle_event(_click((40, 40))) == ""        # engrenagem invisível
    assert menu.show_settings is False


def test_arte_then_padrao_click_sair_quits():
    theme_manager.set_interface_theme("atual")
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.draw(surf)  # _start_rect da arte sobre onde fica o Sair
    theme_manager.set_interface_theme("padrao")
    menu.draw(surf)
    assert menu.handle_event(_click(menu._btn_rects[-1].center)) == "quit"


def test_arte_arrows_noop_enter_plays():
    theme_manager.set_interface_theme("atual")
    menu = MainMenu(Assets())
    menu.draw(pygame.Surface((1280, 720)))
    assert menu.handle_event(_key(pygame.K_DOWN)) == ""
    assert menu._selected == 0
    assert menu.handle_event(_key(pygame.K_RETURN)) == "play"
    assert menu.handle_event(_click(menu._gear_rect.center)) == ""
    assert menu.show_settings is True


def test_draw_skin_button_blocked_by_open_panel():
    menu = MainMenu(Assets())
    menu.show_settings = True
    menu.draw(pygame.Surface((1280, 720)))
    assert menu.handle_event(_click(menu._draw_btn_rect.center)) == ""
    assert menu._editor is None


# 3. Save validado + escrita atômica
def test_save_validation_coerces_and_clamps():
    import main as main_mod
    data = main_mod._validate_save({
        "high_score": "250", "skin_id": "99", "level": 999,
        "interface_theme": "lixo", "music_volume": 5, "volume": -1,
        "muted": "sim",
    })
    assert data["high_score"] == 100.0
    assert data["skin_id"] == 99          # personalizada persiste
    assert data["level"] == 27
    assert data["interface_theme"] == "padrao"
    assert data["music_volume"] == 1.0 and data["volume"] == 0.0
    assert data["muted"] is True
    assert main_mod._validate_save({"skin_id": 10})["skin_id"] == 0
    assert main_mod._validate_save({"high_score": "abc"})["high_score"] == 0.0
    assert main_mod._validate_save({"high_score": float("nan")})["high_score"] == 0.0
    assert main_mod._validate_save([1, 2]) == {}
    assert main_mod._validate_save(None) == {}


def test_save_atomic_roundtrip_and_corrupt(tmp_path, monkeypatch):
    import main as main_mod
    save = tmp_path / "save.json"
    monkeypatch.setattr(main_mod, "SAVE_FILE", str(save))
    main_mod._write_save({"high_score": 42.5, "skin_id": 99, "level": 3,
                          "interface_theme": "natalino", "muted": True})
    data = main_mod._load_save()
    assert data["high_score"] == 42.5 and data["skin_id"] == 99
    assert data["muted"] is True
    assert not list(tmp_path.glob("*.tmp"))  # temporário não sobra
    save.write_text("{quebrado", encoding="utf-8")
    assert main_mod._load_save() == {}
    save.write_text(json.dumps({"high_score": None}), encoding="utf-8")
    assert main_mod._load_save()["high_score"] == 0.0


# 4. Lobby
def test_lobby_is_typing_only_in_text_modes():
    lob = LanLobbyScreen(Assets())
    assert lob.is_typing() is True        # choice: nickname
    lob.mode = "join"
    assert lob.is_typing() is True        # join: IP/nome
    lob.mode = "host"
    assert lob.is_typing() is False
    lob.mode = "client_wait"
    assert lob.is_typing() is False


def test_lobby_format_never_shrinks_below_humans():
    lob = LanLobbyScreen(Assets())
    lob.mode = "host"
    lob.format_key = "4v4"
    lob.server = SimpleNamespace(
        get_players_info=lambda: [{"id": i} for i in range(5)],
        format_key="4v4", bots_enabled=True, total_slots=8,
        broadcast_lobby=lambda: None,
    )
    lob._cycle_format()
    assert lob.format_key == "4v4"        # 1v1/2v2 < 5 humanos: fica


def test_lobby_client_lists_eight_players():
    lob = LanLobbyScreen(Assets())
    players = [{"id": i, "name": f"JogadorNumero{i}XYZ", "skin_idx": i,
                "is_host": i == 0} for i in range(8)]
    lob.client = SimpleNamespace(
        lobby_players=players, level_idx=0, skin_idx=1, client_id=1)
    lob.mode = "client_wait"
    surf = pygame.Surface((1280, 720))
    lob.draw(surf)
    # 8º jogador: coluna 1, linha 3 -> bolinha na cor dele
    px = 1280 // 2 - 180 + 200 + 6
    py = 215 + 3 * 24 + 7
    assert surf.get_at((px, py))[:3] == SKINS[7]["primary"]


def test_lobby_error_not_over_start_button():
    lob = LanLobbyScreen(Assets())
    players = [{"id": 0, "name": "Host", "skin_idx": 0, "is_host": True}]
    lob.server = SimpleNamespace(
        local_ip="127.0.0.1", port=50555, total_slots=2, host_skin_idx=0,
        get_players_info=lambda: players)
    lob.mode = "host"
    lob.error_msg = "PvP sem bots: aguarde outro jogador entrar."
    surf = pygame.Surface((1280, 720))
    lob.draw(surf)
    # texto de erro (vermelho) aparece acima do botão Iniciar (y>=510)
    reds = [(x, y) for y in range(480, 510) for x in range(400, 880)
            if surf.get_at((x, y))[0] > 200 and surf.get_at((x, y))[1] < 160]
    assert reds


# 5. HUD: ranking/perigo/cache
def _ent(eid, name, score, color=(200, 0, 0)):
    return SimpleNamespace(id=eid, name=name, score_percent=score,
                           color=color, lives=4, alive=True)


def test_hud_ranking_nine_rows_player_always_visible():
    hud = HUD(Assets())
    player = _ent(99, "Eu", 1.0)
    ents = [_ent(i, f"B{i}", 50.0 - i) for i in range(12)] + [player]
    session = SimpleNamespace(player=player, entities=ents)
    rows = hud._ranking_rows(session)
    assert len(rows) == 9
    assert rows[-1] == (13, player)


def test_hud_danger_graduated_from_five_points():
    assert HUD._danger_alpha(4) == 0
    assert 0 < HUD._danger_alpha(5) < HUD._danger_alpha(20) <= HUD._danger_alpha(60)


def test_hud_ranking_cache_reacts_to_name_change():
    hud = HUD(Assets())
    player = _ent(1, "Eu", 10.0)
    other = _ent(2, "Antigo", 20.0)
    session = SimpleNamespace(player=player, entities=[player, other])
    surf = pygame.Surface((1280, 720))
    hud._draw_ranking(surf, session)
    first = hud._rank_surf
    other.name = "NovoNome"
    hud._draw_ranking(surf, session)
    assert hud._rank_surf is not first


# 6. Game over 9 linhas + recorde; menu recorde; rótulos Arte
def test_gameover_nine_rows_player_visible_and_record():
    scr = GameOverScreen(Assets())
    summary = [{"id": i, "name": f"P{i}", "score": 50.0 - i, "kills": 0}
               for i in range(12)]
    scr.set_stats(5.0, 0, won=False, level=2, state_name="Sergipe",
                  summary=summary, winner_name="P0", placement=12,
                  high_score=80.0, new_record=True)
    rows = scr._summary_rows()
    assert len(rows) == 9 and rows[-1][0] == 12
    scr.draw(pygame.Surface((1280, 720)))  # sem corte/crash


def test_menu_record_and_short_arte_labels():
    assert INTERFACE_THEMES["atual"] == "Arte"
    assert INTERFACE_THEMES["arte_gif"] == "Arte (GIF)"
    menu = MainMenu(Assets())
    menu.high_score = 37.5
    menu.draw(pygame.Surface((1280, 720)))


def test_settings_keyboard_navigation_single_highlight():
    menu = MainMenu(Assets())
    menu.show_settings = True
    menu.draw(pygame.Surface((1280, 720)))
    menu.handle_event(_key(pygame.K_DOWN))
    assert menu._settings_selected == 1
    menu.handle_event(_key(pygame.K_RETURN))  # toggle_bg: padrao -> atual
    assert theme_manager.interface_theme == "atual"
    menu.handle_event(_key(pygame.K_UP))
    menu.handle_event(_key(pygame.K_RETURN))  # interface
    assert menu.show_interface_settings is True
    menu.draw(pygame.Surface((1280, 720)))
    # mouse move o mesmo destaque do teclado
    back = menu._interface_btn_rects["back"]
    menu.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=back.center))
    assert menu._iface_selected == len(INTERFACE_THEMES)
    menu.handle_event(_key(pygame.K_RETURN))  # Voltar pelo teclado
    assert menu.show_settings is True


# 7. Editor: interpolação + Ctrl+Z
def test_editor_drag_interpolates_and_ctrl_z_undoes():
    ed = CustomSkinEditor(Assets())
    ed.draw(pygame.Surface((1280, 720)))
    ed.surface.fill((0, 0, 0, 0))
    gx, gy = ed._grid_rect.x + 5, ed._grid_rect.y + 5
    ed.handle_event(_click((gx, gy)))
    ed.handle_event(pygame.event.Event(
        pygame.MOUSEMOTION, pos=(gx + 15 * 20, gy), buttons=(1, 0, 0)))
    painted = [x for x in range(16) if ed.surface.get_at((x, 0)).a > 0]
    assert painted == list(range(16))     # sem buracos no arrasto
    ed.handle_event(_key(pygame.K_z, mod=pygame.KMOD_CTRL))
    assert all(ed.surface.get_at((x, 0)).a == 0 for x in range(16))


# 8. Áudio: volume música+SFX, fallback menu, mute persistível
def test_audio_volume_moves_music_and_sfx_and_fallback():
    from src.systems.audio import AudioManager
    au = AudioManager()
    sfx_before = au.volume
    au.set_music_volume(au.music_volume + 0.1)
    assert au.volume == pytest.approx(sfx_before + 0.1)
    au.play_track("trilha_que_nao_existe.ogg")
    assert au.current_track == "music_menu.ogg"
    au.apply_settings(0.3, 0.4, muted=True)
    assert au.music_volume == 0.3 and au.volume == 0.4 and au.enabled is False


# 9. Neve com dt real na seleção
def test_snow_moves_with_real_dt_in_skin_select():
    theme_manager.set_interface_theme("natalino")
    ui_theme._SNOWFLAKES.clear()
    sel = SkinSelect(Assets())
    surf = pygame.Surface((1280, 720))
    sel.draw(surf)                        # inicializa flocos
    flake = ui_theme._SNOWFLAKES[0]
    flake[1] = 100.0
    speed = flake[2]
    sel.update(0.05)
    sel.draw(surf)
    assert flake[1] == pytest.approx(100.0 + speed * 0.05, abs=0.01)


# 10. Timer de efeito anda no cliente LAN + nível clampado
def test_lan_client_effect_timer_ticks():
    from src.core.game import GameSession
    from src.systems.powerups import ActiveEffect
    session = GameSession(SKINS[0], 99)   # nível fora da faixa
    try:
        assert session.level == 27
        session.lan_client = SimpleNamespace(
            connected=True, pop_latest_state=lambda: None,
            send_input=lambda *a, **k: None, last_state_age=lambda: 0.0)
        session.pu_manager.active["SPEED"] = ActiveEffect("SPEED", 3.0)
        before = session.pu_manager.active["SPEED"].seconds_left
        session._lan_client_step(0.5, pygame.key.get_pressed())
        after = session.pu_manager.active["SPEED"].seconds_left
        assert after == pytest.approx(before - 0.5, abs=0.01)
    finally:
        session.lan_client = None
        session.cleanup()
