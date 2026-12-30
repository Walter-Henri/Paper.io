"""Modo GPU opcional (1.9.2): padrão desligado, persistência,
escolha GPU/CPU no início da partida e no lobby, fallback sem
moderngl/GPU e delegação das partículas pra camada GPU."""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

import main as main_mod
from src.systems.gpu_effects import GpuEffects, should_ask_gpu_choice
from src.systems.particles import ParticleSystem
from src.ui.gpu_prompt import (
    GpuChoicePrompt, GPU_CHOICE_GPU, GPU_CHOICE_CPU,
    GPU_CHOICE_DONT_SHOW,
)
from src.systems.assets import Assets


class _FakeGpu:
    """GPU ligada de mentira: registra as emissões delegadas."""
    enabled = True

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def _record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return _record


def test_gpu_desligado_por_padrao():
    gpu = GpuEffects()
    assert gpu.enabled is False
    # Save sem as chaves novas: nada liga sozinho.
    data = main_mod._validate_save({})
    assert "gpu_effects" not in data
    # Primeira partida solo com GPU disponível: pergunta.
    assert should_ask_gpu_choice(False, False, False, True) is True


def test_save_persiste_opcao_e_escolha():
    data = main_mod._validate_save({
        "gpu_effects": True,
        "gpu_prompt_dismissed": True,
        "gpu_prompt_repeat": False,
        "interface_theme": "padrao",
        "music_volume": 0.4,
    })
    assert data["gpu_effects"] is True
    assert data["gpu_prompt_dismissed"] is True
    assert data["gpu_prompt_repeat"] is False
    # Campos antigos intactos.
    assert data["interface_theme"] == "padrao"
    assert data["music_volume"] == 0.4
    # Save antigo da pergunta dos 10 minutos não quebra (a chave
    # play_seconds é só ignorada/descartada na próxima gravação).
    old = main_mod._validate_save({
        "gpu_effects": False, "gpu_prompt_dismissed": True,
        "play_seconds": 612.5})
    assert old["gpu_prompt_dismissed"] is True
    # Tipos errados não derrubam nem ligam nada.
    bad = main_mod._validate_save({
        "gpu_effects": "não", "gpu_prompt_repeat": "não"})
    assert bad["gpu_effects"] is False
    assert bad["gpu_prompt_repeat"] is False


def test_pergunta_no_inicio_da_partida_regras():
    ask = should_ask_gpu_choice
    # Primeira vez, GPU disponível: pergunta antes da contagem.
    assert ask(False, False, False, True) is True
    # Sem GPU/moderngl: nunca pergunta, começa direto em CPU.
    assert ask(False, False, False, False) is False
    # "Não mostrar aviso novamente" (incl. save antigo): nunca mais.
    assert ask(False, True, False, True) is False
    assert ask(True, True, True, True) is False
    # Já ativou nas Configurações (save antigo): não pergunta.
    assert ask(True, False, False, True) is False
    # Desmarcou a caixinha: pergunta na próxima, mesmo com GPU on.
    assert ask(True, False, True, True) is True
    assert ask(False, False, True, True) is True


def test_modal_gpu_cpu_caixinha_preselecionada():
    assert GPU_CHOICE_GPU == "GPU"
    assert GPU_CHOICE_CPU == "CPU"
    assert GPU_CHOICE_DONT_SHOW == "Não mostrar aviso novamente"
    prompt = GpuChoicePrompt(Assets())
    prompt.reset()
    # Caixinha vem pré-selecionada a cada abertura.
    assert prompt.dont_show is True
    surf = pygame.Surface((1280, 720))
    prompt.draw(surf)  # desenha sem crash e monta os rects
    assert set(prompt._rects) == {"gpu", "cpu", "checkbox"}
    # ESC cancela sem iniciar a partida.
    esc = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE})
    assert prompt.handle_event(esc) == "cancel"
    # Enter escolhe GPU com a caixinha marcada (não pergunta mais).
    enter = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN})
    assert prompt.handle_event(enter) == ("gpu", True)
    # Desmarcar a caixinha: pergunta de novo na próxima partida.
    rect = prompt._rects["checkbox"]
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": rect.center})
    assert prompt.handle_event(click) is None
    assert prompt.dont_show is False
    rect = prompt._rects["cpu"]
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": rect.center})
    assert prompt.handle_event(click) == ("cpu", False)
    # Reabrir pré-seleciona a caixinha outra vez.
    prompt.reset()
    assert prompt.dont_show is True


