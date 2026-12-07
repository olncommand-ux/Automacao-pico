"""editor_vigia.py - janela "Vigia e alertas" (botao no painel).

Tudo editavel: o jogo (.exe) e a pausa sem foco; morte do seu personagem;
alarme de morte no grupo; desconexao (imagens + regiao); sons de cada alerta
com botao Testar; repeticao do alarme; e o layout do painel.
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import alarme
from funcoes import ConfigInvalida, gravar_definicoes
from vigia import painel_padrao, processo_em_foco, titulo_em_foco, vigia_padrao
from vision import FOLGA, VisaoIndisponivel, localizar, unir_regioes

FONTE = ("Segoe UI", 9)
LAYOUTS = {"auto": "Automático (pelo tamanho da janela)", "1": "1 coluna", "2": "2 colunas"}
LAYOUTS_INV = {v: k for k, v in LAYOUTS.items()}


def _num(texto, rotulo, minimo=0.0, maximo=None):
    try:
        v = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError("'%s' deve ser um número" % rotulo)
    if v < minimo or (maximo is not None and v > maximo):
        raise ValueError("'%s' fora da faixa permitida" % rotulo)
    return int(v) if v == int(v) else v


class EditorVigia(tk.Toplevel):
    def __init__(self, painel):
        super().__init__(painel.root)
        from editor import CampoRegiao
        self.painel = painel
        self.title("Vigia e alertas")
        self.resizable(True, True)
        cfg = vigia_padrao()
        for k, v in (painel.dados.get("vigia") or {}).items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        pn = dict(painel_padrao())
        pn.update(painel.dados.get("painel") or {})
        self.cfg, self.pn = cfg, pn

        barra = tk.Frame(self, padx=10, pady=8)
        barra.pack(side="bottom", fill="x")
        tk.Button(barra, text="Salvar", width=12, bg="#1e5e33", fg="white",
                  highlightbackground="#2e9e4f", activebackground="#2e9e4f",
                  font=("Segoe UI", 10, "bold"), command=self.salvar).pack(side="right")
        tk.Button(barra, text="Cancelar", width=10, command=self.destroy).pack(side="right", padx=6)
        corpo = tk.Frame(self, padx=10, pady=8)
        corpo.pack(fill="both", expand=True)
        self.corpo = corpo

        # ---- jogo / foco
        g = self._grupo("Jogo em foco  (fora do jogo = pausa; volta sozinho ao voltar para o jogo)")
        self.jogo = tk.StringVar(value=cfg.get("jogo_exe", ""))
        tk.Label(g, text="Programa do jogo (.exe)", font=FONTE).grid(row=0, column=0, sticky="w")
        tk.Entry(g, textvariable=self.jogo, width=28).grid(row=0, column=1, sticky="w", padx=4)
        self.btn_capturar = tk.Button(g, text="Capturar janela do jogo", font=FONTE,
                                      command=self.capturar_jogo)
        self.btn_capturar.grid(row=0, column=2, sticky="w", padx=4)
        self.sem_foco = tk.BooleanVar(value=bool(cfg.get("pausar_sem_foco", True)))
        tk.Checkbutton(g, text="Pausar quando o jogo não estiver na frente (inclusive com este "
                       "painel na frente)", variable=self.sem_foco, font=FONTE).grid(
            row=1, column=0, columnspan=3, sticky="w")
        self.lbl_jogo = tk.Label(g, text="", font=FONTE, fg="#9c917a")
        self.lbl_jogo.grid(row=2, column=0, columnspan=3, sticky="w")

        # ---- morte
        m = cfg["morte"]
        g = self._grupo("Morte do seu personagem  (usa as barras de HP marcadas no Heal/Recharge)")
        self.morte_ativo = tk.BooleanVar(value=bool(m.get("ativo", True)))
        tk.Checkbutton(g, text="Com HP 0%, PARAR TUDO (todas as funções em OFF)",
                       variable=self.morte_ativo, font=FONTE).grid(row=0, column=0, columnspan=3,
                                                                   sticky="w")
        tk.Label(g, text="Leituras seguidas com HP 0% (cada uma = 0,5 s)", font=FONTE).grid(
            row=1, column=0, sticky="w")
        self.morte_leituras = tk.StringVar(value=str(m.get("leituras", 4)))
        tk.Entry(g, textvariable=self.morte_leituras, width=5).grid(row=1, column=1, sticky="w")
        self.som_morte = self._linha_som(g, 2, "morte", m)

        # ---- grupo
        gm = cfg["grupo"]
        g = self._grupo("Morte de alguém do grupo")
        self.som_grupo = self._linha_som(g, 0, "grupo", gm)

        # ---- desconexao
        dc = cfg["dc"]
        g = self._grupo("Desconexão / tela de login  (procura as imagens da lista)")
        self.dc_ativo = tk.BooleanVar(value=bool(dc.get("ativo", True)))
        tk.Checkbutton(g, text="Ao achar uma das imagens, PARAR TUDO", variable=self.dc_ativo,
                       font=FONTE).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(g, text="Imagens (separadas por vírgula)", font=FONTE).grid(row=1, column=0,
                                                                             sticky="w")
        self.dc_imagens = tk.StringVar(value=", ".join(dc.get("imagens") or []))
        tk.Entry(g, textvariable=self.dc_imagens, width=30).grid(row=1, column=1, sticky="w")
        tk.Button(g, text="+ Capturar imagem", font=FONTE, command=self.capturar_dc).grid(
            row=1, column=2, sticky="w", padx=4)
        import miniaturas
        miniaturas.extras(g, self.dc_imagens, lista=True).grid(row=1, column=3, sticky="w")
        tk.Label(g, text="Região", font=FONTE).grid(row=2, column=0, sticky="w")
        self.dc_regiao = CampoRegiao(g, self, dc.get("regiao"))
        self.dc_regiao.grid(row=2, column=1, columnspan=3, sticky="w")
        linha = tk.Frame(g)
        linha.grid(row=3, column=0, columnspan=4, sticky="w")
        tk.Label(linha, text="Semelhança mínima", font=FONTE).pack(side="left")
        self.dc_conf = tk.StringVar(value=str(dc.get("confianca", 0.8)))
        tk.Entry(linha, textvariable=self.dc_conf, width=5).pack(side="left", padx=(2, 12))
        tk.Label(linha, text="Conferir a cada (s)", font=FONTE).pack(side="left")
        self.dc_cada = tk.StringVar(value=str(dc.get("a_cada_s", 2)))
        tk.Entry(linha, textvariable=self.dc_cada, width=5).pack(side="left", padx=(2, 12))
        tk.Button(linha, text="Testar agora", font=FONTE, command=self.testar_dc).pack(side="left")
        self.som_dc = self._linha_som(g, 4, "dc", dc)

        # ---- alarme / painel
        g = self._grupo("Alarme e painel")
        tk.Label(g, text="Repetir o alarme a cada (s), até apertar OK", font=FONTE).grid(
            row=0, column=0, sticky="w")
        self.repetir = tk.StringVar(value=str(cfg.get("repetir_alarme_s", 10)))
        tk.Entry(g, textvariable=self.repetir, width=5).grid(row=0, column=1, sticky="w")
        tk.Label(g, text="Layout do painel", font=FONTE).grid(row=1, column=0, sticky="w")
        self.layout = ttk.Combobox(g, values=list(LAYOUTS.values()), state="readonly", width=34)
        self.layout.set(LAYOUTS.get(str(pn.get("layout", "auto")), LAYOUTS["auto"]))
        self.layout.grid(row=1, column=1, columnspan=2, sticky="w")
        self.mostrar = {}
        linha = tk.Frame(g)
        linha.grid(row=2, column=0, columnspan=3, sticky="w")
        for chave, rotulo in (("mostrar_grupo", "Mostrar HP/MP do grupo"),
                              ("mostrar_estatisticas", "Mostrar estatísticas"),
                              ("mostrar_mensagens", "Mostrar mensagens")):
            v = tk.BooleanVar(value=bool(pn.get(chave, True)))
            tk.Checkbutton(linha, text=rotulo, variable=v, font=FONTE).pack(side="left", padx=(0, 10))
            self.mostrar[chave] = v
        self._mostrar_jogo()

    # ------------------------------------------------------------ apoio
    def _grupo(self, titulo):
        g = tk.LabelFrame(self.corpo, text=titulo, padx=8, pady=6, font=FONTE)
        g.pack(fill="x", pady=4)
        return g

    def janelas(self):
        return [self.painel.root, self]

    def _incluir_na_regiao(self, campo, capturada):
        alvo = {"left": max(0, capturada["left"] - FOLGA), "top": max(0, capturada["top"] - FOLGA),
                "width": capturada["width"] + 2 * FOLGA, "height": capturada["height"] + 2 * FOLGA}
        try:
            atual = campo.obter()
        except ValueError:
            atual = "invalida"
        if atual is None:
            return
        campo.definir(alvo if atual == "invalida" else unir_regioes(atual, alvo))

    def _linha_som(self, g, linha, tipo, cfg):
        quadro = tk.Frame(g)
        quadro.grid(row=linha, column=0, columnspan=4, sticky="w", pady=(2, 0))
        ativo = tk.BooleanVar(value=bool(cfg.get("alarme", True)))
        tk.Checkbutton(quadro, text="Alerta sonoro", variable=ativo, font=FONTE).pack(side="left")
        tk.Label(quadro, text="Som (.wav; vazio = som do Windows)", font=FONTE).pack(
            side="left", padx=(8, 2))
        som = tk.StringVar(value=cfg.get("som", ""))
        tk.Entry(quadro, textvariable=som, width=26).pack(side="left")

        def escolher():
            arq = filedialog.askopenfilename(parent=self, title="Som do alerta",
                                             filetypes=[("Som WAV", "*.wav"), ("Todos", "*.*")])
            if arq:
                som.set(arq)
        tk.Button(quadro, text="Escolher...", font=FONTE, command=escolher).pack(side="left", padx=4)
        tk.Button(quadro, text="Testar som", font=FONTE,
                  command=lambda: self._testar_som(tipo, som.get().strip())).pack(side="left")
        return ativo, som

    def _testar_som(self, tipo, arquivo):
        erro = alarme.tocar_som(tipo, arquivo)
        if erro:
            messagebox.showwarning("Testar som", erro, parent=self)

    def _mostrar_jogo(self, extra=""):
        jogo = self.jogo.get().strip()
        self.lbl_jogo.config(text=(extra + "  " if extra else "") + (
            "Jogo: %s" % jogo if jogo else "Nenhum jogo gravado: a pausa sem foco fica desligada."))

    # ------------------------------------------------------------ acoes
    def capturar_jogo(self):
        restam = [3]

        def contar():
            if restam[0] > 0:
                self.btn_capturar.config(text="Clique no jogo... %d" % restam[0])
                restam[0] -= 1
                self.after(1000, contar)
                return
            self.btn_capturar.config(text="Capturar janela do jogo")
            exe = processo_em_foco()
            if exe is None:
                messagebox.showinfo("Capturar", "Só funciona no Windows.", parent=self)
                return
            if not exe:
                messagebox.showwarning("Capturar", "Não consegui ler a janela da frente. "
                                       "Tente de novo.", parent=self)
                return
            if exe.startswith("python") or exe == "automacaopico.exe":
                messagebox.showwarning("Capturar", "A janela da frente era este programa (%s).\n"
                                       "Clique no JOGO durante a contagem." % exe, parent=self)
                return
            self.jogo.set(exe)
            self._mostrar_jogo("Gravado: %s (\"%s\")." % (exe, titulo_em_foco()[:40]))
            self.lift()
        contar()

    def capturar_dc(self):
        from editor import selecionar_area
        nome = "dc"
        atuais = [a.strip() for a in self.dc_imagens.get().split(",") if a.strip()]
        if nome in atuais:
            n = 2
            while "dc%d" % n in atuais:
                n += 1
            nome = "dc%d" % n

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(nome, regiao, "")
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar", str(e), parent=self)
                return
            atuais.append(nome)
            self.dc_imagens.set(", ".join(atuais))
            self._incluir_na_regiao(self.dc_regiao, regiao)
            self.painel.avisar("Imagem de desconexão gravada em %s" % caminho)
        selecionar_area(self.janelas(), pronto)

    def testar_dc(self):
        try:
            d = self._ler()["vigia"]["dc"]
        except ValueError as e:
            messagebox.showerror("Testar", str(e), parent=self)
            return
        imagens = [n for n in d["imagens"] if localizar(n)]
        faltam = [n for n in d["imagens"] if not localizar(n)]
        if not imagens:
            messagebox.showwarning("Testar", "Nenhuma imagem encontrada (%s). Coloque o dc.png "
                                   "na pasta IMAGENS ou use '+ Capturar imagem'."
                                   % ", ".join(faltam or ["lista vazia"]), parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            texto, erro = "", None
            try:
                notas = self.painel.visao.semelhancas(imagens, d["regiao"])
                texto = "\n".join("%s: %.2f  %s" % (os.path.basename(n), v,
                                  "← DESCONECTADO" if v >= d["confianca"] else "")
                                  for n, v in notas.items())
                if faltam:
                    texto += "\n\nNão encontradas: " + ", ".join(faltam)
            except VisaoIndisponivel as e:
                erro = str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar", erro, parent=self)
            else:
                messagebox.showinfo("Testar", texto, parent=self)
        self.after(300, medir)

    def _ler(self):
        regiao = None
        if any(v.get().strip() for v in self.dc_regiao.vars.values()):
            regiao = self.dc_regiao.obter()
        return {
            "vigia": {
                "jogo_exe": self.jogo.get().strip().lower(),
                "pausar_sem_foco": bool(self.sem_foco.get()),
                "repetir_alarme_s": _num(self.repetir.get(), "repetir o alarme", 1),
                "morte": {"ativo": bool(self.morte_ativo.get()),
                          "leituras": int(_num(self.morte_leituras.get(), "leituras seguidas", 1, 60)),
                          "alarme": bool(self.som_morte[0].get()), "som": self.som_morte[1].get().strip()},
                "grupo": {"alarme": bool(self.som_grupo[0].get()), "som": self.som_grupo[1].get().strip()},
                "dc": {"ativo": bool(self.dc_ativo.get()),
                       "imagens": [a.strip() for a in self.dc_imagens.get().split(",") if a.strip()],
                       "regiao": regiao,
                       "confianca": _num(self.dc_conf.get(), "semelhança mínima", 0, 1),
                       "a_cada_s": _num(self.dc_cada.get(), "conferir a cada", 0.5),
                       "alarme": bool(self.som_dc[0].get()), "som": self.som_dc[1].get().strip()}},
            "painel": {"layout": LAYOUTS_INV.get(self.layout.get(), "auto"),
                       **{k: bool(v.get()) for k, v in self.mostrar.items()}}}

    def salvar(self):
        try:
            novo = self._ler()
        except ValueError as e:
            messagebox.showerror("Salvar", str(e), parent=self)
            return
        dados = self.painel.dados
        dados["vigia"], dados["painel"] = novo["vigia"], novo["painel"]
        try:
            gravar_definicoes(dados)
        except (ConfigInvalida, OSError) as e:
            messagebox.showerror("Salvar", str(e), parent=self)
            return
        self.painel.aplicar_vigia()
        self.painel.avisar("Vigia e alertas salvos")
        self.destroy()
