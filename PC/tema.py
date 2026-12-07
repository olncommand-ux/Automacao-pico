"""tema.py - tema marrom-escuro e bronze (estilo das janelas do jogo) para TODAS as janelas.

  aplicar(root)   chamar uma vez, logo depois de criar o Tk(): define as cores
                  padrao de cada tipo de widget (o Ajustar, a Galeria etc.
                  herdam sem mudar o codigo deles), o estilo ttk (listas de
                  opcoes e barras de rolagem), o icone de todas as janelas e,
                  no Windows 11, a barra de titulo marrom (no Windows 10 o
                  Windows so permite escurecer para cinza).

As cores ficam aqui para serem editadas num lugar so.
"""
import os
import sys
import tkinter as tk
from tkinter import ttk

# fundos (do mais escuro ao mais claro)
FUNDO = "#15120e"          # fundo das janelas
CARTAO = "#1c1813"         # quadros / cartoes
CARTAO2 = "#231e17"        # linha alternada / destaque
CAMPO = "#0e0d0a"          # campos de texto, listas
BOTAO = "#2a2419"          # botoes
BOTAO_ATIVO = "#3a3122"    # botao com o mouse em cima
# bordas
BRONZE = "#5a4a2c"         # moldura das janelas e quadros
BRONZE_CLARO = "#8a7344"   # foco / marcador da barra de rolagem
BRONZE_ESCURO = "#3a3024"  # bordas finas (campos)
# textos
TEXTO = "#e8dcc0"
TITULO = "#d8c08a"         # titulos dos quadros (dourado)
SUAVE = "#9c917a"          # textos de ajuda
DESATIVADO = "#6b6252"
# estados
VERDE = "#2e9e4f"
VERDE_ESCURO = "#1e5e33"
VERMELHO = "#c0392b"
AMBAR = "#8a6418"
AZUL = "#2f5fa8"
CINZA = "#4a4236"
# barra de titulo do Windows 11 (COLORREF = 0x00BBGGRR)
TITULO_JANELA = "#2b2118"
FONTE = ("Segoe UI", 9)


def _colorref(cor):
    r, g, b = int(cor[1:3], 16), int(cor[3:5], 16), int(cor[5:7], 16)
    return (b << 16) | (g << 8) | r


def caminho_icone():
    """PC\\icone.ico (no exe: dentro do pacote)."""
    for base in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(__file__))):
        c = os.path.join(base, "icone.ico")
        if base and os.path.isfile(c):
            return c
    return None


