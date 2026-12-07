"""alarme.py - alerta sonoro que repete ate voce apertar OK no painel.

Tipos: "morte" (seu personagem), "dc" (desconexao/tela de login) e
"grupo" (alguem do grupo morreu). Cada um com som proprio, editavel: um
arquivo .wav seu, ou vazio = som padrao do Windows (diferente para cada tipo).
"""
import logging
import os
import sys
import threading
import time

log = logging.getLogger("alarme")

SONS_PADRAO = {"morte": "SystemHand", "dc": "SystemExclamation", "grupo": "SystemAsterisk"}
BIPES = {"morte": ((880, 300), (660, 300), (440, 500)),     # sem winsound: so registra
         "dc": ((1000, 200), (1000, 200), (1000, 200)),
         "grupo": ((700, 250), (900, 250))}
NOMES = {"morte": "Seu personagem morreu", "dc": "Desconectado / tela de login",
         "grupo": "Alguém do grupo morreu"}


def tocar_som(tipo, arquivo=""):
    """Toca o som uma vez (sem travar). Devolve um texto se nao conseguir."""
    if sys.platform != "win32":
        log.info("som (%s) - so toca no Windows", tipo)
        return "o som só toca no Windows"
    try:
        import winsound
    except ImportError:
        return "winsound indisponível"
    try:
        if arquivo:
            if not os.path.isfile(arquivo):
                return "arquivo de som não encontrado: %s" % arquivo
            winsound.PlaySound(arquivo, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            winsound.PlaySound(SONS_PADRAO.get(tipo, "SystemHand"),
                               winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError as e:
        return str(e)
    return None


class Alarme:
    """Um alarme por vez (o mais recente vale). parar() = botao OK."""

    def __init__(self, tocar=tocar_som):
        self._tocar = tocar
        self._trava = threading.Lock()
        self._ativo = None            # (tipo, texto)
        self._parar = threading.Event()
        self.toques = 0

    @property
    def ativo(self):
        return self._ativo

    def disparar(self, tipo, texto, arquivo="", repetir_s=10.0, com_som=True):
        """Mostra o alerta (o painel le .ativo) e, com som, repete a cada
        'repetir_s' segundos ate parar()."""
        with self._trava:
            self.parar()
            self._ativo = (tipo, texto)
            if not com_som:
                return
            self._parar = threading.Event()
            evento = self._parar

        def repetir():
            while not evento.is_set():
                erro = self._tocar(tipo, arquivo)
                self.toques += 1
                if erro:
                    log.info("alarme %s: %s", tipo, erro)
                if evento.wait(max(1.0, float(repetir_s))):
                    break
        threading.Thread(target=repetir, daemon=True, name="alarme").start()

    def parar(self):
        self._parar.set()
        self._ativo = None
