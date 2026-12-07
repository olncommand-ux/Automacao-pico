"""barras.py - leitura de barras de HP/MP pela COR e localizacao de nicks.

Funcoes "puras": recebem uma foto (BGR, numpy) ja capturada e devolvem
numeros. Assim da para testar offline com prints (ex.: party.png).

Cores (medidas nos prints do jogo):
    HP  vermelho  (R 161, G 57,  B 64)
    MP  azul      (R 65,  G 121, B 206)
    CP  amarelo   (R 215, G 142, B 23)  -> IGNORADO (nao passa em nenhum filtro)
O texto branco por cima da barra (ex.: "3124 / 3124") e o corte inclinado
da barra nao atrapalham: conta-se ate onde vai a cor, da esquerda p/ direita.
"""
import numpy as np

COR_HP = "hp"
COR_MP = "mp"


def mascara(foto, cor):
    """True nos pixels da cor da barra. HP exige vermelho "puro" (R bem maior
    que G) para nao confundir com o amarelo do CP."""
    c = foto.astype("int32")
    b, g, r = c[:, :, 0], c[:, :, 1], c[:, :, 2]
    if cor == COR_MP:
        return (b >= 110) & ((b - r) >= 50) & ((b - g) >= 20)
    return (r >= 110) & ((r - g) >= 80) & ((r - b) >= 50)


def extensao(masc, minimo_coluna=0.25, vao_max=3):
    """(primeira, ultima) coluna do trecho colorido continuo que comeca na
    primeira coluna colorida. Numeros por cima nao cortam (basta 25% da
    coluna colorida); pontinhos soltos depois de um vao > 3 colunas sao
    ignorados. None se nao houver cor."""
    if masc.size == 0:
        return None
    colunas = masc.mean(axis=0) >= minimo_coluna
    if not colunas.any():
        return None
    primeira = int(colunas.argmax())
    ultima, vao = primeira, 0
    for x in range(primeira + 1, len(colunas)):
        if colunas[x]:
            ultima, vao = x, 0
        else:
            vao += 1
            if vao > vao_max:
                break
    return primeira, ultima


def percentual(foto_barra, cor):
    """0..100: ate onde vai a cor, em relacao a largura da foto. A foto deve
    cobrir exatamente a barra (do inicio ao fim da barra cheia)."""
    if foto_barra is None or foto_barra.size == 0:
        return 0.0
    m = mascara(foto_barra, cor)
    trecho = extensao(m)
    if trecho is None:
        return 0.0
    # a barra comeca na coluna 0; se a cor so aparece mais adiante, e lixo
    if trecho[0] > max(3, m.shape[1] // 10):
        return 0.0
    return round(min(100.0, 100.0 * (trecho[1] + 1) / m.shape[1]), 1)


def aparar(foto, cor, minimo_largura=0.5):
    """Retangulo (x, y, largura, altura) da barra dentro da foto - use com a
    barra CHEIA. None se nao houver uma barra clara dessa cor."""
    m = mascara(foto, cor)
    linhas = (m.mean(axis=1) >= 0.3).nonzero()[0]
    if len(linhas) < 2:
        return None
    # so o primeiro bloco continuo de linhas (outra barra mais abaixo nao entra)
    fim = 0
    while fim + 1 < len(linhas) and linhas[fim + 1] - linhas[fim] <= 1:
        fim += 1
    y0, y1 = int(linhas[0]), int(linhas[fim])
    trecho = extensao(m[y0:y1 + 1])
    if trecho is None or (trecho[1] - trecho[0] + 1) < minimo_largura * m.shape[1]:
        return None
    return trecho[0], y0, trecho[1] - trecho[0] + 1, y1 - y0 + 1


# ---------------------------------------------------------------- nicks
def mascara_texto(foto):
    """Imagem 0/255 so com as letras claras (nick). O fundo da janela do grupo
    e transparente e muda com o cenario; as letras nao."""
    c = foto.astype("int32")
    b, g, r = c[:, :, 0], c[:, :, 1], c[:, :, 2]
    claro = (np.minimum(np.minimum(r, g), b) >= 150) & \
            ((np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)) <= 60)
    return (claro * 255).astype("uint8")


def recortar_texto(modelo):
    """Recorta o modelo do nick ao retangulo das letras (+1 px), para que a
    margem escolhida na captura nao importe. Devolve (recorte, dx, dy)."""
    t = mascara_texto(modelo)
    ys, xs = np.nonzero(t)
    if len(xs) == 0:
        return modelo, 0, 0
    x0, x1 = max(0, xs.min() - 1), min(modelo.shape[1], xs.max() + 2)
    y0, y1 = max(0, ys.min() - 1), min(modelo.shape[0], ys.max() + 2)
    return modelo[y0:y1, x0:x1], int(x0), int(y0)


_MASCARAS = {}


def _mascara_nick(modelo):
    """Mascara das letras do nick recortado (guardada: o modelo nao muda)."""
    chave = (id(modelo), modelo.shape)
    m = _MASCARAS.get(chave)
    if m is None:
        recorte, _, _ = recortar_texto(modelo)
        m = mascara_texto(recorte)
        if len(_MASCARAS) > 200:
            _MASCARAS.clear()
        _MASCARAS[chave] = m
    return m


