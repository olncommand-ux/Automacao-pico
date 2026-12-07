"""bufar.py - FUNCAO 4: para cada imagem de buff AUSENTE, aperta a tecla
correspondente.

Usa a lista de regras (regras.py): cada buff tem a sua imagem, regiao,
semelhanca minima e tecla. Tudo editavel no Ajustar. So no Bufar:
  - comparacao entre buffs: um buff so conta como presente se, no ponto em que
    foi achado, ele se parece mais consigo mesmo do que com outro buff;
  - leituras seguidas: so age depois de N leituras seguidas com o buff ausente;
  - modo diagnostico (LOGS\\diagnostico), desligado por padrao;
  - prioridade: enquanto bufa, a rotina normal espera (e mais 'pausar_outras_s').

BLOCOS (SONG e Buffs OL - bloco.py, vem antes dos buffs comuns):
  confere o bloco inteiro; se faltar algum, lanca TODOS em ordem e depois
  confere 1 por 1, relancando so o que faltou (ate 3 tentativas, 2 s entre
  elas: stun/debuff). No fim aperta a tecla do Assist (se o Assist estiver ON).

BUFFS comuns: um por vez. Solta 1 buff, aperta o assist e deixa a rotina
seguir por 'espera_entre_s' (2 s) antes do proximo.
"""
import time

from .regras import FuncaoRegras
from .bloco import Bloco, bloco_ol_padrao, songs_padrao      # noqa: F401 (songs_padrao: compat)


class Bufar(FuncaoRegras):
    # enquanto bufa, Next Target/Atacar/DEBUFF/Auto Loot/F7 esperam;
    # o Heal/Recharge (nivel 2) passa na frente do Bufar
    nivel_prioridade = 1

    def __init__(self, d, *args):
        self._d_blocos = d
        self.blocos = []                  # SONG e Buffs OL (bloco.py), nesta ordem
        # um buff por vez: entre um e outro a rotina (e o assist) seguem por
        # 'espera_entre_s'; depois de cada buff aperta a tecla do Assist
        self.um_por_vez = bool(d.get("um_buff_por_vez", True))
        self.assist_depois = bool(d.get("assist_depois_do_buff", True))
        self._proximo_buff = 0.0
        super().__init__(d, *args)
        self.blocos = [Bloco(d.get("songs"), songs_padrao(), self),
                       Bloco(d.get("bloco_ol"), bloco_ol_padrao(), self)]
        self.songs = self.blocos[0].cfg   # compat (editor/testes)

    @property
    def _bloco_em(self):                  # compat: hora do ultimo SONG lancado
        return self.blocos[0].lancado_em if self.blocos else None

    @_bloco_em.setter
    def _bloco_em(self, valor):
        if self.blocos:
            self.blocos[0].lancado_em = valor

    # ---------------- configuracao ----------------
    def _songs_ativos(self):
        return self.blocos[0].ativos() if self.blocos else []

    def problema(self):
        imagens = [i for b in self.blocos for i in b.imagens()]
        if imagens and not self._ativas():
            return self.imagens_faltando(imagens)
        motivo = super().problema()
        if motivo or not imagens:
            return motivo
        return self.imagens_faltando(imagens)

    def ao_ligar(self):
        super().ao_ligar()
        for b in self.blocos:
            b.reiniciar()

    def imagens_do_painel(self):
        return [i for b in self.blocos for i in b.imagens()] + super().imagens_do_painel()

    def fase_do_bloco(self, agora=None):
        return self.blocos[0].fase(agora)

    def _ciclo_blocos(self):
        """Roda os blocos (SONG, depois Buffs OL). 'lancou', 'pendente' ou None."""
        resultado = None
        for b in self.blocos:
            if not b.ativos():
                continue
            self.pedir_prioridade()             # enquanto le/lanca, a rotina espera
            try:
                r = b.ciclo()
                if r == "lancou":
                    self._dar_assist()
                    resultado = "lancou"
                    break
                if r == "pendente":
                    resultado = "pendente"
            finally:
                self.soltar_prioridade(self.pausar_outras if resultado == "lancou" else 0)
        self.status_songs = "  |  ".join(b.status for b in self.blocos if b.status)
        return resultado

    def _dar_assist(self):
        """Depois de bufar, volta ao alvo do lider (so com a funcao Assist ON)."""
        lista = getattr(self.ctrl, "assist_funcoes", None) or \
            [getattr(self.ctrl, "assist_funcao", None)]
        assist = next((f for f in lista if f is not None and getattr(f, "ativa", False)), None)
        if self.assist_depois and assist is not None and assist.tecla:
            self.enviar([{"command": "key_press", "key": assist.tecla}])

    def _disparar(self, disparar):
        """Um buff por vez: solta so o primeiro, da o assist e deixa a rotina
        seguir por 'espera_entre_s' antes do proximo."""
        if not self.um_por_vez or not disparar:
            super()._disparar(disparar)
            if disparar:
                self._dar_assist()
            return
        primeiro = sorted(disparar)[:1]
        super()._disparar(primeiro)
        self._dar_assist()
        self._proximo_buff = time.monotonic() + self.entre

    def ciclo(self):
        self.status_songs = ""
        songs = self._ciclo_blocos()
        if songs == "lancou":
            self.status = self.status_songs
            return 0.1
        agora = time.monotonic()
        if self.um_por_vez and agora < self._proximo_buff and self._ativas():
            # intervalo entre um buff e outro: a rotina e o assist trabalham
            self.status = (self.status_songs + "  |  " if self.status_songs else "") + \
                "próximo buff em %.1f s" % (self._proximo_buff - agora)
            return min(self.checar, self._proximo_buff - agora)
        if songs == "pendente" or not self._ativas():
            # songs primeiro: os buffs comuns esperam a confirmacao dos songs
            self.status = self.status_songs
            return self.checar
        espera = super().ciclo()
        if self.status_songs:
            self.status = self.status_songs + "  |  " + self.status
        return espera
