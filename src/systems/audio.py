# Pra que serve este arquivo:
# Cuida de carregar e tocar os efeitos sonoros do jogo.
# Pega os sons (CC0) do disco e ainda gera uns SFX na hora, via numpy.
# Pra quem usa, é simples: play(nome), toggle() e set_volume(v).
# Regra de jogo, desenho na tela e comportamento de entidade ficam fora daqui.

from __future__ import annotations
import logging
import os
import numpy as np
import pygame
from typing import Dict, Optional

logger = logging.getLogger(__name__)

_ROOT      = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_AUDIO_DIR = os.path.join(_ROOT, "assets", "audio")


def _tone(freq: float, duration: float, volume: float = 0.3,
          sample_rate: int = 22050, wave: str = "sine",
          decay: bool = True) -> pygame.mixer.Sound:
    n = int(sample_rate * duration)
    t = np.linspace(0, duration, n, False)
    if wave == "square":
        data = np.sign(np.sin(2 * np.pi * freq * t))
    elif wave == "saw":
        data = 2 * (t * freq - np.floor(0.5 + t * freq))
    else:
        data = np.sin(2 * np.pi * freq * t)
    if decay:
        data = data * (np.linspace(1.0, 0.0, n) ** 1.4)
    audio  = (data * volume * 32767).astype(np.int16)
    stereo = np.column_stack((audio, audio))
    return pygame.sndarray.make_sound(stereo)


def _sweep_tone(freq_start: float, freq_end: float, duration: float,
                volume: float = 0.28, sample_rate: int = 22050) -> pygame.mixer.Sound:
    n = int(sample_rate * duration)
    t = np.linspace(0, duration, n, False)
    freqs = np.linspace(freq_start, freq_end, n)
    phase = 2.0 * np.pi * np.cumsum(freqs) / sample_rate
    data = np.sin(phase) * (np.linspace(1.0, 0.0, n) ** 1.3)
    audio = (data * volume * 32767).astype(np.int16)
    stereo = np.column_stack((audio, audio))
    return pygame.sndarray.make_sound(stereo)


