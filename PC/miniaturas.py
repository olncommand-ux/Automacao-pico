"""miniaturas.py - mostra as imagens cadastradas (icones, nicks, alvos...) na tela.

  Miniatura(pai, var)        icone ao lado de um campo de imagem; borda verde =
                             o arquivo existe, vermelha com "?" = nao existe.
                             Muda sozinho quando o campo muda. Clique = ampliar.
  MiniLista(pai, var)        o mesmo para campos com varios nomes separados por virgula.
  ampliar(pai, nome)         a imagem 4x maior, com Recapturar e Abrir pasta.
  escolher(pai, pasta, cb)   grade com as miniaturas de uma pasta: clique escolhe.
  extras(pai, var)           miniatura + botao "Escolher..." (o que os Ajustar usam).

As imagens sao lidas pelo OpenCV (qualquer formato: png, jpeg...) e
convertidas para o Tk; ficam em cache ate o arquivo mudar.
"""
import base64
import os
import sys
import tkinter as tk
from tkinter import messagebox

import config
from vision import localizar, nome_relativo  # noqa: F401 (nome_relativo: usado por outros)

VERDE = "#2ecc71"
VERMELHO = "#e74c3c"
_cache = {}


def _ler(caminho):
    try:
        import cv2
        import numpy as np
        with open(caminho, "rb") as f:
            dados = np.frombuffer(f.read(), np.uint8)
        return cv2.imdecode(dados, cv2.IMREAD_COLOR)
    except Exception:
        return None


def foto(nome, largura=48, altura=32, zoom_max=2.0, caminho=None):
    """tk.PhotoImage da imagem 'nome' cabendo em largura x altura (aumenta ate
    zoom_max sem borrar). None se nao existir ou o Tk nao suportar."""
    caminho = caminho or (localizar(nome) if nome else None)
    if not caminho:
        return None
    try:
        chave = (caminho, os.path.getmtime(caminho), largura, altura, zoom_max)
    except OSError:
        return None
    if chave in _cache:
        return _cache[chave]
    img = _ler(caminho)
    if img is None:
        return None
    try:
        import cv2
        h, w = img.shape[:2]
        escala = min(largura / float(w), altura / float(h), zoom_max)
        nw, nh = max(1, int(w * escala)), max(1, int(h * escala))
        modo = cv2.INTER_NEAREST if escala >= 1 else cv2.INTER_AREA
        img = cv2.resize(img, (nw, nh), interpolation=modo)
        ok, png = cv2.imencode(".png", img)
        if not ok:
            return None
        ft = tk.PhotoImage(data=base64.b64encode(png.tobytes()).decode("ascii"))
    except Exception:              # Tk sem PhotoImage (testes) ou imagem estranha
        return None
    _cache[chave] = ft
    return ft


def _abrir_pasta(caminho):
    pasta = os.path.dirname(caminho)
    try:
        if sys.platform.startswith("win"):
            os.startfile(pasta)                # noqa: S606 (abre o Explorer)
            return True
    except OSError:
        pass
    return False


def _ao_mudar(var, funcao, widget):
    """Chama funcao() 250 ms depois que a variavel parar de mudar."""
    estado = {"id": None}

    def mudou(*_):
        try:
            if estado["id"]:
                widget.after_cancel(estado["id"])
            estado["id"] = widget.after(250, funcao)
        except tk.TclError:
            pass
    try:
        var.trace_add("write", mudou)
    except AttributeError:         # variavel sem trace (testes)
        pass