def test_lobby_cpu_padrao_e_botao_discreto():
    from src.ui.lan_lobby import LanLobbyScreen
    lobby = LanLobbyScreen(Assets())
    # Entrar no multiplayer: CPU pré-selecionado.
    lobby.gpu_choice = True
    lobby.reset(skin_idx=0)
    assert lobby.gpu_choice is False
    lobby.draw(pygame.Surface((1280, 720)))
    # Botão GPU troca a escolha da sessão (ação pro main aplicar).
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {"button": 1, "pos": lobby._btn_gpu.center})
    assert lobby.handle_event(click) == "gpu_on"
    assert lobby.gpu_choice is True
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {"button": 1, "pos": lobby._btn_cpu.center})
    assert lobby.handle_event(click) == "gpu_off"
    assert lobby.gpu_choice is False
    # Indisponível: não bloqueia o lobby, mostra o motivo.
    lobby.gpu_available = False
    lobby.gpu_unavailable_reason = "biblioteca moderngl não instalada"
    click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {"button": 1, "pos": lobby._btn_gpu.center})
    assert lobby.handle_event(click) == "gpu_unavailable"
    assert lobby.gpu_choice is False
    assert "moderngl" in lobby.error_msg
    # Host e cliente desenham com o botão sem crash.
    lobby.gpu_available = True
    lobby.mode = "host"
    lobby.server = None
    lobby.draw(pygame.Surface((1280, 720)))
    lobby.mode = "client_wait"
    lobby.client = None
    lobby.draw(pygame.Surface((1280, 720)))


def test_fallback_sem_moderngl(monkeypatch):
    import src.systems.gpu_effects as ge
    monkeypatch.setattr(ge, "moderngl_import_error",
                        lambda: "ModuleNotFoundError: moderngl")
    gpu = GpuEffects()
    assert gpu.probe() is False
    assert gpu.unavailable_reason
    # present desligado não faz nada e não crasha.
    assert gpu.present(pygame.Surface((1280, 720))) is False


def test_enable_falha_volta_pro_normal(monkeypatch):
    # Janela GL impossível (dummy): enable devolve False, marca
    # indisponível e restaura uma janela normal utilizável.
    gpu = GpuEffects()
    assert gpu.enable() is False
    assert gpu.enabled is False
    assert gpu.available is False
    assert pygame.display.get_surface() is not None


def test_particulas_delegam_pra_gpu_ligada():
    fake = _FakeGpu()
    ps = ParticleSystem(gpu=fake)
    ps.emit_burst(10, 20, (255, 0, 0), count=5)
    ps.emit_combo(10, 20, (255, 165, 0), (255, 60, 60),
                  radius=180, combo_id="bomba_colossal")
    ps.emit_teleport(0, 0, 100, 100)
    ps.emit_death(5, 5, (0, 255, 0))
    ps.update(0.016)
    names = [c[0] for c in fake.calls]
    assert names == ["emit_burst", "emit_combo", "emit_teleport",
                     "emit_death", "update"]
    # Nada foi parar nas filas CPU.
    assert len(ps.particles) == 0 and len(ps.rings) == 0
    combo_kwargs = fake.calls[1][2]
    assert combo_kwargs["combo_id"] == "bomba_colossal"


def test_particulas_cpu_intactas_sem_gpu():
    ps = ParticleSystem()
    ps.emit_burst(10, 20, (255, 0, 0), count=5)
    assert len(ps.particles) == 5
    ps.emit_combo(10, 20, (1, 2, 3), (4, 5, 6), combo_id="vortice")
    assert len(ps.rings) == 2


def test_emissao_gpu_acumula_milhares():
    # Sem contexto GL: emitir só enche os arrays (desenho é no
    # present). Combos geram ordens de magnitude mais partículas.
    gpu = GpuEffects()
    gpu.emit_combo(640, 360, (255, 165, 0), (255, 60, 60),
                   radius=180, combo_id="bomba_colossal")
    assert gpu.alive_particles() > 1500
    gpu.emit_teleport(100, 100, 900, 500)
    assert gpu.alive_particles() > 2500
    gpu.update(2.0)
    assert gpu.alive_particles() == 0
    gpu.clear()
    assert gpu.alive_particles() == 0


def test_settings_tem_opcao_gpu():
    from src.ui.menus import MainMenu
    menu = MainMenu(Assets())
    menu.show_settings = True
    menu.draw(pygame.Surface((1280, 720)))
    assert "gpu" in menu._settings_btn_rects
    # Disponível: ativar devolve a ação pro main ligar a camada.
    menu.gpu_available = True
    assert menu._activate_setting("gpu") == "toggle_gpu"
    # Indisponível: clique TENTA DE NOVO (a falha pode ter sido
    # transitória; travar a sessão era o bug do "Indisponível").
    menu.gpu_available = False
    menu.gpu_unavailable_reason = "biblioteca moderngl não instalada"
    assert menu._activate_setting("gpu") == "toggle_gpu"
    menu.draw(pygame.Surface((1280, 720)))  # estado indisponível desenha


def test_motivo_indisponivel_diz_o_que_faltou(monkeypatch):
    # Sem moderngl: o motivo nomeia a biblioteca E a versão do
    # Python que roda o jogo (era um genérico que não ajudava).
    import src.systems.gpu_effects as ge
    monkeypatch.setattr(
        ge, "moderngl_import_error",
        lambda: "ModuleNotFoundError: No module named 'moderngl'")
    gpu = GpuEffects()
    assert gpu.probe() is False
    assert "moderngl" in gpu.unavailable_reason
    assert f"{sys.version_info.major}.{sys.version_info.minor}" \
        in gpu.unavailable_reason
    assert "iniciar" in gpu.unavailable_reason


