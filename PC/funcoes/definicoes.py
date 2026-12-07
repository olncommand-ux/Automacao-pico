"""definicoes.py - le, valida, atualiza e grava o SEQUENCES/funcoes.json."""
import json
import re
import os
import shutil

import config
from vision import localizar

VERSAO = 21
_CAMPOS_REGIAO = ("left", "top", "width", "height")


class ConfigInvalida(Exception):
    pass


def _regiao_ok(r, pode_ser_nula=False):
    if r is None:
        return pode_ser_nula
    return isinstance(r, dict) and all(isinstance(r.get(k), int) for k in _CAMPOS_REGIAO)


# ---------------------------------------------------------------- atualizacao
def _migrar_para_teclas(d):
    """Formato antigo da funcao F7 (uma tecla com 'a_cada_s') -> tipo 'teclas'."""
    passos = d.get("passos")
    if d.get("tipo", "simples") == "simples" and d.get("a_cada_s") \
            and d.get("condicao") is None and isinstance(passos, list) \
            and len(passos) == 1 and isinstance(passos[0], dict) \
            and passos[0].get("command") == "key_press" \
            and isinstance(passos[0].get("key"), str):
        d["tipo"] = "teclas"
        d["duration_ms"] = passos[0].get("duration_ms", 30)
        d["itens"] = [{"tecla": passos[0]["key"], "a_cada_s": d["a_cada_s"], "ativa": True}]
        for chave in ("passos", "a_cada_s", "condicao", "intervalo_s"):
            d.pop(chave, None)


def _atualizar_para_v2(dados):
    """Reorganizacao das funcoes: as regras de desistir do alvo passam a
    pertencer ao Next Target. Preserva o que ja foi configurado e aplica os
    padroes novos so onde nada foi definido. Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 2:
        return False
    cb = dados.get("combate") if isinstance(dados.get("combate"), dict) else {}
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict):
            continue
        _migrar_para_teclas(d)
        if d.get("tipo") != "next_target":
            continue
        # limite de tempo de ataque: sai do bloco comum e vai para o Next Target
        d.setdefault("desistir_apos_s", cb.get("tempo_max_ataque_s", 0))
        # tentativas sem alvo: padrao 5 com F5 onde nada foi definido
        if not d.get("tentativas_sem_alvo"):
            d["tentativas_sem_alvo"] = 5
        d.setdefault("tecla_sem_alvo", "F5")
        d.setdefault("espera_sem_alvo_s", 1)
        # HP parado: reaproveita a configuracao antiga; padrao 6 s se a imagem existir
        antigo = cb.get("hp") if isinstance(cb.get("hp"), dict) else {}
        hp = {"apos_s": antigo.get("apos_s", 0),
              "imagem": antigo.get("imagem", "hp"),
              "regiao": antigo.get("regiao"),
              "confianca": antigo.get("confianca", 0.8)}
        if not hp["apos_s"] and localizar(hp["imagem"]) is not None:
            hp["apos_s"] = 6
        d.setdefault("hp_parado", hp)
    for chave in ("hp", "tempo_max_ataque_s", "alvo_sumiu_s"):
        cb.pop(chave, None)
    dados["versao"] = 2
    return True


def _atualizar_para_v3(dados):
    """Summon, Bufar e Recharge passam a ser listas de regras, cada regra com
    a sua imagem, regiao, semelhanca minima e tecla. Preserva tudo o que ja
    estava configurado. Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 3:
        return False
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict):
            continue
        tipo = d.get("tipo", "simples")
        passos = d.get("passos")
        c = d.get("condicao")
        if tipo == "buffs":
            d["regras"] = [{
                "nome": i.get("nome") or os.path.basename(i["imagem"]),
                "imagem": i["imagem"], "regiao": d.get("regiao"),
                "confianca": d.get("confianca", config.CONFIANCA),
                "quando": "ausente", "tecla": i["tecla"],
                "espera_s": d.get("espera_apos_s", 7), "ativa": True,
            } for i in d.get("itens", []) if isinstance(i, dict)]
            d.setdefault("checar_a_cada_s", 2)
            d.setdefault("espera_entre_s", 3)
            for chave in ("itens", "regiao", "confianca", "espera_apos_s"):
                d.pop(chave, None)
            d["tipo"] = "regras"
        elif tipo == "simples" and isinstance(c, dict) and isinstance(passos, list) \
                and len(passos) == 1 and isinstance(passos[0], dict) \
                and passos[0].get("command") == "key_press" \
                and isinstance(passos[0].get("key"), str):
            d["regras"] = [{
                "nome": os.path.basename(c["imagem"]), "imagem": c["imagem"],
                "regiao": c.get("regiao"),
                "confianca": c.get("confianca", config.CONFIANCA),
                "quando": c.get("quando", "ausente"), "tecla": passos[0]["key"],
                "espera_s": d.get("intervalo_s", 1), "ativa": True,
            }]
            d.setdefault("checar_a_cada_s", 1)
            d.setdefault("espera_entre_s", 0.3)
            for chave in ("condicao", "passos", "intervalo_s"):
                d.pop(chave, None)
            d["tipo"] = "regras"
    dados["versao"] = 3
    return True


