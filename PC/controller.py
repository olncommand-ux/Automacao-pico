"""controller.py - API de alto nivel do Pico. Trabalha em PIXELS da tela e
converte para as coordenadas absolutas do mouse HID (0..32767)."""
import ctypes
import logging
import sys
import threading
import time

import config
import teclas_vk
from serial_manager import NotConnected, PicoError, SerialManager

log = logging.getLogger("controller")
ABS_MAX = 32767


def usar_pixels_reais():
    """Faz o Windows informar coordenadas em pixels reais (ignora a escala
    de 125%/150%). Deve ser chamada ANTES de criar qualquer janela."""
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _tela():
    """Tamanho da tela principal em pixels reais."""
    if sys.platform == "win32":
        usar_pixels_reais()
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    return 1920, 1080


def posicao_cursor():
    """Posicao atual do cursor (x, y) em pixels. Util para descobrir pontos."""
    if sys.platform != "win32":
        return 0, 0

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    p = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


class Controller:
    def __init__(self, on_connection=None):
        self.link = SerialManager(on_connection)
        self.trava = threading.Lock()   # uma funcao por vez usa teclado/mouse
        # START/PAUSE geral: com False nenhuma funcao age (todas mantem o ON/OFF)
        self.rodando = False
        # tela em foco quando "Alternar telas" esta ativa (1, 2) ou None
        self.tela_atual = None
        # funcoes que pediram prioridade (Heal/Recharge, Bufar):
        # id -> (nivel, ate_quando, nome). As de nivel menor esperam.
        self.prioridades = {}
        # teclas que a placa esta enviando agora (para o atalho START/PAUSE
        # nao confundir um toque da placa com um toque seu)
        self._vk_enviando = set()
        self._fim_envio = None
        self.largura, self.altura = _tela()
        self._sair = threading.Event()

    @property
    def connected(self):
        return self.link.connected

    def start(self):
        self.link.start()
        threading.Thread(target=self._heartbeat, daemon=True, name="heartbeat").start()

    def close(self):
        self._sair.set()
        self.parar()
        self.link.close()

    def _heartbeat(self):
        # Mantem o watchdog do Pico alimentado. Se o PC travar ou o programa
        # fechar, os pings param e o Pico solta todas as teclas sozinho.
        while not self._sair.wait(config.HEARTBEAT_S):
            if self.link.connected:
                try:
                    self.link.request("ping")
                except (NotConnected, TimeoutError, PicoError):
                    pass

    # ------------------------------------------------------------ conversao
    def _abs(self, x, y):
        ax = round(x * ABS_MAX / max(1, self.largura - 1))
        ay = round(y * ABS_MAX / max(1, self.altura - 1))
        return min(max(ax, 0), ABS_MAX), min(max(ay, 0), ABS_MAX)

    def _preparar(self, passos):
        """Passos em pixels -> passos do protocolo + duracao prevista (ms)."""
        saida, total = [], 0
        for p in passos:
            p = dict(p)
            cmd = p.get("command")
            if cmd in ("mouse_move", "mouse_click") and "x" in p and "y" in p:
                ax, ay = self._abs(p.pop("x"), p.pop("y"))
                if cmd == "mouse_click":   # clique com posicao = mover + clicar
                    saida.append({"command": "mouse_move", "x": ax, "y": ay,
                                  "after_ms": config.SETTLE_MS})
                    total += config.SETTLE_MS
                else:
                    p["x"], p["y"] = ax, ay
            if cmd in ("key_press", "mouse_click"):
                p.setdefault("duration_ms", config.PRESS_MS)
            total += int(p.get("ms", 0)) + int(p.get("duration_ms", 0)) \
                + int(p.get("after_ms", 0))
            saida.append(p)
        return saida, total

    # ------------------------------------------------------------ acoes
    def executar(self, passos):
        """Envia a sequencia inteira para o Pico executar localmente (tempos
        precisos) e espera terminar. Retorna True se concluiu ate o fim."""
        steps, total_ms = self._preparar(passos)
        if not steps:
            return True
        vks = set()
        for p in steps:
            nomes = p.get("keys", p.get("key"))
            for nome in ([nomes] if isinstance(nomes, str) else nomes or []):
                codigo = teclas_vk.vk(nome)
                if codigo is not None:
                    vks.add(codigo)
        self._vk_enviando, self._fim_envio = vks, None
        try:
            done = self.link.execute("seq", total_ms / 1000 + config.DONE_MARGIN_S,
                                     steps=steps)
        finally:
            self._fim_envio = time.monotonic()
        return done.get("reason") == "completed"

    def enviado_pela_placa(self, codigo_vk):
        """True se essa tecla esta sendo (ou acabou de ser) enviada pela placa."""
        if codigo_vk not in self._vk_enviando:
            return False
        fim = self._fim_envio
        return fim is None or time.monotonic() - fim < 0.4

    def tecla(self, *teclas, ms=None):
        return self.executar([{"command": "key_press", "keys": list(teclas),
                               "duration_ms": ms or config.PRESS_MS}])

    def clicar(self, x, y, botao="LEFT", ms=None):
        return self.executar([{"command": "mouse_click", "x": x, "y": y,
                               "button": botao, "duration_ms": ms or config.PRESS_MS}])

    def mover(self, x, y):
        return self.executar([{"command": "mouse_move", "x": x, "y": y}])

    def parar(self):
        """Parada de emergencia: interrompe a sequencia e solta tudo."""
        try:
            self.link.request("stop")
            return True
        except (NotConnected, TimeoutError, PicoError) as e:
            # Sem conexao o watchdog do Pico solta tudo em HOST_TIMEOUT_MS.
            log.warning("stop nao confirmado: %s", e)
            return False

    def status(self):
        return self.link.request("status")
