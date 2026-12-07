"""debuff.py - FUNCAO 3: aplica debuffs em cada alvo novo, antes do ataque.

    achou alvo novo -> aplica as regras de debuff (uma vez por alvo)
                    -> libera o Atacar -> ataca ate o alvo morrer

Cada regra (editavel no Ajustar, igual ao Recharge): imagem, regiao,
semelhanca minima, presente/ausente, tecla, espera (tempo de conjuracao),
"so na tela" e clique opcional antes da tecla.
  - Com imagem: so aplica se a condicao for atendida (ex.: icone do debuff
    AUSENTE no alvo -> aperta a skill).
  - Sem imagem: aplica sempre.

Enquanto o DEBUFF estiver trabalhando, o Atacar espera. Se o DEBUFF nao
conseguir terminar em 'limite_s' segundos, o ataque e liberado mesmo assim.

Por regra, tambem:
  - alvos: lista de mobs (imagens do nome) que recebem esse debuff;
    lista VAZIA = todos os mobs;
  - mensagem_sucesso: imagem da mensagem do chat quando o debuff pega. Com
    ela, confere se pegou (so vale mensagem NOVA, como no Spoil) e tenta de
    novo ate 'tentativas'. Sem ela, so aperta e espera a conjuracao;
  - reaplicar_s: com o MESMO mob ainda vivo, reaplica a cada N s (0 = nao).
"""
import json
import os
import time

import config

from .alvo import ATACANDO
from .base import Funcao
from .spoil import Spoil


