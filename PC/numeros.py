"""numeros.py - le o texto "atual / maximo" escrito em cima das barras do jogo
(ex.: "10101 / 10117" no seu HP, "5921 / 13665" no HP do alvo).

O primeiro numero e o valor ATUAL, o segundo (depois da "/") e o MAXIMO.
Funciona comparando cada letra com os formatos em ocr_modelos.py (tirados dos
seus prints). Se algo nao fizer sentido (letra desconhecida, atual > maximo,
sem a "/"), devolve None - e quem chamou usa a leitura pela cor.
"""
import numpy as np

from ocr_modelos import MODELOS

ALTURA, LARGURA = 10, 7
NOTA_MINIMA = 0.55            # semelhanca minima de cada letra
VAO_MAXIMO = 12               # colunas vazias entre letras do mesmo numero (o rotulo HP/MP fica bem mais longe)


def _modelos():
    saida = []
    for c, w, linhas in MODELOS:
        g = np.array([[ch == "#" for ch in ln] for ln in linhas], dtype=bool)
        saida.append((c, w, g))
    return saida


_MODS = _modelos()


def mascara(foto):
    """Letras brancas (o texto do numero) - fundo vermelho/azul/escuro sai."""
    return foto.astype("int32").min(axis=2) >= 150


def _corridas(colunas):
    out, ini = [], None
    for x, v in enumerate(list(colunas) + [False]):
        if v and ini is None:
            ini = x
        elif not v and ini is not None:
            out.append((ini, x - 1))
            ini = None
    return out


def segmentos(m):
    """Letras da linha: lista de (x_ini, x_fim, imagem 10x? da letra)."""
    linhas = np.nonzero(m.any(axis=1))[0]
    if not len(linhas):
        return []
    y0, y1 = linhas.min(), linhas.max()
    saida = []
    for a, b in _corridas(m.any(axis=0)):
        w = b - a + 1
        n = max(1, int(round((w + 1) / 7.0))) if w >= 10 else 1   # duas letras grudadas
        passo = (w + 1) / float(n)
        for i in range(n):
            ia = int(round(a + i * passo))
            ib = b if i == n - 1 else int(round(a + (i + 1) * passo)) - 1
            g = m[y0:y1 + 1, ia:ib + 1]
            cs = np.nonzero(g.any(axis=0))[0]
            if len(cs):
                saida.append((ia + cs.min(), ia + cs.max(), g[:, cs.min():cs.max() + 1]))
    return saida


def _normalizar(g):
    out = np.zeros((ALTURA, LARGURA), dtype=bool)
    h, w = min(ALTURA, g.shape[0]), min(LARGURA, g.shape[1])
    out[:h, :w] = g[:h, :w]
    return out


def _nota(a, b):
    melhor = 0.0
    for dx in (-1, 0, 1):
        bb = np.roll(b, dx, axis=1)
        uniao = (a | bb).sum()
        if uniao:
            melhor = max(melhor, (a & bb).sum() / float(uniao))
    return melhor


def classificar(g):
    """(caractere, nota) da letra."""
    n = _normalizar(g)
    w = g.shape[1]
    melhor, nota_melhor = "?", 0.0
    for c, wm, gm in _MODS:
        nota = _nota(n, gm) - 0.05 * abs(wm - w)
        if nota > nota_melhor:
            melhor, nota_melhor = c, nota
    return melhor, nota_melhor


def ler_texto(foto):
    """Texto lido da foto (so digitos e '/'), ex.: '10101/10117', ou ''."""
    letras = []
    for a, b, g in segmentos(mascara(foto)):
        c, nota = classificar(g)
        letras.append((a, b, c if nota >= NOTA_MINIMA else "?"))
    return letras


def ler(foto):
    """(atual, maximo) ou None se nao der para ler com seguranca."""
    if foto is None or foto.size == 0:
        return None
    letras = ler_texto(foto)
    barras = [i for i, (_, _, c) in enumerate(letras) if c == "/"]
    if len(barras) != 1:
        return None
    i = barras[0]

    def numero(indices):
        texto, anterior = "", None
        for j in indices:
            a, b, c = letras[j]
            if anterior is not None:
                vao = (a - anterior[1] - 1) if a > anterior[0] else (anterior[0] - b - 1)
                if vao > VAO_MAXIMO:
                    break
            if not c.isdigit():
                break
            texto += c
            anterior = (a, b)
        return texto

    esquerda = numero(range(i - 1, -1, -1))[::-1]
    direita = numero(range(i + 1, len(letras)))
    if not esquerda or not direita:
        return None
    atual, maximo = int(esquerda), int(direita)
    if maximo <= 0 or atual > maximo:
        return None
    return atual, maximo
