"""personagens.py - perfil de configuracao POR PERSONAGEM.

Cada perfil e uma copia inteira do funcoes.json (teclas, membros, songs...)
com o nome do personagem, em SEQUENCES\\personagens\\<nome>.json, mais a
imagem do nick dele em IMAGENS\\personagens\\<nome>.png (recortada do nick que
fica em cima do seu CP/HP/MP).

  - Na ABERTURA, uma vez: le o nick em cima do seu HP/MP, acha o perfil e, se
    for outro, troca para ele. Nao fica identificando toda hora.
  - Trocar na mao: botao Personagem no painel.
  - O perfil em uso e atualizado sempre que a configuracao e gravada
    ("personagem" no funcoes.json diz qual e).
"""
import json
import os
import re
import shutil

import config

# nick em relacao a ancora do seu status ("CP"): uma faixa acima dela
NICK_OFFSET = (-6, -26, 220, 20)
MINIMO = 0.80


def pasta_perfis():
    return os.path.join(os.path.dirname(config.FUNCOES_FILE), "personagens")


def pasta_nicks():
    return os.path.join(config.pastas_imagens()[0], "personagens")


def nome_arquivo(nome):
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", nome.strip()) or "personagem"


def listar():
    p = pasta_perfis()
    if not os.path.isdir(p):
        return []
    return sorted(os.path.splitext(f)[0] for f in os.listdir(p) if f.lower().endswith(".json"))


def imagem_nick(nome):
    """Nome da imagem do nick (para localizar/miniatura) ou None."""
    c = os.path.join(pasta_nicks(), nome_arquivo(nome) + ".png")
    return "personagens/" + nome_arquivo(nome) if os.path.isfile(c) else None


def regiao_nick(dados):
    pos = (dados.get("calibracao") or {}).get("status")
    if not pos:
        return None
    dx, dy, w, h = NICK_OFFSET
    return {"left": max(0, int(pos[0]) + dx), "top": max(0, int(pos[1]) + dy),
            "width": w, "height": h}


def capturar_nick(visao, dados):
    """Recorte so das letras do nick logado (imagem) ou None."""
    import barras
    reg = regiao_nick(dados)
    if reg is None:
        return None
    foto = visao.capturar(reg, nova=True)
    recorte, _, _ = barras.recortar_texto(foto)
    if recorte is None or recorte.size == 0 or not barras.mascara_texto(recorte).any():
        return None
    return recorte


def identificar(visao, dados):
    """Nome do perfil do personagem logado (pelo nick) ou None."""
    import barras
    reg = regiao_nick(dados)
    nomes = [n for n in listar() if imagem_nick(n)]
    if reg is None or not nomes:
        return None
    from vision import desempatar_nicks
    cv2, _, _ = visao._carregar_libs()
    foto = visao.capturar(reg, nova=True)
    achados = {}
    for n in nomes:
        try:
            achados[n] = barras.achar_nick(cv2, foto, visao._modelo(imagem_nick(n)), MINIMO)
        except Exception:
            achados[n] = None
    achados = desempatar_nicks(achados)
    melhores = sorted(((p[4], n) for n, p in achados.items() if p), reverse=True)
    return melhores[0][1] if melhores else None


def salvar(nome, dados, nick_img=None):
    """Grava o perfil 'nome' com a configuracao atual (e a imagem do nick)."""
    os.makedirs(pasta_perfis(), exist_ok=True)
    copia = json.loads(json.dumps(dados))
    copia["personagem"] = nome
    destino = os.path.join(pasta_perfis(), nome_arquivo(nome) + ".json")
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(copia, f, indent=2, ensure_ascii=False)
    os.replace(tmp, destino)
    if nick_img is not None:
        import cv2
        os.makedirs(pasta_nicks(), exist_ok=True)
        cv2.imwrite(os.path.join(pasta_nicks(), nome_arquivo(nome) + ".png"), nick_img)
    return destino


def atualizar_em_uso(dados):
    """Chamado ao gravar o funcoes.json: mantem o perfil em uso igual."""
    nome = dados.get("personagem")
    if nome and os.path.isfile(os.path.join(pasta_perfis(), nome_arquivo(nome) + ".json")):
        salvar(nome, dados)


def usar(nome, dados_atual):
    """Troca a configuracao ativa para o perfil 'nome' (guarda a atual no perfil
    dela antes). Devolve os dados novos (ja gravados no funcoes.json)."""
    from funcoes.definicoes import carregar_definicoes, gravar_definicoes
    atual = dados_atual.get("personagem")
    if atual and atual != nome:
        salvar(atual, dados_atual)
    origem = os.path.join(pasta_perfis(), nome_arquivo(nome) + ".json")
    novos = carregar_definicoes(origem)              # valida e migra
    # as regioes/calibracao sao do PC (mesmo layout): ficam as atuais
    for chave in ("calibracao",):
        if dados_atual.get(chave):
            novos[chave] = dados_atual[chave]
    novos["personagem"] = nome
    gravar_definicoes(novos)
    return novos


def excluir(nome):
    for c in (os.path.join(pasta_perfis(), nome_arquivo(nome) + ".json"),
              os.path.join(pasta_nicks(), nome_arquivo(nome) + ".png")):
        if os.path.isfile(c):
            os.remove(c)


def renomear_nick(nome, nick_img):
    """Recaptura a imagem do nick de um perfil existente."""
    import cv2
    os.makedirs(pasta_nicks(), exist_ok=True)
    cv2.imwrite(os.path.join(pasta_nicks(), nome_arquivo(nome) + ".png"), nick_img)


def copiar_para(destino_base, nomes=None):
    """Copia perfis e nicks para outra pasta base (usado no exportar)."""
    for n in (nomes or listar()):
        for origem, sub in ((os.path.join(pasta_perfis(), nome_arquivo(n) + ".json"),
                             os.path.join("SEQUENCES", "personagens")),
                            (os.path.join(pasta_nicks(), nome_arquivo(n) + ".png"),
                             os.path.join("IMAGENS", "personagens"))):
            if os.path.isfile(origem):
                os.makedirs(os.path.join(destino_base, sub), exist_ok=True)
                shutil.copy2(origem, os.path.join(destino_base, sub, os.path.basename(origem)))
