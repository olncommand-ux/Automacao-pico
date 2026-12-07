"""atacar.py - FUNCAO 2: aperta as teclas de ataque enquanto houver alvo valido.

  - Lista de teclas (adicionar/remover no Ajustar): cada uma com o seu
    intervalo e a caixa "ativa". Enquanto o estado for "atacando", cada tecla
    ativa e apertada no seu intervalo; as teclas saem uma de cada vez.
  - Com o DEBUFF ligado, so comeca depois que ele aplicar os debuffs no alvo.
  - Para quando aparece a imagem de morto (ou quando o Next Target desiste).
  - Ligada sozinha (Next Target em OFF): ataca apenas alvos da lista de
    atacar selecionados a mao e, diante de um alvo da lista de nao atacar,
    aperta a tecla de cancelar uma vez.

Esta funcao nao troca de alvo e nao decide desistir: isso e do Next Target.
"""
import time

from .alvo import ATACANDO
from .base import Funcao


def teclas_de_ataque(d):
    """Lista de teclas do Atacar (aceita o formato antigo: 'tecla' + 'intervalo_s')."""
    if isinstance(d.get("teclas"), list) and d["teclas"]:
        return d["teclas"]
    return [{"tecla": d.get("tecla", "F1"), "a_cada_s": d.get("intervalo_s", 1.0), "ativa": True}]


class Atacar(Funcao):
    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.teclas = teclas_de_ataque(d)
        self._cancelado = False
        self._proxima_tecla = {}          # indice -> instante em que pode apertar de novo
        self._alvo_visto = None
        super().__init__(d, controller, visao, avisar)

    def _ativas(self):
        return [(n, t) for n, t in enumerate(self.teclas) if t.get("ativa", True) and t.get("tecla")]

    def problema(self):
        if not self._ativas():
            return "nenhuma tecla de ataque ativa (use Ajustar)"
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        return self.imagens_faltando(self.alvo.imagens_necessarias())

    def ao_ligar(self):
        if not self.alvo.next_target_ativo():
            self.alvo.reiniciar()
        self._cancelado = False
        self._proxima_tecla = {}

    def ciclo(self):
        alvo = self.alvo
        estado = alvo.atualizar()
        if alvo.proibido:
            # com o Next Target ligado, e ele quem cancela e troca de alvo
            if alvo.tecla_cancelar and not alvo.next_target_ativo() \
                    and not self._cancelado and self.apertar(alvo.tecla_cancelar):
                self._cancelado = True
            return 0.2
        self._cancelado = False
        if estado == ATACANDO:
            if alvo.aguardando_debuff():
                self.status = "aguardando o SPOIL" if alvo.aguardando_spoil() \
                    else "aguardando o DEBUFF"
                return 0.1
            if alvo.alvo_id != self._alvo_visto:      # alvo novo: todas as teclas na hora
                self._alvo_visto = alvo.alvo_id
                self._proxima_tecla = {}
            agora = time.monotonic()
            ativas = self._ativas()
            vencidas = [(n, t) for n, t in ativas if agora >= self._proxima_tecla.get(n, 0.0)]
            for ordem, (n, t) in enumerate(vencidas):
                if ordem and not self.dormir(0.05):
                    break
                if not self.apertar(t["tecla"]):
                    break
                self._proxima_tecla[n] = agora + float(t.get("a_cada_s", 1.0))
            self.status = "teclas: " + ", ".join(t["tecla"] for _, t in ativas)
            proxima = min(self._proxima_tecla.get(n, 0.0) for n, _ in ativas)
            return max(0.05, min(0.2, proxima - time.monotonic()))
        return 0.2          # sem alvo valido: so observa a tela