def achar_nick_perto(cv2, t_foto, modelo, pos, minimo=0.70, folga=4):
    """Confere o nick so em volta da posicao guardada (x, y, w, h, nota)."""
    t_modelo = _mascara_nick(modelo)
    h, w = t_modelo.shape
    x0, y0 = max(0, pos[0] - folga), max(0, pos[1] - folga)
    area = t_foto[y0:pos[1] + h + folga, x0:pos[0] + w + folga]
    if area.shape[0] < h or area.shape[1] < w or not t_modelo.any():
        return None
    res = np.nan_to_num(cv2.matchTemplate(area, t_modelo, cv2.TM_CCOEFF_NORMED),
                        nan=0.0, posinf=0.0, neginf=0.0)
    _, nota, _, (x, y) = cv2.minMaxLoc(res)
    if nota < minimo:
        return None
    return int(x0 + x), int(y0 + y), int(w), int(h), round(float(nota), 3)


def achar_nick(cv2, foto_grupo, modelo, minimo=0.70, t_foto=None):
    """Procura o nick (imagem recortada) dentro da foto da janela do grupo,
    comparando so as letras. Devolve (x, y, largura, altura, nota) do melhor
    lugar, ou None se a nota ficar abaixo do minimo."""
    t_modelo = _mascara_nick(modelo)
    if t_foto is None:
        t_foto = mascara_texto(foto_grupo)
    h, w = t_modelo.shape
    if h > t_foto.shape[0] or w > t_foto.shape[1] or not t_modelo.any():
        return None
    res = cv2.matchTemplate(t_foto, t_modelo, cv2.TM_CCOEFF_NORMED)
    res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
    _, nota, _, (x, y) = cv2.minMaxLoc(res)
    if nota < minimo:
        return None
    return int(x), int(y), int(w), int(h), round(float(nota), 3)


def _faixas(m, minimo_px, altura_min):
    """Blocos de linhas seguidas com pelo menos 'minimo_px' pixels da cor."""
    linhas = m.sum(axis=1) >= minimo_px
    faixas, ini = [], None
    for y, tem in enumerate(list(linhas) + [False]):
        if tem and ini is None:
            ini = y
        elif not tem and ini is not None:
            if y - ini >= altura_min:
                faixas.append((ini, y - 1))
            ini = None
    return faixas


def calibrar_grupo(foto_grupo, nick, abaixo=70, altura_min=6):
    """Mede, UMA vez, onde ficam as barras em relacao ao nick (o desenho e
    igual para todos os membros). 'nick' = (x, y, largura, altura) de um
    membro com HP e MP visiveis (de preferencia cheios).
      - HP = primeira faixa vermelha GROSSA abaixo do nick; MP = primeira
        azul grossa abaixo do HP. Barras finas (pet/summon) ficam de fora.
      - Largura da barra cheia = a barra que vai mais longe entre TODAS as
        barras grossas da janela (basta 1 membro estar com HP ou MP cheio).
    Devolve {"hp": {dx,dy,w,h}, "mp": {...}} ou um texto com o problema."""
    x, y, w, h = nick[:4]
    topo = y + h
    faixa = foto_grupo[topo:min(foto_grupo.shape[0], topo + abaixo)]
    if faixa.size == 0:
        return "nick muito embaixo na região do grupo"
    saida, inicio = {}, 0
    for cor, nome in ((COR_HP, "HP (vermelha)"), (COR_MP, "MP (azul)")):
        m = mascara(faixa, cor)
        achadas = [f for f in _faixas(m, 3, altura_min) if f[0] >= inicio]
        if not achadas:
            return ("não achei a barra de %s logo abaixo do nick. Calibre com um "
                    "membro com HP e MP visíveis (de preferência cheios)." % nome)
        y0, y1 = achadas[0]
        x0, _ = extensao(m[y0:y1 + 1], minimo_coluna=0.5)
        saida[cor] = {"dx": int(x0 - x), "dy": int(topo + y0 - y), "h": int(y1 - y0 + 1)}
        inicio = y1 + 1
    esq = min(saida[COR_HP]["dx"], saida[COR_MP]["dx"]) + x
    # largura cheia: a barra grossa (HP ou MP, de qualquer membro) que vai mais longe
    direita = esq
    for cor in (COR_HP, COR_MP):
        m = mascara(foto_grupo, cor)
        for y0, y1 in _faixas(m, 3, altura_min):
            trecho = extensao(m[y0:y1 + 1, esq:], minimo_coluna=0.5)
            if trecho and trecho[0] <= 3:
                direita = max(direita, esq + trecho[1])
    if direita - esq < 20:
        return "barras muito curtas: calibre com alguém de HP ou MP cheio"
    for cor in (COR_HP, COR_MP):
        saida[cor]["dx"], saida[cor]["w"] = int(esq - x), int(direita - esq + 1)
    return saida


def recorte_barra(foto, nick, barra):
    """Pedaco da foto onde fica a barra do membro (posicao do nick + deslocamento)."""
    x = nick[0] + barra["dx"]
    y = nick[1] + barra["dy"]
    x0, y0 = max(0, x), max(0, y)
    return foto[y0:y + barra["h"], x0:x + barra["w"]]


def ler_membro(foto_grupo, nick, barras):
    """(hp%, mp%) do membro cujo nick esta em 'nick'."""
    return (percentual(recorte_barra(foto_grupo, nick, barras[COR_HP]), COR_HP),
            percentual(recorte_barra(foto_grupo, nick, barras[COR_MP]), COR_MP))
