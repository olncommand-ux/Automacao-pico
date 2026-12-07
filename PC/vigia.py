"""vigia.py - fica de olho em tudo enquanto a automacao trabalha.

1. Foco: se a janela da frente NAO for o jogo (o .exe gravado em "Capturar
   janela do jogo"), pausa na hora e solta as teclas. Volta sozinho quando o
   jogo volta para a frente - mas so se a pausa foi por causa do foco.
2. Morte: le o SEU HP (barras marcadas no Heal/Recharge, mesmo com o Heal
   desligado). HP 0% em N leituras seguidas = morreu -> o painel para tudo.
3. Desconexao: procura as imagens da lista (ex.: dc.png) na regiao marcada.
4. Grupo: le HP/MP de todos (para as barras do painel) e avisa quando um
   membro morre (alarme opcional).
5. Janelas arrastadas: a cada 5 s confere se as janelas do jogo continuam onde
   o auto-calibrar achou. Se uma foi arrastada, acha de novo e MOVE as regioes
   dela junto (auto-correcao). Se o seu status sumir de vez, pede pausa.

O vigia so manda EVENTOS para o painel (fila); quem para tudo e toca o
alarme e o painel. A unica acao feita aqui mesmo e a pausa por foco, que
precisa ser imediata.
"""
import logging
import os
import sys
import threading
import time

log = logging.getLogger("vigia")


def vigia_padrao():
    return {"jogo_exe": "", "pausar_sem_foco": True, "repetir_alarme_s": 10,
            "morte": {"ativo": True, "leituras": 4, "alarme": True, "som": ""},
            "grupo": {"alarme": False, "som": ""},
            "dc": {"ativo": True, "imagens": ["dc"], "regiao": None, "confianca": 0.8,
                   "a_cada_s": 2, "alarme": True, "som": ""}}


def painel_padrao():
    return {"layout": "auto", "mostrar_grupo": True, "mostrar_estatisticas": True,
            "mostrar_mensagens": True}


