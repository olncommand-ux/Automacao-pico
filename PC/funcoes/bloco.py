"""bloco.py - BLOCO de buffs dentro do Bufar (SONG e buffs de OL).

Um bloco e uma lista de buffs que sao lancados JUNTOS, em ordem:

  1. CONFERENCIA DO BLOCO: uma captura da barra de buffs; o bloco esta ok se
     todos os itens ativos aparecem, numa mesma linha (em qualquer ordem).
  2. Se faltar 'minimo_faltando' (1) ou mais em 'leituras' (2) leituras
     seguidas: lanca TODOS os itens em ordem ('lancar_todos'; desligado = so os
     que faltam), esperando 'intervalo_s' (tempo de conjuracao) entre eles.
  3. Depois confere 1 por 1: o que nao apareceu (stun, debuff, silencio...) e
     lancado de novo, ate 'tentativas' (3) vezes, com 'espera_tentativa_s' (2 s)
     entre elas. Se ainda faltar, avisa e tenta de novo depois de
     'minimo_entre_blocos_s' (30 s) - sem travar a rotina e sem gastar MP a toa.

Um item so conta como presente se (a) a nota da imagem passa da 'confianca',
(b) ali ele se parece mais consigo mesmo do que com outro item do bloco e
(c) a DIFERENCA MEDIA de cor entre o pedaco da tela e a imagem e no maximo
'diferenca_maxima' (40, de 0 a 255). Icones de formato parecido e cor
diferente (ex.: fire x warrior) dao diferenca > 50; o mesmo icone com o
contador em cima fica perto de 25.

Seguranca por tempo (como antes): os itens duram 'duracao_s'; nos ultimos
'contador_s' o sumico e ignorado; nunca dois blocos com menos de
'minimo_entre_blocos_s' de diferenca.
"""
import time

import estatisticas


def songs_padrao():
    nomes = ("vita", "earth", "fury", "fire", "warrior", "vampire")
    return {"ativo": False, "nome": "SONG", "regiao": None, "confianca": 0.75,
            "diferenca_maxima": 40, "minimo_faltando": 1, "leituras": 2, "intervalo_s": 1.6,
            "duracao_s": 300, "contador_s": 60, "minimo_entre_blocos_s": 30,
            "lancar_todos": True, "tentativas": 3, "espera_tentativa_s": 2,
            "lista": [{"nome": n.upper(), "imagem": "songs/" + n, "tecla": "F%d" % (6 + i),
                       "ativa": True} for i, n in enumerate(nomes)]}


OL_IMAGENS = ("olacumen", "olctr", "olmdef", "olzerk", "olaccuracy", "olcondition",
              "olgshield", "olhaste", "olshield", "olww", "icone_11_sem_nome")


def bloco_ol_padrao():
    d = dict(songs_padrao())
    d.update({"nome": "Buffs OL", "duracao_s": 1200, "lista": [
        {"nome": n, "imagem": "buffs_ol/" + n, "tecla": "", "ativa": False} for n in OL_IMAGENS]})
    return d


