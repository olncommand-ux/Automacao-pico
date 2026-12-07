"""alternar.py - FUNCAO 7: alterna entre as janelas do jogo.

Repete em ordem a lista de etapas. Cada etapa (toda editavel no Ajustar):
    - move o mouse para X, Y e clica (botao direito por padrao) para dar foco
      a janela daquela tela;
    - aperta a tecla de assist N vezes, com uma pausa entre os toques;
    - fica "tempo na tela" segundos nessa tela antes de ir para a proxima.

Enquanto esta ligada, as funcoes marcadas "so na tela 1/2" so agem quando a
sua tela esta em foco. A troca de janela nunca acontece no meio da acao de
outra funcao (todas as acoes passam pela mesma trava).
"""
import time

from .base import Funcao


class AlternarTelas(Funcao):
    def __init__(self, d, *args):
        self.etapas = d.get("etapas", [])
        self._indice = 0
        super().__init__(d, *args)

    def _ativas(self):
        return [e for e in self.etapas if e.get("ativa", True)]

    def problema(self):
        ativas = self._ativas()
        if not ativas:
            return "nenhuma etapa ativa (use Ajustar)"
        sem_posicao = [e.get("nome") or "etapa" for e in ativas
                       if not e.get("x") and not e.get("y")]
        if sem_posicao:
            return "capture a posição de: %s (Ajustar > Capturar posição)" % ", ".join(sem_posicao)
        return None

    def ao_ligar(self):
        self._indice = 0

    def desligar(self, parar_pico=True):
        super().desligar(parar_pico)
        self.ctrl.tela_atual = None      # sem alternancia: todas as telas valem

    def encerrar(self):
        self.ctrl.tela_atual = None
        super().encerrar()

    def ciclo(self):
        ativas = self._ativas()
        if not ativas:
            return 0.5
        etapa = ativas[self._indice % len(ativas)]
        passos = [{"command": "mouse_click", "x": int(etapa["x"]), "y": int(etapa["y"]),
                   "button": etapa.get("botao", "RIGHT"), "after_ms": 150}]
        tecla, vezes = (etapa.get("tecla") or "").strip(), int(etapa.get("vezes", 2))
        pausa_ms = int(float(etapa.get("pausa_s", 0.3)) * 1000)
        for n in range(vezes if tecla else 0):
            passos.append({"command": "key_press", "key": tecla,
                           "after_ms": pausa_ms if n < vezes - 1 else 0})

        def trocar():                    # dentro da trava: ninguem age no meio
            self.ctrl.tela_atual = etapa.get("tela")

        if self.enviar(passos, antes=trocar):
            self._indice = (self._indice + 1) % len(ativas)
            self.status = "em foco: %s (tela %s)" % (etapa.get("nome") or "etapa",
                                                      etapa.get("tela", "?"))
            self._desde = time.monotonic()
            return float(etapa.get("tempo_s", 1.0))
        return 0.2
