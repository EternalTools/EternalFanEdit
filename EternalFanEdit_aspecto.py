# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_aspecto.py - deteccao e correcao da PROPORCAO (aspect ratio) de uma midia ou de uma cena.

Pensado para VHS, gravacoes de TV, DVDs e remuxes que entram num fan edit:

  1. AREA UTIL. Quadros representativos (espalhados pela midia ou pela cena) mostram onde esta a imagem de
     verdade: sem as barras pretas (letterbox, pillarbox, windowbox) e sem as bordas sujas de VHS (o apagamento
     escuro e chiado das laterais, a faixa de troca de cabecas no pe do quadro, linhas de dados no topo). Uma
     linha so e "imagem" se tem brilho ou textura na maior parte da largura (legenda no meio de uma barra nao
     conta) em pelo menos 20% dos quadros. Quadros escuros, em fade ou lisos nao entram (enganariam as barras).
  2. PROPORCAO REAL. A area util em pixels de tela (com o formato do pixel, SAR) e comparada com as proporcoes de
     verdade (4:3, 16:9, 1,85:1, 2,39:1...) e com a ESPERADA (a da base, ou 4:3 para uma fonte SD).
  3. DIAGNOSTICO. Barras; imagem deslocada (barras desiguais); bordas faltando (um lado com barra, o outro com a
     imagem cortada); imagem ESTICADA ou ACHATADA (a proporcao so bate com a esperada depois de um erro conhecido
     do formato do pixel: 4:3 esticado para 16:9, 16:9 anamorfico mostrado como 4:3, NTSC/PAL com pixel quadrado);
     imagem RECORTADA (zoom). Sem uma referencia, "esticada" e "recortada" podem dar o mesmo quadro: isso vira
     INCERTO. Com a base (a analise ja compara quadros da fonte com quadros da base), confirmar_com_referencia()
     decide pela imagem.
  4. CORRECAO. transformacao_corrigida() devolve o enquadramento (o mesmo formato do EternalFanEdit_imagem: pixel
     (x, y) da fonte -> (ex*x + tx, ey*y + ty) na tela da base) que leva a area util, com o pixel corrigido, para a
     area da base SEM DISTORCER (a geometria fica 1:1 na tela): 'preencher' (corta a sobra, simetrico) ou
     'encaixar' (cabe inteira, barras simetricas). Uma imagem deslocada volta para o centro.
     Quando a deteccao e incerta (cena escura, em fade, poucos quadros, esticada ou recortada sem referencia), o
     resultado diz isso: o app mantem o enquadramento que ja tinha e oferece o Manual.

