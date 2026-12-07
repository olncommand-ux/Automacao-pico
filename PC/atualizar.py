"""atualizar.py - aplica uma atualizacao (PC_atualizacao*.zip) sem mexer nas
suas configuracoes. Use pelos arquivos atualizar.bat / voltar_backup.bat.

O que faz:
  1. acha o PC_atualizacao*.zip mais novo na pasta do projeto;
  2. faz backup da pasta PC (e do funcoes.json) em BACKUPS\\<data_hora>;
  3. aplica: PC, PICO e documentos sao substituidos; IMAGENS so ganha
     arquivos NOVOS (as suas imagens nunca sao sobrescritas); SEQUENCES
     (suas funcoes) e LOGS nunca sao tocados;
  4. guarda o zip usado dentro do backup (assim ele nao e aplicado de novo).

    python PC\\atualizar.py            -> atualiza
    python PC\\atualizar.py --voltar   -> volta a pasta PC do ultimo backup
"""
import glob
import os
import shutil
import subprocess
import sys
import time
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUPS = os.path.join(BASE, "BACKUPS")
NUNCA = ("SEQUENCES/", "LOGS/", "BACKUPS/")
SO_NOVOS = ("IMAGENS/",)


def _pausa(msg="Aperte ENTER para sair..."):
    try:
        input(msg)
    except EOFError:
        pass


def _perguntar(msg):
    try:
        return input(msg).strip().upper().startswith("S")
    except EOFError:
        return False


def achar_zip(base=BASE):
    zips = [z for z in glob.glob(os.path.join(base, "PC_atualizacao*.zip")) if os.path.isfile(z)]
    return max(zips, key=os.path.getmtime) if zips else None


def _membros(zf):
    """Nomes dentro do zip, aceitando zip com uma pasta-raiz a mais
    (ex.: AUTOMACAO_PICO/PC/main.py)."""
    nomes = [n.replace("\\", "/") for n in zf.namelist()]
    prefixo = ""
    if not any(n.startswith("PC/") for n in nomes):
        candidatos = {n.split("/", 1)[0] + "/" for n in nomes if "/PC/" in n}
        if len(candidatos) == 1:
            prefixo = candidatos.pop()
    return nomes, prefixo


def aplicar(zip_path, base=BASE, agora=None, saida=print):
    """Aplica o zip. Devolve (pasta do backup, novos, alterados, ignorados)."""
    carimbo = time.strftime("%Y%m%d_%H%M%S", time.localtime(agora))
    destino_bkp = os.path.join(base, "BACKUPS", carimbo)
    with zipfile.ZipFile(zip_path) as zf:
        nomes, prefixo = _membros(zf)
        if not any(n == prefixo + "PC/main.py" for n in nomes):
            raise ValueError("este zip não parece uma atualização (não tem PC/main.py)")
        # 1. backup
        os.makedirs(destino_bkp, exist_ok=True)
        pc = os.path.join(base, "PC")
        if os.path.isdir(pc):
            shutil.copytree(pc, os.path.join(destino_bkp, "PC"),
                            ignore=shutil.ignore_patterns("__pycache__"))
        fj = os.path.join(base, "SEQUENCES", "funcoes.json")
        if os.path.isfile(fj):
            shutil.copy2(fj, os.path.join(destino_bkp, "funcoes.json"))
        saida("Backup criado em BACKUPS\\%s" % carimbo)
        # 2. aplica
        novos, alterados, ignorados = [], [], []
        for original, nome in zip(zf.namelist(), nomes):
            if not nome.startswith(prefixo):
                continue
            rel = nome[len(prefixo):]
            if not rel or rel.endswith("/") or "__pycache__" in rel:
                continue
            if rel.startswith(NUNCA):
                ignorados.append(rel)
                continue
            alvo = os.path.join(base, *rel.split("/"))
            existe = os.path.isfile(alvo)
            if rel.startswith(SO_NOVOS) and existe:
                ignorados.append(rel)        # sua imagem fica como esta
                continue
            dados = zf.read(original)
            if existe:
                with open(alvo, "rb") as f:
                    if f.read() == dados:
                        continue
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with open(alvo, "wb") as f:
                f.write(dados)
            (alterados if existe else novos).append(rel)
    # 3. guarda o zip usado (e os mais antigos que ainda estiverem na pasta,
    #    para um zip velho nao ser aplicado depois por engano)
    usado_em = os.path.getmtime(zip_path)
    for z in glob.glob(os.path.join(base, "PC_atualizacao*.zip")):
        if z == zip_path or os.path.getmtime(z) <= usado_em:
            try:
                shutil.move(z, os.path.join(destino_bkp, os.path.basename(z)))
            except OSError:
                pass
    return destino_bkp, novos, alterados, ignorados


