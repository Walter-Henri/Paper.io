"""
sprite_manager.py — TerritórIO: Edição Brasil
----------------------------------------------
Responsabilidade:
    Carregamento, cache e disponibilização centralizada de todos os sprites.
    Lê configurações do arquivo JSON externo (assets/data/sprites.json).
    Aplica escala, opacidade e redimensionamento.
    Retorna fallback seguro quando um arquivo não existe — nunca encerra o jogo.
    Suporta animações por spritesheet horizontal.

Não contém lógica de jogo, colisão ou comportamento de entidades.

Uso básico:
    from src.systems.sprite_manager import sprite_manager
    surf = sprite_manager.get("powerup.speed")          # 32x32 PNG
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

# Raiz do projeto (três níveis acima de src/systems/)
_ROOT = Path(__file__).resolve().parent.parent.parent

# Arquivo de configuração externo
_JSON_CONFIG = _ROOT / "assets" / "data" / "sprites.json"

# Fallback interno (usado quando JSON não carrega)
from src.config.sprite_config import SPRITE_CONFIG as _FALLBACK_CONFIG


#


class SpriteManager:
    """
    Gerenciador centralizado de sprites.

    Carrega configurações do JSON externo (assets/data/sprites.json).
    Mantém cache interno para evitar recarregamentos.
    Retorna Surface de fallback para chaves não encontradas ou arquivos ausentes.

    Como adicionar um sprite novo:
        1. Coloque o arquivo PNG em assets/sprites/<categoria>/
        2. Adicione uma entrada em assets/data/sprites.json
        3. Use sprite_manager.get("sua.chave") em qualquer módulo

    Nenhum outro arquivo Python precisa ser modificado.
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

    #
    # Carregamento de configuração
    #
    def load_config(self) -> None:
        """
        Lê assets/data/sprites.json e mescla com o fallback interno.
        Chamado automaticamente na primeira chamada a get().
        Pode ser chamado manualmente para recarregar em runtime.
        """
        config: Dict[str, dict] = {}

        # Tenta JSON externo
        if _JSON_CONFIG.is_file():
            try:
                raw = _JSON_CONFIG.read_text(encoding="utf-8")
                data = json.loads(raw)
                for key, val in data.items():
                    if key.startswith("_"):        # ignora comentários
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

        # Mescla com fallback interno (Python dict) — JSON tem prioridade
        for key, val in _FALLBACK_CONFIG.items():
            if key not in config:
                config[key] = val

        self._config        = config
        self._config_loaded = True
        self._cache.clear()
        self._scaled_cache.clear()
        self._real_keys.clear()

    #
    # Fallback visual
    #
    def _get_fallback(self) -> pygame.Surface:
        """
        Retorna Surface de fallback: círculo cinza semitransparente 28×28.
        Criado uma única vez e reutilizado.
        """
        if self._fallback is None:
            s = pygame.Surface((28, 28), pygame.SRCALPHA)
            pygame.draw.circle(s, (160, 160, 160, 200), (14, 14), 12)
            pygame.draw.circle(s, (220, 220, 220, 200), (14, 14), 12, 2)
            self._fallback = s
        return self._fallback

    #
    # Carregamento de arquivo
    #
    def _load_surface(self, path: str,
                      cfg: dict) -> Optional[pygame.Surface]:
        """
        Carrega um arquivo de imagem, aplica escala e opacidade.

        Parâmetros:
            path — caminho relativo à raiz do projeto
            cfg  — dicionário de configuração do sprite

        Retorna:
            pygame.Surface processada, ou None em caso de falha.
        """
        abs_path = (_ROOT / path) if not os.path.isabs(path) else Path(path)
        if not abs_path.is_file():
            logger.warning("SpriteManager: arquivo de sprite não encontrado: %s", abs_path)
            return None

        try:
            img = pygame.image.load(str(abs_path))
            # GIFs/PNGs paletizados (8 bits) quebram smoothscale no
            # get_scaled(): converte para 32 bits sem depender de display.
            if img.get_bytesize() == 1:
                conv = pygame.Surface(img.get_size(), pygame.SRCALPHA, 32)
                conv.blit(img, (0, 0))
                img = conv
            # Converter superfície para o formato do display quando houver display ativo
            if pygame.display.get_surface() is not None:
                if img.get_alpha() is not None or img.get_flags() & pygame.SRCALPHA:
                    img = img.convert_alpha()
                else:
                    img = img.convert()

            # Redimensionamento
            w, h    = img.get_size()
            scale   = float(cfg.get("scale", 1.0))
            tgt_w   = int(cfg["width"])  if cfg.get("width")  else int(w * scale)
            tgt_h   = int(cfg["height"]) if cfg.get("height") else int(h * scale)
            if tgt_w > 0 and tgt_h > 0 and (tgt_w, tgt_h) != (w, h):
                img = pygame.transform.smoothscale(img, (tgt_w, tgt_h))

            # Opacidade global
            opacity = int(cfg.get("opacity", 255))
            if opacity < 255:
                img.set_alpha(opacity)

            return img

        except (pygame.error, OSError, ValueError) as exc:
            logger.warning("SpriteManager: erro ao carregar %s — %s", path, exc)
            return None

    #
    # API pública principal
    #
    def is_real(self, key: str) -> bool:
        """Retorna True se o sprite foi carregado de um asset real (não fallback)."""
        if key not in self._cache:
            self.get(key)
        return key in self._real_keys

    def get(self, key: str) -> pygame.Surface:
        """
        Retorna o sprite correspondente à chave.

        Carrega e armazena em cache na primeira chamada.
        Retorna fallback cinza se o arquivo não existir ou não puder ser lido.

        Parâmetros:
            key — identificador do sprite (ex.: "powerup.speed")

        Retorna:
            pygame.Surface pronta para blit.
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
        Retorna o sprite redimensionado para as dimensões informadas.

        Usa cache limitado por dimensão para evitar rescaling repetido e vazamento.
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
            # Remove a entrada mais antiga (ordem de inserção em dict Python 3.7+)
            oldest = next(iter(self._scaled_cache))
            del self._scaled_cache[oldest]
        self._scaled_cache[cache_key] = scaled
        return scaled

    def get_tinted(self, key: str, tint: tuple[int, int, int],
                   width: int, height: int) -> pygame.Surface:
        """Retorna versão redimensionada e tingida (cacheada) de um sprite UI."""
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
        """Retorna sprite redimensionado, tingido e rotacionado (0, 90, 180, -90) em cache."""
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
        """Retorna o frame atual de um GIF animado (via Pillow) ou fallback para get_scaled()."""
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
            entry = (frames, durations, [0.0, 0])  # [elapsed, index]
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
        """Lista chaves configuradas em sprites.json, opcionalmente filtradas por categoria."""
        if not self._config_loaded:
            self.load_config()
        keys = [
            k for k, v in self._config.items()
            if category is None or v.get("categoria") == category
        ]
        return sorted(keys)

    def validate_assets(self) -> Dict[str, bool]:
        """Valida se os caminhos configurados em sprites.json existem no disco."""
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
        Pré-carrega sprites em cache. Se keys for None, carrega todos
        os sprites que possuem 'path' definido em sprites.json.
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
