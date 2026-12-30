from __future__ import annotations
import sys
import os
import json
import logging
import math
import pygame

# sem isso, rodar de outra pasta quebra o import de src/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# filtragem bilinear no SCALED, pra tela cheia 1080p/1440p/4K ficar mais nítida
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")

# logging primeiro, antes de importar o resto do projeto
from src.core.log_setup import configure_logging
configure_logging(debug="--debug" in sys.argv)
logger = logging.getLogger(__name__)

from src.config.game_config  import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, WINDOW_TITLE, SKINS, SAVE_FILE,
)
from src.systems.assets         import Assets
from src.systems                import progresso
from src.systems.audio          import AudioManager
from src.systems.sprite_manager import sprite_manager
from src.systems.theme_manager  import theme_manager, normalize_interface_theme
from src.core.game              import GameSession
from src.ui.hud                 import HUD
from src.ui.menus               import MainMenu, SkinSelect, GameOverScreen
from src.ui.lan_lobby           import LanLobbyScreen
from src.ui.autosave            import draw_autosave_icon, notify_autosave
from src.ui.skin_editor         import ensure_custom_skin_migrated
from src.systems.gpu_effects    import (
    GpuEffects, should_ask_gpu_choice, log_gpu_diagnostic,
)
from src.ui.gpu_prompt          import GpuChoicePrompt


# estados da tela principal
STATE_MENU      = "menu"
STATE_SELECT    = "select"
STATE_LAN_LOBBY = "lan_lobby"
STATE_PLAYING   = "playing"
STATE_GAMEOVER  = "gameover"

TARGET_DT = 1.0 / FPS       # 1/60s: é o passo fixo que a simulação avança
MAX_DT    = TARGET_DT * 5   # teto do acúmulo: ~5 frames de lag, passou disso descarta


# save: ler e gravar
def _coerce_float(value, default: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


def _coerce_int(value, default: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        return int(float(value)) if isinstance(value, str) else int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _validate_save(raw) -> dict:
    """Save com tipo errado não derruba mais o boot: coage/clampa cada
    campo conhecido e preserva o resto (chave antiga "theme" inclusa).
    Não inventa chave ausente — o fallback theme/interface_theme do
    boot depende de saber o que realmente estava salvo."""
    if not isinstance(raw, dict):
        return {}
    data = dict(raw)
    if "high_score" in data:
        data["high_score"] = min(100.0, max(0.0, _coerce_float(data["high_score"], 0.0)))
    if "skin_id" in data:
        skin_id = _coerce_int(data["skin_id"], 0)
        # 99 = personalizada; fora de 0-9/99 volta pra primeira cor.
        data["skin_id"] = skin_id if (0 <= skin_id < len(SKINS) or skin_id == 99) else 0
    if "level" in data:
        data["level"] = min(27, max(1, _coerce_int(data["level"], 1)))
    for key in ("interface_theme", "theme"):
        if key in data:
            data[key] = normalize_interface_theme(data[key])
    if "music_volume" in data:
        data["music_volume"] = min(1.0, max(0.0, _coerce_float(data["music_volume"], 0.15)))
    if "volume" in data:
        data["volume"] = min(1.0, max(0.0, _coerce_float(data["volume"], 0.55)))
    if "muted" in data:
        v = data["muted"]
        data["muted"] = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "sim")
    for key in ("gpu_effects", "gpu_prompt_dismissed",
                "gpu_prompt_repeat"):
        if key in data:
            v = data[key]
            data[key] = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "sim")
    # Save antigo trazia "play_seconds" (pergunta dos 10 minutos,
    # removida): a chave é descartada na próxima gravação, sem
    # quebrar nada. "gpu_prompt_dismissed" continua valendo como
    # "não mostrar aviso novamente".
    return data


def _load_save() -> dict:
    try:
        if os.path.isfile(SAVE_FILE):
            with open(SAVE_FILE, encoding="utf-8") as f:
                return _validate_save(json.load(f))
    except (OSError, ValueError) as exc:
        logger.warning("Falha ao ler save %s: %s", SAVE_FILE, exc)
    return {}


