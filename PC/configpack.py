"""configpack.py - EXPORTAR / IMPORTAR a configuracao (para levar a outro PC).

  exportar(dados, destino.zip)  zip com: SEQUENCES\\funcoes.json (a atual), os
                                perfis de personagem, o perfis.json (regioes
                                por PC) e SO as imagens que a configuracao usa
                                (mais as ancoras e os nicks dos personagens).
  importar(origem.zip)          guarda uma copia da configuracao atual em
                                BACKUPS\\antes_de_importar_<data_hora>, aplica a
                                configuracao do zip e ACRESCENTA as imagens que
                                nao existem (nunca troca uma imagem que voce ja tem).
"""
import json
import os
import shutil
import time
import zipfile

import config


def _base():
    return os.path.dirname(os.path.dirname(os.path.abspath(config.FUNCOES_FILE)))


def _imagens_usadas(dados):
    import calibrar
    import galeria
    from vision import localizar
    caminhos = set()
    for nome, _, _ in galeria.referencias(dados):
        c = localizar(nome)
        if c:
            caminhos.add(c)
    for nome, _ in calibrar.ANCORAS.values():
        c = localizar(nome)
        if c:
            caminhos.add(c)
    for c in galeria._usadas_pelo_programa(dados):          # pastas lidas inteiras
        if os.path.isfile(c):
            caminhos.add(c)
    return caminhos


def exportar(dados, destino):
    """Cria o zip. Devolve (n_imagens, n_perfis)."""
    import personagens
    raiz_img = os.path.abspath(config.pastas_imagens()[0])
    seq = os.path.dirname(os.path.abspath(config.FUNCOES_FILE))
    n_img = 0
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("SEQUENCES/funcoes.json", json.dumps(dados, indent=2, ensure_ascii=False))
        perfis_pc = os.path.join(seq, "perfis.json")
        if os.path.isfile(perfis_pc):
            z.write(perfis_pc, "SEQUENCES/perfis.json")
        nomes = personagens.listar()
        for n in nomes:
            c = os.path.join(personagens.pasta_perfis(), personagens.nome_arquivo(n) + ".json")
            z.write(c, "SEQUENCES/personagens/" + os.path.basename(c))
            img = os.path.join(personagens.pasta_nicks(), personagens.nome_arquivo(n) + ".png")
            if os.path.isfile(img):
                z.write(img, "IMAGENS/personagens/" + os.path.basename(img))
        for c in sorted(_imagens_usadas(dados)):
            c = os.path.abspath(c)
            if c.lower().startswith(raiz_img.lower() + os.sep):
                z.write(c, "IMAGENS/" + os.path.relpath(c, raiz_img).replace("\\", "/"))
                n_img += 1
        z.writestr("LEIA.txt", "Configuracao exportada da Automacao Pico em %s.\r\n"
                   "No outro PC: botao Importar configuracao e escolha este arquivo.\r\n"
                   % time.strftime("%d/%m/%Y %H:%M"))
    return n_img, len(nomes)


def importar(origem):
    """Aplica o zip. Devolve um resumo (dict)."""
    from funcoes.definicoes import carregar_definicoes, gravar_definicoes
    base = _base()
    seq = os.path.dirname(os.path.abspath(config.FUNCOES_FILE))
    raiz_img = config.pastas_imagens()[0]
    with zipfile.ZipFile(origem) as z:
        nomes = z.namelist()
        if "SEQUENCES/funcoes.json" not in nomes:
            raise ValueError("este zip não é uma configuração exportada (falta funcoes.json)")
        for n in nomes:                                   # nada de caminhos estranhos
            if n.startswith("/") or ".." in n.replace("\\", "/").split("/"):
                raise ValueError("arquivo com caminho inválido no zip: %s" % n)
        # valida a configuracao antes de mexer em qualquer coisa
        tmp = os.path.join(seq, "funcoes_importando.json")
        with open(tmp, "wb") as f:
            f.write(z.read("SEQUENCES/funcoes.json"))
        try:
            novos = carregar_definicoes(tmp)
        finally:
            for c in (tmp, tmp + ".bak", tmp + ".antes_da_atualizacao.bak"):
                if os.path.isfile(c):
                    os.remove(c)
        backup = os.path.join(base, "BACKUPS", "antes_de_importar_" + time.strftime("%Y%m%d_%H%M%S"))
        os.makedirs(backup, exist_ok=True)
        if os.path.isdir(seq):
            shutil.copytree(seq, os.path.join(backup, "SEQUENCES"), dirs_exist_ok=True)
        resumo = {"backup": backup, "imagens_novas": 0, "imagens_mantidas": 0, "perfis": 0}
        for n in nomes:
            if n.endswith("/"):
                continue
            if n.startswith("IMAGENS/"):
                destino = os.path.join(raiz_img, *n.split("/")[1:])
                if os.path.exists(destino):
                    resumo["imagens_mantidas"] += 1
                    continue
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with open(destino, "wb") as f:
                    f.write(z.read(n))
                resumo["imagens_novas"] += 1
            elif n.startswith("SEQUENCES/personagens/"):
                destino = os.path.join(seq, "personagens", n.split("/")[-1])
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with open(destino, "wb") as f:
                    f.write(z.read(n))
                resumo["perfis"] += 1
    gravar_definicoes(novos)
    resumo["dados"] = novos
    return resumo
