"""testar_buffs.py - testa o reconhecimento do Bufar em capturas gravadas,
sem o jogo aberto. Usa as regras do Bufar salvas no funcoes.json.

    python testar_buffs.py captura1.png [captura2.png ...]

- Captura da TELA INTEIRA: cada buff e procurado na regiao configurada.
- Captura so da BARRA de buffs (imagem menor que as regioes): cada buff e
  procurado na imagem inteira.
Para cada imagem mostra a nota de cada buff e se ficou presente ou ausente, e
grava ao lado uma copia marcada (<nome>_resultado.png):
verde = presente, vermelho = abaixo do minimo, laranja = ali parece mais outro buff.
"""
import os
import sys

import config
from funcoes import ConfigInvalida, carregar_definicoes
from vision import Visao, VisaoIndisponivel, ampliar_regiao


def regras_do_bufar():
    dados = carregar_definicoes()
    for d in dados["funcoes"]:
        if d.get("id") == "bufar":
            return [r for r in d.get("regras", []) if r.get("ativa", True)], \
                bool(d.get("comparar_entre_regras", True))
    raise ConfigInvalida("não encontrei a função Bufar no funcoes.json")


def testar(caminho, regras, comparar, visao):
    import cv2
    import numpy as np
    tela = cv2.imdecode(np.fromfile(caminho, dtype=np.uint8), cv2.IMREAD_COLOR)
    if tela is None:
        print("  não consegui abrir a imagem")
        return
    print("\n%s  (%dx%d)" % (os.path.basename(caminho), tela.shape[1], tela.shape[0]))
    grupos = {}
    for r in regras:
        grupos.setdefault(str(r.get("regiao")), []).append(r)
    marcados = []
    for grupo in grupos.values():
        nomes = [r["imagem"] for r in grupo]
        regiao = grupo[0].get("regiao")
        cabe = regiao and regiao["left"] + regiao["width"] <= tela.shape[1] \
            and regiao["top"] + regiao["height"] <= tela.shape[0]
        if cabe:          # tela inteira: recorta a regiao (com a mesma folga do bot)
            modelos = [visao._modelo(n) for n in nomes]
            r_ = ampliar_regiao(regiao, max(m.shape[1] for m in modelos),
                                max(m.shape[0] for m in modelos))
            foto = tela[r_["top"]:r_["top"] + r_["height"], r_["left"]:r_["left"] + r_["width"]]
            onde = "região %s" % r_
        else:             # so a barra: procura na imagem inteira
            foto, onde = tela, "imagem inteira"
        _, _, res = visao.analisar(nomes, None, comparar, foto=foto)
        print("  procurando em: %s" % onde)
        print("  %-14s %6s %6s  %s" % ("buff", "nota", "mín", "resultado"))
        minimos = {}
        for r in grupo:
            info = res[r["imagem"]]
            minimo = r.get("confianca") or config.CONFIANCA
            minimos[r["imagem"]] = minimo
            if info["vencido_por"]:
                resultado = "AUSENTE (ali parece mais '%s' %.2f)" % (
                    os.path.basename(info["vencido_por"]), info["nota_rival"])
            else:
                resultado = "PRESENTE" if info["nota"] >= minimo else "AUSENTE"
            print("  %-14s %6.2f %6.2f  %s" % (r.get("nome") or r["imagem"], info["nota"],
                                              minimo, resultado))
        marcados.append(visao.desenhar_diagnostico(foto, res, minimos))
    saida = os.path.splitext(caminho)[0] + "_resultado.png"
    altura = max(m.shape[0] for m in marcados)
    largura = sum(m.shape[1] for m in marcados)
    junto = np.zeros((altura, largura, 3), dtype=np.uint8)
    x = 0
    for m in marcados:
        junto[:m.shape[0], x:x + m.shape[1]] = m
        x += m.shape[1]
    cv2.imencode(".png", junto)[1].tofile(saida)
    print("  imagem marcada: %s" % saida)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    try:
        regras, comparar = regras_do_bufar()
        visao = Visao()
        for caminho in argv[1:]:
            testar(caminho, regras, comparar, visao)
    except (ConfigInvalida, VisaoIndisponivel) as e:
        print("ERRO:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
