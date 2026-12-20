"""
bot.py — cérebro dos bots no TerritórIO: Edição Brasil
=======================================================
O que mora aqui:
    É aqui que fica a IA dos bots, numa máquina de estados finitos (FSM)
    que avalia utilidade e troca entre 6 estados:
        são eles: expand, return, hunt, intercept, evade, collect_pu

    Usa o DifficultyProfile pra dar conta de 3 níveis de dificuldade
    que dá pra configurar sem mexer na velocidade de forma artificial.

    Se o perfil deixar, o bot ainda desvia pra pegar power-up quando vale a pena.
    O desenho passa pelo sprite_manager: sprite de verdade se tiver, senão o fallback procedural.

Jogador humano, power-ups globais e colisão global não são problema daqui.
"""

from __future__ import annotations

import logging
import math
import random
from typing import Any, List, Optional, Tuple

import pygame

from src.config.difficulty import DEFAULT_DIFFICULTY, DifficultyProfile, get_profile
from src.config.game_config import (
    AI_DANGER_RANGE, AI_HUNT_RANGE,
    BOT_SPEED_BASE, CELL_SIZE,
    DIRECTIONS, SCREEN_HEIGHT, SCREEN_WIDTH, TRAIL_WIDTH,
)
from src.entities.player import Entity
from src.systems.sprite_manager import sprite_manager

logger = logging.getLogger(__name__)


