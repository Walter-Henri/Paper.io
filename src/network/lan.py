"""
lan.py — Comunicação TCP em rede local (LAN) para Paperworlds
--------------------------------------------------------------
Suporta conexões via Wi-Fi ou cabo Ethernet na mesma rede local.
Protocolo simples com framing de 4 bytes (big-endian uint32) + JSON
comprimido com zlib, garantindo entrega ordenada e sem perda de pacotes.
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
    """Índice de cor/skins válido (0..len(SKINS)-1); inválido cai no fallback."""
    try:
        idx = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return normalize_skin_idx(fallback, 0) if fallback != 0 else 0
    return idx % len(SKINS)


def first_free_skin_idx(taken: object) -> int:
    """Primeira cor livre entre as SKINS; 0 se todas ocupadas (não crasha)."""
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
_MAX_MSG_BYTES = 16 * 1024 * 1024  # 16 MB


def sanitize_nickname(name: object, fallback: str = "Jogador") -> str:
    """Nickname canônico, usado em host, cliente e lobby (mesma regra nos 3).
    Antes: cada lado truncava/validava de um jeito — "" / "   " passava no
    servidor, virava tag vazia no cliente e "Você" hardcoded no Player.
    Regras: strip, colapsa espaços, remove controles, máx. 16 caracteres,
    fallback quando vazio. Caracteres especiais/acentos preservados (UTF-8
    no JSON+zlib); truncamento é por caractere, não por byte."""
    raw = "" if name is None else str(name)
    cleaned = "".join(ch if (ch.isprintable() and ord(ch) >= 32 and ord(ch) != 127) else " " for ch in raw)
    cleaned = " ".join(cleaned.split())
    return cleaned[:16] if cleaned else fallback


def get_local_ip() -> str:
    """Retorna o endereço IPv4 local ativo na rede (Wi-Fi ou Ethernet)."""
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
    """Valida se a string é um endereço IPv4 válido."""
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
    """Servidor autoritativo LAN executado pelo anfitrião (Host)."""

    def __init__(self, host_name: str = "Anfitrião", skin_idx: int = 0, port: int = DEFAULT_LAN_PORT,
                 format_key: str = DEFAULT_MATCH_FORMAT, bots_enabled: bool = True) -> None:
        self.port = port
        self.host_name = host_name
        self.host_skin_idx = normalize_skin_idx(skin_idx)
        self.local_ip = get_local_ip()
        self.level_idx = 0
        self.started = False
        self.running = False
        # Formato FFA: total de slots (humanos+bots). Sem times em nenhum modo.
        self.format_key = format_key if format_key in MATCH_FORMATS else DEFAULT_MATCH_FORMAT
        self.bots_enabled = bool(bots_enabled)
        self.total_slots = int(MATCH_FORMATS[self.format_key]["total"])

        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._next_id = 1
        # client_id -> {"sock": socket, "name": str, "skin_idx": int, "dir": [dx, dy]}
        self._clients: Dict[int, Dict[str, Any]] = {}
        # Sem _inbox: o loop de cliente já aplica "input" em _clients[cid]["dir"];
        # o _inbox antigo nunca era lido e crescia sem limite (vazamento).
        self._disconnected_ids: List[int] = []
        self._resync_requested: set = set()  # cids que pediram grade completa
        self._accept_thread: Optional[threading.Thread] = None

    def start(self) -> Tuple[bool, str]:
        """Inicia o servidor TCP na porta configurada (0.0.0.0)."""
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
                    # Cor pedida no join: se já ocupada (host ou outro cliente),
                    # o host atribui a primeira livre — nunca duplica nem rejeita.
                    taken = {self.host_skin_idx} | {c["skin_idx"] for c in self._clients.values()}
                    wanted = normalize_skin_idx(join_msg.get("skin_idx", 0))
                    skin_idx = wanted if wanted not in taken else first_free_skin_idx(taken)
                    self._clients[cid] = {
                        "sock": conn,
                        "name": name,
                        "skin_idx": skin_idx,
                        "dir": [1.0, 0.0],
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
                        with self._lock:
                            if cid in self._clients:
                                self._clients[cid]["dir"] = [float(d[0]), float(d[1])]
                elif mtype == "resync":
                    # Cliente perdeu diffs de grade: marca para reenviar
                    # a grade completa no proximo broadcast do host.
                    with self._lock:
                        self._resync_requested.add(cid)
                elif mtype == "skin":
                    # Troca de cor no lobby: só o host valida. Primeiro a
                    # chegar vence; conflito perde e recebe o lobby atual.
                    accepted = self.request_skin(cid, msg.get("skin_idx", 0))
                    if not accepted:
                        self.broadcast_lobby()
                # Demais tipos não precisam de inbox: "input" já foi aplicado acima.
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
        """Autoridade de cores: troca a cor do jogador cid (0 = host).

        Aceita se a cor estiver livre ou se já for a cor atual do próprio
        solicitante (repedir a própria cor não é conflito). Rejeita se
        ocupada por outro — o solicitante mantém a cor anterior. A cor
        anterior é liberada automaticamente ao trocar. Em caso de aceite,
        propaga o mapa de cores via broadcast_lobby(). Thread-safe: a
        decisão e a escrita acontecem sob o mesmo lock, então dois pedidos
        simultâneos da mesma cor não podem vencer juntos (ordem de chegada).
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
        """Troca a cor do anfitrião (mesma validação de request_skin)."""
        return self.request_skin(0, skin_idx)

    def get_players_info(self) -> List[Dict[str, Any]]:
        """Retorna lista ordenada de jogadores conectados (Host é id=0)."""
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

    def pop_resync_requested(self) -> List[int]:
        """Cids que pediram ressincronizacao de grade desde a ultima leitura."""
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
        # Antes: sendall bloqueante (timeout=None) DENTRO do lock — um cliente
        # lento travava accept/cliente/host inteiro. Agora: copia sob lock,
        # envia sem lock, só remove mortos sob lock.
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
        """Reabre o lobby p/ revanche sem fechar sockets/clientes."""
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
    """Cliente LAN que se conecta ao servidor do anfitrião."""

    def __init__(self) -> None:
        self.client_id: int = -1
        self.connected: bool = False
        self.error_message: str = ""
        self.lobby_players: List[Dict[str, Any]] = []
        self.skin_idx: int = 0  # cor própria (skin), atribuída/confirmada pelo host
        self.level_idx: int = 0
        self.match_started: bool = False
        self.format_key: str = DEFAULT_MATCH_FORMAT
        self.bots_enabled: bool = True
        self.total_slots: int = int(MATCH_FORMATS[DEFAULT_MATCH_FORMAT]["total"])

        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._latest_state: Optional[Dict[str, Any]] = None
        self._recv_thread: Optional[threading.Thread] = None
        self._last_state_ts: float = 0.0   # ultimo state recebido (heartbeat)
        self._last_resync_ts: float = 0.0  # ultimo pedido de resync enviado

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
            # Host pode ter reatribuído a cor pedida (estava ocupada):
            # a cor do welcome é a válida; lobby_state confirma depois.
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
        """Atualiza self.skin_idx a partir da entrada própria em lobby_players.

        Chamado sob self._lock, a cada lobby_state/start_match: o mapa de
        cores do host é a verdade — o cliente nunca aplica cor otimista."""
        for p in self.lobby_players:
            if int(p.get("id", -1)) == self.client_id:
                self.skin_idx = normalize_skin_idx(p.get("skin_idx", self.skin_idx))
                return

    def request_skin(self, skin_idx: object) -> None:
        """Pede troca de cor ao host (lobby). Sem aplicação local otimista:
        a cor só muda quando o host confirmar via lobby_state."""
        if not self.connected or self._sock is None:
            return
        try:
            _send_msg(self._sock, {"type": "skin", "skin_idx": normalize_skin_idx(skin_idx)})
        except Exception:
            with self._lock:
                self.connected = False
                self.error_message = "Conexão perdida com o anfitrião."

    def last_state_age(self) -> float:
        """Segundos desde o ultimo state recebido (0 se nenhum ainda)."""
        if self._last_state_ts <= 0.0:
            return 0.0
        return time.monotonic() - self._last_state_ts

    def send_resync(self) -> None:
        """Pede a grade completa ao host (no maximo 1 vez a cada 0,5 s)."""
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

    def send_input(self, dx: float, dy: float) -> None:
        if not self.connected or self._sock is None:
            return
        try:
            _send_msg(self._sock, {"type": "input", "dir": [dx, dy]})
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
        """Cliente volta a aguardar o host (revanche), sem desconectar."""
        with self._lock:
            self.match_started = False

    def disconnect(self) -> None:
        self.connected = False
        if self._sock is not None:
            # shutdown antes do close: so o close nao interrompe o recv()
            # bloqueado na thread de recepcao e o FIN nao e enviado — o
            # host nunca ficava sabendo da desconexao.
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
