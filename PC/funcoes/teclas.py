"""teclas.py - FUNCAO 6 (F7): aperta em loop cada tecla marcada como ativa,
cada uma no seu intervalo (contado de inicio a inicio). As teclas saem uma
de cada vez.

Editavel no Ajustar: nome no painel, lista de teclas (ativa, tecla,
"a cada") e tempo de cada tecla pressionada.
"""
import time

from .base import Funcao


class RepetirTeclas(Funcao):
    def __init__(self, d, *args):
        self.itens = d["itens"]
        self.duracao = int(d.get("duration_ms", 30))
        self._proxima_tecla = {}
        super().__init__(d, *args)

    def _ativos(self):
        return [(n, i) for n, i in enumerate(self.itens) if i.get("ativa", True)]

    def problema(self):
        return None if self._ativos() else "nenhuma tecla marcada como ativa (use Ajustar)"

    def ao_ligar(self):
        self._proxima_tecla = {}

    def ciclo(self):
        agora = time.monotonic()
        ativos = self._ativos()
        vencidos = [(n, i) for n, i in ativos if agora >= self._proxima_tecla.get(n, 0.0)]
        if vencidos:
            passos = [{"command": "key_press", "key": i["tecla"],
                       "duration_ms": self.duracao, "after_ms": 10} for _, i in vencidos]
            passos[-1].pop("after_ms")
            self.enviar(passos)
            for n, i in vencidos:
                self._proxima_tecla[n] = agora + float(i.get("a_cada_s", 0.1))
        proxima = min(self._proxima_tecla.get(n, 0.0) for n, _ in ativos)
        return max(0.005, proxima - time.monotonic())