class Miniatura(tk.Label):
    def __init__(self, pai, var, recapturar=None, largura=44, altura=40):
        super().__init__(pai, bd=2, relief="solid", cursor="hand2", text="")
        self.var, self.recapturar = var, recapturar
        self.largura, self.altura = largura, altura
        self.bind("<Button-1>", lambda e: self.ampliar())
        _ao_mudar(var, self.atualizar, self)
        self.atualizar()

    def nome(self):
        return (self.var.get() or "").strip()

    def atualizar(self):
        nome = self.nome()
        ft = foto(nome, self.largura, self.altura) if nome else None
        try:
            if ft is not None:
                self.config(image=ft, text="", bg=VERDE)
                self.image = ft
            else:
                self.config(image="", text=" ? " if nome else " - ", fg="white" if nome else "#9c917a",
                            bg=VERMELHO if nome else "#2a2419")
                self.image = None
        except tk.TclError:
            pass
        return ft is not None

    def ampliar(self):
        if self.nome():
            ampliar(self, self.nome(), self._recapturar_e_atualizar if self.recapturar else None)

    def _recapturar_e_atualizar(self):
        self.recapturar()
        self.after(1500, self.atualizar)


class MiniLista(tk.Frame):
    """Uma miniatura para cada nome de um campo 'a, b, c'."""

    def __init__(self, pai, var, largura=36, altura=26):
        super().__init__(pai)
        self.var, self.largura, self.altura = var, largura, altura
        _ao_mudar(var, self.atualizar, self)
        self.atualizar()

    def nomes(self):
        return [n.strip() for n in (self.var.get() or "").split(",") if n.strip()]

    def atualizar(self):
        try:
            for w in self.winfo_children():
                w.destroy()
        except tk.TclError:
            return 0
        achadas = 0
        for n in self.nomes()[:12]:
            ft = foto(n, self.largura, self.altura)
            lb = tk.Label(self, bd=1, relief="solid", cursor="hand2",
                          bg=VERDE if ft is not None else VERMELHO,
                          fg="white", text="" if ft is not None else "?" + n[:6])
            if ft is not None:
                lb.config(image=ft)
                lb.image = ft
                achadas += 1
            lb.bind("<Button-1>", lambda e, n=n: ampliar(self, n))
            lb.pack(side="left", padx=1)
        return achadas


def ampliar(pai, nome, recapturar=None, zoom=4):
    caminho = localizar(nome)
    j = tk.Toplevel(pai)
    j.title("Imagem: %s" % nome)
    j.attributes("-topmost", True)
    if not caminho:
        tk.Label(j, fg=VERMELHO, text="A imagem '%s' NÃO existe na pasta IMAGENS.\n"
                 "Capture de novo ou use 'Escolher...'." % nome).pack(padx=12, pady=12)
    else:
        img = _ler(caminho)
        h, w = (img.shape[:2] if img is not None else (0, 0))
        ft = foto(nome, max(1, min(640, w * zoom)), max(1, min(480, h * zoom)), zoom_max=zoom)
        lb = tk.Label(j, image=ft, bd=1, relief="solid") if ft is not None else tk.Label(j)
        lb.image = ft
        lb.pack(padx=10, pady=10)
        tk.Label(j, text="%s\n%d x %d px" % (caminho, w, h), justify="left").pack(padx=10)
    botoes = tk.Frame(j)
    botoes.pack(pady=8)
    if recapturar:
        tk.Button(botoes, text="Recapturar",
                  command=lambda: (j.destroy(), recapturar())).pack(side="left", padx=4)
    if caminho:
        def abrir():
            if not _abrir_pasta(caminho):
                messagebox.showinfo("Pasta", os.path.dirname(caminho), parent=j)
        tk.Button(botoes, text="Abrir pasta", command=abrir).pack(side="left", padx=4)
    tk.Button(botoes, text="Fechar", command=j.destroy).pack(side="left", padx=4)
    return j


# ------------------------------------------------------------ escolher
def pastas_de_imagens():
    """['(raiz)', 'alvo', 'ancoras', 'songs', ...] que existem em IMAGENS."""
    nomes = set()
    for raiz in config.pastas_imagens():
        if not os.path.isdir(raiz):
            continue
        for d, subs, _ in os.walk(raiz):
            rel = os.path.relpath(d, raiz).replace("\\", "/")
            if rel != "." and not rel.startswith("_"):
                nomes.add(rel)
    return ["(raiz)"] + sorted(nomes)