def processo_em_foco():
    """Nome do .exe da janela que esta na frente (minusculo), "" se nao der
    para saber, ou None fora do Windows."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = k32.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        k32.CloseHandle(h)


def _exe_da_janela(hwnd):
    import ctypes
    from ctypes import wintypes
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = k32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        k32.CloseHandle(h)


def janela_em_foco():
    if sys.platform != "win32":
        return None
    import ctypes
    return ctypes.windll.user32.GetForegroundWindow() or None


def janelas_do_processo(exe):
    """Janelas visiveis (de topo) do programa 'exe'."""
    if sys.platform != "win32" or not exe:
        return []
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    achadas = []
    CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cada(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) and \
                _exe_da_janela(hwnd) == exe.lower():          # 4 = GW_OWNER
            achadas.append(hwnd)
        return True
    user32.EnumWindows(CALLBACK(cada), 0)
    return achadas


def focar_janela(hwnd):
    """Traz a janela para a frente de verdade. O Windows bloqueia programas
    que 'roubam' o foco; ligando a nossa fila de entrada a da janela que esta
    na frente (AttachThreadInput), ele permite. Devolve True se conseguiu."""
    if sys.platform != "win32" or not hwnd:
        return False
    import ctypes
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                         # SW_RESTORE
    frente = user32.GetForegroundWindow()
    t_frente = user32.GetWindowThreadProcessId(frente, None) if frente else 0
    t_meu = k32.GetCurrentThreadId()
    ligado = bool(t_frente and t_frente != t_meu and user32.AttachThreadInput(t_frente, t_meu, True))
    try:
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
        user32.SetFocus(hwnd)
    finally:
        if ligado:
            user32.AttachThreadInput(t_frente, t_meu, False)
    if not ok:                                             # ultimo recurso: toque de ALT
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        ok = bool(user32.SetForegroundWindow(hwnd))
    return ok


def titulo_em_foco():
    if sys.platform != "win32":
        return ""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


class Vigia:
    def __init__(self, ctrl, visao, eventos, algo_ligado, foco=processo_em_foco):
        """eventos(tipo, dado): manda para o painel. algo_ligado(): True se
        alguma funcao esta ON (morte/DC so contam com a automacao trabalhando)."""
        self.ctrl = ctrl
        self.visao = visao
        self.eventos = eventos
        self.algo_ligado = algo_ligado
        self.foco = foco
        self.cfg = vigia_padrao()
        self.eu, self.grupo = {}, {}
        self.pausado_por_foco = False
        self.pausado_por_status = False       # status (HP/MP) sumiu: volta sozinho
        self.em_foco = None
        self.ultima_janela_jogo = None
        self._candidata = {}                  # janela -> posicao nova esperando confirmacao
        self._prox_alvo_global = 0.0          # proxima busca da janela do alvo na tela toda
        self.leitura = ([], [], 0.0)          # (lidos, faltando, instante) para o painel
        self.estado_dc = ""
        self._zeros = 0
        self._morto = False
        self._mortos_grupo = set()
        self._dc_visto = False
        self._prox_dc = 0.0
        self._prox_hp = 0.0
        self._prox_janelas = 0.0
        self.dados = {}
        self.estado_janelas = {}
        self._sumiu = {}
        self._sair = threading.Event()
        self._thread = None

    # ---------------- configuracao ----------------
    def configurar(self, dados):
        cfg = vigia_padrao()
        salvo = dados.get("vigia") or {}
        for k, v in salvo.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        self.cfg = cfg
        self.dados = dados
        cura = next((d for d in dados.get("funcoes", [])
                     if isinstance(d, dict) and d.get("tipo") == "cura"), {})
        self.eu, self.grupo = cura.get("eu") or {}, cura.get("grupo") or {}
        self._zeros, self._morto = 0, False

    def jogo(self):
        return (self.cfg.get("jogo_exe") or "").strip().lower()

    def focar_jogo(self):
        """END: traz a janela do jogo para a frente (a ultima usada)."""
        jogo = self.jogo()
        if not jogo:
            return False
        janelas = janelas_do_processo(jogo)
        alvo = self.ultima_janela_jogo if self.ultima_janela_jogo in janelas else \
            (janelas[0] if janelas else None)
        return focar_janela(alvo)

    def manual(self):
        """O usuario apertou START/PAUSE: a pausa deixa de ser 'por foco'/'por status'."""
        self.pausado_por_foco = False
        self.pausado_por_status = False

    # ---------------- thread ----------------
    def iniciar(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="vigia")
            self._thread.start()

    def encerrar(self):
        self._sair.set()

    def _loop(self):
        while not self._sair.is_set():
            try:
                self.passo()
            except Exception:                  # o vigia nunca pode derrubar o programa
                log.exception("falha no vigia")
                time.sleep(1.0)
            self._sair.wait(0.2)

    def passo(self, agora=None):
        agora = time.monotonic() if agora is None else agora
        self._checar_foco()
        if agora >= self._prox_hp:
            # 2 leituras/s com alguma funcao ON; 1/s com tudo parado
            self._prox_hp = agora + (0.5 if self.algo_ligado() else 1.0)
            self._checar_hp()
        if agora >= self._prox_dc:
            self._prox_dc = agora + max(0.5, float(self.cfg["dc"].get("a_cada_s", 2)))
            self._checar_dc()
        if agora >= self._prox_janelas:
            # pausado porque o status sumiu: confere a cada 1 s para voltar logo
            self._prox_janelas = agora + (1.0 if self.pausado_por_status else 5.0)
            self._checar_janelas()

    # ---------------- 1. foco ----------------
    def _checar_foco(self):
        jogo = self.jogo()
        if not jogo or not self.cfg.get("pausar_sem_foco", True):
            self.em_foco = None
            if self.pausado_por_foco:          # opcao desligada no meio da pausa
                self.pausado_por_foco = False
            return
        atual = self.foco()
        if atual is None:                      # fora do Windows: nao da para saber
            self.em_foco = None
            return
        self.em_foco = atual == jogo
        if self.em_foco:
            self.ultima_janela_jogo = janela_em_foco()      # o END volta para esta
        if not self.em_foco and self.ctrl.rodando:
            self.ctrl.rodando = False
            self.pausado_por_foco = True
            try:
                self.ctrl.parar()              # solta tecla/botao que estiver segurando
            except Exception:
                log.exception("parar ao perder o foco")
            self.eventos("foco", False)
        elif self.em_foco and self.pausado_por_foco and not self.ctrl.rodando:
            self.pausado_por_foco = False
            self.ctrl.rodando = True
            self.eventos("foco", True)

    # ---------------- 2/4. HP: morte e grupo ----------------
    def _checar_hp(self):
        from funcoes.cura import ler_hp_mp
        if not self.eu and not self.grupo:
            self.leitura = ([], [], time.monotonic())
            return
        lidos, faltando = ler_hp_mp(self.visao, self.eu, self.grupo)
        self.leitura = (lidos, faltando, time.monotonic())
        ligado = self.algo_ligado()
        eu = next((m for m in lidos if m["eu"]), None)
        cfg = self.cfg["morte"]
        if eu is not None and eu["hp"] is not None and cfg.get("ativo", True):
            if eu["hp"] <= 0:
                self._zeros += 1
                if ligado and not self._morto and \
                        self._zeros >= max(1, int(cfg.get("leituras", 4))):
                    self._morto = True
                    self.eventos("morte", eu["nome"])
            else:
                self._zeros, self._morto = 0, False
        for m in lidos:
            if m["eu"] or m["hp"] is None:
                continue
            if m["hp"] <= 0:
                if m["nome"] not in self._mortos_grupo:
                    self._mortos_grupo.add(m["nome"])
                    if ligado:
                        self.eventos("grupo", m["nome"])
            else:
                self._mortos_grupo.discard(m["nome"])

    # ---------------- 3. desconexao ----------------
    def imagens_dc(self):
        from vision import localizar
        return [n for n in (self.cfg["dc"].get("imagens") or []) if n and localizar(n)]

    def _checar_dc(self):
        cfg = self.cfg["dc"]
        if not cfg.get("ativo", True):
            self.estado_dc = "desligado"
            return
        imagens = self.imagens_dc()
        if not imagens:
            self.estado_dc = "sem imagem (adicione dc.png)"
            return
        notas = self.visao.semelhancas(imagens, cfg.get("regiao"))
        nome, nota = max(notas.items(), key=lambda kv: kv[1])
        achou = nota >= float(cfg.get("confianca", 0.8))
        self.estado_dc = "DESCONECTADO (%s %.2f)" % (os.path.basename(nome), nota) if achou \
            else "ok (%.2f)" % nota
        if achou and not self._dc_visto:
            self._dc_visto = True
            if self.algo_ligado():
                self.eventos("dc", os.path.basename(nome))
        elif not achou:
            self._dc_visto = False

    # ---------------- 5. janelas arrastadas ----------------
    # nota minima para mudar uma janela de lugar sozinho (a busca na tela toda
    # pode achar o "X" de outra janela do jogo: inventario, mapa...). Status,
    # alvo e grupo tem o conteudo conferido (_valida); buffs e chat so a nota.
    MOVER_MINIMO = {"status": 0.80, "alvo": 0.85, "grupo": 0.80, "buffs": 0.90, "chat": 0.90}

    def _valida(self, janela, pos, foto):
        """Confere o CONTEUDO no lugar novo antes de mover a janela:
        status/alvo -> o numero "atual / maximo" do HP aparece; grupo -> algum
        nick cadastrado aparece. Buffs e chat so pela nota da ancora."""
        import calibrar
        regs = calibrar.Calibrador.regioes(janela, pos)
        try:
            if janela in ("status", "alvo"):
                import numeros
                r = regs["hp"]
                recorte = foto[r["top"]:r["top"] + r["height"], r["left"]:r["left"] + r["width"]]
                return numeros.ler(recorte) is not None
            if janela == "grupo":
                nicks = [m["nick"] for m in (self.grupo or {}).get("membros", [])
                         if isinstance(m, dict) and m.get("nick")]
                if not nicks:
                    return True
                achados = self.visao.achar_nicks(regs["regiao"], nicks,
                                                 float(self.grupo.get("confianca", 0.7)))[1]
                return bool(achados)
        except Exception:
            log.exception("validar a janela %s", janela)
            return False
        return True

    def _status_voltou(self):
        if self.pausado_por_status and not self.ctrl.rodando:
            self.pausado_por_status = False
            self.ctrl.rodando = True
            self.eventos("status_voltou", None)
        else:
            self.pausado_por_status = False

    def _checar_janelas(self, foto=None):
        import calibrar
        cal = (self.dados or {}).get("calibracao") or {}
        posicoes = {j: p for j, p in cal.items() if j in calibrar.JANELAS and p}
        if not posicoes:
            return
        if foto is None:
            foto = self.visao.capturar(None)
        cal_ = calibrar.Calibrador(self.visao)
        for j, pos in posicoes.items():
            if cal_.achar(foto, j, perto=pos):
                self.estado_janelas[j] = "ok"
                self._sumiu[j] = 0
                self._candidata.pop(j, None)
                if j == "status":
                    self._status_voltou()
                continue
            if j == "alvo":
                # sem alvo a janela some: procurar na tela toda a cada 5 s era ~250 ms
                # a toa. Agora: a cada 30 s, em meia resolucao (confirma em tamanho real)
                agora = time.monotonic()
                if agora < self._prox_alvo_global and j not in self._candidata:
                    self.estado_janelas[j] = "sem alvo"
                    continue
                self._prox_alvo_global = agora + 30.0
                r = cal_.achar(foto, j, rapido=True)
            else:
                r = cal_.achar(foto, j)
            if r is not None and r[2] >= self.MOVER_MINIMO.get(j, 0.9) and self._valida(j, r, foto):
                antes = self._candidata.get(j)
                if antes is None or abs(antes[0] - r[0]) > 3 or abs(antes[1] - r[1]) > 3:
                    # 1a vez neste lugar: confirma na proxima conferencia
                    self._candidata[j] = (r[0], r[1])
                    self.estado_janelas[j] = "conferindo lugar novo"
                    continue
                self._candidata.pop(j, None)
                dx, dy = r[0] - int(pos[0]), r[1] - int(pos[1])
                calibrar.mover(self.dados, j, dx, dy)      # as funcoes ja usam o lugar novo
                self.estado_janelas[j] = "movida"
                self._sumiu[j] = 0
                self.eventos("janela_movida", (j, dx, dy))
                if j == "status":
                    self._status_voltou()
                continue
            self._candidata.pop(j, None)
            self.estado_janelas[j] = "sem alvo" if j == "alvo" else "NÃO achada"
            if j == "status":
                self._sumiu[j] = self._sumiu.get(j, 0) + 1
                if self._sumiu[j] == 3 and self.algo_ligado() and self.ctrl.rodando:
                    self.ctrl.rodando = False
                    self.pausado_por_status = True
                    try:
                        self.ctrl.parar()
                    except Exception:
                        log.exception("parar com o status sumido")
                    self.eventos("janela_sumiu", j)
