"""estatisticas.py - contadores da sessao, mostrados no painel.

Qualquer parte do programa chama  estatisticas.somar("mobs")  e o painel le
com  estatisticas.resumo(). Nada e gravado em arquivo: cada vez que o programa
abre (ou no botao "Zerar") comeca do zero.
"""
import threading
import time

ROTULOS = (                       # ordem e nomes mostrados no painel
    ("mobs", "Mobs mortos"),
    ("spoil_tentativas", "Spoil (tentativas)"),
    ("spoil_ok", "Spoil OK"),
    ("sweep", "Sweeps"),
    ("heal", "Heals"),
    ("heal_grupo", "Heals em grupo"),
    ("recharge", "Recharges"),
    ("ressurreicao", "Ressurreições"),
    ("songs", "Blocos de song"),
    ("buffs", "Buffs"),
    ("loot", "Auto Loot"),
    ("mortes", "Suas mortes"),
    ("membro_morreu", "Mortes no grupo"),
    ("dc", "Desconexões"),
)

_trava = threading.Lock()
_contas = {}
_ligado_s = 0.0                  # tempo com START ligado
_ligado_desde = None


def somar(chave, n=1):
    with _trava:
        _contas[chave] = _contas.get(chave, 0) + n


def valor(chave):
    with _trava:
        return _contas.get(chave, 0)


def marcar_rodando(rodando):
    """Chamado pelo painel: conta o tempo so enquanto o START esta ligado."""
    global _ligado_s, _ligado_desde
    with _trava:
        agora = time.monotonic()
        if rodando and _ligado_desde is None:
            _ligado_desde = agora
        elif not rodando and _ligado_desde is not None:
            _ligado_s += agora - _ligado_desde
            _ligado_desde = None


def tempo_ligado():
    with _trava:
        extra = time.monotonic() - _ligado_desde if _ligado_desde is not None else 0.0
        return _ligado_s + extra


def zerar():
    global _ligado_s, _ligado_desde
    with _trava:
        _contas.clear()
        _ligado_s = 0.0
        _ligado_desde = time.monotonic() if _ligado_desde is not None else None


def formatar_tempo(segundos):
    s = int(segundos)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


def resumo():
    """Lista de (rotulo, texto) para o painel."""
    t = tempo_ligado()
    with _trava:
        contas = dict(_contas)
    horas = t / 3600.0
    mobs = contas.get("mobs", 0)
    linhas = [("Tempo ligado", formatar_tempo(t)),
              ("Mobs por hora", "%.0f" % (mobs / horas) if horas >= 1 / 60 else "-")]
    for chave, rotulo in ROTULOS:
        v = contas.get(chave, 0)
        if chave == "spoil_ok":
            tent = contas.get("spoil_tentativas", 0)
            texto = "%d (%.0f%%)" % (v, 100.0 * v / tent) if tent else str(v)
        else:
            texto = str(v)
        linhas.append((rotulo, texto))
    return linhas