def etapa_padrao(nome, tela):
    return {"nome": nome, "tela": tela, "x": 0, "y": 0, "botao": "RIGHT",
            "tecla": "", "vezes": 2, "pausa_s": 0.3, "tempo_s": 1, "ativa": True}


def _atualizar_para_v4(dados):
    """START/PAUSE geral, campo "so na tela" e a funcao Alternar telas.
    Nada do que ja estava configurado muda. Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 4:
        return False
    dados.setdefault("controle", {"tecla_start": "F12", "tecla_pause": "F11"})
    funcoes = dados.setdefault("funcoes", [])
    for d in funcoes:
        if isinstance(d, dict):
            d.setdefault("tela", "qualquer")
    if not any(isinstance(d, dict) and d.get("tipo") == "alternar" for d in funcoes):
        funcoes.append({"id": "alternar", "nome": "7. Alternar telas", "tipo": "alternar",
                        "etapas": [etapa_padrao("TELA 1", 1), etapa_padrao("TELA 2", 2)]})
    dados["versao"] = 4
    return True


def debuff_padrao():
    return {"id": "debuff", "nome": "3. DEBUFF", "tipo": "debuff", "tela": "qualquer",
            "espera_entre_s": 0.3, "limite_s": 8, "regras": []}


def _atualizar_para_v5(dados):
    """O Summon sai e entra o DEBUFF no lugar dele (a imagem do pet continua
    na pasta IMAGENS). Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 5:
        return False
    funcoes = dados.setdefault("funcoes", [])
    if not any(isinstance(d, dict) and d.get("tipo") == "debuff" for d in funcoes):
        posicao = next((i for i, d in enumerate(funcoes)
                        if isinstance(d, dict) and d.get("id") == "summon"), None)
        if posicao is None:
            posicao = min(2, len(funcoes))
        else:
            funcoes.pop(posicao)
        funcoes.insert(posicao, debuff_padrao())
    else:
        dados["funcoes"] = [d for d in funcoes
                            if not (isinstance(d, dict) and d.get("id") == "summon")]
    dados["versao"] = 5
    return True


def _atualizar_para_v6(dados):
    """HP parado passa a ser medido pela cor da barra (percentual), sem imagem.
    Mantem o tempo e a regiao. Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 6:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "next_target":
            hp = d.get("hp_parado") if isinstance(d.get("hp_parado"), dict) else {}
            regiao = hp.get("regiao")
            # sem regiao marcada a regra nao tem onde medir: fica desligada
            # (senao o Next Target nao ligaria depois da atualizacao)
            d["hp_parado"] = {"apos_s": hp.get("apos_s", 0) if regiao else 0,
                              "regiao": regiao, "cheio_pct": hp.get("cheio_pct", 98)}
    dados["versao"] = 6
    return True


def autoloot_padrao():
    return {"id": "autoloot", "nome": "Auto Loot", "tipo": "autoloot", "tela": "qualquer",
            "tecla": "F4", "vezes": 4, "intervalo_s": 0.3, "espera_depois_s": 0,
            "limite_s": 5}


def _atualizar_para_v7(dados):
    """Entra a funcao Auto Loot, logo depois do DEBUFF (ou do Atacar).
    Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 7:
        return False
    funcoes = dados.setdefault("funcoes", [])
    if not any(isinstance(d, dict) and d.get("tipo") == "autoloot" for d in funcoes):
        depois = [i for i, d in enumerate(funcoes) if isinstance(d, dict)
                  and d.get("tipo") in ("next_target", "atacar", "debuff")]
        funcoes.insert(max(depois) + 1 if depois else len(funcoes), autoloot_padrao())
    dados["versao"] = 7
    return True