def imagens_da_pasta(pasta):
    """[(nome_relativo, caminho)] das imagens de uma pasta ('(raiz)' = so a raiz)."""
    saida, vistos = [], set()
    for raiz in config.pastas_imagens():
        d = raiz if pasta in ("", "(raiz)", None) else os.path.join(raiz, pasta)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d), key=str.lower):
            c = os.path.join(d, f)
            if os.path.isfile(c) and os.path.splitext(f)[1].lower() in (
                    ".png", ".jpg", ".jpeg", ".bmp"):
                n = nome_relativo(c)
                if n.lower() not in vistos:
                    vistos.add(n.lower())
                    saida.append((n, c))
    return saida


def escolher(pai, pasta, ao_escolher, colunas=6):
    """Janela com as miniaturas da pasta; clique numa imagem -> ao_escolher(nome)."""
    j = tk.Toplevel(pai)
    j.title("Escolher imagem")
    j.attributes("-topmost", True)
    topo = tk.Frame(j)
    topo.pack(fill="x", padx=8, pady=6)
    tk.Label(topo, text="Pasta:").pack(side="left")
    opcoes = pastas_de_imagens()
    atual = tk.StringVar(value=pasta if pasta in opcoes else "(raiz)")
    grade = tk.Frame(j)
    grade.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def mostrar(*_):
        for w in grade.winfo_children():
            w.destroy()
        itens = imagens_da_pasta(atual.get())
        if not itens:
            tk.Label(grade, text="(nenhuma imagem nesta pasta)").grid(row=0, column=0)
        for i, (n, c) in enumerate(itens[:120]):
            cel = tk.Frame(grade, bd=1, relief="groove", cursor="hand2")
            cel.grid(row=i // colunas, column=i % colunas, padx=3, pady=3, sticky="n")
            ft = foto(n, 64, 40, caminho=c)
            lb = tk.Label(cel, image=ft) if ft is not None else tk.Label(cel, text="?")
            lb.image = ft
            lb.pack()
            tx = tk.Label(cel, text=n.split("/")[-1][:14], font=("Segoe UI", 8))
            tx.pack()
            for w in (cel, lb, tx):
                w.bind("<Button-1>", lambda e, n=n: (j.destroy(), ao_escolher(n)))
    try:
        from tkinter import ttk
        cb = ttk.Combobox(topo, textvariable=atual, values=opcoes, state="readonly", width=18)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", mostrar)
    except Exception:
        pass
    mostrar()
    return j


def _pasta_do_valor(var, padrao="(raiz)"):
    v = (var.get() or "").split(",")[0].strip().replace("\\", "/")
    return v.rsplit("/", 1)[0] if "/" in v else padrao


def extras(pai, var, pasta=None, recapturar=None, lista=False):
    """Frame com a miniatura (ou as miniaturas, se lista) e o botao Escolher.
    pasta None = a pasta do valor atual do campo (ex.: 'songs/vita' -> songs)."""
    f = tk.Frame(pai)
    try:
        mini = MiniLista(f, var) if lista else Miniatura(f, var, recapturar)
        mini.pack(side="left", padx=(4, 2))
        tk.Button(f, text="Escolher...", font=("Segoe UI", 9),
                  command=lambda: escolher(pai, pasta or _pasta_do_valor(var),
                                           _preencher(var, lista))).pack(side="left", padx=2)
        f.mini = mini
    except Exception:              # nunca impede o Ajustar de abrir
        f.mini = None
    return f


def _preencher(var, lista):
    def escolhido(nome):
        if lista:
            atuais = [a.strip() for a in (var.get() or "").split(",") if a.strip()]
            if nome not in atuais:
                atuais.append(nome)
            var.set(", ".join(atuais))
        else:
            var.set(nome)
    return escolhido
