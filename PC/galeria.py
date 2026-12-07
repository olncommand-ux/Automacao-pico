"""galeria.py - Galeria de imagens: o que esta em uso, sobrando ou faltando.

  inventario(dados)   cada imagem da pasta IMAGENS com a situacao:
                        "em uso"   - usada por alguma funcao (diz qual) ou pelo programa
                        "sem uso"  - nada usa (pode ir para IMAGENS\\_sem_uso)
                        "faltando" - cadastrada numa funcao mas o arquivo nao existe
                      e se o nome esta fora do padrao (maiusculas, espacos, acentos).
  mover_sem_uso()     move (nao apaga) as sem uso para IMAGENS\\_sem_uso\\<pasta>.
  padronizar(dados)   renomeia para minusculas/sem espaco e corrige o funcoes.json.

Uso pelo programa (sem estar no funcoes.json): ancoras do Auto-calibrar e as
pastas lidas inteiras (alvos, nao_atacar, spoil).
"""
import os
import re
import shutil
import unicodedata

import config
from vision import SEM_USO, localizar, nome_relativo

# chaves do funcoes.json que guardam UMA imagem / uma LISTA de imagens
CHAVES_IMAGEM = ("imagem", "nick", "imagem_morto", "imagem_sucesso", "mensagem_sucesso")
CHAVES_LISTA = ("alvos", "nao_atacar", "imagens")
EXTENSOES = (".png", ".jpg", ".jpeg", ".bmp")


def _onde(caminho_json, dados):
    """'funcoes[3].regras[0].imagem' -> nome amigavel ('Bufar: regra hawk')."""
    m = re.match(r"funcoes\[(\d+)\]", caminho_json)
    if m:
        try:
            d = dados["funcoes"][int(m.group(1))]
            return d.get("nome") or d.get("id") or caminho_json
        except (IndexError, KeyError, TypeError):
            return caminho_json
    return {"combate": "Next Target / alvo", "vigia": "Vigia"}.get(
        caminho_json.split(".")[0].split("[")[0], caminho_json)


def referencias(dados):
    """[(nome_no_json, onde, (objeto, chave, indice_ou_None))] de todas as imagens."""
    saida = []

    def andar(obj, caminho):
        if isinstance(obj, dict):
            for k, v in obj.items():
                cam = "%s.%s" % (caminho, k) if caminho else k
                if k in CHAVES_IMAGEM and isinstance(v, str) and v.strip():
                    saida.append((v.strip(), _onde(cam, dados), (obj, k, None)))
                elif k in CHAVES_LISTA and isinstance(v, list):
                    for i, n in enumerate(v):
                        if isinstance(n, str) and n.strip():
                            saida.append((n.strip(), _onde(cam, dados), (obj, k, i)))
                else:
                    andar(v, cam)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                andar(v, "%s[%d]" % (caminho, i))
    andar(dados, "")
    return saida


def _usadas_pelo_programa(dados):
    """{caminho_normalizado: motivo} das imagens usadas sem estar no funcoes.json."""
    import calibrar
    usadas = {}
    for janela, (nome, _) in calibrar.ANCORAS.items():
        c = localizar(nome)
        if c:
            usadas[_norm(c)] = "Auto-calibrar (âncora %s)" % janela
    cb = dados.get("combate") or {}
    pastas = [(cb.get("pasta_alvos", "alvos"), "Next Target (pasta de alvos)"),
              (cb.get("pasta_nao_atacar", "nao_atacar"), "Next Target (pasta de não atacar)")]
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "spoil":
            pastas.append((d.get("pasta_alvos", "spoil"), "SPOIL (pasta de alvos)"))
    for pasta, motivo in pastas:
        for raiz in config.pastas_imagens():
            dd = os.path.join(raiz, pasta)
            if os.path.isdir(dd):
                for f in os.listdir(dd):
                    if f.lower().endswith(EXTENSOES):
                        usadas.setdefault(_norm(os.path.join(dd, f)), motivo)
    return usadas