class Debuff(Funcao):
    aplica_debuff = True

    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.regras = d.get("regras", [])
        self.entre = float(d.get("espera_entre_s", 0.3))
        self.limite = float(d.get("limite_s", 8))
        self.regiao_msg = d.get("regiao_mensagem")
        self._alvo_atual = None
        self._aplicado = {}          # indice da regra -> quando aplicou neste alvo
        self._vale = {}              # indice da regra -> vale para este mob?
        super().__init__(d, controller, visao, avisar)

    @staticmethod
    def nome_da_regra(r):
        return r.get("nome") or os.path.basename(r.get("imagem") or "") or r["tecla"]

    def _ativas(self):
        return [r for r in self.regras if r.get("ativa", True)]

    def problema(self):
        ativas = self._ativas()
        if not ativas:
            return "nenhuma regra ativa (use Ajustar)"
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        imagens = [r["imagem"] for r in ativas if r.get("imagem")]
        imagens += [a for r in ativas for a in (r.get("alvos") or [])]
        msgs = [r["mensagem_sucesso"] for r in ativas if r.get("mensagem_sucesso")]
        if msgs and not self.regiao_msg:
            return "marque a região do chat (mensagem de sucesso do debuff) no Ajustar"
        return self.imagens_faltando(imagens + msgs + self.alvo.imagens_necessarias())

    def ao_ligar(self):
        # o alvo que ja esta sendo atacado nao recebe debuff
        self.alvo.debuff_feito = self.alvo.alvo_id
        self.status = "aguardando um alvo NOVO (o alvo atual não recebe)"

    def _condicao(self, r, notas):
        """(aplicar?, texto explicando a decisao)."""
        if not r.get("imagem"):
            return True, "sem imagem: sempre"
        nota = notas[r["imagem"]]
        minimo = r.get("confianca") or config.CONFIANCA
        presente = nota >= minimo
        quando = r.get("quando", "ausente")
        texto = "%s %.2f %s (mín %.2f)" % (os.path.basename(r["imagem"]), nota,
                                           "presente" if presente else "ausente", minimo)
        if presente != (quando == "presente"):
            texto += ", a regra pede '%s'" % quando
        return presente == (quando == "presente"), texto

    # ---------------- mob da lista / confirmacao pelo chat ----------------
    def _vale_para_o_mob(self, regras):
        """{indice: True/False} - a regra vale para o mob atual? (lista vazia = todos)"""
        nomes = sorted({a for _, r in regras for a in (r.get("alvos") or [])})
        notas = self.visao.semelhancas(nomes, self.alvo.regiao) if nomes else {}
        minimo = self.alvo.confianca
        return {n: (not r.get("alvos")) or any(notas.get(a, 0) >= minimo for a in r["alvos"])
                for n, r in regras}

    def _mensagens(self, r):
        return [y for _, y, _ in self.visao.ocorrencias(
            r["mensagem_sucesso"], self.regiao_msg, float(r.get("confianca_mensagem", 0.75)))]

    def _aplicar(self, r, id_alvo):
        """Aperta a skill (com confirmacao pelo chat, se configurada).
        Devolve 'ok', 'sem confirmacao', 'falhou', 'alvo' ou 'erro'."""
        tentativas = max(1, int(r.get("tentativas", 2))) if r.get("mensagem_sucesso") else 1
        espera = float(r.get("espera_s", 1.0))
        for _ in range(tentativas):
            antes = self._mensagens(r) if r.get("mensagem_sucesso") else None
            passos = []
            clicar = r.get("clicar")
            if isinstance(clicar, dict) and (clicar.get("x") or clicar.get("y")):
                passos.append({"command": "mouse_click", "x": int(clicar["x"]),
                               "y": int(clicar["y"]),
                               "button": clicar.get("botao", "RIGHT"), "after_ms": 150})
            passos.append({"command": "key_press", "key": r["tecla"]})
            if not self.enviar(passos, tela=r.get("tela")):
                return "erro"
            if antes is None:
                # tempo de conjuracao da skill antes da proxima regra / do ataque
                return "sem confirmacao" if self.dormir(espera) else "erro"
            fim = time.monotonic() + max(espera, 0.3)
            while True:
                self.alvo.atualizar()
                if self.alvo.estado != ATACANDO or self.alvo.alvo_id != id_alvo:
                    return "alvo"
                if Spoil.mensagem_nova(antes, self._mensagens(r)):
                    return "ok"
                if time.monotonic() >= fim:
                    break
                if not self.dormir(0.1):
                    return "erro"
        return "falhou"

    def ciclo(self):
        alvo = self.alvo
        if alvo.atualizar() != ATACANDO:
            return 0.1
        if alvo.aguardando_spoil():         # o SPOIL vem antes do DEBUFF
            self.status = "aguardando o SPOIL terminar"
            return 0.1
        id_alvo = alvo.alvo_id
        if id_alvo != self._alvo_atual:
            self._alvo_atual, self._aplicado, self._vale = id_alvo, {}, {}
        regras = [(n, r) for n, r in enumerate(self.regras)
                  if r.get("ativa", True) and self.tela_ok(r.get("tela"))]
        if alvo.debuff_feito == id_alvo:
            return self._reaplicar(regras, id_alvo)
        if not regras:
            alvo.debuff_feito = id_alvo
            self.status = "alvo novo, mas nenhuma regra ativa nesta tela"
            self._avisar("%s: %s" % (self.nome, self.status))
            return 0.1
        if not self._vale:
            self._vale = self._vale_para_o_mob(regras)
        # uma captura de tela por regiao diferente
        notas, grupos = {}, {}
        for _, r in regras:
            if r.get("imagem"):
                grupos.setdefault(json.dumps(r.get("regiao"), sort_keys=True), []).append(r)
        for grupo in grupos.values():
            notas.update(self.visao.semelhancas([r["imagem"] for r in grupo],
                                                grupo[0].get("regiao")))
        feitos, pulados, falhou = [], [], None
        for n, r in regras:
            if alvo.estado != ATACANDO or alvo.alvo_id != id_alvo:
                break                       # alvo morreu ou foi trocado no meio
            if not self._vale.get(n, True):
                pulados.append("%s: mob fora da lista" % self.nome_da_regra(r))
                continue
            aplicar, texto = self._condicao(r, notas)
            if not aplicar:
                pulados.append("%s: %s" % (self.nome_da_regra(r), texto))
                continue
            if feitos and not self.dormir(self.entre):
                break
            res = self._aplicar(r, id_alvo)
            if res == "erro":
                falhou = "não consegui enviar a tecla %s (pausado, outra tela ou placa ocupada)" % r["tecla"]
                break
            if res == "alvo":
                break
            self._aplicado[n] = time.monotonic()
            feitos.append("%s (%s%s)" % (self.nome_da_regra(r), texto,
                                         {"ok": ", pegou", "falhou": ", NÃO pegou"}.get(res, "")))
        if alvo.alvo_id == id_alvo:
            alvo.debuff_feito = id_alvo     # libera o Atacar
        partes = []
        if feitos:
            partes.append("aplicado " + ", ".join(feitos))
        if pulados:
            partes.append("não aplicado: " + "; ".join(pulados))
        if falhou:
            partes.append(falhou)
        self.status = "último alvo: " + (" | ".join(partes) or "nada a fazer")
        self._avisar("%s: %s" % (self.nome, self.status))
        return 0.1

    def _reaplicar(self, regras, id_alvo):
        """Mesmo mob ainda vivo: reaplica as regras com 'reaplicar_s' vencido."""
        agora = time.monotonic()
        proximas = []
        for n, r in regras:
            cada = float(r.get("reaplicar_s", 0) or 0)
            if cada <= 0 or n not in self._aplicado or not self._vale.get(n, True):
                continue
            falta = self._aplicado[n] + cada - agora
            if falta > 0:
                proximas.append(falta)
                continue
            res = self._aplicar(r, id_alvo)
            if res in ("erro", "alvo"):
                return 0.1
            self._aplicado[n] = time.monotonic()
            self.status = "reapliquei %s (%gs)%s" % (
                self.nome_da_regra(r), cada,
                {"ok": ", pegou", "falhou": ", NÃO pegou"}.get(res, ""))
            self._avisar("%s: %s" % (self.nome, self.status))
            return 0.1
        return max(0.1, min([0.5] + proximas))
