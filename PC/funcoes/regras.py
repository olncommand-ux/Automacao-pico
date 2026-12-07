"""regras.py - funcao formada por uma LISTA DE REGRAS. Cada regra tem a sua
propria imagem, regiao, semelhanca minima e tecla:

    "quando a imagem X estiver presente/ausente na regiao R (com semelhanca
     minima C), [clica em X,Y,] aperta a tecla T e espera S segundos antes de
     conferir de novo" - opcionalmente so quando a tela 1 ou 2 estiver em foco

Confirmacao opcional por regra (ex.: Bufar): depois de apertar, confere se a
imagem apareceu com nota >= 'confirmar_min' em ate 'confirmar_em_s'. Se
apareceu, a regra so volta a valer depois de 'espera_s' (ex.: 300 s). Se nao
apareceu (a tecla falhou), tenta de novo depois de 'espera_falha_s'.

E a base do Bufar e do Recharge. Tudo e editavel no Ajustar:
regras (ativa, imagem, regiao, semelhanca, presente/ausente, tecla, espera),
"checar a cada" e a pausa entre uma tecla e outra.
"""
import json
import os
import time

import estatisticas

import config

from .base import Funcao


class FuncaoRegras(Funcao):
    def __init__(self, d, *args):
        self.regras = d.get("regras", [])
        self.checar = float(d.get("checar_a_cada_s", 1.0))
        self.entre = float(d.get("espera_entre_s", 0.3))
        self._liberada = {}       # indice da regra -> instante em que volta a valer
        self._leitura = {}        # indice da regra -> texto da ultima leitura
        self._seguidas = {}       # indice da regra -> leituras seguidas com a condicao atendida
        # So o Bufar liga estes tres (os outros usos de regras ficam como antes):
        self.comparar = bool(d.get("comparar_entre_regras", False))
        self.leituras = max(1, int(d.get("leituras_antes_de_agir", 1)))
        self.diagnostico = bool(d.get("diagnostico", False))
        # Bufar: enquanto aperta os buffs, a rotina normal espera; depois do
        # ultimo buff ainda espera 'pausar_outras_s' (tempo de conjuracao)
        self.pausar_outras = float(d.get("pausar_outras_s", 1.5))
        super().__init__(d, *args)

    def imagens_do_painel(self):
        """Imagens mostradas no painel (icone + ponto verde/vermelho)."""
        return [r["imagem"] for _, r in self._ativas() if r.get("imagem")]

    @staticmethod
    def nome_da_regra(r):
        return r.get("nome") or os.path.basename(r["imagem"])

    def _ativas(self):
        return [(n, r) for n, r in enumerate(self.regras) if r.get("ativa", True)]

    def problema(self):
        ativas = self._ativas()
        if not ativas:
            return "nenhuma regra ativa (use Ajustar)"
        return self.imagens_faltando([r["imagem"] for _, r in ativas])

    def ao_ligar(self):
        self._liberada = {}
        self._leitura = {}
        self._seguidas = {}

    # ---------------- modo diagnostico ----------------
    def _diagnosticar(self, chave, r, info, situacao):
        """Com o diagnostico ligado: grava a captura analisada, uma imagem
        marcando onde cada buff foi achado e uma linha no diagnostico.log."""
        if not self.diagnostico:
            return
        try:
            import cv2
            pasta = os.path.join(os.path.dirname(config.LOG_FILE), "diagnostico")
            os.makedirs(pasta, exist_ok=True)
            carimbo = time.strftime("%Y%m%d_%H%M%S") + "_%03d" % (int(time.time() * 1000) % 1000)
            base = "%s_%s" % (carimbo, self.nome_da_regra(r).replace(" ", "_"))
            tela = "%dx%d" % (getattr(self.ctrl, "largura", 0), getattr(self.ctrl, "altura", 0))
            regiao = r.get("regiao")
            if chave is not None and chave in getattr(self, "_fotos", {}):
                foto, usada, res, grupo = self._fotos[chave]
                regiao = usada
                minimos = {g["imagem"]: g.get("confianca") or config.CONFIANCA for _, g in grupo}
                cv2.imencode(".png", foto)[1].tofile(os.path.join(pasta, base + "_captura.png"))
                cv2.imencode(".png", self.visao.desenhar_diagnostico(foto, res, minimos))[1].tofile(
                    os.path.join(pasta, base + "_marcado.png"))
            linha = ("%s | tela %s | regiao %s | buff %s | modelo %s | nota %.2f | minimo %.2f"
                     " | %s%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), tela, regiao,
                                    self.nome_da_regra(r), r["imagem"], info.get("nota", 0),
                                    r.get("confianca") or config.CONFIANCA, situacao,
                                    " | parece mais: %s %.2f" % (info["vencido_por"], info["nota_rival"])
                                    if info.get("vencido_por") else ""))
            with open(os.path.join(pasta, "diagnostico.log"), "a", encoding="utf-8") as f:
                f.write(linha)
            # guarda so os ultimos 200 arquivos de imagem
            imagens = sorted(x for x in os.listdir(pasta) if x.endswith(".png"))
            for velho in imagens[:-200]:
                os.remove(os.path.join(pasta, velho))
        except Exception as e:                       # diagnostico nunca derruba o Bufar
            self._avisar("%s: diagnóstico não gravado (%s)" % (self.nome, e))

    def _confirmar(self, r, minimo):
        """Depois de apertar: espera ate 'confirmar_em_s' a imagem aparecer com
        nota >= minimo. Retorna (confirmado, melhor nota vista)."""
        fim = time.monotonic() + float(r.get("confirmar_em_s", 3.0))
        melhor = 0.0
        while True:
            nota = self.visao.semelhancas([r["imagem"]], r.get("regiao"))[r["imagem"]]
            melhor = max(melhor, nota)
            if nota >= minimo:
                return True, nota
            if time.monotonic() >= fim or not self.dormir(0.25):
                return False, melhor

    def ciclo(self):
        agora = time.monotonic()
        pendentes = [(n, r) for n, r in self._ativas()
                     if agora >= self._liberada.get(n, 0.0)
                     and self.tela_ok(r.get("tela"))]
        # uma captura de tela por regiao diferente
        grupos = {}
        for n, r in pendentes:
            grupos.setdefault(json.dumps(r.get("regiao"), sort_keys=True), []).append((n, r))
        disparar, self._fotos = [], {}
        for chave, grupo in grupos.items():
            foto, usada, res = self.visao.analisar([r["imagem"] for _, r in grupo],
                                                   grupo[0][1].get("regiao"), self.comparar)
            self._fotos[chave] = (foto, usada, res, grupo)
            for n, r in grupo:
                info = res[r["imagem"]]
                minimo = r.get("confianca") or config.CONFIANCA
                presente = info["nota"] >= minimo and not info["vencido_por"]
                self.icones[r["imagem"]] = presente          # painel: ponto verde/vermelho
                texto = "%s %.2f %s" % (self.nome_da_regra(r), info["nota"],
                                        "presente" if presente else "ausente")
                if info["vencido_por"]:
                    texto += " (ali parece mais '%s' %.2f)" % (
                        os.path.basename(info["vencido_por"]), info["nota_rival"])
                if presente == (r.get("quando", "presente") == "presente"):
                    self._seguidas[n] = self._seguidas.get(n, 0) + 1
                    if self.leituras > 1:
                        texto += " [%d/%d]" % (min(self._seguidas[n], self.leituras),
                                               self.leituras)
                    if self._seguidas[n] >= self.leituras:
                        disparar.append((n, r))
                        self._diagnosticar(chave, r, info, "condição atendida: vou apertar")
                else:
                    self._seguidas[n] = 0
                self._leitura[n] = texto
        # ultima leitura de cada regra ativa (mesmo as que estao em espera)
        textos = [self._leitura[n] for n, _ in self._ativas() if n in self._leitura]
        self.status = "  |  ".join(textos[:4]) + ("  ..." if len(textos) > 4 else "")
        if disparar and self.nivel_prioridade > 0:
            self.pedir_prioridade()           # rotina normal espera os buffs
        try:
            self._disparar(disparar)
        finally:
            if disparar and self.nivel_prioridade > 0:
                self.soltar_prioridade(self.pausar_outras)
        # proxima conferencia: no intervalo normal, ou antes, se a espera de
        # alguma regra terminar antes disso
        agora = time.monotonic()
        travadas = [self._liberada[n] - agora for n, _ in self._ativas()
                    if self._liberada.get(n, 0.0) > agora]
        if travadas and min(travadas) < self.checar:
            return max(0.05, min(travadas))
        return self.checar

    def _disparar(self, disparar):
        for ordem, (n, r) in enumerate(sorted(disparar)):
            if ordem > 0 and not self.dormir(self.entre):
                break
            passos, onde = [], ""
            clicar = r.get("clicar")
            if isinstance(clicar, dict) and (clicar.get("x") or clicar.get("y")):
                # foca no ponto (ex.: retrato do membro do grupo) antes da tecla
                passos.append({"command": "mouse_click", "x": int(clicar["x"]),
                               "y": int(clicar["y"]),
                               "button": clicar.get("botao", "RIGHT"), "after_ms": 150})
                onde = " (cliquei em %d, %d)" % (int(clicar["x"]), int(clicar["y"]))
            passos.append({"command": "key_press", "key": r["tecla"]})
            # clique + tecla saem juntos: a tela nao troca no meio
            if not self.enviar(passos, tela=r.get("tela")):
                break
            self._seguidas[n] = 0
            if self.nivel_prioridade > 0:          # so o Bufar conta como "buff"
                estatisticas.somar("buffs")
            nome = self.nome_da_regra(r)
            minimo = float(r.get("confirmar_min") or 0)
            if minimo <= 0:
                self._avisar("%s: '%s' %s, apertei %s%s" % (
                    self.nome, nome, r.get("quando", "presente"), r["tecla"], onde))
                # espera propria da regra antes de conferir esta imagem de novo
                self._liberada[n] = time.monotonic() + float(r.get("espera_s", 1.0))
                continue
            # confirma: a imagem tem que aparecer com nota >= minimo
            confirmado, nota = self._confirmar(r, minimo)
            if confirmado:
                espera = float(r.get("espera_s", 1.0))
                self._avisar("%s: '%s' apertei %s%s, confirmado (%.2f): próximo uso em %g s"
                             % (self.nome, nome, r["tecla"], onde, nota, espera))
            else:
                espera = float(r.get("espera_falha_s", 3.0))
                self._diagnosticar(None, r, {"nota": nota}, "confirmação falhou")
                self._avisar("%s: '%s' apertei %s%s, NÃO confirmado (%.2f < %.2f): "
                             "tento de novo em %g s" % (self.nome, nome, r["tecla"], onde,
                                                       nota, minimo, espera))
            self._leitura[n] = "%s %s" % (nome, "ok, espera %gs" % espera if confirmado
                                          else "falhou, tenta em %gs" % espera)
            self._liberada[n] = time.monotonic() + espera
