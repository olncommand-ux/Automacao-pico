"""ferramentas.py - botoes de ferramenta do painel:
    Auto-calibrar    acha as janelas do jogo e preenche as regioes
    Mostrar regioes  desenha por cima do jogo todas as regioes configuradas
    Checagem geral   testa tudo e mostra uma lista verde/vermelha
    Perfil           escolhe/guarda o perfil (regioes) deste computador
    Diagnostico      (ou tecla SCROLL LOCK) salva print + regioes + estado em LOGS/diagnostico
    Medir confianca  mede as notas dos buffs/songs presentes e ausentes e sugere o minimo
    Galeria          todas as imagens com miniatura: em uso / sem uso / faltando
"""
import os
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog

import calibrar
import perfis
from funcoes import ConfigInvalida, gravar_definicoes
from vision import VisaoIndisponivel, localizar

CORES = ("#2ecc71", "#3498db", "#f1c40f", "#e67e22", "#e74c3c", "#9b59b6", "#1abc9c",
         "#ff6bcb", "#95a5a6", "#ffffff")
TRANSPARENTE = "#010203"


def _esconder(painel):
    janelas = [painel.root]
    if painel.editor is not None:
        try:
            if painel.editor.winfo_exists():
                janelas.append(painel.editor)
        except tk.TclError:
            pass
    for j in janelas:
        j.withdraw()
    return janelas


def _mostrar(janelas):
    for j in janelas:
        try:
            j.deiconify()
        except tk.TclError:
            pass


# ------------------------------------------------------------ mostrar regioes
def mostrar_regioes(painel, regioes=None, segundos=8, titulo="", ao_fechar=None):
    """Desenha as regioes por cima da tela. Fecha com clique, ESC ou sozinho."""
    regioes = calibrar.todas_as_regioes(painel.dados) if regioes is None else regioes
    if not regioes:
        messagebox.showinfo("Mostrar regiões", "Nenhuma região configurada ainda.\n"
                            "Use Auto-calibrar.", parent=painel.root)
        if ao_fechar:
            ao_fechar()
        return
    janelas = _esconder(painel)
    ov = tk.Toplevel(painel.root)
    ov.overrideredirect(True)
    larg, alt = ov.winfo_screenwidth(), ov.winfo_screenheight()
    ov.geometry("%dx%d+0+0" % (larg, alt))
    ov.attributes("-topmost", True)
    if sys.platform == "win32":
        ov.configure(bg=TRANSPARENTE)
        ov.attributes("-transparentcolor", TRANSPARENTE)
        fundo = TRANSPARENTE
    else:
        ov.attributes("-alpha", 0.6)
        fundo = "black"
    tela = tk.Canvas(ov, width=larg, height=alt, bg=fundo, highlightthickness=0)
    tela.pack()
    for i, (nome, r) in enumerate(regioes):
        cor = CORES[i % len(CORES)]
        x0, y0 = r["left"], r["top"]
        x1, y1 = x0 + r["width"], y0 + r["height"]
        tela.create_rectangle(x0, y0, x1, y1, outline=cor, width=2)
        ty = y0 - 16 if y0 >= 18 else y1 + 2
        t = tela.create_text(x0 + 3, ty, text=nome, anchor="nw", fill="black",
                             font=("Segoe UI", 9, "bold"))
        caixa = tela.bbox(t)
        tela.create_rectangle(caixa[0] - 3, caixa[1] - 1, caixa[2] + 3, caixa[3] + 1,
                              fill=cor, outline=cor)
        tela.tag_raise(t)
    aviso = titulo or "Regiões configuradas - clique ou ESC para fechar (fecha sozinho em %d s)" % segundos
    t = tela.create_text(larg // 2, alt - 60, text=aviso, fill="white",
                         font=("Segoe UI", 12, "bold"))
    caixa = tela.bbox(t)
    tela.create_rectangle(caixa[0] - 10, caixa[1] - 6, caixa[2] + 10, caixa[3] + 6,
                          fill="#202020", outline="#202020")
    tela.tag_raise(t)
    feito = [False]

    def fechar(_e=None):
        if feito[0]:
            return
        feito[0] = True
        try:
            ov.destroy()
        except tk.TclError:
            pass
        _mostrar(janelas)
        if ao_fechar:
            ao_fechar()
    ov.bind("<Button-1>", fechar)
    ov.bind("<Escape>", fechar)
    ov.focus_force()
    ov.after(int(segundos * 1000), fechar)