class Bloco:
    def __init__(self, cfg, padrao, funcao):
        c = dict(padrao)
        c.update(cfg or {})
        # compatibilidade com o formato antigo dos songs
        if "so_os_que_faltam" in (cfg or {}) and "lancar_todos" not in (cfg or {}):
            c["lancar_todos"] = not cfg["so_os_que_faltam"]
        self.cfg = c
        self.f = funcao                 # o Bufar: enviar, dormir, visao, _avisar, prioridade
        self.nome = c.get("nome") or "Bloco"
        self.lancado_em = None
        self._faltando_seguidas = 0
        self.status = ""

    # ---------------- configuracao ----------------
    def ativos(self):
        if not self.cfg.get("ativo"):
            return []
        return [x for x in self.cfg.get("lista", [])
                if isinstance(x, dict) and x.get("ativa", True) and x.get("imagem")
                and (x.get("tecla") or "").strip()]

    def imagens(self):
        return [x["imagem"] for x in self.ativos()]

    def reiniciar(self):
        self._faltando_seguidas = 0

    # ---------------- leitura ----------------
    def ler(self, itens=None):
        """({imagem: presente?}, {imagem: detalhes}, bloco_ok) com UMA captura."""
        import numpy as np
        itens = self.ativos() if itens is None else itens
        if not itens:
            return {}, {}, True
        minimo = float(self.cfg.get("confianca", 0.75))
        dif_max = float(self.cfg.get("diferenca_maxima", 40) or 0)
        nomes = [x["imagem"] for x in self.ativos()]        # compara com o bloco todo
        foto, _, res = self.f.visao.analisar(nomes, self.cfg.get("regiao"), comparar=True)
        presentes, info = {}, {}
        for x in itens:
            r = res.get(x["imagem"]) or {"nota": 0.0}
            ok = r["nota"] >= minimo and not r.get("vencido_por")
            dif = None
            if ok and dif_max:
                try:
                    modelo = self.f.visao._modelo(x["imagem"])
                    pedaco = foto[r["y"]:r["y"] + r["h"], r["x"]:r["x"] + r["w"]]
                    if pedaco.shape[:2] == modelo.shape[:2]:
                        dif = float(np.abs(pedaco.astype(np.int16) - modelo.astype(np.int16)).mean())
                        ok = dif <= dif_max
                except Exception:
                    dif = None
            presentes[x["imagem"]] = ok
            info[x["imagem"]] = dict(r, diferenca=dif, presente=ok)
        achados = [info[x["imagem"]] for x in itens if presentes[x["imagem"]]]
        bloco_ok = len(achados) == len(itens) and (
            max(a["y"] for a in achados) - min(a["y"] for a in achados) <= 6)
        return presentes, info, bloco_ok

    def fase(self, agora=None):
        """'livre', 'contador' (ultimos segundos: ignora o sumico) ou None."""
        if self.lancado_em is None:
            return None
        agora = time.monotonic() if agora is None else agora
        passou = agora - self.lancado_em
        duracao = float(self.cfg.get("duracao_s", 300))
        contador = float(self.cfg.get("contador_s", 60))
        if duracao - contador <= passou < duracao:
            return "contador"
        return "livre"

    # ---------------- ciclo ----------------
    def ciclo(self):
        """'lancou', 'pendente' (faltando, confirmando nas proximas leituras)
        ou None (nada a fazer)."""
        itens = self.ativos()
        if not itens:
            self.status = ""
            return None
        presentes, _, bloco_ok = self.ler(itens)
        try:
            self.f.icones.update(presentes)               # painel: ponto verde/vermelho
        except AttributeError:
            pass
        faltando = [x for x in itens if not presentes[x["imagem"]]]
        resumo = "%s: %d/%d ativos%s" % (self.nome, len(itens) - len(faltando), len(itens),
                                         " (bloco ok)" if bloco_ok else "")
        if bloco_ok or not faltando:
            self.status = resumo
            self._faltando_seguidas = 0
            return None
        if self.fase() == "contador":
            restam = float(self.cfg.get("duracao_s", 300)) - (time.monotonic() - self.lancado_em)
            self.status = "%s (contador: acabam em ~%.0f s)" % (resumo, max(0, restam))
            self._faltando_seguidas = 0
            return None
        if self.lancado_em is not None:
            desde = time.monotonic() - self.lancado_em
            if desde < float(self.cfg.get("minimo_entre_blocos_s", 30)):
                self.status = "%s (lançado há %.0f s)" % (resumo, desde)
                self._faltando_seguidas = 0
                return None
        precisa = len(faltando) >= max(1, int(self.cfg.get("minimo_faltando", 1)))
        self._faltando_seguidas = self._faltando_seguidas + 1 if precisa else 0
        leituras = max(1, int(self.cfg.get("leituras", 2)))
        if not precisa or self._faltando_seguidas < leituras:
            self.status = resumo + (" [%d/%d]" % (self._faltando_seguidas, leituras)
                                    if precisa else "")
            return "pendente" if precisa else None
        self._faltando_seguidas = 0
        lancar = itens if self.cfg.get("lancar_todos", True) else faltando
        if not self._lancar(lancar):
            return "lancou"
        self.lancado_em = time.monotonic()
        estatisticas.somar("songs")
        self.f._avisar("%s: %s lançado (%s)" % (self.f.nome, self.nome,
                                                ", ".join(x["tecla"] for x in lancar)))
        falhou = self.conferir_e_repetir(itens)
        if falhou:
            self.status = "%s: faltando depois de %d tentativa(s): %s" % (
                self.nome, int(self.cfg.get("tentativas", 3)),
                ", ".join(x.get("nome") or x["tecla"] for x in falhou))
            self.f._avisar("%s: %s (stun/debuff? tenta de novo depois do 'mín. entre blocos')"
                           % (self.f.nome, self.status))
        else:
            self.status = "%s lançado e conferido" % self.nome
        return "lancou"

    def conferir_e_repetir(self, itens):
        """Confere 1 por 1 e relanca so o que faltou. Devolve o que ainda falta."""
        tentativas = max(0, int(self.cfg.get("tentativas", 3)))
        espera = float(self.cfg.get("espera_tentativa_s", 2))
        falhou = []
        for n in range(tentativas + 1):
            presentes, _, _ = self.ler(itens)
            falhou = [x for x in itens if not presentes[x["imagem"]]]
            if not falhou or n == tentativas:
                break
            self.f._avisar("%s: %s não apareceu, tentativa %d/%d: %s" % (
                self.f.nome, self.nome, n + 1, tentativas,
                ", ".join(x.get("nome") or x["tecla"] for x in falhou)))
            if n > 0 and not self.f.dormir(espera):      # stun/debuff: espera um pouco
                break
            if not self._lancar(falhou):
                break
        return falhou

    def _lancar(self, itens):
        intervalo = float(self.cfg.get("intervalo_s", 1.6))
        for x in itens:
            if not self.f.enviar([{"command": "key_press", "key": x["tecla"]}]):
                return False
            if not self.f.dormir(intervalo):
                return False
        return True
