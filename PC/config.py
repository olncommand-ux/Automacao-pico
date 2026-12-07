"""config.py - configuracoes do lado PC. Altere aqui, nao no firmware."""
import logging
import os
import shutil
import sys

# Pasta do projeto. Rodando pelo Python, e a pasta acima de "PC". Rodando como
# executavel (.exe), e a pasta onde o .exe esta: SEQUENCES, IMAGENS e LOGS
# ficam ao lado dele.
EXECUTAVEL = bool(getattr(sys, "frozen", False))
if EXECUTAVEL:
    BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUNCOES_FILE = os.path.join(BASE, "SEQUENCES", "funcoes.json")
# ---- imagens de reconhecimento ----
# Tudo e localizado a partir da pasta do projeto (onde esta a pasta PC), por
# isso o codigo e o mesmo em qualquer computador. As imagens sao procuradas em:
#   1. IMAGENS_DIR abaixo, se voce preencher (ex.: r"D:\\jogo\\IMAGENS")
#   2. pasta IMAGENS dentro do projeto          (AUTOMACAO_PICO\IMAGENS)
#   3. pasta IMAGENS ao lado da pasta do projeto (ex.: crystal\IMAGENS)
IMAGENS_DIR = None
IMAGENS_PROJETO = os.path.join(BASE, "IMAGENS")
_CANDIDATAS = (
    IMAGENS_PROJETO,
    os.path.join(os.path.dirname(BASE), "IMAGENS"),
)


def pastas_imagens():
    pastas = []
    for p in (IMAGENS_DIR,) + _CANDIDATAS:
        if p and os.path.isdir(p):
            p = os.path.normcase(os.path.abspath(p))
            if p not in pastas:
                pastas.append(p)
    return pastas


LOG_FILE = os.path.join(BASE, "LOGS", "automation.log")
JANELA_FILE = os.path.join(BASE, "LOGS", "janela.txt")   # tamanho/posicao do painel

# ---- conexao ----
PORT = None               # None = detecta sozinho; ou force, ex.: "COM5"
PICO_VIDS = {0x239A, 0x2E8A}   # Adafruit (CircuitPython) / Raspberry Pi
DEVICE_NAME = "pico-hid"
ACK_TIMEOUT_S = 2.0       # espera pela confirmacao de recebimento
DONE_MARGIN_S = 3.0       # folga alem da duracao prevista da sequencia
HEARTBEAT_S = 1.0         # intervalo do "ping" enviado ao Pico
HOST_TIMEOUT_MS = 5000    # Pico solta tudo se ficar esse tempo sem ouvir o PC
RECONNECT_S = 2.0         # intervalo entre tentativas de reconexao

# ---- acoes ----
PRESS_MS = 80             # tempo padrao de tecla/botao pressionado
SETTLE_MS = 50            # pausa entre mover o mouse e clicar

# ---- deteccao de imagem ----
CONFIANCA = 0.60          # semelhanca minima (0 a 1) para "imagem encontrada"
# Captura compartilhada: UMA foto da tela inteira serve a todas as funcoes
# durante este tempo (ms). Menos CPU e todas veem o mesmo instante.
# 0 = desliga (cada funcao fotografa so a sua regiao, como antes).
CAPTURA_COMPARTILHADA_MS = 80
# Leitura do ALVO compartilhada: Next Target/Assist, Atacar, SPOIL, DEBUFF e Auto
# Loot usam a mesma leitura do alvo por este tempo (s). 0 = cada um le a sua.
CACHE_ALVO_S = 0.1

# ---- atalho global de PARAR TUDO (funciona com qualquer janela em foco) ----
# (modificadores, tecla virtual). Modificadores: ALT=1, CTRL=2, SHIFT=4.
# 0x13 = Pause/Break. Ex.: Ctrl+Alt+F12 = (2 | 1, 0x7B). None = desativado.
HOTKEY_PARAR = (0, 0x13)
HOTKEY_PARAR_NOME = "Pause/Break"


def garantir_estrutura():
    """Cria as pastas que faltarem ao lado do programa e, se nao existir um
    funcoes.json, grava o modelo que vem embutido no executavel."""
    for pasta in (os.path.dirname(FUNCOES_FILE), IMAGENS_PROJETO,
                  os.path.dirname(LOG_FILE)):
        os.makedirs(pasta, exist_ok=True)
    if not os.path.isfile(FUNCOES_FILE):
        # 1a vez neste PC: usa o modelo que veio no pacote completo
        # (SEQUENCES\funcoes_padrao.json; o pacote NAO traz funcoes.json, entao
        # extrair por cima de uma instalacao nunca apaga a configuracao) ou o do exe
        for modelo in (os.path.join(os.path.dirname(FUNCOES_FILE), "funcoes_padrao.json"),
                       os.path.join(getattr(sys, "_MEIPASS", ""), "SEQUENCES", "funcoes.json")):
            if os.path.isfile(modelo):
                shutil.copyfile(modelo, FUNCOES_FILE)
                break


# log: no maximo 5 arquivos de 2 MB (automation.log, .1 ... .5) - o mais velho sai
LOG_TAMANHO = 2 * 1024 * 1024
LOG_ARQUIVOS = 5
LOG_REPETIDA_S = 30          # a mesma mensagem dentro de 30 s vira 1 linha "(+N iguais)"


class _SemRepeticao(logging.Filter):
    """Junta mensagens IGUAIS seguidas (ex.: "hawk ausente, apertei..."): grava a
    1a e, passados LOG_REPETIDA_S, a proxima diz quantas foram puladas.
    Mensagens do alvo (encontrado/morto) sempre entram: mostram o ritmo da caca."""

    def __init__(self):
        super().__init__()
        self.vistas = {}

    def filter(self, record):
        import time
        texto = record.getMessage()
        if "Alvo" in texto or record.levelno >= logging.WARNING:
            return True
        agora = time.monotonic()
        antes, pulos = self.vistas.get(texto, (None, 0))
        if antes is not None and agora - antes < LOG_REPETIDA_S:
            self.vistas[texto] = (antes, pulos + 1)
            return False
        self.vistas[texto] = (agora, 0)
        if len(self.vistas) > 500:
            self.vistas.clear()
        if pulos:
            record.msg = "%s  (+%d iguais nos %d s anteriores)" % (texto, pulos, LOG_REPETIDA_S)
            record.args = ()
        return True


def setup_logging():
    from logging.handlers import RotatingFileHandler
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    h = RotatingFileHandler(LOG_FILE, maxBytes=LOG_TAMANHO, backupCount=LOG_ARQUIVOS,
                            encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    h.addFilter(_SemRepeticao())
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.addHandler(h)