# ------------------------------------------------------------ auto-calibrar
def auto_calibrar(painel):
    faltam = [j for j in calibrar.JANELAS if not localizar(calibrar.ANCORAS[j][0])]
    if len(faltam) == len(calibrar.JANELAS):
        messagebox.showerror("Auto-calibrar", "As imagens de âncora (IMAGENS\\ancoras) não "
                             "foram encontradas.", parent=painel.root)
        return
    if not messagebox.askokcancel("Auto-calibrar", (
            "Deixe o jogo aberto na frente, com:\n"
            "  • a janela de status (seu HP/MP) visível;\n"
            "  • de preferência um ALVO selecionado (para achar a janela do alvo);\n"
            "  • a janela do grupo e o chat visíveis.\n\n"
            "O painel some por um instante e a tela é lida. Continuar?"), parent=painel.root):
        return
    janelas = _esconder(painel)

    def medir():
        achados, erro = {}, None
        try:
            foto = painel.visao.capturar(None)
            achados = calibrar.Calibrador(painel.visao).calibrar(foto)
            tela = (foto.shape[1], foto.shape[0])
        except VisaoIndisponivel as e:
            erro, tela = str(e), (1920, 1080)
        _mostrar(janelas)
        if erro:
            messagebox.showerror("Auto-calibrar", erro, parent=painel.root)
            return
        if not achados:
            messagebox.showerror("Auto-calibrar", "Não achei nenhuma janela do jogo na tela.\n"
                                 "O jogo estava na frente?", parent=painel.root)
            return
        previa = []
        for j, (x, y, _) in achados.items():
            for nome, r in calibrar.Calibrador.regioes(j, (x, y), tela).items():
                previa.append(("%s: %s" % (calibrar.NOMES[j], nome), r))

        def confirmar():
            linhas = ["✔ %s (%.2f)" % (calibrar.NOMES[j], achados[j][2]) for j in achados]
            linhas += ["✘ %s - não achada%s" % (calibrar.NOMES[j],
                       " (selecione um alvo e calibre de novo)" if j == "alvo" else "")
                       for j in calibrar.JANELAS if j not in achados]
            if not messagebox.askyesno("Auto-calibrar", "\n".join(linhas) +
                                       "\n\nAs regiões estavam no lugar certo? Gravar?\n"
                                       "(as funções voltam para OFF)", parent=painel.root):
                return
            feito = calibrar.aplicar(painel.dados, achados, tela)
            try:
                gravar_definicoes(painel.dados)
            except (ConfigInvalida, OSError) as e:
                messagebox.showerror("Auto-calibrar", str(e), parent=painel.root)
                return
            perfis.guardar(painel.dados)
            painel.recarregar("Auto-calibrar: " + ", ".join(feito))
            _calibrar_desenho_grupo(painel)
        mostrar_regioes(painel, previa, segundos=6,
                        titulo="Prévia do auto-calibrar - confira e clique para continuar",
                        ao_fechar=confirmar)
    painel.root.after(400, medir)


def _calibrar_desenho_grupo(painel):
    """Se ha membros com nick e o desenho das barras do grupo ainda nao foi
    medido, mede agora (precisa de alguem do grupo na janela)."""
    cura = calibrar._funcao(painel.dados, "cura") or {}
    grupo = cura.get("grupo") or {}
    if grupo.get("desenho") or not grupo.get("regiao"):
        return
    membros = [m for m in grupo.get("membros", []) if m.get("nick") and localizar(m["nick"])]
    for m in membros:
        try:
            r = painel.visao.calibrar_grupo(grupo["regiao"], m["nick"],
                                            float(grupo.get("confianca", 0.7)))
        except VisaoIndisponivel:
            return
        if isinstance(r, dict):
            grupo["desenho"] = r
            gravar_definicoes(painel.dados)
            painel.recarregar("Barras do grupo calibradas pelo membro %s" % m.get("nome"))
            return


