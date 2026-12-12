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
        self.host_name = host_name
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

    def start(self) -> Tuple[bool, str]:
        """Sobe o servidor TCP na porta configurada (0.0.0.0)."""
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
                if join_msg.get("type") != "join":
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
                    cid = self._next_id
                    self._next_id += 1
                    name = sanitize_nickname(join_msg.get("name"), f"Jogador {cid}")
                    # Cor que veio no join: se já tiver dono (host ou outro cliente),
                    # o host entrega a primeira livre — nunca duplica nem barra a entrada.
                    taken = {self.host_skin_idx} | {c["skin_idx"] for c in self._clients.values()}
                    wanted = normalize_skin_idx(join_msg.get("skin_idx", 0))
                    skin_idx = wanted if wanted not in taken else first_free_skin_idx(taken)
                    self._clients[cid] = {
                        "sock": conn,
                        "name": name,
                        "skin_idx": skin_idx,
                        "dir": [1.0, 0.0],
                        # fila de viradas numeradas: sem ela, duas viradas
                        # rápidas entre frames do host viravam só a última.
                        "queue": [],
                        "last_seq": -1,
                        "addr": addr[0],
                    }

                conn.settimeout(None)
                _send_msg(conn, {"type": "welcome", "client_id": cid, "skin_idx": skin_idx})
                self.broadcast_lobby()
                t = threading.Thread(target=self._client_loop, args=(cid, conn), daemon=True)
                t.start()
            except Exception as exc:
                logger.warning("Erro no handshake de cliente LAN: %s", exc)
                try:
                    conn.close()
                except OSError:
                    pass

    def _client_loop(self, cid: int, conn: socket.socket) -> None:
        while self.running:
            try:
                msg = _recv_msg(conn)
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
                elif mtype == "pause":
                    # Convidado pediu pausa/retomada: quem decide é o host
                    # (main lê via pop_pause_request e ecoa no snapshot).
                    with self._lock:
                        self._pause_request = bool(msg.get("paused"))
                        self._pause_request_ver += 1
                elif mtype == "resync":
                    # Cliente perdeu diffs da grade: anota pra reenviar
                    # a grade inteira no próximo broadcast do host.
                    with self._lock:
                        self._resync_requested.add(cid)
                elif mtype == "skin":
                    # Troca de cor no lobby: quem valida é só o host. Quem chega
                    # primeiro leva; quem perde no conflito recebe o lobby atual.
                    accepted = self.request_skin(cid, msg.get("skin_idx", 0))
                    if not accepted:
                        self.broadcast_lobby()
                # O resto não precisa de inbox: o "input" já foi aplicado aí em cima.
            except Exception:
                break

        with self._lock:
            if cid in self._clients:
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
        """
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
        """Lista ordenada de quem está conectado (o Host é o id=0)."""
        players = [{"id": 0, "name": self.host_name, "skin_idx": self.host_skin_idx, "is_host": True}]
        with self._lock:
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
            if c:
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
            return float(c["dir"][0]), float(c["dir"][1])

    def clear_client_queue(self, cid: int) -> None:
        """Joga fora viradas enfileiradas (respawn: comando de antes da
        morte não pode virar o personagem recém-nascido)."""
        with self._lock:
            c = self._clients.get(cid)
            if c is not None:
                c["queue"].clear()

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
        # Antes o sendall era bloqueante (timeout=None) DENTRO do lock — um cliente
        # lento travava accept, cliente e host de uma vez. Agora copia sob lock,
        # envia fora dele e só remove quem morreu, também sob lock.
        with self._lock:
            items = list(self._clients.items())
        dead: List[int] = []
        for cid, info in items:
            try:
                _send_msg(info["sock"], payload)
            except Exception:
                dead.append(cid)
        if dead:
            with self._lock:
                for cid in dead:
                    if cid in self._clients:
                        try:
                            self._clients[cid]["sock"].close()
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
        self.started = True
        self.broadcast({
            "type": "start_match",
            "level_idx": self.level_idx,
            "players": self.get_players_info(),
            **self._match_config(),
        })

    def reset_match(self) -> None:
        """Reabre o lobby pra revanche sem derrubar sockets/clientes."""
        self.started = False
        self.broadcast_lobby()

    def stop(self) -> None:
        self.running = False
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
            for info in self._clients.values():
                try:
                    info["sock"].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    info["sock"].close()
                except OSError:
                    pass
            self._clients.clear()


class LanClient:
    """Cliente LAN: é quem se conecta no servidor do anfitrião."""

    def __init__(self) -> None:
        self.client_id: int = -1
        self.connected: bool = False
        self.error_message: str = ""
        self.lobby_players: List[Dict[str, Any]] = []
        self.skin_idx: int = 0  # minha cor (skin), quem atribui/confirma é o host
        self.level_idx: int = 0
        self.match_started: bool = False
        self.format_key: str = DEFAULT_MATCH_FORMAT
        self.bots_enabled: bool = True
        self.total_slots: int = int(MATCH_FORMATS[DEFAULT_MATCH_FORMAT]["total"])

        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._latest_state: Optional[Dict[str, Any]] = None
        self._recv_thread: Optional[threading.Thread] = None
        self._last_state_ts: float = 0.0   # quando chegou o último state (heartbeat)
        self._last_resync_ts: float = 0.0  # quando mandei o último pedido de resync

    def connect(self, ip: str, name: str = "Jogador", skin_idx: int = 0, port: int = DEFAULT_LAN_PORT) -> Tuple[bool, str]:
        ok, cleaned_or_err = validate_ip(ip)
        if not ok:
            self.error_message = cleaned_or_err
            return False, cleaned_or_err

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
            if reply.get("type") == "error":
                msg = str(reply.get("message", "Conexão recusada pelo servidor."))
                sock.close()
                self.error_message = msg
                return False, msg
            if reply.get("type") != "welcome":
                sock.close()
                self.error_message = "Resposta inesperada do servidor."
                return False, self.error_message

            self.client_id = int(reply["client_id"])
            # O host pode ter trocado a cor que eu pedi (estava ocupada):
            # vale a cor que veio no welcome; o lobby_state confirma depois.
            self.skin_idx = normalize_skin_idx(reply.get("skin_idx", skin_idx))
            sock.settimeout(None)
            self._sock = sock
            self.connected = True
            self.error_message = ""
            self._last_state_ts = time.monotonic()
            self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
            self._recv_thread.start()
            return True, ""
        except ConnectionRefusedError:
            self.error_message = "Conexão recusada. Verifique se o anfitrião criou a sala."
            return False, self.error_message
        except socket.timeout:
            self.error_message = "Tempo esgotado. Servidor indisponível ou IP incorreto."
            return False, self.error_message
        except OSError as exc:
            self.error_message = f"Erro de rede: {exc}"
            return False, self.error_message

    def _recv_loop(self) -> None:
        while self.connected and self._sock is not None:
            try:
                msg = _recv_msg(self._sock)
                mtype = msg.get("type")
                if mtype == "lobby_state":
                    with self._lock:
                        self.lobby_players = msg.get("players", [])
                        self._sync_own_skin_locked()
                        self.level_idx = int(msg.get("level_idx", 0))
                        self.format_key = str(msg.get("format_key", self.format_key))
                        self.bots_enabled = bool(msg.get("bots_enabled", True))
                        self.total_slots = int(msg.get("total_slots", self.total_slots))
                elif mtype == "start_match":
                    with self._lock:
                        self.lobby_players = msg.get("players", [])
                        self._sync_own_skin_locked()
                        self.level_idx = int(msg.get("level_idx", 0))
                        self.format_key = str(msg.get("format_key", self.format_key))
                        self.bots_enabled = bool(msg.get("bots_enabled", True))
                        self.total_slots = int(msg.get("total_slots", self.total_slots))
                        self.match_started = True
                    self._last_state_ts = time.monotonic()
                elif mtype == "state":
                    self._last_state_ts = time.monotonic()
                    with self._lock:
                        self._latest_state = msg
            except Exception:
                with self._lock:
                    self.connected = False
                    if not self.error_message:
                        self.error_message = "Conexão perdida com o anfitrião."
                break

    def _sync_own_skin_locked(self) -> None:
        """Atualiza self.skin_idx com a minha entrada em lobby_players.

        Roda sob self._lock, a cada lobby_state/start_match: o mapa de
        cores do host é a verdade — cliente nunca aplica cor por conta própria."""
        for p in self.lobby_players:
            if int(p.get("id", -1)) == self.client_id:
                self.skin_idx = normalize_skin_idx(p.get("skin_idx", self.skin_idx))
                return

    def request_skin(self, skin_idx: object) -> None:
        """Pede a troca de cor pro host (lobby). Nada de aplicar local antes:
        a cor só muda quando o host confirmar pelo lobby_state."""
        if not self.connected or self._sock is None:
            return
        try:
            _send_msg(self._sock, {"type": "skin", "skin_idx": normalize_skin_idx(skin_idx)})
        except Exception:
            with self._lock:
                self.connected = False
                self.error_message = "Conexão perdida com o anfitrião."

    def last_state_age(self) -> float:
        """Segundos desde o último state que chegou (0 se ainda não veio nenhum)."""
        if self._last_state_ts <= 0.0:
            return 0.0
        return time.monotonic() - self._last_state_ts

    def send_resync(self) -> None:
        """Pede a grade inteira pro host (no máximo 1 vez a cada 0,5 s)."""
        if not self.connected or self._sock is None:
            return
        now = time.monotonic()
        if now - self._last_resync_ts < 0.5:
            return
        self._last_resync_ts = now
        try:
            _send_msg(self._sock, {"type": "resync"})
        except Exception:
            with self._lock:
                self.connected = False
                self.error_message = "Conexão perdida com o anfitrião."

    def send_input(self, dx: float, dy: float, seq: Optional[int] = None) -> None:
        if not self.connected or self._sock is None:
            return
        msg: Dict[str, Any] = {"type": "input", "dir": [dx, dy]}
        if seq is not None:
            # número da virada: o host enfileira em ordem e descarta
            # repetida/velha, em vez de uma virada atropelar a outra.
            msg["seq"] = int(seq)
        try:
            _send_msg(self._sock, msg)
        except Exception:
            with self._lock:
                self.connected = False
                self.error_message = "Conexão perdida com o anfitrião."

    def send_pause_request(self, paused: bool) -> None:
        """Pede pausa/retomada pro host. Quem manda é ele: o estado que
        vale volta no snapshot (campo "paused")."""
        if not self.connected or self._sock is None:
            return
        try:
            _send_msg(self._sock, {"type": "pause", "paused": bool(paused)})
        except Exception:
            with self._lock:
                self.connected = False
                self.error_message = "Conexão perdida com o anfitrião."

    def pop_latest_state(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            st = self._latest_state
            self._latest_state = None
            return st

    def reset_match_state(self) -> None:
        """Cliente volta a esperar o host (revanche), sem desconectar."""
        with self._lock:
            self.match_started = False

    def disconnect(self) -> None:
        self.connected = False
        if self._sock is not None:
            # shutdown antes do close: só o close não interrompe o recv()
            # travado na thread de recepção e o FIN nem sai — o
            # host nunca ficava sabendo que desconectou.
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
