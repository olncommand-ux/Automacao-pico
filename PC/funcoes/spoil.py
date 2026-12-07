"""spoil.py - FUNCAO: SPOIL em cada alvo novo (da lista), antes do DEBUFF e
do ataque; e Sweep depois que o alvo spoilado morre.

    alvo novo da lista -> tecla do Spoil -> espera -> apareceu a mensagem
        de sucesso NOVA no chat?
            sim -> libera DEBUFF/ataque
            nao -> Spoil de novo (ate 'tentativas'); esgotou -> ataca assim mesmo
    alvo morreu ou sumiu no meio -> desiste (o Next Target segue normal)
    alvo spoilado morreu -> tecla de Sweep N vezes -> so entao o Auto Loot

Mensagem NOVA: no chat as mensagens antigas so SOBEM (ou somem). Antes de
apertar, guarda onde a mensagem de sucesso ja aparece; depois so vale se
ela aparecer de novo embaixo (a mais nova). Mensagem velha nao engana.

Tudo editavel no Ajustar: tecla (F3), espera (1 s), tentativas (2), limite,
imagem e regiao da mensagem, semelhanca, lista de alvos (ou todos), Sweep.
"""
import os
import time

import estatisticas

from .alvo import ATACANDO
from .base import Funcao
from vision import listar_imagens, localizar


def spoil_padrao():
    return {"id": "spoil", "nome": "SPOIL", "tipo": "spoil", "tela": "qualquer",
            "tecla": "F3", "espera_s": 1.0, "tentativas": 2, "limite_s": 15,
            "imagem_sucesso": "spoil_sucesso", "regiao_mensagem": None, "confianca": 0.75,
            "todos_os_alvos": False, "alvos": [], "pasta_alvos": "spoil",
            "tecla_sweep": "", "vezes_sweep": 1, "intervalo_sweep_s": 0.3,
            "limite_sweep_s": 5}