# ------------------------------------------------------------ checagem geral
def checar(painel, foto):
    """Lista de (estado, texto): estado = 'ok', 'aviso' ou 'erro'."""
    from funcoes.cura import ler_hp_mp
    v, dados = painel.visao, painel.dados
    res = []

    def add(estado, texto):
        res.append((estado, texto))

    add("ok" if painel.ctrl.connected else "erro",
        "Placa: %s" % ("conectada" if painel.ctrl.connected else "DESCONECTADA"))
    jogo = painel.vigia.jogo()
    add("ok" if jogo else "aviso", "Jogo em foco: %s" % (jogo or "não configurado (Vigia e alertas)"))
    perfil = perfis.perfil_do_pc()
    add("ok" if perfil else "aviso", "Perfil deste PC (%s): %s" % (
        perfis.nome_do_pc(), perfil or "nenhum - use Auto-calibrar"))
    cal = calibrar.Calibrador(v)
    for j in calibrar.JANELAS:
        r = cal.achar(foto, j)
        if r:
            add("ok", "%s: achada em X=%d Y=%d (%.2f)" % (calibrar.NOMES[j], r[0], r[1], r[2]))
        else:
            add("aviso" if j == "alvo" else "erro", "%s: NÃO achada%s" % (
                calibrar.NOMES[j], " (normal se não houver alvo)" if j == "alvo" else ""))
    cura = calibrar._funcao(dados, "cura") or {}
    eu = cura.get("eu") or {}
    for chave, cor, nome in (("regiao_hp", "hp", "Seu HP"), ("regiao_mp", "mp", "Seu MP")):
        r = eu.get(chave)
        if not r:
            add("erro", "%s: região não marcada" % nome)
            continue
        pct, num = v.barra_e_numero(r, cor)
        if num:
            add("ok", "%s: %d / %d (%.0f%%)" % (nome, num[0], num[1], pct))
        else:
            add("aviso", "%s: número não lido, pela cor %.0f%%" % (nome, pct))
    cb = dados.get("combate") or {}
    if cb.get("regiao_hp"):
        pct, num = v.alvo_hp(cb["regiao_hp"])
        add("ok" if num else "aviso", "HP do alvo: %s" % (
            "%d / %d" % num if num else "sem número (sem alvo?) - cor %.0f%%" % pct))
    if cb.get("imagem_morto"):
        add("ok" if localizar(cb["imagem_morto"]) else "erro",
            "Imagem de mob morto: %s" % cb["imagem_morto"])
    lidos, faltando = ler_hp_mp(v, {}, cura.get("grupo"))
    for m in lidos:
        add("ok", "Grupo: %s HP %.0f%% / MP %.0f%%" % (m["nome"], m["hp"] or 0, m["mp"] or 0))
    for n in faltando:
        add("erro", "Grupo: nick de %s NÃO achado" % n)
    for f in painel.funcoes:
        motivo = f.problema()
        add("ok" if not motivo else "aviso", "Função %s: %s" % (f.nome, motivo or "pronta"))
    dc = painel.vigia.imagens_dc()
    add("ok" if dc else "aviso", "Imagem de desconexão: %s" % (
        ", ".join(dc) if dc else "nenhuma (adicione dc.png)"))
    for tipo in ("morte", "dc", "grupo"):
        som = (painel.vigia.cfg.get(tipo) or {}).get("som")
        if som:
            add("ok" if os.path.isfile(som) else "erro", "Som de %s: %s" % (tipo, som))
    return res


def checagem_geral(painel):
    janelas = _esconder(painel)

    def medir():
        erro, res = None, []
        try:
            res = checar(painel, painel.visao.capturar(None))
        except VisaoIndisponivel as e:
            erro = str(e)
        _mostrar(janelas)
        if erro:
            messagebox.showerror("Checagem geral", erro, parent=painel.root)
            return
        j = tk.Toplevel(painel.root)
        j.title("Checagem geral")
        j.configure(bg="#15120e")
        txt = tk.Text(j, width=90, height=min(32, len(res) + 3), bg="#0e0d0a", fg="#e8dcc0",
                      font=("Consolas", 10), relief="flat")
        txt.pack(fill="both", expand=True, padx=8, pady=8)
        cores = {"ok": "#2ecc71", "aviso": "#f1c40f", "erro": "#e74c3c"}
        marcas = {"ok": "✔", "aviso": "!", "erro": "✘"}
        for k, cor in cores.items():
            txt.tag_configure(k, foreground=cor)
        for estado, texto in res:
            txt.insert("end", "%s %s\n" % (marcas[estado], texto), estado)
        erros = sum(1 for e, _ in res if e == "erro")
        avisos = sum(1 for e, _ in res if e == "aviso")
        txt.insert("end", "\n%d ok, %d aviso(s), %d erro(s)\n" % (
            len(res) - erros - avisos, avisos, erros), "erro" if erros else "ok")
        txt.config(state="disabled")
    painel.root.after(400, medir)


# ------------------------------------------------------------ perfil
def janela_perfil(painel):
    d = perfis.ler()
    atual = d["pcs"].get(perfis.nome_do_pc())
    j = tk.Toplevel(painel.root)
    j.title("Perfil deste computador")
    j.resizable(False, False)
    tk.Label(j, text="Computador: %s\nPerfil em uso: %s" % (perfis.nome_do_pc(), atual or "nenhum"),
             justify="left", font=("Segoe UI", 10)).pack(anchor="w", padx=10, pady=(10, 4))
    tk.Label(j, text="O perfil guarda só as regiões e posições deste PC (funções e teclas são "
             "as mesmas).", font=("Segoe UI", 9), fg="#9c917a").pack(anchor="w", padx=10)
    lista = tk.Listbox(j, height=8, width=40)
    lista.pack(padx=10, pady=6)
    nomes = sorted(d["perfis"])
    for n in nomes:
        lista.insert("end", n + ("   (em uso)" if n == atual else ""))

    def escolhido():
        sel = lista.curselection()
        return nomes[sel[0]] if sel else None

    def usar():
        n = escolhido()
        if not n:
            return
        perfis.usar(painel.dados, n)
        gravar_definicoes(painel.dados)
        painel.recarregar("Perfil '%s' em uso neste PC" % n)
        j.destroy()

    def novo():
        n = simpledialog.askstring("Novo perfil", "Nome do perfil (ex.: jocar):", parent=j)
        if n and n.strip():
            perfis.guardar(painel.dados, n.strip())
            painel.avisar("Perfil '%s' criado com as regiões atuais" % n.strip())
            j.destroy()

    def excluir():
        n = escolhido()
        if n and messagebox.askyesno("Excluir", "Excluir o perfil '%s'?" % n, parent=j):
            perfis.excluir(n)
            j.destroy()
    botoes = tk.Frame(j)
    botoes.pack(fill="x", padx=10, pady=(0, 10))
    tk.Button(botoes, text="Usar neste PC", command=usar).pack(side="left")
    tk.Button(botoes, text="Novo com as regiões atuais", command=novo).pack(side="left", padx=6)
    tk.Button(botoes, text="Excluir", command=excluir).pack(side="right")