Tudo aqui e so medida e geometria (numpy + o FFmpeg para ler quadros): nada e inventado na imagem.
"""
import dataclasses
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np

import EternalFanEdit_core as core
import EternalFanEdit_imagem as imagem
from EternalFanEdit_idioma import VIRGULA, _t

# proporcoes de verdade (cinema e TV)
PROPORCOES = [(4 / 3, "4:3"), (1.375, "1,37:1"), (1.66, "1,66:1"), (16 / 9, "16:9"), (1.85, "1,85:1"),
              (2.0, "2:1"), (2.2, "2,20:1"), (2.35, "2,35:1"), (2.39, "2,39:1"), (2.55, "2,55:1"),
              (2.76, "2,76:1")]
PROPORCOES = [(valor, nome.replace(",", VIRGULA)) for valor, nome in PROPORCOES]
TOLERANCIA = 0.03          # ate 3% de diferenca conta como a mesma proporcao (704 x 720 pixels ativos, sobrevarredura)

# erros conhecidos do formato do pixel: (proporcao mostrada / proporcao real, o que aconteceu, correcao do SAR)
ERROS_PIXEL = [
    (Fraction(4, 3), _t("esticada 33% na largura: o erro de 4:3 mostrado como 16:9"), Fraction(3, 4)),
    (Fraction(3, 4), _t("achatada 25% na largura: o erro de 16:9 anamórfico mostrado como 4:3"), Fraction(4, 3)),
    (Fraction(9, 8), _t("NTSC 720x480 marcado com pixel quadrado (esticada 12,5%)"), Fraction(8, 9)),
    (Fraction(15, 16), _t("PAL 720x576 marcado com pixel quadrado (achatada 6%)"), Fraction(16, 15)),
    (Fraction(27, 32), _t("16:9 anamórfico NTSC marcado com pixel quadrado"), Fraction(32, 27)),
    (Fraction(45, 64), _t("16:9 anamórfico PAL marcado com pixel quadrado"), Fraction(64, 45)),
]
# formatos de pixel de verdade (DVD, ITU-R BT.601, HDV...): uma medida a menos de 0,6% de um deles vira ele
SAR_PADRAO = [Fraction(1), Fraction(8, 9), Fraction(10, 11), Fraction(16, 15), Fraction(12, 11), Fraction(32, 27),
              Fraction(40, 33), Fraction(64, 45), Fraction(16, 11), Fraction(4, 3), Fraction(3, 2), Fraction(3, 4)]


def sar_arredondado(valor):
    """O formato de pixel padrao mais perto (ate 0,6%), ou a propria medida."""
    melhor = min(SAR_PADRAO, key=lambda f: abs(float(valor) / float(f) - 1))
    if abs(float(valor) / float(melhor) - 1) <= 0.006:
        return melhor
    return Fraction(valor).limit_denominator(100)


def _pct(x):
    return ("%.1f" % x).replace(".", VIRGULA).replace(VIRGULA + "0", "")

LADOS = ("esq", "dir", "topo", "pe")
NOMES_LADO = {"esq": _t("esquerda"), "dir": _t("direita"), "topo": _t("em cima"), "pe": _t("embaixo")}


@dataclass
class Aspecto:
    """Resultado da analise (vai para o projeto como JSON)."""
    largura: int                              # quadro gravado
    altura: int
    sar: str                                  # formato do pixel no arquivo ("8/9")
    area: list                                # area util [x, y, w, h] em pixels do quadro gravado
    bordas: dict = field(default_factory=dict)    # lado -> [pixels de barra, pixels de sujeira]
    dar_util: float = 0.0                     # proporcao da area util na tela, com o SAR do arquivo
    nome_util: str = ""
    esperado: float = 0.0                     # proporcao esperada (0 = sem expectativa)
    nome_esperado: str = ""
    diagnostico: list = field(default_factory=list)   # codigos: barras, deslocada, falta_borda, esticada,
    #                                                   achatada, recortada, mais_imagem, ok
    explicacao: str = ""                      # o erro de pixel achado (ERROS_PIXEL), em palavras
    sar_corrigido: str = ""                   # "" = o SAR do arquivo esta certo
    confianca: float = 0.0                    # 0..1
    incerto: bool = False
    motivo: str = ""                          # por que e incerto
    quadros: int = 0                          # quadros usados
    descartados: dict = field(default_factory=dict)   # escuro/fade/liso -> quantos
    t0: float = None                          # trecho analisado (None = a midia inteira)
    t1: float = None
    confirmado: bool = False                  # conferido pela imagem da base (confirmar_com_referencia)
    zoom_cobrir: float = 1.0                  # zoom que cobre a area da base (bordas que faltam); 1 = nada

    def para_json(self):
        return dataclasses.asdict(self)

    @staticmethod
    def de_json(d):
        if not d:
            return None
        campos = {f.name for f in dataclasses.fields(Aspecto)}
        return Aspecto(**{k: v for k, v in d.items() if k in campos})

    def sar_arquivo(self):
        return Fraction(self.sar or "1")

    def sar_final(self):
        """O formato do pixel a usar: o corrigido, se houver; senao o do arquivo."""
        return Fraction(self.sar_corrigido) if self.sar_corrigido else self.sar_arquivo()

    def dar_corrigido(self):
        x, y, w, h = self.area
        return float(w * self.sar_final() / h) if h else 0.0

    def descrever(self):
        """Texto curto para a interface."""
        partes = []
        x, y, w, h = self.area
        if self.sar_corrigido:
            partes.append(_t("proporção real %s (%s)") % (nome_proporcao(self.dar_corrigido()),
                                                     self.explicacao or _t("pixel corrigido")))
        else:
            partes.append(_t("proporção real %s") % (self.nome_util or nome_proporcao(self.dar_util)))
        b = {k: (self.bordas.get(k) or [0, 0]) for k in LADOS}
        barras = [(k, v[0]) for k, v in b.items() if v[0]]
        if barras:
            partes.append(_t("barras: ") + ", ".join("%s %d px" % (NOMES_LADO[k], v) for k, v in barras))
        sujeira = [(k, v[1]) for k, v in b.items() if v[1]]
        if sujeira:
            partes.append(_t("bordas sujas ignoradas: ") + ", ".join("%s %d px" % (NOMES_LADO[k], v) for k, v in sujeira))
        if "deslocada" in self.diagnostico:
            partes.append(_t("imagem fora do centro (vai para o centro)"))
        if "falta_borda" in self.diagnostico:
            partes.append(_t("falta imagem numa borda"))
        if "recortada" in self.diagnostico:
            partes.append(_t("imagem recortada (zoom)"))
        if "mais_imagem" in self.diagnostico:
            partes.append(_t("mais larga que o esperado (%s): mostra mais imagem dos lados") % (
                self.nome_esperado or nome_proporcao(self.esperado)))
        if self.zoom_cobrir > 1.0005:
            partes.append(_t("zoom de %s%% para cobrir a borda que falta") % _pct((self.zoom_cobrir - 1) * 100))
        if self.esperado and not self.sar_corrigido and "ok" in self.diagnostico:
            partes.append(_t("como esperado (%s)") % self.nome_esperado)
        txt = "; ".join(partes)
        if self.incerto:
            txt += _t(". INCERTO: %s") % (self.motivo or _t("confira"))
        else:
            txt += _t(" · confiança %s") % (_t("alta") if self.confianca >= 0.8 else _t("média"))
        return txt[:1].upper() + txt[1:]


def nome_proporcao(r):
    """'4:3', '16:9', '2,39:1'... (a proporcao de verdade mais perto, ate 3%) ou '1,62:1'."""
    if not r:
        return "?"
    melhor = min(PROPORCOES, key=lambda p: abs(r / p[0] - 1))
    if abs(r / melhor[0] - 1) <= TOLERANCIA:
        return melhor[1]
    return ("%.2f:1" % r).replace(".", VIRGULA)


def proporcao_esperada(largura, altura, sar):
    """
    O que se espera de uma fonte sem outra referencia: SD (ate 576 linhas) e 4:3, a nao ser que o arquivo diga
    16:9 anamorfico; HD nao tem uma proporcao esperada (pode ser qualquer uma do cinema).
    """
    if altura <= 576:
        dar = largura * float(sar or 1) / altura
        return (16 / 9, "16:9") if abs(dar / (16 / 9) - 1) <= 0.04 else (4 / 3, "4:3")
    return (0.0, "")


# ----------------------------------------------------------------- leitura dos quadros
def tempos_representativos(duracao, t0=None, t1=None, n=24):
    """n momentos espalhados (sem as pontas: abertura e creditos costumam ser escuros ou letreiros)."""
    if t0 is None or t1 is None:
        a, b = 0.0, max(0.5, float(duracao or 0))
        fracs = np.linspace(0.05, 0.95, n)
    else:
        a, b = float(t0), max(float(t0) + 0.1, float(t1))
        fracs = np.linspace(0.06, 0.94, n)
    return [a + (b - a) * float(f) for f in fracs]


def ler_amostras(ferr, filme, tempos, largura_max=960, cancelar=None):
    """
    Para cada momento, dois quadros em cinza com uns 0,3 s entre eles (o segundo mostra se ha um fade). HD/UHD e
    reduzido para no maximo `largura_max` de largura (as medidas voltam para a escala cheia). Devolve
    ([(q0, q1)], escala_x, escala_y).
    """
    v = filme.video
    la = min(v.largura, largura_max)
    ha = max(2, int(round(v.altura * la / float(v.largura))))
    amostras = []
    for t in tempos:
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        try:
            qs, ts = imagem.ler_quadros_cinza(ferr, filme.caminho, v.pos, t, 0.35, la, ha, cancelar=cancelar)
        except core.Cancelado:
            raise
        except Exception:
            continue
        if len(qs):
            amostras.append((qs[0], qs[-1] if len(qs) > 1 else None))
    return amostras, v.largura / float(la), v.altura / float(ha)


# ----------------------------------------------------------------- medida da area util
def _classe(q0, q1, preto):
    """'' (serve), 'escuro', 'liso' ou 'fade'."""
    if float(np.percentile(q0, 98)) < preto + 28:
        return "escuro"
    if float(q0.std()) < 6:
        return "liso"
    if q1 is not None:
        m0, m1 = float(q0.mean()), float(q1.mean())
        if abs(m1 - m0) > 0.08 * max(m0, m1, 24.0):
            return "fade"
    return ""


def _segmentos(linhas, n=8):
    """Corta cada linha (H x W) em n pedacos: (H x n x W/n)."""
    w = (linhas.shape[1] // n) * n
    return linhas[:, :w].reshape(linhas.shape[0], n, w // n)


def _linhas_com_imagem(q, preto, textura):
    """
    Para um quadro: quais linhas (e quais colunas) tem imagem. Uma linha tem imagem se pelo menos 5 dos 8 pedacos
    dela tem brilho acima do preto ou textura acima do chiado: uma legenda no meio de uma barra (so o centro) nao
    conta, e o chiado de uma barra de VHS tambem nao.
    """
    res = []
    for img in (q, q.T):
        seg = _segmentos(img)
        claro = np.percentile(seg, 25, axis=2) > preto + 12
        tex = seg.std(axis=2) > textura
        res.append((claro | tex).sum(axis=1) >= 5)
    return res[0], res[1]


def _semelhanca_vizinhas(img):
    """
    Semelhanca (correlacao) de cada linha com a seguinte e com a outra depois (entrelacado), e o desvio de cada
    linha. Uma linha de troca de cabecas (VHS), de dados (closed caption) ou de chiado nao se parece com a vizinha.
    """
    a = img - img.mean(axis=1, keepdims=True)
    n = np.sqrt((a * a).sum(axis=1)) + 1e-6
    c1 = (a[:-1] * a[1:]).sum(axis=1) / (n[:-1] * n[1:])
    c = np.full(len(img), 1.0)
    c[:-1] = c1
    c2 = (a[:-2] * a[2:]).sum(axis=1) / (n[:-2] * n[2:])
    c[:-2] = np.maximum(c[:-2], c2)
    return c, img.std(axis=1)


def _primeira_corrida(marcas, n=3):
    """Indice da primeira corrida de n marcas True seguidas (ou len)."""
    k = 0
    for i, m in enumerate(marcas):
        k = k + 1 if m else 0
        if k >= n:
            return i - n + 1
    return len(marcas)


def _sujeira(img, de_fora, limite, tex):
    """
    Quantas linhas, a partir da borda (de_fora=True: do comeco do vetor), sao sujeira: com desvio (nao e preto
    liso) mas sem semelhanca com a linha de dentro.
    """
    c, d = _semelhanca_vizinhas(img)
    if not de_fora:
        c = c[::-1]
        d = d[::-1]
        # a semelhanca "com a de dentro" de uma linha do fim e a da linha anterior
        c = np.concatenate([c[1:], c[-1:]])
    meio = c[len(c) // 8: len(c) - len(c) // 8]
    base = float(np.median(meio)) if len(meio) else 1.0
    k = 0
    while k < limite and d[k] > tex and c[k] < 0.5 and c[k] < base - 0.3:
        k += 1
    return k


def _troca_de_cabecas(img, limite):
    """
    Faixa de troca de cabecas no pe de um quadro de VHS: as ultimas linhas sao a imagem deslocada para o lado (as
    vezes inteira, sem chiado nenhum). Procura, de baixo para cima, a linha mais alta que esta deslocada (3 pixels
    ou mais) em relacao a de cima dela. Devolve quantas linhas do pe sao a faixa (0 = nenhuma).
    """
    H, W = img.shape
    if H < 8 or W < 32:
        return 0
    alcance = min(64, W // 4)
    banda = 0
    for y in range(H - 1, max(0, H - 1 - limite), -1):
        a = img[y] - img[y].mean()
        b = img[y - 1] - img[y - 1].mean()
        na, nb = float(np.sqrt((a * a).sum())), float(np.sqrt((b * b).sum()))
        if na < 1e-3 or nb < 1e-3:
            continue
        n = 1 << int(np.ceil(np.log2(2 * W)))
        c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n) / (na * nb)
        lags = np.concatenate([np.arange(0, alcance + 1), np.arange(-alcance, 0)])
        vals = np.concatenate([c[:alcance + 1], c[-alcance:]])
        i = int(np.argmax(vals))
        if abs(int(lags[i])) >= 3 and vals[i] > max(0.5, float(c[0]) + 0.15):
            banda = H - y                 # esta linha e as de baixo dela
    return banda


def medir(amostras, largura, altura, sar, escala=(1.0, 1.0), sujeira_fixa=None):
    """
    Mede a area util a partir das amostras [(q0, q1)] (cinza, ja na escala de analise). Devolve um Aspecto sem
    diagnostico (diagnosticar() completa). sujeira_fixa: as bordas sujas ja medidas na midia inteira (lado ->
    [barra, sujeira], em pixels cheios): numa CENA so as barras sao medidas (a sujeira e da captura, nao da cena, e
    poucos quadros de uma cena so poderiam confundir uma linha diagonal com a troca de cabecas).
    """
    sx, sy = escala
    asp = Aspecto(largura=int(largura), altura=int(altura), sar=str(Fraction(sar or 1).limit_denominator(10000)),
                  area=[0, 0, int(largura), int(altura)])
    if not amostras:
        asp.incerto, asp.motivo = True, _t("não deu para ler quadros")
        return asp
    todos = np.stack([a for a, b in amostras])
    preto = min(48.0, float(np.median([np.percentile(a, 1) for a, b in amostras])))
    usados, descartes = [], {}
    for q0, q1 in amostras:
        cl = _classe(q0, q1, preto)
        if cl:
            descartes[cl] = descartes.get(cl, 0) + 1
        else:
            usados.append(q0)
    asp.descartados = descartes
    asp.quadros = len(usados)
    if len(usados) < 3:
        principal = max(descartes, key=descartes.get) if descartes else ""
        asp.incerto = True
        asp.motivo = {"escuro": _t("cena escura demais"), "fade": _t("cena em fade"), "liso": _t("imagem lisa demais")}.get(
            principal, _t("poucos quadros com imagem")) + _t(" (%d de %d quadros serviram)") % (len(usados), len(amostras))
        usados = list(todos)                  # mede assim mesmo, so para mostrar
    H, W = usados[0].shape
    # o chiado das barras: desvio das linhas da beira que sao escuras
    beiradas = []
    for q in usados:
        for linha in (q[0], q[1], q[-1], q[-2], q[:, 0], q[:, 1], q[:, -1], q[:, -2]):
            if float(np.percentile(linha, 75)) < preto + 12:
                beiradas.append(float(linha.std()))
    textura = max(4.0, 3.0 * float(np.median(beiradas))) if beiradas else 4.0
    linhas = np.zeros(H)
    colunas = np.zeros(W)
    por_quadro = []
    for q in usados:
        li, co = _linhas_com_imagem(q, preto, textura)
        linhas += li
        colunas += co
        por_quadro.append((li, co))
    n = float(len(usados))
    tem_l = linhas / n >= 0.2
    tem_c = colunas / n >= 0.2
    topo = _primeira_corrida(tem_l)
    pe = _primeira_corrida(tem_l[::-1])
    esq = _primeira_corrida(tem_c)
    dir_ = _primeira_corrida(tem_c[::-1])
    if topo + pe >= H - 4 or esq + dir_ >= W - 4:        # nada com imagem: fica o quadro todo
        topo = pe = esq = dir_ = 0
        asp.incerto = True
        asp.motivo = asp.motivo or _t("não achei a imagem")
    # bordas sujas (VHS), dentro das barras: no maximo 6% de cada lado
    lim_l, lim_c = max(2, int(0.06 * H)), max(2, int(0.06 * W))
    suj = {"topo": [], "pe": [], "esq": [], "dir": []}
    for q in usados:
        miolo = q[topo:H - pe, esq:W - dir_]
        if miolo.shape[0] < 16 or miolo.shape[1] < 16:
            continue
        suj["topo"].append(_sujeira(miolo, True, lim_l, textura))
        suj["pe"].append(max(_sujeira(miolo, False, lim_l, textura), _troca_de_cabecas(miolo, lim_l)))
        suj["esq"].append(_sujeira(miolo.T, True, lim_c, textura))
        suj["dir"].append(_sujeira(miolo.T, False, lim_c, textura))
    s = {k: (int(np.median(v)) if v else 0) for k, v in suj.items()}
    # de volta a escala cheia
    barras = {"esq": esq * sx, "dir": dir_ * sx, "topo": topo * sy, "pe": pe * sy}
    sujeira = {"esq": s["esq"] * sx, "dir": s["dir"] * sx, "topo": s["topo"] * sy, "pe": s["pe"] * sy}
    if sujeira_fixa:
        # a sujeira da captura (medida na midia inteira) vale do lado em que a cena tem a mesma barra que a midia;
        # do lado em que a barra e outra, a cena veio de outro lugar (outra gravacao): sem sujeira herdada
        for k in LADOS:
            v = sujeira_fixa.get(k) or [0, 0]
            dim = largura if k in ("esq", "dir") else altura
            sujeira[k] = float(v[1]) if abs(barras[k] - float(v[0])) <= max(4.0, 0.02 * dim) else 0.0
    x0 = int(round(barras["esq"] + sujeira["esq"]))
    x1 = int(round(largura - barras["dir"] - sujeira["dir"]))
    y0 = int(round(barras["topo"] + sujeira["topo"]))
    y1 = int(round(altura - barras["pe"] - sujeira["pe"]))
    asp.area = [x0, y0, max(2, x1 - x0), max(2, y1 - y0)]
    asp.bordas = {k: [int(round(barras[k])), int(round(sujeira[k]))] for k in LADOS}
    # confianca: quantos quadros, e quantos concordam com as barras achadas (uma barra e igual em todo quadro)
    concordam = 0
    for li, co in por_quadro:
        t, p_ = _primeira_corrida(li), _primeira_corrida(li[::-1])
        e, d = _primeira_corrida(co), _primeira_corrida(co[::-1])
        if (abs(t - topo) <= max(2, H // 50) and abs(p_ - pe) <= max(2, H // 50) and abs(e - esq) <= max(2, W // 50)
                and abs(d - dir_) <= max(2, W // 50)):
            concordam += 1
    acordo = concordam / n if n else 0.0
    asp.confianca = round(min(1.0, len(usados) / 8.0) * (0.4 + 0.6 * acordo), 3)
    if not asp.incerto and asp.confianca < 0.45:
        asp.incerto = True
        asp.motivo = _t("as bordas mudam de um quadro para outro (cena escura nas beiradas?)")
    return asp


# ----------------------------------------------------------------- diagnostico
def diagnosticar(asp, esperado=None, nome_esperado=""):
    """Completa o Aspecto: proporcao real, deslocamento, bordas faltando, esticada/achatada/recortada."""
    W, H = asp.largura, asp.altura
    x, y, w, h = asp.area
    sar = asp.sar_arquivo()
    asp.dar_util = round(float(w * sar / h), 5) if h else 0.0
    asp.nome_util = nome_proporcao(asp.dar_util)
    if esperado is None:
        esperado, nome_esperado = proporcao_esperada(W, H, sar)
    asp.esperado = round(float(esperado or 0.0), 5)
    asp.nome_esperado = nome_esperado or (nome_proporcao(esperado) if esperado else "")
    diag = []
    b = {k: (asp.bordas.get(k) or [0, 0]) for k in LADOS}
    barra = {k: v[0] for k, v in b.items()}
    total = {k: v[0] + v[1] for k, v in b.items()}
    if max(barra["esq"], barra["dir"]) > 0.01 * W or max(barra["topo"], barra["pe"]) > 0.01 * H:
        diag.append("barras")
    # deslocada: as duas barras de um eixo sao desiguais; falta borda: um lado tem barra, o outro nao tem nada (a
    # imagem foi cortada ali). So as barras contam: a sujeira de VHS e de um lado so por natureza (a troca de
    # cabecas fica no pe)
    for a, c, dim in (("esq", "dir", W), ("topo", "pe", H)):
        grande, pequeno = max(barra[a], barra[c]), min(barra[a], barra[c])
        if grande - pequeno > max(4, 0.012 * dim):
            if min(total[a], total[c]) <= 0.004 * dim and grande > 0.02 * dim:
                if "falta_borda" not in diag:
                    diag.append("falta_borda")
            elif "deslocada" not in diag:
                diag.append("deslocada")
    asp.sar_corrigido, asp.explicacao = "", ""
    if asp.esperado:
        q = asp.dar_util / asp.esperado
        if abs(q - 1) <= TOLERANCIA:
            diag.append("ok")
            asp.nome_util = asp.nome_esperado     # 1,36 num VHS 4:3 sem as linhas sujas ainda e 4:3
        else:
            erro = next(((f, t, m) for f, t, m in ERROS_PIXEL if abs(q / float(f) - 1) <= TOLERANCIA), None)
            enche_largura = total["esq"] + total["dir"] <= 0.02 * W
            enche_altura = total["topo"] + total["pe"] <= 0.02 * H
            if erro is not None:
                f, texto, mult = erro
                asp.sar_corrigido = str((sar * mult).limit_denominator(10000))
                asp.explicacao = texto
                diag.append("esticada" if f > 1 else "achatada")
                if f in (Fraction(4, 3), Fraction(3, 4)) and enche_largura and enche_altura:
                    # 4:3 que encheu um quadro 16:9 pode ter sido esticada OU cortada em cima e embaixo (zoom); 16:9
                    # num quadro 4:3 cheio pode ser anamorfico OU pan & scan (cortado dos lados). Sem a base para
                    # comparar, nao da para saber. (Os outros erros de pixel sao so marcacao errada: sem duvida.)
                    asp.incerto = True
                    asp.motivo = (_t("a imagem enche o quadro: pode ter sido %s ou cortada; a comparação com a base "
                                  "decide, ou confira à mão") % (_t("esticada") if f > 1 else _t("achatada")))
            elif q > 1 and enche_largura:
                diag.append("recortada" if enche_altura else "mais_imagem")
            elif q < 1 and enche_altura:
                diag.append("recortada")
    asp.diagnostico = diag
    return asp


def analisar(ferr, filme, t0=None, t1=None, esperado=None, nome_esperado="", n=None, cancelar=None,
             sujeira=None):
    """
    Analisa a midia inteira (t0 = t1 = None) ou o trecho [t0, t1] (uma cena, em segundos do arquivo). `esperado`:
    a proporcao esperada (a da base, por exemplo); sem ela, 4:3 para SD. `sujeira`: as bordas da analise da midia
    inteira (Aspecto.bordas), para uma cena herdar a sujeira da captura.
    """
    v = filme.video
    if v is None:
        raise core.ErroFanEdit(_t("Sem vídeo: %s") % filme.caminho)
    cena = t0 is not None and t1 is not None
    n = n or (12 if cena else 20)
    chave = (filme.caminho, getattr(filme, "tamanho", 0), getattr(filme, "mtime", 0), t0, t1,
             round(float(esperado or 0), 4), n, repr(sorted((sujeira or {}).items())))
    if chave in _CACHE:
        return Aspecto.de_json(_CACHE[chave])
    tempos = tempos_representativos(filme.duracao, t0, t1, n)
    amostras, sx, sy = ler_amostras(ferr, filme, tempos, cancelar=cancelar)
    asp = medir(amostras, v.largura, v.altura, Fraction(v.sar or 1), (sx, sy), sujeira_fixa=sujeira)
    diagnosticar(asp, esperado, nome_esperado)
    if cena:
        asp.t0, asp.t1 = float(t0), float(t1)
    _CACHE[chave] = asp.para_json()
    return asp


_CACHE = {}


# ----------------------------------------------------------------- moldura do video final (1.3.3)
# Pedido do usuario: um clipe com bordas pretas em volta da imagem (em cima, embaixo e dos lados) deveria poder sair
# SEM as bordas, enchendo um quadro 4:3, "so se nao prejudicar a imagem" - e o programa deve dizer quando ela ficaria
# artificialmente esticada. Aqui so a medida e as contas; o corte e feito em render.reenquadrar_saida().
#
# A medida e outra que a de medir() (que serve para comparar proporcoes e e conservadora): aqui o que importa e onde
# CORTAR, ao pixel. Num clipe escuro a beirada da imagem e preta em muitos quadros (fundo de palco): a borda vale
# onde a imagem chega em pelo menos 15% dos quadros com imagem. E num remux montado com varias fontes (cada trecho
# enquadrado sobre a base), um trecho pode ter a imagem comecando mais para dentro: o quadro tem uma faixa PRETA PURA
# entre a borda de fora e a imagem, e a imagem logo ao lado e clara. Esses quadros puxam o corte para dentro (senao
# sobraria uma faixa preta nesses trechos), ate 6% de cada lado.
AJUSTE_MAXIMO = 0.03        # 4:3 ajustando: ate 3% de mudanca de proporcao (a mesma tolerancia de "mesma proporcao")
CORTE_MAXIMO = 0.10         # 4:3 cortando: ate 10% da largura (ou altura), metade de cada lado: as TVs de tubo
#                             escondiam uns 5% de cada lado (sobrevarredura)
PUXAR_MAXIMO = 0.06         # trechos com a imagem mais para dentro: no maximo 6% de cada lado
ALVO_43 = Fraction(4, 3)


def _bordas_do_quadro(q, preto, limiar, linhas=None, colunas=None):
    """(esq, dir, topo, pe) da imagem num quadro em cinza, ou None (quadro sem imagem suficiente)."""
    H, W = q.shape
    r0, r1 = linhas or (0, H)
    c0, c1 = colunas or (0, W)
    if r1 - r0 < 8 or c1 - c0 < 8:
        return None
    col = np.percentile(q[r0:r1], 75, axis=0)
    lin = np.percentile(q[:, c0:c1], 75, axis=1)
    cx = np.where(col > preto + limiar)[0]
    ly = np.where(lin > preto + limiar)[0]
    if len(cx) < 0.2 * W or len(ly) < 0.2 * H:
        return None
    return int(cx.min()), int(cx.max()), int(ly.min()), int(ly.max())


def _faixa_preta_pura(q, preto, lado, borda_fora, borda_quadro, ini, fim):
    """
    Entre a borda de fora (a de toda a midia) e a borda deste quadro ha uma faixa preta PURA (barra digital, nao uma
    parte escura da imagem) terminando numa linha RETA (a imagem comeca ali em quase todo o comprimento do lado)?
    Entao, neste trecho, a imagem comeca mais para dentro. Uma cena escura nao faz isso: o preto dela nao e puro, ou
    o que vem depois nao forma uma reta do comeco ao fim do lado.
    """
    a, b = sorted((borda_fora, borda_quadro))
    if b - a < 2:
        return False
    if lado == "esq":
        faixa, reta = q[ini:fim, a:b], q[ini:fim, b:b + 2]
    elif lado == "dir":
        faixa, reta = q[ini:fim, a + 1:b + 1], q[ini:fim, max(0, a - 1):a + 1]
    elif lado == "topo":
        faixa, reta = q[a:b, ini:fim], q[b:b + 2, ini:fim].T
    else:
        faixa, reta = q[a + 1:b + 1, ini:fim], q[max(0, a - 1):a + 1, ini:fim].T
    if faixa.size == 0 or reta.size == 0:
        return False
    if float(np.percentile(faixa, 95)) > preto + 3 or float(np.median(faixa)) > preto + 1:
        return False
    return float((reta.max(axis=1) > preto + 10).mean()) >= 0.7


_CACHE_MOLDURA = {}


def medir_moldura(ferr, filme, n=60, cancelar=None, amostras=None):
    """
    Onde esta a imagem do video (para cortar as bordas pretas): dict com largura, altura, sar, area [x, y, w, h]
    (pares, para o 4:2:0, sempre DENTRO da imagem), bordas (px de cada lado), puxada (lados em que algum trecho tem a
    imagem mais para dentro, e quanto), quadros, incerto, motivo. `amostras`: [(q0, q1)] ja lidas (testes).
    """
    chave = (filme.caminho, getattr(filme, "tamanho", 0), getattr(filme, "mtime", 0), n)
    if amostras is None and chave in _CACHE_MOLDURA:
        return dict(_CACHE_MOLDURA[chave])
    res = _medir_moldura(ferr, filme, n, cancelar, amostras)
    if amostras is None:
        _CACHE_MOLDURA[chave] = dict(res)
    return res


def _medir_moldura(ferr, filme, n, cancelar, amostras):
    v = filme.video
    W0, H0 = int(v.largura), int(v.altura)
    res = {"largura": W0, "altura": H0, "sar": str(Fraction(v.sar or 1).limit_denominator(10000)),
           "area": [0, 0, W0, H0], "bordas": {k: 0 for k in LADOS}, "puxada": {}, "quadros": 0, "incerto": False,
           "motivo": "", "arquivo": filme.caminho, "tamanho": int(getattr(filme, "tamanho", 0) or 0)}
    if amostras is None:
        amostras, sx, sy = ler_amostras(ferr, filme, tempos_representativos(filme.duracao, n=n), cancelar=cancelar)
    else:
        sx = sy = 1.0
    qs = [a for a, b in amostras] + [b for a, b in amostras if b is not None]
    if len(qs) < 4:
        res["incerto"], res["motivo"] = True, _t("não deu para ler quadros")
        return res
    H, W = qs[0].shape
    # o preto do video: o das barras, ou (sem barras) o das cenas mais escuras. Nao a mediana: num video sem barras,
    # o mais escuro de um quadro comum e cinza, e uma parte escura da imagem pareceria "preto puro"
    preto = min(48.0, float(np.percentile([np.percentile(q, 1) for q in qs], 5)))
    lim = 12.0

    def fora(vals, menor):
        return int(np.percentile(np.array(vals), 15 if menor else 85))
    # 1) linhas (a maior parte da largura com imagem), 2) colunas dentro delas, 3) linhas dentro das colunas
    bs = [b for b in (_bordas_do_quadro(q, preto, lim) for q in qs) if b]
    if len(bs) < 4:
        res["incerto"], res["motivo"] = True, _t("quadros escuros demais para achar a imagem")
        return res
    topo, pe = fora([b[2] for b in bs], True), fora([b[3] for b in bs], False)
    bs = [_bordas_do_quadro(q, preto, lim, linhas=(topo, pe + 1)) for q in qs]
    ok = [b for b in bs if b]
    esq, dir_ = fora([b[0] for b in ok], True), fora([b[1] for b in ok], False)
    bs = [_bordas_do_quadro(q, preto, lim, colunas=(esq, dir_ + 1)) for q in qs]
    pares = [(q, b) for q, b in zip(qs, bs) if b]
    if len(pares) < 4:
        res["incerto"], res["motivo"] = True, _t("quadros escuros demais para achar a imagem")
        return res
    topo, pe = fora([b[2] for q, b in pares], True), fora([b[3] for q, b in pares], False)
    borda = {"esq": esq, "dir": dir_, "topo": topo, "pe": pe}
    # beirada macia (a linha de transicao meio preta): ate 2 px para dentro, comparando com as vizinhas de dentro
    claros = np.stack([q for q, b in pares])
    mc = claros[:, topo:pe + 1, :].mean(axis=(0, 1))
    ml = claros[:, :, esq:dir_ + 1].mean(axis=(0, 2))
    beira = {"esq": 0, "dir": W - 1, "topo": 0, "pe": H - 1}
    for lado, m, passo in (("esq", mc, 1), ("dir", mc, -1), ("topo", ml, 1), ("pe", ml, -1)):
        if abs(borda[lado] - beira[lado]) <= 1:
            continue                     # sem barra desse lado: a imagem vai ate a beira do quadro, nada a tirar
        for _ in range(2):
            i = borda[lado]
            viz = m[i + 3 * passo:i + 9 * passo:passo] if passo > 0 else m[max(0, i - 8):i - 2]
            if len(viz) and m[i] - preto < 0.5 * (float(np.mean(viz)) - preto):
                borda[lado] = i + passo
    # 3) trechos com a imagem mais para dentro (faixa preta pura dentro da area de fora, terminando numa reta): o
    # mesmo lugar (+-1 px) em pelo menos 3 quadros, para uma cena escura qualquer nao puxar o corte
    puxar = {}
    for lado in LADOS:
        dim = W if lado in ("esq", "dir") else H
        achados = []
        for q, b in pares:
            proprio = {"esq": b[0], "dir": b[1], "topo": b[2], "pe": b[3]}[lado]
            dentro = proprio - borda[lado] if lado in ("esq", "topo") else borda[lado] - proprio
            if dentro < 2 or dentro > PUXAR_MAXIMO * dim:
                continue
            ini, fim = ((borda["topo"], borda["pe"] + 1) if lado in ("esq", "dir") else
                        (borda["esq"], borda["dir"] + 1))
            if _faixa_preta_pura(q, preto, lado, borda[lado], proprio, ini, fim):
                achados.append(dentro)
        grupos = [d for d in set(achados) if sum(abs(x - d) <= 1 for x in achados) >= 3]
        if grupos:
            puxar[lado] = int(max(grupos)) + 1
    for lado, d in puxar.items():
        borda[lado] += d if lado in ("esq", "topo") else -d
    # de volta a escala cheia; pares e sempre para dentro (o 4:2:0 corta de 2 em 2)
    x0 = int(np.ceil(borda["esq"] * sx))
    x1 = int(np.floor((borda["dir"] + 1) * sx))
    y0 = int(np.ceil(borda["topo"] * sy))
    y1 = int(np.floor((borda["pe"] + 1) * sy))
    if sx > 1.01:
        x0, x1 = x0 + 1, x1 - 1
    if sy > 1.01:
        y0, y1 = y0 + 1, y1 - 1
    x0 += x0 % 2
    y0 += y0 % 2
    x1 -= x1 % 2
    y1 -= y1 % 2
    w, h = max(2, x1 - x0), max(2, y1 - y0)
    res["area"] = [x0, y0, w, h]
    res["bordas"] = {"esq": x0, "dir": W0 - x0 - w, "topo": y0, "pe": H0 - y0 - h}
    res["puxada"] = {k: int(round(d * (sx if k in ("esq", "dir") else sy))) for k, d in puxar.items()}
    res["quadros"] = len(pares)
    if len(pares) < 8:
        res["incerto"], res["motivo"] = True, _t("poucos quadros com imagem (%d)") % len(pares)
    return res


def opcoes_moldura(m, alvo=ALVO_43):
    """
    As escolhas para o video final a partir da medida (medir_moldura): {modo: dict}, com modo em "base" (como esta),
    "bordas" (sem as bordas pretas, na proporcao da imagem), "cortar" (4:3 cortando a sobra, sem esticar) e
    "ajustar" (4:3 mudando a proporcao; so ate AJUSTE_MAXIMO). Cada uma: area [x, y, w, h], sar (str), proporcao,
    pode (bool), texto (para a interface), e "perda" (cortar) ou "distorcao" (ajustar).
    """
    W, H = m["largura"], m["altura"]
    sar = Fraction(m.get("sar") or "1")
    x, y, w, h = m["area"]
    r = float(w * sar / h)
    alvo_f = float(alvo)
    tem_bordas = (w, h) != (W, H)
    res = {"base": {"area": [0, 0, W, H], "sar": str(sar), "proporcao": float(W * sar / H), "pode": True,
                    "texto": _t("Como a base (sem mexer na imagem)")}}
    res["bordas"] = {"area": [x, y, w, h], "sar": str(sar), "proporcao": r, "pode": tem_bordas and not m["incerto"],
                     "texto": (_t("Sem as bordas pretas (%dx%d, %s)") % (w, h, nome_proporcao(r))) if tem_bordas else
                     _t("Sem as bordas pretas (não há bordas)")}
    # 4:3 cortando a sobra (centralizado, sem esticar)
    if r >= alvo_f:
        w2 = min(w, int(round(h * alvo_f / float(sar) / 2.0)) * 2)
        x2 = x + (w - w2) // 2 // 2 * 2
        area_c, perda, eixo = [x2, y, w2, h], 1.0 - w2 / float(w), (_t("dos lados"), _t("de cada lado"))
        corte_px = (w - w2) / 2.0
    else:
        h2 = min(h, int(round(w * float(sar) / alvo_f / 2.0)) * 2)
        y2 = y + (h - h2) // 2 // 2 * 2
        area_c, perda, eixo = [x, y2, w, h2], 1.0 - h2 / float(h), (_t("de cima e de baixo"), _t("em cima e embaixo"))
        corte_px = (h - h2) / 2.0
    inteira = [0, 0, W, H]
    pode_c = perda <= CORTE_MAXIMO and not m["incerto"] and area_c != inteira
    if perda < 0.002:
        txt_c = (_t("4:3 cortando a sobra (a imagem já é 4:3: só tira as bordas)") if tem_bordas else
                 _t("4:3 cortando: a imagem já é 4:3 e ocupa o quadro todo"))
    elif pode_c:
        txt_c = _t("4:3 cortando a sobra %s: %s px %s (%s%%), sem esticar") % (eixo[0], _pct(corte_px), eixo[1],
                                                                           _pct(perda * 100))
    else:
        txt_c = _t("4:3 cortando: NÃO (cortaria %s%% da imagem, %s)") % (_pct(perda * 100), eixo[1])
    res["cortar"] = {"area": area_c, "sar": str(sar), "proporcao": alvo_f, "perda": perda, "pode": pode_c,
                     "texto": txt_c}
    # 4:3 ajustando a proporcao (o pixel muda de formato: nenhum pixel e refeito, o player estica na tela)
    sar_a = (alvo * h / w).limit_denominator(10000)
    dist = alvo_f / r - 1.0
    pode_a = abs(dist) <= AJUSTE_MAXIMO and not m["incerto"] and (tem_bordas or abs(dist) >= 0.002)
    sentido = _t("mais estreita") if dist < 0 else _t("mais larga")
    if abs(dist) < 0.002:
        txt_a = _t("4:3 ajustando a proporção (a imagem já é 4:3%s)") % ("" if tem_bordas else _t(" e ocupa o quadro todo"))
    elif pode_a:
        txt_a = _t("4:3 ajustando a proporção: a imagem fica %s%% %s (imperceptível)") % (_pct(abs(dist) * 100), sentido)
    else:
        txt_a = _t("4:3 ajustando: NÃO (ficaria %s%% %s: esticada artificialmente)") % (_pct(abs(dist) * 100), sentido)
    res["ajustar"] = {"area": [x, y, w, h], "sar": str(sar_a), "proporcao": alvo_f, "distorcao": dist,
                      "pode": pode_a, "texto": txt_a}
    return res


def moldura_recomendada(ops):
    """A escolha que o programa sugere: 4:3 cortando a sobra (nao estica: numa captura de TV, a sobra dos lados e a
    margem que fica fora do 4:3, os 720 pixels de largura contra os 704 do quadro 4:3); senao 4:3 ajustando; senao so
    sem as bordas; senao nada (None)."""
    if ops["cortar"]["pode"] and ops["cortar"].get("perda", 0) >= 0.002:
        return "cortar"
    if ops["ajustar"]["pode"] and abs(ops["ajustar"].get("distorcao", 0)) >= 0.002:
        return "ajustar"
    if ops["bordas"]["pode"]:
        return "bordas"
    return None


def descrever_moldura(m):
    """Uma ou duas linhas sobre a medida, para a janela de gerar e o registro."""
    if m.get("incerto"):
        return _t("Não deu para medir a imagem com segurança (%s): o vídeo fica como está.") % (m.get("motivo") or "?")
    x, y, w, h = m["area"]
    b = m["bordas"]
    r = float(w * Fraction(m.get("sar") or "1") / h)
    lados = [(k, b.get(k, 0)) for k in LADOS if b.get(k, 0) > 0]
    if not lados:
        return _t("Sem bordas pretas: a imagem ocupa o quadro todo (%dx%d, %s).") % (w, h, nome_proporcao(r))
    txt = _t("Bordas pretas: %s. Imagem útil: %dx%d (%s).") % (
        ", ".join("%s %d px" % (NOMES_LADO[k], v) for k, v in lados), w, h, nome_proporcao(r))
    if m.get("puxada"):
        txt += (_t(" Em alguns trechos a imagem começa mais para dentro (%s): o corte vai até ali, para não sobrar "
                "faixa preta neles.") % ", ".join("%s %d px" % (NOMES_LADO[k], v) for k, v in m["puxada"].items()))
    return txt


# ----------------------------------------------------------------- com a base como referencia
def confirmar_com_referencia(asp, enq, base_v, base_ativa, fonte_v):
    """
    A analise da sincronia ja compara quadros da fonte com os da base e acha a escala e a posicao exatas
    (metodo 'quadros'). Isso decide o que so o conteudo nao decide: a proporcao do pixel da fonte (esticada ou
    achatada, e quanto), se ela mostra menos imagem (recortada) ou mais (open matte), e onde falta imagem.
    """
    if not enq or enq.get("metodo") != "quadros":
        return asp
    sar_b, sar_f = float(base_v.sar or 1), float(fonte_v.sar or 1)
    # escala na tela: horizontal / vertical. 1 = o pixel da fonte esta certo
    r = (enq["ex"] * sar_b) / (enq["ey"] * sar_f)
    diag = [d for d in asp.diagnostico if d not in ("esticada", "achatada", "recortada", "mais_imagem", "ok")]
    asp.sar_corrigido, asp.explicacao = "", ""
    if abs(r - 1) > TOLERANCIA:
        sar_novo = sar_arredondado(sar_f * r)
        for f, texto, mult in ERROS_PIXEL:            # um erro conhecido, se for ele (valor exato)
            if abs(r / float(mult) - 1) <= 0.006:
                sar_novo, asp.explicacao = asp.sar_arquivo() * mult, texto
                break
        asp.sar_corrigido = str(sar_novo.limit_denominator(10000))
        if not asp.explicacao:
            asp.explicacao = (_t("medida pela imagem da base: %s %s%% na largura") % (
                _t("achatada") if r > 1 else _t("esticada"), _pct(abs(1.0 / r - 1) * 100)))
        diag.append("achatada" if r > 1 else "esticada")
    # o que a fonte cobre da area da base
    x, y, w, h = asp.area
    L, R = enq["tx"] + enq["ex"] * x, enq["tx"] + enq["ex"] * (x + w)
    T, B = enq["ty"] + enq["ey"] * y, enq["ty"] + enq["ey"] * (y + h)
    bx, by, bw, bh = base_ativa
    falta = {"esq": L - bx, "dir": (bx + bw) - R, "topo": T - by, "pe": (by + bh) - B}
    sobra = max(-falta["esq"], -falta["dir"]) / bw > 0.03 or max(-falta["topo"], -falta["pe"]) / bh > 0.03
    if any(v > 0.01 * (bw if k in ("esq", "dir") else bh) for k, v in falta.items()):
        diag.append("recortada" if sum(1 for v in falta.values() if v > 1) >= 2 else "falta_borda")
    elif sobra:
        diag.append("mais_imagem")
    if not any(d in diag for d in ("esticada", "achatada", "recortada", "falta_borda")):
        diag.append("ok")
    # zoom minimo (do centro da base) que cobre a area da base, se faltar pouco (ate 4%)
    cx, cy = bx + bw / 2.0, by + bh / 2.0
    k = 1.0
    for borda, centro, lado in ((L, cx, bx), (R, cx, bx + bw), (T, cy, by), (B, cy, by + bh)):
        if abs(borda - centro) > 1e-6 and abs(lado - centro) > abs(borda - centro):
            k = max(k, abs(lado - centro) / abs(borda - centro))
    asp.zoom_cobrir = round(k, 5) if k <= 1.04 else 1.0
    asp.diagnostico = diag
    asp.confirmado = True
    asp.incerto = False
    asp.motivo = ""
    asp.confianca = max(asp.confianca, min(1.0, 0.5 + float(enq.get("nota", 0.0))))
    return asp


# ----------------------------------------------------------------- correcao (enquadramento)
def transformacao_corrigida(asp, base_v, base_ativa, fonte_v, modo="preencher"):
    """
    Enquadramento da area util da fonte, com o pixel corrigido, na area ativa da base, sem distorcer: 'preencher'
    (cobre a area da base, cortando a sobra igualmente dos dois lados) ou 'encaixar' (cabe inteira, com barras
    iguais dos dois lados). A imagem fica no centro (uma imagem deslocada volta para o meio).
    """
    # com o pixel corrigido no lugar do pixel do arquivo, a transformacao() ja da a escala certa por pixel GRAVADO
    # (que e o que o filtro do FFmpeg usa) e centraliza a area util na area da base
    fv = dataclasses.replace(fonte_v, sar=asp.sar_final())
    t = imagem.transformacao(base_v, list(base_ativa), fv, list(asp.area),
                             "encaixar" if modo == "encaixar" else "preencher")
    t.update(modo="auto", metodo="aspecto", base_ativa=list(base_ativa), fonte_ativa=list(asp.area))
    return t


def aplicar_zoom(t, zoom, base_ativa):
    """O mesmo enquadramento com um zoom do centro da area da base (cobre uma borda que falta)."""
    if not zoom or abs(zoom - 1.0) < 1e-6:
        return t
    bx, by, bw, bh = base_ativa
    cx, cy = bx + bw / 2.0, by + bh / 2.0
    t = dict(t)
    t["tx"] = cx + (t["tx"] - cx) * zoom
    t["ty"] = cy + (t["ty"] - cy) * zoom
    t["ex"] *= zoom
    t["ey"] *= zoom
    return t


def candidatos_iniciais(asp_fonte, base_v, base_ativa, fonte_v):
    """
    Pontos de partida para o ajuste pelos quadros (EternalFanEdit_imagem.enquadramento_automatico): o ajuste so
    procura +-8% em volta do ponto de partida, entao uma fonte esticada 33% (4:3 -> 16:9) ou cortada nos lados
    (pan & scan) precisa comecar perto. Preencher e encaixar, com o pixel do arquivo e com os pixels dos erros
    conhecidos.
    """
    sar_f = Fraction(fonte_v.sar or 1)
    sars = [sar_f]
    if asp_fonte is not None and asp_fonte.sar_corrigido:
        sars.append(asp_fonte.sar_final())
    for f, texto, mult in ERROS_PIXEL[:2]:            # 4:3 <-> 16:9, os mais comuns
        sars.append(sar_f * mult)
    vistos, res = set(), []
    area = list(asp_fonte.area) if asp_fonte is not None else [0, 0, fonte_v.largura, fonte_v.altura]
    for sar in sars:
        chave = round(float(sar), 4)
        if chave in vistos:
            continue
        vistos.add(chave)
        a = Aspecto(largura=fonte_v.largura, altura=fonte_v.altura, sar=str(sar_f), area=area,
                    sar_corrigido="" if sar == sar_f else str(sar.limit_denominator(10000)))
        for modo in ("preencher", "encaixar"):
            t = transformacao_corrigida(a, base_v, base_ativa, fonte_v, modo)
            res.append(t)
    return res


# ----------------------------------------------------------------- cenas
def do_segmento(projeto, s):
    """O Aspecto da cena (a analise dela, se houver: no segmento, ou na cena achada pela analise da fonte)."""
    if getattr(s, "aspecto", None):
        return Aspecto.de_json(s.aspecto)
    fo = projeto.fonte(s.fonte) if s.tipo == "fonte" else None
    if fo is None or not fo.analise or not s.cena:
        return None
    c = next((c for c in fo.analise.get("cenas", []) if c.get("id") == s.cena), None)
    return Aspecto.de_json(c.get("aspecto")) if c else None


def analisar_cena(ferr, fonte, t0, t1, analise, cancelar=None):
    """
    A proporcao de uma cena [t0, t1] (segundos da fonte), usando a analise da fonte (`analise` = Fonte.analise):
    a proporcao esperada e a da base, e a sujeira da captura vem da fonte inteira. Se a cena tem o mesmo
    enquadramento do resto da fonte e a base ja conferiu a fonte, a cena herda a conferencia (pixel corrigido,
    diagnostico) sem ficar incerta.
    """
    an = analise or {}
    asp_f = Aspecto.de_json(an.get("aspecto"))
    asp_b = Aspecto.de_json(an.get("aspecto_base"))
    ac = analisar(ferr, fonte, t0=t0, t1=t1, esperado=asp_b.dar_util if asp_b is not None else None,
                  nome_esperado=asp_b.nome_util if asp_b is not None else "",
                  sujeira=asp_f.bordas if asp_f is not None else None, cancelar=cancelar)
    if asp_f is not None and asp_f.confirmado and not difere_da_fonte(ac, asp_f, so_area=True) and ac.quadros >= 3:
        ac.sar_corrigido, ac.explicacao = asp_f.sar_corrigido, asp_f.explicacao
        ac.diagnostico = list(asp_f.diagnostico)
        ac.incerto, ac.motivo, ac.confirmado = False, "", True
    return ac


def com_pixel_de(asp_cena, asp_fonte):
    """
    A proporcao da cena com o formato de pixel da fonte inteira (o pixel e do ARQUIVO: uma cena so muda a area util,
    as barras). Com a imagem igualada a da base, o pixel da fonte e o medido pela imagem da base; sem igualar, o da
    propria fonte. Devolve uma copia (ou a cena como veio, se faltar uma das duas).
    """
    if asp_cena is None or asp_fonte is None:
        return asp_cena
    c = Aspecto.de_json(asp_cena.para_json())
    c.sar_corrigido, c.explicacao = asp_fonte.sar_corrigido, asp_fonte.explicacao
    return c


def difere_da_fonte(asp_cena, asp_fonte, tol=0.02, so_area=False):
    """
    A cena tem outro enquadramento que o resto da fonte: outra area util (outras barras) ou, se so_area=False,
    outro formato de pixel?
    """
    if asp_cena is None or asp_fonte is None:
        return False
    W, H = asp_cena.largura, asp_cena.altura
    a, b = asp_cena.area, asp_fonte.area
    if (abs(a[0] - b[0]) > tol * W or abs((a[0] + a[2]) - (b[0] + b[2])) > tol * W or
            abs(a[1] - b[1]) > tol * H or abs((a[1] + a[3]) - (b[1] + b[3])) > tol * H):
        return True
    return not so_area and abs(float(asp_cena.sar_final()) / float(asp_fonte.sar_final()) - 1) > 0.01
