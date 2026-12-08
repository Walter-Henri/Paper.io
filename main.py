from __future__ import annotations
import sys
import os
import json
import logging
import math
import pygame

# Garante que src/ seja encontrado independente do diretório de execução
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Filtragem bilinear no modo SCALED (melhora nitidez em tela cheia 1080p/1440p/4K)
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")

# Configura logging antes de qualquer import do projeto
from src.core.log_setup import configure_logging
configure_logging(debug="--debug" in sys.argv)
logger = logging.getLogger(__name__)

from src.config.game_config  import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, WINDOW_TITLE, SKINS, SAVE_FILE,
)
from src.systems.assets         import Assets
from src.systems.audio          import AudioManager
from src.systems.sprite_manager import sprite_manager
from src.systems.theme_manager  import theme_manager
from src.core.game              import GameSession
from src.ui.hud                 import HUD
from src.ui.menus               import MainMenu, SkinSelect, GameOverScreen


# Estados
STATE_MENU     = "menu"
STATE_SELECT   = "select"
STATE_PLAYING  = "playing"
STATE_GAMEOVER = "gameover"

TARGET_DT = 1.0 / FPS       # 1/60 s — passo fixo da simulação
MAX_DT    = TARGET_DT * 5   # acumula no máximo ~5 frames de lag


# Persistência
def _load_save() -> dict:
    try:
        if os.path.isfile(SAVE_FILE):
            with open(SAVE_FILE, encoding="utf-8") as f:
                return json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Falha ao ler save %s: %s", SAVE_FILE, exc)
    return {}


def _write_save(data: dict) -> None:
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError as exc:
        logger.warning("Falha ao gravar save %s: %s", SAVE_FILE, exc)


# Encerramento seguro
def _cleanup(session: GameSession | None = None) -> None:
    """Libera sessão, mixer e pygame sem encerrar o processo à força."""
    if session is not None:
        session.cleanup()
    try:
        pygame.mixer.music.stop()
        pygame.mixer.quit()
    except pygame.error:
        pass
    pygame.quit()


def _quit(session: GameSession | None = None) -> None:
    """Encerra sessão, mixer e pygame e sai com código 0."""
    _cleanup(session)
    sys.exit(0)