def _atualizar_para_v8(dados):
    """Bufar: cada regra passa a confirmar o buff depois de apertar (nota
    >= 0,90 em ate 3 s; se falhar, tenta de novo em 3 s). O tempo de espera
    depois de confirmado continua o que estava. Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 8:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("id") == "bufar" and d.get("tipo") == "regras":
            for r in d.get("regras", []):
                if isinstance(r, dict) and "confirmar_min" not in r:
                    r.update({"confirmar_min": 0.9, "confirmar_em_s": 3, "espera_falha_s": 3})
    dados["versao"] = 8
    return True


def _atualizar_para_v9(dados):
    """O alvo passa a ser reconhecido pela barra de HP: modo "qualquer" (ataca
    qualquer alvo, menos os de nao atacar). A regiao da barra sai do HP parado
    e vai para o bloco do alvo. A lista de atacar fica guardada para o modo
    "so os da lista". Retorna True se alterou algo."""
    if dados.get("versao", 1) >= 9:
        return False
    cb = dados.get("combate")
    if isinstance(cb, dict):
        cb.setdefault("modo_alvo", "qualquer")
        if "regiao_hp" not in cb:
            cb["regiao_hp"] = None
            for d in dados.get("funcoes", []):
                if isinstance(d, dict) and d.get("tipo") == "next_target" \
                        and isinstance(d.get("hp_parado"), dict):
                    cb["regiao_hp"] = d["hp_parado"].pop("regiao", None) or cb["regiao_hp"]
    dados["versao"] = 9
    return True


def _atualizar_para_v10(dados):
    """Atacar passa a ter uma lista de teclas (cada uma com intervalo e
    "ativa"); a tecla e o intervalo de hoje viram o primeiro item."""
    if dados.get("versao", 1) >= 10:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "atacar" and not d.get("teclas"):
            d["teclas"] = [{"tecla": d.get("tecla", "F1"),
                            "a_cada_s": d.pop("intervalo_s", 1), "ativa": True}]
    dados["versao"] = 10
    return True


def _atualizar_para_v11(dados):
    """Bufar: comparacao entre buffs ligada, 2 leituras seguidas antes de agir,
    diagnostico desligado e a confirmacao depois de apertar desligada (os
    valores dela ficam guardados para religar no Ajustar)."""
    if dados.get("versao", 1) >= 11:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("id") == "bufar" and d.get("tipo") == "regras":
            d.setdefault("comparar_entre_regras", True)
            d.setdefault("leituras_antes_de_agir", 2)
            d.setdefault("diagnostico", False)
            for r in d.get("regras", []):
                if isinstance(r, dict) and float(r.get("confirmar_min") or 0) > 0:
                    r["confirmar_guardado"] = r["confirmar_min"]
                    r["confirmar_min"] = 0
    dados["versao"] = 11
    return True


def _atualizar_para_v12(dados):
    """O Recharge (por imagem) vira "Heal/Recharge": le o HP/MP do seu
    personagem e do grupo pela cor. As regras antigas por imagem ficam
    guardadas em 'regras_por_imagem_antigas'. O Bufar ganha prioridade sobre a
    rotina normal ('pausar_outras_s')."""
    if dados.get("versao", 1) >= 12:
        return False
    from .cura import cura_padrao
    assist = ""
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "alternar":
            assist = next((e.get("tecla") for e in d.get("etapas", [])
                           if isinstance(e, dict) and e.get("tecla")), "") or ""
    for i, d in enumerate(dados.get("funcoes", [])):
        if not isinstance(d, dict):
            continue
        if d.get("id") == "bufar" and d.get("tipo") == "regras":
            d.setdefault("pausar_outras_s", 1.5)
        if d.get("id") == "recharge" and d.get("tipo") == "regras":
            novo = cura_padrao()
            nome = d.get("nome") or novo["nome"]
            novo["nome"] = nome.replace("Recharge", "Heal/Recharge") \
                if "Recharge" in nome and "Heal" not in nome else nome
            novo["tela"] = d.get("tela", "qualquer")
            novo["tecla_assist"] = assist
            novo["regras_por_imagem_antigas"] = d.get("regras", [])
            dados["funcoes"][i] = novo
    if not any(isinstance(d, dict) and d.get("tipo") == "cura" for d in dados.get("funcoes", [])):
        novo = cura_padrao()
        if any(isinstance(d, dict) and d.get("id") == novo["id"] for d in dados.get("funcoes", [])):
            novo["id"] = "heal_recharge"
        novo["tecla_assist"] = assist
        dados["funcoes"].append(novo)
    dados["versao"] = 12
    return True


def _atualizar_para_v13(dados):
    """Nova funcao SPOIL (desligada ate configurar), logo antes do DEBUFF."""
    if dados.get("versao", 1) >= 13:
        return False
    from .spoil import spoil_padrao
    lista = dados.get("funcoes", [])
    # so entra onde existe o bloco de combate (configuracao com Next Target)
    if isinstance(dados.get("combate"), dict) and \
            not any(isinstance(d, dict) and d.get("tipo") == "spoil" for d in lista):
        novo = spoil_padrao()
        if any(isinstance(d, dict) and d.get("id") == novo["id"] for d in lista):
            novo["id"] = "spoil_auto"
        pos = next((i for i, d in enumerate(lista)
                    if isinstance(d, dict) and d.get("tipo") == "debuff"), len(lista))
        lista.insert(pos, novo)
    dados["versao"] = 13
    return True


def _atualizar_para_v14(dados):
    """Bufar ganha o bloco SONG (desligado ate marcar no Ajustar)."""
    if dados.get("versao", 1) >= 14:
        return False
    from .bufar import songs_padrao
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("id") == "bufar" and d.get("tipo") == "regras":
            d.setdefault("songs", songs_padrao())
    dados["versao"] = 14
    return True


def _atualizar_para_v15(dados):
    """Vigia (foco do jogo, morte, desconexao, alarmes) e opcoes do painel."""
    if dados.get("versao", 1) >= 15:
        return False
    from vigia import painel_padrao, vigia_padrao
    dados.setdefault("vigia", vigia_padrao())
    dados.setdefault("painel", painel_padrao())
    dados["versao"] = 15
    return True


def _atualizar_para_v16(dados):
    """END liga/pausa (uma tecla so), HOME abre o painel; mob morto pela
    caveira (nota 0,8) conferida pelo numero/barra do HP; auto-calibrar."""
    if dados.get("versao", 1) >= 16:
        return False
    c = dados.setdefault("controle", {})
    if c.get("tecla_start", "F12") == "F12" and c.get("tecla_pause", "F11") == "F11":
        c["tecla_start"], c["tecla_pause"] = "END", "END"
    c.setdefault("tecla_painel", "HOME")
    cb = dados.get("combate")
    if isinstance(cb, dict):
        if cb.get("imagem_morto") == "dead":
            cb["imagem_morto_antiga"] = "dead"
            cb["imagem_morto"] = "alvo/caveira"
        cb.setdefault("confianca_morto", 0.8)
    dados.setdefault("calibracao", {})
    dados["versao"] = 16
    return True


def _atualizar_para_v17(dados):
    """Nova funcao Assist (desligada, F12). Bufar: um buff por vez com 2 s
    entre eles e assist depois de cada buff. Songs: relanca so os que faltam
    (a partir de 1). DEBUFF: lista de mobs, confirmacao pelo chat e reaplicar."""
    if dados.get("versao", 1) >= 17:
        return False
    lista = dados.get("funcoes", [])
    if isinstance(dados.get("combate"), dict) and \
            not any(isinstance(d, dict) and d.get("tipo") == "assist" for d in lista):
        novo = {"id": "assist", "nome": "Assist", "tipo": "assist", "tela": "qualquer",
                "tecla": "F12", "intervalo_s": 0.5}
        if any(isinstance(d, dict) and d.get("id") == "assist" for d in lista):
            novo["id"] = "assist_auto"
        pos = next((i + 1 for i, d in enumerate(lista)
                    if isinstance(d, dict) and d.get("tipo") == "next_target"), 0)
        lista.insert(pos, novo)
    for d in lista:
        if not isinstance(d, dict):
            continue
        if d.get("id") == "bufar" and d.get("tipo") == "regras":
            d["espera_entre_s"] = 2
            d.setdefault("um_buff_por_vez", True)
            d.setdefault("assist_depois_do_buff", True)
            sg = d.get("songs")
            if isinstance(sg, dict):
                sg["minimo_faltando"] = 1
                sg.setdefault("so_os_que_faltam", True)
        if d.get("tipo") == "debuff":
            d.setdefault("regiao_mensagem", None)
            for r in d.get("regras", []):
                if isinstance(r, dict):
                    r.setdefault("alvos", [])
                    r.setdefault("mensagem_sucesso", "")
                    r.setdefault("tentativas", 2)
                    r.setdefault("reaplicar_s", 25)
    dados["versao"] = 17
    return True


def _atualizar_para_v18(dados):
    """Assist: confirmacao do alvo (0,8 s), HP parado (3 s), limite por alvo."""
    if dados.get("versao", 1) >= 18:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "assist":
            d.setdefault("confirmar_s", 0.8)
            d.setdefault("hp_parado_s", 3)
            d.setdefault("limite_s", 0)
    dados["versao"] = 18
    return True


def _atualizar_para_v19(dados):
    """Assist: sem alvo por 3 s, clique direito no nick do YourBro (grupo)."""
    if dados.get("versao", 1) >= 19:
        return False
    for d in dados.get("funcoes", []):
        if isinstance(d, dict) and d.get("tipo") == "assist":
            d.setdefault("clicar_membro", "YourBro")
            d.setdefault("clicar_apos_s", 3)
            d.setdefault("clicar_botao", "RIGHT")
    dados["versao"] = 19
    return True


def nome_sem_numero(nome):
    """'4. Bufar' -> 'Bufar' (o numero e colocado pela ordem no painel)."""
    return re.sub(r"^\s*\d+\s*[.)-]\s*", "", nome or "").strip()


def _atualizar_para_v20(dados):
    """SONG padronizado (VITA..VAMPIRE em F6..F11, lanca todos + confere 1 a 1 +
    3 tentativas), bloco Buffs OL, nomes sem numero (numeracao automatica) e
    'F7' -> 'Pressionar teclas'."""
    if dados.get("versao", 1) >= 20:
        return False
    from .bloco import bloco_ol_padrao, songs_padrao
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict):
            continue
        nome = nome_sem_numero(d.get("nome", ""))
        if d.get("tipo") == "teclas" and nome.upper() in ("F7", "APERTAR TECLAS"):
            nome = "Pressionar teclas"
        if nome:
            d["nome"] = nome
        if d.get("id") == "bufar":
            antigo = d.get("songs") or {}
            novo = songs_padrao()
            novo["regiao"] = antigo.get("regiao")
            for k in ("confianca", "intervalo_s", "duracao_s", "contador_s",
                      "minimo_entre_blocos_s", "leituras"):
                if k in antigo:
                    novo[k] = antigo[k]
            novo["ativo"] = bool(antigo.get("ativo", False))   # liga no Ajustar do Bufar
            d["songs"] = novo
            if not isinstance(d.get("bloco_ol"), dict):
                ol = bloco_ol_padrao()
                ol["regiao"] = dict(novo["regiao"]) if novo["regiao"] else None
                d["bloco_ol"] = ol
    dados["versao"] = 20
    return True


def _atualizar_para_v21(dados):
    """Nova funcao AOE (desligada), logo depois do Assist; usa a mesma tecla de
    assist e o mesmo membro do clique sem alvo do Assist."""
    if dados.get("versao", 1) >= 21:
        return False
    lista = dados.get("funcoes", [])
    if isinstance(dados.get("combate"), dict) and \
            not any(isinstance(d, dict) and d.get("tipo") == "aoe" for d in lista):
        from .aoe import skills_padrao
        assist = next((d for d in lista if isinstance(d, dict) and d.get("tipo") == "assist"), {})
        novo = {"id": "aoe", "nome": "AOE", "tipo": "aoe", "tela": "qualquer",
                "tecla": assist.get("tecla", "F12") or "F12",
                "intervalo_s": assist.get("intervalo_s", 1), "confirmar_s": 0.8,
                "hp_parado_s": 3, "espera_inicial_s": 0.5, "tempo_max_s": 5,
                "skills": skills_padrao(),
                "clicar_membro": assist.get("clicar_membro", "YourBro"),
                "clicar_apos_s": assist.get("clicar_apos_s", 3),
                "clicar_botao": assist.get("clicar_botao", "RIGHT")}
        if any(isinstance(d, dict) and d.get("id") == "aoe" for d in lista):
            novo["id"] = "aoe_auto"
        pos = next((i + 1 for i, d in enumerate(lista)
                    if isinstance(d, dict) and d.get("tipo") == "assist"), len(lista))
        lista.insert(pos, novo)
    dados["versao"] = 21
    return True


# ---------------------------------------------------------------- leitura
def carregar_definicoes(caminho=None):
    """Le e valida o arquivo de funcoes. Retorna o dicionario completo."""
    caminho = caminho or config.FUNCOES_FILE
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigInvalida("nao consegui ler %s: %s" % (caminho, e))
    funcoes = dados.get("funcoes") if isinstance(dados, dict) else None
    if not isinstance(funcoes, list) or not funcoes:
        raise ConfigInvalida("o arquivo deve ter uma lista 'funcoes'")

    mudou_v2 = _atualizar_para_v2(dados)
    mudou_v3 = _atualizar_para_v3(dados)
    mudou_v4 = _atualizar_para_v4(dados)
    mudou_v5 = _atualizar_para_v5(dados)
    mudou_v6 = _atualizar_para_v6(dados)
    mudou_v7 = _atualizar_para_v7(dados)
    mudou_v8 = _atualizar_para_v8(dados)
    mudou_v9 = _atualizar_para_v9(dados)
    mudou_v10 = _atualizar_para_v10(dados)
    mudou_v11 = _atualizar_para_v11(dados)
    mudou_v12 = _atualizar_para_v12(dados)
    mudou_v13 = _atualizar_para_v13(dados)
    mudou_v14 = _atualizar_para_v14(dados)
    mudou_v15 = _atualizar_para_v15(dados)
    mudou_v16 = _atualizar_para_v16(dados)
    mudou_v17 = _atualizar_para_v17(dados)
    mudou_v18 = _atualizar_para_v18(dados)
    mudou_v19 = _atualizar_para_v19(dados)
    mudou_v20 = _atualizar_para_v20(dados)
    mudou_v21 = _atualizar_para_v21(dados)
    funcoes = dados["funcoes"]
    if any((mudou_v2, mudou_v3, mudou_v4, mudou_v5, mudou_v6, mudou_v7, mudou_v8, mudou_v9,
            mudou_v10, mudou_v11, mudou_v12, mudou_v13, mudou_v14, mudou_v15, mudou_v16, mudou_v17,
            mudou_v18, mudou_v19, mudou_v20, mudou_v21)):
        copia = caminho + ".antes_da_atualizacao.bak"
        if not os.path.exists(copia):
            shutil.copyfile(caminho, copia)
        gravar_definicoes(dados, caminho, backup=False)

    vistos = set()
    for d in funcoes:
        if not isinstance(d, dict) or not d.get("id") or not d.get("nome"):
            raise ConfigInvalida("cada funcao precisa de 'id' e 'nome'")
        fid = d["id"]
        if fid in vistos:
            raise ConfigInvalida("id repetido: %s" % fid)
        vistos.add(fid)
        _migrar_para_teclas(d)
        tipo = d.get("tipo", "simples")
        if d.get("tela", "qualquer") not in ("qualquer", 1, 2, "1", "2", None):
            raise ConfigInvalida("%s: 'tela' deve ser qualquer, 1 ou 2" % fid)
        if tipo == "teclas":
            itens = d.get("itens")
            if not isinstance(itens, list) or not itens or not all(
                    isinstance(i, dict) and i.get("tecla") for i in itens):
                raise ConfigInvalida("%s: 'itens' precisa de pelo menos uma 'tecla'" % fid)
        elif tipo == "simples":
            if not isinstance(d.get("passos", []), list):
                raise ConfigInvalida("%s: 'passos' deve ser uma lista" % fid)
            c = d.get("condicao")
            if c is not None:
                if not isinstance(c, dict) or not c.get("imagem") \
                        or not _regiao_ok(c.get("regiao"), True):
                    raise ConfigInvalida(
                        "%s: 'condicao' precisa de 'imagem' e 'regiao' "
                        "(left, top, width, height) ou regiao null" % fid)
                if c.get("quando", "ausente") not in ("ausente", "presente"):
                    raise ConfigInvalida("%s: 'quando' deve ser ausente ou presente" % fid)
        elif tipo in ("regras", "debuff"):
            regras = d.get("regras")
            if not isinstance(regras, list):
                raise ConfigInvalida("%s: 'regras' deve ser uma lista" % fid)
            for r in regras:
                sem_imagem_ok = tipo == "debuff"       # debuff sem imagem = aplica sempre
                if not isinstance(r, dict) or not (r.get("imagem") or sem_imagem_ok) \
                        or not r.get("tecla") \
                        or not _regiao_ok(r.get("regiao"), True) \
                        or r.get("quando", "presente") not in ("ausente", "presente"):
                    raise ConfigInvalida(
                        "%s: cada regra precisa de 'imagem', 'tecla', 'regiao' "
                        "(ou null) e 'quando' presente/ausente" % fid)
            for chave in ("songs", "bloco_ol"):
                sg = d.get(chave)
                if sg is not None and (not isinstance(sg, dict)
                                       or not _regiao_ok(sg.get("regiao"), True)
                                       or not isinstance(sg.get("lista", []), list)):
                    raise ConfigInvalida("%s: '%s' precisa de 'regiao' (ou null) e 'lista'"
                                         % (fid, chave))
        elif tipo == "alternar":
            etapas = d.get("etapas")
            if not isinstance(etapas, list) or not all(
                    isinstance(e, dict) and isinstance(e.get("x", 0), int)
                    and isinstance(e.get("y", 0), int) for e in etapas):
                raise ConfigInvalida("%s: 'etapas' deve ser uma lista com x e y" % fid)
        elif tipo == "cura":
            from .cura import TIPOS
            regras = d.get("regras")
            if not isinstance(regras, list) or not all(
                    isinstance(r, dict) and r.get("tipo") in TIPOS for r in regras):
                raise ConfigInvalida("%s: cada regra precisa de 'tipo' (%s)"
                                     % (fid, ", ".join(TIPOS)))
            eu = d.get("eu") if isinstance(d.get("eu"), dict) else {}
            grupo = d.get("grupo") if isinstance(d.get("grupo"), dict) else {}
            if not (_regiao_ok(eu.get("regiao_hp"), True) and _regiao_ok(eu.get("regiao_mp"), True)
                    and _regiao_ok(grupo.get("regiao"), True)):
                raise ConfigInvalida("%s: região inválida (left, top, width, height)" % fid)
            if not isinstance(grupo.get("membros", []), list):
                raise ConfigInvalida("%s: 'membros' deve ser uma lista" % fid)
        elif tipo == "spoil":
            if not _regiao_ok(d.get("regiao_mensagem"), True) or \
                    not isinstance(d.get("alvos", []), list):
                raise ConfigInvalida("%s: 'regiao_mensagem' (ou null) e 'alvos' (lista)" % fid)
        elif tipo == "aoe":
            if not isinstance(d.get("skills", []), list):
                raise ConfigInvalida("%s: 'skills' deve ser uma lista" % fid)
        elif tipo not in ("next_target", "atacar", "autoloot", "assist"):
            raise ConfigInvalida("%s: tipo desconhecido '%s'" % (fid, tipo))
        if tipo in ("next_target", "atacar", "debuff", "autoloot", "spoil", "assist", "aoe"):
            if tipo != "debuff" and not d.get("tecla") and not d.get("teclas"):
                raise ConfigInvalida("%s: informe 'tecla'" % fid)
            cb = dados.get("combate")
            if not isinstance(cb, dict) or not _regiao_ok(cb.get("regiao")) \
                    or not cb.get("imagem_morto"):
                raise ConfigInvalida(
                    "bloco 'combate' precisa de 'regiao' e 'imagem_morto'")
    vg = dados.get("vigia")
    if vg is not None:
        dc = vg.get("dc") if isinstance(vg, dict) else None
        if not isinstance(vg, dict) or (dc is not None and (
                not isinstance(dc, dict) or not _regiao_ok(dc.get("regiao"), True)
                or not isinstance(dc.get("imagens", []), list))):
            raise ConfigInvalida("bloco 'vigia' inválido (dc: 'regiao' ou null, 'imagens' lista)")
    return dados


def gravar_definicoes(dados, caminho=None, backup=True):
    """Grava o funcoes.json (guardando a versao anterior em funcoes.json.bak)."""
    caminho = caminho or config.FUNCOES_FILE
    if backup and os.path.isfile(caminho):
        shutil.copyfile(caminho, caminho + ".bak")
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)
    os.replace(temporario, caminho)
    if os.path.abspath(caminho) == os.path.abspath(config.FUNCOES_FILE) and dados.get("personagem"):
        try:                                   # perfil do personagem em uso fica igual
            import personagens
            personagens.atualizar_em_uso(dados)
        except Exception:
            pass
