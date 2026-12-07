"""assist.py - FUNCAO: pega o alvo de outro personagem (tecla de assist).

    sem alvo -> aperta a tecla de assist (ex.: F12) a cada X s
    pegou alvo -> Atacar / SPOIL / DEBUFF agem ate o mob morrer
    mob morreu -> espera o Sweep/Auto Loot -> volta a dar assist

  - Alvo da lista de NAO ATACAR: aperta a tecla de cancelar e da assist de novo.
  - Alvo do GRUPO (nick cadastrado no Heal/Recharge): nao ataca, so da assist
    de novo (o lider as vezes seleciona um aliado para curar/buffar).
  - Durante a luta nao aperta o assist (so o Bufar, depois de cada buff),
    com duas excecoes:
      * CONFIRMACAO: 'confirmar_s' (0,8 s) depois de pegar o alvo, aperta o
        assist mais 1 vez - se o lider trocou de alvo rapido, pega o novo;
      * HP PARADO: se o HP do alvo nao cair por 'hp_parado_s' (3 s) depois que
        o ataque foi liberado (SPOIL/DEBUFF prontos), cancela e da assist de novo
        (alvo bugado/inalcancavel). 'limite_s' (0 = desligado) limita o tempo por alvo.
  - SEM ALVO POR MUITO TEMPO ('clicar_apos_s', 3 s): clica (botao direito)
    no nick de um membro do grupo ('clicar_membro', ex.: YourBro) na janela
    do grupo - devolve o foco ao jogo (ex.: voce trocou de tela ou ficou no
    chat) - e da assist de novo. Repete a cada 3 s enquanto nao houver alvo.
    O nick vem do cadastro do Heal/Recharge (imagem + janela do grupo).
  - Nao e pausada pelo Bufar (so pelo Heal). Ligar o Assist desliga o Next
    Target e vice-versa (os dois brigariam pelo alvo).
"""
import time

from .alvo import ATACANDO
from .base import Funcao


