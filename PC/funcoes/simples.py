"""simples.py - funcao generica "imagem -> passos". E a base do Summon e do
Recharge, e serve para criar outras funcoes so pelo funcoes.json.

  - Sem 'condicao': executa os passos sempre, a cada 'intervalo_s'.
  - Com 'condicao': executa quando a imagem esta "presente" ou "ausente" na
    regiao; enquanto a condicao nao e atendida, confere a cada 'checar_a_cada_s'.
"""
import config

from .base import Funcao


class FuncaoSimples(Funcao):
    def __init__(self, d, *args):
        self.passos = d.get("passos", [])
        self.condicao = d.get("condicao")
        self.intervalo = float(d.get("intervalo_s", 1.0))
        self.checar = float(d.get("checar_a_cada_s", 1.0))
        super().__init__(d, *args)

    def problema(self):
        if not self.passos:
            return "nenhum passo configurado"
        return self.imagens_faltando([self.condicao["imagem"]]) if self.condicao else None

    def condicao_atendida(self):
        """Confere a imagem e atualiza o texto de status mostrado no painel."""
        c = self.condicao
        if c is None:
            return True
        minimo = c.get("confianca") or config.CONFIANCA
        nota = self.visao.semelhancas([c["imagem"]], c.get("regiao"))[c["imagem"]]
        presente = nota >= minimo
        quando = c.get("quando", "ausente")
        atendida = presente == (quando == "presente")
        self.status = "%s %.2f (mín %.2f): %s%s" % (
            c["imagem"], nota, minimo, "presente" if presente else "ausente",
            "" if atendida else " - aguardando ficar " + quando)
        return atendida

    def ciclo(self):
        if not self.condicao_atendida():
            return self.checar
        if self.enviar(self.passos):
            if self.condicao is not None:
                self._avisar("%s: agiu (%s)" % (self.nome, self.status))
        else:
            self.status += " - NÃO consegui enviar a tecla"
        return self.intervalo
