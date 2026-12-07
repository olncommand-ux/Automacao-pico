"""next_target.py - FUNCAO 1: procura alvo e decide tudo sobre ele.

Regras (todas editaveis no Ajustar):
  1. Enquanto nao houver alvo valido, aperta a tecla de proximo alvo (F2)
     no intervalo configurado.
  2. Alvo da lista de NAO ATACAR: aperta a tecla de cancelar e procura outro.
  3. Alvo valido (qualquer alvo com a barra de HP vermelha, menos os de nao
     atacar; ou, no modo "so os da lista", alvo da lista de atacar): entrega
     para a funcao Atacar (estado "atacando").
  4. HP parado: X segundos depois de achar o alvo, mede o HP do alvo pela cor
     da barra (ate onde vai o vermelho), uma unica vez. Se ainda estiver acima
     do percentual de "cheio", o ataque nao esta tirando vida: procura outro
     alvo (so a tecla de proximo alvo, sem cancelar).
  5. N tentativas seguidas sem alvo valido: aperta a tecla alternativa (F5),
     espera e avalia o alvo que ela selecionou com as mesmas regras.
  6. Opcional: desistir do alvo apos X segundos de ataque.
  Com o Auto Loot ligado, depois que o alvo morre espera o loot ser coletado
  antes de apertar a tecla de proximo alvo.

Esta funcao NAO aperta a tecla de ataque: isso e da funcao Atacar.
"""
import time

from .alvo import ATACANDO
from .base import Funcao


class NextTarget(Funcao):
    dono_do_alvo = True     # as regras de desistir so valem com esta funcao ligada

    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.tecla = d["tecla"]
        self.intervalo = float(d.get("intervalo_s", 2.0))
        # regra 5
        self.max_tentativas = int(d.get("tentativas_sem_alvo", 0))   # 0 = desligado
        self.tecla_sem_alvo = d.get("tecla_sem_alvo", "F5")
        self.espera_sem_alvo = float(d.get("espera_sem_alvo_s", 1.0))
        # regra 4
        hp = d.get("hp_parado") or {}
        self.hp_apos = float(hp.get("apos_s", 0))                    # 0 = desligado
        self.hp_cheio = float(hp.get("cheio_pct", 98))               # % considerado "cheio"
        # regra 6
        self.desistir_apos = float(d.get("desistir_apos_s", 0))      # 0 = desligado
        self._zerar()
        super().__init__(d, controller, visao, avisar)

    def _zerar(self):
        self._tentativas = 0
        self._proximo_toque = 0.0
        self._cancelado = False
        self._olhar_proibido_apos = 0.0

    def problema(self):
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        if self.hp_apos and not self.alvo.regiao_hp:
            return "marque a região da barra de HP (Ajustar) ou coloque 0 em 'Conferir o HP após'"
        return self.imagens_faltando(self.alvo.imagens_necessarias())

    def ao_ligar(self):
        self.alvo.reiniciar()
        self._zerar()

    def ciclo(self):
        # Olha a tela a cada 0,2 s (reacao rapida) e so aperta teclas na hora certa.
        alvo = self.alvo
        estado = alvo.atualizar()
        alvo.contar_tempo()
        if estado == ATACANDO:
            self._tentativas = 0            # alvo valido encontrado: zera a contagem
            self._proximo_toque = 0.0       # ao voltar a procurar, age na hora
            self._conferir_alvo_em_ataque()
            return 0.2
        agora = time.monotonic()

        # alvo acabou de morrer: espera o Auto Loot coletar antes do proximo alvo
        if alvo.aguardando_loot():
            self._proximo_toque = 0.0
            return 0.1

        # regra 2: alvo proibido -> cancelar (uma vez por alvo) e logo trocar
        if alvo.proibido and alvo.tecla_cancelar and not self._cancelado \
                and agora >= self._olhar_proibido_apos:
            if self.apertar(alvo.tecla_cancelar):
                self._cancelado = True
                self._proximo_toque = time.monotonic() + 0.3
            return 0.1

        if agora < self._proximo_toque:
            return min(0.2, self._proximo_toque - agora)

        # regra 5: esgotou as tentativas -> tecla alternativa
        if self.max_tentativas and self._tentativas >= self.max_tentativas:
            self._tentativas = 0
            if self.apertar(self.tecla_sem_alvo):
                self._avisar("%s: %d tentativas sem alvo, apertei %s" % (
                    self.nome, self.max_tentativas, self.tecla_sem_alvo))
                self._novo_alvo_selecionado()
            self._proximo_toque = time.monotonic() + self.espera_sem_alvo
            return 0.2

        # regra 1: proximo alvo
        if self.apertar(self.tecla):
            self._tentativas += 1
            self._novo_alvo_selecionado()
        self._proximo_toque = time.monotonic() + self.intervalo
        return 0.2

    def _novo_alvo_selecionado(self):
        self._cancelado = False
        self.alvo.alvo_trocado()
        # da tempo da tela mostrar o novo alvo antes de julgar se e proibido
        self._olhar_proibido_apos = time.monotonic() + 0.5

    def _conferir_alvo_em_ataque(self):
        """Regras 4 e 6: decide se larga o alvo que esta sendo atacado."""
        alvo = self.alvo
        tempo = alvo.tempo_atacando()
        if self.desistir_apos and tempo > self.desistir_apos:
            alvo.desistir("Ataque passou de %g s: procurando outro alvo" % self.desistir_apos)
        elif self.hp_apos and alvo.regiao_hp and not alvo.hp_checado \
                and tempo >= self.hp_apos:
            alvo.hp_checado = True          # uma unica checagem por alvo
            pct = self.visao.hp_percentual(alvo.regiao_hp)
            if pct >= self.hp_cheio:
                alvo.desistir("HP do alvo ainda em %.0f%% após %g s: procurando outro alvo"
                              % (pct, self.hp_apos))