def _write_save(data: dict) -> None:
    """Escrita atômica: grava em temporário no mesmo diretório e troca
    com os.replace — crash no meio não deixa save truncado pra trás."""
    tmp_path = None
    try:
        directory = os.path.dirname(os.path.abspath(SAVE_FILE))
        os.makedirs(directory, exist_ok=True)
        tmp_path = os.path.join(directory, f".{os.path.basename(SAVE_FILE)}.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(_validate_save(data), f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, SAVE_FILE)
        tmp_path = None
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Falha ao gravar save %s: %s", SAVE_FILE, exc)
    finally:
        if tmp_path is not None:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# desligar sem deixar sujeira pra trás
def _cleanup(session: GameSession | None = None) -> None:
    """Fecha sessão, mixer e pygame na boa, sem matar o processo na marra."""
    if session is not None:
        session.cleanup()
    try:
        pygame.mixer.music.stop()
        pygame.mixer.quit()
    except pygame.error:
        pass
    pygame.quit()


def _quit(session: GameSession | None = None) -> None:
    """Fecha sessão, mixer e pygame e encerra com código 0."""
    _cleanup(session)
    sys.exit(0)


# loop principal — daqui pra baixo é o jogo rodando
def main() -> None:
    pygame.init()

    # mixer inicializado à parte, senão o áudio atrasa
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
    except pygame.error as exc:
        logger.warning("Mixer indisponível: %s", exc)

    # janela em SCALED + vsync: mantém proporção e nitidez, sem tearing no fullscreen
    flags  = pygame.DOUBLEBUF | pygame.SCALED
    try:
        screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), flags, vsync=1)
    except pygame.error:
        screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), flags)
    pygame.display.set_caption(WINDOW_TITLE)
    fullscreen = False

    clock = pygame.time.Clock()

    # sistemas que todo mundo compartilha
    assets = Assets()
    audio  = AudioManager()
    save_data = _load_save()
    # Memória persistente (progresso/): cria pasta/arquivos padrão se não
    # existirem e migra recorde/nível do territorio_save.json antigo e a
    # skin de assets/.../custom_skin.png, sem resetar quem já joga.
    prog = progresso.ensure_progresso(save_data)
    ensure_custom_skin_migrated()
    # Volume/mute persistem: aplica antes da primeira trilha.
    audio.apply_settings(
        save_data.get("music_volume", audio.music_volume),
        save_data.get("volume", audio.volume),
        bool(save_data.get("muted", False)),
    )
    audio.play_track("music_menu.ogg")

    # já carrega os sprites mais usados pra não dar hitch no meio do jogo
    sprite_manager.preload([
        "player.default",  "bot.default",
        "powerup.size_up", "powerup.speed",
        "powerup.bomb",    "powerup.shield",
        "powerup.eagle",   "powerup.magnet",
        "ui.btn_green",    "ui.btn_green_hover",
        "ui.btn_yellow",   "ui.btn_yellow_hover",
        "ui.star",
    ])

    # telas criadas uma vez só e reaproveitadas depois
    main_menu    = MainMenu(assets, audio)
    skin_select  = SkinSelect(assets, audio)
    lan_lobby    = LanLobbyScreen(assets, audio)
    gameover_scr = GameOverScreen(assets, audio)
    hud          = HUD(assets)

    # Modo GPU opcional (efeitos na placa de vídeo): desligado por
    # padrão; só liga se o save disser que o jogador ativou. O frame
    # do jogo é desenhado numa superfície e a GPU apresenta com
    # pós-processamento + partículas. Qualquer falha volta pro
    # caminho normal sem crash.
    log_gpu_diagnostic()
    gpu = GpuEffects()
    gpu_pref = bool(save_data.get("gpu_effects", False))
    gpu_prompt_dismissed = bool(save_data.get("gpu_prompt_dismissed", False))
    # Desmarcou a caixinha na pergunta: pergunta de novo na próxima
    # partida solo, mesmo com a GPU ligada.
    gpu_prompt_repeat = bool(save_data.get("gpu_prompt_repeat", False))
    gpu_prompt = GpuChoicePrompt(assets, audio)
    gpu_prompt_open = False
    _pending_solo = None  # (skin, level) aguardando a escolha GPU/CPU
    in_multiplayer = False  # escolha do lobby não mexe na solo
    frame = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    if gpu_pref and gpu.enable(fullscreen):
        screen = pygame.display.get_surface() or screen
    elif gpu_pref:
        gpu_pref = False  # GPU caiu na abertura: segue no modo normal
        screen = pygame.display.get_surface() or screen

    def _sync_gpu_menu() -> None:
        main_menu.gpu_enabled = gpu.enabled
        main_menu.gpu_available = gpu.probe()
        main_menu.gpu_unavailable_reason = gpu.unavailable_reason

    def _sync_gpu_lobby() -> None:
        lan_lobby.gpu_available = gpu.probe()
        lan_lobby.gpu_unavailable_reason = gpu.unavailable_reason

    _sync_gpu_menu()
    _sync_gpu_lobby()

    # contagem regressiva já renderizada e guardada em cache
    countdown_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    countdown_overlay.fill((0, 0, 0, 110))
    countdown_cap = assets.font("small").render("Prepare-se", True, (220, 230, 245))
    countdown_nums = {
        n: assets.font("title").render(str(n), True, (255, 230, 80))
        for n in (1, 2, 3)
    }

    # dica de mute/volume que aparece no canto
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

    # tema de abertura: sem preferência salva (ou com valor inválido) vai de "padrao".
    # a chave atual é "interface_theme"; a antiga "theme" só entra como fallback.
    theme_manager.set_interface_theme(
        save_data.get("interface_theme") or save_data.get("theme") or "padrao")
    save_data["interface_theme"] = theme_manager.interface_theme
    # Recorde em porcentagem 0–100 (progresso/recorde.json); sem
    # salvamento é 0.0%. Nível: o jogo abre no nível salvo da campanha.
    high_score = float(prog["recorde_percent"])
    main_menu.high_score = high_score
    level      = int(prog["nivel_atual"])
    skin_idx   = int(save_data.get("skin_id", 0))
    # 99 = personalizada (último card); persiste entre sessões.
    skin_select.selected = len(SKINS) if skin_idx == 99 else skin_idx
    skin_select.level    = level

    def _save_dict() -> dict:
        return {
            "high_score": high_score,
            "skin_id": 99 if skin_select.selected >= len(SKINS) else skin_select.selected,
            "level": level,
            "interface_theme": theme_manager.interface_theme,
            "music_volume": audio.music_volume,
            "volume": audio.volume,
            "muted": not audio.enabled,
            "gpu_effects": gpu_pref,
            "gpu_prompt_dismissed": gpu_prompt_dismissed,
            "gpu_prompt_repeat": gpu_prompt_repeat,
        }

    # onde a máquina de telas está agora
    state:   str                = STATE_MENU
    session: GameSession | None = None
    gameover_is_lan: bool = False
    paused                      = False
    countdown                   = 0.0
    _last_cd_n                  = 0
    _last_host_paused_seen      = False  # última pausa do host que o cliente viu

    def _set_paused(value: bool) -> None:
        """Pausa/retoma. No LAN quem manda é o host: o convidado pede e o
        estado que vale volta no snapshot; o anfitrião aplica direto e
        ecoa pra todo mundo. Solo é só o flag local, como sempre."""
        nonlocal paused
        paused = bool(value)
        if session is not None and session.lan_client is not None:
            session.lan_client.send_pause_request(paused)

    # FPS no título, atualizado de 1 em 1 segundo
    _fps_timer  = 0.0
    _fps_display = 0
    _sim_acc = 0.0

    def _toggle_fullscreen() -> pygame.Surface:
        nonlocal fullscreen, gpu_pref
        fullscreen = not fullscreen
        main_menu.fullscreen = fullscreen
        if gpu.enabled:
            if not gpu.set_fullscreen(fullscreen):
                if in_multiplayer:
                    lan_lobby.gpu_choice = False
                    _sync_gpu_lobby()
                else:
                    gpu_pref = False
                    _write_save(_save_dict())
                _sync_gpu_menu()
            pygame.display.set_caption(WINDOW_TITLE)
            return pygame.display.get_surface() or screen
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

    def _safe_session(skin, lvl, **kw):
        """Tenta criar a GameSession sem derrubar o loop: se der erro, vira log e volta pro lobby/menu."""
        try:
            return GameSession(skin, lvl, audio=audio, gpu=gpu, **kw)
        except Exception as exc:  # noqa: BLE001 — melhor logar e seguir vivo do que propagar e derrubar tudo
            logger.exception("Falha ao iniciar partida (nível %s): %s", lvl, exc)
            lan_lobby.error_msg = f"Não foi possível iniciar a partida: {exc}"
            return None

    def _apply_gpu(on: bool) -> bool:
        """Liga/desliga a camada GPU agora; devolve o estado real.
        Falha ao ligar = fallback CPU, sem crash."""
        nonlocal screen
        if on and not gpu.enabled:
            ok = gpu.enable(fullscreen)
            screen = pygame.display.get_surface() or screen
            _sync_gpu_menu()
            _sync_gpu_lobby()
            return ok
        if not on and gpu.enabled:
            gpu.disable(fullscreen)
            screen = pygame.display.get_surface() or screen
            _sync_gpu_menu()
            _sync_gpu_lobby()
        return gpu.enabled

    def _begin_solo(skin, lvl) -> None:
        """Cria a sessão solo e larga a contagem de 3 segundos."""
        nonlocal session, paused, countdown, _last_cd_n, state, level
        level = lvl
        if session is not None:
            session.cleanup()
        session = _safe_session(skin, lvl)
        if session is None:
            return
        paused = False
        countdown = 3.0
        _last_cd_n = 3
        audio.play("tap2")
        audio.play_track("music_jogo.ogg")
        state = STATE_PLAYING

    def _request_solo_start(skin, lvl) -> None:
        """Iniciar partida solo: se couber a pergunta GPU/CPU, ela
        aparece ANTES da contagem; indisponível ou já respondida,
        a partida começa direto com a preferência salva."""
        nonlocal gpu_prompt_open, _pending_solo, gpu_pref
        if should_ask_gpu_choice(gpu_pref, gpu_prompt_dismissed,
                                 gpu_prompt_repeat, gpu.probe()):
            _pending_solo = (skin, lvl)
            gpu_prompt.reset()
            gpu_prompt_open = True
            return
        if gpu_pref and not gpu.enabled:
            if not _apply_gpu(True):
                gpu_pref = False
                _write_save(_save_dict())
        elif not gpu_pref and gpu.enabled:
            _apply_gpu(False)
        _begin_solo(skin, lvl)

    def _enter_multiplayer(skin_idx_value) -> None:
        """Entra no lobby: CPU é o padrão da sessão, independente
        da preferência solo (que volta ao sair)."""
        nonlocal state, in_multiplayer
        in_multiplayer = True
        lan_lobby.reset(skin_idx=skin_idx_value)
        _apply_gpu(False)
        _sync_gpu_lobby()
        state = STATE_LAN_LOBBY

    def _leave_multiplayer() -> None:
        """Sai do multiplayer: restaura a preferência solo salva."""
        nonlocal in_multiplayer, gpu_pref
        in_multiplayer = False
        if gpu_pref and not gpu.enabled:
            if not _apply_gpu(True):
                gpu_pref = False
                _write_save(_save_dict())
        elif not gpu_pref and gpu.enabled:
            _apply_gpu(False)
        _sync_gpu_menu()

    try:
        running = True
        while running:
            # clock.tick devolve o tempo pro SO entre frames (a CPU agradece)
            frame_dt = clock.tick(FPS) / 1000.0
            _sim_acc += min(frame_dt, MAX_DT)

            # fila de eventos
            for event in pygame.event.get():
                if gpu.enabled and event.type in (
                        pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN,
                        pygame.MOUSEBUTTONUP) and hasattr(event, "pos"):
                    event = pygame.event.Event(
                        event.type,
                        {**event.dict,
                         "pos": gpu.window_to_frame(event.pos)})
                if event.type == pygame.QUIT:
                    _write_save(_save_dict())
                    _quit(session)

                # atalhos globais: mute, fullscreen e Alt+F4. Digitando no
                # lobby (nickname/IP), M/-/+ são texto, não atalho.
                if event.type == pygame.KEYDOWN:
                    _typing = state == STATE_LAN_LOBBY and lan_lobby.is_typing()
                    if not _typing and event.key == pygame.K_m:
                        audio.toggle()
                        _audio_flash_timer = 1.5
                        _write_save(_save_dict())
                    elif not _typing and event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                        audio.set_music_volume(audio.music_volume - 0.05)
                        _audio_flash_timer = 1.5
                        _write_save(_save_dict())
                    elif not _typing and event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                        audio.set_music_volume(audio.music_volume + 0.05)
                        _audio_flash_timer = 1.5
                        _write_save(_save_dict())
                    if event.key == pygame.K_F11 or (
                            event.key == pygame.K_RETURN
                            and (pygame.key.get_mods() & pygame.KMOD_ALT)):
                        screen = _toggle_fullscreen()
                    if event.key == pygame.K_F4 and (
                            pygame.key.get_mods() & pygame.KMOD_ALT):
                        _write_save(_save_dict())
                        _quit(session)

                # escolha GPU/CPU aberta: modal bloqueante, consome
                # tudo; a partida só começa (contagem) depois dela.
                if gpu_prompt_open:
                    choice = gpu_prompt.handle_event(event)
                    if choice == "cancel":
                        gpu_prompt_open = False
                        _pending_solo = None
                    elif choice is not None:
                        action, dont_show = choice
                        gpu_prompt_open = False
                        gpu_prompt_dismissed = dont_show
                        gpu_prompt_repeat = not dont_show
                        gpu_pref = action == "gpu"
                        if gpu_pref and not _apply_gpu(True):
                            # Enable falhou: fallback CPU, partida
                            # segue (motivo em Configurações/log).
                            gpu_pref = False
                        elif not gpu_pref:
                            _apply_gpu(False)
                        _sync_gpu_menu()
                        _write_save(_save_dict())
                        if _pending_solo is not None:
                            _skin, _lvl = _pending_solo
                            _pending_solo = None
                            _begin_solo(_skin, _lvl)
                    continue

                # menu principal
                if state == STATE_MENU:
                    action = main_menu.handle_event(event)
                    if action == "play":
                        audio.play("click")
                        # "Jogar" abre a seleção no nível salvo da campanha
                        # (dá pra trocar nas setinhas/D-E, se quiser).
                        level = skin_select.level
                        state = STATE_SELECT
                    elif action == "multiplayer":
                        audio.play("click")
                        _enter_multiplayer(skin_select.selected)
                    elif action == "fullscreen":
                        audio.play("click")
                        screen = _toggle_fullscreen()
                    elif action == "toggle_gpu":
                        gpu_pref = _apply_gpu(not gpu.enabled)
                        _sync_gpu_menu()
                        _write_save(_save_dict())
                    elif action == "save_theme":
                        save_data["interface_theme"] = theme_manager.interface_theme
                        _write_save(_save_dict())
                    elif action == "quit":
                        _write_save(_save_dict())
                        _quit(session)

                # lobby do multiplayer LAN
                elif state == STATE_LAN_LOBBY:
                    action = lan_lobby.handle_event(event)
                    if action == "back":
                        audio.play("click2")
                        _leave_multiplayer()
                        state = STATE_MENU
                    elif action == "gpu_on":
                        if not _apply_gpu(True):
                            lan_lobby.gpu_choice = False
                            lan_lobby.error_msg = (
                                gpu.unavailable_reason
                                or "GPU indisponível neste computador.")
                        _sync_gpu_lobby()
                    elif action == "gpu_off":
                        _apply_gpu(False)
                        _sync_gpu_lobby()
                    elif action == "gpu_unavailable":
                        _sync_gpu_lobby()
                    elif action == "start_host":
                        if session is not None:
                            session.cleanup()
                        lvl = lan_lobby.level_idx + 1
                        level = lvl  # game over/save/título usam o nível da sala
                        session = _safe_session(
                            SKINS[lan_lobby.skin_idx % len(SKINS)], lvl,
                            lan_server=lan_lobby.server,
                            match_format=lan_lobby.format_key,
                            bots_enabled=lan_lobby.bots_enabled,
                        )
                        if session is None:
                            break
                        paused = False
                        countdown = 3.0
                        _last_cd_n = 3
                        audio.play("tap2")
                        audio.play_track("music_jogo.ogg")
                        state = STATE_PLAYING

                # escolha de skin
                elif state == STATE_SELECT:
                    action = skin_select.handle_event(event)
                    if action == "confirm":
                        audio.play("click")
                        level = skin_select.level
                        if progresso.save_nivel(level):
                            notify_autosave()
                        _request_solo_start(
                            skin_select.get_skin(), level)
                    elif action == "multiplayer":
                        audio.play("click")
                        _enter_multiplayer(skin_select.selected)
                        lan_lobby.level_idx = (skin_select.level - 1)
                    elif action == "back":
                        audio.play("click2")
                        state = STATE_MENU

                # dentro da partida
                elif state == STATE_PLAYING:
                    hud_action = hud.handle_event(event, paused)
                    if hud_action == "pause":
                        _set_paused(True)
                        audio.play("click2")
                    elif hud_action == "resume":
                        _set_paused(False)
                        audio.play("click")
                    elif hud_action == "menu":
                        audio.play("click2")
                        if session is not None:
                            session.cleanup()
                            session = None
                        paused = False
                        if in_multiplayer:
                            _leave_multiplayer()
                        audio.play_track("music_menu.ogg")
                        state = STATE_MENU
                    elif hud_action == "quit":
                        audio.play("click2")
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key in (pygame.K_p, pygame.K_ESCAPE):
                            _set_paused(not paused)
                            audio.play("click2")
                        elif not paused and session is not None:
                            session.player.handle_keydown(event.key)

                # fim de jogo / vitória
                elif state == STATE_GAMEOVER:
                    action = gameover_scr.handle_event(event)
                    if action == "restart":
                        audio.play("click")
                        if not gameover_is_lan:
                            skin_select.level = level  # volta pro mesmo nível que acabou de jogar
                        if gameover_is_lan and lan_lobby.reuse_for_rematch():
                            # revanche LAN: mesma sala e mesma escolha
                            # CPU/GPU da sessão, lobby aberto de novo.
                            _sync_gpu_lobby()
                            audio.play_track("music_menu.ogg")
                            state = STATE_LAN_LOBBY
                        else:
                            if in_multiplayer:
                                _leave_multiplayer()
                            audio.play_track("music_menu.ogg")
                            state = STATE_SELECT
                    elif action == "menu":
                        audio.play("click2")
                        if in_multiplayer:
                            _leave_multiplayer()
                        audio.play_track("music_menu.ogg")
                        state = STATE_MENU
                    elif action == "next_level":
                        audio.play("click")
                        # `level` aqui ainda é o nível que foi concluído; o próximo é level+1.
                        level = min(level + 1, skin_select.max_level)
                        skin_select.level = level
                        if progresso.save_nivel(level, ultimo_nivel_conquistado=level - 1):
                            notify_autosave()
                        _request_solo_start(
                            skin_select.get_skin(), level)

            # tema mudou, grava na hora (navegar pelas telas e jogar partidas
            # não resetam a escolha: theme_manager é singleton).
            if save_data.get("interface_theme") != theme_manager.interface_theme:
                save_data["interface_theme"] = theme_manager.interface_theme
                _write_save(_save_dict())

            # simulação em passo fixo de 1/60s
            while _sim_acc >= TARGET_DT:
                _sim_acc -= TARGET_DT
                dt = TARGET_DT

                if state == STATE_MENU:
                    main_menu.update(dt)

                elif state == STATE_SELECT:
                    skin_select.update(dt)

                elif state == STATE_LAN_LOBBY:
                    res = lan_lobby.update(dt)
                    if res == "start_client":
                        if session is not None:
                            session.cleanup()
                        lvl = lan_lobby.level_idx + 1
                        level = lvl  # game over/save/título usam o nível da sala
                        session = _safe_session(
                            SKINS[lan_lobby.skin_idx % len(SKINS)], lvl,
                            lan_client=lan_lobby.client,
                            match_format=lan_lobby.format_key,
                            bots_enabled=lan_lobby.bots_enabled,
                        )
                        if session is None:
                            state = STATE_LAN_LOBBY
                            break
                        paused = False
                        countdown = 3.0
                        _last_cd_n = 3
                        audio.play("tap2")
                        audio.play_track("music_jogo.ogg")
                        state = STATE_PLAYING

                elif state == STATE_PLAYING and session is not None:
                    # Pausa no LAN tem dono: o host. Pedido do convidado
                    # vira pausa aqui; no convidado, a pausa que vale é a
                    # que o host ecoa no snapshot (borda, sem flicker).
                    if session.lan_server is not None:
                        _pause_req = session.lan_server.pop_pause_request()
                        if _pause_req is not None:
                            paused = _pause_req
                    elif session.lan_client is not None \
                            and session._lan_host_paused != _last_host_paused_seen:
                        _last_host_paused_seen = session._lan_host_paused
                        paused = session._lan_host_paused
                    if paused or countdown > 0.0:
                        # Mundo parado, rede viva: host segue transmitindo
                        # (senão o cliente cai no timeout de 5 s só porque
                        # pausaram) e o cliente aplica snapshot e manda a
                        # direção do toque dado durante a contagem.
                        if session.lan_server is not None:
                            session.lan_host_heartbeat(dt, paused=paused)
                        elif session.lan_client is not None:
                            session.lan_frozen_step(dt, pygame.key.get_pressed())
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
                            try:
                                session.update(dt, keys)
                            except Exception as exc:  # noqa: BLE001 — erro na partida vira log e volta pro menu, sem crashar
                                logger.exception("Erro no update da partida: %s", exc)
                                session.cleanup()
                                session = None
                                audio.play_track("music_menu.ogg")
                                state = STATE_MENU
                                break

                        if session.finished:
                            # Porcentagem congelada no instante do fim,
                            # antes de território transferido/limpo virar
                            # 0.0% na grade (bug do game over zerado).
                            score = session.final_score_percent
                            high_score, new_record = progresso.save_recorde(score, {
                                "nivel": level,
                                "eliminacoes": session.player.kills,
                                "mortes": session.player.deaths,
                                "celulas_conquistadas": session.player.cells_claimed_total,
                                "vitoria": bool(session.won),
                            })
                            new_record = new_record and score > 0
                            main_menu.high_score = high_score
                            if new_record:
                                notify_autosave()
                            if session.won and not session.is_lan:
                                # Avanço de nível da campanha: autosave
                                # imediato, mesmo sem clicar em Próximo.
                                if progresso.save_nivel(
                                        min(level + 1, skin_select.max_level),
                                        ultimo_nivel_conquistado=level):
                                    notify_autosave()
                            if session.won:
                                audio.play("victory")
                            else:
                                audio.play("death")
                            _reasons = {
                                "trail_cut": f"Sua trilha foi cortada por {session.player.last_killer_name or 'um adversário'}.",
                                "captured": f"{session.player.last_killer_name or 'Um adversário'} engoliu você.",
                                "no_space": "Sem espaço livre para renascer.",
                                "disconnect": "Conexão perdida com o anfitrião.",
                                "paint": "Mapa conquistado.",
                                "last_survivor": "Último sobrevivente.",
                            }
                            reason = _reasons.get(session.end_reason or session.player.death_reason or "", "")
                            summary = session.match_summary or [e.to_summary() for e in session.entities]
                            placement = next((i + 1 for i, r in enumerate(summary) if r["id"] == session.player.id), 0)
                            gameover_is_lan = bool(session.is_lan)
                            gameover_scr.set_stats(
                                score,
                                session.player.kills,
                                won=session.won,
                                level=level,
                                state_name=session.state_name,
                                reason=reason,
                                summary=summary,
                                winner_name=session.winner_name,
                                placement=placement,
                                end_reason=session.end_reason,
                                is_lan=session.is_lan,
                                high_score=high_score,
                                new_record=new_record,
                            )
                            _write_save(_save_dict())
                            session.cleanup(keep_lan=session.is_lan)
                            session = None
                            state = STATE_GAMEOVER
                            break

                elif state == STATE_GAMEOVER:
                    gameover_scr.update(dt)

            # desenho: uma vez por frame, depois de simular.
            # Com GPU ligada desenha no frame (a GPU apresenta);
            # desligada, direto na tela como sempre.
            target = frame if gpu.enabled else screen
            if state == STATE_MENU:
                main_menu.draw(target)

            elif state == STATE_SELECT:
                skin_select.draw(target)

            elif state == STATE_LAN_LOBBY:
                lan_lobby.draw(target)

            elif state == STATE_PLAYING and session is not None:
                try:
                    session.draw(target, assets, paused)
                    hud.draw(target, session, paused)
                except Exception as exc:  # noqa: BLE001 — erro desenhando a partida vira log e volta pro menu
                    logger.exception("Erro no draw da partida: %s", exc)
                    session.cleanup()
                    session = None
                    audio.play_track("music_menu.ogg")
                    state = STATE_MENU
                if countdown > 0.0:
                    n = min(3, max(1, math.ceil(countdown)))
                    target.blit(countdown_overlay, (0, 0))
                    num = countdown_nums[n]
                    target.blit(num, num.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 10)))
                    target.blit(countdown_cap, countdown_cap.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 48)))

            elif state == STATE_GAMEOVER:
                gameover_scr.draw(target)

            if _audio_flash_timer > 0.0:
                _audio_flash_timer = max(0.0, _audio_flash_timer - frame_dt)
            _editor_open = (
                (state == STATE_MENU and main_menu._editor is not None)
                or (state == STATE_GAMEOVER and gameover_scr._editor is not None))
            if state not in (STATE_SELECT,) and not _editor_open and (
                    state not in (STATE_MENU, STATE_GAMEOVER)
                    or _audio_flash_timer > 0.0):
                # Menu/game over têm Desenhar Skin no canto do hint:
                # ali ele só aparece no flash de mute/volume.
                _draw_audio_hint(target)

            # ícone de autosave (disquete) por cima, sem roubar foco
            draw_autosave_icon(target)

            # escolha GPU/CPU por cima de tudo (antes da contagem)
            if gpu_prompt_open:
                gpu_prompt.draw(target)

            # apresentação: GPU (pós + partículas) ou flip normal.
            # Se o contexto cair, volta pra janela normal e mostra o
            # frame já desenhado — sem perder o frame nem crashar.
            if gpu.enabled:
                if state != STATE_PLAYING:
                    gpu.eagle_strength = 0.0
                    gpu.speed_lines = 0.0
                    gpu.set_head_glows([])
                if not gpu.present(frame):
                    gpu.fallback_to_normal(fullscreen)
                    screen = pygame.display.get_surface() or screen
                    if in_multiplayer:
                        lan_lobby.gpu_choice = False
                        _sync_gpu_lobby()
                    else:
                        gpu_pref = False
                        _write_save(_save_dict())
                    _sync_gpu_menu()
                    screen.blit(frame, (0, 0))
                    pygame.display.flip()
            else:
                pygame.display.flip()

            # FPS no título, só de 1 em 1s pra não pesar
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