"""versao.py - versao da automacao (muda a cada pacote enviado).

O AutomacaoPico.exe guarda a versao com que foi gerado. Ao abrir, ele compara
com este arquivo na pasta PC: se forem diferentes, o exe esta desatualizado
(rode o gerar_executavel.bat ou o atualizar.bat)."""
VERSAO_APP = "2026.12.06.6"


def versao_da_pasta(base):
    """Versao escrita em PC\\versao.py ao lado do exe (ou None)."""
    import os
    import re
    try:
        with open(os.path.join(base, "PC", "versao.py"), encoding="utf-8") as f:
            m = re.search(r'VERSAO_APP\s*=\s*"([^"]+)"', f.read())
        return m.group(1) if m else None
    except OSError:
        return None


def exe_desatualizado(base, executavel):
    """Texto de aviso se o exe for de outra versao que a pasta PC, senao None."""
    if not executavel:
        return None
    pasta = versao_da_pasta(base)
    if pasta and pasta != VERSAO_APP:
        return ("ATENÇÃO: este AutomacaoPico.exe é da versão %s, mas a pasta PC é da versão %s. "
                "As correções novas NÃO estão rodando. Rode o gerar_executavel.bat."
                % (VERSAO_APP, pasta))
    return None
