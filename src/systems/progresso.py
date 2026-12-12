"""progresso.py — memória persistente do jogador (pasta progresso/).

Fonte da verdade do progresso a partir da 1.5.0:

    progresso/
    ├── recorde.json            recorde de território + stats da partida dele
    ├── nivel_atual.json        nível atual da campanha + último conquistado
    └── skin_personalizada/
        └── custom_skin.png     desenho do editor (id 99)

Unidade do recorde: PORCENTAGEM de 0 a 100 (14.3 = 14,3% da arena), a
mesma de World.ownership_percent(), Entity.score_percent e do antigo
high_score do territorio_save.json. Nada aqui multiplica por 100 de
novo: quem chama já entrega porcentagem, e normalize_percent() só
clampa pra faixa 0–100 e arredonda pra 1 casa decimal.

Compatibilidade: o territorio_save.json antigo continua válido como
registro (tema, volume, skin escolhida) e é a fonte da migração —
se progresso/ ainda não existe mas o save antigo existe, recorde e
nível dele são aproveitados, sem resetar quem já joga. A skin antiga
em assets/sprites/players/custom_skin.png é migrada por
skin_editor.ensure_custom_skin_migrated().

Tudo tolerante a arquivo ausente/corrompido: fallback seguro, nunca
derruba o boot. Escrita atômica (temporário no mesmo diretório +
os.replace), igual ao save antigo.
"""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path
from typing import Optional, Union

from src.config.game_config import PROGRESSO_DIR

logger = logging.getLogger(__name__)

PathLike = Union[str, os.PathLike]

RECORDE_NOME = "recorde.json"
NIVEL_NOME = "nivel_atual.json"
SKIN_DIR_NOME = "skin_personalizada"
SKIN_NOME = "custom_skin.png"

MAX_NIVEL = 27


def _base(base_dir: Optional[PathLike] = None) -> Path:
    return Path(base_dir) if base_dir is not None else Path(PROGRESSO_DIR)


def recorde_path(base_dir: Optional[PathLike] = None) -> Path:
    return _base(base_dir) / RECORDE_NOME


def nivel_path(base_dir: Optional[PathLike] = None) -> Path:
    return _base(base_dir) / NIVEL_NOME


def skin_dir(base_dir: Optional[PathLike] = None) -> Path:
    return _base(base_dir) / SKIN_DIR_NOME


def skin_path(base_dir: Optional[PathLike] = None) -> Path:
    return skin_dir(base_dir) / SKIN_NOME


def normalize_percent(value) -> float:
    """Porcentagem 0–100 com 1 casa decimal; lixo vira 0.0.

    Não converte fração: 0.143 continua 0.1 (é 0,1%), não vira 14.3.
    Quem produz o valor (ownership_percent) já entrega 0–100.
    """
    if isinstance(value, bool):
        return 0.0
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(out):
        return 0.0
    return round(min(100.0, max(0.0, out)), 1)


def normalize_nivel(value, default: int = 1) -> int:
    if isinstance(value, bool):
        return default
    try:
        nivel = int(float(value)) if isinstance(value, str) else int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return min(MAX_NIVEL, max(1, nivel))


def _atomic_write_json(path: Path, data: dict) -> bool:
    """Grava em temporário no mesmo diretório e troca com os.replace."""
    tmp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f".{path.name}.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Falha ao gravar %s: %s", path, exc)
        return False
    finally:
        if tmp_path is not None:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _read_json(path: Path) -> Optional[dict]:
    try:
        if path.is_file():
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
    except (OSError, ValueError) as exc:
        logger.warning("Falha ao ler %s: %s", path, exc)
    return None


def _recorde_padrao() -> dict:
    return {
        "recorde_percent": 0.0,
        "unidade": "porcentagem_0_100",
        "estatisticas": {},
    }


def _nivel_padrao() -> dict:
    return {"nivel_atual": 1, "ultimo_nivel_conquistado": 0}


