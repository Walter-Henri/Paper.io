# Pra que serve este arquivo:
# Camada OPCIONAL de efeitos na placa de vídeo (OpenGL via moderngl).
# O jogo continua desenhando tudo no Pygame (CPU); com o modo GPU
# ligado, o frame pronto vira textura e a GPU aplica pós-processamento
# (bloom, vinheta, ondas de choque que distorcem a tela, vento da
# Visão de Águia, linhas de velocidade) e desenha milhares de
# partículas com brilho aditivo por cima.
#
# Regras de ouro:
# - Desligado por padrão. Desligado, este módulo não muda NADA.
# - Sem moderngl, sem GPU ou com driver quebrado: fallback total pro
#   caminho normal, sem crash (inclusive se o contexto cair no meio).
# - Efeito é só visual local: nunca muda gameplay nem snapshot LAN.

from __future__ import annotations
import logging
import math
import os
import sys
from typing import List, Optional, Sequence, Tuple

import numpy as np
import pygame

from src.config.game_config import SCREEN_WIDTH, SCREEN_HEIGHT

logger = logging.getLogger(__name__)

Color = Tuple[int, int, int]

# Teto de partículas GPU vivas ao mesmo tempo (CPU usa 800).
GPU_MAX_PARTICLES = 8192
# Ondas de choque simultâneas no shader de pós-processamento.
GPU_MAX_WAVES = 8

# Pergunta dos 10 minutos: tempo de partida acumulado até perguntar.
# A variável de ambiente encurta o prazo pra testar a pergunta rápido
# (ex.: PAPERWORLDS_GPU_PROMPT_SECONDS=20) sem esperar 10 minutos.
GPU_PROMPT_DEFAULT_SECONDS = 600.0


def gpu_prompt_threshold() -> float:
    raw = os.environ.get("PAPERWORLDS_GPU_PROMPT_SECONDS", "")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return GPU_PROMPT_DEFAULT_SECONDS
    return value if value > 0 else GPU_PROMPT_DEFAULT_SECONDS


def request_vsync() -> bool:
    """Pede vsync (swap interval 1) pra janela OpenGL atual.

    Sem isso o swap não sincroniza com o refresh do painel e a tela
    pisca/tearing, principalmente em notebook. O pygame 2.6 não expõe
    gl_set_swap_interval, então chama SDL_GL_SetSwapInterval via
    ctypes na SDL2 que o próprio pygame carrega. Qualquer falha é
    silenciosa: devolve False e o jogo segue sem vsync, sem crash.
    """
    setter = getattr(pygame.display, "gl_set_swap_interval", None)
    if setter is not None:
        try:
            setter(1)
            return True
        except Exception:
            pass
    try:
        import ctypes
        import ctypes.util
        candidates = []
        pkg_dir = os.path.dirname(os.path.abspath(pygame.__file__))
        for name in ("SDL2.dll", "libSDL2-2.0.so.0", "libSDL2.dylib"):
            path = os.path.join(pkg_dir, name)
            if os.path.exists(path):
                candidates.append(path)
        found = ctypes.util.find_library("SDL2")
        if found:
            candidates.append(found)
        candidates.append(None)  # símbolos já no processo
        for cand in candidates:
            try:
                lib = ctypes.CDLL(cand) if cand else ctypes.CDLL(None)
                fn = lib.SDL_GL_SetSwapInterval
            except Exception:
                continue
            fn.argtypes = [ctypes.c_int]
            fn.restype = ctypes.c_int
            if fn(1) == 0:
                return True
    except Exception:
        pass
    return False


def should_prompt_gpu(play_seconds: float, enabled: bool,
                      dismissed: bool, available: bool,
                      threshold: Optional[float] = None) -> bool:
    """A pergunta dos 10 minutos só aparece uma vez na vida: nunca se
    já ativou, nunca se escolheu "não mostrar mais", nunca sem GPU."""
    if enabled or dismissed or not available:
        return False
    limit = gpu_prompt_threshold() if threshold is None else threshold
    return play_seconds >= limit


def moderngl_import_error() -> Optional[str]:
    """None se o moderngl importa neste Python; senão o erro exato
    (tipo + mensagem) — é o que separa "não instalado" de "instalado
    mas a DLL não carrega", que pedem correções diferentes."""
    try:
        import importlib
        importlib.import_module("moderngl")
        return None
    except Exception as exc:  # noqa: BLE001 — diagnóstico é o ponto
        return f"{type(exc).__name__}: {exc}"


def moderngl_importable() -> bool:
    return moderngl_import_error() is None


def _python_tag() -> str:
    v = sys.version_info
    return f"Python {v.major}.{v.minor}.{v.micro}"


def log_gpu_diagnostic() -> None:
    """Uma linha de diagnóstico na inicialização: qual Python está
    rodando o jogo e se o moderngl existe NELE. Sem isso, um
    "Indisponível" no menu não diz se faltou instalar, se instalou
    em outro Python ou se o driver recusou o contexto."""
    err = moderngl_import_error()
    if err is None:
        import moderngl
        logger.info("Diagnóstico GPU: %s (%s) | moderngl %s presente",
                    _python_tag(), sys.executable,
                    getattr(moderngl, "__version__", "?"))
    else:
        logger.warning(
            "Diagnóstico GPU: %s (%s) | moderngl AUSENTE neste "
            "Python (%s). Rode pelo iniciar.bat/iniciar.sh, que "
            "instala no .venv do jogo.", _python_tag(),
            sys.executable, err)