def voltar(base=BASE, saida=print, escolher=None):
    pastas = sorted(p for p in glob.glob(os.path.join(base, "BACKUPS", "*"))
                    if os.path.isdir(os.path.join(p, "PC")))
    if not pastas:
        saida("Nenhum backup encontrado em BACKUPS.")
        return None
    escolhida = escolher(pastas) if escolher else pastas[-1]
    if escolhida is None:
        return None
    pc = os.path.join(base, "PC")
    carimbo = time.strftime("%Y%m%d_%H%M%S")
    guarda = os.path.join(base, "BACKUPS", carimbo + "_antes_de_voltar")
    os.makedirs(guarda, exist_ok=True)
    if os.path.isdir(pc):
        shutil.copytree(pc, os.path.join(guarda, "PC"), ignore=shutil.ignore_patterns("__pycache__"))
        for raiz, _, arquivos in os.walk(pc):
            for a in arquivos:
                try:
                    os.remove(os.path.join(raiz, a))
                except OSError:
                    pass
    shutil.copytree(os.path.join(escolhida, "PC"), pc, dirs_exist_ok=True)
    saida("Pasta PC restaurada de BACKUPS\\%s (a versão atual ficou em BACKUPS\\%s)"
          % (os.path.basename(escolhida), os.path.basename(guarda)))
    return escolhida


def _escolher_no_terminal(pastas):
    print("\nBackups disponíveis:")
    for i, p in enumerate(pastas, 1):
        print("  %d) %s" % (i, os.path.basename(p)))
    try:
        r = input("Número do backup (ENTER = o mais recente %d): " % len(pastas)).strip()
    except EOFError:
        r = ""
    if not r:
        return pastas[-1]
    try:
        return pastas[int(r) - 1]
    except (ValueError, IndexError):
        print("Número inválido.")
        return None


def main():
    print("=" * 60)
    if "--voltar" in sys.argv:
        print(" VOLTAR UM BACKUP DA PASTA PC")
        print("=" * 60)
        print("Feche o painel da automação antes de continuar.")
        escolhida = voltar(escolher=_escolher_no_terminal)
        if escolhida and os.path.isfile(os.path.join(escolhida, "funcoes.json")) and \
                _perguntar("Voltar também o funcoes.json desse backup? (S/N): "):
            shutil.copy2(os.path.join(escolhida, "funcoes.json"),
                         os.path.join(BASE, "SEQUENCES", "funcoes.json"))
            print("funcoes.json restaurado.")
        _pausa()
        return
    print(" ATUALIZADOR - AUTOMACAO_PICO")
    print("=" * 60)
    z = achar_zip()
    if not z:
        print("Não achei nenhum PC_atualizacao*.zip nesta pasta:\n  %s" % BASE)
        print("Salve o zip que o Claude mandou aqui e rode de novo.")
        _pausa()
        return
    print("Atualização encontrada: %s" % os.path.basename(z))
    print("Feche o painel da automação (main.py / AutomacaoPico.exe) antes de continuar.")
    _pausa("Aperte ENTER para atualizar (ou feche esta janela para cancelar)...")
    try:
        bkp, novos, alterados, ignorados = aplicar(z)
    except (ValueError, zipfile.BadZipFile, OSError) as e:
        print("\nERRO: %s" % e)
        print("Nada foi perdido. Se o erro for de arquivo em uso, feche o painel e tente de novo.")
        _pausa()
        return
    print("\nArquivos novos: %d" % len(novos))
    for n in novos[:40]:
        print("   + " + n)
    print("Arquivos atualizados: %d" % len(alterados))
    for n in alterados[:40]:
        print("   * " + n)
    preservados = [n for n in ignorados if n.startswith("IMAGENS/")]
    if preservados:
        print("Imagens suas preservadas (não sobrescritas): %d" % len(preservados))
    print("\nSuas funções (SEQUENCES) e LOGS não foram tocados.")
    print("Se algo der errado: voltar_backup.bat")
    bat = os.path.join(BASE, "gerar_executavel.bat")
    exe = os.path.join(BASE, "AutomacaoPico.exe")
    if os.path.isfile(bat) and os.path.isfile(exe):
        # o exe NAO le a pasta PC: sem regerar, as correcoes nao rodam nele
        print("\nVocê usa o AutomacaoPico.exe: gerando o executável novo agora")
        print("(leva 1 a 2 minutos; sem isso o exe continua com a versão antiga)...")
        subprocess.call(["cmd", "/c", bat], cwd=BASE)
        return
    if os.path.isfile(bat) and _perguntar("\nGerar o executável (AutomacaoPico.exe) também? (S/N): "):
        subprocess.call(["cmd", "/c", bat], cwd=BASE)
        return
    _pausa()


if __name__ == "__main__":
    main()
