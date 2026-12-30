"""
lan_lobby.py — lobby do multiplayer LAN (criar sala / entrar numa sala)
"""

from __future__ import annotations

from typing import Optional

import pygame

from src.config.game_config import SCREEN_WIDTH, MATCH_FORMATS, MATCH_FORMAT_KEYS, DEFAULT_MATCH_FORMAT, SKINS
from src.core.brazil_maps import STATE_ORDER
from src.network.lan import DEFAULT_LAN_PORT, LanClient, LanServer, sanitize_nickname, normalize_skin_idx
from src.ui.ui_theme import draw_button, draw_panel, fit_text

# Segurar o BACKSPACE apaga sem parar, igual campo de texto de verdade:
# primeiro apaga um na hora (KEYDOWN), espera um pouquinho e depois
# repete rapidinho enquanto a tecla tiver segurada. Temporizador
# próprio em vez de pygame.key.set_repeat porque o set_repeat é global
# e ia fazer KEYDOWN repetir no jogo inteiro (direção, atalhos, tudo).
_BS_REPEAT_DELAY = 0.40    # s segurando antes de começar a repetir
_BS_REPEAT_INTERVAL = 0.045  # s entre um apagar e outro na repetição


class LanLobbyScreen:
    """Cuida do caminho todo: escolher, criar a sala (Host) e entrar nela (Cliente) via LAN."""

    def __init__(self, assets, audio=None) -> None:
        self.assets = assets
        self.audio = audio
        self.mode: str = "choice"  # pode ser choice | host | join | client_wait
        self.server: Optional[LanServer] = None
        self.client: Optional[LanClient] = None

        self.ip_text: str = "127.0.0.1"
        self.player_name: str = "Jogador"
        self.active_field: str = "ip"  # pode ser ip | name
        self.error_msg: str = ""
        self.level_idx: int = 0
        self.skin_idx: int = 0
        # Formato FFA (todo mundo contra todo mundo, sem time) e como os slots se montam.
        self.format_key: str = DEFAULT_MATCH_FORMAT
        self.bots_enabled: bool = True
        # Efeitos CPU/GPU desta sessão multiplayer: CPU é o padrão
        # ao entrar, independente da preferência solo. main.py
        # mantém disponibilidade/motivo em sincronia e aplica a
        # escolha na camada de efeitos (visual local, sem rede).
        self.gpu_choice: bool = False
        self.gpu_available: bool = True
        self.gpu_unavailable_reason: str = ""

        self._choice_name_box = pygame.Rect(SCREEN_WIDTH // 2 - 190, 195, 380, 44)
        self._btn_create = pygame.Rect(SCREEN_WIDTH // 2 - 190, 270, 380, 56)
        self._btn_join = pygame.Rect(SCREEN_WIDTH // 2 - 190, 344, 380, 56)
        self._btn_back = pygame.Rect(SCREEN_WIDTH // 2 - 120, 580, 240, 48)

        self._btn_format = pygame.Rect(SCREEN_WIDTH // 2 - 190, 380, 180, 40)
        self._btn_bots = pygame.Rect(SCREEN_WIDTH // 2 + 10, 380, 180, 40)
        self._btn_start = pygame.Rect(SCREEN_WIDTH // 2 - 180, 510, 360, 54)
        self._btn_prev_map = pygame.Rect(SCREEN_WIDTH // 2 - 190, 440, 44, 40)
        self._btn_next_map = pygame.Rect(SCREEN_WIDTH // 2 + 146, 440, 44, 40)

        # Controle discreto CPU/GPU no canto superior direito do
        # painel, igual nas telas de escolha/host/cliente.
        self._btn_cpu = pygame.Rect(SCREEN_WIDTH // 2 + 148, 78, 52, 24)
        self._btn_gpu = pygame.Rect(SCREEN_WIDTH // 2 + 204, 78, 52, 24)
        self._ip_box = pygame.Rect(SCREEN_WIDTH // 2 - 190, 250, 380, 46)
        self._name_box = pygame.Rect(SCREEN_WIDTH // 2 - 190, 338, 380, 46)
        self._btn_connect = pygame.Rect(SCREEN_WIDTH // 2 - 150, 420, 300, 52)
        # Fileira de cores (SKINS): guarda (rect, skin_idx) e é refeita a cada draw.
        self._color_rects: list = []
        # Estado do apagar contínuo (segurar BACKSPACE no nickname/IP).
        self._bs_held: bool = False
        self._bs_timer: float = 0.0

    def _delete_active_char(self) -> None:
        """Apaga um caractere do campo focado (nickname ou IP)."""
        if self.mode == "choice":
            self.player_name = self.player_name[:-1]
        elif self.mode == "join":
            if self.active_field == "ip":
                self.ip_text = self.ip_text[:-1]
            else:
                self.player_name = self.player_name[:-1]

    def _stop_backspace_repeat(self) -> None:
        self._bs_held = False
        self._bs_timer = 0.0

    def _tick_backspace_repeat(self, dt: float) -> None:
        """Repete o apagar enquanto o BACKSPACE tiver segurado.

        Só vale nos modos com campo de texto; saiu deles (criou sala,
        voltou, perdeu o foco), para na hora — nada de apagar sozinho
        ao voltar pra tela com a tecla já solta.
        """
        if not self._bs_held:
            return
        if self.mode not in ("choice", "join"):
            self._stop_backspace_repeat()
            return
        self._bs_timer -= dt
        guard = 0
        while self._bs_timer <= 0 and guard < 8:
            self._delete_active_char()
            self._bs_timer += _BS_REPEAT_INTERVAL
            guard += 1
        if self._bs_timer < 0:
            # dt gigante (hitch): não acumula dívida de apagar pra depois.
            self._bs_timer = 0.0

    def reset(self, skin_idx: int = 0, keep_lan: bool = False) -> None:
        self._stop_backspace_repeat()
        # Revanche: com keep_lan=True, reaproveita servidor/cliente que já estão vivos — sem
        # fechar socket e sem derrubar quem já está conectado.
        if keep_lan and self.server is not None and self.server.running:
            # Revanche: a cor escolhida na sala continua (não volta pro skin_idx
            # padrão da seleção solo, porque isso resetaria a cor do host).
            # Servidor parado (voltou ao menu no meio da partida) não é
            # revanche: cai no cleanup abaixo e cria sala nova depois.
            self.mode = "host"; self.error_msg = ""; self.skin_idx = self.server.host_skin_idx
            self.server.reset_match()
            return
        if keep_lan and self.client is not None and self.client.connected:
            self.client.reset_match_state()
            self.mode = "client_wait"; self.error_msg = ""; self.skin_idx = self.client.skin_idx
            return
        self.cleanup()
        self.mode = "choice"
        self.error_msg = ""
        self.skin_idx = skin_idx
        self._color_rects = []
        # Entrar no multiplayer sempre começa em CPU (a preferência
        # solo volta ao sair); revanche mantém a escolha da sessão.
        self.gpu_choice = False

    def reuse_for_rematch(self) -> bool:
        """Volta pro lobby na mesma sala. Devolve False se não tiver conexão viva."""
        if self.server is not None and self.server.running:
            self.reset(keep_lan=True); return True
        if self.client is not None and self.client.connected:
            self.reset(keep_lan=True); return True
        return False

    def is_typing(self) -> bool:
        # choice/join têm campo de texto focado: atalho global (M/-/+)
        # não pode vazar pra digitação do nickname/IP.
        return self.mode in ("choice", "join")

    def _cycle_format(self) -> None:
        keys = MATCH_FORMAT_KEYS
        humans = len(self.server.get_players_info()) if self.server is not None else 1
        start = keys.index(self.format_key)
        # Formato não encolhe abaixo do nº de humanos já na sala.
        for step in range(1, len(keys) + 1):
            cand = keys[(start + step) % len(keys)]
            if int(MATCH_FORMATS[cand]["total"]) >= humans:
                if cand == self.format_key:
                    self.error_msg = "Formato não pode ser menor que os jogadores na sala."
                self.format_key = cand
                break
        self._sync_server_config()

    def _toggle_bots(self) -> None:
        self.bots_enabled = not self.bots_enabled
        self._sync_server_config()

    def _sync_server_config(self) -> None:
        if self.server is not None:
            self.server.format_key = self.format_key
            self.server.bots_enabled = self.bots_enabled
            self.server.total_slots = int(MATCH_FORMATS[self.format_key]["total"])
            self.server.broadcast_lobby()

    # === Cor exclusiva pra cada um (SKINS são as cores dos personagens) ===
    def _lobby_players(self) -> list:
        if self.server is not None:
            return self.server.get_players_info()
        if self.client is not None:
            return list(self.client.lobby_players)
        return []

    def _own_id(self) -> int:
        if self.server is not None:
            return 0
        if self.client is not None:
            return self.client.client_id
        return -1

    def _own_skin_idx(self) -> int:
        if self.server is not None:
            return normalize_skin_idx(self.server.host_skin_idx)
        if self.client is not None:
            return normalize_skin_idx(self.client.skin_idx)
        return normalize_skin_idx(self.skin_idx)

    def taken_skins(self) -> dict:
        """skin_idx -> nome de quem está usando a cor, tirando o próprio jogador."""
        own = self._own_id()
        return {
            normalize_skin_idx(p.get("skin_idx", 0)): str(p.get("name", "?"))
            for p in self._lobby_players()
            if int(p.get("id", -1)) != own
        }

    def _request_color(self, idx: int) -> bool:
        """Troca a própria cor no lobby. O host confere na hora; o cliente
        pede pro host e só troca quando o lobby_state confirmar (nada de otimismo).
        Antes da sala existir (choice), a troca é local e direta. Devolve False
        se outro jogador já estiver com aquela cor."""
        idx = normalize_skin_idx(idx)
        if idx == self._own_skin_idx():
            return True
        if self.mode == "choice":
            self.skin_idx = idx
            self._play_click()
            return True
        if self.mode == "host" and self.server is not None:
            if self.server.set_host_skin(idx):
                self.skin_idx = idx
                self._play_click()
                return True
            self.error_msg = f"Cor {SKINS[idx]['name']} já está em uso."
            return False
        if self.mode == "client_wait" and self.client is not None:
            taken = self.taken_skins()
            if idx in taken:
                self.error_msg = f"Cor {SKINS[idx]['name']} já está em uso por {taken[idx]}."
                return False
            self.client.request_skin(idx)
            self._play_click()
            return True
        return False

    def _draw_color_row(self, surface: pygame.Surface, y: int) -> None:
        """Fileira com as 10 cores (SKINS). A sua: borda dourada
        + ✓. A de outro jogador: X e nem clica. Refeita a cada draw."""
        f_tiny = self.assets.font("tiny")
        own = self._own_skin_idx()
        taken = self.taken_skins()
        label = f"Sua cor: {SKINS[own]['name']}"
        surface.blit(f_tiny.render(label, True, (210, 220, 240)),
                     (SCREEN_WIDTH // 2 - 190, y))
        surface.blit(f_tiny.render("X = em uso", True, (150, 160, 180)),
                     (SCREEN_WIDTH // 2 + 110, y))
        x0 = SCREEN_WIDTH // 2 - 190
        top, sw, gap, h = y + 18, 30, 6, 26
        self._color_rects = []
        for idx, skin in enumerate(SKINS):
            r = pygame.Rect(x0 + idx * (sw + gap), top, sw, h)
            self._color_rects.append((r, idx))
            pygame.draw.rect(surface, skin["primary"], r, border_radius=6)
            if idx == own:
                pygame.draw.rect(surface, (245, 200, 75), r, 3, border_radius=6)
                # O check é desenhado na mão (a fonte não tem o glifo ✓).
                pygame.draw.lines(surface, (255, 255, 255), False,
                                  [(r.x + 7, r.centery), (r.centerx - 1, r.bottom - 8),
                                   (r.right - 7, r.y + 7)], 2)
            elif idx in taken:
                pygame.draw.rect(surface, (90, 90, 100), r, 1, border_radius=6)
                pygame.draw.line(surface, (35, 35, 45), (r.x + 6, r.y + 6), (r.right - 6, r.bottom - 6), 2)
                pygame.draw.line(surface, (35, 35, 45), (r.right - 6, r.y + 6), (r.x + 6, r.bottom - 6), 2)
            else:
                pygame.draw.rect(surface, (70, 80, 110), r, 1, border_radius=6)

    def cleanup(self) -> None:
        self._stop_backspace_repeat()
        if self.server is not None:
            self.server.stop()
            self.server = None
        if self.client is not None:
            self.client.disconnect()
            self.client = None

    def _play_click(self) -> None:
        if self.audio:
            self.audio.play("click")

    def _start_host(self) -> None:
        self.cleanup()
        self.player_name = sanitize_nickname(self.player_name, "Anfitrião")
        srv = LanServer(host_name=self.player_name, skin_idx=self.skin_idx,
                        format_key=self.format_key, bots_enabled=self.bots_enabled)
        srv.level_idx = self.level_idx
        ok, err = srv.start()
        if not ok:
            self.error_msg = err
            return
        self.server = srv
        self.error_msg = ""
        self.mode = "host"

    def _try_connect(self) -> None:
        self.cleanup()
        self.player_name = sanitize_nickname(self.player_name, "Jogador")
        cli = LanClient()
        ok, err = cli.connect(
            self.ip_text,
            name=self.player_name,
            skin_idx=self.skin_idx,
            port=DEFAULT_LAN_PORT,
        )
        if not ok:
            self.error_msg = err
            return
        self.client = cli
        self.error_msg = ""
        self.mode = "client_wait"

    def update(self, dt: float) -> str:
        """Atualiza o lobby; devolve 'start_client' quando o host der a largada."""
        self._tick_backspace_repeat(dt)
        if self.mode == "client_wait" and self.client is not None:
            self.format_key = self.client.format_key
            self.bots_enabled = self.client.bots_enabled
            # Cor que o host confirmou (welcome/lobby_state): sem pegar ela, o
            # cliente começaria a partida com a cor que pediu, não a que foi dada.
            self.skin_idx = normalize_skin_idx(self.client.skin_idx)
            if not self.client.connected:
                # Desconectado manda mais que match_started velho: sem
                # isso largava sessão morta em vez de voltar pra tela
                # de entrar na sala.
                self.error_msg = self.client.error_message or "Conexão perdida com o servidor."
                self.client.disconnect()
                self.client = None
                self.mode = "join"
                self._color_rects = []
            elif self.client.match_started:
                self.level_idx = self.client.level_idx
                return "start_client"
        return ""

    def handle_event(self, event: pygame.event.Event) -> str:
        # Soltou o BACKSPACE (ou a janela perdeu o foco com ele segurado,
        # que é quando o KEYUP se perde): para a repetição na hora.
        if event.type == pygame.KEYUP and event.key == pygame.K_BACKSPACE:
            self._stop_backspace_repeat()
            return ""
        if event.type == pygame.WINDOWFOCUSLOST or (
                event.type == pygame.ACTIVEEVENT and not event.gain):
            self._stop_backspace_repeat()
            return ""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._play_click()
                if self.mode in ("host", "client_wait"):
                    self.cleanup()
                    self.mode = "choice"
                    self._color_rects = []
                    return ""
                if self.mode == "join":
                    self.mode = "choice"
                    self.error_msg = ""
                    self._color_rects = []
                    return ""
                self.cleanup()
                return "back"

            if self.mode == "choice":
                if event.key == pygame.K_BACKSPACE:
                    self._delete_active_char()
                    self._bs_held = True
                    self._bs_timer = _BS_REPEAT_DELAY
                    return ""
                if event.unicode and event.unicode.isprintable() and len(self.player_name) < 16:
                    self.player_name += event.unicode
                return ""

            if self.mode == "join":
                if event.key == pygame.K_TAB:
                    # Trocou de campo segurando o BACKSPACE: para a
                    # repetição pra não apagar o outro campo sem querer.
                    self._stop_backspace_repeat()
                    self.active_field = "name" if self.active_field == "ip" else "ip"
                    return ""
                if event.key == pygame.K_RETURN:
                    self._play_click()
                    self._try_connect()
                    return ""
                if event.key == pygame.K_BACKSPACE:
                    self._delete_active_char()
                    self._bs_held = True
                    self._bs_timer = _BS_REPEAT_DELAY
                    return ""
                if event.unicode and event.unicode.isprintable():
                    if self.active_field == "ip" and len(self.ip_text) < 21:
                        if event.unicode in "0123456789.":
                            self.ip_text += event.unicode
                    elif self.active_field == "name" and len(self.player_name) < 16:
                        self.player_name += event.unicode
                return ""

            if self.mode in ("host", "client_wait") \
                    and event.key == pygame.K_g:
                return self._toggle_gpu_choice()
            if self.mode == "host" and self.server is not None:
                if event.key == pygame.K_f:
                    self._cycle_format()
                elif event.key == pygame.K_b:
                    self._toggle_bots()
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    self.level_idx = (self.level_idx - 1) % len(STATE_ORDER)
                    self.server.level_idx = self.level_idx
                    self.server.broadcast_lobby()
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.level_idx = (self.level_idx + 1) % len(STATE_ORDER)
                    self.server.level_idx = self.level_idx
                    self.server.broadcast_lobby()
                elif event.key == pygame.K_RETURN:
                    self._play_click()
                    if not self.bots_enabled and len(self.server.get_players_info()) < 2:
                        self.error_msg = "PvP sem bots: aguarde outro jogador entrar."
                        return ""
                    self.server.start_match()
                    return "start_host"
                elif event.key == pygame.K_0:
                    self._request_color(9)
                elif pygame.K_1 <= event.key <= pygame.K_9:
                    self._request_color(event.key - pygame.K_1)

            if self.mode == "client_wait" and self.client is not None:
                if event.key == pygame.K_0:
                    self._request_color(9)
                elif pygame.K_1 <= event.key <= pygame.K_9:
                    self._request_color(event.key - pygame.K_1)

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._btn_cpu.collidepoint(pos) \
                    or self._btn_gpu.collidepoint(pos):
                return self._set_gpu_choice(
                    self._btn_gpu.collidepoint(pos))
            if self._btn_back.collidepoint(pos):
                self._play_click()
                if self.mode == "choice":
                    self.cleanup()
                    return "back"
                self.cleanup()
                self.mode = "choice"
                self.error_msg = ""
                self._color_rects = []
                return ""

            if self.mode == "choice":
                if self._btn_create.collidepoint(pos):
                    self._play_click()
                    if not self.player_name.strip():
                        self.error_msg = "Informe seu nickname antes de criar a sala."
                        return ""
                    self._start_host()
                elif self._btn_join.collidepoint(pos):
                    self._play_click()
                    if not self.player_name.strip():
                        self.error_msg = "Informe seu nickname antes de entrar em uma sala."
                        return ""
                    self.error_msg = ""
                    self.mode = "join"
                    self._color_rects = []
                else:
                    for rect, idx in self._color_rects:
                        if rect.collidepoint(pos):
                            self._request_color(idx)
                            return ""
            elif self.mode == "join":
                if self._ip_box.collidepoint(pos):
                    self.active_field = "ip"
                elif self._name_box.collidepoint(pos):
                    self.active_field = "name"
                elif self._btn_connect.collidepoint(pos):
                    self._play_click()
                    self._try_connect()
            elif self.mode == "host" and self.server is not None:
                if self._btn_format.collidepoint(pos):
                    self._play_click(); self._cycle_format()
                elif self._btn_bots.collidepoint(pos):
                    self._play_click(); self._toggle_bots()
                elif self._btn_prev_map.collidepoint(pos):
                    self._play_click()
                    self.level_idx = (self.level_idx - 1) % len(STATE_ORDER)
                    self.server.level_idx = self.level_idx
                    self.server.broadcast_lobby()
                elif self._btn_next_map.collidepoint(pos):
                    self._play_click()
                    self.level_idx = (self.level_idx + 1) % len(STATE_ORDER)
                    self.server.level_idx = self.level_idx
                    self.server.broadcast_lobby()
                elif self._btn_start.collidepoint(pos):
                    self._play_click()
                    if not self.bots_enabled and len(self.server.get_players_info()) < 2:
                        self.error_msg = "PvP sem bots: aguarde outro jogador entrar."
                        return ""
                    self.server.start_match()
                    return "start_host"
                else:
                    for rect, idx in self._color_rects:
                        if rect.collidepoint(pos):
                            self._request_color(idx)
                            return ""
            elif self.mode == "client_wait" and self.client is not None:
                for rect, idx in self._color_rects:
                    if rect.collidepoint(pos):
                        self._request_color(idx)
                        return ""
        return ""

    def _set_gpu_choice(self, use_gpu: bool) -> str:
        """Escolha local CPU/GPU da sessão. Devolve a ação pro
        main.py aplicar na camada de efeitos; indisponível não
        bloqueia o lobby, só mostra o motivo."""
        self._play_click()
        if use_gpu and not self.gpu_available:
            self.error_msg = (
                self.gpu_unavailable_reason
                or "GPU indisponível neste computador.")
            return "gpu_unavailable"
        self.gpu_choice = use_gpu
        return "gpu_on" if use_gpu else "gpu_off"

    def _toggle_gpu_choice(self) -> str:
        return self._set_gpu_choice(not self.gpu_choice)

    def _draw_gpu_toggle(self, surface: pygame.Surface) -> None:
        """Segmentado discreto [CPU][GPU] no canto do painel, com o
        selecionado em destaque. GPU indisponível fica apagada."""
        f_tiny = self.assets.font("tiny")
        label = f_tiny.render("Efeitos:", True, (150, 165, 195))
        surface.blit(label, (self._btn_cpu.x - label.get_width() - 8,
                             self._btn_cpu.y + 4))
        mouse = pygame.mouse.get_pos()
        for rect, text, selected, enabled in (
                (self._btn_cpu, "CPU", not self.gpu_choice, True),
                (self._btn_gpu, "GPU", self.gpu_choice,
                 self.gpu_available)):
            if selected and enabled:
                bg, border = (30, 110, 60), (245, 200, 75)
            elif enabled:
                bg, border = (34, 42, 64), (80, 100, 140)
            else:
                bg, border = (40, 44, 56), (70, 76, 92)
            draw_button(
                surface, rect, text, f_tiny, bg=bg, border=border,
                hovered=enabled and rect.collidepoint(mouse),
                radius=6,
                text_color=(245, 248, 255) if enabled
                else (120, 128, 145))

    def _draw_player_list(self, surface: pygame.Surface, players: list,
                            top_y: int) -> None:
        # 8 jogadores nos dois lados, 2 colunas x 4 linhas, nome truncado
        # pra caber na coluna (nickname de 16 + [Anfitrião] vazava).
        f_tiny = self.assets.font("tiny")
        for idx, p in enumerate(players[:8]):
            role = " [Anfitrião]" if p.get("is_host") else ""
            col, row = idx % 2, idx // 2
            px = SCREEN_WIDTH // 2 - 180 + col * 200
            py = top_y + row * 24
            pcol = SKINS[normalize_skin_idx(p.get("skin_idx", 0))]["primary"]
            pygame.draw.circle(surface, pcol, (px + 6, py + 7), 6)
            pygame.draw.circle(surface, (20, 25, 40), (px + 6, py + 7), 6, 1)
            ps = fit_text(f_tiny, f"{p.get('name', '?')}{role}",
                          (235, 240, 250), 178)
            surface.blit(ps, (px + 16, py))

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((18, 22, 34))
        panel = pygame.Rect(SCREEN_WIDTH // 2 - 260, 70, 520, 580)
        draw_panel(surface, panel, bg=(24, 28, 44, 240), border=(80, 120, 200), radius=16)

        title = self.assets.font("medium").render("MULTIJOGADOR (LAN)", True, (110, 200, 255))
        surface.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 115)))

        f_small = self.assets.font("small")
        f_tiny = self.assets.font("tiny")
        mouse = pygame.mouse.get_pos()

        if self.mode == "choice":
            sub = f_tiny.render("Jogue na mesma rede local (Wi-Fi ou cabo Ethernet)", True, (180, 195, 220))
            surface.blit(sub, sub.get_rect(center=(SCREEN_WIDTH // 2, 150)))
            lbl_n = f_tiny.render("Seu Nickname:", True, (200, 210, 230))
            surface.blit(lbl_n, (self._choice_name_box.x, self._choice_name_box.y - 22))
            pygame.draw.rect(surface, (36, 42, 64), self._choice_name_box, border_radius=8)
            pygame.draw.rect(surface, (100, 200, 255), self._choice_name_box, 2, border_radius=8)
            surface.blit(
                f_small.render(self.player_name or " ", True, (255, 255, 255)),
                (self._choice_name_box.x + 12, self._choice_name_box.y + 9),
            )
            draw_button(
                surface, self._btn_create, "Criar Sala (Anfitrião)", f_small,
                bg=(30, 150, 70), border=(50, 200, 100),
                hovered=self._btn_create.collidepoint(mouse),
            )
            draw_button(
                surface, self._btn_join, "Entrar em Sala (Cliente)", f_small,
                bg=(34, 95, 170), border=(90, 175, 255),
                hovered=self._btn_join.collidepoint(mouse),
            )
            self._draw_color_row(surface, 440)

        elif self.mode == "host" and self.server is not None:
            ip_lbl = f_small.render(
                f"Seu IP Local: {self.server.local_ip}  (Porta {self.server.port})",
                True, (120, 255, 160),
            )
            surface.blit(ip_lbl, ip_lbl.get_rect(center=(SCREEN_WIDTH // 2, 162)))

            players = self.server.get_players_info()
            hdr = f_tiny.render(f"Jogadores Conectados ({len(players)}/{self.server.total_slots}):", True, (210, 220, 240))
            surface.blit(hdr, (SCREEN_WIDTH // 2 - 190, 200))
            ffa = f_tiny.render("Todos contra todos (FFA) — sem times", True, (255, 210, 90))
            surface.blit(ffa, ffa.get_rect(center=(SCREEN_WIDTH // 2, 182)))
            draw_button(surface, self._btn_format, f"Formato: {MATCH_FORMATS[self.format_key]['label']}  [F]", f_small,
                        bg=(34, 68, 128), border=(110, 160, 230), hovered=self._btn_format.collidepoint(mouse))
            draw_button(surface, self._btn_bots, ("Com Bots  [B]" if self.bots_enabled else "Só PvP  [B]"), f_small,
                        bg=(34, 68, 128), border=(110, 160, 230), hovered=self._btn_bots.collidepoint(mouse))
            self._draw_player_list(surface, players, 228)
            self._draw_color_row(surface, 334)

            state_name = STATE_ORDER[self.level_idx]
            map_lbl = f_small.render(f"Mapa: {state_name}", True, (255, 230, 120))
            surface.blit(map_lbl, map_lbl.get_rect(center=(SCREEN_WIDTH // 2, 460)))
            draw_button(
                surface, self._btn_prev_map, "<", f_small,
                bg=(34, 68, 128), border=(110, 160, 230),
                hovered=self._btn_prev_map.collidepoint(mouse),
            )
            draw_button(
                surface, self._btn_next_map, ">", f_small,
                bg=(34, 68, 128), border=(110, 160, 230),
                hovered=self._btn_next_map.collidepoint(mouse),
            )
            draw_button(
                surface, self._btn_start, "Iniciar Partida", f_small,
                bg=(30, 150, 70), border=(50, 200, 100),
                hovered=self._btn_start.collidepoint(mouse),
            )

        elif self.mode == "join":
            lbl1 = f_tiny.render("Endereço IP do Anfitrião:", True, (200, 210, 230))
            surface.blit(lbl1, (self._ip_box.x, self._ip_box.y - 24))
            pygame.draw.rect(surface, (36, 42, 64), self._ip_box, border_radius=8)
            pygame.draw.rect(
                surface,
                (100, 200, 255) if self.active_field == "ip" else (70, 80, 110),
                self._ip_box, 2, border_radius=8,
            )
            surface.blit(f_small.render(self.ip_text or " ", True, (255, 255, 255)), (self._ip_box.x + 12, self._ip_box.y + 10))

            lbl2 = f_tiny.render("Seu Nome:", True, (200, 210, 230))
            surface.blit(lbl2, (self._name_box.x, self._name_box.y - 24))
            pygame.draw.rect(surface, (36, 42, 64), self._name_box, border_radius=8)
            pygame.draw.rect(
                surface,
                (100, 200, 255) if self.active_field == "name" else (70, 80, 110),
                self._name_box, 2, border_radius=8,
            )
            surface.blit(f_small.render(self.player_name or " ", True, (255, 255, 255)), (self._name_box.x + 12, self._name_box.y + 10))

            draw_button(
                surface, self._btn_connect, "Conectar", f_small,
                bg=(30, 150, 70), border=(50, 200, 100),
                hovered=self._btn_connect.collidepoint(mouse),
            )

        elif self.mode == "client_wait" and self.client is not None:
            wait_lbl = f_small.render("Conectado! Aguardando anfitrião...", True, (120, 255, 160))
            surface.blit(wait_lbl, wait_lbl.get_rect(center=(SCREEN_WIDTH // 2, 165)))
            players = self.client.lobby_players
            hdr = f_tiny.render(f"Jogadores Conectados ({len(players)}/8):", True, (210, 220, 240))
            surface.blit(hdr, (SCREEN_WIDTH // 2 - 190, 192))
            self._draw_player_list(surface, players, 215)
            self._draw_color_row(surface, 358)
            st_name = STATE_ORDER[self.client.level_idx % len(STATE_ORDER)]
            surface.blit(f_small.render(f"Mapa: {st_name}", True, (255, 230, 120)), (SCREEN_WIDTH // 2 - 180, 420))
            cfg = f"Formato: {MATCH_FORMATS.get(self.format_key, {}).get('label', self.format_key)}  •  {'Com Bots' if self.bots_enabled else 'Só PvP'}  •  FFA"
            surface.blit(f_tiny.render(cfg, True, (255, 210, 90)), (SCREEN_WIDTH // 2 - 180, 448))

        self._draw_gpu_toggle(surface)

        if self.error_msg:
            err_s = fit_text(f_tiny, self.error_msg, (255, 110, 110), 460)
            # No host, 540 caía em cima do botão Iniciar (510-564).
            err_y = 495 if self.mode == "host" else 540
            surface.blit(err_s, err_s.get_rect(center=(SCREEN_WIDTH // 2, err_y)))

        draw_button(
            surface, self._btn_back, "Voltar", f_small,
            bg=(60, 56, 76), border=(130, 125, 160),
            hovered=self._btn_back.collidepoint(mouse),
        )
