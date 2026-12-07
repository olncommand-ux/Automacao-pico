"""vision.py - reconhecimento de imagem em uma regiao da tela (roda no PC).
As bibliotecas so sao exigidas quando alguma funcao usa imagens."""
import os
import threading
import time

import config

# Arquivos que nunca sao imagens (o resto e aceito, qualquer que seja o formato)
IGNORAR = (".txt", ".ini", ".db", ".json", ".py", ".lnk", ".zip")


class VisaoIndisponivel(Exception):
    pass


def _chave(nome_arquivo):
    """Nome sem formato e sem diferenca de maiusculas: 'Undead.JPEG' -> 'undead'."""
    return nome_arquivo.lower().split(".")[0].strip()


def _e_imagem(pasta, arquivo):
    return (not arquivo.startswith(".") and not arquivo.lower().endswith(IGNORAR)
            and os.path.isfile(os.path.join(pasta, arquivo)))


def _subpasta(raiz, sub):
    """Acha a subpasta sem diferenciar maiusculas ('alvos' acha 'ALVOS')."""
    if not sub:
        return raiz
    for d in sorted(os.listdir(raiz)):
        if d.lower() == sub.lower() and os.path.isdir(os.path.join(raiz, d)):
            return os.path.join(raiz, d)
    return None


SEM_USO = "_sem_uso"


def desempatar_nicks(achados):
    """Dois nicks no MESMO lugar (ex.: 'YourBro' encaixa no comeco de
    'YourStepDad'): fica so o de nota maior; o outro conta como ausente."""
    itens = sorted(((n, p) for n, p in achados.items() if p), key=lambda a: -a[1][4])
    ocupados, saida = [], dict(achados)
    for n, (x, y, w, h, nota) in itens:
        for (ox, oy, ow, oh) in ocupados:
            ix = max(0, min(x + w, ox + ow) - max(x, ox))
            iy = max(0, min(y + h, oy + oh) - max(y, oy))
            if ix * iy > 0.5 * min(w * h, ow * oh):
                saida[n] = None
                break
        else:
            ocupados.append((x, y, w, h))
    return saida


def localizar(nome):
    """Caminho completo de uma imagem. O FORMATO NAO IMPORTA: 'undead',
    'undead.jpeg' e 'UNDEAD.png' acham o mesmo arquivo. Procura na subpasta
    indicada (ex.: 'buffs/haste'), depois em qualquer outra pasta. None se nao achar."""
    sub, base = os.path.split(nome.replace("\\", "/"))
    chave = _chave(base)
    for raiz in config.pastas_imagens():
        # IMAGENS\_sem_uso (Galeria de imagens) fica de fora: o que foi guardado
        # la nao e usado por nada
        pastas = [_subpasta(raiz, sub)] + [d for d, _, _ in os.walk(raiz)
                                           if SEM_USO not in d.replace("\\", "/").split("/")]
        for pasta in pastas:
            if pasta is None:
                continue
            for f in sorted(os.listdir(pasta)):
                if _chave(f) == chave and _e_imagem(pasta, f):
                    return os.path.join(pasta, f)
    return None


def nome_relativo(caminho):
    """'C:/.../IMAGENS/songs/vita.png' -> 'songs/vita' (como vai no funcoes.json)."""
    for raiz in config.pastas_imagens():
        raiz = os.path.abspath(raiz)
        c = os.path.abspath(caminho)
        if c.lower().startswith(raiz.lower() + os.sep):
            rel = os.path.relpath(c, raiz).replace("\\", "/")
            return os.path.splitext(rel)[0]
    return os.path.splitext(os.path.basename(caminho))[0]


def listar_imagens(subpasta):
    """Todas as imagens de uma subpasta (em todas as pastas de imagens)."""
    nomes = []
    for raiz in config.pastas_imagens():
        sub = _subpasta(raiz, subpasta)
        if sub is not None:
            for f in sorted(os.listdir(sub)):
                nome = subpasta + "/" + _chave(f)
                if _e_imagem(sub, f) and nome not in nomes:
                    nomes.append(nome)
    return nomes