# ------------------------------------------------------------ diagnostico
def salvar_diagnostico(painel, guardar=20):
    """Botao Diagnostico / tecla SCROLL LOCK: salva em LOGS\\diagnostico\\<data_hora>
    um print da tela, o mesmo print com todas as regioes desenhadas e um texto
    com o estado de cada funcao, do alvo e das janelas. Mande a pasta para
    analise quando algo der errado (guarda so os 20 mais recentes)."""
    import shutil
    import time
    import config
    from versao import VERSAO_APP
    try:
        cv2, _, _ = painel.visao._carregar_libs()
        foto = painel.visao.capturar(None, nova=True)
    except VisaoIndisponivel as e:
        painel.avisar("Diagnóstico: não consegui ler a tela (%s)" % e)
        return None
    base = os.path.join(os.path.dirname(config.LOG_FILE), "diagnostico")
    pasta = os.path.join(base, time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(pasta, exist_ok=True)
    cv2.imwrite(os.path.join(pasta, "tela.png"), foto)
    desenho = foto.copy()
    for n, (nome, r) in enumerate(calibrar.todas_as_regioes(painel.dados)):
        cor = tuple(int(CORES[n % len(CORES)][i:i + 2], 16) for i in (5, 3, 1))   # BGR
        x, y = int(r["left"]), int(r["top"])
        cv2.rectangle(desenho, (x, y), (x + int(r["width"]), y + int(r["height"])), cor, 2)
        cv2.putText(desenho, nome, (x + 2, max(12, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, cor, 1)
    cv2.imwrite(os.path.join(pasta, "regioes.png"), desenho)
    vg = getattr(painel, "vigia", None)
    linhas = ["Versão: %s%s" % (VERSAO_APP, " (exe)" if config.EXECUTAVEL else ""),
              "Data: %s" % time.strftime("%d/%m/%Y %H:%M:%S"),
              "START: %s" % ("rodando" if getattr(painel.ctrl, "rodando", False) else "pausado"),
              "Pausado por foco: %s | por status sumido: %s" % (
                  getattr(vg, "pausado_por_foco", None), getattr(vg, "pausado_por_status", None)),
              "Janelas: %s" % (getattr(vg, "estado_janelas", {}),),
              "Posições das âncoras: %s" % ((painel.dados.get("calibracao") or {}),), "",
              "FUNÇÕES:"]
    alvo = None
    for f in painel.funcoes:
        linhas.append("  %-22s %-3s  %s" % (f.nome, "ON" if f.ativa else "OFF",
                                            getattr(f, "status", "")))
        alvo = alvo or getattr(f, "alvo", None)
    if alvo is not None:
        try:
            alvo.atualizar(nova=True)
            linhas += ["", "ALVO: %s" % alvo.resumo(), "  estado=%s id=%s sinais de morte=[%s]"
                       % (alvo.estado, alvo.alvo_id, alvo.sinais_morte)]
        except Exception as e:                  # o diagnostico nunca pode travar
            linhas.append("ALVO: erro ao ler (%s)" % e)
    try:
        with open(config.LOG_FILE, encoding="utf-8", errors="replace") as fl:
            ultimas = fl.readlines()[-80:]
        linhas += ["", "ÚLTIMAS LINHAS DO LOG:"] + [x.rstrip("\n") for x in ultimas]
    except OSError:
        pass
    with open(os.path.join(pasta, "estado.txt"), "w", encoding="utf-8") as fe:
        fe.write("\n".join(linhas) + "\n")
    antigas = sorted(p for p in os.listdir(base) if os.path.isdir(os.path.join(base, p)))
    for p in antigas[:-guardar]:
        shutil.rmtree(os.path.join(base, p), ignore_errors=True)
    painel.avisar("Diagnóstico salvo em LOGS\\diagnostico\\%s (mande esta pasta para análise)"
                  % os.path.basename(pasta))
    return pasta


# ------------------------------------------------------------ medir confianca
def itens_de_confianca(dados):
    """[(rotulo, imagem, regiao, destino)] das imagens de buff/song/OL.
    destino = dicionario onde a 'confianca' e gravada (a regra ou o bloco)."""
    itens = []
    for d in dados.get("funcoes", []):
        if not isinstance(d, dict) or d.get("tipo") != "regras":
            continue
        for r in d.get("regras", []) or []:
            if isinstance(r, dict) and r.get("imagem") and r.get("ativa", True):
                itens.append(("Buff: %s" % (r.get("nome") or r["imagem"]), r["imagem"],
                              r.get("regiao"), r))
        for chave, titulo in (("songs", "SONG"), ("bloco_ol", "OL")):
            b = d.get(chave) or {}
            if not b.get("ativo"):
                continue
            for x in b.get("lista", []):
                if isinstance(x, dict) and x.get("imagem") and x.get("ativa", True) \
                        and (x.get("tecla") or "").strip():
                    itens.append(("%s: %s" % (titulo, x.get("nome") or x["imagem"]),
                                  x["imagem"], b.get("regiao"), b))
    return itens


def sugerir(presentes, ausentes):
    """Minimo sugerido: no meio entre a menor nota com o buff PRESENTE e a maior
    com ele AUSENTE. So com presente: um pouco abaixo da menor (0,08)."""
    if not presentes:
        return None
    menor = min(presentes)
    if ausentes:
        maior = max(ausentes)
        if maior >= menor:
            return None                       # nao separa: imagem/regiao ruim
        v = (menor + maior) / 2.0
    else:
        v = menor - 0.08
    return round(max(0.55, min(0.95, v)), 2)


def medir_confianca(painel):
    """Janela: mede a nota de cada imagem de buff/song agora. Marque 'presente'
    com o buff ativo e 'ausente' sem ele (algumas vezes cada); a sugestao e o
    meio entre os dois. 'Aplicar' grava as sugestoes (no bloco vale a menor)."""
    itens = itens_de_confianca(painel.dados)
    if not itens:
        messagebox.showinfo("Medir confiança", "Nenhuma imagem de buff/song ativa no Bufar.",
                            parent=painel.root)
        return
    j = tk.Toplevel(painel.root)
    j.title("Medir confiança")
    j.attributes("-topmost", True)
    amostras = {n: {"p": [], "a": []} for n in range(len(itens))}
    notas = {}
    tk.Label(j, justify="left", font=("Segoe UI", 9), text=(
        "1) Deixe o jogo visível ao lado.  2) 'Ler agora' mede todas as imagens.\n"
        "3) Em cada linha marque se o buff ESTÁ ou NÃO ESTÁ na barra (meça 2-3 vezes cada).\n"
        "4) 'Aplicar sugestões' grava o mínimo ideal (o meio entre presente e ausente).")
             ).grid(row=0, column=0, columnspan=7, sticky="w", padx=6, pady=4)
    for c, t in enumerate(("Imagem", "Nota agora", "Mín. atual", "Presente", "Ausente",
                           "Sugestão", "")):
        tk.Label(j, text=t, font=("Segoe UI", 9, "bold")).grid(row=1, column=c, padx=4)
    rotulos = {}
    for n, (rot, img, reg, dest) in enumerate(itens):
        tk.Label(j, text=rot, anchor="w").grid(row=2 + n, column=0, sticky="w", padx=4)
        rotulos[n] = {k: tk.Label(j, text="-", width=w) for k, w in
                      (("nota", 8), ("min", 8), ("p", 14), ("a", 14), ("sug", 8))}
        rotulos[n]["min"].config(text="%.2f" % float(dest.get("confianca", 0.75)))
        for c, k in ((1, "nota"), (2, "min"), (5, "sug")):
            rotulos[n][k].grid(row=2 + n, column=c)
        for c, k, texto in ((3, "p", "está"), (4, "a", "não está")):
            f = tk.Frame(j)
            f.grid(row=2 + n, column=c)
            tk.Button(f, text=texto, command=lambda n=n, k=k: marcar(n, k)).pack(side="left")
            rotulos[n][k].pack(in_=f, side="left")

    def atualizar_linha(n):
        a = amostras[n]
        rotulos[n]["p"].config(text=" ".join("%.2f" % v for v in a["p"][-3:]))
        rotulos[n]["a"].config(text=" ".join("%.2f" % v for v in a["a"][-3:]))
        s = sugerir(a["p"], a["a"])
        rotulos[n]["sug"].config(text="-" if s is None else "%.2f" % s,
                                 fg="#c0392b" if (a["p"] and a["a"] and s is None) else "#e8dcc0")

    def ler():
        try:
            for n, (rot, img, reg, dest) in enumerate(itens):
                notas[n] = painel.visao.semelhancas([img], reg, nova=True)[img]
                rotulos[n]["nota"].config(text="%.2f" % notas[n])
        except VisaoIndisponivel as e:
            messagebox.showerror("Medir confiança", str(e), parent=j)

    def marcar(n, k):
        if n not in notas:
            ler()
        if n in notas:
            amostras[n][k].append(notas[n])
            atualizar_linha(n)

    def aplicar():
        por_destino = {}
        for n, (rot, img, reg, dest) in enumerate(itens):
            s = sugerir(amostras[n]["p"], amostras[n]["a"])
            if s is not None:
                por_destino.setdefault(id(dest), (dest, []))[1].append(s)
        if not por_destino:
            messagebox.showinfo("Medir confiança", "Nenhuma sugestão ainda (marque 'está').",
                                parent=j)
            return
        for dest, sugs in por_destino.values():
            dest["confianca"] = min(sugs)        # bloco: a menor serve para todos
        try:
            gravar_definicoes(painel.dados)
        except (ConfigInvalida, OSError) as e:
            messagebox.showerror("Medir confiança", str(e), parent=j)
            return
        painel.recarregar("Medir confiança: %d mínimo(s) gravado(s)" % len(por_destino))
        j.destroy()
    linha = 2 + len(itens)
    tk.Button(j, text="Ler agora", command=ler).grid(row=linha, column=0, sticky="w", padx=6,
                                                       pady=6)
    tk.Button(j, text="Aplicar sugestões", command=aplicar).grid(row=linha, column=5,
                                                                 columnspan=2, pady=6)
    ler()
    return j


# ------------------------------------------------------------ galeria
def galeria_imagens(painel):
    """Todas as imagens com miniatura: em uso (e por quem), sem uso e faltando.
    Mover as sem uso para IMAGENS\\_sem_uso e padronizar os nomes."""
    import galeria
    import miniaturas
    j = tk.Toplevel(painel.root)
    j.title("Galeria de imagens")
    j.geometry("900x620")
    filtro = tk.StringVar(value="todas")
    topo = tk.Frame(j)
    topo.pack(fill="x", padx=8, pady=6)
    resumo = tk.Label(topo, font=("Segoe UI", 9, "bold"))
    resumo.pack(side="left")
    filtros = tk.Frame(j)
    filtros.pack(fill="x", padx=8)
    for valor, texto in (("todas", "Todas"), ("em uso", "Em uso"), ("sem uso", "Sem uso"),
                         ("faltando", "Faltando"), ("fora", "Nome fora do padrão")):
        tk.Radiobutton(filtros, text=texto, value=valor, variable=filtro,
                       command=lambda: mostrar()).pack(side="left", padx=4)
    caixa = tk.Frame(j)
    caixa.pack(fill="both", expand=True, padx=8, pady=6)
    tela = tk.Canvas(caixa, highlightthickness=0)
    import tema
    barra = tema.rolagem(caixa, orient="vertical", command=tela.yview)
    lista = tk.Frame(tela)
    lista.bind("<Configure>", lambda e: tela.configure(scrollregion=tela.bbox("all")))
    tela.create_window((0, 0), window=lista, anchor="nw")
    tela.configure(yscrollcommand=barra.set)
    tela.pack(side="left", fill="both", expand=True)
    barra.pack(side="right", fill="y")
    estado = {"itens": []}
    cores = {"em uso": "#5fbf7a", "sem uso": "#d9a441", "faltando": "#e06a5c"}

    def recarregar_lista():
        estado["itens"] = galeria.inventario(painel.dados)
        it = estado["itens"]
        resumo.config(text="%d imagens:  %d em uso,  %d sem uso,  %d faltando,  %d fora do padrão"
                      % (len([x for x in it if x["caminho"]]),
                         len([x for x in it if x["status"] == "em uso"]),
                         len([x for x in it if x["status"] == "sem uso"]),
                         len([x for x in it if x["status"] == "faltando"]),
                         len([x for x in it if x["fora_padrao"]])))
        mostrar()

    def mostrar():
        for w in lista.winfo_children():
            w.destroy()
        f = filtro.get()
        itens = [x for x in estado["itens"] if f == "todas" or x["status"] == f
                 or (f == "fora" and x["fora_padrao"])]
        for i, it in enumerate(itens):
            ft = miniaturas.foto(it["nome"], 56, 30, caminho=it["caminho"]) if it["caminho"] \
                else None
            mini = tk.Label(lista, image=ft, bd=1, relief="solid", cursor="hand2") \
                if ft is not None else tk.Label(lista, text=" ? ", bg="#e74c3c", fg="white")
            mini.image = ft
            mini.grid(row=i, column=0, padx=4, pady=2, sticky="w")
            mini.bind("<Button-1>", lambda e, n=it["nome"]: miniaturas.ampliar(j, n))
            tk.Label(lista, text=it["nome"] + ("   ⚠ nome fora do padrão" if it["fora_padrao"]
                                               else ""), anchor="w").grid(row=i, column=1,
                                                                          sticky="w")
            tk.Label(lista, text=it["status"], fg=cores[it["status"]],
                     font=("Segoe UI", 9, "bold")).grid(row=i, column=2, padx=8, sticky="w")
            tk.Label(lista, text=", ".join(it["onde"])[:90], fg="#9c917a", anchor="w").grid(
                row=i, column=3, sticky="w")
        if not itens:
            tk.Label(lista, text="(nada neste filtro)").grid(row=0, column=0)

    def mover():
        n_sem = len([x for x in estado["itens"] if x["status"] == "sem uso"])
        if not n_sem:
            messagebox.showinfo("Galeria", "Nenhuma imagem sem uso.", parent=j)
            return
        if not messagebox.askyesno("Galeria", "Mover %d imagem(ns) sem uso para "
                                   "IMAGENS\\_sem_uso? (não apaga; dá para trazer de volta)"
                                   % n_sem, parent=j):
            return
        n = galeria.mover_sem_uso(estado["itens"])
        painel.avisar("Galeria: %d imagem(ns) sem uso movida(s) para IMAGENS\\_sem_uso" % n)
        recarregar_lista()

    def padronizar():
        n_fora = len([x for x in estado["itens"] if x["fora_padrao"]])
        if not n_fora:
            messagebox.showinfo("Galeria", "Todos os nomes já estão no padrão.", parent=j)
            return
        if not messagebox.askyesno("Galeria", "Renomear %d arquivo(s) para minúsculas, sem "
                                   "espaços e acentos, e corrigir as funções que usam?" % n_fora,
                                   parent=j):
            return
        feitos = galeria.padronizar(painel.dados, estado["itens"])
        try:
            gravar_definicoes(painel.dados)
        except (ConfigInvalida, OSError) as e:
            messagebox.showerror("Galeria", str(e), parent=j)
            return
        painel.recarregar("Galeria: %d nome(s) padronizado(s)" % len(feitos))
        recarregar_lista()

    def abrir():
        raiz = config_pasta()
        if not miniaturas._abrir_pasta(os.path.join(raiz, "x")):
            messagebox.showinfo("Pasta", raiz, parent=j)

    def config_pasta():
        import config
        return config.pastas_imagens()[0]
    rodape = tk.Frame(j)
    rodape.pack(fill="x", padx=8, pady=(0, 8))
    tk.Button(rodape, text="Mover as sem uso para _sem_uso", command=mover).pack(side="left")
    tk.Button(rodape, text="Padronizar nomes", command=padronizar).pack(side="left", padx=6)
    tk.Button(rodape, text="Abrir pasta IMAGENS", command=abrir).pack(side="left")
    tk.Button(rodape, text="Atualizar", command=recarregar_lista).pack(side="left", padx=6)
    tk.Button(rodape, text="Fechar", command=j.destroy).pack(side="right")
    recarregar_lista()
    return j


# ------------------------------------------------------------ personagens
def janela_personagem(painel):
    """Perfis por personagem: usar, salvar o atual, recapturar nick, excluir."""
    import miniaturas
    import personagens
    j = tk.Toplevel(painel.root)
    j.title("Personagem")
    j.attributes("-topmost", True)
    atual = painel.dados.get("personagem") or "(nenhum)"
    topo = tk.Label(j, justify="left", font=("Segoe UI", 9), text=(
        "Em uso: %s\nCada personagem guarda a configuração inteira (teclas, membros, songs...).\n"
        "Na abertura o programa lê o nick em cima do seu HP/MP e escolhe o perfil sozinho."
        % atual))
    topo.pack(anchor="w", padx=10, pady=8)
    lista = tk.Frame(j)
    lista.pack(fill="x", padx=10)

    def montar():
        for w in lista.winfo_children():
            w.destroy()
        nomes = personagens.listar()
        if not nomes:
            tk.Label(lista, text="(nenhum perfil ainda: use 'Salvar o atual como...')").grid(
                row=0, column=0, sticky="w")
        for i, n in enumerate(nomes):
            v = tk.StringVar(value=personagens.imagem_nick(n) or "")
            miniaturas.Miniatura(lista, v, largura=90, altura=20).grid(row=i, column=0, sticky="w",
                                                                       pady=2)
            tk.Label(lista, text=("● " if n == painel.dados.get("personagem") else "   ") + n,
                     anchor="w").grid(row=i, column=1, sticky="w", padx=(8, 16))
            tk.Button(lista, text="Usar", command=lambda n=n: usar(n)).grid(row=i, column=2, padx=2)
            tk.Button(lista, text="Recapturar nick",
                      command=lambda n=n: recapturar(n)).grid(row=i, column=3, padx=2)
            tk.Button(lista, text="Excluir", command=lambda n=n: excluir(n)).grid(row=i, column=4,
                                                                                padx=2)

    def capturar():
        try:
            img = personagens.capturar_nick(painel.visao, painel.dados)
        except VisaoIndisponivel as e:
            messagebox.showerror("Personagem", str(e), parent=j)
            return None
        if img is None:
            messagebox.showwarning("Personagem", "Não achei o nick em cima do seu HP/MP. Deixe o "
                                   "jogo visível e use Auto-calibrar antes.", parent=j)
        return img

    def salvar_atual():
        nome = simpledialog.askstring("Personagem", "Nome do personagem (ex.: YourBro):",
                                      initialvalue=painel.dados.get("personagem") or "", parent=j)
        if not nome or not nome.strip():
            return
        nome = nome.strip()
        j.withdraw()
        j.after(300, lambda: _salvar(nome))

    def _salvar(nome):
        img = capturar()
        j.deiconify()
        personagens.salvar(nome, painel.dados, img)
        painel.dados["personagem"] = nome
        try:
            gravar_definicoes(painel.dados)
        except (ConfigInvalida, OSError) as e:
            messagebox.showerror("Personagem", str(e), parent=j)
            return
        painel.recarregar("Personagem: perfil '%s' salvo%s" % (
            nome, "" if img is not None else " (sem a imagem do nick)"))
        montar()

    def usar(n):
        try:
            personagens.usar(n, painel.dados)
        except (ConfigInvalida, OSError, ValueError) as e:
            messagebox.showerror("Personagem", str(e), parent=j)
            return
        painel.recarregar("Personagem: usando o perfil '%s'" % n)
        j.destroy()

    def recapturar(n):
        j.withdraw()

        def fazer():
            img = capturar()
            j.deiconify()
            if img is not None:
                personagens.renomear_nick(n, img)
                montar()
        j.after(300, fazer)

    def excluir(n):
        if messagebox.askyesno("Personagem", "Excluir o perfil '%s'?" % n, parent=j):
            personagens.excluir(n)
            if painel.dados.get("personagem") == n:
                painel.dados.pop("personagem", None)
                gravar_definicoes(painel.dados)
            montar()
    rodape = tk.Frame(j)
    rodape.pack(fill="x", padx=10, pady=8)
    tk.Button(rodape, text="Salvar o atual como...", command=salvar_atual).pack(side="left")
    tk.Button(rodape, text="Fechar", command=j.destroy).pack(side="right")
    montar()
    return j


def personagem_na_abertura(painel):
    """Uma vez, ao abrir: escolhe o perfil pelo nick logado (se houver perfis)."""
    import personagens
    if not personagens.listar():
        return None
    try:
        nome = personagens.identificar(painel.visao, painel.dados)
    except Exception as e:
        painel.avisar("Personagem: não consegui ler o nick (%s)" % e)
        return None
    if not nome:
        painel.avisar("Personagem logado não reconhecido (perfis: %s). Usando a configuração "
                      "atual; troque no botão Personagem." % ", ".join(personagens.listar()))
        return None
    if nome == painel.dados.get("personagem"):
        painel.avisar("Personagem: %s" % nome)
        return nome
    try:
        personagens.usar(nome, painel.dados)
    except (ConfigInvalida, OSError, ValueError) as e:
        painel.avisar("Personagem: não troquei para '%s' (%s)" % (nome, e))
        return None
    painel.recarregar("Personagem reconhecido: %s (perfil carregado)" % nome)
    return nome


# ------------------------------------------------------------ exportar / importar
def exportar_config(painel):
    import time
    import configpack
    from tkinter import filedialog
    nome = "config_%s_%s.zip" % (painel.dados.get("personagem") or "automacao",
                                 time.strftime("%Y%m%d_%H%M"))
    destino = filedialog.asksaveasfilename(parent=painel.root, title="Exportar configuração",
                                           defaultextension=".zip", initialfile=nome,
                                           filetypes=[("Zip", "*.zip")])
    if not destino:
        return None
    try:
        n_img, n_perfis = configpack.exportar(painel.dados, destino)
    except (OSError, ValueError) as e:
        messagebox.showerror("Exportar", str(e), parent=painel.root)
        return None
    painel.avisar("Configuração exportada: %s (%d imagens, %d perfil(is) de personagem)"
                  % (os.path.basename(destino), n_img, n_perfis))
    return destino


def importar_config(painel):
    import configpack
    from tkinter import filedialog
    origem = filedialog.askopenfilename(parent=painel.root, title="Importar configuração",
                                        filetypes=[("Zip", "*.zip")])
    if not origem:
        return None
    if not messagebox.askyesno("Importar", "Trocar a configuração atual pela do arquivo?\n"
                               "(uma cópia da atual fica em BACKUPS; imagens que você já tem "
                               "não são trocadas)", parent=painel.root):
        return None
    try:
        r = configpack.importar(origem)
    except (OSError, ValueError, ConfigInvalida) as e:
        messagebox.showerror("Importar", str(e), parent=painel.root)
        return None
    painel.recarregar("Configuração importada: %d imagem(ns) nova(s), %d já existiam, %d perfil(is)"
                      " de personagem. Cópia da anterior em BACKUPS\\%s" % (
                          r["imagens_novas"], r["imagens_mantidas"], r["perfis"],
                          os.path.basename(r["backup"])))
    return r
