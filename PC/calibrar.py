"""calibrar.py - acha sozinho onde esta cada janela do jogo e preenche as regioes.

Cada janela tem uma ANCORA (um pedacinho que nunca muda, em IMAGENS\\ancoras):
    status  os textos "CP / HP / MP"            -> suas barras de HP e MP
    alvo    o canto da janela do alvo (o "X")   -> nome/retrato e barra de HP do alvo
    grupo   o canto da janela do grupo          -> regiao do grupo
    buffs   o icone ao lado da barra de buffs   -> regiao dos buffs/songs
    chat    a caixa "Enter to Chat"             -> regiao da mensagem de Spoil
As distancias entre a ancora e cada regiao foram medidas nos seus prints
1920x1080 (os elementos do jogo tem sempre o mesmo tamanho em pixels).

Tambem serve para a AUTO-CORRECAO: se uma janela foi arrastada, a ancora e
achada em outro lugar e todas as regioes daquela janela andam junto.
"""
import os

JANELAS = ("status", "alvo", "grupo", "buffs", "chat")
NOMES = {"status": "Seu status (HP/MP)", "alvo": "Janela do alvo", "grupo": "Janela do grupo",
         "buffs": "Barra de buffs/songs", "chat": "Chat (Spoil)"}
# ancora: imagem, modo de comparacao ("texto" = so as letras; "cor" = imagem inteira)
ANCORAS = {"status": ("ancoras/status", "texto"), "alvo": ("ancoras/alvo", "cor"),
           "grupo": ("ancoras/grupo", "cor"), "buffs": ("ancoras/buffs", "cor"),
           "chat": ("ancoras/chat", "cor")}
MINIMO = 0.75
# regioes relativas a ancora: (dx, dy, largura, altura)
OFFSETS = {
    "status": {"hp": (3, 21, 286, 15), "mp": (3, 39, 298, 14)},
    "alvo": {"nome": (-306, 0, 300, 72), "hp": (-240, 75, 322, 15)},
    "grupo": {"regiao": (0, 0, 250, 495)},
    "buffs": {"regiao": (23, -2, 360, 95)},
    "chat": {"regiao": (-118, -295, 360, 300)},
}


def _funcao(dados, tipo=None, fid=None):
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and (tipo is None or d.get("tipo") == tipo) and \
                (fid is None or d.get("id") == fid):
            return d
    return None


def regioes_da_janela(dados, janela):
    """Regioes (os PROPRIOS dicionarios dentro de 'dados') que pertencem a
    janela: mexer neles muda a configuracao em uso, sem recriar as funcoes."""
    saida = []

    def add(r):
        if isinstance(r, dict) and all(k in r for k in ("left", "top", "width", "height")):
            saida.append(r)
    cura = _funcao(dados, "cura") or {}
    if janela == "status":
        add((cura.get("eu") or {}).get("regiao_hp"))
        add((cura.get("eu") or {}).get("regiao_mp"))
    elif janela == "alvo":
        cb = dados.get("combate") or {}
        add(cb.get("regiao"))
        add(cb.get("regiao_hp"))
    elif janela == "grupo":
        add((cura.get("grupo") or {}).get("regiao"))
    elif janela == "buffs":
        bufar = _funcao(dados, fid="bufar") or {}
        add((bufar.get("songs") or {}).get("regiao"))
        add((bufar.get("bloco_ol") or {}).get("regiao"))
        for r in bufar.get("regras", []):
            add(r.get("regiao") if isinstance(r, dict) else None)
    elif janela == "chat":
        add((_funcao(dados, "spoil") or {}).get("regiao_mensagem"))
        add((_funcao(dados, "debuff") or {}).get("regiao_mensagem"))
    return saida