# ----------------------------------------------------------------------
# Shaders
# ----------------------------------------------------------------------
_QUAD_VS = """
#version 330
in vec2 in_pos;
in vec2 in_uv;
out vec2 v_uv;
void main() {
    v_uv = in_uv;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

_POST_FS = """
#version 330
uniform sampler2D tex;
uniform float time;
uniform vec2 texel;
uniform vec4 waves[8];       // xy = centro (uv), z = raio, w = força
uniform vec3 wave_colors[8];
uniform vec4 flash;          // rgb + intensidade
uniform float eagle;         // 0..1 vento da Visão de Águia
uniform float speed_lines;   // 0..1 linhas do Deslize Turbo
uniform vec2 speed_dir;
in vec2 v_uv;
out vec4 f_color;

vec3 bright(vec3 c) {
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    return c * smoothstep(0.55, 1.0, lum);
}

void main() {
    vec2 uv = v_uv;
    float aspect = 1280.0 / 720.0;
    vec3 wave_glow = vec3(0.0);
    // Ondas de choque: distorce a imagem na frente da onda e
    // acende um anel de luz na cor do efeito.
    for (int i = 0; i < 8; i++) {
        float strength = waves[i].w;
        if (strength <= 0.001) continue;
        vec2 d = (uv - waves[i].xy) * vec2(aspect, 1.0);
        float dist = length(d);
        float radius = waves[i].z;
        float band = exp(-pow((dist - radius) * 34.0, 2.0));
        vec2 dir = dist > 0.0001 ? d / dist : vec2(0.0);
        uv -= dir * band * 0.018 * strength / vec2(aspect, 1.0);
        wave_glow += wave_colors[i] * band * 0.42 * strength;
    }
    vec3 col = texture(tex, uv).rgb;
    // Bloom barato: soma os brilhantes ao redor (12 toques).
    vec3 bloom = vec3(0.0);
    float total = 0.0;
    for (int i = -2; i <= 2; i++) {
        for (int j = -2; j <= 2; j++) {
            if (i == 0 && j == 0) continue;
            float w = 1.0 / (1.0 + float(i * i + j * j));
            bloom += bright(texture(tex, uv + vec2(float(i), float(j))
                                     * texel * 3.0).rgb) * w;
            total += w;
        }
    }
    col += bloom / total * 0.60;
    col += wave_glow;
    // Saturação/contraste suaves: o "upgrade" geral de cor.
    float lum = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(lum), col, 1.10);
    col = (col - 0.5) * 1.04 + 0.5;
    // Vinheta suave sempre; vento ciano nas bordas na Visão de Águia.
    vec2 centered = uv - 0.5;
    float vig = smoothstep(0.95, 0.35, length(centered * vec2(1.15, 1.35)));
    col *= mix(0.82, 1.0, vig);
    if (eagle > 0.001) {
        float edge = smoothstep(0.28, 0.52, max(abs(centered.x),
                                                 abs(centered.y) * 1.4));
        float streak = pow(0.5 + 0.5 * sin((uv.y * 90.0)
                                           + sin(uv.x * 14.0 + time * 3.0)
                                           + time * 22.0), 6.0);
        col += vec3(0.35, 0.75, 1.0) * edge * streak * 0.35 * eagle;
        col = mix(col, vec3(0.02, 0.10, 0.16), edge * 0.35 * eagle);
    }
    // Linhas de velocidade do Deslize Turbo (radiais, nas bordas).
    if (speed_lines > 0.001) {
        vec2 p = centered * vec2(aspect, 1.0);
        float ang = atan(p.y, p.x);
        float radial = smoothstep(0.25, 0.75, length(p));
        float lines = pow(0.5 + 0.5 * sin(ang * 42.0
                                          + sin(length(p) * 18.0
                                                - time * 30.0) * 2.0), 8.0);
        col += vec3(0.55, 0.85, 1.0) * lines * radial
               * 0.30 * speed_lines;
    }
    col += flash.rgb * flash.a;
    f_color = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

_PARTICLE_VS = """
#version 330
uniform vec2 cam_translate;  // mundo -> tela: tela = mundo*escala + translate
uniform float cam_scale;
uniform float px_scale;      // viewport / 1280 (tela cheia maior = ponto maior)
in vec2 in_pos;
in vec4 in_color;
in float in_size;
out vec4 v_color;
void main() {
    vec2 screen = in_pos * cam_scale + cam_translate;
    vec2 clip = screen / vec2(1280.0, 720.0) * 2.0 - 1.0;
    gl_Position = vec4(clip.x, -clip.y, 0.0, 1.0);
    gl_PointSize = max(1.0, in_size * cam_scale * px_scale);
    v_color = in_color;
}
"""

_PARTICLE_FS = """
#version 330
in vec4 v_color;
out vec4 f_color;
void main() {
    vec2 d = gl_PointCoord - 0.5;
    float fall = smoothstep(0.5, 0.0, length(d));
    float a = v_color.a * fall;
    f_color = vec4(v_color.rgb * a, a);
}
"""