def load_recorde(base_dir: Optional[PathLike] = None) -> dict:
    """Recorde salvo (porcentagem 0–100); sem arquivo, 0.0%."""
    data = _read_json(recorde_path(base_dir))
    if data is None:
        return _recorde_padrao()
    stats = data.get("estatisticas")
    return {
        "recorde_percent": normalize_percent(
            data.get("recorde_percent", data.get("high_score", 0.0))),
        "unidade": "porcentagem_0_100",
        "estatisticas": stats if isinstance(stats, dict) else {},
    }


def save_recorde(score_percent, estatisticas: Optional[dict] = None,
                 base_dir: Optional[PathLike] = None) -> tuple[float, bool]:
    """Autosave do recorde: só grava se bateu o salvo.

    Devolve (recorde_vigente, bateu). Score já em porcentagem 0–100.
    """
    atual = load_recorde(base_dir)
    novo = normalize_percent(score_percent)
    if novo <= atual["recorde_percent"]:
        return atual["recorde_percent"], False
    data = {
        "recorde_percent": novo,
        "unidade": "porcentagem_0_100",
        "estatisticas": dict(estatisticas or {}),
    }
    if _atomic_write_json(recorde_path(base_dir), data):
        return novo, True
    return atual["recorde_percent"], False


def load_nivel(base_dir: Optional[PathLike] = None) -> dict:
    data = _read_json(nivel_path(base_dir))
    if data is None:
        return _nivel_padrao()
    conquistado = data.get("ultimo_nivel_conquistado", 0)
    try:
        conquistado = int(conquistado)
    except (TypeError, ValueError):
        conquistado = 0
    return {
        "nivel_atual": normalize_nivel(
            data.get("nivel_atual", data.get("level", 1))),
        "ultimo_nivel_conquistado": min(MAX_NIVEL, max(0, conquistado)),
    }


def save_nivel(nivel_atual, ultimo_nivel_conquistado=None,
               base_dir: Optional[PathLike] = None) -> bool:
    """Autosave do nível da campanha (avanço ou escolha na seleção)."""
    atual = load_nivel(base_dir)
    conquistado = atual["ultimo_nivel_conquistado"]
    if ultimo_nivel_conquistado is not None:
        try:
            conquistado = max(conquistado, int(ultimo_nivel_conquistado))
        except (TypeError, ValueError):
            pass
    data = {
        "nivel_atual": normalize_nivel(nivel_atual),
        "ultimo_nivel_conquistado": min(MAX_NIVEL, max(0, conquistado)),
    }
    if data == atual and nivel_path(base_dir).is_file():
        return False
    return _atomic_write_json(nivel_path(base_dir), data)


def ensure_progresso(legacy_save: Optional[dict] = None,
                     base_dir: Optional[PathLike] = None) -> dict:
    """Cria progresso/ + arquivos padrão se não existirem e devolve o estado.

    Migração de leitura: arquivo de progresso ausente + save antigo
    (territorio_save.json já validado) com recorde/nível → aproveita
    os valores antigos em vez de começar do zero. Arquivo presente
    (mesmo corrompido) manda: corrompido cai no padrão sem derrubar.
    """
    base = _base(base_dir)
    try:
        skin_dir(base).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("Falha ao criar %s: %s", skin_dir(base), exc)
    legacy = legacy_save if isinstance(legacy_save, dict) else {}

    if not recorde_path(base).is_file():
        data = _recorde_padrao()
        if "high_score" in legacy:
            data["recorde_percent"] = normalize_percent(legacy["high_score"])
        _atomic_write_json(recorde_path(base), data)
    if not nivel_path(base).is_file():
        data = _nivel_padrao()
        if "level" in legacy:
            data["nivel_atual"] = normalize_nivel(legacy["level"])
        _atomic_write_json(nivel_path(base), data)

    recorde = load_recorde(base)
    nivel = load_nivel(base)
    return {
        "recorde_percent": recorde["recorde_percent"],
        "estatisticas": recorde["estatisticas"],
        "nivel_atual": nivel["nivel_atual"],
        "ultimo_nivel_conquistado": nivel["ultimo_nivel_conquistado"],
        "skin_path": skin_path(base),
    }
