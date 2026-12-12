"""
sprite_manager.py — TerritórIO: Edição Brasil (sprites)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
O que este arquivo faz:
    carrega, cacheia e entrega todos os sprites num lugar só.
    Lê a configuração do JSON externo (assets/data/sprites.json).
    Cuida de escala, opacidade e redimensionamento.
    Se um arquivo não existir, devolve fallback seguro — nunca derruba o jogo.
    Também aguenta animação por spritesheet horizontal.

Lógica de jogo, colisão e comportamento de entidade não entram aqui.

Uso rapidinho:
    from src.systems.sprite_manager import sprite_manager
    surf = sprite_manager.get("powerup.speed")          # PNG 32x32
    surf = sprite_manager.get_scaled("player.default", 24, 24)
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

import pygame

logger = logging.getLogger(__name__)

# Raiz do projeto (três pastas acima de src/systems/)
_ROOT = Path(__file__).resolve().parent.parent.parent

# JSON de configuração externo
_JSON_CONFIG = _ROOT / "assets" / "data" / "sprites.json"

# Fallback interno (entra quando o JSON não carrega)
from src.config.sprite_config import SPRITE_CONFIG as _FALLBACK_CONFIG


# ~~~


class SpriteManager:
    """
    Gerenciador central de sprites.

    Lê a configuração do JSON externo (assets/data/sprites.json).
    Guarda cache interno pra não recarregar à toa.
    Chave não encontrada ou arquivo sumido? Devolve a Surface de fallback.

    Pra adicionar um sprite novo:
        1. Joga o PNG em assets/sprites/<categoria>/
        2. Põe uma entrada em assets/data/sprites.json
        3. Usa sprite_manager.get("sua.chave") em qualquer módulo

    Não precisa mexer em nenhum outro arquivo Python.
    """

    def __init__(self) -> None:
        self._config: Dict[str, dict]           = {}
        self._cache:  Dict[str, pygame.Surface] = {}
        self._scaled_cache: Dict[tuple, pygame.Surface] = {}
        self._real_keys: set[str]               = set()
        self._fallback: Optional[pygame.Surface] = None
        self._config_loaded = False
        self._max_scaled_cache = 256
        self._gif_frames: Dict[tuple, tuple[list[pygame.Surface], list[float], list[float]]] = {}

    # ~~~
    # Leitura da configuração
    # ~~~
    def load_config(self) -> None:
        """
        Lê assets/data/sprites.json e mistura com o fallback interno.
        Roda sozinho na primeira chamada a get().
        Dá pra chamar na mão também, pra recarregar em runtime.
        """
        config: Dict[str, dict] = {}

        # Primeiro tenta o JSON externo
        if _JSON_CONFIG.is_file():
            try:
                raw = _JSON_CONFIG.read_text(encoding="utf-8")
                data = json.loads(raw)
                for key, val in data.items():
                    if key.startswith("_"):        # chave de comentário, ignora
                        continue
                    if isinstance(val, dict):
                        config[key] = val
                logger.info("SpriteManager: %d sprites carregados de %s",
                            len(config), _JSON_CONFIG.name)
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("SpriteManager: falha ao ler JSON (%s). "
                               "Usando configuração interna.", exc)
        else:
            logger.warning("SpriteManager: %s não encontrado. "
                           "Usando configuração interna.", _JSON_CONFIG)

        # Mistura com o fallback interno (dict Python) — quem manda é o JSON
        for key, val in _FALLBACK_CONFIG.items():
            if key not in config:
                config[key] = val

        self._config        = config
        self._config_loaded = True
        self._cache.clear()
        self._scaled_cache.clear()
        self._real_keys.clear()

    # ~~~
    # Fallback visual (quando falta sprite)
    # ~~~
    def _get_fallback(self) -> pygame.Surface:
        """
        Surface de fallback: circulozinho cinza semitransparente 28×28.
        Cria uma vez só e reaproveita depois.
        """
        if self._fallback is None:
            s = pygame.Surface((28, 28), pygame.SRCALPHA)
            pygame.draw.circle(s, (160, 160, 160, 200), (14, 14), 12)
            pygame.draw.circle(s, (220, 220, 220, 200), (14, 14), 12, 2)
            self._fallback = s
        return self._fallback

    # ~~~
    # Carregando o arquivo de imagem
    # ~~~
    def _load_surface(self, path: str,
                      cfg: dict) -> Optional[pygame.Surface]:
        """
        Carrega a imagem e já aplica escala e opacidade.

        Parâmetros (o que entra):
            path — caminho a partir da raiz do projeto
            cfg  — dict de configuração do sprite

        Devolve:
            pygame.Surface pronta, ou None se der ruim.
        """
        abs_path = (_ROOT / path) if not os.path.isabs(path) else Path(path)
        if not abs_path.is_file():
            logger.warning("SpriteManager: arquivo de sprite não encontrado: %s", abs_path)
            return None

        try:
            img = pygame.image.load(str(abs_path))
            # GIF/PNG paletizado (8 bits) quebra o smoothscale no
            # get_scaled(): converte pra 32 bits sem depender de display.
            if img.get_bytesize() == 1:
                conv = pygame.Surface(img.get_size(), pygame.SRCALPHA, 32)
                conv.blit(img, (0, 0))
                img = conv
            # Passa a superfície pro formato do display, se tiver display ativo
            if pygame.display.get_surface() is not None:
                if img.get_alpha() is not None or img.get_flags() & pygame.SRCALPHA:
                    img = img.convert_alpha()
                else:
                    img = img.convert()

            # Redimensiona pro tamanho alvo
            w, h    = img.get_size()
            scale   = float(cfg.get("scale", 1.0))
            tgt_w   = int(cfg["width"])  if cfg.get("width")  else int(w * scale)
            tgt_h   = int(cfg["height"]) if cfg.get("height") else int(h * scale)
            if tgt_w > 0 and tgt_h > 0 and (tgt_w, tgt_h) != (w, h):
                img = pygame.transform.smoothscale(img, (tgt_w, tgt_h))

            # Opacidade geral do sprite
            opacity = int(cfg.get("opacity", 255))
            if opacity < 255:
                img.set_alpha(opacity)

            return img

        except (pygame.error, OSError, ValueError) as exc:
            logger.warning("SpriteManager: erro ao carregar %s — %s", path, exc)
            return None

    # ~~~
    # API pública (o que o resto do jogo usa)
    # ~~~
    def is_real(self, key: str) -> bool:
        """True se o sprite veio de asset de verdade (não é o fallback)."""
        if key not in self._cache:
            self.get(key)
        return key in self._real_keys

    def get(self, key: str) -> pygame.Surface:
        """
        Pega o sprite da chave pedida.

        Na primeira chamada carrega e guarda em cache.
        Arquivo sumido ou ilegível? Volta o fallback cinza.

        Parâmetros (o que entra):
            key — id do sprite (ex.: "powerup.speed")

        Devolve:
            pygame.Surface prontinha pra blit.
        """
        if not self._config_loaded:
            self.load_config()

        if key in self._cache:
            return self._cache[key]

        cfg    = self._config.get(key, {})
        path   = cfg.get("path")
        surface: Optional[pygame.Surface] = None

        if path:
            surface = self._load_surface(path, cfg)

        if surface is not None:
            self._real_keys.add(key)
        else:
            surface = self._get_fallback()
            if path:
                logger.warning("SpriteManager: usando fallback para '%s' (arquivo ausente ou inválido: %s)", key, path)

        self._cache[key] = surface
        return surface

    def get_scaled(self, key: str, width: int, height: int) -> pygame.Surface:
        """
        Sprite já redimensionado pras dimensões pedidas.

        Cache limitado por dimensão, pra não ficar rescalando nem vazando.
        """
        w = max(1, int(width))
        h = max(1, int(height))
        cache_key = (key, w, h)
        cached = self._scaled_cache.get(cache_key)
        if cached is not None:
            return cached

        base = self.get(key)
        if base.get_size() == (w, h):
            scaled = base
        else:
            scaled = pygame.transform.smoothscale(base, (w, h))
        if len(self._scaled_cache) >= self._max_scaled_cache:
            # Tira a entrada mais velha (dict guarda ordem de inserção, Python 3.7+)
            oldest = next(iter(self._scaled_cache))
            del self._scaled_cache[oldest]
        self._scaled_cache[cache_key] = scaled
        return scaled

    def get_tinted(self, key: str, tint: tuple[int, int, int],
                   width: int, height: int) -> pygame.Surface:
        """Versão redimensionada e tingida (em cache) de um sprite de UI."""
        w = max(1, int(width))
        h = max(1, int(height))
        cache_key = (key, w, h, tint)
        cached = self._scaled_cache.get(cache_key)
        if cached is not None:
            return cached
        base = self.get_scaled(key, w, h).copy()
        base.fill((*tint[:3], 255), special_flags=pygame.BLEND_RGBA_MULT)
        if len(self._scaled_cache) >= self._max_scaled_cache:
            oldest = next(iter(self._scaled_cache))
            del self._scaled_cache[oldest]
        self._scaled_cache[cache_key] = base
        return base

    def get_tinted_rotated(self, key: str, tint: tuple[int, int, int],
                           width: int, height: int, angle_deg: int) -> pygame.Surface:
        """Sprite redimensionado, tingido e rotacionado (0, 90, 180, -90), em cache."""
        w = max(1, int(width))
        h = max(1, int(height))
        ang = int(angle_deg) % 360
        cache_key = (key, w, h, tint, ang)
        cached = self._scaled_cache.get(cache_key)
        if cached is not None:
            return cached
        tinted = self.get_tinted(key, tint, w, h)
        surf = tinted if ang == 0 else pygame.transform.rotate(tinted, ang)
        if len(self._scaled_cache) >= self._max_scaled_cache:
            oldest = next(iter(self._scaled_cache))
            del self._scaled_cache[oldest]
        self._scaled_cache[cache_key] = surf
        return surf

    def clear_scaled_cache(self) -> None:
        self._scaled_cache.clear()
        self._gif_frames.clear()

    def get_animated(self, key: str, w: int, h: int, dt: float = 0.016) -> pygame.Surface:
        """Frame atual do GIF animado (via Pillow); se não rolar, cai pro get_scaled()."""
        if not self._config_loaded:
            self.load_config()
        cfg = self._config.get(key)
        path = cfg.get("path") if cfg else None
        if not path or not str(path).lower().endswith(".gif"):
            return self.get_scaled(key, w, h)

        cache_key = (key, w, h)
        entry = self._gif_frames.get(cache_key)
        if entry is None:
            abs_path = (_ROOT / path) if not os.path.isabs(path) else Path(path)
            frames: list[pygame.Surface] = []
            durations: list[float] = []
            if abs_path.is_file():
                try:
                    from PIL import Image, ImageSequence
                    with Image.open(abs_path) as im:
                        resample = getattr(Image, "Resampling", Image).LANCZOS
                        for frame in ImageSequence.Iterator(im):
                            rgba = frame.convert("RGBA")
                            if (w, h) != rgba.size:
                                rgba = rgba.resize((w, h), resample)
                            raw = rgba.tobytes()
                            surf = pygame.image.fromstring(raw, rgba.size, "RGBA")
                            if pygame.display.get_surface() is not None:
                                surf = surf.convert_alpha()
                            frames.append(surf)
                            durations.append(max(0.02, frame.info.get("duration", 100) / 1000.0))
                except Exception as exc:
                    logger.warning("SpriteManager: falha ao carregar GIF animado %s — %s", path, exc)
            if not frames:
                return self.get_scaled(key, w, h)
            entry = (frames, durations, [0.0, 0])  # [tempo acumulado, índice]
            self._gif_frames[cache_key] = entry

        frames, durations, state = entry
        state[0] += max(0.0, dt)
        idx = int(state[1])
        while state[0] >= durations[idx]:
            state[0] -= durations[idx]
            idx = (idx + 1) % len(frames)
        state[1] = idx
        return frames[idx]

    def list_sprites(self, category: Optional[str] = None) -> List[str]:
        """Chaves do sprites.json, filtrando por categoria se pedir."""
        if not self._config_loaded:
            self.load_config()
        keys = [
            k for k, v in self._config.items()
            if category is None or v.get("categoria") == category
        ]
        return sorted(keys)

    def validate_assets(self) -> Dict[str, bool]:
        """Confere se os caminhos do sprites.json existem mesmo no disco."""
        if not self._config_loaded:
            self.load_config()
        report: Dict[str, bool] = {}
        for key, cfg in self._config.items():
            path = cfg.get("path")
            if not path:
                continue
            abs_path = (_ROOT / path) if not os.path.isabs(path) else Path(path)
            exists = abs_path.is_file()
            report[key] = exists
            if not exists:
                logger.warning("SpriteManager: asset ausente para '%s': %s", key, abs_path)
        return report

    def preload(self, keys: Optional[List[str]] = None) -> None:
        """
        Pré-carrega sprites no cache. Com keys=None, carrega todos
        os que tiverem 'path' definido no sprites.json.
        """
        if not self._config_loaded:
            self.load_config()
        target = keys if keys is not None else [
            k for k, v in self._config.items() if v.get("path")
        ]
        for key in target:
            self.get(key)
        logger.info("SpriteManager: %d sprites pré-carregados.", len(target))


sprite_manager = SpriteManager()