class Assist(Funcao):
    nivel_prioridade = 1          # o Bufar (1) nao pausa o Assist; o Heal (2) pausa
    dono_do_alvo = True           # como o Next Target: e quem cancela/troca o alvo

    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.tecla = (d.get("tecla") or "").strip()
        self.intervalo = float(d.get("intervalo_s", 0.5))
        self.hp_parado = float(d.get("hp_parado_s", 3))       # 0 = desligado
        self.limite = float(d.get("limite_s", 0))             # 0 = desligado
        self.confirmar = float(d.get("confirmar_s", 0.8))     # 0 = desligado
        self.clicar_membro = (d.get("clicar_membro") or "").strip()
        self.clicar_apos = float(d.get("clicar_apos_s", 3))   # 0 = desligado
        self.clicar_botao = d.get("clicar_botao", "RIGHT") or "RIGHT"
        self.grupo = {}                                        # vem do Heal/Recharge
        self._sem_alvo_desde = None
        self._proximo_clique = 0.0
        self._proximo = 0.0
        self._cancelado_id = None
        self._zerar_luta()
        super().__init__(d, controller, visao, avisar)
        # o Bufar aperta esta tecla depois de cada buff
        try:
            controller.assist_funcao = self
            if not isinstance(getattr(controller, "assist_funcoes", None), list):
                controller.assist_funcoes = []
            controller.assist_funcoes.append(self)
        except AttributeError:
            pass

    def problema(self):
        if not self.tecla:
            return "preencha a tecla de assist (Ajustar)"
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        return self.imagens_faltando(self.alvo.imagens_necessarias())

    def _zerar_luta(self, id_alvo=None):
        self._luta_id = id_alvo
        self._luta_inicio = time.monotonic()
        self._confirmado = False
        self._hp_ultimo = None
        self._hp_caiu_em = None

    def _nick_do_membro(self):
        nome = self.clicar_membro.lower()
        for m in (self.grupo or {}).get("membros", []):
            if isinstance(m, dict) and m.get("nick") and \
                    (m.get("nome", "").lower() == nome or m["nick"].lower().endswith("/" + nome)):
                return m["nick"]
        return None

    def problema_clique(self):
        """Texto explicando por que o clique no membro nao vai funcionar (ou None)."""
        if not self.clicar_membro or not self.clicar_apos:
            return None
        if not (self.grupo or {}).get("regiao"):
            return "marque a janela do grupo no Heal/Recharge (para clicar no %s)" % self.clicar_membro
        if not self._nick_do_membro():
            return ("cadastre o nick de '%s' no Heal/Recharge (para o clique sem alvo)"
                    % self.clicar_membro)
        return None

    def _clicar_no_membro(self):
        """Clica no nick do membro na janela do grupo. True se clicou."""
        nick = self._nick_do_membro()
        if not nick or not self.grupo.get("regiao"):
            return False
        regiao = self.grupo["regiao"]
        _, achados = self.visao.achar_nicks(regiao, [nick], float(self.grupo.get("confianca", 0.7)))
        pos = achados.get(nick)
        if pos is None:
            self.status = "sem alvo: não achei o nick de %s na janela do grupo" % self.clicar_membro
            agora = time.monotonic()
            if agora - getattr(self, "_aviso_nick", -999.0) > 30:      # no log: 1 vez a cada 30 s
                self._aviso_nick = agora
                self._avisar("%s: %s" % (self.nome, self.status))
            return False
        x = regiao["left"] + pos[0] + pos[2] // 2
        y = regiao["top"] + pos[1] + pos[3] // 2
        return self.enviar([{"command": "mouse_click", "x": int(x), "y": int(y),
                             "button": self.clicar_botao, "after_ms": 150}])

    def ao_ligar(self):
        self.alvo.reiniciar()
        self._sem_alvo_desde = None
        self._proximo_clique = 0.0
        self._zerar_luta()
        motivo = self.problema_clique()
        if motivo:
            self._avisar("%s: aviso - %s" % (self.nome, motivo))
        self._proximo = 0.0
        self.status = "dando assist (%s)" % self.tecla

    def ciclo(self):
        a = self.alvo
        estado = a.atualizar()
        a.contar_tempo()
        if estado == ATACANDO:
            self._proximo = 0.0
            self._sem_alvo_desde = None
            return self._lutando()
        if a.aguardando_loot():                 # Sweep/Auto Loot antes do proximo
            self.status = "aguardando o loot"
            self._proximo = 0.0
            return 0.1
        agora = time.monotonic()
        if a.proibido and a.tecla_cancelar and self._cancelado_id != a.proibido:
            if self.apertar(a.tecla_cancelar):
                self._cancelado_id = a.proibido
                self._proximo = time.monotonic() + 0.3
                self.status = "alvo na lista de não atacar: cancelei"
            return 0.1
        if not a.proibido:
            self._cancelado_id = None
        # muito tempo sem alvo (trocou de tela, ficou no chat...): clica no membro
        if self._sem_alvo_desde is None:
            self._sem_alvo_desde = agora
        if self.clicar_membro and self.clicar_apos and \
                agora - self._sem_alvo_desde >= self.clicar_apos and agora >= self._proximo_clique:
            self._proximo_clique = agora + self.clicar_apos
            if self._clicar_no_membro():
                self.status = "sem alvo há %.0f s: cliquei no %s e dei assist" % (
                    agora - self._sem_alvo_desde, self.clicar_membro)
                self._avisar("%s: %s" % (self.nome, self.status))
                self._proximo = 0.0
        if agora < self._proximo:
            return min(0.2, self._proximo - agora)
        if self.apertar(self.tecla):
            a.alvo_trocado()
            self.status = "sem alvo: assist (%s)%s" % (
                self.tecla, " - o alvo era do grupo" if a.aliado else "")
        self._proximo = time.monotonic() + self.intervalo
        return 0.1

    # ---------------- durante a luta ----------------
    def _largar(self, motivo):
        """Cancela o alvo atual e da assist de novo."""
        a = self.alvo
        if a.tecla_cancelar:
            self.apertar(a.tecla_cancelar)
        a.desistir(motivo)
        a.alvo_trocado()                       # aceita o proximo alvo na hora
        self._zerar_luta()
        self._proximo = 0.0

    def _lutando(self):
        a = self.alvo
        agora = time.monotonic()
        if a.alvo_id != self._luta_id:
            self._zerar_luta(a.alvo_id)
        # confirmacao: o lider pode ter trocado de alvo logo em seguida
        if self.confirmar and not self._confirmado and \
                agora - self._luta_inicio >= self.confirmar:
            self._confirmado = True
            if self.apertar(self.tecla):
                self.status = "confirmei o alvo do líder (assist de novo)"
                return 0.2
        if self.limite and agora - self._luta_inicio > self.limite:
            self._largar("Assist: alvo passou de %g s: dando assist de novo" % self.limite)
            return 0.1
        # HP parado: so conta depois que o ataque foi liberado (SPOIL/DEBUFF prontos)
        if self.hp_parado and not a.aguardando_debuff():
            hp = a.hp_num[0] if a.hp_num is not None else a.hp_pct
            if hp is not None:
                if self._hp_ultimo is None or hp < self._hp_ultimo:
                    self._hp_ultimo, self._hp_caiu_em = hp, agora     # o HP caiu
                elif self._hp_caiu_em is None:
                    self._hp_caiu_em = agora
                if agora - self._hp_caiu_em > self.hp_parado:
                    self._largar("Assist: HP do alvo parado há %g s: dando assist de novo"
                                 % self.hp_parado)
                    return 0.1
        else:
            self._hp_caiu_em = None            # recomeca a contar quando o ataque comecar
        self.status = "atacando o alvo do assist"
        return 0.2
