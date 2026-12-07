"""editor_spoil.py - parte da janela "Ajustar" do SPOIL (tudo editavel)."""
import os
import tkinter as tk
from tkinter import messagebox, simpledialog

from vision import VisaoIndisponivel, listar_imagens, localizar

FONTE = ("Segoe UI", 9)


def _num(texto, rotulo, minimo=0.0, maximo=None):
    try:
        v = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError("'%s' deve ser um número" % rotulo)
    if v < minimo or (maximo is not None and v > maximo):
        raise ValueError("'%s' fora da faixa permitida" % rotulo)
    return int(v) if v == int(v) else v


class EditorSpoil:
    """Misturado ao Editor (editor.py)."""

    def _montar_spoil(self):
        from editor import CampoRegiao
        d = self.d
        self._campo("tecla", "Tecla do Spoil", d.get("tecla", "F3"), 13)
        self._campo("espera_s", "Esperar a mensagem de sucesso por (s)", d.get("espera_s", 1.0), 6)
        self._campo("tentativas", "Tentativas (depois disso ataca assim mesmo)",
                    d.get("tentativas", 2), 6)
        self._campo("limite_s", "Limite total por alvo (s)", d.get("limite_s", 15), 6)

        g = self._grupo("Mensagem de sucesso no chat (ex.: \"The Spoil condition has been activated.\")")
        linha = tk.Frame(g)
        linha.grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Label(linha, text="Imagem", font=FONTE).pack(side="left")
        self.spoil_img = tk.StringVar(value=d.get("imagem_sucesso", "spoil_sucesso"))
        tk.Entry(linha, textvariable=self.spoil_img, width=20).pack(side="left", padx=4)
        tk.Button(linha, text="Capturar imagem", font=FONTE,
                  command=lambda: self.capturar(self.spoil_img.get(), "", self.spoil_regiao)
                  ).pack(side="left", padx=4)
        import miniaturas
        miniaturas.extras(linha, self.spoil_img, recapturar=lambda: self.capturar(
            self.spoil_img.get(), "", self.spoil_regiao)).pack(side="left")
        tk.Label(linha, text="Semelhança mínima", font=FONTE).pack(side="left", padx=(12, 2))
        self.spoil_conf = tk.StringVar(value=str(d.get("confianca", 0.75)))
        tk.Entry(linha, textvariable=self.spoil_conf, width=5).pack(side="left")
        tk.Label(g, text="Região do chat", font=FONTE).grid(row=1, column=0, sticky="w")
        self.spoil_regiao = CampoRegiao(g, self, d.get("regiao_mensagem"))
        self.spoil_regiao.grid(row=1, column=1, columnspan=3, sticky="w")
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "Marque as últimas linhas do chat (onde a mensagem nova aparece). Só conta a "
            "mensagem que aparecer DEPOIS de apertar o Spoil:\nmensagens antigas, que "
            "sobem no chat, não enganam.")).grid(row=2, column=0, columnspan=4, sticky="w")

        g = self._grupo("Em quais alvos usar o Spoil")
        self.spoil_todos = tk.BooleanVar(value=bool(d.get("todos_os_alvos", False)))
        tk.Checkbutton(g, text="Todos os alvos (ignora a lista abaixo)", variable=self.spoil_todos,
                       font=FONTE).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(g, text="Alvos (imagens do nome, separadas por vírgula)", font=FONTE).grid(
            row=1, column=0, sticky="w")
        self.spoil_alvos = tk.StringVar(value=", ".join(d.get("alvos") or []))
        tk.Entry(g, textvariable=self.spoil_alvos, width=50).grid(row=1, column=1, sticky="w")
        tk.Button(g, text="+ Capturar alvo", font=FONTE,
                  command=self.capturar_alvo_spoil).grid(row=1, column=2, sticky="w", padx=6)
        miniaturas.extras(g, self.spoil_alvos, d.get("pasta_alvos", "spoil"), lista=True).grid(
            row=1, column=3, sticky="w")
        extras = listar_imagens(d.get("pasta_alvos", "spoil"))
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "O nome do alvo é procurado na mesma região do alvo do Next Target.\n"
            "Imagens na pasta IMAGENS\\spoil também entram%s." % (
                " (agora: %s)" % ", ".join(os.path.basename(e) for e in extras)
                if extras else ""))).grid(row=2, column=0, columnspan=4, sticky="w")

        g = self._grupo("Sweep (depois que um alvo SPOILADO morre, antes do Auto Loot)")
        linha = tk.Frame(g)
        linha.grid(row=0, column=0, columnspan=4, sticky="w")
        self.sweep = {}
        for chave, rotulo, padrao, larg in (("tecla_sweep", "Tecla (vazio = não usar)", "", 12),
                                            ("vezes_sweep", "Vezes", 1, 4),
                                            ("intervalo_sweep_s", "Intervalo (s)", 0.3, 5),
                                            ("limite_sweep_s", "Limite (s)", 5, 5)):
            tk.Label(linha, text=rotulo, font=FONTE).pack(side="left", padx=(8, 2))
            v = tk.StringVar(value=str(d.get(chave, padrao)))
            tk.Entry(linha, textvariable=v, width=larg).pack(side="left")
            self.sweep[chave] = v

    def capturar_alvo_spoil(self):
        from editor import selecionar_area
        nome = simpledialog.askstring("Novo alvo do Spoil", "Nome (sem formato):", parent=self)
        if not nome or not nome.strip():
            return
        nome = nome.strip()

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(nome, regiao, "spoil")
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar", str(e), parent=self)
                return
            chave = "spoil/" + os.path.splitext(os.path.basename(caminho))[0]
            atuais = [a.strip() for a in self.spoil_alvos.get().split(",") if a.strip()]
            if chave not in atuais:
                atuais.append(chave)
            self.spoil_alvos.set(", ".join(atuais))
            self.painel.avisar("Alvo do Spoil '%s' gravado em %s" % (nome, caminho))
        selecionar_area(self.janelas(), pronto)

    def testar_spoil(self):
        try:
            d = self._ler_spoil()
        except ValueError as e:
            messagebox.showerror("Testar", str(e), parent=self)
            return
        cb = self.dados.get("combate") or {}
        if not localizar(d["imagem_sucesso"]):
            messagebox.showerror("Testar", "Imagem não encontrada: " + d["imagem_sucesso"],
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            linhas, erro = [], None
            try:
                v = self.painel.visao
                achadas = v.ocorrencias(d["imagem_sucesso"], d["regiao_mensagem"], d["confianca"])
                linhas.append("Mensagem de sucesso na região: %d vez(es)%s" % (
                    len(achadas), " - notas " + ", ".join("%.2f" % a[2] for a in achadas)
                    if achadas else ""))
                if not d["todos_os_alvos"]:
                    nomes = [n for n in d["alvos"] if localizar(n)]
                    nomes += [n for n in listar_imagens("spoil") if n not in nomes]
                    if nomes and cb.get("regiao"):
                        notas = v.semelhancas(nomes, cb["regiao"])
                        minimo = cb.get("confianca") or 0.6
                        for n, nota in sorted(notas.items(), key=lambda kv: -kv[1]):
                            linhas.append("Alvo %s: %.2f  %s" % (
                                os.path.basename(n), nota,
                                "← usaria o Spoil" if nota >= minimo else ""))
                    else:
                        linhas.append("Nenhum alvo na lista do Spoil.")
                else:
                    linhas.append("Spoil em todos os alvos.")
            except VisaoIndisponivel as e:
                erro = str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar", erro, parent=self)
            else:
                messagebox.showinfo("Testar", "\n".join(linhas), parent=self)
        self.after(300, medir)

    def _ler_spoil(self):
        tecla = self.campos["tecla"].get().strip()
        if not tecla:
            raise ValueError("preencha a tecla do Spoil")
        img = self.spoil_img.get().strip()
        if not img:
            raise ValueError("preencha a imagem da mensagem de sucesso")
        regiao = None
        if any(v.get().strip() for v in self.spoil_regiao.vars.values()):
            regiao = self.spoil_regiao.obter()
        return {"tecla": tecla,
                "espera_s": _num(self.campos["espera_s"].get(), "esperar a mensagem", 0.1),
                "tentativas": int(_num(self.campos["tentativas"].get(), "tentativas", 1, 50)),
                "limite_s": _num(self.campos["limite_s"].get(), "limite total", 1),
                "imagem_sucesso": img, "regiao_mensagem": regiao,
                "confianca": _num(self.spoil_conf.get(), "semelhança mínima", 0, 1),
                "todos_os_alvos": bool(self.spoil_todos.get()),
                "alvos": [a.strip() for a in self.spoil_alvos.get().split(",") if a.strip()],
                "tecla_sweep": self.sweep["tecla_sweep"].get().strip(),
                "vezes_sweep": int(_num(self.sweep["vezes_sweep"].get(), "vezes do Sweep", 1, 20)),
                "intervalo_sweep_s": _num(self.sweep["intervalo_sweep_s"].get(), "intervalo do Sweep"),
                "limite_sweep_s": _num(self.sweep["limite_sweep_s"].get(), "limite do Sweep", 0.5)}
