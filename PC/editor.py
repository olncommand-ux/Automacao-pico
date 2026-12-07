"""editor.py - janela "Ajustar": altera regioes, imagens, teclas e tempos de
uma funcao direto pelo painel e grava em SEQUENCES/funcoes.json."""
import json
import os
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import config
from controller import posicao_cursor
from funcoes import gravar_definicoes
from funcoes.definicoes import etapa_padrao
from editor_cura import EditorCura
from editor_spoil import EditorSpoil
from editor_songs import EditorSongs
from vision import FOLGA, VisaoIndisponivel, localizar, unir_regioes

FONTE = ("Segoe UI", 9)


def selecionar_area(janelas, ao_terminar):
    """Esconde as janelas, deixa o usuario arrastar um retangulo na tela e
    chama ao_terminar(regiao) - ou ao_terminar(None) se cancelar (ESC ou
    botao direito). As janelas so voltam depois de ao_terminar."""
    mestre = janelas[0]
    for j in janelas:
        j.withdraw()
    ov = tk.Toplevel(mestre)
    ov.overrideredirect(True)
    ov.geometry("%dx%d+0+0" % (ov.winfo_screenwidth(), ov.winfo_screenheight()))
    ov.attributes("-alpha", 0.35)
    ov.attributes("-topmost", True)
    ov.configure(cursor="crosshair")
    cv = tk.Canvas(ov, bg="black", highlightthickness=0)
    cv.pack(fill="both", expand=True)
    cv.create_text(ov.winfo_screenwidth() // 2, 40, fill="white",
                   font=("Segoe UI", 16, "bold"),
                   text="Arraste para marcar a área  |  ESC ou botão direito cancela")
    estado = {}

    def concluir(regiao):
        ov.destroy()

        def depois():           # espera a tela "limpar" antes de fotografar
            try:
                ao_terminar(regiao)
            finally:
                for j in janelas:
                    j.deiconify()
        mestre.after(250, depois)

    def apertou(e):
        estado["x"], estado["y"] = e.x_root, e.y_root
        estado["cx"], estado["cy"] = e.x, e.y
        estado["ret"] = cv.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=2)

    def arrastou(e):
        if "ret" in estado:
            cv.coords(estado["ret"], estado["cx"], estado["cy"], e.x, e.y)

    def soltou(e):
        if "ret" not in estado:
            return
        left, top = min(estado["x"], e.x_root), min(estado["y"], e.y_root)
        largura, altura = abs(e.x_root - estado["x"]), abs(e.y_root - estado["y"])
        if largura < 4 or altura < 4:
            concluir(None)
        else:
            concluir({"left": int(left), "top": int(top),
                      "width": int(largura), "height": int(altura)})

    cv.bind("<ButtonPress-1>", apertou)
    cv.bind("<B1-Motion>", arrastou)
    cv.bind("<ButtonRelease-1>", soltou)
    cv.bind("<ButtonPress-3>", lambda e: concluir(None))
    ov.bind("<Escape>", lambda e: concluir(None))
    ov.focus_force()


def _sem_pasta(nome):
    return os.path.basename(str(nome).replace("\\", "/"))


def _numero(texto, rotulo, minimo=0.0, maximo=None):
    try:
        v = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError("'%s' deve ser um número" % rotulo)
    if v < minimo or (maximo is not None and v > maximo):
        raise ValueError("'%s' fora da faixa permitida" % rotulo)
    return int(v) if v == int(v) else v


NENHUM = "(nenhum)"

class CampoRegiao(tk.Frame):
    """Quatro campos (X, Y, largura, altura) + botao para marcar na tela."""

    def __init__(self, master, editor, regiao, permite_tela_inteira=False, ao_marcar=None):
        super().__init__(master)
        self.editor = editor
        self.ao_marcar = ao_marcar        # ajusta a regiao marcada (ex.: barra de HP)
        self.permite_tela_inteira = permite_tela_inteira
        self.vars = {}
        for i, (chave, rotulo) in enumerate((("left", "X"), ("top", "Y"),
                                             ("width", "Largura"), ("height", "Altura"))):
            tk.Label(self, text=rotulo, font=FONTE).grid(row=0, column=2 * i)
            v = tk.StringVar(value="" if regiao is None else str(regiao[chave]))
            tk.Entry(self, textvariable=v, width=6).grid(row=0, column=2 * i + 1, padx=(2, 8))
            self.vars[chave] = v
        tk.Button(self, text="Marcar região na tela", font=FONTE,
                  command=self.marcar).grid(row=0, column=8)
        self.inteira = tk.BooleanVar(value=regiao is None)
        if permite_tela_inteira:
            tk.Checkbutton(self, text="tela inteira", variable=self.inteira,
                           font=FONTE).grid(row=0, column=9, padx=6)

    def marcar(self):
        def pronto(regiao):
            if regiao:
                if self.ao_marcar is not None:
                    regiao = self.ao_marcar(regiao)
                self.definir(regiao)
        selecionar_area(self.editor.janelas(), pronto)

    def definir(self, regiao):
        self.inteira.set(False)
        for chave, v in self.vars.items():
            v.set(str(regiao[chave]))

    def obter(self):
        if self.permite_tela_inteira:
            if self.inteira.get():
                return None
        elif not any(v.get().strip() for v in self.vars.values()):
            return None                    # campos vazios = sem regiao
        r = {}
        for chave, v in self.vars.items():
            r[chave] = int(_numero(v.get(), "região", 0))
        if r["width"] < 1 or r["height"] < 1:
            raise ValueError("a região precisa ter largura e altura")
        return r


TELAS = ("qualquer", "1", "2")
BOTOES = ("RIGHT", "LEFT", "MIDDLE")


def _tela_salvar(texto):
    return int(texto) if texto in ("1", "2") else "qualquer"


class CampoPosicao(tk.Frame):
    """X, Y em pixels + botao "Capturar posicao" (contagem de 3 s: deixe o
    mouse parado no ponto desejado)."""

    def __init__(self, master, x=0, y=0):
        super().__init__(master)
        self.vx, self.vy = tk.StringVar(value=str(x)), tk.StringVar(value=str(y))
        tk.Label(self, text="X", font=FONTE).pack(side="left")
        tk.Entry(self, textvariable=self.vx, width=6).pack(side="left", padx=(2, 6))
        tk.Label(self, text="Y", font=FONTE).pack(side="left")
        tk.Entry(self, textvariable=self.vy, width=6).pack(side="left", padx=(2, 6))
        self.botao = tk.Button(self, text="Capturar posição", font=FONTE,
                               command=lambda: self._contar(3))
        self.botao.pack(side="left")

    def _contar(self, faltam):
        if faltam > 0:
            self.botao.config(text="Mouse no ponto... %d" % faltam, state="disabled")
            self.after(1000, lambda: self._contar(faltam - 1))
            return
        x, y = posicao_cursor()
        self.vx.set(str(x))
        self.vy.set(str(y))
        self.botao.config(text="Capturar posição", state="normal")

    def obter(self):
        return (int(_numero(self.vx.get(), "X", 0)), int(_numero(self.vy.get(), "Y", 0)))