class AudioManager:
    def __init__(self):
        self.enabled = True
        self.volume  = 0.55
        self.music_volume = 0.15
        self.music_loaded = False
        self.current_track: Optional[str] = None
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        except (pygame.error, OSError) as exc:
            logger.warning("AudioManager: falha ao inicializar mixer — %s", exc)
            self.enabled = False
            return
        self._load()

    def _load(self) -> None:
        # Primeiro os arquivos de áudio de verdade do pacote (CC0)
        file_sounds = {
            "click":   "click-a.ogg",
            "click2":  "click-b.ogg",
            "switch":  "switch-a.ogg",
            "switch2": "switch-b.ogg",
            "tap":     "tap-a.ogg",
            "tap2":    "tap-b.ogg",
        }
        for key, fname in file_sounds.items():
            path = os.path.join(_AUDIO_DIR, fname)
            if os.path.isfile(path):
                try:
                    snd = pygame.mixer.Sound(path)
                    snd.set_volume(self.volume)
                    self.sounds[key] = snd
                except (pygame.error, OSError) as exc:
                    logger.warning("AudioManager: falha ao carregar %s — %s", path, exc)
            else:
                logger.warning("AudioManager: arquivo de áudio não encontrado: %s", path)

        # Agora os SFX gerados na hora, pros eventos da partida
        try:
            procedural = {
                "claim":      _tone(520, 0.11, 0.32),
                "claim2":     _sweep_tone(520, 880, 0.16, 0.30),
                "death":      _tone(110, 0.38, 0.38, wave="saw"),
                "kill":       _tone(360, 0.14, 0.32, wave="square"),
                "start":      _sweep_tone(380, 620, 0.18, 0.28),
                "victory":    _sweep_tone(440, 880, 0.32, 0.32),
                "powerup":    _sweep_tone(580, 1040, 0.14, 0.26),
                "bomb":       _sweep_tone(190, 55, 0.28, 0.40),
                "shield_hit": _tone(780, 0.10, 0.25, wave="square"),
                "respawn":    _sweep_tone(300, 540, 0.16, 0.22),
            }
            for k, snd in procedural.items():
                snd.set_volume(self.volume)
                self.sounds[k] = snd
        except (pygame.error, ValueError) as exc:
            logger.warning("AudioManager: falha ao gerar SFX procedurais — %s", exc)

        # Por fim, vê se tem música de fundo na pasta de áudio (se tiver)
        music_path = self._find_music_file()
        if music_path:
            self.load_music(music_path)
        else:
            logger.info("AudioManager: nenhum arquivo de música de fundo encontrado em %s (apenas SFX disponíveis).", _AUDIO_DIR)

    def _find_music_file(self) -> Optional[str]:
        if not os.path.isdir(_AUDIO_DIR):
            return None
        for fname in sorted(os.listdir(_AUDIO_DIR)):
            low = fname.lower()
            if low.startswith(("music", "bgm", "theme")) and low.endswith((".ogg", ".mp3", ".wav")):
                return os.path.join(_AUDIO_DIR, fname)
        return None

    def load_music(self, path: str) -> bool:
        if not self.enabled or not os.path.isfile(path):
            return False
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.music_volume)
            self.music_loaded = True
            return True
        except (pygame.error, OSError) as exc:
            logger.warning("AudioManager: falha ao carregar música %s — %s", path, exc)
            self.music_loaded = False
            return False

    def play_music(self, loops: int = -1) -> None:
        if not self.enabled or not self.music_loaded:
            return
        try:
            if not pygame.mixer.music.get_busy():
                pygame.mixer.music.play(loops)
        except pygame.error as exc:
            logger.warning("AudioManager: erro ao tocar música — %s", exc)

    def stop_music(self) -> None:
        if self.music_loaded:
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass

    def play(self, name: str) -> None:
        if not self.enabled:
            return
        s = self.sounds.get(name)
        if s is not None:
            s.play()

    def set_volume(self, v: float) -> None:
        self.volume = max(0.0, min(1.0, v))
        for s in self.sounds.values():
            s.set_volume(self.volume)

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        if self.music_loaded:
            try:
                if self.enabled:
                    pygame.mixer.music.unpause()
                else:
                    pygame.mixer.music.pause()
            except pygame.error:
                pass
        return self.enabled

    def play_track(self, filename: str, loops: int = -1) -> None:
        if self.current_track == filename and self.music_loaded:
            return
        path = os.path.join(_AUDIO_DIR, filename)
        if not os.path.isfile(path):
            logger.warning("AudioManager: trilha não encontrada: %s", path)
            self._fallback_menu_track(filename, loops)
            return
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.music_volume)
            self.music_loaded = True
            self.current_track = filename
            pygame.mixer.music.play(loops)
            if not self.enabled:
                pygame.mixer.music.pause()
        except (pygame.error, OSError) as exc:
            logger.warning("AudioManager: erro ao trocar trilha %s — %s", filename, exc)
            # Load que falhou pode ter derrubado a trilha anterior: sem
            # fallback o jogo seguia mudo (ou com current_track mentindo).
            self.music_loaded = False
            self.current_track = None
            self._fallback_menu_track(filename, loops)

    def _fallback_menu_track(self, failed: str, loops: int = -1) -> None:
        """Erro trocando de trilha: volta pra música do menu (se não era ela)."""
        if failed != "music_menu.ogg":
            self.play_track("music_menu.ogg", loops)

    def set_music_volume(self, v: float) -> None:
        # O ajuste de volume vale pra música E pros SFX: o delta aplicado
        # na música anda junto no volume dos efeitos (antes só a música
        # mexia e o +/- parecia não fazer nada nos sons do jogo).
        old = self.music_volume
        self.music_volume = max(0.0, min(1.0, v))
        self.set_volume(self.volume + (self.music_volume - old))
        if self.music_loaded:
            try:
                pygame.mixer.music.set_volume(self.music_volume)
            except pygame.error:
                pass

    def apply_settings(self, music_volume: float, volume: float,
                       muted: bool) -> None:
        """Aplica volume/mute vindos do save, sem o delta do set_music_volume."""
        self.volume = max(0.0, min(1.0, volume))
        for snd in self.sounds.values():
            snd.set_volume(self.volume)
        self.music_volume = max(0.0, min(1.0, music_volume))
        if self.music_loaded:
            try:
                pygame.mixer.music.set_volume(self.music_volume)
            except pygame.error:
                pass
        self.enabled = not muted