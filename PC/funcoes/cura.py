"""cura.py - FUNCAO 5: Heal/Recharge do grupo e do proprio personagem.

Le o HP (barra vermelha) e o MP (barra azul) pela COR:
  - "Eu": barras do seu proprio status (regioes marcadas e ajustadas com a
    barra cheia);
  - grupo: ate 8 membros, cada um achado pelo NICK (imagem recortada) dentro
    da janela do grupo - a ordem dos membros pode mudar. As barras ficam
    sempre na mesma posicao em relacao ao nick ("desenho", medido uma vez no
    botao "Calibrar barras do grupo").

Regras (todas editaveis no Ajustar; quantas quiser):
  heal          HP abaixo de X%  -> clica no membro -> tecla -> espera
  recharge      MP abaixo de X%  -> clica no membro -> tecla -> espera
  grupo         N ou mais membros com HP abaixo de X% -> tecla (sem clicar)
  ressurreicao  membro com HP 0% -> clica nele -> tecla -> espera
Cada regra: ativa, para quem (todos / eu / grupo / um membro), tecla,
espera (tempo de conjuracao) e recarga (so volta a usar depois de N s).

Ordem: heal em grupo -> heal (menor HP primeiro; empate = Eu primeiro) ->
ressurreicao -> recharge (menor MP primeiro).
Depois de clicar em alguem, aperta a tecla de ASSIST para voltar ao alvo.
Enquanto age, as outras funcoes (Next Target, Atacar, DEBUFF, Auto Loot, F7,
e tambem o Bufar) ficam em espera e depois continuam sozinhas.
"""
import time

import estatisticas

from .base import Funcao

TIPOS = ("heal", "recharge", "grupo", "ressurreicao")
NOME_TIPO = {"heal": "Heal", "recharge": "Recharge", "grupo": "Heal em grupo",
             "ressurreicao": "Ressurreição"}


def regra_padrao(tipo="heal"):
    return {"ativa": True, "tipo": tipo, "quem": "grupo" if tipo == "ressurreicao" else "todos",
            "abaixo_pct": 70, "minimo_membros": 2, "tecla": "", "espera_s": 1.5,
            "recarga_s": 0}


def cura_padrao():
    return {"id": "recharge", "nome": "5. Heal/Recharge", "tipo": "cura", "tela": "qualquer",
            "checar_a_cada_s": 0.3, "tecla_assist": "", "espera_assist_s": 0.3,
            "botao_clique": "LEFT",
            "eu": {"ativo": True, "nome": "Eu", "regiao_hp": None, "regiao_mp": None},
            "grupo": {"regiao": None, "confianca": 0.7, "desenho": None, "membros": []},
            "regras": []}


def eu_configurado(eu):
    eu = eu or {}
    return bool(eu.get("ativo", True)) and bool(eu.get("regiao_hp") or eu.get("regiao_mp"))


def membros_grupo(grupo):
    return [m for m in (grupo or {}).get("membros", [])
            if isinstance(m, dict) and m.get("ativo", True) and m.get("nick")]


