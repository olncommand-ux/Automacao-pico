"""perfis.py - um perfil por computador (jocar, atkme, notebook...).

O perfil guarda SO o que depende da tela daquele computador: regioes,
posicoes de clique e as posicoes do auto-calibrar. Funcoes, teclas e regras
sao as mesmas para todos.

Arquivo: SEQUENCES\\perfis.json
    {"perfis": {"jocar": {...regioes...}}, "pcs": {"NOME-DO-PC": "jocar"}}
Ao abrir, o programa usa o perfil ligado a este computador. Toda vez que as
regioes mudam (Ajustar, auto-calibrar, auto-correcao) o perfil e atualizado.
"""
import copy
import json
import os
import platform

import config

ARQUIVO = os.path.join(os.path.dirname(config.FUNCOES_FILE), "perfis.json")


def arquivo():
    return os.path.join(os.path.dirname(config.FUNCOES_FILE), "perfis.json")


def nome_do_pc():
    return (os.environ.get("COMPUTERNAME") or platform.node() or "este-pc").strip()


def ler():
    try:
        with open(arquivo(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("perfis", {})
            d.setdefault("pcs", {})
            return d
    except (OSError, ValueError):
        pass
    return {"perfis": {}, "pcs": {}}


def gravar(d):
    os.makedirs(os.path.dirname(arquivo()), exist_ok=True)
    tmp = arquivo() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, arquivo())


def perfil_do_pc(d=None):
    d = d or ler()
    return d["pcs"].get(nome_do_pc())


# ---------------- o que entra no perfil ----------------
def _campos(dados):
    """[(chave, dicionario_pai, campo)] de tudo que depende da tela."""
    saida = []
    cb = dados.get("combate")
    if isinstance(cb, dict):
        for k in ("regiao", "regiao_hp"):
            saida.append(("combate." + k, cb, k))
    saida.append(("calibracao", dados, "calibracao"))
    vg = (dados.get("vigia") or {}).get("dc")
    if isinstance(vg, dict):
        saida.append(("vigia.dc.regiao", vg, "regiao"))
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict):
            continue
        fid = d.get("id")
        if "regiao_mensagem" in d:
            saida.append((fid + ".regiao_mensagem", d, "regiao_mensagem"))
        if isinstance(d.get("eu"), dict):
            for k in ("regiao_hp", "regiao_mp"):
                saida.append(("%s.eu.%s" % (fid, k), d["eu"], k))
        if isinstance(d.get("grupo"), dict):
            for k in ("regiao", "desenho"):
                saida.append(("%s.grupo.%s" % (fid, k), d["grupo"], k))
        if isinstance(d.get("songs"), dict):
            saida.append((fid + ".songs.regiao", d["songs"], "regiao"))
        if isinstance(d.get("bloco_ol"), dict):
            saida.append((fid + ".bloco_ol.regiao", d["bloco_ol"], "regiao"))
        for i, r in enumerate(d.get("regras", []) or []):
            if isinstance(r, dict):
                saida.append(("%s.regras.%d.regiao" % (fid, i), r, "regiao"))
                if "clicar" in r:
                    saida.append(("%s.regras.%d.clicar" % (fid, i), r, "clicar"))
        for i, e in enumerate(d.get("etapas", []) or []):
            if isinstance(e, dict):
                for k in ("x", "y"):
                    saida.append(("%s.etapas.%d.%s" % (fid, i, k), e, k))
    return saida


def coletar(dados):
    return {chave: copy.deepcopy(pai.get(campo)) for chave, pai, campo in _campos(dados)}


def aplicar_valores(dados, valores):
    """Grava os valores do perfil em 'dados'. Devolve quantos mudaram."""
    mudou = 0
    for chave, pai, campo in _campos(dados):
        if chave in valores and pai.get(campo) != valores[chave]:
            pai[campo] = copy.deepcopy(valores[chave])
            mudou += 1
    return mudou


# ---------------- operacoes usadas pelo painel ----------------
def aplicar_do_pc(dados):
    """Na abertura: aplica o perfil deste computador. Devolve (nome, mudancas)."""
    d = ler()
    nome = d["pcs"].get(nome_do_pc())
    if not nome or nome not in d["perfis"]:
        return None, 0
    return nome, aplicar_valores(dados, d["perfis"][nome])


def guardar(dados, nome=None):
    """Guarda as regioes atuais no perfil deste PC (cria com o nome do PC)."""
    d = ler()
    nome = nome or d["pcs"].get(nome_do_pc()) or nome_do_pc()
    d["perfis"][nome] = coletar(dados)
    d["pcs"][nome_do_pc()] = nome
    gravar(d)
    return nome


def usar(dados, nome):
    """Liga este PC ao perfil 'nome' e aplica as regioes dele."""
    d = ler()
    if nome not in d["perfis"]:
        raise KeyError(nome)
    d["pcs"][nome_do_pc()] = nome
    gravar(d)
    return aplicar_valores(dados, d["perfis"][nome])


def excluir(nome):
    d = ler()
    d["perfis"].pop(nome, None)
    d["pcs"] = {pc: p for pc, p in d["pcs"].items() if p != nome}
    gravar(d)