def test_enable_sem_moderngl_motivo_e_retry(monkeypatch):
    # enable sem moderngl: False com motivo claro, janela intacta,
    # e uma segunda chamada tenta de novo (não fica travado).
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "moderngl":
            raise ModuleNotFoundError("No module named 'moderngl'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    gpu = GpuEffects()
    assert gpu.enable() is False
    assert "moderngl" in gpu.unavailable_reason
    assert pygame.display.get_surface() is not None
    assert gpu.enable() is False  # retry executa, não é bloqueado
    assert gpu.enabled is False


def test_enable_tenta_perfis_ate_o_driver_aceitar(monkeypatch):
    # Notebook híbrido: core 3.3 recusado, compatibility aceito.
    gpu = GpuEffects()
    tried = []

    def fake_create(fullscreen, profile="core"):
        tried.append(profile)
        if profile == "core":
            raise RuntimeError("contexto core recusado")

    monkeypatch.setattr(gpu, "_create_window", fake_create)
    monkeypatch.setattr(gpu, "_init_gl",
                        lambda: setattr(gpu, "renderer_name", "Fake GPU"))
    assert gpu.enable() is True
    assert tried == ["core", "compatibility"]
    assert gpu.available is True and gpu.unavailable_reason == ""


def test_enable_todos_perfis_falham_fallback_com_motivo(monkeypatch):
    gpu = GpuEffects()
    tried = []

    def fake_create(fullscreen, profile="core"):
        tried.append(profile)
        raise RuntimeError("sem contexto OpenGL")

    monkeypatch.setattr(gpu, "_create_window", fake_create)
    assert gpu.enable() is False
    assert tried == ["core", "compatibility", "driver"]
    assert "OpenGL" in gpu.unavailable_reason
    assert pygame.display.get_surface() is not None
    # Retry continua possível depois da falha total.
    assert gpu.enable() is False
    assert tried == ["core", "compatibility", "driver"] * 2


def test_scripts_instalam_moderngl_verificado():
    # Regressão do relato: instalação com erro escondido (--quiet)
    # e sem reverificar o import fazia o modo GPU nascer
    # "Indisponível" sem motivo. Os scripts têm que mostrar o erro
    # e conferir o import no mesmo .venv que roda o jogo.
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    bat = open(os.path.join(root, "iniciar.bat"),
               encoding="utf-8").read()
    sh = open(os.path.join(root, "iniciar.sh"), encoding="utf-8").read()
    req = open(os.path.join(root, "requirements.txt"),
               encoding="utf-8").read()
    # moderngl é dependência real da lista, não só comentário.
    assert any(line.strip().startswith("moderngl")
               for line in req.splitlines()
               if not line.strip().startswith("#"))
    for script in (bat, sh):
        assert 'install "moderngl>=5.8" --quiet' not in script
        assert "import moderngl" in script  # reverificação do import


def test_request_vsync_usa_setter_quando_existe(monkeypatch):
    # Regressão do piscar: janela GL sem vsync dessincroniza do
    # painel. request_vsync tem que pedir swap interval 1.
    from src.systems import gpu_effects as ge
    calls = []
    monkeypatch.setattr(pygame.display, "gl_set_swap_interval",
                        lambda n: calls.append(n), raising=False)
    assert ge.request_vsync() is True
    assert calls == [1]


def test_present_um_flip_por_frame_e_texturas_alternadas(monkeypatch):
    # Um único swap por frame e ping-pong de textura: nunca escreve
    # na textura do frame anterior (frame parcial piscando).
    import numpy as np
    gpu = GpuEffects()
    gpu.enabled = True

    class _Uniform:
        value = None

    class _Prog(dict):
        def __getitem__(self, key):
            return self.setdefault(key, _Uniform())

    class _Tex:
        def __init__(self):
            self.writes = 0
            self.uses = 0

        def write(self, data):
            self.writes += 1

        def use(self, loc):
            self.uses += 1

    class _Ctx:
        viewport = None
        blend_func = None

        def clear(self, *a):
            pass

        def enable(self, *a):
            pass

        def disable(self, *a):
            pass

    class _Mgl:
        BLEND = ONE = TRIANGLES = POINTS = 1

    class _Vao:
        def render(self, *a, **k):
            pass

    gpu._ctx = _Ctx()
    gpu._moderngl = _Mgl()
    gpu._texs = [_Tex(), _Tex()]
    gpu._post_prog = _Prog()
    gpu._particle_prog = _Prog()
    gpu._quad_vao = _Vao()
    gpu._life = np.zeros(4, dtype=np.float32)
    flips = []
    monkeypatch.setattr(pygame.display, "flip",
                        lambda: flips.append(1))
    frame = pygame.Surface((1280, 720))
    for _ in range(4):
        assert gpu.present(frame) is True
    assert len(flips) == 4  # exatamente um swap por frame
    assert [t.writes for t in gpu._texs] == [2, 2]  # alternou
    assert [t.uses for t in gpu._texs] == [2, 2]