class Editor(EditorCura, EditorSpoil, EditorSongs, tk.Toplevel):
    def __init__(self, painel, definicao):
        super().__init__(painel.root)
        self.painel = painel
        self.dados = painel.dados
        self.d = definicao
        self.tipo = definicao.get("tipo", "simples")
        self.title("Ajustar - " + definicao["nome"])
        self.resizable(True, True)       # a janela pode ser redimensionada
        self.minsize(420, 260)
        self.campos = {}
        # Barra de botoes (Salvar/Cancelar/Testar) presa EMBAIXO: fica sempre
        # visivel, mesmo em tela pequena. O resto rola com a barra lateral.
        self.barra_botoes = tk.Frame(self, padx=10, pady=8, relief="groove", bd=1)
        self.barra_botoes.pack(side="bottom", fill="x")
        area = tk.Frame(self)
        area.pack(side="top", fill="both", expand=True)
        self._rolagem = tk.Canvas(area, highlightthickness=0)
        import tema
        rolar = tema.rolagem(area, orient="vertical", command=self._rolagem.yview)
        self._rolagem.configure(yscrollcommand=rolar.set)
        rolar.pack(side="right", fill="y")
        self._rolagem.pack(side="left", fill="both", expand=True)
        self.corpo = tk.Frame(self._rolagem, padx=10, pady=8)
        self._janela_corpo = self._rolagem.create_window((0, 0), window=self.corpo, anchor="nw")
        self.corpo.bind("<Configure>", lambda e: self._rolagem.configure(
            scrollregion=self._rolagem.bbox("all")))
        # o conteudo acompanha a largura da janela
        self._rolagem.bind("<Configure>", lambda e: self._rolagem.itemconfigure(
            self._janela_corpo, width=max(e.width, self.corpo.winfo_reqwidth())))
        # roda do mouse rola a janela inteira
        self.bind("<MouseWheel>", lambda e: self._rolagem.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        self._linha_atual = 0

        # nome que aparece no painel: editavel em todas as funcoes
        self._campo("nome", "Nome no painel", definicao.get("nome"), 24)
        self.tela_cb = None
        if self.tipo != "alternar":
            self._rotulo("Só na tela (com Alternar telas ligado)")
            self.tela_cb = ttk.Combobox(self.corpo, values=TELAS, state="readonly", width=10)
            self.tela_cb.set(str(definicao.get("tela", "qualquer")))
            self.tela_cb.grid(row=self._linha_atual, column=1, sticky="w")
            self._linha_atual += 1

        if self.tipo == "alternar":
            self._montar_alternar()
        elif self.tipo == "autoloot":
            self._montar_autoloot()
        elif self.tipo == "next_target":
            self._montar_next_target()
        elif self.tipo == "atacar":
            self._montar_atacar()
        elif self.tipo in ("regras", "debuff"):
            self._montar_regras()
        elif self.tipo == "teclas":
            self._montar_teclas()
        elif self.tipo == "cura":
            self._montar_cura()
        elif self.tipo == "spoil":
            self._montar_spoil()
        elif self.tipo == "assist":
            self._montar_assist()
        elif self.tipo == "aoe":
            self._montar_aoe()
        else:
            self._montar_simples()

        barra = self.barra_botoes
        tk.Button(barra, text="Salvar", width=12, bg="#1e5e33", fg="white",
                  highlightbackground="#2e9e4f", activebackground="#2e9e4f", font=("Segoe UI", 10, "bold"), command=self.salvar).pack(side="right")
        tk.Button(barra, text="Cancelar", width=10,
                  command=self.destroy).pack(side="right", padx=6)
        tk.Button(barra, text="Testar agora", width=12,
                  command=self.testar).pack(side="left")
        self._tamanho_inicial()

    def _tamanho_inicial(self):
        """Abre com o tamanho do conteudo, mas nunca maior que a tela: o que
        nao couber fica acessivel pela barra de rolagem (Salvar sempre visivel)."""
        try:
            self.update_idletasks()
            larg = min(self.corpo.winfo_reqwidth() + 30, self.winfo_screenwidth() - 40)
            alt = min(self.corpo.winfo_reqheight() + self.barra_botoes.winfo_reqheight() + 10,
                      self.winfo_screenheight() - 100)
            self.geometry("%dx%d+20+20" % (max(larg, 420), max(alt, 260)))
        except (tk.TclError, TypeError, ValueError):
            pass

    # ------------------------------------------------------------ montagem
    def janelas(self):
        return [self.painel.root, self]

    def _rotulo(self, texto, pai=None):
        pai = pai or self.corpo
        tk.Label(pai, text=texto, font=FONTE, anchor="w").grid(
            row=self._linha_atual, column=0, sticky="w", pady=3, padx=(0, 8))

    def _campo(self, chave, rotulo, valor, largura=12, pai=None):
        pai = pai or self.corpo
        self._rotulo(rotulo, pai)
        v = tk.StringVar(value="" if valor is None else str(valor))
        tk.Entry(pai, textvariable=v, width=largura).grid(
            row=self._linha_atual, column=1, sticky="w")
        self.campos[chave] = v
        self._linha_atual += 1
        return v

    def _regiao(self, chave, rotulo, regiao, inteira=False, pai=None, ao_marcar=None):
        pai = pai or self.corpo
        self._rotulo(rotulo, pai)
        c = CampoRegiao(pai, self, regiao, inteira, ao_marcar)
        c.grid(row=self._linha_atual, column=1, columnspan=3, sticky="w")
        self.campos[chave] = c
        self._linha_atual += 1

    def _extras(self, chave, pai=None, pasta=None, lista=False, recapturar=None, coluna=3):
        """Miniatura(s) + Escolher... ao lado do campo de imagem 'chave' (linha anterior)."""
        import miniaturas
        f = miniaturas.extras(pai or self.corpo, self.campos[chave], pasta, recapturar, lista)
        f.grid(row=self._linha_atual - 1, column=coluna, sticky="w")
        return f

    def _botao(self, texto, comando, pai=None, coluna=2):
        tk.Button(pai or self.corpo, text=texto, font=FONTE, command=comando).grid(
            row=self._linha_atual - 1, column=coluna, sticky="w", padx=6)

    def _grupo(self, titulo):
        g = tk.LabelFrame(self.corpo, text=titulo, padx=8, pady=6, font=FONTE)
        g.grid(row=self._linha_atual, column=0, columnspan=4, sticky="we", pady=6)
        self._linha_atual += 1
        return g

    def _montar_autoloot(self):
        """Quando o alvo morre: tecla de loot N vezes, antes do proximo alvo."""
        self._campo("tecla", "Tecla de loot", self.d.get("tecla", "F4"))
        self._campo("vezes", "Quantas vezes", self.d.get("vezes", 4), 6)
        self._campo("intervalo_s", "Intervalo entre os toques (s)", self.d.get("intervalo_s", 0.3), 6)
        self._campo("espera_depois_s", "Esperar depois do loot (s)",
                    self.d.get("espera_depois_s", 0), 6)
        self._campo("limite_s", "Seguir para o próximo alvo após (s), se não conseguir lootear",
                    self.d.get("limite_s", 5), 6)
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=(
            "Age só quando aparece a imagem de morto (editada no Ajustar do Next Target).\n"
            "O Next Target espera o loot terminar antes de chamar o próximo alvo.")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self._linha_atual += 1

    def _montar_atacar(self):
        """Atacar: lista de teclas de ataque. As listas de alvo sao do Next Target."""
        from funcoes.atacar import teclas_de_ataque
        g = self._grupo("Teclas de ataque (só as marcadas são apertadas, cada uma no seu intervalo)")
        self.quadro_teclas = g
        self.teclas = []
        for i, t in enumerate(("Ativa", "Tecla", "A cada (s)")):
            tk.Label(g, text=t, font=FONTE).grid(row=0, column=i, sticky="w", padx=3)
        for t in teclas_de_ataque(self.d):
            self._adicionar_tecla(t.get("tecla", ""), t.get("a_cada_s", 1), t.get("ativa", True))
        tk.Button(self.corpo, text="+ Adicionar tecla de ataque", font=FONTE,
                  command=lambda: self._adicionar_tecla("", 1, True)).grid(
            row=self._linha_atual, column=0, sticky="w")
        self._linha_atual += 1
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=(
            "As listas de atacar e de não atacar, a região do alvo e a imagem\n"
            "de morto são editadas no Ajustar do Next Target.")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self._linha_atual += 1

    def _montar_next_target(self):
        cb, d = self.dados["combate"], self.d
        self._campo("tecla", "Tecla de próximo alvo", d.get("tecla"))
        self._campo("intervalo_s", "Intervalo entre toques (s)", d.get("intervalo_s", 2))

        g = self._grupo("Alvo: o que atacar e o que pular")
        self.qualquer_alvo = tk.BooleanVar(value=cb.get("modo_alvo", "lista") != "lista")
        tk.Checkbutton(g, text="Atacar qualquer alvo, menos os da lista de NÃO atacar "
                       "(desmarcado: atacar só os da lista de ATACAR)",
                       variable=self.qualquer_alvo, font=FONTE).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w")
        self._linha_atual += 1
        self._regiao("hp_regiao", "Região da barra de HP", cb.get("regiao_hp"), pai=g,
                     ao_marcar=self._ajustar_barra_hp)
        self._botao("Testar HP", self.testar_hp, g, coluna=4)
        tk.Label(g, font=FONTE, fg="#9c917a", justify="left", text=(
            "A barra de HP vermelha visível = há um alvo vivo. Marque a região com um monstro de "
            "HP CHEIO selecionado:\nela se ajusta sozinha à barra.")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w")
        self._linha_atual += 1
        self._regiao("regiao", "Região do alvo (imagens)", cb.get("regiao"), pai=g)
        self._campo("alvos", "ATACAR (só no modo da lista; separados por vírgula)",
                    ", ".join(cb.get("alvos") or []), 40, g)
        self._botao("Capturar novo alvo", self.capturar_alvo, g)
        self._extras("alvos", g, lista=True)
        self._campo("nao_atacar", "NÃO atacar (separados por vírgula)",
                    ", ".join(cb.get("nao_atacar") or []), 40, g)
        self._botao("Capturar novo (não atacar)",
                    lambda: self.capturar_alvo("nao_atacar"), g)
        self._extras("nao_atacar", g, lista=True)
        self._campo("tecla_cancelar", "Tecla de cancelar, para alvo de não atacar (vazio = nenhuma)",
                    cb.get("tecla_cancelar", ""), 12, g)
        self._campo("imagem_morto", "Imagem de alvo morto", cb.get("imagem_morto"), 20, g)
        self._botao("Capturar imagem", lambda: self.capturar(self.campos["imagem_morto"].get()), g)
        self._extras("imagem_morto", g,
                     recapturar=lambda: self.capturar(self.campos["imagem_morto"].get()))
        self._campo("confianca", "Semelhança mínima (0 a 1)",
                    cb.get("confianca", config.CONFIANCA), 6, g)

        hp = d.get("hp_parado") or {}
        g = self._grupo("HP parado: se o HP não cair, procura outro alvo")
        self._campo("hp_apos_s", "Conferir o HP após (s, 0 = desligado)",
                    hp.get("apos_s", 0), 6, g)
        self._campo("hp_cheio_pct", "Trocar de alvo se o HP ainda estiver acima de (%)",
                    hp.get("cheio_pct", 98), 6, g)

        g = self._grupo("Sem alvo: tecla alternativa")
        self._campo("tentativas_sem_alvo", "Tentativas seguidas sem alvo válido (0 = desligado)",
                    d.get("tentativas_sem_alvo", 5), 6, g)
        self._campo("tecla_sem_alvo", "Tecla a apertar ao esgotar as tentativas",
                    d.get("tecla_sem_alvo", "F5"), 12, g)
        self._campo("espera_sem_alvo_s", "Esperar depois dessa tecla (s)",
                    d.get("espera_sem_alvo_s", 1), 6, g)

        g = self._grupo("Limite de tempo")
        self._campo("desistir_apos_s", "Desistir do alvo após (s de ataque, 0 = nunca)",
                    d.get("desistir_apos_s", 0), 6, g)

    def _montar_simples(self):
        c = self.d.get("condicao")
        if c is not None:
            g = self._grupo("Imagem que dispara a função")
            self._campo("imagem", "Nome da imagem", c.get("imagem"), 20, g)
            self._botao("Capturar imagem", lambda: self.capturar(self.campos["imagem"].get()), g)
            self._extras("imagem", g, recapturar=lambda: self.capturar(self.campos["imagem"].get()))
            self._regiao("regiao", "Onde procurar", c.get("regiao"), True, g)
            self._rotulo("Agir quando a imagem estiver", g)
            self.quando = ttk.Combobox(g, values=("ausente", "presente"),
                                       state="readonly", width=10)
            self.quando.set(c.get("quando", "ausente"))
            self.quando.grid(row=self._linha_atual, column=1, sticky="w")
            self._linha_atual += 1
            self._campo("confianca", "Semelhança mínima (0 a 1)",
                        c.get("confianca", config.CONFIANCA), 6, g)
            self._campo("checar_a_cada_s", "Checar a cada (s)",
                        self.d.get("checar_a_cada_s", 1), 6, g)
        if self.d.get("a_cada_s"):
            self._campo("a_cada_s", "Repetir a cada (s)", self.d["a_cada_s"], 6)
        else:
            self._campo("intervalo_s", "Esperar depois de agir (s)",
                        self.d.get("intervalo_s", 1), 6)
        passos = self.d.get("passos", [])
        self.passos_txt = None
        if len(passos) == 1 and passos[0].get("command") == "key_press" \
                and isinstance(passos[0].get("key"), str):
            self._campo("tecla", "Tecla", passos[0]["key"])
            if "duration_ms" in passos[0]:
                self._campo("duration_ms", "Tempo da tecla pressionada (ms)",
                            passos[0]["duration_ms"], 6)
        else:
            self._rotulo("Passos (JSON)")
            self.passos_txt = tk.Text(self.corpo, width=62, height=8, font=("Consolas", 9))
            self.passos_txt.insert("1.0", json.dumps(passos, indent=2, ensure_ascii=False))
            self.passos_txt.grid(row=self._linha_atual, column=1, columnspan=3, sticky="w")
            self._linha_atual += 1

    def _montar_regras(self):
        """Lista de regras: cada uma com imagem, regiao, semelhanca e tecla."""
        if self.tipo != "debuff":         # o DEBUFF age a cada alvo novo, nao por tempo
            self._campo("checar_a_cada_s", "Checar a cada (s)",
                        self.d.get("checar_a_cada_s", 1), 6)
        self.e_bufar = self.d.get("id") == "bufar" and self.tipo == "regras"
        self._campo("espera_entre_s", "Intervalo entre um buff e outro (s) - a rotina e o assist "
                    "seguem nesse tempo" if self.e_bufar else "Pausa entre uma tecla e outra (s)",
                    self.d.get("espera_entre_s", 0.3), 6)
        if self.e_bufar:
            self.um_por_vez = tk.BooleanVar(value=bool(self.d.get("um_buff_por_vez", True)))
            self.assist_depois = tk.BooleanVar(value=bool(self.d.get("assist_depois_do_buff", True)))
            linha = tk.Frame(self.corpo)
            linha.grid(row=self._linha_atual, column=0, columnspan=4, sticky="w")
            tk.Checkbutton(linha, text="Um buff por vez", variable=self.um_por_vez,
                           font=FONTE).pack(side="left")
            tk.Checkbutton(linha, text="Apertar o assist (função Assist) depois de cada buff",
                           variable=self.assist_depois, font=FONTE).pack(side="left", padx=10)
            self._linha_atual += 1
            self._campo("leituras_antes_de_agir", "Leituras ausentes seguidas antes de agir",
                        self.d.get("leituras_antes_de_agir", 2), 6)
            self.diag = tk.BooleanVar(value=bool(self.d.get("diagnostico", False)))
            tk.Checkbutton(self.corpo, text="Modo diagnóstico (grava capturas e notas em "
                           "LOGS\\diagnostico)", variable=self.diag, font=FONTE).grid(
                row=self._linha_atual, column=0, columnspan=4, sticky="w")
            self._linha_atual += 1
        if self.tipo == "debuff":
            self._campo("limite_s", "Liberar o ataque após (s), se o DEBUFF não terminar",
                        self.d.get("limite_s", 8), 6)
            tk.Label(self.corpo, text="Região do chat (mensagens de sucesso)", font=FONTE,
                     anchor="w").grid(row=self._linha_atual, column=0, sticky="w", pady=3)
            self.debuff_chat = CampoRegiao(self.corpo, self, self.d.get("regiao_mensagem"))
            self.debuff_chat.grid(row=self._linha_atual, column=1, columnspan=3, sticky="w")
            self._linha_atual += 1
            explicacao = ("A cada alvo novo, aplica as regras em ordem e só então libera o Atacar.\n"
                          "Alvos: mobs que recebem o debuff (vazio = todos). Mensagem: imagem do chat "
                          "quando pega (confere e tenta de novo).\nReaplicar: com o mesmo mob vivo, "
                          "a cada N s (0 = não). Espera = conjuração.")
        else:
            explicacao = ("Cada regra: quando a imagem estiver presente/ausente na região dela, "
                          "aperta a tecla dela e espera antes de conferir de novo.")
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=explicacao).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(6, 2))
        self._linha_atual += 1
        # lista de regras (a janela inteira rola, entao a lista nao tem rolagem propria)
        self.quadro_regras = tk.Frame(self.corpo)
        self.quadro_regras.grid(row=self._linha_atual, column=0, columnspan=4, sticky="nsew")
        self.corpo.grid_columnconfigure(3, weight=1)
        self._linha_atual += 1
        self.regras = []
        for r in self.d.get("regras", []):
            self._adicionar_regra(r)
        tk.Button(self.corpo, text="+ Adicionar regra", font=FONTE,
                  command=self._nova_regra).grid(row=self._linha_atual, column=0, sticky="w",
                                                 pady=(4, 0))
        self._linha_atual += 1
        if self.e_bufar:
            self._montar_songs()

    def _nova_regra(self):
        """Regra nova, copiando regiao/semelhanca/espera da ultima para agilizar."""
        modelo = {"imagem": "", "tecla": "", "regiao": None, "confianca": config.CONFIANCA,
                  "quando": "ausente" if self.tipo == "debuff" else "presente",
                  "espera_s": 1, "ativa": True, "tela": "qualquer"}
        vivas = [x for x in self.regras if x["existe"]]
        if vivas:
            u = vivas[-1]
            try:
                modelo["regiao"] = u["regiao"].obter()
            except ValueError:
                pass
            modelo.update(confianca=u["confianca"].get(), quando=u["quando"].get(),
                          espera_s=u["espera_s"].get(), tela=u["tela"].get())
            if "confirmar" in u and u["confirmar"].get():
                modelo.update(confirmar_min=u["confirmar_min"].get(),
                              confirmar_em_s=u["confirmar_em_s"].get(),
                              espera_falha_s=u["espera_falha_s"].get())
        self._adicionar_regra(modelo)

    def _adicionar_regra(self, r):
        bloco = tk.LabelFrame(self.quadro_regras, padx=6, pady=4, font=FONTE,
                              text="Regra %d" % (len(self.regras) + 1))
        bloco.pack(fill="x", pady=3, padx=2)
        l1, l2 = tk.Frame(bloco), tk.Frame(bloco)
        l1.pack(fill="x")
        l2.pack(fill="x", pady=(4, 0))
        reg = {"existe": True, "nome": r.get("nome"),
               "ativa": tk.BooleanVar(value=bool(r.get("ativa", True))),
               "imagem": tk.StringVar(value=r.get("imagem", "")),
               "tecla": tk.StringVar(value=r.get("tecla", "")),
               "confianca": tk.StringVar(value=str(r.get("confianca", config.CONFIANCA))),
               "espera_s": tk.StringVar(value=str(r.get("espera_s", 1)))}

        def rotulo(pai, texto):
            tk.Label(pai, text=texto, font=FONTE).pack(side="left", padx=(8, 2))

        tk.Checkbutton(l1, text="Ativa", variable=reg["ativa"], font=FONTE).pack(side="left")
        rotulo(l1, "Imagem")
        tk.Entry(l1, textvariable=reg["imagem"], width=16).pack(side="left")
        tk.Button(l1, text="Capturar imagem", font=FONTE,
                  command=lambda: self.capturar(reg["imagem"].get(), "", reg["regiao"])
                  ).pack(side="left", padx=4)
        import miniaturas
        miniaturas.extras(l1, reg["imagem"], recapturar=lambda: self.capturar(
            reg["imagem"].get(), "", reg["regiao"])).pack(side="left")
        rotulo(l1, "Quando")
        reg["quando"] = ttk.Combobox(l1, values=("presente", "ausente"),
                                     state="readonly", width=9)
        reg["quando"].set(r.get("quando", "presente"))
        reg["quando"].pack(side="left")
        rotulo(l1, "Tecla")
        tk.Entry(l1, textvariable=reg["tecla"], width=13).pack(side="left")
        rotulo(l1, "Mín.")
        tk.Entry(l1, textvariable=reg["confianca"], width=5).pack(side="left")
        rotulo(l1, "Espera (s)")
        tk.Entry(l1, textvariable=reg["espera_s"], width=5).pack(side="left")

        tk.Label(l2, text="Região", font=FONTE).pack(side="left", padx=(0, 6))
        reg["regiao"] = CampoRegiao(l2, self, r.get("regiao"), True)
        reg["regiao"].pack(side="left")

        l3 = tk.Frame(bloco)
        l3.pack(fill="x", pady=(4, 0))
        tk.Label(l3, text="Só na tela", font=FONTE).pack(side="left")
        reg["tela"] = ttk.Combobox(l3, values=TELAS, state="readonly", width=9)
        reg["tela"].set(str(r.get("tela", "qualquer")))
        reg["tela"].pack(side="left", padx=(2, 12))
        clicar = r.get("clicar") if isinstance(r.get("clicar"), dict) else {}
        reg["clicar"] = tk.BooleanVar(value=bool(clicar.get("x") or clicar.get("y")))
        tk.Checkbutton(l3, text="Clicar antes da tecla em", variable=reg["clicar"],
                       font=FONTE).pack(side="left")
        reg["posicao"] = CampoPosicao(l3, clicar.get("x", 0), clicar.get("y", 0))
        reg["posicao"].pack(side="left", padx=4)
        reg["botao"] = ttk.Combobox(l3, values=BOTOES, state="readonly", width=8)
        reg["botao"].set(clicar.get("botao", "RIGHT"))
        reg["botao"].pack(side="left")

        if self.tipo == "debuff":
            l5 = tk.Frame(bloco)
            l5.pack(fill="x", pady=(4, 0))
            reg["alvos"] = tk.StringVar(value=", ".join(r.get("alvos") or []))
            reg["mensagem"] = tk.StringVar(value=r.get("mensagem_sucesso", ""))
            reg["tentativas"] = tk.StringVar(value=str(r.get("tentativas", 2)))
            reg["reaplicar"] = tk.StringVar(value=str(r.get("reaplicar_s", 25)))
            rotulo(l5, "Alvos (vazio = todos)")
            tk.Entry(l5, textvariable=reg["alvos"], width=22).pack(side="left")
            tk.Button(l5, text="+ Capturar alvo", font=FONTE,
                      command=lambda: self._capturar_alvo_debuff(reg)).pack(side="left", padx=4)
            miniaturas.extras(l5, reg["alvos"], lista=True).pack(side="left")
            rotulo(l5, "Mensagem")
            tk.Entry(l5, textvariable=reg["mensagem"], width=14).pack(side="left")
            tk.Button(l5, text="Capturar", font=FONTE,
                      command=lambda: self._capturar_msg_debuff(reg)).pack(side="left", padx=4)
            miniaturas.extras(l5, reg["mensagem"],
                              recapturar=lambda: self._capturar_msg_debuff(reg)).pack(side="left")
            rotulo(l5, "Tentativas")
            tk.Entry(l5, textvariable=reg["tentativas"], width=3).pack(side="left")
            rotulo(l5, "Reaplicar (s)")
            tk.Entry(l5, textvariable=reg["reaplicar"], width=4).pack(side="left")

        if self.tipo == "regras":
            # confirmacao depois de apertar (ex.: o buff realmente entrou?)
            l4 = tk.Frame(bloco)
            l4.pack(fill="x", pady=(4, 0))
            try:                              # aceita "0,9" vindo de outra regra
                minimo = float(str(r.get("confirmar_min") or 0).replace(",", "."))
            except ValueError:
                minimo = 0.9
            reg["confirmar"] = tk.BooleanVar(value=minimo > 0)
            reg["confirmar_min"] = tk.StringVar(value=str(r.get("confirmar_min")
                                                          or r.get("confirmar_guardado") or 0.9))
            reg["confirmar_em_s"] = tk.StringVar(value=str(r.get("confirmar_em_s", 3)))
            reg["espera_falha_s"] = tk.StringVar(value=str(r.get("espera_falha_s", 3)))
            tk.Checkbutton(l4, text="Confirmar depois de apertar: imagem com nota ≥",
                           variable=reg["confirmar"], font=FONTE).pack(side="left")
            tk.Entry(l4, textvariable=reg["confirmar_min"], width=5).pack(side="left")
            tk.Label(l4, text="em até (s)", font=FONTE).pack(side="left", padx=(6, 2))
            tk.Entry(l4, textvariable=reg["confirmar_em_s"], width=5).pack(side="left")
            tk.Label(l4, text="se falhar, tentar de novo em (s)", font=FONTE).pack(
                side="left", padx=(6, 2))
            tk.Entry(l4, textvariable=reg["espera_falha_s"], width=5).pack(side="left")

        def remover():
            reg["existe"] = False
            bloco.pack_forget()
        tk.Button(l2, text="Remover", font=FONTE, command=remover).pack(side="right")
        tk.Button(l2, text="Testar", font=FONTE,
                  command=lambda: self.testar([reg])).pack(side="right", padx=4)
        self.regras.append(reg)

    def _ler_regra(self, reg):
        """Valores de uma regra da tela, validados. Levanta ValueError."""
        imagem, tecla = reg["imagem"].get().strip(), reg["tecla"].get().strip()
        if not tecla or (not imagem and self.tipo != "debuff"):
            raise ValueError("cada regra precisa de imagem e tecla")
        return {"nome": reg["nome"] if reg["nome"] and _sem_pasta(reg["nome"]) ==
                _sem_pasta(imagem) else (_sem_pasta(imagem) or tecla),
                "imagem": imagem, "regiao": reg["regiao"].obter(),
                "confianca": _numero(reg["confianca"].get(), "mínimo (%s)" % (imagem or tecla), 0, 1),
                "quando": reg["quando"].get(), "tecla": tecla,
                "espera_s": _numero(reg["espera_s"].get(), "espera (%s)" % (imagem or tecla)),
                "ativa": bool(reg["ativa"].get()),
                "tela": _tela_salvar(reg["tela"].get()),
                "clicar": self._ler_clique(reg, imagem),
                **self._ler_confirmacao(reg, imagem or tecla),
                **self._ler_extras_debuff(reg, imagem or tecla)}

    def _ler_extras_debuff(self, reg, nome):
        if "alvos" not in reg:
            return {}
        return {"alvos": [a.strip() for a in reg["alvos"].get().split(",") if a.strip()],
                "mensagem_sucesso": reg["mensagem"].get().strip(),
                "tentativas": int(_numero(reg["tentativas"].get(), "tentativas (%s)" % nome, 1, 20)),
                "reaplicar_s": _numero(reg["reaplicar"].get(), "reaplicar (%s)" % nome, 0)}

    def _capturar_alvo_debuff(self, reg):
        nome = simpledialog.askstring("Mob do debuff", "Nome do mob (sem formato):", parent=self)
        if not nome or not nome.strip():
            return
        nome = nome.strip()

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(nome, regiao, "debuff")
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar", str(e), parent=self)
                return
            chave = "debuff/" + nome
            atuais = [a.strip() for a in reg["alvos"].get().split(",") if a.strip()]
            if chave not in atuais:
                atuais.append(chave)
            reg["alvos"].set(", ".join(atuais))
            self.painel.avisar("Mob '%s' gravado em %s" % (nome, caminho))
        selecionar_area(self.janelas(), pronto)

    def _capturar_msg_debuff(self, reg):
        nome = reg["mensagem"].get().strip() or (
            "debuff_ok_" + (reg["tecla"].get().strip() or "skill").lower())
        if "/" not in nome:
            nome = "debuff/" + nome
        reg["mensagem"].set(nome)
        sub, base = nome.rsplit("/", 1)
        self.capturar(base, sub, self.debuff_chat)

    @staticmethod
    def _ler_confirmacao(reg, nome):
        if "confirmar" not in reg:
            return {}
        if not reg["confirmar"].get():
            guardado = str(reg["confirmar_min"].get()).replace(",", ".")
            try:
                return {"confirmar_min": 0, "confirmar_guardado": float(guardado)}
            except ValueError:
                return {"confirmar_min": 0}
        return {"confirmar_min": _numero(reg["confirmar_min"].get(), "confirmar (%s)" % nome, 0.01, 1),
                "confirmar_em_s": _numero(reg["confirmar_em_s"].get(), "confirmar em (%s)" % nome, 0.1),
                "espera_falha_s": _numero(reg["espera_falha_s"].get(),
                                          "tentar de novo em (%s)" % nome, 0.1)}

    @staticmethod
    def _ler_clique(reg, imagem):
        if not reg["clicar"].get():
            return None
        x, y = reg["posicao"].obter()
        if not x and not y:
            raise ValueError("capture a posição do clique da regra '%s'" % imagem)
        return {"x": x, "y": y, "botao": reg["botao"].get()}

    def _montar_assist(self):
        self._campo("tecla", "Tecla de assist", self.d.get("tecla", "F12"), 13)
        self._campo("intervalo_s", "Sem alvo: apertar a cada (s)", self.d.get("intervalo_s", 0.5), 6)
        self._campo("confirmar_s", "Confirmar o alvo do líder após (s) (0 = não)",
                    self.d.get("confirmar_s", 0.8), 6)
        self._campo("hp_parado_s", "HP do alvo parado por (s): cancela e dá assist (0 = não)",
                    self.d.get("hp_parado_s", 3), 6)
        self._campo("limite_s", "Limite de tempo por alvo (s) (0 = não)", self.d.get("limite_s", 0), 6)
        self._membro_do_grupo()
        self._campo("clicar_apos_s", "... depois de quantos segundos sem alvo",
                    self.d.get("clicar_apos_s", 3), 6)
        tk.Label(self.corpo, text="Botão do clique", font=FONTE, anchor="w").grid(
            row=self._linha_atual, column=0, sticky="w", pady=3)
        self.assist_botao = ttk.Combobox(self.corpo, values=("RIGHT", "LEFT"), state="readonly", width=8)
        self.assist_botao.set(self.d.get("clicar_botao", "RIGHT"))
        self.assist_botao.grid(row=self._linha_atual, column=1, sticky="w")
        self._linha_atual += 1
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=(
            "Sem alvo: aperta a tecla de assist. Com alvo: Atacar/SPOIL/DEBUFF agem até o mob "
            "morrer;\ndepois espera o Sweep/Auto Loot e volta a dar assist. Usa a lista de NÃO "
            "atacar e a\nregião do alvo do Next Target. Alvo com nick do grupo (Heal/Recharge) "
            "não é atacado.\nLigar o Assist desliga o Next Target (e vice-versa). O nick do membro "
            "para o clique vem do Heal/Recharge\n(cadastre lá o nick dele e a janela do grupo).")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(6, 2))
        self._linha_atual += 1

    def _montar_aoe(self):
        """AOE: segue o lider pelo assist; no mob dele usa as skills por ate X s."""
        self._campo("tecla", "Tecla de assist (seguir o líder)", self.d.get("tecla", "F12"), 13)
        self._campo("intervalo_s", "Sem mob: apertar o assist a cada (s)",
                    self.d.get("intervalo_s", 1), 6)
        self._campo("espera_inicial_s", "Mob novo: esperar antes da 1ª skill (s)",
                    self.d.get("espera_inicial_s", 0.5), 6)
        self._campo("tempo_max_s", "Usar as skills por até (s) — depois assist de novo (0 = não)",
                    self.d.get("tempo_max_s", 5), 6)
        self._campo("confirmar_s", "Confirmar o alvo do líder após (s) (0 = não)",
                    self.d.get("confirmar_s", 0.8), 6)
        self._campo("hp_parado_s", "HP do alvo parado por (s): cancela e dá assist (0 = não)",
                    self.d.get("hp_parado_s", 3), 6)
        self._membro_do_grupo()
        self._campo("clicar_apos_s", "... depois de quantos segundos sem alvo",
                    self.d.get("clicar_apos_s", 3), 6)
        tk.Label(self.corpo, text="Botão do clique", font=FONTE, anchor="w").grid(
            row=self._linha_atual, column=0, sticky="w", pady=3)
        self.assist_botao = ttk.Combobox(self.corpo, values=("RIGHT", "LEFT"), state="readonly",
                                         width=8)
        self.assist_botao.set(self.d.get("clicar_botao", "RIGHT"))
        self.assist_botao.grid(row=self._linha_atual, column=1, sticky="w")
        self._linha_atual += 1
        from funcoes.aoe import skills_padrao
        g = self._grupo("Skills de ataque (em ordem de prioridade: usa a 1ª que estiver pronta)")
        self.quadro_skills = g
        self.skills_aoe = []
        for i, t in enumerate(("Ativa", "Nome", "Tecla", "Recarga (s)")):
            tk.Label(g, text=t, font=FONTE).grid(row=0, column=i, sticky="w", padx=3)
        for s in self.d.get("skills", skills_padrao()):
            if isinstance(s, dict):
                self._adicionar_skill(s)
        tk.Button(self.corpo, text="+ Adicionar skill", font=FONTE,
                  command=lambda: self._adicionar_skill({"nome": "", "tecla": "",
                                                         "intervalo_s": 1, "ativa": True})
                  ).grid(row=self._linha_atual, column=0, sticky="w")
        self._linha_atual += 1
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=(
            "Líder sem mob: aperta o assist (fica com o líder selecionado e o segue).\n"
            "Líder pegou um mob: espera, usa as skills por até X s ou até o mob morrer; depois "
            "aperta o assist de novo:\nse for o MESMO mob, bate até matar; se o líder trocou de "
            "mob, recomeça no novo.\nUsa a lista de NÃO atacar do Next Target; membro do grupo "
            "nunca é atacado.\nLigar o AOE desliga o Assist e o Next Target.")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(6, 2))
        self._linha_atual += 1

    def _adicionar_skill(self, s):
        g = self.quadro_skills
        linha = len(self.skills_aoe) + 1
        reg = {"ativa": tk.BooleanVar(value=bool(s.get("ativa", True))),
               "nome": tk.StringVar(value=s.get("nome", "")),
               "tecla": tk.StringVar(value=s.get("tecla", "")),
               "intervalo_s": tk.StringVar(value=str(s.get("intervalo_s", 1))), "existe": True}
        widgets = [tk.Checkbutton(g, variable=reg["ativa"]),
                   tk.Entry(g, textvariable=reg["nome"], width=16),
                   tk.Entry(g, textvariable=reg["tecla"], width=10),
                   tk.Entry(g, textvariable=reg["intervalo_s"], width=8)]

        def mover(delta):
            vivos = [x for x in self.skills_aoe if x["existe"]]
            i = vivos.index(reg)
            j = i + delta
            if 0 <= j < len(vivos):
                chaves = ("ativa", "nome", "tecla", "intervalo_s")
                a = {k: vivos[i][k].get() for k in chaves}
                b = {k: vivos[j][k].get() for k in chaves}
                for k in chaves:
                    vivos[i][k].set(b[k])
                    vivos[j][k].set(a[k])

        def remover():
            reg["existe"] = False
            for w in widgets:
                w.grid_remove()
        widgets += [tk.Button(g, text="▲", font=FONTE, command=lambda: mover(-1)),
                    tk.Button(g, text="▼", font=FONTE, command=lambda: mover(1)),
                    tk.Button(g, text="Remover", font=FONTE, command=remover)]
        for col, w in enumerate(widgets):
            w.grid(row=linha, column=col, padx=3, pady=2, sticky="w")
        self.skills_aoe.append(reg)

    def _ler_skills(self):
        saida = []
        for r in self.skills_aoe:
            if not r["existe"]:
                continue
            tecla = r["tecla"].get().strip()
            nome = r["nome"].get().strip()
            if not tecla and not nome:
                continue
            if not tecla:
                raise ValueError("skill '%s' sem tecla" % nome)
            try:
                intervalo = float(r["intervalo_s"].get().strip().replace(",", "."))
            except ValueError:
                raise ValueError("recarga da skill '%s' deve ser um número" % (nome or tecla))
            saida.append({"nome": nome, "tecla": tecla, "intervalo_s": intervalo,
                          "ativa": bool(r["ativa"].get())})
        if not any(s["ativa"] for s in saida):
            raise ValueError("deixe pelo menos uma skill ativa")
        return saida

    def _membros_cura(self):
        """(membros, regiao, confianca) do grupo cadastrado no Heal/Recharge."""
        for d in self.dados.get("funcoes", []):
            if isinstance(d, dict) and d.get("tipo") == "cura":
                g = d.get("grupo") or {}
                return ([m for m in g.get("membros", []) if isinstance(m, dict) and m.get("nome")],
                        g.get("regiao"), float(g.get("confianca", 0.7)))
        return [], None, 0.7

    def _membro_do_grupo(self):
        """Lista com os membros do Heal/Recharge (como la) + nick + Testar clique."""
        import miniaturas
        membros, _, _ = self._membros_cura()
        nomes = [m["nome"] for m in membros]
        atual = (self.d.get("clicar_membro", "YourBro") or "").strip()
        atual = next((n for n in nomes if n.lower() == atual.lower()), atual) or NENHUM
        self._rotulo("Sem alvo: clicar no nick do membro do grupo", self.corpo)
        v = tk.StringVar(value=atual)
        self.campos["clicar_membro"] = v
        linha = tk.Frame(self.corpo)
        linha.grid(row=self._linha_atual, column=1, columnspan=3, sticky="w")
        cb = ttk.Combobox(linha, textvariable=v, values=[NENHUM] + nomes, state="readonly",
                          width=20)
        cb.pack(side="left")
        nick = tk.StringVar(value=self._nick_de(v.get()))
        mini = miniaturas.Miniatura(linha, nick)
        mini.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: nick.set(self._nick_de(v.get())))
        tk.Button(linha, text="Testar clique", font=FONTE,
                  command=self.testar_assist).pack(side="left", padx=4)
        if not nomes:
            tk.Label(linha, text="cadastre os membros no Heal/Recharge", fg="#e06a5c",
                     font=FONTE).pack(side="left", padx=6)
        self._linha_atual += 1

    def _nick_de(self, nome):
        membros, _, _ = self._membros_cura()
        return next((m.get("nick", "") for m in membros
                     if m["nome"].lower() == (nome or "").lower()), "")

    def testar_assist(self):
        """Procura o nick do membro escolhido na janela do grupo (NAO clica)."""
        nome = self.campos["clicar_membro"].get().strip()
        if not nome or nome == NENHUM:
            messagebox.showinfo("Testar clique", "Nenhum membro escolhido: o Assist não clica.",
                                parent=self)
            return
        membros, regiao, conf = self._membros_cura()
        nick = self._nick_de(nome)
        if not nick:
            messagebox.showerror("Testar clique", "'%s' não tem nick cadastrado no Heal/Recharge."
                                 % nome, parent=self)
            return
        if not regiao:
            messagebox.showerror("Testar clique", "Marque a janela do grupo no Heal/Recharge.",
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            texto, erro = None, None
            try:
                _, achados = self.painel.visao.achar_nicks(regiao, [nick], conf)
                pos = achados.get(nick)
                if pos:
                    texto = ("Achei o nick de %s na janela do grupo.\nO clique sem alvo vai em "
                             "X=%d  Y=%d (botão %s)." % (nome, pos[0], pos[1],
                                                         self.assist_botao.get()))
                else:
                    texto = ("NÃO achei o nick de %s na janela do grupo agora.\nConfira se ele "
                             "está no grupo e visível, ou recapture o nick no Heal/Recharge."
                             % nome)
            except VisaoIndisponivel as e:
                erro = str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar clique", erro, parent=self)
            else:
                messagebox.showinfo("Testar clique", texto, parent=self)
        self.after(300, medir)

    def _montar_alternar(self):
        """Etapas: cada uma da foco a uma janela e aperta a tecla de assist."""
        tk.Label(self.corpo, font=FONTE, fg="#9c917a", justify="left", text=(
            "As etapas se repetem em ordem. Cada uma: move o mouse, clica para dar foco à\n"
            "janela, aperta a tecla de assist N vezes e fica 'tempo na tela' segundos.")).grid(
            row=self._linha_atual, column=0, columnspan=4, sticky="w", pady=(0, 4))
        self._linha_atual += 1
        self.quadro_etapas = tk.Frame(self.corpo)
        self.quadro_etapas.grid(row=self._linha_atual, column=0, columnspan=4, sticky="nsew")
        self.corpo.grid_rowconfigure(self._linha_atual, weight=1)
        self.corpo.grid_columnconfigure(3, weight=1)
        self._linha_atual += 1
        self.etapas = []
        for e in self.d.get("etapas", []):
            self._adicionar_etapa(e)
        tk.Button(self.corpo, text="+ Adicionar etapa", font=FONTE,
                  command=self._nova_etapa).grid(row=self._linha_atual, column=0,
                                                 sticky="w", pady=(4, 0))
        self._linha_atual += 1

    def _nova_etapa(self):
        vivas = [e for e in self.etapas if e["existe"]]
        modelo = etapa_padrao("TELA %d" % (len(vivas) % 2 + 1), len(vivas) % 2 + 1)
        if vivas:                         # repete tecla, vezes e tempos da ultima
            u = vivas[-1]
            modelo.update(tecla=u["tecla"].get(), vezes=u["vezes"].get(),
                          pausa_s=u["pausa_s"].get(), tempo_s=u["tempo_s"].get(),
                          botao=u["botao"].get())
        self._adicionar_etapa(modelo)

    def _adicionar_etapa(self, e):
        bloco = tk.LabelFrame(self.quadro_etapas, padx=6, pady=4, font=FONTE,
                              text="Etapa %d" % (len(self.etapas) + 1))
        bloco.pack(fill="x", pady=3, padx=2)
        l1, l2 = tk.Frame(bloco), tk.Frame(bloco)
        l1.pack(fill="x")
        l2.pack(fill="x", pady=(4, 0))
        reg = {"existe": True,
               "ativa": tk.BooleanVar(value=bool(e.get("ativa", True))),
               "nome": tk.StringVar(value=e.get("nome", "")),
               "tecla": tk.StringVar(value=e.get("tecla", "")),
               "vezes": tk.StringVar(value=str(e.get("vezes", 2))),
               "pausa_s": tk.StringVar(value=str(e.get("pausa_s", 0.3))),
               "tempo_s": tk.StringVar(value=str(e.get("tempo_s", 1)))}

        def rotulo(pai, texto):
            tk.Label(pai, text=texto, font=FONTE).pack(side="left", padx=(8, 2))

        tk.Checkbutton(l1, text="Ativa", variable=reg["ativa"], font=FONTE).pack(side="left")
        rotulo(l1, "Nome")
        tk.Entry(l1, textvariable=reg["nome"], width=12).pack(side="left")
        rotulo(l1, "Tela")
        reg["tela"] = ttk.Combobox(l1, values=("1", "2"), state="readonly", width=4)
        reg["tela"].set(str(e.get("tela", 1)))
        reg["tela"].pack(side="left")
        rotulo(l1, "Clicar com")
        reg["botao"] = ttk.Combobox(l1, values=BOTOES, state="readonly", width=8)
        reg["botao"].set(e.get("botao", "RIGHT"))
        reg["botao"].pack(side="left")
        rotulo(l1, "em")
        reg["posicao"] = CampoPosicao(l1, e.get("x", 0), e.get("y", 0))
        reg["posicao"].pack(side="left")

        rotulo(l2, "Tecla de assist")
        tk.Entry(l2, textvariable=reg["tecla"], width=12).pack(side="left")
        rotulo(l2, "Vezes")
        tk.Entry(l2, textvariable=reg["vezes"], width=4).pack(side="left")
        rotulo(l2, "Pausa entre toques (s)")
        tk.Entry(l2, textvariable=reg["pausa_s"], width=5).pack(side="left")
        rotulo(l2, "Tempo na tela (s)")
        tk.Entry(l2, textvariable=reg["tempo_s"], width=5).pack(side="left")

        def remover():
            reg["existe"] = False
            bloco.pack_forget()
        tk.Button(l2, text="Remover", font=FONTE, command=remover).pack(side="right")
        self.etapas.append(reg)

    def _ler_etapa(self, reg):
        nome = reg["nome"].get().strip() or "etapa"
        x, y = reg["posicao"].obter()
        return {"nome": nome, "tela": int(reg["tela"].get()), "x": x, "y": y,
                "botao": reg["botao"].get(), "tecla": reg["tecla"].get().strip(),
                "vezes": int(_numero(reg["vezes"].get(), "vezes (%s)" % nome, 0, 20)),
                "pausa_s": _numero(reg["pausa_s"].get(), "pausa (%s)" % nome),
                "tempo_s": _numero(reg["tempo_s"].get(), "tempo na tela (%s)" % nome, 0.1),
                "ativa": bool(reg["ativa"].get())}

    def _montar_teclas(self):
        self._campo("duration_ms", "Tempo de cada tecla pressionada (ms)",
                    self.d.get("duration_ms", 30), 6)
        g = self._grupo("Teclas repetidas em loop (só as marcadas são apertadas)")
        self.quadro_teclas = g
        self.teclas = []
        for i, t in enumerate(("Ativa", "Tecla", "A cada (s)")):
            tk.Label(g, text=t, font=FONTE).grid(row=0, column=i, sticky="w", padx=3)
        for item in self.d.get("itens", []):
            self._adicionar_tecla(item["tecla"], item.get("a_cada_s", 0.1),
                                  item.get("ativa", True))
        tk.Button(self.corpo, text="+ Adicionar tecla", font=FONTE,
                  command=lambda: self._adicionar_tecla("", 0.1, True)).grid(
            row=self._linha_atual, column=0, sticky="w")
        self._linha_atual += 1

    def _adicionar_tecla(self, tecla, a_cada, ativa):
        linha = len(self.teclas) + 1
        va, vt, vi = tk.BooleanVar(value=bool(ativa)), tk.StringVar(value=tecla), \
            tk.StringVar(value=str(a_cada))
        widgets = [
            tk.Checkbutton(self.quadro_teclas, variable=va),
            tk.Entry(self.quadro_teclas, textvariable=vt, width=16),
            tk.Entry(self.quadro_teclas, textvariable=vi, width=8),
        ]
        registro = {"ativa": va, "tecla": vt, "a_cada_s": vi, "existe": True}

        def remover():
            registro["existe"] = False
            for w in widgets:
                w.grid_remove()
        widgets.append(tk.Button(self.quadro_teclas, text="Remover", font=FONTE,
                                 command=remover))
        for col, w in enumerate(widgets):
            w.grid(row=linha, column=col, padx=3, pady=2, sticky="w")
        self.teclas.append(registro)

    def _incluir_na_regiao(self, chave_regiao, capturada):
        """Garante que a regiao de busca contem o recorte recem-capturado
        (com folga). Sem isso a imagem poderia ficar maior que a regiao."""
        campo = chave_regiao if isinstance(chave_regiao, CampoRegiao) \
            else self.campos.get(chave_regiao)
        if campo is None:
            return
        alvo = {"left": max(0, capturada["left"] - FOLGA),
                "top": max(0, capturada["top"] - FOLGA),
                "width": capturada["width"] + 2 * FOLGA,
                "height": capturada["height"] + 2 * FOLGA}
        try:
            atual = campo.obter()
        except ValueError:
            atual = "invalida"
        if atual is None:               # tela inteira: ja contem tudo
            return
        nova = alvo if atual == "invalida" else unir_regioes(atual, alvo)
        if nova != atual:
            campo.definir(nova)
            self.painel.avisar("Região de busca ampliada para conter a imagem capturada: "
                               "X=%(left)d Y=%(top)d %(width)dx%(height)d" % nova)

    def capturar(self, nome, subpasta="", chave_regiao="regiao"):
        """Marca um retangulo na tela e grava como a imagem 'nome'."""
        nome = nome.strip()
        if not nome:
            messagebox.showwarning("Capturar", "Preencha primeiro o nome da imagem.", parent=self)
            return

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(nome, regiao, subpasta)
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar", str(e), parent=self)
                return
            self.painel.avisar("Imagem '%s' gravada em %s" % (nome, caminho))
            self._incluir_na_regiao(chave_regiao, regiao)
        selecionar_area(self.janelas(), pronto)

    def capturar_alvo(self, campo="alvos"):
        """Pede um nome, captura a imagem e acrescenta na lista do campo
        ('alvos' ou 'nao_atacar')."""
        titulo = "Novo alvo" if campo == "alvos" else "Novo alvo para NÃO atacar"
        nome = simpledialog.askstring(titulo, "Nome (sem formato):", parent=self)
        if not nome or not nome.strip():
            return
        nome = nome.strip()

        def pronto(regiao):
            if not regiao:
                return
            try:
                caminho = self.painel.visao.salvar(nome, regiao)
            except (VisaoIndisponivel, OSError) as e:
                messagebox.showerror("Capturar", str(e), parent=self)
                return
            atuais = [a.strip() for a in self.campos[campo].get().split(",") if a.strip()]
            if nome not in atuais:
                atuais.append(nome)
            self.campos[campo].set(", ".join(atuais))
            self.painel.avisar("Imagem '%s' gravada em %s" % (nome, caminho))
            self._incluir_na_regiao("regiao", regiao)
        selecionar_area(self.janelas(), pronto)

    def _itens_para_testar(self, regras=None):
        """Lista de (imagem, regiao, minimo) que o Testar deve comparar."""
        if self.tipo in ("regras", "debuff"):
            return [(x["imagem"], x["regiao"], x["confianca"])
                    for x in (self._ler_regra(r) for r in (regras or self.regras)
                              if r["existe"]) if x["imagem"]]
        if self.tipo == "next_target":
            chaves = ("nao_atacar",) if self.qualquer_alvo.get() else ("alvos", "nao_atacar")
            nomes = [a.strip() for chave in chaves
                     for a in self.campos[chave].get().split(",") if a.strip()]
            nomes.append(self.campos["imagem_morto"].get().strip())
        elif "imagem" in self.campos:
            nomes = [self.campos["imagem"].get().strip()]
        else:
            return []
        regiao = self.campos["regiao"].obter()
        minimo = _numero(self.campos["confianca"].get(), "semelhança", 0, 1)
        return [(n, regiao, minimo) for n in nomes]

    def _ajustar_barra_hp(self, regiao):
        """Recorta a regiao marcada exatamente sobre a barra vermelha."""
        try:
            ajustada = self.painel.visao.aparar_barra(regiao)
        except VisaoIndisponivel as e:
            messagebox.showerror("Barra de HP", str(e), parent=self)
            return regiao
        if ajustada is None:
            messagebox.showwarning("Barra de HP", (
                "Não encontrei uma barra vermelha cheia nessa área.\n\n"
                "Selecione um monstro com o HP cheio e marque de novo, cobrindo a barra toda."),
                parent=self)
            return regiao
        self.painel.avisar("Barra de HP ajustada: X=%(left)d Y=%(top)d %(width)dx%(height)d"
                           % ajustada)
        return ajustada

    def testar_hp(self):
        """Mostra o HP do alvo medido agora e o que o Next Target faria."""
        try:
            regiao = self.campos["hp_regiao"].obter()
            cheio = _numero(self.campos["hp_cheio_pct"].get(), "percentual de cheio", 0, 100)
        except ValueError:
            messagebox.showerror("Testar HP", "Marque primeiro a região da barra de HP.",
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            try:
                pct = self.painel.visao.hp_percentual(regiao)
                texto = "HP do alvo agora: %.0f%%\n\n%s" % (pct, (
                    "Acima de %g%%: depois do tempo, TROCARIA de alvo (não está batendo)." % cheio
                    if pct >= cheio else
                    "Abaixo de %g%%: CONTINUARIA atacando (o HP está caindo)." % cheio))
                erro = None
            except VisaoIndisponivel as e:
                texto, erro = None, str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar HP", erro, parent=self)
            else:
                messagebox.showinfo("Testar HP", texto, parent=self)
        self.after(300, medir)

    def testar(self, regras=None):
        """Mostra a semelhanca de cada imagem com o que esta na tela agora."""
        if self.tipo == "cura":
            self.testar_cura()
            return
        if self.tipo == "spoil":
            self.testar_spoil()
            return
        if self.tipo in ("assist", "aoe"):
            self.testar_assist()
            return
        try:
            itens = self._itens_para_testar(regras)
        except ValueError as e:
            messagebox.showerror("Testar", str(e), parent=self)
            return
        if not itens:
            messagebox.showinfo("Testar", "Esta função não usa imagem.", parent=self)
            return
        faltam = [n for n, _, _ in itens if localizar(n) is None]
        if faltam:
            messagebox.showerror("Testar", "Imagem não encontrada: " + ", ".join(faltam),
                                 parent=self)
            return
        for j in self.janelas():
            j.withdraw()

        def medir():
            try:
                linhas = []
                for nome, regiao, minimo in itens:
                    nota = self.painel.visao.semelhancas([nome], regiao)[nome]
                    linhas.append("%s: %.2f  (mín %.2f)  %s" % (
                        os.path.basename(nome), nota, minimo,
                        "PRESENTE" if nota >= minimo else "ausente"))
                texto, erro = "\n".join(linhas), None
            except VisaoIndisponivel as e:
                texto, erro = None, str(e)
            for j in self.janelas():
                j.deiconify()
            if erro:
                messagebox.showerror("Testar", erro, parent=self)
            else:
                messagebox.showinfo("Testar", texto, parent=self)
        self.after(300, medir)

    # ------------------------------------------------------------ salvar
    def _ler(self, chave, rotulo, minimo=0.0, maximo=None):
        return _numero(self.campos[chave].get(), rotulo, minimo, maximo)

    def _regiao_hp(self):
        """Regiao da barra de HP, ou None se os campos estiverem vazios."""
        campo = self.campos["hp_regiao"]
        if not any(v.get().strip() for v in campo.vars.values()):
            return None
        return campo.obter()

    def _tecla(self, chave="tecla"):
        t = self.campos[chave].get().strip()
        if not t:
            raise ValueError("preencha a tecla")
        return t

    def salvar(self):
        d = self.d
        try:
            nome = self.campos["nome"].get().strip()
            if not nome:
                raise ValueError("preencha o nome da função")
            d["nome"] = nome
            if self.tela_cb is not None:
                d["tela"] = _tela_salvar(self.tela_cb.get())
            if self.tipo == "autoloot":
                d.update({"tecla": self._tecla(),
                          "vezes": int(self._ler("vezes", "quantas vezes", 1, 50)),
                          "intervalo_s": self._ler("intervalo_s", "intervalo"),
                          "espera_depois_s": self._ler("espera_depois_s", "esperar depois"),
                          "limite_s": self._ler("limite_s", "seguir após", 0.5)})
            elif self.tipo == "alternar":
                etapas = [self._ler_etapa(e) for e in self.etapas if e["existe"]]
                if not etapas:
                    raise ValueError("cadastre pelo menos uma etapa")
                d["etapas"] = etapas
            elif self.tipo == "atacar":
                teclas = []
                for t in self.teclas:
                    tecla = t["tecla"].get().strip()
                    if not t["existe"] or not tecla:
                        continue
                    teclas.append({"tecla": tecla, "ativa": bool(t["ativa"].get()),
                                   "a_cada_s": _numero(t["a_cada_s"].get(),
                                                       "a cada (%s)" % tecla, 0.05)})
                if not teclas:
                    raise ValueError("cadastre pelo menos uma tecla de ataque")
                d["teclas"] = teclas
                d["tecla"] = teclas[0]["tecla"]          # compatibilidade
                d.pop("intervalo_s", None)
            elif self.tipo == "next_target":
                def lista(chave):
                    return [a.strip() for a in self.campos[chave].get().split(",") if a.strip()]
                novo_cb = {
                    "modo_alvo": "qualquer" if self.qualquer_alvo.get() else "lista",
                    "regiao_hp": self._regiao_hp(),
                    "regiao": self.campos["regiao"].obter(),
                    "alvos": lista("alvos"),
                    "nao_atacar": lista("nao_atacar"),
                    "tecla_cancelar": self.campos["tecla_cancelar"].get().strip(),
                    "imagem_morto": self.campos["imagem_morto"].get().strip(),
                    "confianca": self._ler("confianca", "semelhança", 0, 1),
                }
                if not novo_cb["imagem_morto"]:
                    raise ValueError("preencha a imagem de alvo morto")
                novo = {
                    "tecla": self._tecla(),
                    "intervalo_s": self._ler("intervalo_s", "intervalo", 0.05),
                    "tentativas_sem_alvo": int(self._ler(
                        "tentativas_sem_alvo", "tentativas sem alvo", 0, 1000)),
                    "tecla_sem_alvo": self._tecla("tecla_sem_alvo"),
                    "espera_sem_alvo_s": self._ler("espera_sem_alvo_s", "esperar depois"),
                    "desistir_apos_s": self._ler("desistir_apos_s", "desistir após"),
                    "hp_parado": {
                        "apos_s": self._ler("hp_apos_s", "conferir o HP após"),
                        "cheio_pct": self._ler("hp_cheio_pct", "percentual de cheio", 0, 100),
                    },
                }
                if novo_cb["regiao_hp"] is None and (novo_cb["modo_alvo"] == "qualquer"
                                                    or novo["hp_parado"]["apos_s"]):
                    raise ValueError("marque a região da barra de HP: é por ela que o alvo "
                                     "é reconhecido e o HP é medido")
                if novo_cb["modo_alvo"] == "lista" and not novo_cb["alvos"]:
                    raise ValueError("no modo 'só os da lista', cadastre pelo menos um alvo "
                                     "na lista de ATACAR")
                self.dados["combate"].update(novo_cb)
                d.update(novo)
            elif self.tipo == "debuff":
                d.update({
                    "regiao_mensagem": self.debuff_chat.obter(),
                    "limite_s": self._ler("limite_s", "liberar o ataque após", 0.5),
                    "espera_entre_s": self._ler("espera_entre_s", "pausa entre teclas"),
                    "regras": [self._ler_regra(r) for r in self.regras if r["existe"]],
                })
            elif self.tipo == "regras":
                regras = [self._ler_regra(r) for r in self.regras if r["existe"]]
                if not regras and not (self.e_bufar and (self._ler_songs()["lista"]
                                                         or self._ler_bloco("bloco_ol")["lista"])):
                    raise ValueError("cadastre pelo menos uma regra")
                d.update({
                    "tipo": "regras",
                    "checar_a_cada_s": self._ler("checar_a_cada_s", "checar a cada", 0.1),
                    "espera_entre_s": self._ler("espera_entre_s", "pausa entre teclas"),
                    "regras": regras,
                })
                if self.e_bufar:
                    d.update({"um_buff_por_vez": bool(self.um_por_vez.get()),
                              "assist_depois_do_buff": bool(self.assist_depois.get())})
                    d.update({"leituras_antes_de_agir": int(self._ler(
                                  "leituras_antes_de_agir", "leituras seguidas", 1, 50)),
                              "diagnostico": bool(self.diag.get()),
                              "comparar_entre_regras": True,
                              "songs": self._ler_songs(),
                              "bloco_ol": self._ler_bloco("bloco_ol")})
            elif self.tipo == "cura":
                d.update(self._ler_cura())
            elif self.tipo == "spoil":
                d.update(self._ler_spoil())
            elif self.tipo == "assist":
                tecla = self.campos["tecla"].get().strip()
                if not tecla:
                    raise ValueError("preencha a tecla de assist")
                d.update({"tecla": tecla,
                          "intervalo_s": self._ler("intervalo_s", "intervalo do assist", 0.1),
                          "confirmar_s": self._ler("confirmar_s", "confirmar o alvo", 0),
                          "hp_parado_s": self._ler("hp_parado_s", "HP parado", 0),
                          "limite_s": self._ler("limite_s", "limite por alvo", 0),
                          "clicar_membro": ("" if self.campos["clicar_membro"].get().strip()
                                            == NENHUM else
                                            self.campos["clicar_membro"].get().strip()),
                          "clicar_apos_s": self._ler("clicar_apos_s", "segundos sem alvo", 0),
                          "clicar_botao": self.assist_botao.get() or "RIGHT"})
            elif self.tipo == "aoe":
                tecla = self.campos["tecla"].get().strip()
                if not tecla:
                    raise ValueError("preencha a tecla de assist")
                membro = self.campos["clicar_membro"].get().strip()
                d.update({"tecla": tecla,
                          "intervalo_s": self._ler("intervalo_s", "intervalo do assist", 0.1),
                          "espera_inicial_s": self._ler("espera_inicial_s", "espera inicial", 0),
                          "tempo_max_s": self._ler("tempo_max_s", "tempo das skills", 0),
                          "confirmar_s": self._ler("confirmar_s", "confirmar o alvo", 0),
                          "hp_parado_s": self._ler("hp_parado_s", "HP parado", 0),
                          "clicar_membro": "" if membro == NENHUM else membro,
                          "clicar_apos_s": self._ler("clicar_apos_s", "segundos sem alvo", 0),
                          "clicar_botao": self.assist_botao.get() or "RIGHT",
                          "skills": self._ler_skills()})
            elif self.tipo == "teclas":
                itens = []
                for t in self.teclas:
                    tecla = t["tecla"].get().strip()
                    if not t["existe"] or not tecla:
                        continue
                    itens.append({"tecla": tecla, "ativa": bool(t["ativa"].get()),
                                  "a_cada_s": _numero(t["a_cada_s"].get(),
                                                      "a cada (%s)" % tecla, 0.02)})
                if not itens:
                    raise ValueError("cadastre pelo menos uma tecla")
                novo = {"itens": itens,
                        "duration_ms": int(self._ler("duration_ms", "tempo da tecla", 10, 5000))}
                d.update(novo)
            else:
                if "a_cada_s" in self.campos:
                    novo = {"a_cada_s": self._ler("a_cada_s", "repetir a cada", 0.02)}
                else:
                    novo = {"intervalo_s": self._ler("intervalo_s", "esperar depois de agir")}
                if d.get("condicao") is not None:
                    imagem = self.campos["imagem"].get().strip()
                    if not imagem:
                        raise ValueError("preencha o nome da imagem")
                    novo["condicao"] = {
                        "imagem": imagem,
                        "regiao": self.campos["regiao"].obter(),
                        "quando": self.quando.get(),
                        "confianca": self._ler("confianca", "semelhança", 0, 1),
                    }
                    novo["checar_a_cada_s"] = self._ler("checar_a_cada_s", "checar a cada", 0.1)
                if self.passos_txt is None:
                    passo = dict(d["passos"][0])
                    passo["key"] = self._tecla()
                    if "duration_ms" in self.campos:
                        passo["duration_ms"] = int(self._ler("duration_ms", "tempo da tecla", 10, 5000))
                    novo["passos"] = [passo]
                else:
                    try:
                        passos = json.loads(self.passos_txt.get("1.0", "end"))
                    except ValueError as e:
                        raise ValueError("os passos não são um JSON válido: %s" % e)
                    if not isinstance(passos, list) or \
                            not all(isinstance(p, dict) and p.get("command") for p in passos):
                        raise ValueError("os passos devem ser uma lista de comandos")
                    novo["passos"] = passos
                d.update(novo)
        except ValueError as e:
            messagebox.showerror("Salvar", str(e), parent=self)
            return
        try:
            gravar_definicoes(self.dados)
        except OSError as e:
            messagebox.showerror("Salvar", "Não consegui gravar o arquivo: %s" % e, parent=self)
            return
        self.destroy()
        self.painel.recarregar("%s: ajustes salvos" % d["nome"])
