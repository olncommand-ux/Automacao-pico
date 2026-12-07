"""alvo.py - o que o programa SABE sobre o alvo selecionado no jogo.

Este arquivo so observa a tela e guarda o estado. Ele nao aperta tecla
nenhuma e nao decide desistir de um alvo: isso e trabalho do next_target.py.

    PROCURANDO --(alvo vivo e nao proibido)--------------------> ATACANDO

"Alvo vivo" depende do modo (combate.modo_alvo):
    "qualquer": a barra de HP vermelha aparece na regiao da barra
                (qualquer monstro, menos os da lista de nao atacar)
    "lista":    alguma imagem da lista de atacar aparece na regiao do alvo
    ATACANDO   --(imagem de morto, ou alguem chama desistir())---> PROCURANDO
    ATACANDO   --(janela do alvo sumiu por 'sumiu_s', 0,8 s)-------> PROCURANDO

Configuracao: bloco "combate" do funcoes.json (editado no Ajustar do Next Target).
"""
import threading
import os
import time

import estatisticas

import config
from vision import listar_imagens, localizar

PROCURANDO, ATACANDO = "procurando", "atacando"


class EstadoAlvo:
    def __init__(self, cfg, visao, avisar):
        self.cfg = cfg
        self.visao = visao
        self._avisar = avisar
        self.regiao = cfg["regiao"]
        self.morto = cfg["imagem_morto"]
        self.confianca = cfg.get("confianca") or config.CONFIANCA
        # tecla apertada diante de um alvo da lista de NAO ATACAR (vazio = nenhuma)
        self.tecla_cancelar = (cfg.get("tecla_cancelar") or "").strip()
        # "qualquer" ou "lista" (sem a chave: "lista", o comportamento antigo; a
        # atualizacao do funcoes.json grava "qualquer")
        self.modo = cfg.get("modo_alvo", "lista")
        self.regiao_hp = cfg.get("regiao_hp")              # regiao da barra de HP
        self.alvos = []               # imagens que DEVEM ser atacadas
        self.nao_atacar = []          # imagens que devem ser puladas
        self.membros = []             # funcoes que usam este estado
        self.estado = PROCURANDO
        self.proibido = None          # nome do alvo proibido visto agora (ou None)
        self.leitura = ""             # notas da ultima leitura da tela (para o painel)
        self.hp_pct = None            # HP do alvo em %, medido pelo Next Target
        self.hp_num = None            # (atual, maximo) lido do texto da barra do alvo
        # caveira (imagem de morto) precisa de nota alta: um retrato de mob vivo
        # chega a ~0,6 de parecenca com ela; a caveira de verdade da ~1,0
        self.confianca_morto = float(cfg.get("confianca_morto", max(0.8, self.confianca)))
        self.sinais_morte = ""
        # aliados: nicks do grupo (Heal/Recharge). Alvo com esse nome NAO e atacado
        self.aliados = []
        self.grupo = {}
        self.aliado = None
        self._aliado_cache = (0.0, None)
        # leitura do alvo compartilhada: varias funcoes chamam atualizar() quase ao
        # mesmo tempo; dentro de 0,1 s o resultado anterior vale para todas
        self._lido_em = -1.0
        self.cache_s = float(cfg.get("cache_s", config.CACHE_ALVO_S))
        # troca de alvo no meio da luta: percebida pelo HP maximo (o numero depois da "/")
        self._max_atual = None
        self._max_novo = None
        # alvo sumiu no meio da luta (ESC, mob sumiu, alvo perdido): sem barra,
        # sem numero e sem caveira por 'sumiu_s' segundos -> volta a procurar
        self.sumiu_s = float(cfg.get("sumiu_s", 0.8))
        self._sumiu_desde = None
        self.hp_checado = False       # o Next Target ja conferiu o HP deste alvo?
        self._inicio = 0.0
        self._ataque_s = 0.0
        self._ultimo_tick = 0.0
        self.alvo_id = 0              # aumenta a cada alvo novo encontrado
        self.debuff_feito = 0         # alvo_id que ja recebeu o debuff
        self.morte_id = 0             # aumenta a cada alvo morto (imagem de morto)
        self.loot_feito = 0           # morte_id que ja teve o loot coletado
        self.spoil_feito = 0          # alvo_id em que o SPOIL ja terminou (com ou sem sucesso)
        self.spoil_ok = 0             # alvo_id em que o SPOIL deu certo
        self._spoil_fim = 0.0         # quando o SPOIL terminou (o limite do DEBUFF conta dai)
        self.morte_alvo = 0           # alvo_id do ultimo alvo que morreu
        self.sweep_feito = 0          # morte_id que ja teve o Sweep
        self._morte_em = 0.0
        self._espera_troca_ate = 0.0
        self._aviso_proibido = 0.0
        self._lock = threading.Lock()

    # ---------------- listas de imagens ----------------
    def carregar_listas(self):
        """Nomes do JSON + imagens das pastas 'alvos' e 'nao_atacar'."""
        self.alvos = self._lista("alvos", "pasta_alvos", "alvos")
        self.nao_atacar = self._lista("nao_atacar", "pasta_nao_atacar", "nao_atacar")
        return self.alvos

    def _lista(self, chave, chave_pasta, pasta_padrao):
        nomes = list(self.cfg.get(chave) or [])
        for nome in listar_imagens(self.cfg.get(chave_pasta, pasta_padrao)):
            if localizar(nome) not in [localizar(n) for n in nomes]:
                nomes.append(nome)
        return nomes

    def imagens_necessarias(self):
        atacar = self.alvos if self.modo == "lista" else []
        return atacar + self.nao_atacar + [self.morto]

    def problema_config(self):
        """Texto se falta algo para reconhecer o alvo; None se esta pronto."""
        self.carregar_listas()
        if self.modo == "lista":
            if not self.alvos:
                return ("nenhuma imagem na lista de atacar (modo 'só os da lista'): "
                        "cadastre pelo Ajustar do Next Target")
        elif not self.regiao_hp:
            return ("marque a região da barra de HP no Ajustar do Next Target "
                    "(é por ela que o alvo é reconhecido)")
        return None

    # ---------------- consultas ----------------
    def next_target_ativo(self):
        return any(getattr(m, "dono_do_alvo", False) and m.ativa for m in self.membros)

    def debuff_ligado(self):
        return any(getattr(m, "aplica_debuff", False) and m.ativa and m.pode_agir()
                   for m in self.membros)

    # ---------------- SPOIL / Sweep ----------------
    def _spoilers(self):
        return [m for m in self.membros
                if getattr(m, "aplica_spoil", False) and m.ativa and m.pode_agir()]

    def spoil_terminado(self, alvo_id, sucesso):
        """O SPOIL avisa que terminou neste alvo (libera DEBUFF e ataque)."""
        if self.alvo_id == alvo_id:
            self.spoil_feito = alvo_id
            self._spoil_fim = time.monotonic()
            if sucesso:
                self.spoil_ok = alvo_id

    def aguardando_spoil(self):
        """True enquanto o SPOIL ainda trabalha no alvo atual (vem antes do
        DEBUFF e do ataque). Passado o 'limite_s' do SPOIL, libera assim mesmo."""
        if self.estado != ATACANDO or self.spoil_feito == self.alvo_id:
            return False
        spoilers = self._spoilers()
        if not spoilers:
            return False
        limite = max(m.limite for m in spoilers)
        if time.monotonic() - self._inicio > limite:
            self.spoil_terminado(self.alvo_id, False)
            self._avisar("SPOIL passou de %g s: seguindo assim mesmo" % limite)
            return False
        return True

    def aguardando_sweep(self):
        """True enquanto o Sweep do ultimo alvo morto (que estava spoilado)
        ainda nao saiu. O Auto Loot e o Next Target esperam."""
        if self.sweep_feito == self.morte_id or self.morte_alvo != self.spoil_ok \
                or not self.morte_id:
            return False
        varredores = [m for m in self._spoilers() if getattr(m, "tecla_sweep", "")]
        if not varredores:
            return False
        limite = max(m.limite_sweep for m in varredores)
        if time.monotonic() - self._morte_em > limite:
            self.sweep_feito = self.morte_id
            self._avisar("Sweep passou de %g s: seguindo assim mesmo" % limite)
            return False
        return True

    def aguardando_debuff(self):
        """True enquanto o DEBUFF ainda nao terminou de agir no alvo atual (e
        tambem enquanto o SPOIL, que vem antes, trabalha). Depois de
        'limite_s' segundos o ataque e liberado mesmo assim."""
        if self.aguardando_spoil():
            return True
        if self.estado != ATACANDO or self.debuff_feito == self.alvo_id \
                or not self.debuff_ligado():
            return False
        limite = max((m.limite for m in self.membros
                      if getattr(m, "aplica_debuff", False)), default=8)
        inicio = max(self._inicio, self._spoil_fim if self.spoil_feito == self.alvo_id else 0.0)
        if time.monotonic() - inicio > limite:
            self.debuff_feito = self.alvo_id
            self._avisar("DEBUFF passou de %g s: atacando assim mesmo" % limite)
            return False
        return True

    def aguardando_loot(self):
        """True enquanto o Auto Loot ainda nao coletou o loot do ultimo alvo
        morto. Depois de 'limite_s' segundos o Next Target segue assim mesmo."""
        if self.aguardando_sweep():
            return True
        if self.loot_feito == self.morte_id:
            return False
        lootadores = [m for m in self.membros
                      if getattr(m, "faz_loot", False) and m.ativa and m.pode_agir()]
        if not lootadores:
            return False
        limite = max(m.limite for m in lootadores)
        if time.monotonic() - self._morte_em > limite:
            self.loot_feito = self.morte_id
            self._avisar("Auto Loot passou de %g s: seguindo para o próximo alvo" % limite)
            return False
        return True

    def tempo_atacando(self):
        """Segundos de ataque contados so enquanto o Next Target pode agir
        (START ligado e a tela dele em foco)."""
        return self._ataque_s if self.estado == ATACANDO else 0.0

    def contar_tempo(self):
        """Chamado a cada ciclo do Next Target: soma o tempo desde o ultimo
        ciclo. Intervalos grandes (tela trocada, pausa) contam no maximo 0,5 s."""
        agora = time.monotonic()
        # enquanto o DEBUFF conjura, o ataque ainda nao comecou: nao conta
        if self.estado == ATACANDO and not self.aguardando_debuff():
            self._ataque_s += min(agora - self._ultimo_tick, 0.5)
        self._ultimo_tick = agora

    def resumo(self):
        if self.estado == ATACANDO:
            estado = "atacando há %d s" % self.tempo_atacando()
            if self.hp_num is not None:
                estado += "  |  HP do alvo %d / %d (%.0f%%)" % (
                    self.hp_num[0], self.hp_num[1], 100.0 * self.hp_num[0] / self.hp_num[1])
            elif self.hp_pct is not None:
                estado += "  |  HP do alvo %.0f%%" % self.hp_pct
        else:
            estado = "procurando alvo"
        return "%s   [mín %.2f]  %s" % (estado, self.confianca, self.leitura)

    # ---------------- mudancas de estado ----------------
    def reiniciar(self):
        with self._lock:
            self.estado = PROCURANDO
            self.proibido = None
            self._espera_troca_ate = 0.0

    def alvo_trocado(self):
        """O Next Target avisa que apertou a tecla: pode aceitar alvo de novo."""
        self._espera_troca_ate = 0.0

    def desistir(self, motivo):
        """Larga o alvo atual e volta a procurar."""
        with self._lock:
            self._desistir(motivo)

    def _desistir(self, motivo):
        if self.estado != ATACANDO:
            return
        self.estado = PROCURANDO
        # sem isso o mesmo alvo, ainda na tela, seria "encontrado" de novo na hora
        self._espera_troca_ate = time.monotonic() + 3.0
        self._avisar(motivo)

    def _mudou_o_maximo(self):
        """True quando o HP maximo do alvo mudou em 2 leituras seguidas
        (uma leitura errada do numero nao conta)."""
        if self.hp_num is None:
            return False
        maximo = self.hp_num[1]
        if self._max_atual is None:
            self._max_atual = maximo
            return False
        if maximo == self._max_atual:
            self._max_novo = None
            return False
        if self._max_novo == maximo:
            self._max_atual, self._max_novo = maximo, None
            return True
        self._max_novo = maximo
        return False

    def _checar_aliado(self):
        """Nick do grupo no alvo? (no maximo 1 vez a cada 0,5 s)"""
        if not self.aliados:
            return None
        agora = time.monotonic()
        if agora - self._aliado_cache[0] < 0.5:
            return self._aliado_cache[1]
        r = self.visao.nick_no_alvo(self.aliados, self.regiao) \
            if hasattr(self.visao, "nick_no_alvo") else None
        self._aliado_cache = (agora, r)
        return r

    def atualizar(self, nova=False):
        """Olha a tela, atualiza o estado e o devolve. Se outra funcao acabou de
        ler (ha menos de 'cache_s'), devolve o mesmo resultado sem ler de novo."""
        with self._lock:
            if not nova and time.monotonic() - self._lido_em < self.cache_s:
                return self.estado
        estado = self._atualizar()
        self._lido_em = time.monotonic()
        return estado

    def _atualizar(self):
        notas = self.visao.semelhancas(self.imagens_necessarias(), self.regiao)
        caveira = notas[self.morto] >= (self.confianca_morto if self.regiao_hp
                                        else self.confianca)
        proibido = next((a for a in self.nao_atacar if notas[a] >= self.confianca), None)
        if self.regiao_hp:
            self.hp_pct, self.hp_num = self.visao.alvo_hp(self.regiao_hp)
            # morto: a caveira no retrato vale, a menos que o numero diga que o
            # HP e maior que 0; ou o numero "0 / ..." confirmado pela barra vazia
            # (ou pela caveira). Assim um sinal errado sozinho nao engana.
            num0 = self.hp_num is not None and self.hp_num[0] == 0
            num_vivo = self.hp_num is not None and self.hp_num[0] > 0
            vazio = not self.hp_pct
            morto = (caveira and not num_vivo) or (num0 and (vazio or caveira))
            self.sinais_morte = ", ".join(k for k, v in (("caveira", caveira), ("HP 0", num0),
                                                         ("barra vazia", vazio)) if v)
        else:
            morto = caveira
        if self.modo == "lista":
            alvo = next((a for a in self.alvos if notas[a] >= self.confianca), None)
            nomes = self.alvos + self.nao_atacar
        else:
            # qualquer alvo com a barra de HP vermelha visivel (morto = barra vazia)
            alvo = "HP %.0f%%" % self.hp_pct if self.hp_pct else None
            nomes = self.nao_atacar
        aliado = self._checar_aliado() if (alvo and not morto) else None
        self.aliado = aliado
        if aliado:
            alvo = None                    # aliado nunca e alvo de ataque
        self.leitura = "  |  ".join(
            "%s %.2f" % (n, notas[n]) for n in sorted(nomes, key=lambda n: -notas[n])[:4])
        if alvo and not morto and not proibido and self.nao_atacar and self.estado == PROCURANDO:
            # o nome e a barra vem de duas capturas: se o alvo apareceu entre elas,
            # o nome pode nao ter sido visto. Antes de atacar, confere de novo.
            notas2 = self.visao.semelhancas(self.nao_atacar, self.regiao, nova=True)
            proibido = next((a for a in self.nao_atacar if notas2[a] >= self.confianca), None)
            if proibido:
                alvo = None
        with self._lock:
            agora = time.monotonic()
            if alvo is not None or self.hp_num is not None or caveira or morto:
                self._sumiu_desde = None
            self.proibido = proibido if not morto else None
            if self.proibido:
                # alvo da lista de NAO ATACAR: nunca entra (nem fica) em ataque
                if self.estado == ATACANDO:
                    self._desistir("Alvo '%s' está na lista de não atacar: próximo" % proibido)
                elif agora - self._aviso_proibido > 3:
                    self._aviso_proibido = agora
                    self._avisar("Alvo '%s' está na lista de não atacar: próximo" % proibido)
            elif aliado and self.estado == ATACANDO:
                self._desistir("Alvo é do grupo (%s): não ataco" % os.path.basename(aliado))
            elif self.estado == ATACANDO and not morto and self._mudou_o_maximo():
                # o lider trocou de alvo no meio (assist de confirmacao/Bufar):
                # e outro mob - SPOIL/DEBUFF/contagens recomecam
                self.alvo_id += 1
                self._inicio = agora
                self._ataque_s = 0.0
                self.hp_checado = False
                self._avisar("Alvo trocou (HP máximo %d): tratando como mob novo" % self._max_atual)
            elif self.estado == PROCURANDO:
                if alvo and not morto and agora >= self._espera_troca_ate:
                    self.estado = ATACANDO
                    self._max_atual = self.hp_num[1] if self.hp_num else None
                    self._max_novo = None
                    self._inicio = agora
                    self._ataque_s = 0.0
                    self._ultimo_tick = agora
                    self.alvo_id += 1
                    self.hp_checado = False
                    self._avisar("Alvo encontrado (%s)" % alvo)
            elif self.regiao_hp and self.estado == ATACANDO and not morto and alvo is None \
                    and self.hp_num is None and not caveira:
                # so com a barra de HP do alvo marcada: sem ela (modo lista antigo) o
                # nome pisca e "sumir" nao quer dizer nada
                if self._sumiu_desde is None:
                    self._sumiu_desde = agora
                elif agora - self._sumiu_desde >= self.sumiu_s:
                    self.estado = PROCURANDO
                    self._sumiu_desde = None
                    self._espera_troca_ate = 0.0
                    self._avisar("Alvo sumiu da tela (sem barra de HP): procurando o próximo")
            elif morto:
                self.estado = PROCURANDO
                self.morte_id += 1
                estatisticas.somar("mobs")
                self.morte_alvo = self.alvo_id
                self._morte_em = agora
                self._avisar("Alvo morto: procurando o próximo")
            return self.estado
