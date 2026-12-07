"""autoloot.py - FUNCAO: coleta o loot quando o alvo morre.

    imagem de morto aparece -> aperta a tecla de loot N vezes (com intervalo)
                            -> espera -> so entao o Next Target chama o proximo alvo

Tudo editavel no Ajustar: nome, tecla (F4), vezes (4), intervalo entre os
toques (0,3 s), espera depois do loot e "so na tela".
So age quando o alvo MORRE (imagem de morto). Trocas de alvo por outros
motivos (HP parado, nao atacar, limite de tempo) nao disparam o loot.
Se o loot nao conseguir sair em 'limite_s' segundos (pausado, outra tela),
o Next Target segue assim mesmo.
"""
import estatisticas

from .base import Funcao


class AutoLoot(Funcao):
    faz_loot = True

    def __init__(self, d, controller, visao, avisar, alvo):
        self.alvo = alvo
        alvo.membros.append(self)
        self.tecla = d.get("tecla", "F4")
        self.vezes = int(d.get("vezes", 4))
        self.intervalo = float(d.get("intervalo_s", 0.3))
        self.espera_depois = float(d.get("espera_depois_s", 0))
        self.limite = float(d.get("limite_s", 5))
        super().__init__(d, controller, visao, avisar)

    def problema(self):
        if not self.tecla or self.vezes < 1:
            return "preencha a tecla e quantas vezes (use Ajustar)"
        motivo = self.alvo.problema_config()
        if motivo:
            return motivo
        return self.imagens_faltando(self.alvo.imagens_necessarias())

    def ao_ligar(self):
        self.alvo.loot_feito = self.alvo.morte_id      # mortes antigas nao contam
        self.status = "aguardando o próximo alvo morrer"

    def ciclo(self):
        alvo = self.alvo
        alvo.atualizar()                  # detecta a morte mesmo sem o Next Target
        if alvo.loot_feito == alvo.morte_id:
            return 0.1
        if alvo.aguardando_sweep():        # o Sweep (SPOIL) vem antes do loot
            self.status = "aguardando o Sweep"
            return 0.1
        morte = alvo.morte_id
        pausa_ms = int(self.intervalo * 1000)
        passos = [{"command": "key_press", "key": self.tecla,
                   "after_ms": pausa_ms if n < self.vezes - 1 else 0}
                  for n in range(self.vezes)]
        if not self.enviar(passos):
            return 0.1                    # tenta de novo (o Next Target espera ate o limite)
        if self.espera_depois and not self.dormir(self.espera_depois):
            pass
        if alvo.morte_id == morte:
            alvo.loot_feito = morte       # libera o Next Target
            estatisticas.somar("loot")
        self.status = "último loot: %s x%d" % (self.tecla, self.vezes)
        self._avisar("%s: %s" % (self.nome, self.status))
        return 0.1
