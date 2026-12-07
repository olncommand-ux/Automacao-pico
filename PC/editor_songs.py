"""editor_songs.py - blocos SONG e Buffs OL dentro do Ajustar do Bufar (tudo editavel).

Os dois blocos usam o mesmo motor (funcoes/bloco.py) e a mesma tela: so
muda a chave no funcoes.json ("songs" / "bloco_ol") e a pasta das imagens
(IMAGENS\\songs / IMAGENS\\buffs_ol).
"""
import tkinter as tk
from tkinter import messagebox

from vision import VisaoIndisponivel, localizar

FONTE = ("Segoe UI", 9)
BLOCOS = (("songs", "SONG", "songs"), ("bloco_ol", "Buffs OL", "buffs_ol"))


def _num(texto, rotulo, minimo=0.0, maximo=None):
    try:
        v = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError("'%s' deve ser um número" % rotulo)
    if v < minimo or (maximo is not None and v > maximo):
        raise ValueError("'%s' fora da faixa permitida" % rotulo)
    return int(v) if v == int(v) else v


def _padrao(chave):
    from funcoes.bloco import bloco_ol_padrao, songs_padrao
    return songs_padrao() if chave == "songs" else bloco_ol_padrao()


class EditorSongs:
    """Misturado ao Editor (editor.py)."""

    def _montar_songs(self):
        self.blocos_ui = {}
        for chave, titulo, pasta in BLOCOS:
            self._montar_bloco(chave, titulo, pasta)

    def _montar_bloco(self, chave, titulo, pasta):
        from editor import CampoRegiao
        sg = dict(_padrao(chave))
        sg.update(self.d.get(chave) or {})
        g = self._grupo("%s  (lança todos juntos, confere 1 por 1 e relança o que faltou; "
                        "vem antes dos buffs)" % titulo)
        ui = {"pasta": pasta, "titulo": titulo, "itens": []}
        self.blocos_ui[chave] = ui
        ui["ativo"] = tk.BooleanVar(value=bool(sg.get("ativo")))
        tk.Checkbutton(g, text="Usar o bloco %s" % titulo, variable=ui["ativo"],
                       font=FONTE).grid(row=0, column=0, columnspan=2, sticky="w")
        tk.Label(g, text="Região da barra de buffs", font=FONTE).grid(row=1, column=0, sticky="w")
        ui["regiao"] = CampoRegiao(g, self, sg.get("regiao"))
        ui["regiao"].grid(row=1, column=1, columnspan=3, sticky="w")
        ui["cfg"] = {}
        campos = (("minimo_faltando", "Relançar quando faltarem", 3),
                  ("leituras", "Leituras seguidas", 3),
                  ("intervalo_s", "Intervalo entre itens (s)", 5),
                  ("tentativas", "Tentativas", 3),
                  ("espera_tentativa_s", "Espera entre tentativas (s)", 4),
                  ("duracao_s", "Duração (s)", 5),
                  ("contador_s", "Contador nos últimos (s)", 4),
                  ("minimo_entre_blocos_s", "Mín. entre blocos (s)", 4),
                  ("confianca", "Semelhança mínima", 5),
                  ("diferenca_maxima", "Diferença de cor máx. (0-255)", 4))
        linha_atual = None
        for n, (k, rotulo, larg) in enumerate(campos):
            if n % 5 == 0:
                linha_atual = tk.Frame(g)
                linha_atual.grid(row=2 + n // 5, column=0, columnspan=4, sticky="w", pady=(4, 0))
            tk.Label(linha_atual, text=rotulo, font=FONTE).pack(side="left", padx=(8, 2))
            v = tk.StringVar(value=str(sg.get(k)))
            tk.Entry(linha_atual, textvariable=v, width=larg).pack(side="left")
            ui["cfg"][k] = v
        ui["todos"] = tk.BooleanVar(value=bool(sg.get("lancar_todos", True)))
        tk.Checkbutton(g, text="Lançar TODOS quando faltar algum (desmarcado: só os que faltam)",
                       variable=ui["todos"], font=FONTE).grid(row=4, column=0, columnspan=4,
                                                              sticky="w")
        ui["quadro"] = tk.Frame(g)
        ui["quadro"].grid(row=5, column=0, columnspan=4, sticky="we", pady=(4, 0))
        for x in sg.get("lista", []):
            if isinstance(x, dict):
                self._adicionar_song(x, chave)
        botoes = tk.Frame(g)
        botoes.grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))
        tk.Button(botoes, text="+ Adicionar", font=FONTE,
                  command=lambda: self._adicionar_song({"nome": "", "imagem": "", "tecla": "",
                                                        "ativa": True}, chave)).pack(side="left")
        tk.Button(botoes, text="Testar %s" % titulo, font=FONTE,
                  command=lambda: self.testar_songs(chave)).pack(side="left", padx=6)
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "Ordem da lista = ordem em que aperta.  Item sem tecla é ignorado.  Imagens em "
            "IMAGENS\\%s.\nNos últimos 'contador' segundos o número em cima do ícone atrapalha: "
            "nesse trecho o sumiço é ignorado." % pasta)).grid(row=7, column=0, columnspan=4,
                                                                 sticky="w")

    def _adicionar_song(self, x, chave="songs"):
        ui = self.blocos_ui[chave]
        linha = tk.Frame(ui["quadro"])
        linha.pack(fill="x", pady=1)
        reg = {"existe": True, "ativa": tk.BooleanVar(value=bool(x.get("ativa", True))),
               "nome": tk.StringVar(value=x.get("nome", "")),
               "imagem": tk.StringVar(value=x.get("imagem", "")),
               "tecla": tk.StringVar(value=x.get("tecla", ""))}
        tk.Checkbutton(linha, text="Ativo", variable=reg["ativa"], font=FONTE).pack(side="left")
        for k, rotulo, larg in (("nome", "Nome", 14), ("imagem", "Imagem", 20),
                                ("tecla", "Tecla", 8)):
            tk.Label(linha, text=rotulo, font=FONTE).pack(side="left", padx=(6, 2))
            tk.Entry(linha, textvariable=reg[k], width=larg).pack(side="left")
        tk.Button(linha, text="Capturar", font=FONTE,
                  command=lambda: self._capturar_song(reg, chave)).pack(side="left", padx=4)
        import miniaturas
        miniaturas.extras(linha, reg["imagem"], ui["pasta"],
                          recapturar=lambda: self._capturar_song(reg, chave)).pack(side="left")

        def mover(delta):
            vivos = [s for s in ui["itens"] if s["existe"]]
            i = vivos.index(reg)
            j = i + delta
            if 0 <= j < len(vivos):
                dados = [{k: s[k].get() for k in ("ativa", "nome", "imagem", "tecla")}
                         for s in vivos]
                dados[i], dados[j] = dados[j], dados[i]
                for s, dd in zip(vivos, dados):
                    for k, v in dd.items():
                        s[k].set(v)
        tk.Button(linha, text="▲", font=FONTE, command=lambda: mover(-1)).pack(side="left")
        tk.Button(linha, text="▼", font=FONTE, command=lambda: mover(1)).pack(side="left")

        def remover():
            reg["existe"] = False
            linha.pack_forget()
        tk.Button(linha, text="Remover", font=FONTE, command=remover).pack(side="left", padx=4)
        ui["itens"].append(reg)

    def _capturar_song(self, reg, chave="songs"):
        ui = self.blocos_ui[chave]
        nome = reg["imagem"].get().strip() or reg["nome"].get().strip()
        if not nome:
            messagebox.showwarning("Capturar", "Preencha o nome ou a imagem.", parent=self)
            return
        if "/" in nome:
            sub, nome = nome.rsplit("/", 1)
        else:
            sub = ui["pasta"]
        reg["imagem"].set(sub + "/" + nome)
        self.capturar(nome, sub, ui["regiao"])

    def testar_songs(self, chave="songs"):
        ui = self.blocos_ui[chave]
        try:
            sg = self._ler_bloco(chave)
        except ValueError as e:
            messagebox.showerror("Testar", str(e), parent=self)
            return
        lista = [x for x in sg["lista"] if x["imagem"] and x.get("tecla") and x.get("ativa")]
        if not lista:
            messagebox.showwarning("Testar", "Nenhum item ativo com imagem e tecla.", parent=self)
            return
        faltam = [x["imagem"] for x in lista if not localizar(x["imagem"])]
        if faltam:
            messagebox.showerror("Testar", "Imagem não encontrada: " + ", ".join(faltam),
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            from funcoes.bloco import Bloco
            texto, erro = "", None
            try:
                class _F:                         # o suficiente para o Bloco so LER
                    visao = self.painel.visao
                b = Bloco(dict(sg, ativo=True), _padrao(chave), _F())
                presentes, info, bloco_ok = b.ler()
                linhas = []
                for x in lista:
                    r = info[x["imagem"]]
                    dif = "-" if r.get("diferenca") is None else "%.0f" % r["diferenca"]
                    extra = (" (parece %s)" % r["vencido_por"]) if r.get("vencido_por") else ""
                    linhas.append("%-12s %-6s nota %.2f  dif.cor %-4s %s%s" % (
                        x["nome"] or x["imagem"], x["tecla"], r["nota"], dif,
                        "ativo" if presentes[x["imagem"]] else "FALTANDO", extra))
                faltando = sum(1 for x in lista if not presentes[x["imagem"]])
                linhas.append("\nConferência do bloco: %s" % ("OK (todos na barra)" if bloco_ok
                                                              else "faltando %d" % faltando))
                texto = "\n".join(linhas)
            except VisaoIndisponivel as e:
                erro = str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar %s" % ui["titulo"], erro, parent=self)
            else:
                messagebox.showinfo("Testar %s" % ui["titulo"], texto, parent=self)
        self.after(300, medir)

    def _ler_songs(self):
        return self._ler_bloco("songs")

    def _ler_bloco(self, chave):
        ui = self.blocos_ui[chave]
        lista = []
        for s in ui["itens"]:
            if not s["existe"]:
                continue
            item = {k: s[k].get().strip() for k in ("nome", "imagem", "tecla")}
            if not item["imagem"] and not item["tecla"] and not item["nome"]:
                continue
            if not item["imagem"]:
                raise ValueError("%s: cada item precisa de imagem (%s)" %
                                 (ui["titulo"], item["nome"] or "sem nome"))
            item["ativa"] = bool(s["ativa"].get())
            if item["ativa"] and not item["tecla"]:
                raise ValueError("%s: item ativo sem tecla (%s)" %
                                 (ui["titulo"], item["nome"] or item["imagem"]))
            lista.append(item)
        regiao = None
        if any(v.get().strip() for v in ui["regiao"].vars.values()):
            regiao = ui["regiao"].obter()
        c = ui["cfg"]
        t = ui["titulo"]
        return {"ativo": bool(ui["ativo"].get()), "nome": t, "regiao": regiao,
                "confianca": _num(c["confianca"].get(), "semelhança mínima (%s)" % t, 0, 1),
                "diferenca_maxima": _num(c["diferenca_maxima"].get(), "diferença de cor (%s)" % t,
                                         0, 255),
                "minimo_faltando": int(_num(c["minimo_faltando"].get(),
                                            "relançar quando faltarem (%s)" % t, 1, 50)),
                "leituras": int(_num(c["leituras"].get(), "leituras seguidas (%s)" % t, 1, 50)),
                "intervalo_s": _num(c["intervalo_s"].get(), "intervalo entre itens (%s)" % t),
                "tentativas": int(_num(c["tentativas"].get(), "tentativas (%s)" % t, 0, 10)),
                "espera_tentativa_s": _num(c["espera_tentativa_s"].get(),
                                           "espera entre tentativas (%s)" % t),
                "duracao_s": _num(c["duracao_s"].get(), "duração (%s)" % t, 1),
                "contador_s": _num(c["contador_s"].get(), "contador nos últimos (%s)" % t),
                "minimo_entre_blocos_s": _num(c["minimo_entre_blocos_s"].get(),
                                              "mín. entre blocos (%s)" % t),
                "lancar_todos": bool(ui["todos"].get()), "lista": lista}