class GpuEffects:
    """Camada de efeitos na GPU. Interface simples pro resto do jogo:
    enable()/disable(), emit_* (mesmas assinaturas do ParticleSystem,
    com contagens bem maiores), update(dt), present(frame)."""

    def __init__(self) -> None:
        self.enabled = False
        # None = ainda não testou; True/False depois de tentar ligar.
        self.available: Optional[bool] = None
        self.unavailable_reason = ""
        self.renderer_name = ""
        self._ctx = None
        self._moderngl = None
        # Duas texturas alternadas (ping-pong): nunca escreve na
        # textura que o frame anterior ainda pode estar exibindo.
        self._texs: list = []
        self._tex_idx = 0
        self.vsync_active = False
        self._quad_vao = None
        self._post_prog = None
        self._particle_prog = None
        self._particle_vbo = None
        self._particle_vao = None
        self._glow_vbo = None
        self._glow_vao = None
        self._time = 0.0
        # Transformação mundo -> tela (normal ou Visão de Águia).
        self._cam_translate = (0.0, 0.0)
        self._cam_scale = 1.0
        self.eagle_strength = 0.0
        self.speed_lines = 0.0
        self._speed_dir = (1.0, 0.0)
        self._flash = [0.0, 0.0, 0.0, 0.0]
        self._waves: List[dict] = []
        self._head_glows: List[Tuple[float, float, Color, float]] = []
        # Partículas em arrays numpy (simulação vetorizada, desenho GPU).
        n = GPU_MAX_PARTICLES
        self._pos = np.zeros((n, 2), dtype=np.float32)
        self._vel = np.zeros((n, 2), dtype=np.float32)
        self._life = np.zeros(n, dtype=np.float32)
        self._max_life = np.ones(n, dtype=np.float32)
        self._color = np.zeros((n, 4), dtype=np.float32)
        self._size = np.ones(n, dtype=np.float32)
        self._gravity = np.zeros(n, dtype=np.float32)
        self._drag = np.zeros(n, dtype=np.float32)
        self._head = 0  # anel: sobrescreve a mais velha

    # ---------------- disponibilidade / liga-desliga ----------------
    def probe(self) -> bool:
        """Disponível = moderngl importa NESTE Python. O contexto de
        verdade só é provado ao ligar; se falhar lá, available vira
        False — mas clicar de novo tenta outra vez (enable não é
        bloqueado pelo available)."""
        if self.available is None:
            err = moderngl_import_error()
            if err is None:
                self.available = True
            else:
                self.available = False
                self.unavailable_reason = (
                    f"biblioteca moderngl não instalada neste "
                    f"{_python_tag()} — rode pelo iniciar.bat/"
                    f"iniciar.sh")
                logger.warning("GPU indisponível: %s (%s, %s)",
                               err, _python_tag(), sys.executable)
        return bool(self.available)

    def enable(self, fullscreen: bool = False) -> bool:
        """Cria a janela OpenGL e os recursos. Tenta perfis de
        contexto do mais exigente pro mais permissivo (notebook
        híbrido Intel+NVIDIA às vezes recusa o core 3.3 forçado e
        aceita o que o driver decide). Qualquer falha total volta
        pra janela normal e devolve False (fallback total) — e
        clicar de novo tenta outra vez, sem travar a sessão."""
        if self.enabled:
            return True
        try:
            import moderngl
        except Exception as exc:  # noqa: BLE001 — fallback é o ponto
            logger.warning("Modo GPU indisponível: moderngl não "
                           "importa neste %s (%s): %s",
                           _python_tag(), sys.executable, exc,
                           exc_info=True)
            self.available = False
            self.unavailable_reason = (
                f"biblioteca moderngl não instalada neste "
                f"{_python_tag()} — rode pelo iniciar.bat/iniciar.sh")
            self.enabled = False
            return False
        self._moderngl = moderngl
        last_exc: Optional[Exception] = None
        for profile in ("core", "compatibility", "driver"):
            try:
                self._create_window(fullscreen, profile)
                self._init_gl()
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "Modo GPU: perfil %r falhou (%s); tentando o "
                    "próximo", profile, exc, exc_info=True)
                self._release_gl()
                continue
            self.available = True
            self.enabled = True
            self.unavailable_reason = ""
            logger.info("Modo GPU ligado (%s, perfil %s)",
                        self.renderer_name, profile)
            return True
        logger.warning("Modo GPU indisponível em todos os perfis: %s",
                       last_exc)
        self.available = False
        self.unavailable_reason = (
            f"driver recusou o contexto OpenGL ({last_exc})"[:160])
        self.enabled = False
        self._release_gl()
        self._restore_normal_window(fullscreen)
        return False

    def disable(self, fullscreen: bool = False) -> None:
        if not self.enabled:
            return
        self.enabled = False
        self._release_gl()
        self._restore_normal_window(fullscreen)
        self.clear()

    def fallback_to_normal(self, fullscreen: bool = False) -> None:
        """Contexto caiu no meio: solta o GL e volta pra janela
        normal do Pygame, sem perder o frame já desenhado."""
        self.enabled = False
        self._release_gl()
        self._restore_normal_window(fullscreen)
        self.clear()

    def set_fullscreen(self, fullscreen: bool) -> bool:
        """Recria a janela GL em tela cheia/janela, mantendo partículas."""
        if not self.enabled:
            return False
        last_exc: Optional[Exception] = None
        for profile in ("core", "compatibility", "driver"):
            try:
                self._release_gl()
                self._create_window(fullscreen, profile)
                self._init_gl()
                return True
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "GPU: perfil %r falhou ao trocar tela cheia "
                    "(%s); tentando o próximo", profile, exc,
                    exc_info=True)
        logger.warning("GPU caiu ao trocar tela cheia: %s", last_exc)
        self.enabled = False
        self.available = False
        self.unavailable_reason = (
            f"driver recusou o contexto OpenGL ({last_exc})"[:160])
        self._release_gl()
        self._restore_normal_window(fullscreen)
        return False

    def _create_window(self, fullscreen: bool,
                       profile: str = "core") -> None:
        # Atributos antes do set_mode. "core": 3.3 core forçado.
        # "compatibility": 3.3 sem perfil core (driver híbrido
        # costuma aceitar). "driver": não força versão nem perfil,
        # o driver entrega o melhor que tem (shaders são 330, então
        # contexto abaixo disso falha na compilação e cai no
        # fallback — nunca crash).
        try:
            if profile == "core":
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MAJOR_VERSION, 3)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MINOR_VERSION, 3)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_PROFILE_MASK,
                    pygame.GL_CONTEXT_PROFILE_CORE)
            elif profile == "compatibility":
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MAJOR_VERSION, 3)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MINOR_VERSION, 3)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_PROFILE_MASK,
                    pygame.GL_CONTEXT_PROFILE_COMPATIBILITY)
            else:  # driver decide
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MAJOR_VERSION, 0)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_MINOR_VERSION, 0)
                pygame.display.gl_set_attribute(
                    pygame.GL_CONTEXT_PROFILE_MASK, 0)
            pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
        except pygame.error:
            pass  # driver decide; o create_context valida depois
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if fullscreen:
            flags |= pygame.FULLSCREEN
            info = pygame.display.Info()
            size = (info.current_w, info.current_h)
        else:
            size = (SCREEN_WIDTH, SCREEN_HEIGHT)
        pygame.display.set_mode(size, flags)

    def _restore_normal_window(self, fullscreen: bool) -> None:
        flags = pygame.DOUBLEBUF | pygame.SCALED
        if fullscreen:
            flags |= pygame.FULLSCREEN
        try:
            pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT),
                                    flags, vsync=1)
        except pygame.error:
            try:
                pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT),
                                        flags)
            except pygame.error:
                pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))

    def _init_gl(self) -> None:
        mgl = self._moderngl
        # standalone=False explícito: anexa ao contexto que o
        # SDL/Pygame acabou de criar na janela, nunca cria um
        # contexto escondido separado.
        ctx = mgl.create_context(standalone=False)
        self._ctx = ctx
        # Sem isto o perfil core ignora gl_PointSize (ponto = 1 px).
        ctx.enable(mgl.PROGRAM_POINT_SIZE)
        self.renderer_name = str(ctx.info.get("GL_RENDERER", "GPU"))
        # Vsync na janela GL: sem ele o swap dessincroniza do painel
        # e a tela pisca. Pedido a cada janela recriada (ligar,
        # tela cheia); recusa do driver não é erro fatal.
        self.vsync_active = request_vsync()
        logger.info("Modo GPU vsync: %s",
                    "ligado" if self.vsync_active else "recusado")
        self._texs = []
        for _ in range(2):
            tex = ctx.texture((SCREEN_WIDTH, SCREEN_HEIGHT), 4)
            tex.filter = (mgl.LINEAR, mgl.LINEAR)
            self._texs.append(tex)
        self._tex_idx = 0
        self._post_prog = ctx.program(vertex_shader=_QUAD_VS,
                                      fragment_shader=_POST_FS)
        quad = np.array([
            -1, -1, 0, 0,   1, -1, 1, 0,   -1, 1, 0, 1,
             1, -1, 1, 0,   1,  1, 1, 1,  -1, 1, 0, 1,
        ], dtype=np.float32)
        quad_vbo = ctx.buffer(quad.tobytes())
        self._quad_vao = ctx.vertex_array(
            self._post_prog, [(quad_vbo, "2f 2f", "in_pos", "in_uv")])
        self._particle_prog = ctx.program(
            vertex_shader=_PARTICLE_VS, fragment_shader=_PARTICLE_FS)
        self._particle_vbo = ctx.buffer(
            reserve=GPU_MAX_PARTICLES * 7 * 4, dynamic=True)
        self._particle_vao = ctx.vertex_array(
            self._particle_prog,
            [(self._particle_vbo, "2f 4f 1f",
              "in_pos", "in_color", "in_size")])
        self._glow_vbo = ctx.buffer(reserve=64 * 7 * 4, dynamic=True)
        self._glow_vao = ctx.vertex_array(
            self._particle_prog,
            [(self._glow_vbo, "2f 4f 1f",
              "in_pos", "in_color", "in_size")])

    def _release_gl(self) -> None:
        for obj in (self._quad_vao, self._particle_vao, self._glow_vao,
                    self._particle_vbo, self._glow_vbo, *self._texs,
                    self._post_prog, self._particle_prog):
            try:
                if obj is not None:
                    obj.release()
            except Exception:
                pass
        self._quad_vao = self._particle_vao = self._glow_vao = None
        self._particle_vbo = self._glow_vbo = None
        self._texs = []
        self._tex_idx = 0
        self.vsync_active = False
        self._post_prog = self._particle_prog = None
        if self._ctx is not None:
            try:
                self._ctx.release()
            except Exception:
                pass
            self._ctx = None

    # ---------------- estado por frame ----------------
    def clear(self) -> None:
        self._life[:] = 0.0
        self._waves.clear()
        self._head_glows = []
        self._flash = [0.0, 0.0, 0.0, 0.0]
        self.eagle_strength = 0.0
        self.speed_lines = 0.0

    def set_camera(self, translate: Tuple[float, float],
                   scale: float) -> None:
        self._cam_translate = (float(translate[0]), float(translate[1]))
        self._cam_scale = float(scale)

    def set_head_glows(self, glows: Sequence[Tuple[float, float,
                                                   Color, float]]) -> None:
        """Brilho suave sob as cabeças: (x, y, cor, raio) em mundo."""
        self._head_glows = list(glows)[:64]

    def alive_particles(self) -> int:
        return int(np.count_nonzero(self._life > 0))

    def update(self, dt: float) -> None:
        self._time += dt
        alive = self._life > 0
        if alive.any():
            drag_factor = np.exp(-self._drag[alive] * dt)
            self._vel[alive] *= drag_factor[:, None]
            self._vel[alive, 1] += self._gravity[alive] * dt
            self._pos[alive] += self._vel[alive] * dt
            self._life[alive] -= dt
        for wave in self._waves:
            wave["age"] += dt
        self._waves = [w for w in self._waves if w["age"] < w["life"]]
        if self._flash[3] > 0:
            self._flash[3] = max(0.0, self._flash[3] - dt * 2.6)

    # ---------------- emissão (assinaturas do ParticleSystem) -------
    def _spawn(self, pos, vel, life, color, size, gravity=0.0,
               drag=0.0, alpha=1.0) -> None:
        count = len(pos)
        if count == 0:
            return
        count = min(count, GPU_MAX_PARTICLES)
        idx = (self._head + np.arange(count)) % GPU_MAX_PARTICLES
        self._head = int((self._head + count) % GPU_MAX_PARTICLES)
        self._pos[idx] = pos[:count]
        self._vel[idx] = vel[:count]
        self._life[idx] = life[:count]
        self._max_life[idx] = np.maximum(life[:count], 0.01)
        rgba = np.empty((count, 4), dtype=np.float32)
        rgba[:, 0] = color[0] / 255.0
        rgba[:, 1] = color[1] / 255.0
        rgba[:, 2] = color[2] / 255.0
        rgba[:, 3] = alpha
        self._color[idx] = rgba
        self._size[idx] = size[:count] * 1.9
        self._gravity[idx] = gravity
        self._drag[idx] = drag

    def _burst(self, x, y, color, count, speed, life,
               size=(3.0, 9.0), gravity=30.0, drag=1.6,
               dir_angle=None, spread=math.tau, alpha=1.0) -> None:
        rng = np.random.default_rng()
        if dir_angle is None:
            angles = rng.uniform(0, math.tau, count)
        else:
            angles = dir_angle + rng.uniform(-spread / 2, spread / 2,
                                             count)
        speeds = rng.uniform(speed * 0.25, speed, count)
        pos = np.empty((count, 2), dtype=np.float32)
        pos[:, 0] = x + rng.uniform(-3, 3, count)
        pos[:, 1] = y + rng.uniform(-3, 3, count)
        vel = np.stack([np.cos(angles) * speeds,
                        np.sin(angles) * speeds], axis=1)
        lives = rng.uniform(life * 0.45, life, count)
        sizes = rng.uniform(size[0], size[1], count)
        self._spawn(pos, vel.astype(np.float32),
                    lives.astype(np.float32), color,
                    sizes.astype(np.float32),
                    gravity=gravity, drag=drag, alpha=alpha)

    def _ring_particles(self, x, y, color, count, speed, life,
                        size=(3.0, 7.0), inward=False) -> None:
        rng = np.random.default_rng()
        angles = np.linspace(0, math.tau, count, endpoint=False)
        angles = angles + rng.uniform(-0.03, 0.03, count)
        speeds = rng.uniform(speed * 0.85, speed * 1.15, count)
        start_r = speed * life * 0.9 if inward else 4.0
        pos = np.stack([x + np.cos(angles) * start_r,
                        y + np.sin(angles) * start_r], axis=1)
        sign = -1.0 if inward else 1.0
        vel = np.stack([np.cos(angles) * speeds * sign,
                        np.sin(angles) * speeds * sign], axis=1)
        lives = rng.uniform(life * 0.8, life, count)
        sizes = rng.uniform(size[0], size[1], count)
        self._spawn(pos.astype(np.float32), vel.astype(np.float32),
                    lives.astype(np.float32), color,
                    sizes.astype(np.float32), gravity=0.0, drag=0.7)

    def _shockwave(self, x, y, color, max_radius, life=0.55,
                   strength=1.0) -> None:
        # Centro guardado em mundo; convertido pra uv no present()
        # com a câmera daquele frame (a onda acompanha o mundo).
        self._waves.append({
            "x": float(x), "y": float(y), "color": color,
            "max_r": float(max_radius), "life": float(life),
            "age": 0.0, "strength": float(strength),
        })
        del self._waves[:-GPU_MAX_WAVES]

    def _flash_at(self, color, intensity=0.35) -> None:
        self._flash = [color[0] / 255.0, color[1] / 255.0,
                       color[2] / 255.0,
                       max(self._flash[3], intensity)]

    def emit_burst(self, x, y, color, count=20, speed=120.0,
                   life=0.6) -> None:
        # Mesma chamada do CPU, ~10× partículas com glow.
        self._burst(x, y, color, count * 10, speed * 1.25,
                    life * 1.35)
        self._burst(x, y, (255, 255, 255), max(6, count // 2),
                    speed * 0.7, life * 0.7, size=(2.0, 5.0))

    def emit_ring(self, x, y, color, max_radius=48.0,
                  life=0.35) -> None:
        speed = max_radius / max(life, 0.05)
        self._ring_particles(x, y, color, 90, speed, life * 1.3)
        self._shockwave(x, y, color, max_radius, life=life * 1.5,
                        strength=0.55)

    def emit_claim(self, points, color) -> None:
        if not points:
            return
        step = max(1, len(points) // 40)
        for px, py in points[::step]:
            self._burst(px, py, color, 26, 95, 0.7,
                        size=(2.5, 7.0), gravity=-25.0)
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        self._shockwave(cx, cy, color, 120.0, life=0.6, strength=0.5)

    def emit_death(self, x, y, color) -> None:
        self._burst(x, y, color, 420, 300, 1.15, size=(3.0, 11.0))
        self._burst(x, y, (255, 255, 255), 140, 190, 0.8)
        self._ring_particles(x, y, color, 130, 260, 0.7)
        self._shockwave(x, y, color, 130.0, life=0.65, strength=0.9)
        self._flash_at(color, 0.22)

    def emit_teleport(self, x1, y1, x2, y2,
                      color=(255, 200, 40)) -> None:
        white = (255, 246, 214)
        for (x, y) in ((x1, y1), (x2, y2)):
            # Coluna de partículas ascendentes + clarão + anel.
            rng = np.random.default_rng()
            count = 260
            pos = np.stack([x + rng.uniform(-16, 16, count),
                            y + rng.uniform(-8, 14, count)], axis=1)
            vel = np.stack([rng.uniform(-35, 35, count),
                            rng.uniform(-260, -90, count)], axis=1)
            lives = rng.uniform(0.45, 0.95, count)
            sizes = rng.uniform(2.5, 8.0, count)
            self._spawn(pos.astype(np.float32),
                        vel.astype(np.float32),
                        lives.astype(np.float32), color,
                        sizes.astype(np.float32),
                        gravity=-60.0, drag=0.8)
            self._burst(x, y, color, 220, 260, 0.8)
            self._burst(x, y, white, 90, 170, 0.6, size=(2.0, 6.0))
            self._ring_particles(x, y, color, 120, 220, 0.6)
            self._shockwave(x, y, color, 110.0, life=0.6,
                            strength=0.85)
        # Feixe denso ligando saída e chegada.
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist > 24.0:
            count = int(max(120, min(700, dist * 1.4)))
            rng = np.random.default_rng()
            t = rng.uniform(0, 1, count)
            px, py = -(y2 - y1) / dist, (x2 - x1) / dist
            jitter = rng.normal(0, 5.0, count)
            pos = np.stack([x1 + (x2 - x1) * t + px * jitter,
                            y1 + (y2 - y1) * t + py * jitter], axis=1)
            vel = np.stack([px * rng.uniform(-30, 30, count),
                            py * rng.uniform(-30, 30, count) - 40],
                           axis=1)
            lives = rng.uniform(0.35, 0.7, count)
            sizes = rng.uniform(2.5, 7.5, count)
            self._spawn(pos.astype(np.float32),
                        vel.astype(np.float32),
                        lives.astype(np.float32), white,
                        sizes.astype(np.float32),
                        gravity=-40.0, drag=0.6)
        self._flash_at(color, 0.28)

    def emit_vortex(self, x, y, color1, color2) -> None:
        rng = np.random.default_rng()
        for color in (color1, color2):
            count = 26
            angles = rng.uniform(0, math.tau, count)
            radii = rng.uniform(40.0, 78.0, count)
            pos = np.stack([x + np.cos(angles) * radii,
                            y + np.sin(angles) * radii], axis=1)
            vel = np.stack([-np.sin(angles) * 330
                            - np.cos(angles) * 130,
                            np.cos(angles) * 330
                            - np.sin(angles) * 130], axis=1)
            lives = rng.uniform(0.35, 0.6, count)
            sizes = rng.uniform(2.5, 7.0, count)
            self._spawn(pos.astype(np.float32),
                        vel.astype(np.float32),
                        lives.astype(np.float32), color,
                        sizes.astype(np.float32), drag=0.4)

    def emit_combo(self, x, y, color1, color2, radius=56.0,
                   combo_id: Optional[str] = None) -> None:
        """Assinatura GPU de cada combo: bem mais que o anel do CPU."""
        if combo_id == "bomba_colossal":
            # Bola de fogo: núcleo branco, fogo laranja/vermelho,
            # fagulhas rápidas e onda de choque que distorce a tela.
            self._burst(x, y, (255, 246, 214), 260, 240, 0.55,
                        size=(4.0, 13.0), gravity=-40.0)
            self._burst(x, y, color2, 650, 430, 1.0,
                        size=(3.5, 12.0), gravity=-25.0)
            self._burst(x, y, color1, 520, 340, 1.15,
                        size=(3.0, 10.0), gravity=10.0)
            self._ring_particles(x, y, color1, 220, 460, 0.75)
            self._ring_particles(x, y, color2, 180, 360, 0.85)
            self._shockwave(x, y, color2, radius * 1.7, life=0.8,
                            strength=1.5)
            self._shockwave(x, y, color1, radius * 1.25, life=0.65,
                            strength=1.0)
            self._flash_at((255, 180, 80), 0.5)
            return
        if combo_id == "implosao":
            # Sucção: anéis convergindo + partículas voando pro centro,
            # depois o estouro da bomba.
            self._ring_particles(x, y, color2, 240, 420, 0.55,
                                 inward=True)
            self._ring_particles(x, y, color1, 160, 300, 0.65,
                                 inward=True)
            self._burst(x, y, color1, 420, 360, 0.9)
            self._burst(x, y, color2, 300, 280, 1.0)
            self._shockwave(x, y, color2, radius * 1.4, life=0.7,
                            strength=1.1)
            self._flash_at(color2, 0.35)
            return
        if combo_id == "ancora_blindada":
            self._ring_particles(x, y, color1, 260, 430, 0.8,
                                 size=(3.5, 9.0))
            self._ring_particles(x, y, (255, 246, 214), 170, 320, 0.9)
            self._burst(x, y, color2, 380, 330, 1.0)
            self._shockwave(x, y, color2, radius * 1.5, life=0.75,
                            strength=1.25)
            self._flash_at(color2, 0.4)
            return
        if combo_id == "ariete":
            # Faíscas intensas + impacto.
            self._burst(x, y, color1, 340, 460, 0.7,
                        size=(2.0, 6.0), gravity=120.0)
            self._burst(x, y, color2, 340, 460, 0.7,
                        size=(2.0, 6.0), gravity=120.0)
            self._burst(x, y, (255, 255, 255), 140, 300, 0.45)
            self._shockwave(x, y, color2, 95.0, life=0.5,
                            strength=0.9)
            self._flash_at((255, 255, 255), 0.25)
            return
        if combo_id == "deslize_turbo":
            self._burst(x, y, color1, 260, 320, 0.8)
            self._burst(x, y, color2, 260, 280, 0.8)
            self._ring_particles(x, y, color1, 130, 300, 0.6)
            self._flash_at(color1, 0.22)
            return
        if combo_id == "campo_gravitacional":
            self._ring_particles(x, y, color1, 200, 300, 0.9,
                                 inward=True)
            self._ring_particles(x, y, color2, 160, 220, 1.0,
                                 inward=True)
            self._burst(x, y, color1, 220, 240, 0.9, gravity=-30.0)
            self._shockwave(x, y, color1, 150.0, life=0.7,
                            strength=0.7)
            return
        if combo_id == "vortice":
            for _ in range(6):
                self.emit_vortex(x, y, color1, color2)
            self._shockwave(x, y, color2, 110.0, life=0.6,
                            strength=0.65)
            return
        if combo_id == "visao_aguia":
            self._ring_particles(x, y, color1, 180, 380, 0.8)
            self._burst(x, y, color2, 260, 300, 0.9, gravity=-35.0)
            self._flash_at(color1, 0.2)
            return
        # Combo genérico (sem id): assinatura ampliada nas duas cores.
        self._burst(x, y, color1, 320, 300, 0.9)
        self._burst(x, y, color2, 320, 260, 0.9)
        self._ring_particles(x, y, color1, 150,
                             radius / 0.5, 0.7)
        self._ring_particles(x, y, color2, 120,
                             radius / 0.65, 0.8)
        self._shockwave(x, y, color1, radius * 1.5, life=0.65,
                        strength=0.9)

    # ---------------- apresentação ----------------------------------
    def viewport(self) -> Tuple[int, int, int, int]:
        """Retângulo (x, y, w, h) do frame 1280×720 dentro da janela,
        com letterbox — filtro linear faz a escala ficar suave."""
        win_w, win_h = pygame.display.get_window_size()
        scale = min(win_w / SCREEN_WIDTH, win_h / SCREEN_HEIGHT)
        w = max(1, int(SCREEN_WIDTH * scale))
        h = max(1, int(SCREEN_HEIGHT * scale))
        return ((win_w - w) // 2, (win_h - h) // 2, w, h)

    def window_to_frame(self, pos) -> Tuple[int, int]:
        """Mouse da janela (tela cheia maior) -> coordenada do frame."""
        vx, vy, vw, vh = self.viewport()
        fx = (pos[0] - vx) * SCREEN_WIDTH / max(vw, 1)
        fy = (pos[1] - vy) * SCREEN_HEIGHT / max(vh, 1)
        return (int(max(0, min(SCREEN_WIDTH - 1, fx))),
                int(max(0, min(SCREEN_HEIGHT - 1, fy))))

    def _world_to_uv(self, x: float, y: float) -> Tuple[float, float]:
        sx = x * self._cam_scale + self._cam_translate[0]
        sy = y * self._cam_scale + self._cam_translate[1]
        return (sx / SCREEN_WIDTH, 1.0 - sy / SCREEN_HEIGHT)

    def present(self, frame: pygame.Surface) -> bool:
        """Sobe o frame pra GPU, aplica pós + partículas e troca o
        buffer. False = contexto caiu; quem chama faz o fallback."""
        if not self.enabled or self._ctx is None:
            return False
        try:
            self._present(frame)
            return True
        except Exception as exc:  # noqa: BLE001 — fallback é o ponto
            logger.warning("Contexto GPU caiu no present: %s", exc,
                           exc_info=True)
            self.enabled = False
            self.available = False
            self.unavailable_reason = (
                f"contexto OpenGL caiu ({exc})"[:160])
            self._release_gl()
            return False

    def _present(self, frame: pygame.Surface) -> None:
        ctx = self._ctx
        mgl = self._moderngl
        vx, vy, vw, vh = self.viewport()
        # GL tem origem embaixo: viewport y invertido.
        win_h = pygame.display.get_window_size()[1]
        ctx.viewport = (vx, win_h - vy - vh, vw, vh)
        ctx.clear(0.0, 0.0, 0.0, 1.0)
        # Ping-pong: escreve na textura que não foi a do frame
        # anterior, pra nunca apresentar frame parcial/em escrita.
        self._tex_idx = 1 - self._tex_idx
        tex = self._texs[self._tex_idx]
        tex.write(pygame.image.tostring(frame, "RGBA", True))
        tex.use(0)
        prog = self._post_prog
        prog["tex"].value = 0
        prog["time"].value = self._time
        prog["texel"].value = (1.0 / SCREEN_WIDTH, 1.0 / SCREEN_HEIGHT)
        waves = []
        colors = []
        for wave in self._waves[-GPU_MAX_WAVES:]:
            frac = wave["age"] / max(wave["life"], 0.01)
            radius_px = wave["max_r"] * (0.15 + 0.85 * frac) \
                * self._cam_scale
            ux, uy = self._world_to_uv(wave["x"], wave["y"])
            waves.append((ux, uy, radius_px / SCREEN_HEIGHT,
                          wave["strength"] * (1.0 - frac) ** 1.5))
            c = wave["color"]
            colors.append((c[0] / 255.0, c[1] / 255.0, c[2] / 255.0))
        while len(waves) < GPU_MAX_WAVES:
            waves.append((0.0, 0.0, 0.0, 0.0))
            colors.append((0.0, 0.0, 0.0))
        prog["waves"].value = tuple(waves)
        prog["wave_colors"].value = tuple(colors)
        prog["flash"].value = tuple(self._flash)
        prog["eagle"].value = float(self.eagle_strength)
        prog["speed_lines"].value = float(self.speed_lines)
        # speed_dir pode ser otimizado fora do shader pelo driver.
        if "speed_dir" in prog:
            prog["speed_dir"].value = self._speed_dir
        ctx.disable(mgl.BLEND)
        self._quad_vao.render(mgl.TRIANGLES)
        # Partículas + brilho das cabeças: blending aditivo.
        ctx.enable(mgl.BLEND)
        ctx.blend_func = (mgl.ONE, mgl.ONE)
        pprog = self._particle_prog
        pprog["cam_translate"].value = self._cam_translate
        pprog["cam_scale"].value = self._cam_scale
        pprog["px_scale"].value = vw / SCREEN_WIDTH
        if self._head_glows:
            data = np.empty((len(self._head_glows), 7),
                            dtype=np.float32)
            for i, (x, y, color, radius) in enumerate(self._head_glows):
                data[i] = (x, y, color[0] / 255.0, color[1] / 255.0,
                           color[2] / 255.0, 0.16, radius * 4.2)
            self._glow_vbo.write(data.tobytes())
            self._glow_vao.render(mgl.POINTS,
                                  vertices=len(self._head_glows))
        alive = self._life > 0
        count = int(np.count_nonzero(alive))
        if count:
            frac = np.clip(self._life[alive]
                           / self._max_life[alive], 0.0, 1.0)
            data = np.empty((count, 7), dtype=np.float32)
            data[:, 0:2] = self._pos[alive]
            data[:, 2:5] = self._color[alive, 0:3]
            data[:, 5] = self._color[alive, 3] * np.sqrt(frac)
            data[:, 6] = self._size[alive] * (0.45 + 0.55 * frac)
            self._particle_vbo.write(data.tobytes())
            self._particle_vao.render(mgl.POINTS, vertices=count)
        ctx.disable(mgl.BLEND)
        pygame.display.flip()