class Spoil(Funcao):
    aplica_spoil = True

    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.d = d
        self.tecla = (d.get("tecla") or "").strip()
        self.espera = float(d.get("espera_s", 1.0))
        self.tentativas = max(1, int(d.get("tentativas", 2)))
        self.limite = float(d.get("limite_s", 15))
        self.imagem = (d.get("imagem_sucesso") or "").strip()
        self.regiao_msg = d.get("regiao_mensagem")
        self.confianca = float(d.get("confianca", 0.75))
        self.todos = bool(d.get("todos_os_alvos", False))
        self.tecla_sweep = (d.get("tecla_sweep") or "").strip()
        self.vezes_sweep = max(1, int(d.get("vezes_sweep", 1)))
        self.intervalo_sweep = float(d.get("intervalo_sweep_s", 0.3))
        self.limite_sweep = float(d.get("limite_sweep_s", 5))
        self.alvos_spoil = []
        super().__init__(d, controller, visao, avisar)

    # ---------------- configuracao ----------------
    def carregar_lista(self):
        nomes = list(self.d.get("alvos") or [])
        for nome in listar_imagens(self.d.get("pasta_alvos", "spoil")):
            if localizar(nome) not in [localizar(n) for n in nomes]:
                nomes.append(nome)
        self.alvos_spoil = nomes
        return nomes

    def problema(self):
        if not self.tecla:
            return "preencha a tecla do Spoil (Ajustar)"
        if not self.imagem:
            return "preencha a imagem da mensagem de sucesso (Ajustar)"
        if not self.regiao_msg:
            return "marque a região do chat onde aparece a mensagem de sucesso (Ajustar)"
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        lista = [] if self.todos else self.carregar_lista()
        if not self.todos and not lista:
            return "nenhum alvo na lista do Spoil (cadastre no Ajustar ou marque 'todos os alvos')"
        return self.imagens_faltando([self.imagem] + lista + self.alvo.imagens_necessarias())

    def ao_ligar(self):
        a = self.alvo
        a.spoil_feito = a.alvo_id          # o alvo atual nao recebe spoil
        a.sweep_feito = a.morte_id         # mortes antigas nao recebem sweep
        if not self.todos:
            self.carregar_lista()
        self.status = "aguardando um alvo NOVO"

    # ---------------- mensagem de sucesso ----------------
    def _mensagens(self):
        return [y for _, y, _ in self.visao.ocorrencias(self.imagem, self.regiao_msg,
                                                       self.confianca)]

    @staticmethod
    def mensagem_nova(antes, depois):
        """True se 'depois' tem uma mensagem de sucesso que nao estava em
        'antes'. As antigas so sobem: uma nova aparece embaixo (na linha mais
        baixa, ou abaixo de todas as que ja existiam)."""
        if not depois:
            return False
        if not antes:
            return True
        iguais = len(antes) == len(depois) and all(abs(a - b) <= 2 for a, b in zip(antes, depois))
        if iguais:
            return False
        return max(depois) >= max(antes) - 2

    def _esperar_sucesso(self, antes, id_alvo):
        """Confere a cada 0,1 s ate 'espera_s'. Devolve 'ok', 'falhou' ou 'alvo'
        (o alvo morreu/sumiu/trocou)."""
        fim = time.monotonic() + self.espera
        while True:
            self.alvo.atualizar()             # percebe se o alvo morreu/sumiu
            if self.alvo.estado != ATACANDO or self.alvo.alvo_id != id_alvo:
                return "alvo"
            if self.mensagem_nova(antes, self._mensagens()):
                return "ok"
            if time.monotonic() >= fim:
                return "falhou"
            if not self.dormir(0.1):
                return "falhou"

    # ---------------- ciclo ----------------
    def _sweep(self):
        a = self.alvo
        morte = a.morte_id
        pausa = int(self.intervalo_sweep * 1000)
        passos = [{"command": "key_press", "key": self.tecla_sweep,
                   "after_ms": pausa if n < self.vezes_sweep - 1 else 0}
                  for n in range(self.vezes_sweep)]
        if not self.enviar(passos):
            return
        estatisticas.somar("sweep")
        if a.morte_id == morte:
            a.sweep_feito = morte              # libera o Auto Loot / Next Target
        self.status = "Sweep: %s x%d" % (self.tecla_sweep, self.vezes_sweep)
        self._avisar("%s: %s" % (self.nome, self.status))

    def ciclo(self):
        a = self.alvo
        estado = a.atualizar()
        if a.aguardando_sweep():
            self._sweep()
            return 0.1
        if estado != ATACANDO or a.spoil_feito == a.alvo_id:
            return 0.1
        id_alvo = a.alvo_id
        if not self.todos:
            notas = self.visao.semelhancas(self.alvos_spoil, a.regiao)
            nome, nota = max(notas.items(), key=lambda kv: kv[1]) if notas else ("", 0.0)
            if nota < a.confianca:
                a.spoil_terminado(id_alvo, False)
                self.status = "alvo novo fora da lista do Spoil (melhor: %s %.2f)" % (nome, nota)
                return 0.1
            quem = nome
        else:
            quem = "alvo"
        for n in range(1, self.tentativas + 1):
            antes = self._mensagens()
            if not self.enviar([{"command": "key_press", "key": self.tecla}]):
                return 0.1                    # pausado/placa ocupada: tenta no proximo ciclo
            estatisticas.somar("spoil_tentativas")
            resultado = self._esperar_sucesso(antes, id_alvo)
            if resultado == "alvo":
                self.status = "alvo morreu/sumiu antes do Spoil: seguindo"
                self._avisar("%s: %s" % (self.nome, self.status))
                return 0.1
            if resultado == "ok":
                estatisticas.somar("spoil_ok")
                a.spoil_terminado(id_alvo, True)
                self.status = "Spoil OK em %s (tentativa %d)" % (os.path.basename(quem), n)
                self._avisar("%s: %s" % (self.nome, self.status))
                return 0.1
            self.status = "Spoil falhou em %s (tentativa %d de %d)" % (os.path.basename(quem), n, self.tentativas)
        a.spoil_terminado(id_alvo, False)
        self._avisar("%s: Spoil não confirmou em %d tentativas: atacando assim mesmo"
                     % (self.nome, self.tentativas))
        return 0.1
