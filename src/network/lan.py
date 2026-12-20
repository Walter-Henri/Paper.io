"""
lan.py — conversa TCP na rede local (LAN) do Paperworlds
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Funciona no Wi-Fi ou no cabo Ethernet, desde que seja a mesma rede local.
O protocolo é bem direto: framing de 4 bytes (big-endian uint32) + JSON
comprimido com zlib; assim a entrega vem ordenada e sem perder pacote.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import socket
import struct
import sys
import threading
import time
import zlib
from typing import Any, Dict, List, Optional, Tuple

from src.config.game_config import GAME_VERSION, MATCH_FORMATS, DEFAULT_MATCH_FORMAT, SKINS


def normalize_skin_idx(value: object, fallback: int = 0) -> int:
    """Devolve um índice de cor/skin válido (0..len(SKINS)-1); se vier lixo, cai no fallback."""
    try:
        idx = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return normalize_skin_idx(fallback, 0) if fallback != 0 else 0
    return idx % len(SKINS)


def first_free_skin_idx(taken: object) -> int:
    """Pega a primeira cor livre das SKINS; se estiver tudo ocupado, volta 0 (sem crashar)."""
    try:
        used = {int(t) for t in taken}  # type: ignore[union-attr]
    except (TypeError, ValueError):
        used = set()
    for idx in range(len(SKINS)):
        if idx not in used:
            return idx
    return 0

logger = logging.getLogger(__name__)

DEFAULT_LAN_PORT = 50555
_HEADER_FMT = "!I"
_HEADER_SIZE = 4
_MAX_MSG_BYTES = 16 * 1024 * 1024  # = 16 MB no total
# Envio nunca pode travar quem chama: cliente que parou de ler enche o
# buffer TCP e o sendall bloqueante congelava o host inteiro no broadcast.
_SEND_TIMEOUT = 1.0
_RESYNC_THROTTLE = 0.5   # s entre pedidos de grade completa do mesmo cliente
_SKIN_THROTTLE = 0.1     # s entre trocas de cor do mesmo cliente (anti-flood)


def sanitize_nickname(name: object, fallback: str = "Jogador") -> str:
    """Nickname na forma canônica — host, cliente e lobby usam a mesma regra (os 3).
    Antes cada lado truncava/validava do seu jeito: "" / "   " passava no
    servidor, virava tag vazia no cliente e "Você" hardcoded lá no Player.
    A regra agora: strip, colapsa espaços, remove controles, máx. 16 caracteres,
    e usa o fallback se ficar vazio. Especiais/acentos continuam (UTF-8
    no JSON+zlib); o corte é por caractere, não por byte."""
    raw = "" if name is None else str(name)
    cleaned = "".join(ch if (ch.isprintable() and ord(ch) >= 32 and ord(ch) != 127) else " " for ch in raw)
    cleaned = " ".join(cleaned.split())
    return cleaned[:16] if cleaned else fallback


def get_local_ip() -> str:
    """Descobre o IPv4 local que está ativo na rede (Wi-Fi ou Ethernet)."""
    for target in (("8.8.8.8", 80), ("192.168.1.1", 80), ("10.0.0.1", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(0.3)
                s.connect(target)
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            continue
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def validate_ip(ip_str: str) -> Tuple[bool, str]:
    """Confere se a string é um IPv4 válido mesmo."""
    cleaned = ip_str.strip()
    if not cleaned:
        return False, "Informe o endereço IP do anfitrião."
    try:
        addr = ipaddress.ip_address(cleaned)
        if addr.version != 4:
            return False, "Informe um endereço IPv4 válido (ex: 192.168.1.10)."
        return True, cleaned
    except ValueError:
        return False, "IP inválido. Use o formato IPv4 (ex: 192.168.1.10)."


def _send_msg(sock: socket.socket, payload: Dict[str, Any]) -> None:
    raw = zlib.compress(json.dumps(payload, separators=(",", ":")).encode("utf-8"), level=1)
    header = struct.pack(_HEADER_FMT, len(raw))
    sock.sendall(header + raw)


def _send_msg_locked(sock: socket.socket, payload: Dict[str, Any],
                     lock: threading.Lock, timeout: float = _SEND_TIMEOUT) -> None:
    """Envia com lock por socket e timeout de envio.

    O lock impede dois threads (broadcast do host + lobby_state vindo da
    thread de um cliente, por ex.) de intercalarem header/corpo no mesmo
    socket e corromperem o framing. O timeout é só do envio
    (SO_SNDTIMEO, sem mexer no recv da outra thread); onde a plataforma
    não aceita, cai pro settimeout temporário — quem lê trata
    socket.timeout como "segue esperando"."""
    with lock:
        sndtimeo = getattr(socket, "SO_SNDTIMEO", None)

        def _pack_timeout(value: float) -> bytes:
            # Windows: DWORD em ms. POSIX: struct timeval.
            if sys.platform == "win32":
                return struct.pack("I", int(value * 1000))
            return struct.pack("ll", int(value), int((value % 1) * 1_000_000))

        if sndtimeo is not None:
            try:
                sock.setsockopt(socket.SOL_SOCKET, sndtimeo, _pack_timeout(timeout))
            except OSError:
                sndtimeo = None
        if sndtimeo is not None:
            try:
                _send_msg(sock, payload)
            finally:
                try:
                    sock.setsockopt(socket.SOL_SOCKET, sndtimeo, _pack_timeout(0))
                except OSError:
                    pass
            return
        old_timeout = sock.gettimeout()
        sock.settimeout(timeout)
        try:
            _send_msg(sock, payload)
        finally:
            try:
                sock.settimeout(old_timeout)
            except OSError:
                pass


def _unique_nickname(name: str, taken: Any) -> str:
    """Nickname sem duplicar na sala: repetido ganha sufixo ("Ana 2").

    Dois jogadores com o mesmo nome viravam indistinguíveis no lobby, no
    ranking e nas notificações. Comparação sem caixa; sufixo respeita o
    teto de 16 caracteres do sanitize_nickname."""
    used = {str(t).casefold() for t in taken}
    if name.casefold() not in used:
        return name
    n = 2
    while True:
        suffix = f" {n}"
        candidate = name[:16 - len(suffix)].rstrip() + suffix
        if candidate.casefold() not in used:
            return candidate
        n += 1


def _safe_int(value: object, fallback: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback


def _sanitize_players(value: object) -> List[Dict[str, Any]]:
    """Lista de jogadores vinda da rede: só dicts com id inteiro valem."""
    if not isinstance(value, list):
        return []
    out = []
    for p in value:
        if isinstance(p, dict) and isinstance(p.get("id"), int) \
                and not isinstance(p.get("id"), bool):
            out.append(p)
    return out


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Conexão encerrada pelo par remoto.")
        buf.extend(chunk)
    return bytes(buf)


def _recv_msg(sock: socket.socket) -> Dict[str, Any]:
    header = _recv_exact(sock, _HEADER_SIZE)
    (length,) = struct.unpack(_HEADER_FMT, header)
    if length <= 0 or length > _MAX_MSG_BYTES:
        raise ValueError(f"Tamanho de mensagem inválido: {length}")
    raw = _recv_exact(sock, length)
    return json.loads(zlib.decompress(raw).decode("utf-8"))


class LanServer:
    """Servidor LAN autoritativo, rodando na máquina do anfitrião (Host)."""

    def __init__(self, host_name: str = "Anfitrião", skin_idx: int = 0, port: int = DEFAULT_LAN_PORT,
                 format_key: str = DEFAULT_MATCH_FORMAT, bots_enabled: bool = True) -> None:
        self.port = port
        self.host_name = sanitize_nickname(host_name, "Anfitrião")
        self.host_skin_idx = normalize_skin_idx(skin_idx)
        self.local_ip = get_local_ip()
        self.level_idx = 0
        self.started = False
        self.running = False
        # FFA: total_slots é o total de vagas (humanos+bots). Time não existe em modo nenhum.
        self.format_key = format_key if format_key in MATCH_FORMATS else DEFAULT_MATCH_FORMAT
        self.bots_enabled = bool(bots_enabled)
        self.total_slots = int(MATCH_FORMATS[self.format_key]["total"])

        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._next_id = 1
        # client_id -> {"sock": socket, "name": str, "skin_idx": int, "dir": [dx, dy]}  (mapa dos clientes)
        self._clients: Dict[int, Dict[str, Any]] = {}
        # Nada de _inbox: o loop do cliente já joga o "input" na fila do
        # cliente (ou direto no "dir", se for cliente velho sem seq);
        # o _inbox antigo ninguém lia e ele só crescia (vazamento).
        self._disconnected_ids: List[int] = []
        self._resync_requested: set = set()  # quem pediu a grade inteira de novo
        # último pedido de pausa vindo de um cliente (True/False) e um
        # contador pra o main saber que chegou pedido novo.
        self._pause_request: Optional[bool] = None
        self._pause_request_ver: int = 0
        self._pause_seen_ver: int = 0
        self._accept_thread: Optional[threading.Thread] = None
        # Roster congelado no start_match: quem estava na sala na largada.
        # Se alguém sai logo no início, host e cliente ainda criam as
        # entidades na mesma ordem/contagem — sem isso os IDs divergiam
        # (grade de um lado pintada com o id do outro).
        self._match_roster: Optional[List[Dict[str, Any]]] = None

    def _clear_match_pendings_locked(self) -> None:
        """Zera fila/seq/direção e pendências de todos (sob self._lock).

        Revanche/largada: a sessão nova do cliente numera as viradas do
        zero; se o host guardasse o last_seq da partida anterior, todo
        input novo era descartado como "velho" e a revanche era injogável
        pro convidado. Direção volta a None = nenhum comando ainda (vale
        a direção de spawn até o cliente mandar a primeira)."""
        for c in self._clients.values():
            c["queue"].clear()
            c["last_seq"] = -1
            c["return_pending"] = 0
            c["last_return_seq"] = -1
            c["dir"] = None
            c["last_resync_ts"] = 0.0
            c["last_skin_ts"] = 0.0
        self._disconnected_ids.clear()
        self._resync_requested.clear()
        self._pause_request = None
        self._pause_seen_ver = self._pause_request_ver

    def start(self) -> Tuple[bool, str]:
        """Sobe o servidor TCP na porta configurada (0.0.0.0).

        Restart do mesmo objeto reseta o estado todo: antes o started
        continuava True após stop+start e ninguém mais conseguia entrar
        ("a partida já foi iniciada"), com ids/filas da sala anterior."""
        if self.running or self._sock is not None:
            self.stop()
        with self._lock:
            self.started = False
            self._match_roster = None
            self._next_id = 1
            self._clients.clear()
            self._clear_match_pendings_locked()
            self._pause_request_ver = 0
            self._pause_seen_ver = 0
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", self.port))
            srv.listen(8)
            srv.settimeout(0.5)
            self._sock = srv
            self.running = True
            self.local_ip = get_local_ip()
            self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
            self._accept_thread.start()
            logger.info("Servidor LAN iniciado em %s:%d", self.local_ip, self.port)
            return True, ""
        except OSError as exc:
            self.running = False
            self._sock = None
            logger.error("Falha ao iniciar servidor LAN: %s", exc)
            return False, f"Não foi possível iniciar o servidor na porta {self.port}: {exc}"

    def _accept_loop(self) -> None:
        while self.running and self._sock is not None:
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                try:
                    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                except OSError:
                    pass
                conn.settimeout(5.0)
                join_msg = _recv_msg(conn)
                if not isinstance(join_msg, dict) or join_msg.get("type") != "join":
                    conn.close()
                    continue
                client_ver = str(join_msg.get("version", ""))
                if client_ver != GAME_VERSION:
                    _send_msg(conn, {
                        "type": "error",
                        "message": f"Versão incompatível (servidor {GAME_VERSION}, você {client_ver or '?'}).",
                    })
                    conn.close()
                    continue
                if self.started:
                    _send_msg(conn, {"type": "error", "message": "A partida já foi iniciada."})
                    conn.close()
                    continue
                if len(self._clients) + 1 >= self.total_slots:
                    _send_msg(conn, {"type": "error", "message": f"Sala cheia (formato {MATCH_FORMATS[self.format_key]['label']}, {self.total_slots} slots)."})
                    conn.close()
                    continue

                with self._lock:
                    if self.started or not self.running:
                        # Largada/stop no meio do handshake: entrar agora
                        # ficaria fora do roster congelado da partida.
                        _send_msg(conn, {"type": "error", "message": "A partida já foi iniciada."})
                        conn.close()
                        continue
                    cid = self._next_id
                    self._next_id += 1
                    # Nickname repetido ganha sufixo: dois "Ana" na sala
                    # eram indistinguíveis no lobby/ranking/notificações.
                    name = _unique_nickname(
                        sanitize_nickname(join_msg.get("name"), f"Jogador {cid}"),
                        [self.host_name] + [c["name"] for c in self._clients.values()],
                    )
                    # Cor que veio no join: se já tiver dono (host ou outro cliente),
                    # o host entrega a primeira livre — nunca duplica nem barra a entrada.
                    taken = {self.host_skin_idx} | {c["skin_idx"] for c in self._clients.values()}
                    wanted = normalize_skin_idx(join_msg.get("skin_idx", 0))
                    skin_idx = wanted if wanted not in taken else first_free_skin_idx(taken)
                    send_lock = threading.Lock()
                    self._clients[cid] = {
                        "sock": conn,
                        "name": name,
                        "skin_idx": skin_idx,
                        "dir": None,  # nenhum comando ainda: vale o spawn
                        # fila de viradas numeradas: sem ela, duas viradas
                        # rápidas entre frames do host viravam só a última.
                        "queue": [],
                        "last_seq": -1,
                        "return_pending": 0,
                        "last_return_seq": -1,
                        "addr": addr[0],
                        "send_lock": send_lock,
                        "last_resync_ts": 0.0,
                        "last_skin_ts": 0.0,
                    }

                conn.settimeout(None)
                # "name" é campo opcional novo: cliente velho ignora, o
                # novo sabe o nickname final (com sufixo, se duplicado).
                _send_msg_locked(conn, {"type": "welcome", "client_id": cid,
                                        "skin_idx": skin_idx, "name": name},
                                 send_lock)
                self.broadcast_lobby()
                t = threading.Thread(target=self._client_loop, args=(cid, conn), daemon=True)
                t.start()
            except Exception as exc:
                logger.warning("Erro no handshake de cliente LAN: %s", exc)
                with self._lock:
                    # Handshake que morreu no meio (ex.: welcome não saiu)
                    # não pode deixar cliente fantasma ocupando slot/cor.
                    for cid in [k for k, c in self._clients.items()
                                if c["sock"] is conn]:
                        del self._clients[cid]
                try:
                    conn.close()
                except OSError:
                    pass

    def _client_loop(self, cid: int, conn: socket.socket) -> None:
        while self.running:
            try:
                msg = _recv_msg(conn)
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                if mtype == "input":
                    d = msg.get("dir")
                    if isinstance(d, list) and len(d) == 2:
                        try:
                            dx, dy = float(d[0]), float(d[1])
                        except (TypeError, ValueError):
                            dx = dy = 0.0
                        # só direção cardinal vale: diagonal/zero/lixo não entra
                        if (abs(dx), abs(dy)) in ((1.0, 0.0), (0.0, 1.0)):
                            seq = msg.get("seq")
                            with self._lock:
                                c = self._clients.get(cid)
                                if c is not None:
                                    if isinstance(seq, int) and not isinstance(seq, bool):
                                        # numerado: entra na fila em ordem;
                                        # repetido/velho é descartado. Teto de
                                        # 8: cliente travado que volta despejando
                                        # virada antiga perde as mais velhas.
                                        if seq > c["last_seq"]:
                                            c["last_seq"] = seq
                                            c["queue"].append((dx, dy))
                                            del c["queue"][:-8]
                                    else:
                                        # cliente velho, sem seq: comportamento
                                        # antigo, última direção sobrescreve.
                                        c["dir"] = [dx, dy]
                                        c["queue"].clear()
                elif mtype == "return":
                    # Ativação do Retorno guardado: numerada igual à
                    # direção, repetida/velha descartada. Cliente velho
                    # nunca manda; host velho ignora o tipo desconhecido.
                    seq = msg.get("seq")
                    with self._lock:
                        c = self._clients.get(cid)
                        if c is not None and isinstance(seq, int) \
                                and not isinstance(seq, bool) \
                                and seq > c.get("last_return_seq", -1):
                            c["last_return_seq"] = seq
                            c["return_pending"] = min(
                                4, c.get("return_pending", 0) + 1)
                elif mtype == "pause":
                    # Convidado pediu pausa/retomada: quem decide é o host
                    # (main lê via pop_pause_request e ecoa no snapshot).
                    with self._lock:
                        self._pause_request = bool(msg.get("paused"))
                        self._pause_request_ver += 1
                elif mtype == "resync":
                    # Cliente perdeu diffs da grade: anota pra reenviar a
                    # grade inteira no próximo broadcast do host. Com
                    # throttle: sem ele, flood de resync forçava grade
                    # completa (o snapshot mais caro) a cada broadcast.
                    now = time.monotonic()
                    with self._lock:
                        c = self._clients.get(cid)
                        if c is not None and now - c.get("last_resync_ts", 0.0) >= _RESYNC_THROTTLE:
                            c["last_resync_ts"] = now
                            self._resync_requested.add(cid)
                elif mtype == "skin":
                    # Troca de cor só no lobby (request_skin barra com a
                    # partida rolando), com throttle anti-flood: cada
                    # troca aceita/rejeitada gera broadcast_lobby pra todos.
                    if self.started:
                        continue
                    now = time.monotonic()
                    with self._lock:
                        c = self._clients.get(cid)
                        throttled = c is None or now - c.get("last_skin_ts", 0.0) < _SKIN_THROTTLE
                        if not throttled:
                            c["last_skin_ts"] = now
                    if throttled:
                        continue
                    # Quem valida é só o host; quem chega primeiro leva e
                    # quem perde no conflito recebe o lobby atual.
                    accepted = self.request_skin(cid, msg.get("skin_idx", 0))
                    if not accepted:
                        self.broadcast_lobby()
                # O resto não precisa de inbox: o "input" já foi aplicado aí em cima.
            except socket.timeout:
                # Timeout emprestado do envio (broadcast): não é queda,
                # é só o recv acordando — segue esperando input.
                with self._lock:
                    alive = cid in self._clients and self._clients[cid]["sock"] is conn
                if self.running and alive:
                    continue
                break
            except Exception:
                break

        with self._lock:
            # Só anota desconexão se ainda era o cliente registrado:
            # broadcast/stop já podem ter removido (e anotado) — duplicar
            # o cid fazia o host processar a mesma queda duas vezes, e
            # thread velha de sala anterior não pode derrubar cliente
            # novo que reusou o cid após restart.
            if cid in self._clients and self._clients[cid]["sock"] is conn:
                del self._clients[cid]
                self._disconnected_ids.append(cid)
        try:
            conn.close()
        except OSError:
            pass
        if not self.started and self.running:
            self.broadcast_lobby()

    def request_skin(self, cid: int, skin_idx: object) -> bool:
        """Quem manda nas cores: troca a cor do jogador cid (0 = host).

        Aceita se a cor estiver livre ou se já for a cor de quem está
        pedindo (pedir a própria cor de novo não é conflito). Se estiver
        com outro, rejeita — e o solicitante fica com a cor anterior. Ao
        trocar, a cor antiga libera sozinha. Se aceitar, o mapa de cores
        sai pra todo mundo via broadcast_lobby(). Thread-safe: decisão e
        escrita rolam sob o mesmo lock, então dois pedidos simultâneos da
        mesma cor não ganham juntos (vale a ordem de chegada).
        Com a partida rolando não troca: a cor é a identidade do jogador
        na grade/roster congelado, trocar no meio dessincronizava tudo.
        """
        if self.started:
            return False
        wanted = normalize_skin_idx(skin_idx)
        with self._lock:
            if cid == 0:
                current = self.host_skin_idx
                taken = {c["skin_idx"] for c in self._clients.values()}
            else:
                info = self._clients.get(cid)
                if info is None:
                    return False
                current = info["skin_idx"]
                taken = {self.host_skin_idx} | {c["skin_idx"] for k, c in self._clients.items() if k != cid}
            if wanted != current and wanted in taken:
                return False
            if wanted == current:
                return True
            if cid == 0:
                self.host_skin_idx = wanted
            else:
                info["skin_idx"] = wanted
        self.broadcast_lobby()
        return True

    def set_host_skin(self, skin_idx: object) -> bool:
        """Troca a cor do anfitrião (passa pela mesma validação do request_skin)."""
        return self.request_skin(0, skin_idx)

    def get_players_info(self) -> List[Dict[str, Any]]:
        """Lista ordenada de quem está na sala (o Host é o id=0).

        Com a partida rolando devolve o roster congelado na largada, não
        quem continua conectado: é dele que host e cliente criam as
        entidades, na mesma ordem, mesmo se alguém sair no início."""
        with self._lock:
            if self.started and self._match_roster is not None:
                return [dict(p) for p in self._match_roster]
            return self._players_info_locked()

    def _players_info_locked(self) -> List[Dict[str, Any]]:
        players = [{"id": 0, "name": self.host_name, "skin_idx": self.host_skin_idx, "is_host": True}]
        for cid in sorted(self._clients):
            c = self._clients[cid]
            players.append({
                "id": cid,
                "name": c["name"],
                "skin_idx": c["skin_idx"],
                "is_host": False,
            })
        return players

    def get_client_dir(self, cid: int) -> Tuple[float, float]:
        with self._lock:
            c = self._clients.get(cid)
            if c and c["dir"] is not None:
                return float(c["dir"][0]), float(c["dir"][1])
        return (0.0, 0.0)

    def pop_client_dir(self, cid: int) -> Tuple[float, float]:
        """Próxima direção do cliente: tira UMA virada da fila (a mais
        antiga) e ela vira a direção atual. Fila vazia devolve a atual.
        Uma por update é o que dá paridade com o anfitrião: virada rápida
        em sequência executa todas, em ordem, uma por frame."""
        with self._lock:
            c = self._clients.get(cid)
            if c is None:
                return (0.0, 0.0)
            if c["queue"]:
                dx, dy = c["queue"].pop(0)
                c["dir"] = [dx, dy]
            if c["dir"] is None:
                # Nenhum comando ainda (largada/revanche/respawn): (0,0)
                # = host mantém a direção de spawn até o cliente mandar.
                return (0.0, 0.0)
            return float(c["dir"][0]), float(c["dir"][1])

    def pop_client_return(self, cid: int) -> bool:
        """True se o cliente pediu pra ativar o Retorno (consome 1)."""
        with self._lock:
            c = self._clients.get(cid)
            if c is not None and c.get("return_pending", 0) > 0:
                c["return_pending"] -= 1
                return True
            return False

    def clear_client_queue(self, cid: int) -> None:
        """Joga fora viradas enfileiradas (respawn: comando de antes da
        morte não pode virar o personagem recém-nascido). A direção
        atual também zera: sem isso o host reaplicava a direção de
        antes da morte até o cliente reenviar a dele pós-snap."""
        with self._lock:
            c = self._clients.get(cid)
            if c is not None:
                c["queue"].clear()
                c["dir"] = None
                c["return_pending"] = 0

    def pop_pause_request(self) -> Optional[bool]:
        """Pedido de pausa/retomada novo de algum cliente, ou None."""
        with self._lock:
            if self._pause_request_ver == self._pause_seen_ver:
                return None
            self._pause_seen_ver = self._pause_request_ver
            return self._pause_request

    def pop_resync_requested(self) -> List[int]:
        """Cids que pediram a grade de novo desde a última leitura."""
        with self._lock:
            out = list(self._resync_requested)
            self._resync_requested.clear()
            return out

    def pop_disconnected(self) -> List[int]:
        with self._lock:
            out = list(self._disconnected_ids)
            self._disconnected_ids.clear()
            return out

    def broadcast(self, payload: Dict[str, Any]) -> None:
        # Antes o sendall era bloqueante (timeout=None) — cliente que
        # parava de ler enchia o buffer TCP e congelava o host inteiro
        # no broadcast. Agora: copia sob lock, envia fora dele com lock
        # por cliente + timeout de envio, e quem estoura o timeout (ou
        # morreu) sai da sala e entra na fila de desconectados.
        with self._lock:
            items = list(self._clients.items())
        dead: List[Tuple[int, socket.socket]] = []
        for cid, info in items:
            try:
                _send_msg_locked(info["sock"], payload,
                                 info.get("send_lock") or threading.Lock())
            except Exception:
                dead.append((cid, info["sock"]))
        if dead:
            with self._lock:
                for cid, sock in dead:
                    if cid in self._clients and self._clients[cid]["sock"] is sock:
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        try:
                            sock.close()
                        except OSError:
                            pass
                        del self._clients[cid]
                        self._disconnected_ids.append(cid)

    def _match_config(self) -> dict:
        return {"format_key": self.format_key, "bots_enabled": self.bots_enabled,
                "total_slots": self.total_slots, "ffa": True}

    def broadcast_lobby(self) -> None:
        self.broadcast({
            "type": "lobby_state",
            "level_idx": self.level_idx,
            "players": self.get_players_info(),
            **self._match_config(),
        })

    def start_match(self) -> None:
        """Largada: congela o roster e limpa fila/seq/direção/pendências.

        O roster vai em "players" (cliente velho já usa) e também no
        campo opcional "entities" (cliente novo prefere ele): se alguém
        sai logo no início, os dois lados ainda criam as entidades na
        mesma ordem/contagem e os IDs não divergem. Limpar as
        pendências aqui também cobre input/pausa mandados no lobby."""
        with self._lock:
            if self.started:
                return
            # started + roster no mesmo lock: ninguém entra/sai entre
            # congelar a lista e fechar a porta da sala.
            self.started = True
            roster = self._players_info_locked()
            self._match_roster = [dict(p) for p in roster]
            self._clear_match_pendings_locked()
        self.broadcast({
            "type": "start_match",
            "level_idx": self.level_idx,
            "players": roster,
            "entities": [dict(p) for p in roster],
            **self._match_config(),
        })

    def reset_match(self) -> None:
        """Reabre o lobby pra revanche sem derrubar sockets/clientes.

        Limpa fila/seq/direção/pendências e o roster congelado: sem
        isso a sessão nova do convidado numerava do zero e o host
        descartava tudo pelo last_seq da partida anterior."""
        with self._lock:
            self.started = False
            self._match_roster = None
            self._clear_match_pendings_locked()
        self.broadcast_lobby()

    def stop(self) -> None:
        """Fecha servidor e clientes sem vazar socket/thread/estado.

        Voltar ao menu e criar sala de novo na mesma porta tem que
        funcionar: listener fechado, accept thread encerrada (senão ela
        competia com a do próximo start no mesmo objeto), clientes
        derrubados e estado de partida zerado."""
        self.running = False
        self.started = False
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
            self._match_roster = None
            self._disconnected_ids.clear()
            self._resync_requested.clear()
            self._pause_request = None
            self._pause_seen_ver = self._pause_request_ver
        for info in clients:
            try:
                info["sock"].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                info["sock"].close()
            except OSError:
                pass
        thread = self._accept_thread
        self._accept_thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)


class LanClient:
    """Cliente LAN: é quem se conecta no servidor do anfitrião."""

    def __init__(self) -> None:
        self.client_id: int = -1
        self.connected: bool = False
        self.error_message: str = ""
        self.name: str = "Jogador"  # nickname final (host pode pôr sufixo)
        self.lobby_players: List[Dict[str, Any]] = []
        # Roster congelado da largada (campo "entities" do start_match;
        # host velho não manda e aí vale o "players" da mesma mensagem).
        self.match_roster: List[Dict[str, Any]] = []
        self.skin_idx: int = 0  # minha cor (skin), quem atribui/confirma é o host
        self.level_idx: int = 0
        self.match_started: bool = False
        self.format_key: str = DEFAULT_MATCH_FORMAT
        self.bots_enabled: bool = True
        self.total_slots: int = int(MATCH_FORMATS[DEFAULT_MATCH_FORMAT]["total"])

        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._latest_state: Optional[Dict[str, Any]] = None
        self._recv_thread: Optional[threading.Thread] = None
        self._last_state_ts: float = 0.0   # quando chegou o último state (heartbeat)
        self._last_resync_ts: float = 0.0  # quando mandei o último pedido de resync
        self._last_skin_ts: float = 0.0    # quando pedi a última troca de cor
        # Geração da partida: sobe a cada start_match; _ended_gen marca a
        # última que terminou (state finished ou volta ao lobby). É o que
        # distingue "match_started da partida velha" de "host já largou a
        # revanche antes de eu clicar em Jogar Novamente".
        self._match_gen: int = 0
        self._ended_gen: int = 0
        # Seq de input persiste entre sessões (revanche): host novo zera
        # o last_seq na largada, mas host velho não — continuar numerando
        # de onde parou mantém o convidado jogável nos dois.
        self.input_seq: int = 0

    def connect(self, ip: str, name: str = "Jogador", skin_idx: int = 0, port: int = DEFAULT_LAN_PORT) -> Tuple[bool, str]:
        ok, cleaned_or_err = validate_ip(ip)
        if not ok:
            self.error_message = cleaned_or_err
            return False, cleaned_or_err
        # Reconectar no mesmo objeto: fecha a conexão/thread anterior
        # antes (thread velha lendo do socket novo corrompia tudo) e
        # zera o estado da sala anterior.
        self.disconnect()
        with self._lock:
            self.client_id = -1
            self.lobby_players = []
            self.match_roster = []
            self.match_started = False
            self._latest_state = None
            self._match_gen = 0
            self._ended_gen = 0
            self._last_resync_ts = 0.0
            self._last_skin_ts = 0.0

        sock: Optional[socket.socket] = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(4.0)
            sock.connect((cleaned_or_err, port))
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            except OSError:
                pass
            _send_msg(sock, {"type": "join", "name": sanitize_nickname(name, "Jogador"), "skin_idx": normalize_skin_idx(skin_idx), "version": GAME_VERSION})
            reply = _recv_msg(sock)
            # Reply malformado (não-dict, welcome sem client_id, id lixo)
            # é erro de conexão, não crash: antes AttributeError/KeyError
            # escapavam do connect e derrubavam o jogo no lobby.
            if not isinstance(reply, dict):
                sock.close()
                self.error_message = "Resposta inesperada do servidor."
                return False, self.error_message
            if reply.get("type") == "error":
                msg = str(reply.get("message", "Conexão recusada pelo servidor."))
                sock.close()
                self.error_message = msg
                return False, msg
            cid = reply.get("client_id")
            if reply.get("type") != "welcome" or not isinstance(cid, int) \
                    or isinstance(cid, bool) or cid <= 0:
                sock.close()
                self.error_message = "Resposta inesperada do servidor."
                return False, self.error_message

            self.client_id = cid
            # O host pode ter trocado a cor que eu pedi (estava ocupada) e
            # posto sufixo no nickname duplicado: vale o que veio no
            # welcome ("name" é opcional — host velho não manda).
            self.skin_idx = normalize_skin_idx(reply.get("skin_idx", skin_idx))
            self.name = sanitize_nickname(reply.get("name"), sanitize_nickname(name, "Jogador"))
            sock.settimeout(None)
            self._sock = sock
            self.connected = True
            self.error_message = ""
            self._last_state_ts = time.monotonic()
            self._recv_thread = threading.Thread(
                target=self._recv_loop, args=(sock,), daemon=True)
            self._recv_thread.start()
            return True, ""
        except ConnectionRefusedError:
            self.error_message = "Conexão recusada. Verifique se o anfitrião criou a sala."
            return False, self.error_message
        except socket.timeout:
            self.error_message = "Tempo esgotado. Servidor indisponível ou IP incorreto."
            return False, self.error_message
        except Exception as exc:
            # OSError, zlib/JSON quebrado, framing inválido: tudo vira
            # mensagem no lobby, com o socket fechado (sem vazamento).
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            self.error_message = f"Erro de rede: {exc}"
            return False, self.error_message

    def _apply_lobby_msg_locked(self, msg: Dict[str, Any]) -> None:
        self.lobby_players = _sanitize_players(msg.get("players"))
        self._sync_own_skin_locked()
        self.level_idx = _safe_int(msg.get("level_idx", 0), self.level_idx)
        fmt = str(msg.get("format_key", self.format_key))
        self.format_key = fmt if fmt in MATCH_FORMATS else self.format_key
        self.bots_enabled = bool(msg.get("bots_enabled", True))
        self.total_slots = max(1, _safe_int(msg.get("total_slots", self.total_slots),
                                            self.total_slots))

    def _recv_loop(self, sock: socket.socket) -> None:
        # Socket capturado: thread de conexão antiga não lê nem derruba
        # a conexão nova se o objeto for reusado (reconnect).
        while self.connected and self._sock is sock:
            try:
                msg = _recv_msg(sock)
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                if mtype == "lobby_state":
                    with self._lock:
                        self._apply_lobby_msg_locked(msg)
                        if self.match_started:
                            # Host voltou pro lobby (revanche): a partida
                            # anterior acabou e o snapshot velho não vale
                            # pra próxima sessão.
                            self._ended_gen = self._match_gen
                            self.match_started = False
                            self.match_roster = []
                            self._latest_state = None
                elif mtype == "start_match":
                    with self._lock:
                        self._apply_lobby_msg_locked(msg)
                        # Roster congelado: "entities" (host novo) ou
                        # "players" da largada (host velho).
                        roster = _sanitize_players(msg.get("entities")) \
                            or list(self.lobby_players)
                        self.match_roster = [dict(p) for p in roster]
                        self._match_gen += 1
                        self.match_started = True
                        self._latest_state = None
                    self._last_state_ts = time.monotonic()
                elif mtype == "state":
                    self._last_state_ts = time.monotonic()
                    with self._lock:
                        self._latest_state = msg
                        if msg.get("finished"):
                            self._ended_gen = self._match_gen
            except socket.timeout:
                # Timeout emprestado do envio: segue esperando.
                if self.connected and self._sock is sock:
                    continue
                break
            except Exception:
                with self._lock:
                    if self._sock is sock:
                        self.connected = False
                        if not self.error_message:
                            self.error_message = "Conexão perdida com o anfitrião."
                break

    def _sync_own_skin_locked(self) -> None:
        """Atualiza self.skin_idx com a minha entrada em lobby_players.

        Roda sob self._lock, a cada lobby_state/start_match: o mapa de
        cores do host é a verdade — cliente nunca aplica cor por conta própria."""
        for p in self.lobby_players:
            if isinstance(p, dict) and _safe_int(p.get("id", -1), -1) == self.client_id:
                self.skin_idx = normalize_skin_idx(p.get("skin_idx", self.skin_idx))
                return

    def _send(self, payload: Dict[str, Any]) -> None:
        """Envio com lock + timeout: host que parou de ler não congela
        o cliente no sendall, e envios concorrentes não intercalam."""
        sock = self._sock
        if not self.connected or sock is None:
            return
        try:
            _send_msg_locked(sock, payload, self._send_lock)
        except Exception:
            with self._lock:
                if self._sock is sock:
                    self.connected = False
                    self.error_message = "Conexão perdida com o anfitrião."

    def request_skin(self, skin_idx: object) -> None:
        """Pede a troca de cor pro host (lobby). Nada de aplicar local antes:
        a cor só muda quando o host confirmar pelo lobby_state. Com
        throttle (o host também limita): flood de clique não vira flood
        de broadcast_lobby pra sala inteira."""
        now = time.monotonic()
        if now - self._last_skin_ts < _SKIN_THROTTLE:
            return
        self._last_skin_ts = now
        self._send({"type": "skin", "skin_idx": normalize_skin_idx(skin_idx)})

    def last_state_age(self) -> float:
        """Segundos desde o último state que chegou (0 se ainda não veio nenhum)."""
        if self._last_state_ts <= 0.0:
            return 0.0
        return time.monotonic() - self._last_state_ts

    def send_resync(self) -> None:
        """Pede a grade inteira pro host (no máximo 1 vez a cada 0,5 s)."""
        now = time.monotonic()
        if now - self._last_resync_ts < _RESYNC_THROTTLE:
            return
        self._last_resync_ts = now
        self._send({"type": "resync"})

    def send_input(self, dx: float, dy: float, seq: Optional[int] = None) -> None:
        msg: Dict[str, Any] = {"type": "input", "dir": [dx, dy]}
        if seq is not None:
            # número da virada: o host enfileira em ordem e descarta
            # repetida/velha, em vez de uma virada atropelar a outra.
            msg["seq"] = int(seq)
        self._send(msg)

    def send_return(self, seq: Optional[int] = None) -> None:
        """Pede pro host ativar o Retorno guardado (host decide)."""
        msg: Dict[str, Any] = {"type": "return"}
        if seq is not None:
            msg["seq"] = int(seq)
        self._send(msg)

    def send_pause_request(self, paused: bool) -> None:
        """Pede pausa/retomada pro host. Quem manda é ele: o estado que
        vale volta no snapshot (campo "paused")."""
        self._send({"type": "pause", "paused": bool(paused)})

    def pop_latest_state(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            st = self._latest_state
            self._latest_state = None
            return st

    def note_session_started(self) -> None:
        """Sessão nova criada: o relógio do timeout de 5 s começa agora.

        Sem isso, revanche em que o host já largou (ou host velho sem
        heartbeat na contagem) podia estourar o timeout antes do
        primeiro snapshot da sessão nova chegar."""
        self._last_state_ts = time.monotonic()

    def reset_match_state(self) -> None:
        """Cliente volta a esperar o host (revanche), sem desconectar.

        Limpa o snapshot pendente (o finished da partida anterior
        encerrava a sessão nova no primeiro frame) e só volta pra
        espera se a revanche ainda não largou: se o host já deu
        start_match antes do clique em Jogar Novamente, match_started
        continua True e o lobby entra direto — antes o cliente ficava
        preso no lobby com a partida já rolando."""
        with self._lock:
            self._latest_state = None
            self._last_resync_ts = 0.0
            if not (self.match_started and self._match_gen > self._ended_gen):
                self.match_started = False
                self.match_roster = []
        self._last_state_ts = time.monotonic()

    def disconnect(self) -> None:
        """Fecha socket e thread de recepção sem vazar estado.

        shutdown antes do close: só o close não interrompe o recv()
        travado na thread de recepção e o FIN nem sai — o host nunca
        ficava sabendo que desconectou. Join na thread pra reconnect
        no mesmo objeto não competir com a leitura antiga."""
        self.connected = False
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread = self._recv_thread
        self._recv_thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        with self._lock:
            self.match_started = False
            self.match_roster = []
            self._latest_state = None
