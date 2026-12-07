"""editor_cura.py - parte da janela "Ajustar" do Heal/Recharge.

Tudo editavel: seu personagem (barras de HP/MP), janela do grupo, membros
(nome + imagem do nick), calibracao das barras do grupo, tecla de assist e
as regras (heal, recharge, heal em grupo, ressurreicao).
"""
import tkinter as tk
from tkinter import messagebox, ttk

from vision import VisaoIndisponivel, localizar

FONTE = ("Segoe UI", 9)
MAX_MEMBROS = 8
TIPOS_TELA = {"heal": "Heal (HP)", "recharge": "Recharge (MP)",
              "grupo": "Heal em grupo", "ressurreicao": "Ressurreição"}
TIPOS_INV = {v: k for k, v in TIPOS_TELA.items()}


def _num(texto, rotulo, minimo=0.0, maximo=None):
    try:
        v = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError("'%s' deve ser um número" % rotulo)
    if v < minimo or (maximo is not None and v > maximo):
        raise ValueError("'%s' fora da faixa permitida" % rotulo)
    return int(v) if v == int(v) else v


def _nome_arquivo(nome):
    limpo = "".join(c for c in nome.strip() if c not in '\\/:*?"<>|').strip()
    return limpo or "membro"


class EditorCura:
    """Misturado ao Editor (editor.py). Usa self.corpo, self.d, self.painel,
    self._campo, self._regiao, self._grupo, self.janelas()."""

    # ------------------------------------------------------------ montar
    def _montar_cura(self):
        from editor import CampoRegiao      # import tardio: evita ciclo
        d = self.d
        self._campo("checar_a_cada_s", "Conferir HP/MP a cada (s)", d.get("checar_a_cada_s", 0.3), 6)
        self._campo("tecla_assist", "Tecla de assist (depois de curar, volta ao alvo)",
                    d.get("tecla_assist", ""), 13)
        self._campo("espera_assist_s", "Esperar depois do assist (s)",
                    d.get("espera_assist_s", 0.3), 6)
        tk.Label(self.corpo, text="Botão do clique no membro", font=FONTE, anchor="w").grid(
            row=self._linha_atual, column=0, sticky="w", pady=3)
        self.cura_botao = ttk.Combobox(self.corpo, values=("LEFT", "RIGHT"), state="readonly",
                                       width=8)
        self.cura_botao.set(d.get("botao_clique", "LEFT"))
        self.cura_botao.grid(row=self._linha_atual, column=1, sticky="w")
        self._linha_atual += 1

        # ---- seu personagem
        eu = d.get("eu") or {}
        g = self._grupo("Seu personagem  (marque cada barra com HP e MP CHEIOS: o "
                        "programa ajusta sozinho)")
        self.eu_ativo = tk.BooleanVar(value=bool(eu.get("ativo", True)))
        linha = tk.Frame(g)
        linha.grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Checkbutton(linha, text="Ler o meu personagem", variable=self.eu_ativo,
                       font=FONTE).pack(side="left")
        tk.Label(linha, text="Nome", font=FONTE).pack(side="left", padx=(12, 2))
        self.eu_nome = tk.StringVar(value=eu.get("nome", "Eu"))
        tk.Entry(linha, textvariable=self.eu_nome, width=12).pack(side="left")
        tk.Label(g, text="Barra de HP (vermelha)", font=FONTE).grid(row=1, column=0, sticky="w")
        self.eu_hp = CampoRegiao(g, self, eu.get("regiao_hp"),
                                 ao_marcar=lambda r: self._aparar_cor(r, "hp"))
        self.eu_hp.grid(row=1, column=1, sticky="w")
        tk.Label(g, text="Barra de MP (azul)", font=FONTE).grid(row=2, column=0, sticky="w")
        self.eu_mp = CampoRegiao(g, self, eu.get("regiao_mp"),
                                 ao_marcar=lambda r: self._aparar_cor(r, "mp"))
        self.eu_mp.grid(row=2, column=1, sticky="w")

        # ---- grupo
        grupo = d.get("grupo") or {}
        self.cura_desenho = grupo.get("desenho")
        g = self._grupo("Grupo  (até 8 membros, achados pelo nick: a ordem pode mudar)")
        tk.Label(g, text="Janela do grupo inteira", font=FONTE).grid(row=0, column=0, sticky="w")
        self.grupo_regiao = CampoRegiao(g, self, grupo.get("regiao"))
        self.grupo_regiao.grid(row=0, column=1, columnspan=3, sticky="w")
        linha = tk.Frame(g)
        linha.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        tk.Label(linha, text="Semelhança mínima do nick", font=FONTE).pack(side="left")
        self.grupo_conf = tk.StringVar(value=str(grupo.get("confianca", 0.7)))
        tk.Entry(linha, textvariable=self.grupo_conf, width=5).pack(side="left", padx=(2, 12))
        tk.Button(linha, text="Calibrar barras do grupo", font=FONTE,
                  command=self.calibrar_grupo).pack(side="left")
        self.lbl_desenho = tk.Label(linha, font=FONTE, fg="#9c917a")
        self.lbl_desenho.pack(side="left", padx=8)
        self._mostrar_desenho()
        self.quadro_membros = tk.Frame(g)
        self.quadro_membros.grid(row=2, column=0, columnspan=4, sticky="we", pady=(4, 0))
        self.membros = []
        for m in grupo.get("membros", []):
            if isinstance(m, dict):
                self._adicionar_membro(m)
        tk.Button(g, text="+ Adicionar membro", font=FONTE,
                  command=lambda: self._adicionar_membro({})).grid(
            row=3, column=0, sticky="w", pady=(4, 0))
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "1) Marque a janela do grupo inteira.  2) Adicione cada membro e clique em "
            "'Capturar nick' (arraste só sobre o nome).\n"
            "3) Com alguém do grupo de HP ou MP cheio, clique em 'Calibrar barras do grupo' "
            "(uma vez só; vale para todos).")).grid(row=4, column=0, columnspan=4, sticky="w")

        # ---- regras
        g = self._grupo("Regras  (heal em grupo → heal → ressurreição → recharge; "
                        "menor % primeiro)")
        self.quadro_cura_regras = tk.Frame(g)
        self.quadro_cura_regras.grid(row=0, column=0, columnspan=4, sticky="we")
        self.cura_regras = []
        for r in d.get("regras", []):
            if isinstance(r, dict):
                self._adicionar_regra_cura(r)
        botoes = tk.Frame(g)
        botoes.grid(row=1, column=0, sticky="w", pady=(4, 0))
        for tipo in ("heal", "recharge", "grupo", "ressurreicao"):
            tk.Button(botoes, text="+ " + TIPOS_TELA[tipo], font=FONTE,
                      command=lambda t=tipo: self._adicionar_regra_cura(self._regra_nova(t))
                      ).pack(side="left", padx=(0, 4))
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "Para quem: todos, eu, grupo ou o nome de um membro.  Espera = tempo de "
            "conjuração (ninguém aperta nada no meio).\n"
            "Recarga = só usa essa regra de novo depois de N s (0 = sem recarga).  "
            "Mín. membros vale só para o heal em grupo.")).grid(
            row=2, column=0, columnspan=4, sticky="w")

    @staticmethod
    def _regra_nova(tipo):
        from funcoes.cura import regra_padrao
        r = regra_padrao(tipo)
        if tipo == "recharge":
            r["abaixo_pct"] = 50
        if tipo == "grupo":
            r["abaixo_pct"] = 60
        return r

    def _mostrar_desenho(self):
        dz = self.cura_desenho
        if isinstance(dz, dict) and "hp" in dz and "mp" in dz:
            self.lbl_desenho.config(text="calibrado: barra de %d px, HP %d px e MP %d px abaixo do nick"
                                    % (dz["hp"]["w"], dz["hp"]["dy"], dz["mp"]["dy"]))
        else:
            self.lbl_desenho.config(text="ainda não calibrado")

    # ------------------------------------------------------------ membros
    def _adicionar_membro(self, m):
        vivos = [x for x in self.membros if x["existe"]]
        if len(vivos) >= MAX_MEMBROS:
            messagebox.showinfo("Membros", "O grupo tem no máximo %d membros (fora você)."
                                % MAX_MEMBROS, parent=self)
            return
        linha = tk.Frame(self.quadro_membros)
        linha.pack(fill="x", pady=1)
        reg = {"existe": True, "ativo": tk.BooleanVar(value=bool(m.get("ativo", True))),
               "nome": tk.StringVar(value=m.get("nome", "")),
               "nick": tk.StringVar(value=m.get("nick", ""))}
        tk.Checkbutton(linha, text="Ativo", variable=reg["ativo"], font=FONTE).pack(side="left")
        tk.Label(linha, text="Nome", font=FONTE).pack(side="left", padx=(6, 2))
        tk.Entry(linha, textvariable=reg["nome"], width=16).pack(side="left")
        tk.Label(linha, text="Imagem do nick", font=FONTE).pack(side="left", padx=(8, 2))
        tk.Entry(linha, textvariable=reg["nick"], width=20).pack(side="left")
        tk.Button(linha, text="Capturar nick", font=FONTE,
                  command=lambda: self.capturar_nick(reg)).pack(side="left", padx=4)
        import miniaturas
        miniaturas.extras(linha, reg["nick"], "grupo",
                          recapturar=lambda: self.capturar_nick(reg)).pack(side="left")

        def remover():
            reg["existe"] = False
            linha.pack_forget()
        tk.Button(linha, text="Remover", font=FONTE, command=remover).pack(side="left")
        self.membros.append(reg)

    def capturar_nick(self, reg):
        from editor import selecionar_area
        nome = reg["nome"].get().strip()
        if not nome:
            messagebox.showwarning("Capturar nick", "Preencha primeiro o nome do membro.",
                                   parent=self)
            return
        arquivo = _nome_arquivo(nome)

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(arquivo, regiao, "grupo")
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar nick", str(e), parent=self)
                return
            reg["nick"].set("grupo/" + arquivo)
            self.painel.avisar("Nick de '%s' gravado em %s" % (nome, caminho))
            self._incluir_na_regiao(self.grupo_regiao, regiao)
        selecionar_area(self.janelas(), pronto)

    # ------------------------------------------------------------ regras
    def _adicionar_regra_cura(self, r):
        linha = tk.Frame(self.quadro_cura_regras, bd=1, relief="groove", padx=4, pady=2)
        linha.pack(fill="x", pady=1)
        reg = {"existe": True, "ativa": tk.BooleanVar(value=bool(r.get("ativa", True))),
               "abaixo_pct": tk.StringVar(value=str(r.get("abaixo_pct", 70))),
               "minimo_membros": tk.StringVar(value=str(r.get("minimo_membros", 2))),
               "tecla": tk.StringVar(value=r.get("tecla", "")),
               "espera_s": tk.StringVar(value=str(r.get("espera_s", 1.5))),
               "recarga_s": tk.StringVar(value=str(r.get("recarga_s", 0)))}

        def rot(texto):
            tk.Label(linha, text=texto, font=FONTE).pack(side="left", padx=(6, 2))
        tk.Checkbutton(linha, text="Ativa", variable=reg["ativa"], font=FONTE).pack(side="left")
        reg["tipo"] = ttk.Combobox(linha, values=list(TIPOS_TELA.values()), state="readonly",
                                   width=14)
        reg["tipo"].set(TIPOS_TELA.get(r.get("tipo"), TIPOS_TELA["heal"]))
        reg["tipo"].pack(side="left", padx=(4, 0))
        rot("Para quem")
        reg["quem"] = ttk.Combobox(linha, values=self._opcoes_quem(), width=12)
        reg["quem"].set(r.get("quem", "todos"))
        reg["quem"].bind("<Button-1>", lambda e: reg["quem"].configure(
            values=self._opcoes_quem()))
        reg["quem"].pack(side="left")
        rot("Abaixo de (%)")
        tk.Entry(linha, textvariable=reg["abaixo_pct"], width=5).pack(side="left")
        rot("Mín. membros")
        tk.Entry(linha, textvariable=reg["minimo_membros"], width=3).pack(side="left")
        rot("Tecla")
        tk.Entry(linha, textvariable=reg["tecla"], width=12).pack(side="left")
        rot("Espera (s)")
        tk.Entry(linha, textvariable=reg["espera_s"], width=5).pack(side="left")
        rot("Recarga (s)")
        tk.Entry(linha, textvariable=reg["recarga_s"], width=5).pack(side="left")

        def remover():
            reg["existe"] = False
            linha.pack_forget()
        tk.Button(linha, text="Remover", font=FONTE, command=remover).pack(side="left", padx=6)
        self.cura_regras.append(reg)

    def _opcoes_quem(self):
        nomes = [m["nome"].get().strip() for m in getattr(self, "membros", [])
                 if m["existe"] and m["nome"].get().strip()]
        return ["todos", "eu", "grupo"] + nomes

    # ------------------------------------------------------------ medicoes
    def _aparar_cor(self, regiao, cor):
        nome = "HP" if cor == "hp" else "MP"
        try:
            ajustada = self.painel.visao.aparar_barra_cor(regiao, cor)
        except VisaoIndisponivel as e:
            messagebox.showerror("Barra de " + nome, str(e), parent=self)
            return regiao
        if ajustada is None:
            messagebox.showwarning("Barra de " + nome, (
                "Não encontrei uma barra de %s cheia nessa área.\n\n"
                "Deixe o %s cheio e marque de novo, cobrindo a barra toda." % (nome, nome)),
                parent=self)
            return regiao
        self.painel.avisar("Barra de %s ajustada: X=%d Y=%d %dx%d" % (
            nome, ajustada["left"], ajustada["top"], ajustada["width"], ajustada["height"]))
        return ajustada

    def _membros_lidos(self):
        saida = []
        for m in self.membros:
            if not m["existe"]:
                continue
            nome, nick = m["nome"].get().strip(), m["nick"].get().strip()
            if not nome and not nick:
                continue
            if not nome:
                raise ValueError("preencha o nome de cada membro")
            saida.append({"nome": nome, "nick": nick, "ativo": bool(m["ativo"].get())})
        nomes = [s["nome"].lower() for s in saida]
        if len(set(nomes)) != len(nomes):
            raise ValueError("há dois membros com o mesmo nome")
        if len(saida) > MAX_MEMBROS:
            raise ValueError("no máximo %d membros" % MAX_MEMBROS)
        return saida

    def calibrar_grupo(self):
        try:
            regiao = self.grupo_regiao.obter()
            minimo = _num(self.grupo_conf.get(), "semelhança do nick", 0, 1)
            membros = [m for m in self._membros_lidos() if m["nick"]]
        except ValueError as e:
            messagebox.showerror("Calibrar", str(e), parent=self)
            return
        if regiao is None:
            messagebox.showerror("Calibrar", "Marque primeiro a janela do grupo.", parent=self)
            return
        membros = [m for m in membros if localizar(m["nick"])]
        if not membros:
            messagebox.showerror("Calibrar", "Capture primeiro o nick de pelo menos um membro.",
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            resultado, erros = None, []
            try:
                for m in membros:        # o primeiro membro que estiver na janela
                    r = self.painel.visao.calibrar_grupo(regiao, m["nick"], minimo)
                    if isinstance(r, dict):
                        resultado = (m["nome"], r)
                        break
                    erros.append("%s: %s" % (m["nome"], r))
            except VisaoIndisponivel as e:
                erros.append(str(e))
            for j in self.janelas():
                j.deiconify()
            if resultado is None:
                messagebox.showerror("Calibrar", "Não consegui calibrar:\n\n" + "\n".join(erros),
                                     parent=self)
                return
            self.cura_desenho = resultado[1]
            self._mostrar_desenho()
            messagebox.showinfo("Calibrar", (
                "Barras do grupo calibradas pelo membro '%s'.\n\n"
                "Largura da barra cheia: %d px.\nConfira com 'Testar agora' e depois clique "
                "em Salvar." % (resultado[0], resultado[1]["hp"]["w"])), parent=self)
        self.after(300, medir)

    def testar_cura(self):
        """Lê HP/MP de todos agora e mostra o que a função faria."""
        from funcoes.cura import NOME_TIPO, Cura
        try:
            d = self._ler_cura()
        except ValueError as e:
            messagebox.showerror("Testar", str(e), parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            texto, erro = None, None
            try:
                f = Cura.__new__(Cura)          # so a leitura/decisao, sem thread
                _preparar(f, d, self.painel.visao)
                lidos, faltando = f.ler()
                linhas = []
                for m in lidos:
                    hp = "--" if m["hp"] is None else "%.0f%%" % m["hp"]
                    mp = "--" if m["mp"] is None else "%.0f%%" % m["mp"]
                    linhas.append("%-14s HP %-5s MP %s" % (m["nome"], hp, mp))
                for nome in faltando:
                    linhas.append("%-14s nick NÃO encontrado na janela do grupo" % nome)
                if not linhas:
                    linhas.append("Nada para ler: marque suas barras ou cadastre membros.")
                escolha = f.escolher(lidos)
                if escolha is None:
                    linhas.append("\nAgora: ninguém precisa de cura/recharge.")
                else:
                    _, r, m = escolha
                    linhas.append("\nAgora faria: %s em %s (tecla %s)" % (
                        NOME_TIPO[r["tipo"]], m["nome"] if m else "grupo", r["tecla"]))
                texto = "\n".join(linhas)
            except VisaoIndisponivel as e:
                erro = str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar", erro, parent=self)
            else:
                messagebox.showinfo("Testar", texto, parent=self)
        self.after(300, medir)

    # ------------------------------------------------------------ salvar
    def _ler_cura(self):
        regras = []
        for reg in self.cura_regras:
            if not reg["existe"]:
                continue
            tipo = TIPOS_INV.get(reg["tipo"].get(), "heal")
            tecla = reg["tecla"].get().strip()
            nome = TIPOS_TELA[tipo]
            if not tecla:
                raise ValueError("preencha a tecla da regra '%s'" % nome)
            regras.append({
                "ativa": bool(reg["ativa"].get()), "tipo": tipo,
                "quem": reg["quem"].get().strip() or "todos",
                "abaixo_pct": _num(reg["abaixo_pct"].get(), "abaixo de (%s)" % nome, 0, 100),
                "minimo_membros": int(_num(reg["minimo_membros"].get(),
                                           "mín. membros (%s)" % nome, 1, 9)),
                "tecla": tecla,
                "espera_s": _num(reg["espera_s"].get(), "espera (%s)" % nome),
                "recarga_s": _num(reg["recarga_s"].get(), "recarga (%s)" % nome)})
        membros = self._membros_lidos()
        sem_nick = [m["nome"] for m in membros if not m["nick"]]
        if sem_nick:
            raise ValueError("capture o nick de: %s" % ", ".join(sem_nick))
        return {
            "checar_a_cada_s": _num(self.campos["checar_a_cada_s"].get(), "conferir a cada", 0.05),
            "tecla_assist": self.campos["tecla_assist"].get().strip(),
            "espera_assist_s": _num(self.campos["espera_assist_s"].get(), "esperar depois do assist"),
            "botao_clique": self.cura_botao.get() or "LEFT",
            "eu": {"ativo": bool(self.eu_ativo.get()), "nome": self.eu_nome.get().strip() or "Eu",
                   "regiao_hp": self._regiao_opcional(self.eu_hp),
                   "regiao_mp": self._regiao_opcional(self.eu_mp)},
            "grupo": {"regiao": self._regiao_opcional(self.grupo_regiao),
                      "confianca": _num(self.grupo_conf.get(), "semelhança do nick", 0, 1),
                      "desenho": self.cura_desenho, "membros": membros},
            "regras": regras}

    @staticmethod
    def _regiao_opcional(campo):
        if not any(v.get().strip() for v in campo.vars.values()):
            return None
        return campo.obter()


def _preparar(f, d, visao):
    """Monta os campos que a leitura/decisao da Cura usa, sem criar a thread."""
    f.visao = visao
    f.nome = "Teste"
    f.checar = float(d.get("checar_a_cada_s", 0.3))
    f.tecla_assist = d.get("tecla_assist", "")
    f.eu = d.get("eu") or {}
    f.grupo = d.get("grupo") or {}
    f.regras = d.get("regras", [])
    f._liberada = {}
    f.ultima_leitura = []