def _norm(c):
    return os.path.normcase(os.path.abspath(c))


def nome_padrao(arquivo):
    """'YourBro Nick.PNG' -> 'yourbro_nick.png' (minusculas, sem acento/espaco)."""
    base, ext = os.path.splitext(arquivo)
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode("ascii")
    base = re.sub(r"[^a-z0-9_\-]+", "_", base.lower()).strip("_") or "imagem"
    return base + ext.lower()


def arquivos():
    """[(caminho, nome_relativo)] de todas as imagens (fora de _sem_uso)."""
    saida = []
    for raiz in config.pastas_imagens():
        for d, subs, fs in os.walk(raiz):
            subs[:] = [s for s in subs if s != SEM_USO]
            for f in sorted(fs, key=str.lower):
                if f.lower().endswith(EXTENSOES):
                    c = os.path.join(d, f)
                    saida.append((c, nome_relativo(c)))
    return saida


def inventario(dados):
    refs = referencias(dados)
    por_arquivo = {}
    faltando = {}
    for nome, onde, _ in refs:
        c = localizar(nome)
        if c:
            por_arquivo.setdefault(_norm(c), set()).add(onde)
        else:
            faltando.setdefault(nome, set()).add(onde)
    programa = _usadas_pelo_programa(dados)
    itens = []
    for c, rel in arquivos():
        n = _norm(c)
        onde = sorted(por_arquivo.get(n, set()))
        if n in programa:
            onde.append(programa[n])
        arq = os.path.basename(c)
        itens.append({"nome": rel, "caminho": c, "status": "em uso" if onde else "sem uso",
                      "onde": onde, "fora_padrao": nome_padrao(arq) != arq})
    for nome, onde in sorted(faltando.items()):
        itens.append({"nome": nome, "caminho": None, "status": "faltando",
                      "onde": sorted(onde), "fora_padrao": False})
    return itens


def mover_sem_uso(itens, raiz=None):
    """Move as 'sem uso' para IMAGENS\\_sem_uso\\<mesma pasta>. Devolve quantas."""
    raiz = raiz or config.pastas_imagens()[0]
    n = 0
    for it in itens:
        if it["status"] != "sem uso" or not it["caminho"]:
            continue
        rel = os.path.relpath(it["caminho"], raiz)
        if rel.startswith(".."):
            continue
        destino = os.path.join(raiz, SEM_USO, rel)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        if os.path.exists(destino):
            b, e = os.path.splitext(destino)
            destino = "%s_%d%s" % (b, n, e)
        shutil.move(it["caminho"], destino)
        n += 1
    return n


def padronizar(dados, itens):
    """Renomeia os arquivos fora do padrao e corrige as referencias no 'dados'
    (que depois precisa ser gravado). Devolve [(antigo, novo)]."""
    refs = referencias(dados)
    feitos = []
    for it in itens:
        if not it["fora_padrao"] or not it["caminho"]:
            continue
        antigo = it["caminho"]
        pasta, arq = os.path.split(antigo)
        novo_arq = nome_padrao(arq)
        novo = os.path.join(pasta, novo_arq)
        if os.path.exists(novo) and _norm(novo) != _norm(antigo):
            continue                      # ja existe outra com esse nome: deixa como esta
        quem = [r for r in refs if localizar(r[0]) and _norm(localizar(r[0])) == _norm(antigo)]
        temp = antigo + ".renomeando"
        os.rename(antigo, temp)           # 2 passos: no Windows so mudar maiuscula falha as vezes
        os.rename(temp, novo)
        novo_base = os.path.splitext(novo_arq)[0]
        for nome, _, (obj, chave, i) in quem:
            pref = nome.replace("\\", "/").rsplit("/", 1)[0] + "/" if "/" in nome else ""
            valor = pref + novo_base
            if i is None:
                obj[chave] = valor
            else:
                obj[chave][i] = valor
        feitos.append((antigo, novo))
    return feitos
