"""main.py - painel de controle: um botao ON/OFF por funcao e um botao
"Ajustar" para mudar regioes, imagens, teclas e tempos sem editar arquivos.
Execute:  python main.py   (dentro da pasta PC)"""
import logging
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog

import config
import teclas_vk
from controller import Controller, posicao_cursor, usar_pixels_reais
from editor import Editor
from funcoes import ConfigInvalida, carregar_definicoes, criar_funcoes, gravar_definicoes
from vision import Visao, inventario
import estatisticas
from alarme import NOMES as NOMES_ALARME, Alarme
from vigia import Vigia

log = logging.getLogger("main")



# tema marrom-escuro / bronze (cores em tema.py)
import tema  # noqa: E402
BG, CARTAO, CARTAO2, TEXTO, SUAVE = tema.FUNDO, tema.CARTAO, tema.CARTAO2, tema.TEXTO, tema.SUAVE
VERDE, CINZA, VERMELHO, LARANJA, AZUL = tema.VERDE, tema.CINZA, tema.VERMELHO, tema.AMBAR, tema.AZUL
COR_HP, COR_MP, FUNDO_BARRA = "#a83228", tema.AZUL, tema.CAMPO
F = "Segoe UI"


def _botao(pai, texto, comando, bg=tema.BOTAO, fg=TEXTO, largura=None, negrito=False, tam=9):
    borda = tema.BRONZE if bg == tema.BOTAO else bg
    b = tk.Button(pai, text=texto, command=comando, bg=bg, fg=fg, activebackground=bg,
                  activeforeground=fg, relief="flat", bd=0, padx=10, pady=4, cursor="hand2",
                  highlightthickness=1, highlightbackground=borda, highlightcolor=borda,
                  font=(F, tam, "bold" if negrito else "normal"))
    if largura:
        b.config(width=largura)
    return b


