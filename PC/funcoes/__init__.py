"""funcoes - uma funcao de automacao por arquivo.

    (o numero de cada funcao no painel vem da ordem no funcoes.json)
    next_target.py   Next Target     (procura e decide sobre o alvo)
    assist.py        Assist          (pega o alvo de outro personagem pela tecla de assist)
    aoe.py           AOE             (segue o lider pelo assist e solta skills de area no mob dele)
    atacar.py        Atacar          (tecla de ataque enquanto ha alvo valido)
    spoil.py         SPOIL           (spoil em cada alvo novo da lista; Sweep apos a morte)
    debuff.py        DEBUFF          (regras aplicadas a cada alvo novo, antes do ataque)
    autoloot.py      Auto Loot       (tecla de loot quando o alvo morre, antes do proximo)
    bufar.py         Bufar           (buffs ausentes + blocos SONG / Buffs OL - bloco.py)
    cura.py          Heal/Recharge   (HP/MP do grupo e seu, pela cor -> cura)
    teclas.py        Pressionar teclas (teclas repetidas em loop)
    alternar.py      Alternar telas  (clica em cada janela e aperta a assist)

    alvo.py          estado do alvo, compartilhado por Next Target e Atacar
    regras.py        lista de regras imagem/regiao/semelhanca/tecla
                     (base de Summon, Bufar e Recharge)
    simples.py       funcao generica "imagem -> sequencia de passos"
    base.py          o que toda funcao tem em comum (thread, ON/OFF, erros)
    definicoes.py    leitura, validacao e gravacao do funcoes.json
"""
from .alternar import AlternarTelas
from .alvo import EstadoAlvo
from .atacar import Atacar
from .autoloot import AutoLoot
from .bufar import Bufar
from .cura import Cura
from .debuff import Debuff
from .definicoes import ConfigInvalida, carregar_definicoes, gravar_definicoes, nome_sem_numero
from .next_target import NextTarget
from .recharge import Recharge
from .regras import FuncaoRegras
from .spoil import Spoil
from .aoe import AOE
from .assist import Assist
from .simples import FuncaoSimples
from .teclas import RepetirTeclas

_REGRAS_POR_ID = {"bufar": Bufar, "recharge": Recharge}


def criar_funcoes(dados, controller, visao, avisar):
    """Cria um objeto por funcao definida no funcoes.json, na ordem do arquivo."""
    alvo = None
    if isinstance(dados.get("combate"), dict):
        alvo = EstadoAlvo(dados["combate"], visao, avisar)
        # nicks do grupo (Heal/Recharge): alvo com esse nome nao e atacado
        for d in dados.get("funcoes", []):
            if isinstance(d, dict) and d.get("tipo") == "cura":
                alvo.grupo = d.get("grupo") or {}
                alvo.aliados = [m["nick"] for m in (d.get("grupo") or {}).get("membros", [])
                                if isinstance(m, dict) and m.get("nick")]
    funcoes = []
    for d in dados["funcoes"]:
        tipo = d.get("tipo", "simples")
        if tipo == "next_target":
            funcoes.append(NextTarget(d, controller, visao, avisar, alvo))
        elif tipo == "atacar":
            funcoes.append(Atacar(d, controller, visao, avisar, alvo))
        elif tipo in ("assist", "aoe"):
            f = (AOE if tipo == "aoe" else Assist)(d, controller, visao, avisar, alvo)
            f.grupo = getattr(alvo, "grupo", {}) or {}
            funcoes.append(f)
        elif tipo == "spoil":
            funcoes.append(Spoil(d, controller, visao, avisar, alvo))
        elif tipo == "debuff":
            funcoes.append(Debuff(d, controller, visao, avisar, alvo))
        elif tipo == "autoloot":
            funcoes.append(AutoLoot(d, controller, visao, avisar, alvo))
        elif tipo == "regras":
            classe = _REGRAS_POR_ID.get(d["id"], FuncaoRegras)
            funcoes.append(classe(d, controller, visao, avisar))
        elif tipo == "cura":
            funcoes.append(Cura(d, controller, visao, avisar))
        elif tipo == "teclas":
            funcoes.append(RepetirTeclas(d, controller, visao, avisar))
        elif tipo == "alternar":
            funcoes.append(AlternarTelas(d, controller, visao, avisar))
        else:
            funcoes.append(FuncaoSimples(d, controller, visao, avisar))
    # numeracao automatica pela ordem do painel (1, 2, 3...): o funcoes.json guarda
    # o nome sem numero, entao nunca desalinha ao incluir/tirar uma funcao
    for i, f in enumerate(funcoes, 1):
        f.nome = "%d. %s" % (i, nome_sem_numero(f.nome))
    return funcoes