class Bot(Entity):
    """
    Adversário controlado pela máquina: FSM + avaliação de utilidade decidindo o que fazer.

    O que entra no construtor:
        x, y                — onde ele nasce no mundo
        skin                — dict da skin (primary, secondary, accent)
        name                — nome que aparece na HUD
        difficulty_profile  — DifficultyProfile (no jogo é sempre o perfil dificil)

    Os estados em que ele pode estar:
        evade       — fugir quando a própria trilha está ameaçada (prioridade máxima)
        return      — voltar pro território quando a trilha já ficou longa
        collect_pu  — desviar pra pegar um power-up perto que compensa
        intercept   — cortar o caminho do inimigo prevendo pra onde ele vai
        hunt        — ir direto cortar a trilha do inimigo
        expand      — sair explorando e pegando território com estratégia (o padrão)

    Atributos públicos que importam:
        state       — em que estado da FSM ele está agora (string)
        difficulty  — número de 0.0 a 2.0 tirado do perfil
        bot_effects — dict com os efeitos de power-up ativos {tipo: ActiveEffect}
    """

    # Ordem de preferência dos power-ups em cada estado (o perfil pode sobrescrever)
    _DEFAULT_PU_PRIORITY = {
        "expand":     ["RETURN", "BOMB", "SPEED", "SIZE_UP", "SHIELD", "MAGNET", "EAGLE"],
        "hunt":       ["SPEED", "SIZE_UP", "BOMB",  "SHIELD", "RETURN", "MAGNET", "EAGLE"],
        "intercept":  ["SPEED", "BOMB",   "SIZE_UP","SHIELD", "RETURN", "MAGNET", "EAGLE"],
        "evade":      ["SHIELD","RETURN", "SPEED",  "MAGNET", "EAGLE",  "BOMB",   "SIZE_UP"],
        "return":     ["SHIELD","RETURN", "SPEED",  "MAGNET", "EAGLE",  "BOMB",   "SIZE_UP"],
        "collect_pu": ["RETURN", "BOMB",  "SPEED",  "SIZE_UP","SHIELD", "MAGNET", "EAGLE"],
    }

    def __init__(
        self,
        x: float,
        y: float,
        skin: dict,
        name: str = "",
        difficulty_profile: DifficultyProfile | str = DEFAULT_DIFFICULTY,
    ) -> None:
        # Perfil pode vir como string ou já pronto; resolve aqui
        if isinstance(difficulty_profile, str):
            self._profile = get_profile(difficulty_profile)
        else:
            self._profile = difficulty_profile

        speed = BOT_SPEED_BASE * self._profile.speed_multiplier
        super().__init__(
            x, y,
            skin["primary"],
            speed,
            name=name or "Bot",
            secondary=skin["secondary"],
            accent=skin["accent"],
        )
        self.kind = "bot"
        self.base_speed = speed

        # Número legado que ainda entra em uns cálculos internos
        self.difficulty = self._profile.speed_multiplier

        self._think_timer    = random.uniform(0, self._profile.think_interval)
        self.state           = "expand"
        self._wander_steps   = 0
        self._last_pos       = (x, y)
        self._stuck_timer    = 0.0
        self._pu_target: Optional[Any] = None
        self.bot_effects: dict = {}     # power-ups fazendo efeito agora
        # Anti-trava do collect_pu: relógio próprio, blacklist temporária
        # de item inalcançável e âncora de progresso (melhor distância +
        # ponto de onde saiu). Sem isso o bot congelava 88 s num item.
        self._ai_clock       = 0.0
        self._pu_blacklist: dict = {}   # item -> instante em que libera
        self._pu_track: Optional[Any] = None
        self._pu_best_dist   = float("inf")
        self._pu_no_progress = 0.0
        self._pu_track_time  = 0.0
        self._pu_anchor      = (x, y)
        self._pu_anchor_left = False

    # ---
    # Acesso ao perfil
    # ---
    @property
    def profile(self) -> DifficultyProfile:
        """O DifficultyProfile deste bot; não muda depois de criado."""
        return self._profile

    # ~~~
    # Onde a IA roda de verdade
    # ~~~
    def update_ai(
        self,
        dt: float,
        world,
        entities: List[Entity],
        powerup_items: Optional[List] = None,
    ) -> None:
        """
        Decide o estado da FSM e já faz o que esse estado manda.

        Essa decisão só é refeita a cada `think_interval` segundos (quem define
        isso é o DifficultyProfile). No meio-tempo, o bot só continua na
        direção que já tinha — evita ficar oscilando e sai bem mais barato.

        Recebe:
            dt            — delta time, em segundos
            world         — o World, pra consultar de quem é cada pedaço do mapa
            entities      — todo mundo vivo na partida (Player + Bots)
            powerup_items — PowerUpItem que estão espalhados pelo mapa
        """
        if not self.alive:
            return
        self._ai_clock += dt

        self._think_timer -= dt
        if self._think_timer > 0:
            return
        self._think_timer = self._profile.think_interval

        # Travou no lugar? Força uma virada pra destravar
        dx = self.x - self._last_pos[0]
        dy = self.y - self._last_pos[1]
        if math.hypot(dx, dy) < 2.0:
            self._stuck_timer += self._profile.think_interval
            if self._stuck_timer > 1.5:
                self._force_unstick(world)
                self._stuck_timer = 0.0
                self._last_pos = (self.x, self.y)
                # A virada do anti-stuck vale neste think: antes a FSM
                # rodava logo em seguida e desfazia o destrave no mesmo
                # frame — o bot seguia empurrando a parede.
                return
        else:
            self._stuck_timer = 0.0
        self._last_pos = (self.x, self.y)

        trail_len = len(self.trail.points)
        own       = world.is_own_territory(self.x, self.y, self.id)

        # 0º Retorno guardado: ameaçado longe de casa, teleporta em vez
        # de tentar fugir andando. Quem resolve (depois das colisões do
        # tick) é a GameSession — morte já decidida não é salva.
        if self._should_use_return(entities, world, trail_len, own):
            self.return_requested = True
            self.state = "return"
            return

        # 1º Evade: sobreviver primeiro — inimigo perto da trilha vs. distância até em casa
        if trail_len > 4 and self._assess_danger(entities, world):
            self.state = "evade"
            self._do_evade(world, entities)
            return

        # 2º Return: trilha longa demais ou loop já pronto pra fechar
        max_trail = int(16 + 32 * self._profile.max_trail_factor)
        if not own and trail_len > max_trail:
            self.state = "return"
            self._do_return(world)
            return

        # 3º Collect: vale desviar pra pegar power-up?
        if powerup_items:
            best_pu = self._best_powerup(powerup_items, entities)
            if best_pu is not None and self._track_powerup(best_pu):
                self._pu_target = best_pu
                self.state = "collect_pu"
                self._steer_to(best_pu.x, best_pu.y)
                return
            # Timeout/blacklist no _track_powerup: cai pros próximos
            # estados neste think em vez de insistir no item.
        self._pu_target = None

        # 4º Intercept: dá pra prever e cortar alguém?
        if random.random() < self._profile.intercept_prob:
            pt = self._find_intercept(world, entities)
            if pt is not None:
                self.state = "intercept"
                self._steer_to(*pt)
                return

        # 5º Hunt: tem trilha inimiga dando sopa por perto?
        if random.random() < self._profile.hunt_prob:
            pt = self._find_hunt_target(entities)
            if pt is not None:
                self.state = "hunt"
                self._steer_to(*pt)
                return

        # 6º Expand: nada acima rolou, então só expande (padrão)
        self.state = "expand"
        self._do_expand(world)

    # ---
    # O que cada estado faz na prática
    # ---
    def _do_expand(self, world) -> None:
        """
        Sai pegando território sem virar pra qualquer lado.

        Segue reto por `patience` avaliações antes de pensar em virar.
        A chance de virar do nada cai conforme sobe o
        fator de trilha máxima (bot mais cauteloso fica mudando menos de direção).
        """
        self._wander_steps += 1
        patience  = int(6 + 12 * self._profile.max_trail_factor)
        turn_prob = max(0.04, 0.28 - 0.10 * self._profile.max_trail_factor)
        if self._wander_steps >= patience or random.random() < turn_prob:
            # Sem reversão 180° também expandindo: voltar por cima da
            # própria trilha degenera o claim e inflava as reversões.
            self._strategic_turn(world, allow_reverse=False)
            self._wander_steps = 0

    def _do_return(self, world) -> None:
        """
        Volta pra casa mirando o INÍCIO da própria trilha.

        Antes mirava qualquer célula própria em linha reta (lookahead):
        em mapa côncavo ou com terra inimiga no caminho, o bot oscilava
        entre direções, preferia célula inimiga e o return durava até
        88 s com trilha de 1.449 pts. O início da trilha é a âncora
        certa: fechar o loop ali é o claim. Histerese: direção que já
        aproxima razoavelmente se mantém (sem flip-flop a cada think) e
        reversão de 180° nunca entra (_steer_to já exclui).
        """
        pts = self.trail.points
        if pts:
            ax, ay = pts[0]
            dx, dy = ax - self.x, ay - self.y
            dist = math.hypot(dx, dy)
            if dist > 24.0:
                if (self.direction[0] * dx + self.direction[1] * dy) / dist > 0.35:
                    return  # já está indo bem na direção da âncora
                self._steer_to(ax, ay)
                return
        best = self._best_direction_toward_own(world, lookahead=28)
        if best:
            self.set_direction(*best)
        else:
            # Nenhuma reta chega em casa (mapa côncavo, né): vira mirando o
            # próprio território, sem reversão e sem preferir célula inimiga.
            self._strategic_turn(world, prefer_own=True, allow_reverse=False)

    def _do_evade(self, world, entities: List[Entity]) -> None:
        """
        Corre pro próprio território tentando não dar de cara com a ameaça mais perto.

        Junta duas ideias: fugir pro lado oposto ao inimigo e ir pra
        casa. Se as duas combinarem, o retorno ao território vem primeiro.
        """
        threat_dir = self._threat_direction(entities)
        # Mesmo alcance do retorno de propósito: casa a 150-336 px tem que
        # aparecer justamente na hora em que a trilha está ameaçada.
        home_dir   = self._best_direction_toward_own(world, lookahead=28)
        if home_dir and threat_dir:
            if home_dir != (-threat_dir[0], -threat_dir[1]):
                self.set_direction(*home_dir)
            else:
                self.set_direction(*threat_dir)
        elif home_dir:
            self.set_direction(*home_dir)
        elif threat_dir:
            self.set_direction(*threat_dir)

    # ---
    # Vale a pena desviar pro power-up?
    # ---
    def _best_powerup(
        self, items: List, entities: List[Entity]
    ) -> Optional[Any]:
        """
        Escolhe o power-up que parece render mais.

        A conta do score é:
            fica: score = (1 - dist/max_dist) + rank_bonus - risco_trilha

        Nela, rank_bonus empurra pra cima os tipos que o perfil de dificuldade prioriza
        e risco_trilha segura o desvio quando a trilha está exposta.

        Recebe:
            items    — os PowerUpItem que estão disponíveis
            entities — serve pra checar o perigo antes de inventar desvio

        Devolve:
            O PowerUpItem de maior score, ou None se nenhum compensar.
        """
        trail_len = len(self.trail.points)
        # Com perigo ou trilha longa demais, nem pensar em desviar
        if trail_len > 55 or self._assess_danger(entities):
            return None

        priority: List[str] = list(self._profile.priority_types) or list(
            self._DEFAULT_PU_PRIORITY.get(self.state, [])
        )
        # Ímã vale mais que Visão pro bot (puxa item, fecha loop mais
        # fácil); a lista do perfil não tinha MAGNET e ele perdia sempre.
        if "MAGNET" not in priority:
            priority.insert(priority.index("EAGLE") if "EAGLE" in priority
                            else len(priority), "MAGNET")
        if "RETURN" not in priority:
            priority.insert(0, "RETURN")  # raro e guardável: vale o desvio
        max_dist   = self._profile.powerup_max_dist
        best_score = 0.20          # abaixo disso o desvio não compensa
        best_item  = None

        for item in items:
            if item.kind == "RETURN" and getattr(self, "stored_return", False):
                continue  # já tem um guardado: não desvia por outro
            # Item que já travou o bot fica de castigo por um tempo.
            until = self._pu_blacklist.get(item)
            if until is not None:
                if self._ai_clock < until:
                    continue
                del self._pu_blacklist[item]
            dist = math.hypot(item.x - self.x, item.y - self.y)
            if dist > max_dist:
                continue

            # Base do score: quanto mais perto, maior
            score = 1.0 - (dist / max_dist)

            # Tipo prioritário ganha um empurrão
            if item.kind in priority:
                rank   = priority.index(item.kind)
                score += (len(priority) - rank) * 0.12

            # Trilha exposta desconta no score
            if trail_len > 15:
                score -= 0.25 * (trail_len / 60)

            if score > best_score:
                best_score = score
                best_item  = item

        return best_item

    def _should_use_return(self, entities, world, trail_len, own) -> bool:
        if not getattr(self, "stored_return", False) or own or trail_len <= 4:
            return False
        if self._assess_danger(entities, world):
            return True
        # Rastro bem longo com inimigo por perto: fecha a conquista
        # teleportando antes que alguém corte.
        if trail_len > 60:
            for e in entities:
                if e is not self and e.alive and \
                        math.hypot(e.x - self.x, e.y - self.y) < 350.0:
                    return True
        return False

    def _track_powerup(self, item) -> bool:
        """
        Acompanha a perseguição ao item; False = desistir (blacklist).

        Âncora anti-oscilação: guarda a melhor distância já alcançada e o
        ponto onde ela foi marcada. Sem melhorar a distância por 3 s, ou
        voltando pra perto da âncora depois de ter saído dela (oscilou),
        ou perseguindo por 7 s no total, o item entra na blacklist por
        20 s. Antes não havia timeout nenhum: item inalcançável (do outro
        lado do contorno) congelava o bot no collect_pu por 88 s.
        """
        dist = math.hypot(item.x - self.x, item.y - self.y)
        if self._pu_track is not item:
            self._pu_track = item
            self._pu_best_dist = dist
            self._pu_no_progress = 0.0
            self._pu_track_time = 0.0
            self._pu_anchor = (self.x, self.y)
            self._pu_anchor_left = False
            return True
        step = self._profile.think_interval
        self._pu_track_time += step
        if dist < self._pu_best_dist - 4.0:
            self._pu_best_dist = dist
            self._pu_no_progress = 0.0
            self._pu_anchor = (self.x, self.y)
            self._pu_anchor_left = False
        else:
            self._pu_no_progress += step
        anchor_dist = math.hypot(self.x - self._pu_anchor[0],
                                 self.y - self._pu_anchor[1])
        if anchor_dist > 70.0:
            self._pu_anchor_left = True
        oscillated = self._pu_anchor_left and anchor_dist < 20.0
        if oscillated or self._pu_no_progress > 3.0 or self._pu_track_time > 7.0:
            self._pu_blacklist[item] = self._ai_clock + 20.0
            self._pu_track = None
            return False
        return True

    # ---
    # Procurando quem atacar
    # ---
    def _find_hunt_target(
        self, entities: List[Entity]
    ) -> Optional[Tuple[float, float]]:
        """
        Acha o pedaço de trilha inimiga mais perto e mais vulnerável pra cortar.
        """
        hunt_range = AI_HUNT_RANGE * self._profile.hunt_range_factor * 1.25
        best_dist2 = hunt_range * hunt_range
        best_pt: Optional[Tuple[float, float]] = None

        for e in entities:
            if e is self or not e.alive or not e.drawing:
                continue
            pts = e.trail.points
            if len(pts) < 6:
                continue
            # Líder coroado é alvo preferencial: a recompensa paga o
            # desvio (distância efetiva menor na comparação).
            leader_factor = 0.45 if getattr(e, "is_leader", False) else 1.0
            for pt in pts[::2]:
                dx = pt[0] - self.x
                dy = pt[1] - self.y
                d2 = (dx * dx + dy * dy) * leader_factor
                if d2 < best_dist2:
                    best_dist2 = d2
                    best_pt    = pt

        return best_pt

    def _find_intercept(
        self, world, entities: List[Entity]
    ) -> Optional[Tuple[float, float]]:
        """
        Tenta adivinhar onde o inimigo vai estar e mira um pouco à frente dele.

        Como a interceptação funciona:
            1. Pra cada inimigo com a trilha exposta, estima a posição
               dele daqui a `lookahead_steps` passos de reavaliação.
            2. Dá nota pelo tamanho da trilha (trilha maior = mais área
               pra conquistar) e desconta conforme a distância até esse ponto.

        Devolve:
            As coordenadas do melhor ponto de interceptação, ou None.
        """
        hunt_range = AI_HUNT_RANGE * self._profile.hunt_range_factor * 1.4
        best_score = 0.0
        best_pt: Optional[Tuple[float, float]] = None
        look       = self._profile.lookahead_steps

        for e in entities:
            if e is self or not e.alive or not e.drawing:
                continue
            if len(e.trail.points) < 10:
                continue
            # Se a posição prevista cair fora do mapa (inimigo indo pra borda),
            # mira onde ele está agora, senão o bot vai direto pra parede.
            step_dist = e.speed * self._profile.think_interval * look
            pred_x    = e.x + e.direction[0] * step_dist
            pred_y    = e.y + e.direction[1] * step_dist
            if world is not None and not world.is_playable_point(pred_x, pred_y):
                pred_x, pred_y = e.x, e.y
            dist      = math.hypot(pred_x - self.x, pred_y - self.y)
            if dist > hunt_range:
                continue
            score = len(e.trail.points) / 60.0 - dist / hunt_range
            if getattr(e, "is_leader", False):
                score += 0.5  # recompensa pelo líder puxa a interceptação
            if score > best_score:
                best_score = score
                best_pt    = (pred_x, pred_y)

        return best_pt if best_score > 0.0 else None

    # ---
    # Tem perigo de verdade?
    # ---
    def _assess_danger(self, entities: List[Entity], world=None) -> bool:
        """
        Vê se algum inimigo está ameaçando a trilha ou chegando nela
        antes de o bot conseguir voltar pro próprio território.
        """
        pts = self.trail.points
        if len(pts) < 4:
            return False
        danger_r = AI_DANGER_RANGE * self._profile.danger_range_factor
        danger_r2 = danger_r * danger_r

        # Chute da distância até pisar no próprio território
        own_dist = 9999.0
        if world is not None:
            step_size = CELL_SIZE * 2
            for d in DIRECTIONS:
                px, py = self.x, self.y
                for step in range(1, 22):
                    px += d[0] * step_size
                    py += d[1] * step_size
                    if not world.is_playable_point(px, py):
                        break
                    if world.is_own_territory(px, py, self.id):
                        d_own = step * step_size
                        if d_own < own_dist:
                            own_dist = d_own
                        break

        for e in entities:
            if e is self or not e.alive:
                continue
            # Alcance muda com a situação: inimigo mais perto da trilha do que a gente de casa = foge!
            thresh2 = max(danger_r2, (own_dist * 1.15) ** 2) if own_dist < 400.0 else danger_r2
            for pt in pts[::3]:
                dx = e.x - pt[0]
                dy = e.y - pt[1]
                if dx * dx + dy * dy < thresh2:
                    return True
        return False

    def _threat_direction(
        self, entities: List[Entity]
    ) -> Optional[Tuple[int, int]]:
        """
        Descobre pra que lado fugir do inimigo que está mais perto.

        Devolve:
            A tupla de direção (dx, dy), ou None se não tiver inimigo nenhum.
        """
        nearest_dist = 9_999.0
        nearest: Optional[Entity] = None
        for e in entities:
            if e is self or not e.alive:
                continue
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d < nearest_dist:
                nearest_dist = d
                nearest      = e
        if nearest is None:
            return None
        dx, dy = self.x - nearest.x, self.y - nearest.y
        return (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) \
            else (0, 1 if dy > 0 else -1)

    # ---
    # Pra que lado virar
    # ---
    def _steer_to(self, tx: float, ty: float) -> None:
        """
        Escolhe a melhor direção de 90° pra chegar no ponto (tx, ty).

        Compara as direções pelo produto interno (dot product)
        candidatas, tirando fora a reversão de 180°.

        Recebe:
            tx, ty — onde o alvo está no mundo
        """
        dx, dy   = tx - self.x, ty - self.y
        length   = math.hypot(dx, dy) or 1.0
        nx, ny   = dx / length, dy / length
        # Nada de reversão de 180°: voltar por cima da própria trilha
        # faz o polígono de claim nascer degenerado quando o loop fecha. O bot
        # chega no alvo com dois giros de 90° nas próximas avaliações.
        rev = (-self.direction[0], -self.direction[1])
        candidates = [d for d in DIRECTIONS if d != rev]
        best_dir = max(candidates, key=lambda d: d[0] * nx + d[1] * ny)
        self.set_direction(*best_dir)

    def _strategic_turn(self, world, prefer_own: bool = False,
                        allow_reverse: bool = True) -> None:
        """
        Dá uma nota pra cada direção candidata juntando vários critérios.

        O que entra na nota (do que pesa mais pro que pesa menos):
            1. Célula sem dono logo à frente (+0.5 / step, valendo menos conforme afasta)
            2. Célula inimiga (+0.3 / step, captura oportunista se der)
            3. Célula própria (-0.1 / step, pra não ficar entrando no próprio território)
            4. Borda chegando perto (-0.6, é risco e tem que punir)
            5. Um ruído aleatório leve (senão o comportamento fica determinístico demais)
        Com prefer_own=True (hora de voltar pra base) inverte tudo: célula
        própria passa a valer +0.5 / step e célula sem dono -0.1 / step, pro bot
        voltar pra casa em vez de seguir expandindo com a trilha exposta.

        Recebe:
            world — o World, pra perguntar de quem é cada célula (ownership)
            prefer_own — True quando ele precisa voltar pro próprio território
        """
        candidates = list(DIRECTIONS)
        if not allow_reverse:
            rev = (-self.direction[0], -self.direction[1])
            candidates = [d for d in candidates if d != rev]
        scored = []
        for d in candidates:
            score = random.uniform(0.0, 0.08)
            px, py = self.x, self.y
            blocked = False
            for step in range(1, 7):
                # Amostragem uniforme: 6 px de cada vez (6, 12, 18, 24, 30, 36).
                # Antes o passo multiplicava pelo índice (6, 18, 36, 60,
                # 90, 126 px) e uma parede a 24 px caía bem entre duas amostras.
                px += d[0] * CELL_SIZE
                py += d[1] * CELL_SIZE
                if not world.is_playable_point(px, py):
                    score -= 0.70 / step
                    blocked = True
                    break
                owner = world.get_owner(px, py)
                if owner == 0:
                    score += (-0.10 if prefer_own else 0.50) / step
                elif owner != self.id:
                    # Voltando pra casa, célula inimiga é caminho ruim,
                    # não captura oportunista.
                    score += (-0.30 if prefer_own else 0.30) / step
                else:
                    score += (0.50 if prefer_own else -0.10) / step
            if blocked and score < 0.0:
                score -= 0.25
            scored.append((score, d))
        scored.sort(key=lambda t: t[0], reverse=True)
        self.set_direction(*scored[0][1])

    def _best_direction_toward_own(
        self, world, lookahead: int = 20
    ) -> Optional[Tuple[int, int]]:
        """
        Acha qual direção chega mais rápido no próprio território.

        Pra cada direção candidata, vai andando em linha reta por até
        `lookahead` passos de CELL_SIZE * 2 cada um.

        Recebe:
            world     — o World da partida
            lookahead — até quantos passos essa busca pode ir

        Devolve:
            A tupla (dx, dy) da melhor direção, ou None se não achar nenhuma.
        """
        # Reversão de 180° fora: voltar por cima da própria trilha
        # degenera o polígono do claim e era fonte de oscilação no return.
        rev = (-self.direction[0], -self.direction[1])
        candidates = [d for d in DIRECTIONS if d != rev]
        best_dir, best_steps = None, lookahead + 1
        step_size = CELL_SIZE * 2

        for d in candidates:
            px, py = self.x, self.y
            for step in range(1, lookahead + 1):
                px += d[0] * step_size
                py += d[1] * step_size
                if not world.is_playable_point(px, py):
                    break
                if world.is_own_territory(px, py, self.id) and step < best_steps:
                    best_steps = step
                    best_dir   = d
                    break

        return best_dir

    def _force_unstick(self, world) -> None:
        """
        Anti-stuck na prática: se o bot ficar parado por mais de
        1.5 s, força ele pra uma direção perpendicular.

        Primeiro tenta as perpendiculares à direção atual;
        se não der, sorteia uma direção que não seja a reversa.
        """
        perp = [
            (-self.direction[1],  self.direction[0]),
            ( self.direction[1], -self.direction[0]),
        ]
        random.shuffle(perp)
        # Num canto, 30 px pra frente pode já ser parede mesmo com espaço
        # livre a 12 px: por isso testa curto antes de testar longo.
        for dist in (12, 30):
            for d in perp:
                px = self.x + d[0] * dist
                py = self.y + d[1] * dist
                if world.is_playable_point(px, py):
                    self.set_direction(*d)
                    return
        # Se nada funcionou, vai numa das perpendiculares mesmo: nunca a atual
        # (seria seguir empurrando a parede) e nunca a reversão.
        self.set_direction(*random.choice(perp))
        logger.debug("Bot '%s' anti-stuck ativado.", self.name)

    # ---
    # Desenhando o bot na tela
    # ---
    def draw(self, surface: pygame.Surface,
             camera_offset: Tuple[float, float]) -> None:
        """
        Desenha o bot na superfície já descontando o offset da câmera.

        Usa o sprite que estiver no sprites.json, ou o fallback procedural.
        Ainda mostra o estado com um pontinho colorido em cima do bot.
        """
        ox, oy = camera_offset

        # Cor da trilha muda um pouco com o estado (só enquanto ele está vivo)
        if self.alive and len(self.trail.points) >= 2:
            t = self.trail
            pad = TRAIL_WIDTH + 32  # conta também o pedaço até a cabeça
            if (t.max_x >= ox - pad and t.min_x <= ox + SCREEN_WIDTH + pad
                    and t.max_y >= oy - pad and t.min_y <= oy + SCREEN_HEIGHT + pad):
                # Rastro desenhado até o meio da cabeça (igual no Entity.draw).
                pts = [(int(p[0] - ox), int(p[1] - oy)) for p in t.points]
                pts.append((int(self.x - ox), int(self.y - oy)))
                pygame.draw.lines(surface, self.secondary, False, pts, TRAIL_WIDTH + 4)
                trail_col = self._trail_color_by_state()
                pygame.draw.lines(surface, trail_col, False, pts, TRAIL_WIDTH)
                core = tuple(min(255, c + 50) for c in trail_col)
                pygame.draw.lines(surface, core, False, pts, max(1, TRAIL_WIDTH - 2))

        if not self.alive:
            return

        sx = int(self.x - ox)
        sy = int(self.y - oy)
        r  = max(1, int(round(self._vis_radius)))
        if sx < -r - 40 or sx > SCREEN_WIDTH + r + 40 or sy < -r - 40 or sy > SCREEN_HEIGHT + r + 40:
            return

        if self.size_multiplier > 1.0:
            pygame.draw.circle(surface, (255, 175, 40), (sx, sy), r + 6, 2)
        if self.magnet_active:
            pygame.draw.circle(surface, (255, 110, 220), (sx, sy), r + 9, 1)

        if sprite_manager.is_real("bot.default"):
            diam   = r * 2 + 6
            ang    = self._dir_angle(self.direction)
            scaled = sprite_manager.get_tinted_rotated("bot.default", self.color, diam, diam, ang)
            surface.blit(scaled, (sx - diam // 2, sy - diam // 2))
        else:
            gr = r + 6
            surface.blit(self._get_glow_surf(r, 50), (sx - gr - 1, sy - gr - 1),
                         special_flags=pygame.BLEND_ALPHA_SDL2)
            pygame.draw.circle(surface, self.secondary, (sx, sy), r + 3)
            pygame.draw.circle(surface, self.color,     (sx, sy), r)
            pygame.draw.circle(surface, self.accent,    (sx, sy), r,     2)
            pygame.draw.circle(surface, self.accent,    (sx - 2, sy - 2), max(2, r // 3))
            dx, dy = self.direction
            offset = max(4, int(r * 0.55))
            pygame.draw.circle(surface, (255, 255, 255),
                               (sx + int(dx * offset), sy + int(dy * offset)), 3)

        if self.shield_active:
            ring = self._get_shield_ring(r)
            rw, rh = ring.get_size()
            surface.blit(ring, (sx - rw // 2, sy - rh // 2))

        # Pontinho que mostra o estado atual
        state_colors = {
            "hunt":       (255,  60,  60),
            "intercept":  (255, 120,   0),
            "evade":      (255, 220,   0),
            "collect_pu": (100, 255, 200),
            "return":     (100, 200, 255),
            "expand":     (180, 180, 180),
        }
        sc = state_colors.get(self.state, (200, 200, 200))
        pygame.draw.circle(surface, sc, (sx, sy - r - 5), 3)
        self.draw_name_tag(surface, sx, sy, r, extra_lift=6)

    def _trail_color_by_state(self) -> Tuple[int, int, int]:
        """Cor da trilha com um leve ajuste conforme o estado atual."""
        c = self.color
        if self.state == "hunt":
            return (min(255, c[0] + 40), max(0, c[1] - 20), max(0, c[2] - 20))
        if self.state == "intercept":
            return (min(255, c[0] + 30), min(255, c[1] + 10), max(0, c[2] - 10))
        if self.state == "evade":
            return (min(255, c[0] + 20), min(255, c[1] + 20), max(0, c[2] - 20))
        return c