class Painel:
    def __init__(self, root):
        self.root = root
        try:
            tema.aplicar(root)           # antes de criar qualquer widget
        except Exception:
            log.exception("tema")
        from versao import VERSAO_APP
        self._versao_titulo = "Automação Pico  v%s%s" % (VERSAO_APP, "  (exe)" if config.EXECUTAVEL
                                                         else "")
        root.title(self._versao_titulo)
        root.configure(bg=BG)
        root.resizable(True, True)       # a janela pode ser redimensionada
        root.minsize(560, 420)
        self.fila = queue.Queue()      # mensagens das threads -> interface
        self.ctrl = Controller(self._ao_conectar)
        self.visao = Visao()
        self.alarme = Alarme()
        self.vigia = Vigia(self.ctrl, self.visao, lambda t, d: self.fila.put(("vigia", (t, d))),
                           lambda: any(f.ativa for f in self.funcoes))
        self.dados = {}
        self.funcoes = []
        self.botoes = {}
        self.contadores = {}
        self.editor = None
        self._colunas = None
        self._linhas_grupo = {}
        self._nomes_grupo = None

        # ---------------- topo
        topo = tk.Frame(root, bg=BG, padx=10, pady=6)
        topo.pack(fill="x")
        self.lbl_conexao = tk.Label(topo, text="● Procurando o Pico...", fg=VERMELHO, bg=BG,
                                    font=(F, 10, "bold"))
        self.lbl_conexao.pack(side="left")
        _botao(topo, "Vigia e alertas", self.ajustar_vigia).pack(side="right")
        _botao(topo, "Teclas", self.ajustar_teclas_start).pack(side="right", padx=6)
        self.lbl_cursor = tk.Label(topo, text="", font=("Consolas", 9), fg=SUAVE, bg=BG)
        self.lbl_cursor.pack(side="right", padx=8)

        # ---------------- ferramentas
        ferr = tk.Frame(root, bg=BG, padx=10)
        ferr.pack(fill="x", pady=(0, 6))
        import ferramentas
        _botao(ferr, "Auto-calibrar", lambda: ferramentas.auto_calibrar(self)).pack(side="left")
        _botao(ferr, "Mostrar regiões", lambda: ferramentas.mostrar_regioes(self)).pack(
            side="left", padx=6)
        _botao(ferr, "Checagem geral", lambda: ferramentas.checagem_geral(self)).pack(side="left")
        _botao(ferr, "Diagnóstico", lambda: ferramentas.salvar_diagnostico(self)).pack(
            side="left", padx=(6, 0))
        _botao(ferr, "Medir confiança", lambda: ferramentas.medir_confianca(self)).pack(
            side="left", padx=(6, 0))
        _botao(ferr, "Galeria de imagens", lambda: ferramentas.galeria_imagens(self)).pack(
            side="left", padx=(6, 0))
        _botao(ferr, "Personagem", lambda: ferramentas.janela_personagem(self)).pack(
            side="left", padx=(6, 0))
        _botao(ferr, "Exportar", lambda: ferramentas.exportar_config(self)).pack(
            side="left", padx=(6, 0))
        _botao(ferr, "Importar", lambda: ferramentas.importar_config(self)).pack(
            side="left", padx=(6, 0))
        self.btn_perfil = _botao(ferr, "Perfil", lambda: ferramentas.janela_perfil(self))
        self.btn_perfil.pack(side="left", padx=6)

        # ---------------- START/PAUSE e PARAR TUDO
        geral = tk.Frame(root, bg=BG, padx=10)
        geral.pack(fill="x", pady=(0, 6))
        self.btn_start = tk.Button(geral, text="", font=(F, 12, "bold"), fg="white",
                                   relief="flat", bd=0, pady=6, cursor="hand2",
                                   command=self.alternar_start)
        self.btn_start.pack(side="left", fill="x", expand=True)
        _botao(geral, "PARAR TUDO  (%s)" % config.HOTKEY_PARAR_NOME, self.parar_tudo,
               bg=VERMELHO, fg="white", negrito=True, tam=10).pack(side="left", padx=(6, 0),
                                                                    fill="y")

        self.lbl_foco = tk.Label(root, text="", fg=SUAVE, bg=BG, font=(F, 9), anchor="w",
                                 padx=10)
        self.lbl_foco.pack(fill="x", pady=(0, 4))

        # ---------------- alerta (aparece so quando ha alarme)
        self.faixa_alerta = tk.Frame(root, bg=VERMELHO, padx=10, pady=6)
        self.lbl_alerta = tk.Label(self.faixa_alerta, text="", bg=VERMELHO, fg="white",
                                   font=(F, 12, "bold"), anchor="w")
        self.lbl_alerta.pack(side="left", fill="x", expand=True)
        _botao(self.faixa_alerta, "OK", self.ok_alarme, bg="white", fg=VERMELHO,
               negrito=True, largura=8).pack(side="right")
        self._alerta_visivel = False

        # ---------------- area com rolagem: colunas
        area = tk.Frame(root, bg=BG)
        area.pack(fill="both", expand=True)
        self.area = area
        self._rolagem = tk.Canvas(area, bg=BG, highlightthickness=0)
        rolar = tema.rolagem(area, orient="vertical", command=self._rolagem.yview)
        self._rolagem.configure(yscrollcommand=rolar.set)
        rolar.pack(side="right", fill="y")
        self._rolagem.pack(side="left", fill="both", expand=True)
        self.conteudo = tk.Frame(self._rolagem, bg=BG, padx=10)
        self._janela_conteudo = self._rolagem.create_window((0, 0), window=self.conteudo,
                                                            anchor="nw")
        self.conteudo.bind("<Configure>", lambda e: self._rolagem.configure(
            scrollregion=self._rolagem.bbox("all")))
        self._rolagem.bind("<Configure>", self._ao_redimensionar)
        root.bind("<MouseWheel>", lambda e: self._rolagem.yview_scroll(
            -1 if e.delta > 0 else 1, "units") if self.editor is None
            or not self.editor.winfo_exists() else None)

        self.col_esq = tk.Frame(self.conteudo, bg=BG)
        self.col_dir = tk.Frame(self.conteudo, bg=BG)
        # funcoes
        self.cartao_funcoes = self._cartao(self.col_esq, "Funções")
        self.quadro = tk.Frame(self.cartao_funcoes, bg=CARTAO)
        self.quadro.pack(fill="x")
        self.lbl_combate = tk.Label(self.cartao_funcoes, text="", font=(F, 9), fg=SUAVE,
                                    bg=CARTAO, anchor="w", justify="left")
        self.lbl_combate.pack(fill="x", pady=(6, 0))
        # grupo
        self.cartao_grupo = self._cartao(self.col_dir, "Grupo  (HP / MP)")
        self.quadro_grupo = tk.Frame(self.cartao_grupo, bg=CARTAO)
        self.quadro_grupo.pack(fill="x")
        self.lbl_grupo_vazio = tk.Label(self.cartao_grupo, bg=CARTAO, fg=SUAVE, font=(F, 9),
                                        justify="left", anchor="w", text=(
                                            "Marque as barras no Ajustar do Heal/Recharge\n"
                                            "para ver o HP/MP aqui."))
        # estado
        self.cartao_estado = self._cartao(self.col_dir, "Vigia")
        self.lbl_estado = tk.Label(self.cartao_estado, bg=CARTAO, fg=TEXTO, font=(F, 9),
                                   justify="left", anchor="w")
        self.lbl_estado.pack(fill="x")
        # estatisticas
        self.cartao_stats = self._cartao(self.col_dir, "Estatísticas da sessão")
        self.quadro_stats = tk.Frame(self.cartao_stats, bg=CARTAO)
        self.quadro_stats.pack(fill="x")
        self._stats_lbl = []
        _botao(self.cartao_stats, "Zerar", self.zerar_estatisticas).pack(anchor="e", pady=(6, 0))
        # mensagens
        self.cartao_msgs = self._cartao(self.conteudo, "Mensagens", empacotar=False)
        self.txt = tk.Text(self.cartao_msgs, width=60, height=8, state="disabled",
                           font=("Consolas", 9), wrap="word", bg=tema.CAMPO, fg=TEXTO,
                           insertbackground=TEXTO, relief="flat")
        self.txt.pack(fill="both", expand=True)
        self._restaurar_tamanho()

        self._montar_funcoes()
        self.avisar("Imagens: " + inventario())
        root.protocol("WM_DELETE_WINDOW", self.fechar)
        self.ctrl.start()
        self.vigia.iniciar()
        self._registrar_atalho()
        self._escutar_teclas_start()
        self._mostrar_start()
        self._atualizar()

    # ------------------------------------------------------------ layout
    def _cartao(self, pai, titulo, empacotar=True):
        c = tk.Frame(pai, bg=CARTAO, padx=10, pady=8, highlightthickness=1,
                     highlightbackground=tema.BRONZE, highlightcolor=tema.BRONZE)
        if empacotar:
            c.pack(fill="x", pady=(0, 8))
        tk.Label(c, text=titulo, bg=CARTAO, fg=tema.TITULO, font=(F, 10, "bold"),
                 anchor="w").pack(fill="x", pady=(0, 6))
        return c

    def _opcoes_painel(self):
        from vigia import painel_padrao
        pn = dict(painel_padrao())
        pn.update(self.dados.get("painel") or {})
        return pn

    def _ao_redimensionar(self, evento=None):
        largura = evento.width if evento is not None else self._rolagem.winfo_width()
        if not isinstance(largura, int):
            largura = 800
        self._rolagem.itemconfigure(self._janela_conteudo, width=largura)
        pn = self._opcoes_painel()
        layout = str(pn.get("layout", "auto"))
        colunas = 2 if layout == "2" or (layout == "auto" and largura >= 1000) else 1
        mostrar_dir = pn.get("mostrar_grupo", True) or pn.get("mostrar_estatisticas", True)
        chave = (colunas, mostrar_dir, pn.get("mostrar_grupo", True),
                 pn.get("mostrar_estatisticas", True), pn.get("mostrar_mensagens", True))
        if chave != self._colunas:
            self._colunas = chave
            for w in (self.col_esq, self.col_dir, self.cartao_msgs):
                w.grid_forget()
            self.conteudo.grid_columnconfigure(0, weight=1, uniform="")
            self.conteudo.grid_columnconfigure(1, weight=0, uniform="")
            self.col_esq.grid(row=0, column=0, sticky="nwe", padx=(0, 8 if colunas == 2 else 0))
            if mostrar_dir:
                if colunas == 2:
                    self.conteudo.grid_columnconfigure(0, weight=3)
                    self.conteudo.grid_columnconfigure(1, weight=2)
                    self.col_dir.grid(row=0, column=1, sticky="nwe")
                else:
                    self.col_dir.grid(row=1, column=0, sticky="nwe")
            if pn.get("mostrar_mensagens", True):
                self.cartao_msgs.grid(row=2, column=0, columnspan=2, sticky="nwe", pady=(0, 8))
            for cartao, chave_m in ((self.cartao_grupo, "mostrar_grupo"),
                                    (self.cartao_stats, "mostrar_estatisticas")):
                cartao.pack_forget()
            self.cartao_estado.pack_forget()
            if pn.get("mostrar_grupo", True):
                self.cartao_grupo.pack(fill="x", pady=(0, 8))
            self.cartao_estado.pack(fill="x", pady=(0, 8))
            if pn.get("mostrar_estatisticas", True):
                self.cartao_stats.pack(fill="x", pady=(0, 8))
            if not mostrar_dir:        # sem coluna da direita: o vigia vai para a esquerda
                self.cartao_estado.pack_forget()
                self.cartao_estado.pack(in_=self.col_esq, fill="x", pady=(0, 8))
        # quebra de linha do estado de cada funcao conforme a largura
        col = largura * (0.58 if self._colunas[0] == 2 else 1.0)
        for c in self.contadores.values():
            c.config(wraplength=max(200, int(col - 60)))

    def aplicar_vigia(self):
        """Reaplica Vigia e alertas / layout sem desligar as funcoes."""
        self.vigia.configurar(self.dados)
        self._colunas = None
        self._ao_redimensionar()

    def ajustar_vigia(self):
        from editor_vigia import EditorVigia
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.lift()
            return
        self.editor = EditorVigia(self)

    # ------------------------------------------------------------ funcoes
    def _montar_funcoes(self):
        """Le o funcoes.json e (re)cria as linhas do painel."""
        for f in self.funcoes:
            f.encerrar()
        for w in self.quadro.winfo_children():
            w.destroy()
        self.funcoes, self.botoes, self.contadores = [], {}, {}
        self.icones_func = {}
        try:
            self.dados = carregar_definicoes()
            self._perfil_na_abertura()
            if not getattr(self, "_personagem_ok", False):
                self._personagem_ok = True          # uma vez, ao abrir (nao fica identificando)
                self._titulo()
                import ferramentas
                self.root.after(1500, lambda: ferramentas.personagem_na_abertura(self))
            self.funcoes = criar_funcoes(self.dados, self.ctrl, self.visao, self.avisar)
        except ConfigInvalida as e:
            messagebox.showerror("funcoes.json", str(e))
            return
        self.vigia.configurar(self.dados)
        definicoes = {d["id"]: d for d in self.dados["funcoes"]}
        for i, f in enumerate(self.funcoes):
            fundo = CARTAO2 if i % 2 else CARTAO
            linha = tk.Frame(self.quadro, bg=fundo, padx=6, pady=4)
            linha.pack(fill="x")
            topo = tk.Frame(linha, bg=fundo)
            topo.pack(fill="x")
            tk.Label(topo, text=f.nome, anchor="w", bg=fundo, fg=TEXTO,
                     font=(F, 10, "bold")).pack(side="left")
            _botao(topo, "Ajustar", lambda d=definicoes[f.id]: self.ajustar(d)).pack(side="right")
            b = _botao(topo, "OFF", lambda f=f: self.alternar(f), bg=CINZA, fg="white",
                       negrito=True, largura=6)
            b.pack(side="right", padx=6)
            c = tk.Label(linha, text="", anchor="w", justify="left", fg=SUAVE, bg=fundo,
                         font=(F, 8))
            c.pack(fill="x")
            self.botoes[f.id] = b
            self.contadores[f.id] = c
            fi = tk.Frame(linha, bg=fundo)          # icones das imagens (Bufar: songs/buffs)
            fi.pack(fill="x")
            self.icones_func[f.id] = (fi, [], fundo)
        self._colunas = None
        self._ao_redimensionar()

    def _perfil_na_abertura(self):
        """Uma vez, ao abrir: aplica as regioes do perfil deste computador."""
        import perfis
        if getattr(self, "_perfil_ok", False):
            return
        self._perfil_ok = True
        from versao import exe_desatualizado
        aviso = exe_desatualizado(config.BASE, config.EXECUTAVEL)
        if aviso:
            self.avisar(aviso)
            try:
                messagebox.showwarning("Executável desatualizado", aviso, parent=self.root)
            except tk.TclError:
                pass
        try:
            nome, mudou = perfis.aplicar_do_pc(self.dados)
            if nome is None:
                perfis.guardar(self.dados)          # primeiro uso neste PC: cria o perfil
                nome = perfis.perfil_do_pc()
                self.avisar("Perfil '%s' criado para este computador (use Auto-calibrar)" % nome)
            elif mudou:
                gravar_definicoes(self.dados)
                self.avisar("Perfil '%s' aplicado (%d região(ões) deste PC)" % (nome, mudou))
        except (OSError, ConfigInvalida, ValueError) as e:
            self.avisar("Perfil não aplicado: %s" % e)

    def recarregar(self, mensagem=None):
        """Aplica o funcoes.json gravado pelo editor. Tudo volta para OFF."""
        for f in self.funcoes:
            f.desligar(parar_pico=False)
        self.ctrl.parar()
        self._montar_funcoes()
        try:
            import perfis
            perfis.guardar(self.dados)               # regioes editadas vao para o perfil
        except OSError:
            pass
        self._perfil_txt = None
        self._titulo()
        if mensagem:
            self.avisar(mensagem + " (todas as funções voltaram para OFF)")

    def _titulo(self):
        nome = (self.dados or {}).get("personagem")
        try:
            self.root.title(self._versao_titulo + ("  —  %s" % nome if nome else ""))
        except (tk.TclError, AttributeError):
            pass

    def ajustar(self, definicao):
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.lift()
            return
        self.editor = Editor(self, definicao)

    # ------------------------------------------------------------ acoes
    # ------------------------------------------------------------ START/PAUSE
    def teclas_start(self):
        c = self.dados.get("controle") or {}
        return c.get("tecla_start", "END"), c.get("tecla_pause", "END")

    def tecla_diagnostico(self):
        t = (self.dados.get("controle") or {}).get("tecla_diagnostico", "SCROLL_LOCK")
        # Pause/Break e o PARAR TUDO: nunca serve para o diagnostico
        if teclas_vk.vk(t) == config.HOTKEY_PARAR[1]:
            return "SCROLL_LOCK"
        return t

    def tecla_painel(self):
        return (self.dados.get("controle") or {}).get("tecla_painel", "HOME")

    def trazer_painel(self):
        """HOME: traz o painel para a frente de verdade (mesmo minimizado)."""
        from vigia import focar_janela
        try:
            self.root.deiconify()
            self.root.lift()
            hwnd = None
            try:
                hwnd = int(self.root.wm_frame(), 16)
            except (tk.TclError, ValueError):
                pass
            if not focar_janela(hwnd):
                self.root.attributes("-topmost", True)
                self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        except tk.TclError:
            pass

    def _mostrar_start(self):
        ini, pau = self.teclas_start()
        if self.ctrl.rodando:
            self.btn_start.config(text="▶ RODANDO   (%s pausa)" % pau, bg=VERDE,
                                  activebackground=VERDE)
        elif self.vigia.pausado_por_foco:
            self.btn_start.config(text="⏸ PAUSADO: jogo fora de foco (clique no jogo)",
                                  bg=LARANJA, activebackground=LARANJA)
        elif getattr(self.vigia, "pausado_por_status", False):
            self.btn_start.config(text="⏸ PAUSADO: seu status sumiu (volta sozinho)",
                                  bg=LARANJA, activebackground=LARANJA)
        else:
            self.btn_start.config(text="⏸ PAUSADO   (%s liga)" % ini, bg=LARANJA,
                                  activebackground=LARANJA)

    def iniciar(self):
        self.vigia.manual()
        # END: traz o jogo para a frente, para nao pausar na hora por "fora de foco"
        if self.vigia.jogo() and self.vigia.em_foco is False:
            if self.vigia.focar_jogo():
                self.vigia.em_foco = True
        if self.ctrl.rodando:
            return
        self.ctrl.rodando = True
        self._mostrar_start()
        self.avisar("START: as funções em ON voltaram a agir")

    def pausar(self):
        self.vigia.manual()
        if not self.ctrl.rodando:
            return
        self.ctrl.rodando = False
        self.ctrl.parar()        # interrompe a acao em andamento e solta tudo
        self._mostrar_start()
        self.avisar("PAUSE: nenhuma função age (cada uma mantém o seu ON/OFF)")

    def alternar_start(self):
        self.pausar() if self.ctrl.rodando else self.iniciar()

    def ajustar_teclas_start(self):
        ini, pau = self.teclas_start()
        perguntas = (("START", "Tecla que liga (ex.: END):", ini),
                     ("PAUSE", "Tecla que pausa (pode ser a MESMA do START: ela liga e pausa):", pau),
                     ("Painel", "Tecla que traz o painel para a frente (ex.: HOME):",
                      self.tecla_painel()),
                     ("Diagnóstico", "Tecla que salva um diagnóstico (print + estado) (ex.: SCROLL_LOCK):",
                      self.tecla_diagnostico()))
        respostas = []
        for titulo, texto, atual in perguntas:
            r = simpledialog.askstring(titulo, texto, initialvalue=atual, parent=self.root)
            if r is None:
                return
            r = r.strip().upper()
            if not teclas_vk.conhecida(r):
                messagebox.showerror("Teclas", "Tecla desconhecida: '%s'" % r, parent=self.root)
                return
            respostas.append(r)
        novo_ini, novo_pau, novo_painel, novo_diag = respostas
        if teclas_vk.vk(novo_painel) in (teclas_vk.vk(novo_ini), teclas_vk.vk(novo_pau)) or \
                teclas_vk.vk(novo_diag) in (teclas_vk.vk(novo_ini), teclas_vk.vk(novo_pau),
                                            teclas_vk.vk(novo_painel), config.HOTKEY_PARAR[1]):
            messagebox.showerror("Teclas", "As teclas do painel e do diagnóstico precisam ser "
                                 "diferentes das outras (e do Pause/Break, que é o PARAR TUDO).",
                                 parent=self.root)
            return
        self.dados.setdefault("controle", {}).update(
            {"tecla_start": novo_ini, "tecla_pause": novo_pau, "tecla_painel": novo_painel,
             "tecla_diagnostico": novo_diag})
        try:
            gravar_definicoes(self.dados)
        except OSError as e:
            messagebox.showerror("Teclas", "Não consegui gravar: %s" % e, parent=self.root)
            return
        self._mostrar_start()
        self.avisar("Teclas: %s liga, %s pausa, %s abre o painel"
                    % (novo_ini, novo_pau, novo_painel))

    def _escutar_teclas_start(self):
        """Observa o teclado do Windows inteiro (com qualquer janela em foco)
        sem bloquear as teclas para o jogo. Ignora as que a placa envia."""
        if sys.platform != "win32":
            return

        def escutar():
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            class KBDLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                            ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                            ("dwExtraInfo", ctypes.c_size_t)]

            PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                      wintypes.WPARAM, wintypes.LPARAM)
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC,
                                                 wintypes.HINSTANCE, wintypes.DWORD]
            user32.SetWindowsHookExW.restype = wintypes.HHOOK
            user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int,
                                              wintypes.WPARAM, wintypes.LPARAM]
            user32.CallNextHookEx.restype = ctypes.c_ssize_t
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE

            def ao_teclar(codigo, wparam, lparam):
                if codigo == 0 and wparam in (0x0100, 0x0104):     # WM_(SYS)KEYDOWN
                    vk = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents.vkCode
                    ini, pau = self.teclas_start()
                    if not self.ctrl.enviado_pela_placa(vk):
                        vi, vp = teclas_vk.vk(ini), teclas_vk.vk(pau)
                        if vk == vi and vi == vp:           # a mesma tecla liga e pausa
                            self.fila.put(("alternar", None))
                        elif vk == vi:
                            self.fila.put(("start", None))
                        elif vk == vp:
                            self.fila.put(("pause", None))
                        elif vk == teclas_vk.vk(self.tecla_painel()):
                            self.fila.put(("painel", None))
                        elif vk == teclas_vk.vk(self.tecla_diagnostico()):
                            self.fila.put(("diagnostico", None))
                # sempre repassa: o jogo continua recebendo a tecla
                return user32.CallNextHookEx(None, codigo, wparam, lparam)

            self._gancho = PROC(ao_teclar)          # referencia viva (nao coletar)
            if not user32.SetWindowsHookExW(13, self._gancho,                 # WH_KEYBOARD_LL
                                            kernel32.GetModuleHandleW(None), 0):
                self.avisar("Não consegui ativar as teclas de START/PAUSE: use o botão")
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass

        threading.Thread(target=escutar, daemon=True, name="teclas-start").start()

    def avisar(self, texto):
        log.info(texto)
        self.fila.put(("log", texto))

    def alternar(self, f):
        if f.ativa:
            f.desligar()
        elif not self.ctrl.connected:
            self.avisar("Pico desconectado: não é possível ligar %s" % f.nome)
        else:
            # Assist, AOE e Next Target brigariam pelo alvo: ligar um desliga os outros
            from funcoes.assist import Assist      # (o AOE e um tipo de Assist)
            from funcoes.next_target import NextTarget
            if isinstance(f, (Assist, NextTarget)):
                for outra in self.funcoes:
                    if outra is not f and outra.ativa and isinstance(outra, (Assist, NextTarget)):
                        outra.desligar(parar_pico=False)
                        self.avisar("%s desligado (não funciona junto com %s)" % (outra.nome, f.nome))
            f.ligar()

    def parar_tudo(self):
        self.vigia.manual()
        self.ctrl.rodando = False
        self._mostrar_start()
        for f in self.funcoes:
            f.desligar(parar_pico=False)
        ok = self.ctrl.parar()
        self.avisar("PARAR TUDO: " + ("teclas e botões liberados" if ok else
                    "sem confirmação do Pico (ele libera sozinho em %d s)"
                    % (config.HOST_TIMEOUT_MS // 1000)))

    def _restaurar_tamanho(self):
        """Reabre a janela com o tamanho e a posicao da ultima vez - so se ela
        couber na tela atual (senao abriria fora da tela, invisivel)."""
        import re
        try:
            with open(config.JANELA_FILE, encoding="utf-8") as f:
                geometria = f.read().strip()
        except OSError:
            return
        # formato do Tk: LARGxALT+X+Y (X e Y podem vir como "+-32000")
        m = re.fullmatch(r"(\d+)x(\d+)([+-])(-?\d+)([+-])(-?\d+)", geometria)
        if not m:
            return
        larg, alt = int(m.group(1)), int(m.group(2))
        x, y = int(m.group(4)), int(m.group(6))
        if m.group(3) == "-" or m.group(5) == "-":      # medido da borda direita/inferior
            x = y = -99999                               # -> usa a posicao padrao
        tela_l, tela_a = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if larg < 300 or alt < 200 or larg > tela_l or alt > tela_a:
            return
        # pelo menos o canto de cima (barra de titulo) precisa estar visivel
        if x < -larg + 100 or x > tela_l - 100 or y < 0 or y > tela_a - 100:
            geometria = "%dx%d" % (larg, alt)          # mantem o tamanho, posicao padrao
        try:
            self.root.geometry(geometria)
        except tk.TclError:
            pass

    def _guardar_tamanho(self):
        try:
            if self.root.state() != "normal":           # minimizada/maximizada: nao guarda
                return
            with open(config.JANELA_FILE, "w", encoding="utf-8") as f:
                f.write(self.root.geometry())
        except (OSError, tk.TclError):
            pass

    def fechar(self):
        self._guardar_tamanho()
        self.vigia.encerrar()
        self.alarme.parar()
        for f in self.funcoes:
            f.encerrar()
        self.ctrl.close()
        self.root.destroy()

    # ------------------------------------------------------------ eventos
    def _ao_conectar(self, ok, info):
        self.fila.put(("conexao", (ok, info)))

    def _registrar_atalho(self):
        if sys.platform != "win32" or not config.HOTKEY_PARAR:
            return

        def escutar():
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            mods, vk = config.HOTKEY_PARAR
            if not user32.RegisterHotKey(None, 1, mods, vk):
                self.avisar("Atalho %s indisponível (em uso por outro programa)"
                            % config.HOTKEY_PARAR_NOME)
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:   # WM_HOTKEY
                    self.fila.put(("parar", None))

        threading.Thread(target=escutar, daemon=True, name="atalho").start()

    # ------------------------------------------------------------ vigia / alarme
    def _evento_vigia(self, tipo, dado):
        cfg = self.vigia.cfg
        repetir = float(cfg.get("repetir_alarme_s", 10))
        if tipo == "foco":
            self._mostrar_start()
            self.avisar("Jogo de volta na frente: continuando" if dado else
                        "Jogo fora de foco: PAUSADO (volta sozinho ao clicar no jogo)")
        elif tipo == "morte":
            estatisticas.somar("mortes")
            self.parar_tudo()
            texto = "%s MORREU - tudo parado" % dado
            self.avisar(texto)
            m = cfg["morte"]
            self.alarme.disparar("morte", texto, m.get("som", ""), repetir,
                                 com_som=bool(m.get("alarme", True)))
        elif tipo == "dc":
            estatisticas.somar("dc")
            self.parar_tudo()
            texto = "DESCONECTADO (%s) - tudo parado" % dado
            self.avisar(texto)
            d = cfg["dc"]
            self.alarme.disparar("dc", texto, d.get("som", ""), repetir,
                                 com_som=bool(d.get("alarme", True)))
        elif tipo == "janela_movida":
            import calibrar
            import perfis
            janela, dx, dy = dado
            try:
                gravar_definicoes(self.dados)
                perfis.guardar(self.dados)
            except (ConfigInvalida, OSError) as e:
                self.avisar("Não consegui gravar a posição nova: %s" % e)
            self.avisar("%s foi arrastada (%+d, %+d): regiões ajustadas sozinhas"
                        % (calibrar.NOMES.get(janela, janela), dx, dy))
        elif tipo == "janela_sumiu":
            self._mostrar_start()
            self.avisar("Seu status (HP/MP) sumiu da tela: PAUSADO (volta sozinho quando ele "
                        "aparecer de novo; se não voltar, use Auto-calibrar)")
        elif tipo == "status_voltou":
            self._mostrar_start()
            self.avisar("Seu status (HP/MP) voltou: continuando")
        elif tipo == "grupo":
            estatisticas.somar("membro_morreu")
            texto = "%s (grupo) morreu" % dado
            self.avisar(texto)
            g = cfg["grupo"]
            if g.get("alarme", False):
                self.alarme.disparar("grupo", texto, g.get("som", ""), repetir)

    def ok_alarme(self):
        self.alarme.parar()

    def zerar_estatisticas(self):
        estatisticas.zerar()
        self.avisar("Estatísticas zeradas")

    def _barra(self, pai, cor):
        c = tk.Canvas(pai, height=14, bg=FUNDO_BARRA, highlightthickness=0, width=120)
        return c

    @staticmethod
    def _pintar(canvas, pct, cor, morto=False, num=None):
        canvas.delete("all")
        w = max(20, canvas.winfo_width())
        if pct is not None:
            canvas.create_rectangle(0, 0, int(w * max(0, min(100, pct)) / 100.0), 14,
                                    fill=CINZA if morto else cor, width=0)
        texto = "--" if pct is None else "%.0f%%" % pct
        if num is not None:
            texto = "%d / %d" % num
        canvas.create_text(w // 2, 7, text=texto, fill="white", font=(F, 8, "bold"))

    def _atualizar_grupo(self):
        lidos, faltando, _ = self.vigia.leitura
        nomes = [m["nome"] for m in lidos] + ["?" + n for n in faltando]
        if nomes != self._nomes_grupo:
            self._nomes_grupo = nomes
            for w in self.quadro_grupo.winfo_children():
                w.destroy()
            self._linhas_grupo = {}
            self.quadro_grupo.grid_columnconfigure(1, weight=1)
            self.quadro_grupo.grid_columnconfigure(2, weight=1)
            import miniaturas
            nicks = {m.get("nome"): m.get("nick") for m in
                     (getattr(self.vigia, "grupo", None) or {}).get("membros", [])
                     if isinstance(m, dict)}
            for i, nome in enumerate(nomes):
                ft = miniaturas.foto(nicks.get(nome.lstrip("?")), 70, 14, zoom_max=1.0) \
                    if nicks.get(nome.lstrip("?")) else None
                extra = {"image": ft, "compound": "left"} if ft is not None else {}
                lbl = tk.Label(self.quadro_grupo, text=" " + nome.lstrip("?"), bg=CARTAO,
                               fg=TEXTO, anchor="w",
                               font=(F, 9, "bold" if i == 0 and lidos and lidos[0]["eu"] else "normal"),
                               **(extra or {"width": 14}))
                lbl.image = ft
                lbl.grid(row=i, column=0, sticky="w", pady=2)
                hp, mp = self._barra(self.quadro_grupo, COR_HP), self._barra(self.quadro_grupo, COR_MP)
                hp.grid(row=i, column=1, sticky="we", padx=(4, 4), pady=2)
                mp.grid(row=i, column=2, sticky="we", pady=2)
                self._linhas_grupo[nome] = (lbl, hp, mp)
            if nomes:
                self.lbl_grupo_vazio.pack_forget()
            else:
                self.lbl_grupo_vazio.pack(fill="x")
        for m in lidos:
            lbl, hp, mp = self._linhas_grupo[m["nome"]]
            morto = m["hp"] is not None and m["hp"] <= 0
            lbl.config(fg=SUAVE if morto else TEXTO,
                       text=" " + m["nome"] + ("  (morto)" if morto else ""))
            self._pintar(hp, m["hp"], COR_HP, morto, m.get("hp_num"))
            self._pintar(mp, m["mp"], COR_MP, morto, m.get("mp_num"))
        for n in faltando:
            lbl, hp, mp = self._linhas_grupo["?" + n]
            lbl.config(fg=SUAVE, text=" " + n + "  ?")
            self._pintar(hp, None, COR_HP)
            self._pintar(mp, None, COR_MP)

    def _atualizar_icones(self):
        """Icones das imagens de cada funcao (Bufar: songs, OL, buffs) com borda
        verde = presente / vermelha = faltando na ultima leitura / cinza = OFF."""
        agora = time.monotonic()
        if agora < getattr(self, "_prox_icones", 0):
            return
        self._prox_icones = agora + 1.0
        import miniaturas
        for f in self.funcoes:
            if f.id not in self.icones_func:
                continue
            quadro, labels, fundo = self.icones_func[f.id]
            try:
                imagens = f.imagens_do_painel()
            except Exception:
                imagens = []
            if [n for n, _ in labels] != imagens:
                for _, moldura in labels:
                    moldura.destroy()
                labels[:] = []
                for n in imagens[:20]:
                    ft = miniaturas.foto(n, 22, 22, zoom_max=1.0)
                    moldura = tk.Frame(quadro, bg=CINZA)      # a cor da moldura = situacao
                    lb = tk.Label(moldura, bd=0, bg=fundo, cursor="hand2",
                                  **({"image": ft} if ft is not None else
                                     {"text": "?", "fg": "white", "width": 2}))
                    lb.image = ft
                    lb.pack(padx=2, pady=2)
                    for w in (moldura, lb):
                        w.bind("<Button-1>", lambda e, n=n: miniaturas.ampliar(self.root, n))
                    moldura.pack(side="left", padx=1, pady=(2, 0))
                    labels.append((n, moldura))
            for n, moldura in labels:
                v = f.icones.get(n) if f.ativa else None
                moldura.config(bg=CINZA if v is None else (VERDE if v else VERMELHO))

    def _atualizar_stats(self):
        linhas = estatisticas.resumo()
        if len(self._stats_lbl) != len(linhas):
            for w in self.quadro_stats.winfo_children():
                w.destroy()
            self._stats_lbl = []
            for i, (rot, _) in enumerate(linhas):
                lin, col = i % ((len(linhas) + 1) // 2), (i // ((len(linhas) + 1) // 2)) * 2
                tk.Label(self.quadro_stats, text=rot, bg=CARTAO, fg=SUAVE, font=(F, 9),
                         anchor="w").grid(row=lin, column=col, sticky="w", padx=(0, 6))
                v = tk.Label(self.quadro_stats, text="", bg=CARTAO, fg=TEXTO, font=(F, 9, "bold"),
                             anchor="e")
                v.grid(row=lin, column=col + 1, sticky="e", padx=(0, 16))
                self._stats_lbl.append(v)
        for v, (_, texto) in zip(self._stats_lbl, linhas):
            v.config(text=texto)

    def _atualizar_estado(self):
        vg = self.vigia
        jogo = vg.jogo()
        if not jogo or not vg.cfg.get("pausar_sem_foco", True):
            foco, cor = "Jogo em foco: não vigiado (configure em Vigia e alertas)", SUAVE
        elif vg.em_foco is None:
            foco, cor = "Jogo em foco: só no Windows", SUAVE
        elif vg.em_foco:
            foco, cor = "● Jogo em foco (%s)" % jogo, VERDE
        else:
            foco, cor = "● Jogo FORA de foco: pausado" if vg.pausado_por_foco else \
                "● Jogo fora de foco", LARANJA
        self.lbl_foco.config(text=foco, fg=cor)
        lidos = vg.leitura[0]
        eu = next((m for m in lidos if m["eu"]), None)
        morte = ("vigiando o seu HP (%s)" % ("--" if eu is None or eu["hp"] is None
                                            else "%.0f%%" % eu["hp"])) \
            if eu is not None and vg.cfg["morte"].get("ativo", True) else \
            "sem as barras do seu personagem (Heal/Recharge)"
        linhas = ["Morte: " + morte, "Desconexão: " + (vg.estado_dc or "...")]
        if vg.estado_janelas:
            import calibrar
            linhas.append("Janelas: " + ", ".join(
                "%s %s" % (calibrar.NOMES.get(j, j).split(" (")[0], e)
                for j, e in vg.estado_janelas.items()))
        com_alvo = next((f for f in self.funcoes
                         if getattr(f, "alvo", None) is not None and f.ativa), None)
        if com_alvo:
            linhas.append("Alvo: " + com_alvo.alvo.resumo())
        tela = getattr(self.ctrl, "tela_atual", None)
        if tela:
            linhas.append("Tela em foco: %s" % tela)
        self.lbl_estado.config(text="\n".join(linhas))
        self.lbl_combate.config(text="")

    def _atualizar_alerta(self):
        ativo = self.alarme.ativo
        if ativo and not self._alerta_visivel:
            self.faixa_alerta.pack(fill="x", padx=10, pady=(0, 6), after=self.lbl_foco)
            self._alerta_visivel = True
        elif not ativo and self._alerta_visivel:
            self.faixa_alerta.pack_forget()
            self._alerta_visivel = False
        if ativo:
            tipo, texto = ativo
            self.lbl_alerta.config(text="⚠  %s   (%s)" % (texto, NOMES_ALARME.get(tipo, tipo)))

    def _atualizar(self):
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == "log":
                    self.txt.config(state="normal")
                    self.txt.insert("end", dado + "\n")
                    self.txt.see("end")
                    self.txt.config(state="disabled")
                elif tipo == "parar":
                    self.parar_tudo()
                elif tipo == "start":
                    self.iniciar()
                elif tipo == "pause":
                    self.pausar()
                elif tipo == "alternar":
                    self.alternar_start()
                elif tipo == "diagnostico":
                    import ferramentas
                    ferramentas.salvar_diagnostico(self)
                elif tipo == "painel":
                    self.trazer_painel()
                elif tipo == "vigia":
                    self._evento_vigia(*dado)
                elif tipo == "conexao":
                    ok, info = dado
                    if ok:
                        self.lbl_conexao.config(
                            text="● Pico conectado (%s)" % info["port"], fg=VERDE)
                        self.avisar("Pico conectado em %s, firmware %s"
                                    % (info["port"], info.get("fw")))
                    else:
                        self.lbl_conexao.config(text="● Pico desconectado", fg=VERMELHO)
                        for f in self.funcoes:
                            f.desligar(parar_pico=False)
                        self.avisar("Pico desconectado: funções desligadas")
        except queue.Empty:
            pass
        try:
            self._mostrar_start()
            estatisticas.marcar_rodando(self.ctrl.rodando and any(f.ativa for f in self.funcoes))
            for f in self.funcoes:
                self.botoes[f.id].config(text="ON" if f.ativa else "OFF",
                                         bg=VERDE if f.ativa else CINZA,
                                         activebackground=VERDE if f.ativa else CINZA)
                self.contadores[f.id].config(text="%d execuções%s" % (
                    f.execucoes, "  |  " + f.status if f.status else ""))
            self._atualizar_estado()
            if not getattr(self, "_perfil_txt", None):
                import perfis
                self._perfil_txt = "Perfil: %s" % (perfis.perfil_do_pc() or "nenhum")
                self.btn_perfil.config(text=self._perfil_txt)
            self._atualizar_grupo()
            self._atualizar_icones()
            self._atualizar_stats()
            self._atualizar_alerta()
            x, y = posicao_cursor()
            self.lbl_cursor.config(text="cursor X=%d Y=%d" % (x, y))
        except tk.TclError:
            pass
        self.root.after(200, self._atualizar)


def autoteste():
    """AutomacaoPico.exe --teste : confere se o executavel tem tudo que precisa
    e grava o resultado em LOGS\\teste_executavel.txt (o gerar_executavel.bat
    mostra esse arquivo no final)."""
    import os
    import traceback
    linhas, falhas = [], 0

    def item(nome, fn):
        nonlocal falhas
        try:
            r = fn()
            linhas.append("OK    %s%s" % (nome, (": %s" % r) if r else ""))
        except Exception as e:                       # noqa: BLE001 - relatorio
            falhas += 1
            linhas.append("FALHA %s: %s" % (nome, e))
            linhas.append("      " + traceback.format_exc().strip().splitlines()[-1])

    item("pastas", lambda: (config.garantir_estrutura(), config.BASE)[1])
    item("numpy", lambda: __import__("numpy").__version__)
    item("opencv (cv2)", lambda: __import__("cv2").__version__)
    item("mss (captura de tela)", lambda: __import__("mss").__version__)
    item("pyserial", lambda: __import__("serial").__version__)
    item("portas seriais", lambda: ", ".join(p.device for p in
                                             __import__("serial.tools.list_ports",
                                                        fromlist=["x"]).comports()) or "nenhuma")
    item("captura de tela", lambda: "%dx%d" % Visao().capturar(
        {"left": 0, "top": 0, "width": 64, "height": 32}).shape[1::-1])
    item("funcoes.json", lambda: "%d funções" % len(carregar_definicoes()["funcoes"]))
    item("imagens", inventario)
    item("tkinter", lambda: tk.Tk().destroy())
    linhas.append("")
    linhas.append("RESULTADO: %s" % ("TUDO OK" if not falhas else "%d FALHA(S)" % falhas))
    os.makedirs(os.path.dirname(config.LOG_FILE), exist_ok=True)
    with open(os.path.join(os.path.dirname(config.LOG_FILE), "teste_executavel.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    return falhas


def _prioridade_baixa():
    """O jogo nunca perde desempenho por causa da automacao (Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)   # BELOW_NORMAL
        except (AttributeError, OSError):
            pass


def main():
    if "--teste" in sys.argv:
        sys.exit(1 if autoteste() else 0)
    _prioridade_baixa()
    try:
        config.garantir_estrutura()
        config.setup_logging()
        usar_pixels_reais()        # antes de criar a janela: coordenadas em pixels reais
        root = tk.Tk()
        Painel(root)
        root.mainloop()
    except Exception as e:
        # no executavel nao ha terminal: registra no log e mostra na tela
        log.exception("falha ao iniciar")
        try:
            messagebox.showerror("Automação Pico", "O programa não conseguiu iniciar:\n\n%s"
                                 "\n\nDetalhes em LOGS\\automation.log" % e)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