def inventario():
    """Texto com o que existe nas pastas de imagens (para mensagens de erro)."""
    partes = []
    for raiz in config.pastas_imagens():
        achados = []
        for d, _, arquivos in os.walk(raiz):
            rel = os.path.relpath(d, raiz)
            for f in sorted(arquivos):
                if _e_imagem(d, f):
                    achados.append(f if rel == "." else rel + "\\" + f)
        partes.append("%s -> %s" % (raiz, ", ".join(achados[:40]) or "(vazia)"))
    return " | ".join(partes) or "nenhuma pasta de imagens existe"


FOLGA = 6   # pixels de folga em volta da imagem ao ampliar uma regiao


def ampliar_regiao(regiao, largura, altura):
    """Devolve a regiao, ampliada em volta do centro se for menor que
    largura x altura (+ folga). Nunca sai para coordenadas negativas."""
    r = dict(regiao)
    for eixo, tam, minimo in (("left", "width", largura), ("top", "height", altura)):
        falta = minimo + 2 * FOLGA - r[tam]
        if falta > 0:
            r[eixo] = max(0, r[eixo] - (falta + 1) // 2)
            r[tam] = minimo + 2 * FOLGA
    return r


def unir_regioes(a, b):
    """Menor retangulo que contem as duas regioes."""
    left, top = min(a["left"], b["left"]), min(a["top"], b["top"])
    direita = max(a["left"] + a["width"], b["left"] + b["width"])
    baixo = max(a["top"] + a["height"], b["top"] + b["height"])
    return {"left": left, "top": top, "width": direita - left, "height": baixo - top}


class Visao:
    def __init__(self, compartilhar_ms=None):
        self._modelos = {}
        self._local = threading.local()   # um capturador por thread
        self._libs = None
        # captura compartilhada: ultima foto da tela inteira e quando foi tirada
        self.compartilhar_ms = (config.CAPTURA_COMPARTILHADA_MS if compartilhar_ms is None
                                else compartilhar_ms)
        self._quadro = None
        self._quadro_t = -1.0
        self._quadro_trava = threading.Lock()
        self._fotos = {}                  # regiao -> (instante, foto) recentes
        self.fotos_tiradas = 0            # quantas capturas de verdade (diagnostico)
        self.fotos_servidas = 0           # quantas vezes alguem pediu uma foto

    def _carregar_libs(self):
        if self._libs is None:
            try:
                import cv2
                import mss
                import numpy as np
            except ImportError:
                raise VisaoIndisponivel(
                    "instale: pip install opencv-python mss numpy")
            self._libs = (cv2, mss, np)
        return self._libs

    def _modelo(self, nome):
        if nome not in self._modelos:
            cv2, _, np = self._carregar_libs()
            caminho = localizar(nome)
            if caminho is None:
                raise VisaoIndisponivel(
                    "imagem '%s' nao encontrada. O que existe: %s" % (nome, inventario()))
            img = cv2.imdecode(np.fromfile(caminho, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise VisaoIndisponivel(
                    "nao consegui abrir como imagem (salve em PNG ou JPG): " + caminho)
            self._modelos[nome] = img
        return self._modelos[nome]

    def _sct(self):
        _, mss, _ = self._carregar_libs()
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = self._local.sct = (getattr(mss, "MSS", None) or mss.mss)()
        return sct

    def _grab(self, regiao):
        cv2, _, np = self._carregar_libs()
        sct = self._sct()
        self.fotos_tiradas += 1
        return cv2.cvtColor(np.array(sct.grab(regiao or sct.monitors[1])), cv2.COLOR_BGRA2BGR)

    def capturar(self, regiao, nova=False):
        """Foto (BGR) de uma regiao da tela; None = tela principal inteira.

        Captura compartilhada (CAPTURA_COMPARTILHADA_MS): a mesma regiao pedida
        por varias funcoes no mesmo instante (ex.: o alvo, lido pelo Next
        Target, Atacar, Spoil, DEBUFF e Auto Loot; o seu HP, lido pelo Heal e
        pelo vigia) e fotografada UMA vez e reaproveitada. Se houver uma foto
        recente da tela inteira, qualquer regiao sai recortada dela.
        nova=True forca uma foto nova (ex.: logo depois de esconder o painel)."""
        self._carregar_libs()
        self.fotos_servidas += 1
        ttl = float(self.compartilhar_ms or 0) / 1000.0
        if ttl <= 0:
            return self._grab(regiao)
        chave = None if regiao is None else (int(regiao["left"]), int(regiao["top"]),
                                             int(regiao["width"]), int(regiao["height"]))
        with self._quadro_trava:
            agora = time.monotonic()
            if not nova:
                # 1. recorte da foto recente da tela inteira
                if self._quadro is not None and agora - self._quadro_t <= ttl:
                    if chave is None:
                        return self._quadro.copy()
                    mon = self._sct().monitors[1]
                    x0, y0 = chave[0] - int(mon.get("left", 0)), chave[1] - int(mon.get("top", 0))
                    q = self._quadro
                    if x0 >= 0 and y0 >= 0 and x0 < q.shape[1] and y0 < q.shape[0]:
                        return q[y0:y0 + chave[3], x0:x0 + chave[2]].copy()
                # 2. a mesma regiao, fotografada agora ha pouco por outra funcao
                if chave is not None:
                    guardada = self._fotos.get(chave)
                    if guardada is not None and agora - guardada[0] <= ttl:
                        return guardada[1].copy()
            foto = self._grab(regiao)
            if chave is None:
                self._quadro, self._quadro_t = foto, agora
            else:
                if len(self._fotos) > 64:          # limpa as velhas
                    self._fotos = {k: v for k, v in self._fotos.items() if agora - v[0] <= ttl}
                self._fotos[chave] = (agora, foto)
            return foto.copy()

    def salvar(self, nome, regiao, subpasta=""):
        """Recorta a regiao da tela e grava como imagem de reconhecimento
        (PNG). Substitui a imagem de mesmo nome, se existir. Retorna o caminho."""
        cv2, _, _ = self._carregar_libs()
        chave = _chave(os.path.basename(nome.replace("\\", "/")))
        if not chave or any(c in chave for c in '\\/:*?"<>|'):
            raise VisaoIndisponivel("nome de imagem invalido: '%s'" % nome)
        img = self.capturar(regiao)
        antigo = localizar((subpasta + "/" if subpasta else "") + chave)
        if antigo:
            pasta = os.path.dirname(antigo)
            os.remove(antigo)
        else:
            raizes = config.pastas_imagens()
            pasta = os.path.join(raizes[0] if raizes else config.IMAGENS_PROJETO, subpasta)
            os.makedirs(pasta, exist_ok=True)
        caminho = os.path.join(pasta, chave + ".png")
        ok, dados = cv2.imencode(".png", img)
        if not ok:
            raise VisaoIndisponivel("nao consegui gerar a imagem")
        dados.tofile(caminho)          # funciona com acentos no caminho
        self._modelos.clear()
        return caminho

    def semelhancas(self, imagens, regiao, nova=False):
        """Captura a regiao UMA vez e compara com cada imagem.
        Retorna {imagem: 0..1}. regiao = {"left","top","width","height"} em
        pixels, ou None para a tela principal inteira (mais lento e menos preciso)."""
        cv2, _, _ = self._carregar_libs()
        modelos = {nome: self._modelo(nome) for nome in imagens}
        if regiao is not None and modelos:
            # A regiao nunca pode ser menor que a imagem procurada: se for,
            # ela e ampliada em volta do centro ate a imagem caber com folga.
            regiao = ampliar_regiao(regiao,
                                    max(m.shape[1] for m in modelos.values()),
                                    max(m.shape[0] for m in modelos.values()))
        tela = self.capturar(regiao, nova=nova)
        notas = {}
        for nome, modelo in modelos.items():
            if modelo.shape[0] > tela.shape[0] or modelo.shape[1] > tela.shape[1]:
                notas[nome] = 0.0      # imagem maior que a tela inteira: nunca encontrada
                continue
            notas[nome] = float(
                cv2.matchTemplate(tela, modelo, cv2.TM_CCOEFF_NORMED).max())
        return notas

    # ---------------- analise com posicao (Bufar) ----------------
    def analisar(self, imagens, regiao, comparar=False, foto=None):
        """Como semelhancas(), mas devolve tambem ONDE cada imagem foi achada.
        comparar=True: uma imagem so "vence" no ponto em que foi achada se,
        ali, ela se parecer mais consigo mesma do que com qualquer outra da
        lista (evita confundir buffs parecidos).
        Retorna (foto, regiao_usada, {nome: {"nota", "x", "y", "w", "h",
        "vencido_por", "nota_rival"}}). x, y relativos a foto."""
        cv2, _, _ = self._carregar_libs()
        modelos = {nome: self._modelo(nome) for nome in imagens}
        if regiao is not None and modelos:
            regiao = ampliar_regiao(regiao,
                                    max(m.shape[1] for m in modelos.values()),
                                    max(m.shape[0] for m in modelos.values()))
        if foto is None:
            foto = self.capturar(regiao)
        res = {}
        for nome, modelo in modelos.items():
            h, w = modelo.shape[:2]
            if h > foto.shape[0] or w > foto.shape[1]:
                res[nome] = {"nota": 0.0, "x": 0, "y": 0, "w": w, "h": h,
                             "vencido_por": None, "nota_rival": 0.0}
                continue
            _, nota, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(foto, modelo,
                                                                 cv2.TM_CCOEFF_NORMED))
            res[nome] = {"nota": float(nota), "x": x, "y": y, "w": w, "h": h,
                         "vencido_por": None, "nota_rival": 0.0}
        if comparar and len(modelos) > 1:
            for nome, r in res.items():
                if r["nota"] <= 0:
                    continue
                # pedaco da tela onde esta imagem foi achada (+2 px de folga)
                y0, x0 = max(0, r["y"] - 2), max(0, r["x"] - 2)
                pedaco = foto[y0:r["y"] + r["h"] + 2, x0:r["x"] + r["w"] + 2]
                for outro, modelo in modelos.items():
                    if outro == nome:
                        continue
                    if modelo.shape[0] > pedaco.shape[0] or modelo.shape[1] > pedaco.shape[1]:
                        modelo = cv2.resize(modelo, (r["w"], r["h"]))
                        if modelo.shape[0] > pedaco.shape[0] or modelo.shape[1] > pedaco.shape[1]:
                            continue
                    nota_outro = float(cv2.matchTemplate(pedaco, modelo,
                                                         cv2.TM_CCOEFF_NORMED).max())
                    if nota_outro > r["nota"] and nota_outro > r["nota_rival"]:
                        r["vencido_por"], r["nota_rival"] = outro, nota_outro
        return foto, regiao, res

    def desenhar_diagnostico(self, foto, resultados, minimos):
        """Copia da foto com um retangulo em cada imagem achada:
        verde = presente, vermelho = abaixo do minimo, laranja = vencida por outra."""
        cv2, _, _ = self._carregar_libs()
        img = cv2.resize(foto, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
        img = cv2.copyMakeBorder(img, 18, 22, 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        for nome, r in resultados.items():
            minimo = minimos.get(nome, config.CONFIANCA)
            if r["vencido_por"]:
                cor = (0, 140, 255)
            elif r["nota"] >= minimo:
                cor = (0, 200, 0)
            else:
                cor = (0, 0, 255)
            x, y = r["x"] * 3, r["y"] * 3 + 18
            cv2.rectangle(img, (x, y), (x + r["w"] * 3, y + r["h"] * 3), cor, 2)
            # quem perdeu para outro buff escreve embaixo, para nao cobrir o vencedor
            ty = y + r["h"] * 3 + 14 if r["vencido_por"] else max(12, y - 4)
            texto = "%s %.2f" % (os.path.basename(nome), r["nota"])
            if r["vencido_por"]:
                texto += " (e %s)" % os.path.basename(r["vencido_por"])
            cv2.putText(img, texto, (x, min(img.shape[0] - 2, ty)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, cor, 1)
        return img

    # ---------------- barra de HP medida pela cor ----------------
    @staticmethod
    def _mascara_vermelha(foto):
        """Pixels "vermelho de barra de HP": R alto e bem maior que G e B.
        Texto branco (numeros de HP) e a parte vazia (escura) nao contam."""
        cor = foto.astype("int32")
        r, g, b = cor[:, :, 2], cor[:, :, 1], cor[:, :, 0]
        return (r >= 110) & ((r - g) >= 50) & ((r - b) >= 50)

    @staticmethod
    def _extensao(mascara):
        """(primeira, ultima) coluna do trecho vermelho continuo que comeca na
        primeira coluna vermelha; ignora pontinhos soltos depois de um vao.
        None se nao houver vermelho."""
        colunas = mascara.mean(axis=0) >= 0.25          # numeros por cima nao cortam
        if not colunas.any():
            return None
        primeira = int(colunas.argmax())
        ultima, vao = primeira, 0
        for x in range(primeira + 1, len(colunas)):
            if colunas[x]:
                ultima, vao = x, 0
            else:
                vao += 1
                if vao > 3:
                    break
        return primeira, ultima

    def hp_percentual(self, regiao, foto=None):
        """Percentual de HP (0 a 100) na regiao da barra: ate onde vai o
        vermelho, da esquerda para a direita. A regiao deve cobrir so a barra
        (o botao "Marcar regiao" do Ajustar ja ajusta isso sozinho)."""
        mascara = self._mascara_vermelha(self.capturar(regiao) if foto is None else foto)
        trecho = self._extensao(mascara)
        if trecho is None:
            return 0.0
        return round(min(100.0, 100.0 * (trecho[1] + 1) / mascara.shape[1]), 1)

    def aparar_barra(self, regiao):
        """Ajusta a regiao ao retangulo vermelho da barra (com o HP cheio).
        Retorna a regiao ajustada, ou None se nao houver barra vermelha clara."""
        mascara = self._mascara_vermelha(self.capturar(regiao))
        # primeiro as linhas da barra (vermelho em boa parte da largura),
        # depois as colunas, olhando so dentro dessas linhas
        linhas = (mascara.mean(axis=1) >= 0.3).nonzero()[0]
        if len(linhas) < 2:
            return None
        trecho = self._extensao(mascara[linhas[0]:linhas[-1] + 1])
        if trecho is None or (trecho[1] - trecho[0] + 1) < 0.5 * mascara.shape[1]:
            return None                    # pouco vermelho: HP nao estava cheio
        return {"left": regiao["left"] + trecho[0], "top": regiao["top"] + int(linhas[0]),
                "width": trecho[1] - trecho[0] + 1,
                "height": int(linhas[-1] - linhas[0] + 1)}

    def encontrada(self, imagem, regiao, confianca=None):
        nota = self.semelhancas([imagem], regiao)[imagem]
        return nota >= (confianca or config.CONFIANCA)

    # ---------------- HP/MP do grupo e do proprio personagem ----------------
    def barra_cor(self, regiao, cor):
        """Percentual (0..100) de uma barra de HP ('hp', vermelha) ou MP ('mp',
        azul) ja ajustada ("Ajustar a barra"). O amarelo do CP e ignorado."""
        import barras
        return barras.percentual(self.capturar(regiao), cor)

    def aparar_barra_cor(self, regiao, cor):
        """Ajusta a regiao ao retangulo da barra CHEIA de HP/MP. None se nao achar."""
        import barras
        a = barras.aparar(self.capturar(regiao), cor)
        if a is None:
            return None
        x, y, w, h = a
        return {"left": regiao["left"] + x, "top": regiao["top"] + y, "width": w, "height": h}

    # nicks do grupo: os nomes quase nao mudam de lugar. Guarda a posicao de cada
    # um e, a cada leitura, confere so um pedacinho em volta dela (~0,1 ms por
    # nick). Se um nick que estava la nao bater (alguem saiu/entrou, a ordem
    # mudou), procura TODOS de novo na hora. Os que nao estao no grupo sao
    # procurados de novo a cada NICKS_AUSENTES_S.
    NICKS_AUSENTES_S = 2.0

    def achar_nicks(self, regiao_grupo, nicks, minimo=0.70, foto=None, cache=True):
        """Procura cada nick (nome da imagem) na janela do grupo com UMA captura.
        Devolve (foto, {imagem: (x, y, w, h, nota) relativo a foto, ou None})."""
        import barras
        cv2, _, _ = self._carregar_libs()
        if foto is None:
            foto = self.capturar(regiao_grupo)
        if not cache:
            return foto, desempatar_nicks(
                {n: barras.achar_nick(cv2, foto, self._modelo(n), minimo) for n in nicks})
        chave = (tuple(sorted((regiao_grupo or {}).items())), tuple(nicks), round(minimo, 3))
        guardado = getattr(self, "_nicks", {}).get(chave)
        agora = time.monotonic()
        t_foto = barras.mascara_texto(foto)
        if guardado is not None:
            posicoes, ausentes_ate = guardado
            saida, ok = {}, True
            for n in nicks:
                p = posicoes.get(n)
                if p is None:
                    saida[n] = None
                    continue
                q = barras.achar_nick_perto(cv2, t_foto, self._modelo(n), p, minimo)
                if q is None:
                    ok = False                   # sumiu/mudou de lugar: procura todos
                    break
                saida[n] = q
            if ok and (agora < ausentes_ate or all(posicoes.get(n) for n in nicks)):
                self._nicks[chave] = (saida, ausentes_ate)
                return foto, saida
        saida = {n: barras.achar_nick(cv2, foto, self._modelo(n), minimo, t_foto=t_foto)
                 for n in nicks}
        saida = desempatar_nicks(saida)
        if not hasattr(self, "_nicks") or len(self._nicks) > 20:
            self._nicks = {}
        self._nicks[chave] = (saida, agora + self.NICKS_AUSENTES_S)
        return foto, saida

    def ler_grupo(self, regiao_grupo, nicks, desenho, minimo=0.70):
        """{imagem do nick: {"hp", "mp", "x", "y"} (x, y = centro do nick na
        tela, para clicar) ou None se o nick nao estiver na janela}."""
        import barras
        foto, achados = self.achar_nicks(regiao_grupo, nicks, minimo)
        saida = {}
        for n, pos in achados.items():
            if pos is None:
                saida[n] = None
                continue
            hp, mp = barras.ler_membro(foto, pos, desenho)
            saida[n] = {"hp": hp, "mp": mp, "nota": pos[4],
                        "x": regiao_grupo["left"] + pos[0] + pos[2] // 2,
                        "y": regiao_grupo["top"] + pos[1] + pos[3] // 2}
        return saida

    def calibrar_grupo(self, regiao_grupo, nick, minimo=0.70):
        """Mede o desenho das barras a partir do nick de um membro. Devolve
        o desenho {"hp": {...}, "mp": {...}} ou um texto com o problema."""
        import barras
        foto, achados = self.achar_nicks(regiao_grupo, [nick], minimo)
        pos = achados[nick]
        if pos is None:
            return "não achei o nick '%s' na região do grupo" % nick
        return barras.calibrar_grupo(foto, pos)

    # ---------------- mensagens do chat (Spoil) ----------------
    @staticmethod
    def _letras(foto):
        """So as letras claras (qualquer cor) da mensagem: o fundo do chat e
        transparente e muda com o cenario; as letras nao."""
        return ((foto.max(axis=2) >= 130) * 255).astype("uint8")

    def ocorrencias(self, imagem, regiao, minimo):
        """TODAS as vezes que a imagem (ex.: mensagem de sucesso) aparece na
        regiao: lista de (x, y, nota), de cima para baixo. Compara so as letras."""
        cv2, _, np = self._carregar_libs()
        modelo = self._letras(self._modelo(imagem))
        if regiao is not None:
            regiao = ampliar_regiao(regiao, modelo.shape[1], modelo.shape[0])
        foto = self._letras(self.capturar(regiao))
        h, w = modelo.shape
        if h > foto.shape[0] or w > foto.shape[1] or not modelo.any():
            return []
        res = np.nan_to_num(cv2.matchTemplate(foto, modelo, cv2.TM_CCOEFF_NORMED))
        achados = []
        while True:
            _, nota, _, (x, y) = cv2.minMaxLoc(res)
            if nota < minimo:
                break
            achados.append((int(x), int(y), round(float(nota), 3)))
            # apaga a vizinhanca para achar a proxima linha igual
            res[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1
            if len(achados) >= 30:
                break
        return sorted(achados, key=lambda a: a[1])

    # ---------------- numeros "atual / maximo" ----------------
    def barra_e_numero(self, regiao, cor):
        """(percentual, (atual, maximo) ou None) com UMA captura da barra.
        Com o numero lido, o percentual vem dele (exato); senao, da cor."""
        import barras
        import numeros
        foto = self.capturar(regiao)
        num = numeros.ler(foto)
        if num is not None:
            return round(100.0 * num[0] / num[1], 1), num
        return barras.percentual(foto, cor), None

    def alvo_hp(self, regiao):
        """HP do alvo: (percentual pela cor, (atual, maximo) ou None)."""
        import numeros
        foto = self.capturar(regiao)
        return self.hp_percentual(regiao, foto), numeros.ler(foto)

    # ---------------- aliado no alvo (nick do grupo) ----------------
    def nick_no_alvo(self, nicks, regiao, minimo=0.75):
        """Nome (imagem) do nick do grupo que aparece na janela do alvo, ou None.
        O nome no alvo pode ter outro tamanho de letra que na janela do grupo:
        compara so as letras, em 5 escalas."""
        import barras
        cv2, _, np = self._carregar_libs()
        if not nicks or not regiao:
            return None
        foto = barras.mascara_texto(self.capturar(regiao))
        if not foto.any():
            return None
        melhor, nota_melhor = None, minimo
        for n in nicks:
            try:
                recorte, _, _ = barras.recortar_texto(self._modelo(n))
            except VisaoIndisponivel:
                continue
            base = barras.mascara_texto(recorte)
            if not base.any():
                continue
            for escala in (0.8, 0.9, 1.0, 1.1, 1.2):
                m = cv2.resize(base, None, fx=escala, fy=escala, interpolation=cv2.INTER_NEAREST)
                if m.shape[0] > foto.shape[0] or m.shape[1] > foto.shape[1] or not m.any():
                    continue
                nota = float(np.nan_to_num(cv2.matchTemplate(foto, m, cv2.TM_CCOEFF_NORMED)).max())
                if nota > nota_melhor:
                    melhor, nota_melhor = n, nota
        return melhor