def ler_hp_mp(visao, eu, grupo):
    """Le o HP/MP do seu personagem e dos membros do grupo (usado pelo Heal,
    pelo vigia de morte e pelas barras do painel). Devolve (lidos, faltando):
    lidos = [{"nome", "eu", "hp", "mp", "x", "y"}], faltando = nomes cujo
    nick nao apareceu na janela do grupo."""
    eu, grupo = eu or {}, grupo or {}
    lidos, faltando = [], []
    if eu_configurado(eu):
        rh, rm = eu.get("regiao_hp"), eu.get("regiao_mp")
        centro = rh or rm
        hp, hp_num = visao.barra_e_numero(rh, "hp") if rh else (None, None)
        mp, mp_num = visao.barra_e_numero(rm, "mp") if rm else (None, None)
        lidos.append({"nome": eu.get("nome") or "Eu", "eu": True, "hp": hp, "mp": mp,
                      "hp_num": hp_num, "mp_num": mp_num,      # (atual, maximo) ou None
                      "x": centro["left"] + centro["width"] // 2,
                      "y": centro["top"] + centro["height"] // 2})
    membros = membros_grupo(grupo)
    if membros and grupo.get("regiao") and grupo.get("desenho"):
        res = visao.ler_grupo(grupo["regiao"], [m["nick"] for m in membros],
                              grupo["desenho"], float(grupo.get("confianca", 0.7)))
        for m in membros:
            r = res.get(m["nick"])
            if r is None:
                faltando.append(m.get("nome") or m["nick"])
                continue
            lidos.append({"nome": m.get("nome") or m["nick"], "eu": False,
                          "hp": r["hp"], "mp": r["mp"], "x": r["x"], "y": r["y"]})
    return lidos, faltando


class Cura(Funcao):
    nivel_prioridade = 2              # acima de tudo (inclusive do Bufar)

    def __init__(self, d, *args):
        self.checar = float(d.get("checar_a_cada_s", 0.3))
        self.tecla_assist = (d.get("tecla_assist") or "").strip()
        self.espera_assist = float(d.get("espera_assist_s", 0.3))
        self.botao = d.get("botao_clique", "LEFT") or "LEFT"
        self.eu = d.get("eu") or {}
        self.grupo = d.get("grupo") or {}
        self.regras = [r for r in d.get("regras", []) if isinstance(r, dict)]
        self._liberada = {}           # indice da regra -> instante em que volta a valer
        self.ultima_leitura = []      # para o Ajustar/testes
        super().__init__(d, *args)

    # ---------------- configuracao ----------------
    def _ativas(self):
        return [(n, r) for n, r in enumerate(self.regras)
                if r.get("ativa", True) and r.get("tipo") in TIPOS]

    def _membros_grupo(self):
        return membros_grupo(self.grupo)

    def _eu_configurado(self):
        return eu_configurado(self.eu)

    def problema(self):
        ativas = self._ativas()
        if not ativas:
            return "nenhuma regra ativa (use Ajustar)"
        sem_tecla = [NOME_TIPO[r["tipo"]] for _, r in ativas if not r.get("tecla")]
        if sem_tecla:
            return "regra sem tecla: %s" % ", ".join(sem_tecla)
        membros = self._membros_grupo()
        if not self._eu_configurado() and not membros:
            return "marque as barras do seu personagem ou cadastre membros do grupo (Ajustar)"
        if membros:
            if not self.grupo.get("regiao"):
                return "marque a região da janela do grupo (Ajustar)"
            if not self.grupo.get("desenho"):
                return "clique em 'Calibrar barras do grupo' (Ajustar)"
            falta = self.imagens_faltando([m["nick"] for m in membros])
            if falta:
                return falta
        if not self.tecla_assist and any(r["tipo"] != "grupo" for _, r in ativas):
            return "informe a tecla de assist (para voltar ao alvo depois de curar)"
        return None

    def ao_ligar(self):
        self._liberada = {}

    # ---------------- leitura ----------------
    def ler(self):
        """Lista de membros: {"nome", "eu", "hp", "mp", "x", "y"} (hp/mp None
        = sem regiao; o membro fica fora da lista se o nick nao aparecer)."""
        lidos, faltando = ler_hp_mp(self.visao, self.eu, self.grupo)
        self.ultima_leitura = lidos
        return lidos, faltando

    @staticmethod
    def _vale_para(regra, membro):
        quem = (regra.get("quem") or "todos").strip()
        if quem == "todos":
            return True
        if quem == "eu":
            return membro["eu"]
        if quem == "grupo":
            return not membro["eu"]
        return quem.lower() == membro["nome"].lower()

    # ---------------- decisao ----------------
    def escolher(self, lidos, agora=None):
        """Devolve (indice da regra, regra, membro ou None) ou None se ninguem
        precisa de nada (ou as regras necessarias estao em recarga)."""
        agora = time.monotonic() if agora is None else agora
        livres = [(n, r) for n, r in self._ativas() if agora >= self._liberada.get(n, 0.0)]

        def regras(tipo):          # mais urgente primeiro (menor %)
            return sorted([(n, r) for n, r in livres if r["tipo"] == tipo],
                          key=lambda nr: float(nr[1].get("abaixo_pct", 0)))

        vivos = [m for m in lidos if m["hp"] is None or m["hp"] > 0]
        # 1) heal em grupo
        for n, r in regras("grupo"):
            pct = float(r.get("abaixo_pct", 0))
            feridos = [m for m in vivos if self._vale_para(r, m)
                       and m["hp"] is not None and m["hp"] < pct]
            if len(feridos) >= max(1, int(r.get("minimo_membros", 2))):
                return n, r, None
        # 2) heal: menor HP primeiro, empate = Eu primeiro
        heals = regras("heal")
        for m in sorted([m for m in vivos if m["hp"] is not None],
                        key=lambda m: (m["hp"], not m["eu"])):
            for n, r in heals:
                if self._vale_para(r, m) and m["hp"] < float(r.get("abaixo_pct", 0)):
                    return n, r, m
        # 3) ressurreicao
        for m in [m for m in lidos if m["hp"] is not None and m["hp"] <= 0]:
            for n, r in regras("ressurreicao"):
                if self._vale_para(r, m):
                    return n, r, m
        # 4) recharge: menor MP primeiro, empate = Eu primeiro
        recharges = regras("recharge")
        for m in sorted([m for m in vivos if m["mp"] is not None],
                        key=lambda m: (m["mp"], not m["eu"])):
            for n, r in recharges:
                if self._vale_para(r, m) and m["mp"] < float(r.get("abaixo_pct", 0)):
                    return n, r, m
        return None

    @staticmethod
    def _texto(lidos, faltando):
        partes = []
        for m in lidos:
            hp = "--" if m["hp"] is None else "%.0f" % m["hp"]
            mp = "--" if m["mp"] is None else "%.0f" % m["mp"]
            partes.append("%s HP %s/MP %s" % (m["nome"], hp, mp))
        partes += ["%s ?" % f for f in faltando]
        return "  |  ".join(partes)

    # ---------------- ciclo ----------------
    def ciclo(self):
        lidos, faltando = self.ler()
        leitura = self._texto(lidos, faltando)
        self.status = leitura
        escolha = self.escolher(lidos)
        if escolha is None:
            return self.checar
        n, r, m = escolha
        clicar = m is not None
        # a partir daqui as outras funcoes esperam (cura em andamento)
        self.pedir_prioridade()
        try:
            passos = []
            if clicar:
                passos.append({"command": "mouse_click", "x": int(m["x"]), "y": int(m["y"]),
                               "button": self.botao, "after_ms": 150})
            passos.append({"command": "key_press", "key": r["tecla"]})
            if not self.enviar(passos):
                return self.checar
            estatisticas.somar({"heal": "heal", "recharge": "recharge", "grupo": "heal_grupo",
                                "ressurreicao": "ressurreicao"}[r["tipo"]])
            self._liberada[n] = time.monotonic() + max(
                float(r.get("recarga_s", 0) or 0), 0.0)
            if clicar:
                valor = m["mp"] if r["tipo"] == "recharge" else m["hp"]
                quem = "%s (%s %.0f%%)" % (m["nome"], "MP" if r["tipo"] == "recharge"
                                           else "HP", valor or 0)
            else:
                quem = "grupo"
            self._avisar("%s: %s em %s - apertei %s" % (
                self.nome, NOME_TIPO[r["tipo"]], quem, r["tecla"]))
            self.status = "%s: %s  ||  %s" % (NOME_TIPO[r["tipo"]], quem, leitura)
            # tempo de conjuracao: ninguem aperta nada no meio
            self.dormir(float(r.get("espera_s", 1.5) or 0))
            if clicar and self.tecla_assist:
                # o alvo agora e o aliado: assist para voltar ao alvo do ciclo normal
                self.enviar([{"command": "key_press", "key": self.tecla_assist}])
                self.dormir(self.espera_assist)
        finally:
            self.soltar_prioridade()
        return 0.05                    # confere de novo logo (pode haver mais alguem)