class Calibrador:
    def __init__(self, visao):
        self.visao = visao

    def _carregar(self):
        cv2, _, np = self.visao._carregar_libs()
        return cv2, np

    def ancora_existe(self, janela):
        from vision import localizar
        return bool(localizar(ANCORAS[janela][0]))

    def achar(self, foto, janela, perto=None, folga=8, rapido=False):
        """(x, y, nota) da ancora na foto (coordenadas da foto) ou None.
        'perto' = (x, y) onde ela estava: procura so ali em volta (rapido).
        'rapido' = tela toda em meia resolucao e depois confirma em tamanho
        real so em volta do melhor ponto (umas 4x mais rapido)."""
        if rapido and perto is None:
            r = self._achar_meia(foto, janela)
            if r is None:
                return None
            return self.achar(foto, janela, perto=r, folga=folga)
        import barras
        cv2, np = self._carregar()
        nome, modo = ANCORAS[janela]
        try:
            modelo = self.visao._modelo(nome)
        except Exception:
            return None
        x0 = y0 = 0
        area = foto
        if perto is not None:
            x0 = max(0, int(perto[0]) - folga)
            y0 = max(0, int(perto[1]) - folga)
            area = foto[y0:int(perto[1]) + modelo.shape[0] + folga,
                        x0:int(perto[0]) + modelo.shape[1] + folga]
        if area.shape[0] < modelo.shape[0] or area.shape[1] < modelo.shape[1]:
            return None
        if modo == "texto":
            a, m = barras.mascara_texto(area), barras.mascara_texto(modelo)
            if not m.any():
                return None
        else:
            a, m = area, modelo
        res = np.nan_to_num(cv2.matchTemplate(a, m, cv2.TM_CCOEFF_NORMED))
        _, nota, _, (x, y) = cv2.minMaxLoc(res)
        if nota < MINIMO:
            return None
        return x0 + int(x), y0 + int(y), round(float(nota), 3)

    def _achar_meia(self, foto, janela):
        """Melhor ponto da ancora com a tela e a imagem pela metade (ou None)."""
        import barras
        cv2, np = self._carregar()
        nome, modo = ANCORAS[janela]
        try:
            modelo = self.visao._modelo(nome)
        except Exception:
            return None
        if modo == "texto":
            a, m = barras.mascara_texto(foto), barras.mascara_texto(modelo)
        else:
            a, m = foto, modelo
        a = cv2.resize(a, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        m = cv2.resize(m, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        if m.shape[0] < 4 or m.shape[1] < 4 or a.shape[0] < m.shape[0] or a.shape[1] < m.shape[1]:
            return None
        res = np.nan_to_num(cv2.matchTemplate(a, m, cv2.TM_CCOEFF_NORMED))
        _, nota, _, (x, y) = cv2.minMaxLoc(res)
        if nota < MINIMO - 0.15:            # meia resolucao: nota um pouco menor
            return None
        return x * 2, y * 2

    def calibrar(self, foto=None, origem=(0, 0)):
        """{janela: (x, y, nota) na TELA} para cada ancora achada."""
        if foto is None:
            foto = self.visao.capturar(None)
        achados = {}
        for j in JANELAS:
            r = self.achar(foto, j)
            if r is not None:
                achados[j] = (r[0] + origem[0], r[1] + origem[1], r[2])
        return achados

    @staticmethod
    def regioes(janela, pos, tela=(1920, 1080)):
        """Regioes da janela a partir da posicao da ancora (limitadas a tela)."""
        saida = {}
        for nome, (dx, dy, w, h) in OFFSETS[janela].items():
            x, y = max(0, pos[0] + dx), max(0, pos[1] + dy)
            w = max(1, min(w, tela[0] - x))
            h = max(1, min(h, tela[1] - y))
            saida[nome] = {"left": int(x), "top": int(y), "width": int(w), "height": int(h)}
        return saida


def aplicar(dados, achados, tela=(1920, 1080)):
    """Grava em 'dados' as regioes de cada janela achada. Devolve a lista do
    que foi preenchido (para mostrar). Guarda as posicoes das ancoras em
    dados["calibracao"] (usadas pela auto-correcao)."""
    feito = []
    cal = dados.setdefault("calibracao", {})
    cura = _funcao(dados, "cura")
    for janela, (x, y, _) in achados.items():
        reg = Calibrador.regioes(janela, (x, y), tela)
        cal[janela] = [int(x), int(y)]
        if janela == "status" and cura is not None:
            eu = cura.setdefault("eu", {"ativo": True, "nome": "Eu"})
            eu["regiao_hp"], eu["regiao_mp"] = reg["hp"], reg["mp"]
            feito.append("Seu HP e MP")
        elif janela == "alvo":
            cb = dados.get("combate")
            if isinstance(cb, dict):
                cb["regiao"], cb["regiao_hp"] = reg["nome"], reg["hp"]
                feito.append("Alvo: nome/caveira e barra de HP")
        elif janela == "grupo" and cura is not None:
            cura.setdefault("grupo", {"regiao": None, "confianca": 0.7, "desenho": None,
                                      "membros": []})["regiao"] = reg["regiao"]
            feito.append("Janela do grupo")
        elif janela == "buffs":
            bufar = _funcao(dados, fid="bufar")
            if bufar is not None:
                bufar.setdefault("songs", {})["regiao"] = dict(reg["regiao"])
                if isinstance(bufar.get("bloco_ol"), dict):
                    bufar["bloco_ol"]["regiao"] = dict(reg["regiao"])
                for r in bufar.get("regras", []):
                    if isinstance(r, dict):
                        r["regiao"] = dict(reg["regiao"])
                feito.append("Buffs e songs")
        elif janela == "chat":
            spoil = _funcao(dados, "spoil")
            if spoil is not None:
                spoil["regiao_mensagem"] = reg["regiao"]
                feito.append("Chat (mensagem do Spoil)")
            debuff = _funcao(dados, "debuff")
            if debuff is not None:
                debuff["regiao_mensagem"] = dict(reg["regiao"])
                feito.append("Chat (mensagens do DEBUFF)")
    return feito


def mover(dados, janela, dx, dy):
    """Auto-correcao: a janela foi arrastada (dx, dy). Move, NO LUGAR, todas
    as regioes dela - as funcoes em uso ja enxergam a posicao nova."""
    for r in regioes_da_janela(dados, janela):
        r["left"] = max(0, int(r["left"]) + int(dx))
        r["top"] = max(0, int(r["top"]) + int(dy))
    cal = dados.setdefault("calibracao", {})
    if janela in cal:
        cal[janela] = [int(cal[janela][0]) + int(dx), int(cal[janela][1]) + int(dy)]


def todas_as_regioes(dados):
    """[(nome legivel, regiao)] de tudo que esta configurado (Mostrar regioes)."""
    saida = []
    cb = dados.get("combate") or {}
    if cb.get("regiao"):
        saida.append(("Alvo: nome/caveira", cb["regiao"]))
    if cb.get("regiao_hp"):
        saida.append(("Alvo: HP", cb["regiao_hp"]))
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict):
            continue
        nome = d.get("nome", d.get("id"))
        if d.get("tipo") == "cura":
            eu = d.get("eu") or {}
            if eu.get("regiao_hp"):
                saida.append(("Seu HP", eu["regiao_hp"]))
            if eu.get("regiao_mp"):
                saida.append(("Seu MP", eu["regiao_mp"]))
            if (d.get("grupo") or {}).get("regiao"):
                saida.append(("Grupo", d["grupo"]["regiao"]))
        if d.get("tipo") in ("spoil", "debuff") and d.get("regiao_mensagem"):
            saida.append(("%s: chat" % nome, d["regiao_mensagem"]))
        sg = d.get("songs") or {}
        if sg.get("regiao"):
            saida.append(("Songs", sg["regiao"]))
        ol = d.get("bloco_ol") or {}
        if ol.get("regiao") and ol.get("regiao") != sg.get("regiao"):
            saida.append(("Buffs OL", ol["regiao"]))
        vistas = []
        for r in d.get("regras", []) or []:
            if isinstance(r, dict) and r.get("regiao") and r["regiao"] not in vistas:
                vistas.append(r["regiao"])
                saida.append(("%s: %s" % (nome, r.get("nome") or r.get("imagem") or "regra"),
                              r["regiao"]))
    vg = (dados.get("vigia") or {}).get("dc") or {}
    if vg.get("regiao"):
        saida.append(("Desconexão", vg["regiao"]))
    # regioes iguais aparecem uma vez so (ex.: todos os buffs na mesma barra)
    unicas, chaves = [], set()
    for nome, r in saida:
        k = (r["left"], r["top"], r["width"], r["height"])
        if k in chaves:
            continue
        chaves.add(k)
        unicas.append((nome, r))
    return unicas
