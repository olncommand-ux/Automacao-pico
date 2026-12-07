"""base.py - o que toda funcao tem em comum: thread propria, botao ON/OFF,
envio de teclas ao Pico e tratamento de erros.

Cada funcao (um arquivo desta pasta) so precisa implementar:
    problema()  -> texto se nao pode ligar, ou None
    ao_ligar()  -> prepara o estado ao passar para ON
    ciclo()     -> faz UM passo e devolve quantos segundos esperar ate o proximo
"""
import logging
import threading
import time

from serial_manager import NotConnected, PicoError
from vision import VisaoIndisponivel, inventario, localizar

log = logging.getLogger("funcoes")


class Funcao:
    # Prioridade: enquanto uma funcao de nivel MAIOR estiver agindo (pediu
    # prioridade), esta espera - nao decide nem aperta nada - e depois continua.
    #   0 = rotina normal (Next Target, Atacar, DEBUFF, Auto Loot, F7...)
    #   1 = Bufar      2 = Heal/Recharge
    nivel_prioridade = 0

    def __init__(self, definicao, controller, visao, avisar):
        self.id = definicao["id"]
        self.nome = definicao["nome"]
        self.ctrl = controller
        self.visao = visao
        self._avisar = avisar            # avisar(texto) -> quadro de mensagens
        self.ativa = False
        self.execucoes = 0
        self.executando = False
        self.status = ""                 # texto curto mostrado no painel
        self.icones = {}                 # imagem -> presente? (ultima leitura; painel)
        # "so na tela": None/"qualquer" = em qualquer tela; 1 ou 2 = so quando
        # "Alternar telas" estiver com essa janela em foco
        self.tela = definicao.get("tela", "qualquer")
        self._proxima = 0.0
        self._sair = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="fn-" + self.id).start()

    # ---------------- para as subclasses ----------------
    def imagens_do_painel(self):
        """Imagens mostradas como icones no painel (padrao: nenhuma)."""
        return []

    def problema(self):
        return None

    def ao_ligar(self):
        pass

    def ciclo(self):
        raise NotImplementedError

    @staticmethod
    def imagens_faltando(nomes):
        """Mensagem de erro se alguma imagem nao existir; None se todas existem."""
        faltam = [n for n in nomes if localizar(n) is None]
        if not faltam:
            return None
        return "imagem não encontrada: %s. O que existe: %s" % (
            ", ".join(faltam), inventario())

    def tela_ok(self, tela):
        """A tela pedida esta em foco? (sempre True sem "Alternar telas")."""
        if tela in (None, "", "qualquer"):
            return True
        atual = getattr(self.ctrl, "tela_atual", None)
        return atual is None or str(atual) == str(tela)

    # ---------------- prioridade ----------------
    def _prioridades(self):
        prio = getattr(self.ctrl, "prioridades", None)
        return prio if isinstance(prio, dict) else None

    def pedir_prioridade(self, segundos=None):
        """As funcoes de nivel menor ficam em espera ate soltar_prioridade()
        (ou ate 'segundos', se informado)."""
        prio = self._prioridades()
        if prio is not None:
            ate = float("inf") if segundos is None else time.monotonic() + segundos
            prio[self.id] = (self.nivel_prioridade, ate, self.nome)

    def soltar_prioridade(self, depois_s=0.0):
        """Libera as outras funcoes (agora, ou daqui a 'depois_s' segundos)."""
        prio = self._prioridades()
        if prio is not None and self.id in prio:
            if depois_s > 0:
                prio[self.id] = (prio[self.id][0], time.monotonic() + depois_s, self.nome)
            else:
                prio.pop(self.id, None)

    def bloqueada_por(self):
        """Nome da funcao de prioridade maior que esta agindo agora, ou None."""
        prio = self._prioridades()
        if not prio:
            return None
        agora = time.monotonic()
        for dono, (nivel, ate, nome) in list(prio.items()):
            if dono != self.id and nivel > self.nivel_prioridade and ate > agora:
                return nome
        return None

    def pode_agir(self):
        """START geral ligado e a tela desta funcao em foco."""
        return getattr(self.ctrl, "rodando", True) and self.tela_ok(self.tela)

    def enviar(self, passos, tela=None, antes=None):
        """Executa os passos no Pico (uma funcao por vez). True se concluiu.
        tela: alem da tela da funcao, exige esta (regra com "so na tela").
        antes: chamado dentro da trava, logo antes de enviar."""
        with self.ctrl.trava:
            # conferido DENTRO da trava: a tela nao troca entre a conferencia e o envio
            if not self.ativa or not self.pode_agir() or not self.tela_ok(tela) \
                    or self.bloqueada_por():
                return False
            if antes is not None:
                antes()
            self.executando = True
            try:
                ok = self.ctrl.executar(passos)
            finally:
                self.executando = False
        if ok:
            self.execucoes += 1
        return ok

    def apertar(self, tecla):
        return self.enviar([{"command": "key_press", "key": tecla}])

    def dormir(self, segundos):
        """Espera interrompivel. False se a funcao foi desligada no meio."""
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if not self.ativa or self._sair.is_set() or not self.pode_agir():
                return False
            time.sleep(0.05)
        return True

    # ---------------- controle ----------------
    def ligar(self):
        motivo = self.problema()
        if motivo:
            self._avisar("%s: não ligou - %s" % (self.nome, motivo))
            return False
        self.ao_ligar()
        self._proxima = 0.0
        self.ativa = True
        self._avisar("%s: ON" % self.nome)
        return True

    def desligar(self, parar_pico=True):
        era_ativa, self.ativa = self.ativa, False
        self.status = ""
        self.icones = {}
        self.soltar_prioridade()
        if self.executando and parar_pico:
            self.ctrl.parar()            # interrompe a sequencia em andamento
        if era_ativa:
            self._avisar("%s: OFF" % self.nome)

    def encerrar(self):
        self.ativa = False
        self.soltar_prioridade()
        self._sair.set()

    def _loop(self):
        while not self._sair.is_set():
            if not self.ativa or not self.ctrl.connected or not self.pode_agir():
                time.sleep(0.05)
                continue
            if self.bloqueada_por():         # cura/buff em andamento: espera e depois segue
                time.sleep(0.05)
                continue
            falta = self._proxima - time.monotonic()
            if falta > 0:
                time.sleep(min(0.05, falta))    # espera curta: respeita intervalos pequenos
                continue
            try:
                espera = self.ciclo()
                self._proxima = time.monotonic() + espera
            except VisaoIndisponivel as e:
                self.ativa = False
                self.soltar_prioridade()
                self._avisar("%s: desligada - %s" % (self.nome, e))
            except PicoError as e:
                if e.code == "busy":
                    self._proxima = time.monotonic() + 0.2
                else:   # erro de configuracao: nao adianta repetir
                    self.ativa = False
                    self._avisar("%s: desligada - erro do Pico: %s" % (self.nome, e))
            except (NotConnected, TimeoutError) as e:
                log.warning("%s: %s", self.id, e)
                self._proxima = time.monotonic() + 1.0
            except Exception as e:
                log.exception("falha inesperada em %s", self.id)
                self.ativa = False
                self.soltar_prioridade()
                self._avisar("%s: desligada - %s" % (self.nome, e))