# Loop principal
def main() -> None:
    pygame.init()

    # Mixer separado do init principal para evitar delay de áudio
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
    except pygame.error as exc:
        logger.warning("Mixer indisponível: %s", exc)

    # Janela: SCALED + vsync mantém proporção, nitidez e sem tearing em tela cheia
    flags  = pygame.DOUBLEBUF | pygame.SCALED
    try:
        screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), flags, vsync=1)
    except pygame.error:
        screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), flags)
    pygame.display.set_caption(WINDOW_TITLE)
    fullscreen = False

    clock = pygame.time.Clock()

    # Sistemas compartilhados
    assets = Assets()
    audio  = AudioManager()
    audio.play_track("music_menu.ogg")

    # Pré-carrega sprites reais usados com frequência — evita hitches em runtime
    sprite_manager.preload([
        "player.default",  "bot.default",
        "powerup.size_up", "powerup.speed",
        "powerup.bomb",    "powerup.shield",
        "powerup.eagle",   "powerup.magnet",
        "ui.btn_green",    "ui.btn_green_hover",
        "ui.btn_yellow",   "ui.btn_yellow_hover",
        "ui.star",
    ])

    # Telas de UI (criadas uma única vez, reutilizadas)
    main_menu    = MainMenu(assets, audio)
    skin_select  = SkinSelect(assets, audio)
    gameover_scr = GameOverScreen(assets, audio)
    hud          = HUD(assets)

    # Cache estático da contagem regressiva
    countdown_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    countdown_overlay.fill((0, 0, 0, 110))
    countdown_cap = assets.font("small").render("Prepare-se", True, (220, 230, 245))
    countdown_nums = {
        n: assets.font("title").render(str(n), True, (255, 230, 80))
        for n in (1, 2, 3)
    }

    # Botões de Mute e Ajuste do Volume
    _audio_hint_font = assets.font("small")
    _audio_hint_cache: tuple = (None, None, None)
    _audio_hint_surf: pygame.Surface | None = None
    _audio_flash_timer = 0.0

    def _draw_audio_hint(target: pygame.Surface) -> None:
        nonlocal _audio_hint_cache, _audio_hint_surf
        vol_pct = int(round(audio.music_volume * 100))
        state_key = (audio.enabled, vol_pct, _audio_flash_timer > 0.0)
        if state_key != _audio_hint_cache or _audio_hint_surf is None:
            _audio_hint_cache = state_key
            if audio.enabled:
                msg = f"[M] Mutar  |  [-] Diminuir  |  [+] Aumentar ({vol_pct}%)"
                txt_color = (225, 235, 248)
            else:
                msg = "[M] Desmutar (MUDO)  |  [-] Diminuir  |  [+] Aumentar"
                txt_color = (255, 130, 130)

            txt_surf = _audio_hint_font.render(msg, True, txt_color)
            pad_x, pad_y = 10, 5
            w = txt_surf.get_width() + pad_x * 2
            h = txt_surf.get_height() + pad_y * 2
            pill = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(pill, (15, 20, 32, 175), (0, 0, w, h), border_radius=8)
            border_col = (255, 220, 90, 230) if _audio_flash_timer > 0.0 else (90, 120, 170, 140)
            pygame.draw.rect(pill, border_col, (0, 0, w, h), width=1, border_radius=8)
            pill.blit(txt_surf, (pad_x, pad_y))
            _audio_hint_surf = pill

        x = SCREEN_WIDTH - _audio_hint_surf.get_width() - 14
        y = SCREEN_HEIGHT - _audio_hint_surf.get_height() - 12
        target.blit(_audio_hint_surf, (x, y))

    save_data  = _load_save()
    theme_manager.set_theme(save_data.get("theme", "padrao"))
    high_score = float(save_data.get("high_score", 0))
    level      = int(save_data.get("level", 1))
    skin_idx   = int(save_data.get("skin_id", 0))
    skin_select.selected = skin_idx if 0 <= skin_idx < len(SKINS) else 0
    skin_select.level    = max(1, min(skin_select.max_level, level))

    # Máquina de estados
    state:   str                = STATE_MENU
    session: GameSession | None = None
    paused                      = False
    countdown                   = 0.0
    _last_cd_n                  = 0

    # FPS display — atualiza o título a cada 1 segundo
    _fps_timer  = 0.0
    _fps_display = 0
    _sim_acc = 0.0

    def _toggle_fullscreen() -> pygame.Surface:
        nonlocal fullscreen
        fullscreen = not fullscreen
        main_menu.fullscreen = fullscreen
        try:
            pygame.display.toggle_fullscreen()
            pygame.display.set_caption(WINDOW_TITLE)
            return pygame.display.get_surface() or screen
        except pygame.error:
            new_flags = (flags | pygame.FULLSCREEN) if fullscreen else flags
            try:
                surf = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), new_flags)
                pygame.display.set_caption(WINDOW_TITLE)
                return surf
            except pygame.error:
                fullscreen = not fullscreen
                main_menu.fullscreen = fullscreen
                return screen

    try:
        running = True
        while running:
            # clock.tick libera o scheduler do SO entre frames (baixo uso de CPU)
            frame_dt = clock.tick(FPS) / 1000.0
            _sim_acc += min(frame_dt, MAX_DT)

            # Eventos
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    _write_save({
                        "high_score": high_score,
                        "skin_id":    skin_select.selected,
                        "level":      level,
                    })
                    _quit(session)

                # Mute / Fullscreen / Alt+F4 globais
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_m:
                        audio.toggle()
                        _audio_flash_timer = 1.5
                    elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                        audio.set_music_volume(audio.music_volume - 0.05)
                        _audio_flash_timer = 1.5
                    elif event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                        audio.set_music_volume(audio.music_volume + 0.05)
                        _audio_flash_timer = 1.5
                    if event.key == pygame.K_F11 or (
                            event.key == pygame.K_RETURN
                            and (pygame.key.get_mods() & pygame.KMOD_ALT)):
                        screen = _toggle_fullscreen()
                    if event.key == pygame.K_F4 and (
                            pygame.key.get_mods() & pygame.KMOD_ALT):
                        _write_save({
                            "high_score": high_score,
                            "skin_id":    skin_select.selected,
                            "level":      level,
                        })
                        _quit(session)

                # Menu principal
                if state == STATE_MENU:
                    action = main_menu.handle_event(event)
                    if action == "play":
                        audio.play("click")
                        skin_select.level = max(1, min(skin_select.max_level, level))
                        state = STATE_SELECT
                    elif action == "fullscreen":
                        audio.play("click")
                        screen = _toggle_fullscreen()
                    elif action == "save_theme":
                        save_data["theme"] = theme_manager.current
                        _write_save(save_data)
                    elif action == "quit":
                        _write_save({
                            "high_score": high_score,
                            "skin_id":    skin_select.selected,
                            "level":      level,
                        })
                        _quit(session)

                # Seleção de skin
                elif state == STATE_SELECT:
                    action = skin_select.handle_event(event)
                    if action == "confirm":
                        audio.play("click")
                        level = skin_select.level
                        if session is not None:
                            session.cleanup()
                        session = GameSession(skin_select.get_skin(), level, audio=audio)
                        paused  = False
                        countdown = 3.0
                        _last_cd_n = 3
                        audio.play("tap2")
                        audio.play_track("music_jogo.ogg")
                        state   = STATE_PLAYING
                    elif action == "back":
                        audio.play("click2")
                        state = STATE_MENU

                # Partida
                elif state == STATE_PLAYING:
                    hud_action = hud.handle_event(event, paused)
                    if hud_action == "pause":
                        paused = True
                        audio.play("click2")
                    elif hud_action == "resume":
                        paused = False
                        audio.play("click")
                    elif hud_action == "menu":
                        audio.play("click2")
                        if session is not None:
                            session.cleanup()
                            session = None
                        paused = False
                        audio.play_track("music_menu.ogg")
                        state = STATE_MENU
                    elif hud_action == "quit":
                        audio.play("click2")
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key in (pygame.K_p, pygame.K_ESCAPE):
                            paused = not paused
                            audio.play("click2")
                        elif not paused and countdown <= 0.0 and session is not None:
                            session.player.handle_keydown(event.key)

                # Game Over / Vitória
                elif state == STATE_GAMEOVER:
                    action = gameover_scr.handle_event(event)
                    if action == "restart":
                        audio.play("click")
                        audio.play_track("music_menu.ogg")
                        state = STATE_SELECT
                    elif action == "menu":
                        audio.play("click2")
                        audio.play_track("music_menu.ogg")
                        state = STATE_MENU
                    elif action == "next_level":
                        audio.play("click")
                        if session is not None:
                            session.cleanup()
                        session = GameSession(skin_select.get_skin(), level, audio=audio)
                        paused  = False
                        countdown = 3.0
                        _last_cd_n = 3
                        audio.play("tap2")
                        audio.play_track("music_jogo.ogg")
                        state   = STATE_PLAYING

            # Update com passo fixo de 1/60 s
            while _sim_acc >= TARGET_DT:
                _sim_acc -= TARGET_DT
                dt = TARGET_DT

                if state == STATE_MENU:
                    main_menu.update(dt)

                elif state == STATE_SELECT:
                    skin_select.update(dt)

                elif state == STATE_PLAYING and session is not None:
                    if not paused:
                        if countdown > 0.0:
                            countdown = max(0.0, countdown - dt)
                            n_now = math.ceil(countdown)
                            if countdown <= 0.0:
                                _last_cd_n = 0
                                audio.play("start")
                            elif n_now != _last_cd_n:
                                _last_cd_n = n_now
                                audio.play("tap2")
                        else:
                            keys = pygame.key.get_pressed()
                            session.update(dt, keys)

                        if session.finished:
                            score = session.player.score_percent
                            if score > high_score:
                                high_score = score
                            if session.won:
                                audio.play("victory")
                                level += 1
                            else:
                                audio.play("death")
                            reason = ""
                            if (not session.won
                                    and getattr(session.player, "permanent_out", False)):
                                reason = "Sem espaco livre para renascer."
                            gameover_scr.set_stats(
                                score,
                                session.player.kills,
                                won=session.won,
                                level=level,
                                state_name=session.state_name,
                                reason=reason,
                            )
                            _write_save({
                                "high_score": high_score,
                                "skin_id":    skin_select.selected,
                                "level":      level,
                            })
                            session.cleanup()
                            session = None
                            state = STATE_GAMEOVER
                            break

                elif state == STATE_GAMEOVER:
                    gameover_scr.update(dt)

            # Renderização (uma vez por frame, após a simulação)
            if state == STATE_MENU:
                main_menu.draw(screen)

            elif state == STATE_SELECT:
                skin_select.draw(screen)

            elif state == STATE_PLAYING and session is not None:
                session.draw(screen, assets, paused)
                hud.draw(screen, session, paused)
                if countdown > 0.0:
                    n = min(3, max(1, math.ceil(countdown)))
                    screen.blit(countdown_overlay, (0, 0))
                    num = countdown_nums[n]
                    screen.blit(num, num.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 10)))
                    screen.blit(countdown_cap, countdown_cap.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 48)))

            elif state == STATE_GAMEOVER:
                gameover_scr.draw(screen)

            if _audio_flash_timer > 0.0:
                _audio_flash_timer = max(0.0, _audio_flash_timer - frame_dt)
            if state != STATE_SELECT:
                _draw_audio_hint(screen)

            # Flip — envia o frame renderizado para o display
            pygame.display.flip()

            # Título com FPS (atualiza a cada 1 s para não sobrecarregar)
            _fps_timer += frame_dt
            if _fps_timer >= 1.0:
                _fps_timer   = 0.0
                _fps_display = int(round(clock.get_fps()))
                pygame.display.set_caption(
                    f"{WINDOW_TITLE}  |  Nível {level}"
                    f"  |  {_fps_display} FPS"
                )
    except Exception:
        logger.exception("Erro fatal no loop principal")
        _cleanup(session)
        raise
    _quit(session)


if __name__ == "__main__":
    main()