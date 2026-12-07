"""aoe.py - FUNCAO: AOE. Segue o lider pelo assist e solta skills de area no mob dele.

    lider sem mob -> aperta a tecla de assist a cada X s (o personagem fica com
                     o lider selecionado e o segue)
    lider pegou um mob (aparece a barra de HP) ->
        espera 'espera_inicial_s' (0,5 s: o lider junta os mobs) e usa as skills
        da lista, em ORDEM DE PRIORIDADE: a primeira que estiver pronta (cada
        uma com a propria recarga 'intervalo_s') - por ate 'tempo_max_s' (5 s)
        ou ate o mob morrer
    passou dos 5 s -> aperta o assist de novo:
        - se o lider continua no MESMO mob, bate ate matar (sem limite);
        - se ele trocou de mob, recomeca (espera inicial + 5 s) no mob novo.
    mob morreu -> volta ao assist.

  Mob novo = o EstadoAlvo trocou de alvo (HP maximo diferente) OU o HP do alvo
  subiu de repente (mob do mesmo tipo, cheio).
  Herda do Assist: lista de NAO ATACAR, alvo do grupo nao e atacado (a janela
  de alvo de um jogador nao tem barra de HP), confirmacao, HP parado e o clique
  no nick do membro quando fica sem alvo. Ligar o AOE desliga o Assist e o
  Next Target (so uma funcao manda no alvo).
"""
import time

from .assist import Assist


def skills_padrao():
    return [{"nome": "AOE 1", "tecla": "F1", "intervalo_s": 1.0, "ativa": True},
            {"nome": "AOE 2", "tecla": "F2", "intervalo_s": 3.0, "ativa": False}]


class AOE(Assist):
    def __init__(self, d, controller, visao, avisar, alvo):
        self.skills = [dict(s) for s in d.get("skills", skills_padrao())
                       if isinstance(s, dict) and (s.get("tecla") or "").strip()]
        self.espera_inicial = float(d.get("espera_inicial_s", 0.5))
        self.tempo_max = float(d.get("tempo_max_s", 5))           # 0 = sem limite
        self._prontas = {}
        self._mob_id = None
        self._mob_inicio = 0.0
        self._ate_matar = False
        self._hp_visto = None
        super().__init__(d, controller, visao, avisar, alvo)
        self.limite = 0.0                  # o limite do Assist cancelaria o alvo: aqui nao

    def _ativas(self):
        return [s for s in self.skills if s.get("ativa", True)]

    def problema(self):
        if not self._ativas():
            return "cadastre pelo menos uma skill com tecla (Ajustar)"
        return super().problema()

    def ao_ligar(self):
        super().ao_ligar()
        self._novo_mob(None)
        self.status = "seguindo pelo assist (%s)" % self.tecla

    def _novo_mob(self, id_alvo):
        self._mob_id = id_alvo
        self._mob_inicio = time.monotonic()
        self._ate_matar = False
        self._prontas = {}
        self._hp_visto = None

    def _hp_subiu(self):
        """Mob do mesmo tipo trocado: o HP subiu mais de 10% do maximo de repente."""
        a = self.alvo
        if a.hp_num is None:
            return False
        atual, maximo = a.hp_num
        antes, self._hp_visto = self._hp_visto, atual
        return antes is not None and maximo and atual - antes > 0.10 * maximo

    def _lutando(self):
        a = self.alvo
        agora = time.monotonic()
        if a.alvo_id != self._mob_id or self._hp_subiu():
            self._novo_mob(a.alvo_id)
            self._hp_visto = a.hp_num[0] if a.hp_num else None
        # confirmacao e HP parado do Assist (podem apertar o assist ou largar o alvo)
        r = super()._lutando()
        if self.status != "atacando o alvo do assist":
            return r
        passou = agora - self._mob_inicio
        if self.tempo_max and not self._ate_matar and passou > self.espera_inicial + self.tempo_max:
            # 5 s: assist de novo. Mesmo mob -> bate ate matar; mob novo -> recomeca
            if self.apertar(self.tecla):
                self._ate_matar = True
                self.status = "%g s no mob: assist de novo (mesmo mob = bater até matar)" % (
                    self.tempo_max)
            return 0.2
        if passou < self.espera_inicial:
            self.status = "mob do líder: esperando %.1f s para juntar" % (
                self.espera_inicial - passou)
            return min(0.1, self.espera_inicial - passou)
        for s in self._ativas():
            chave = s["tecla"]
            if agora >= self._prontas.get(chave, 0.0):
                if self.apertar(chave):
                    self._prontas[chave] = agora + float(s.get("intervalo_s", 1.0) or 0)
                    self.status = "%s (%s)%s" % (s.get("nome") or "skill", chave,
                                                 " - até matar" if self._ate_matar else
                                                 " - %.0f/%g s" % (passou - self.espera_inicial,
                                                                   self.tempo_max))
                return 0.15
        proxima = min(self._prontas.values()) - agora if self._prontas else 0.1
        self.status = "esperando recarga das skills" + (" (até matar)" if self._ate_matar else "")
        return max(0.05, min(0.2, proxima))