def barra_titulo(janela):
    """Windows: barra de titulo escura (10) e, no Windows 11, marrom com texto claro."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        janela.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(janela.winfo_id()) or janela.winfo_id()
        dwm = ctypes.windll.dwmapi
        sim = ctypes.c_int(1)
        for atributo in (20, 19):            # DWMWA_USE_IMMERSIVE_DARK_MODE (novo/antigo)
            if dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(sim), 4) == 0:
                break
        cor = ctypes.c_int(_colorref(TITULO_JANELA))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cor), 4)      # cor da barra (Win11)
        txt = ctypes.c_int(_colorref(TEXTO))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt), 4)      # cor do texto (Win11)
        borda = ctypes.c_int(_colorref(BRONZE))
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(borda), 4)    # borda da janela (Win11)
    except Exception:
        pass                                  # Windows antigo: fica a barra normal


def _enfeitar(janela):
    """Moldura bronze em volta do conteudo + barra de titulo + icone."""
    try:
        janela.configure(bg=FUNDO, highlightthickness=3, highlightbackground=BRONZE,
                         highlightcolor=BRONZE)
    except tk.TclError:
        pass
    janela.after(10, lambda: barra_titulo(janela))


def aplicar(root):
    o = root.option_add
    # padrao de todos os widgets classicos (criados depois desta chamada)
    o("*Background", FUNDO)
    o("*Foreground", TEXTO)
    o("*activeBackground", BOTAO_ATIVO)
    o("*activeForeground", TEXTO)
    o("*highlightBackground", FUNDO)
    o("*highlightColor", BRONZE_CLARO)
    o("*disabledForeground", DESATIVADO)
    o("*selectBackground", BRONZE)
    o("*selectForeground", TEXTO)
    o("*insertBackground", TEXTO)
    o("*troughColor", CAMPO)
    o("*Font", FONTE)
    o("*Entry.Background", CAMPO)
    o("*Entry.relief", "flat")
    o("*Entry.highlightThickness", 1)
    o("*Entry.highlightBackground", BRONZE_ESCURO)
    o("*Entry.readonlyBackground", CARTAO)
    o("*Entry.disabledBackground", CARTAO)
    o("*Text.Background", CAMPO)
    o("*Text.relief", "flat")
    o("*Listbox.Background", CAMPO)
    o("*Listbox.relief", "flat")
    o("*Button.Background", BOTAO)
    o("*Button.relief", "flat")
    o("*Button.borderWidth", 0)
    o("*Button.highlightThickness", 1)
    o("*Button.highlightBackground", BRONZE)
    o("*Button.padX", 8)
    o("*Button.padY", 2)
    o("*Button.cursor", "hand2")
    for c in ("Checkbutton", "Radiobutton"):
        o("*%s.selectColor" % c, CAMPO)
        o("*%s.activeBackground" % c, FUNDO)
    o("*LabelFrame.relief", "flat")
    o("*LabelFrame.borderWidth", 0)
    o("*LabelFrame.highlightThickness", 1)
    o("*LabelFrame.highlightBackground", BRONZE)
    o("*LabelFrame.highlightColor", BRONZE)
    o("*LabelFrame.foreground", TITULO)
    o("*LabelFrame.padX", 8)
    o("*LabelFrame.padY", 6)
    o("*Canvas.highlightThickness", 0)
    o("*Menu.Background", CARTAO)
    o("*Menu.relief", "flat")
    # listas suspensas do ttk.Combobox
    o("*TCombobox*Listbox.background", CAMPO)
    o("*TCombobox*Listbox.foreground", TEXTO)
    o("*TCombobox*Listbox.selectBackground", BRONZE)
    o("*TCombobox*Listbox.selectForeground", TEXTO)

    # ttk (Combobox, barras de rolagem): o tema 'clam' aceita cores
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(".", background=FUNDO, foreground=TEXTO, fieldbackground=CAMPO,
                bordercolor=BRONZE_ESCURO, lightcolor=CARTAO, darkcolor=CAMPO,
                troughcolor=CAMPO, selectbackground=BRONZE, selectforeground=TEXTO,
                insertcolor=TEXTO, font=FONTE)
    s.configure("TCombobox", fieldbackground=CAMPO, background=BOTAO, foreground=TEXTO,
                arrowcolor=TITULO, bordercolor=BRONZE_ESCURO)
    s.map("TCombobox", fieldbackground=[("readonly", CAMPO)],
          foreground=[("readonly", TEXTO)], background=[("active", BOTAO_ATIVO)],
          selectbackground=[("readonly", CAMPO)], selectforeground=[("readonly", TEXTO)])
    for orient in ("Vertical", "Horizontal"):
        s.configure("%s.TScrollbar" % orient, background=BRONZE, troughcolor=CAMPO,
                    bordercolor=BRONZE_ESCURO, arrowcolor=TITULO, lightcolor=BRONZE,
                    darkcolor=BRONZE_ESCURO, gripcount=0, arrowsize=12)
        s.map("%s.TScrollbar" % orient, background=[("active", BRONZE_CLARO)])

    # icone em todas as janelas (e na barra de tarefas)
    icone = caminho_icone()
    if icone and sys.platform.startswith("win"):
        try:
            root.iconbitmap(default=icone)
        except tk.TclError:
            pass
    elif icone:
        try:
            png = os.path.join(os.path.dirname(icone), "icone_256.png")
            if os.path.isfile(png):
                root._icone = tk.PhotoImage(file=png)
                root.iconphoto(True, root._icone)
        except tk.TclError:
            pass

    # toda janela nova (Toplevel) ganha moldura bronze e barra de titulo marrom
    if not getattr(tk.Toplevel, "_tema_ok", False):
        original = tk.Toplevel.__init__

        def novo_init(self, *a, **k):
            original(self, *a, **k)
            _enfeitar(self)
        tk.Toplevel.__init__ = novo_init
        tk.Toplevel._tema_ok = True
    _enfeitar(root)
    return s


def rolagem(pai, **k):
    """Barra de rolagem fina e escura (ttk: a classica do Windows ignora cores)."""
    try:
        return ttk.Scrollbar(pai, **k)
    except (AttributeError, tk.TclError):      # Tk sem ttk completo: a classica
        return tk.Scrollbar(pai, **k)
