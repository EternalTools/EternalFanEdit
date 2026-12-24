# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_cores.py - 1.8: deixar a BASE parecida com a FONTE (cores e nitidez), no formato da fonte.

O problema (o caso do Telepath): a fonte e a copia boa (nitida, saturada) e a base e a referencia (mais lavada,
menos contrastada, puxada para o quente, mais borrada). No video final no formato da fonte, os pedacos que a fonte
nao tem vem da base, e a diferenca de aparencia salta aos olhos, mesmo com a troca suave.

O que este modulo faz (sem IA, sem nada inventado: so filtros comuns do FFmpeg, medidos nos quadros iguais)
------------------------------------------------------------------------------------------------------------
  1. PARES: quadros do mesmo momento na base (ja levada ao formato da fonte, com o mesmo enquadramento do video
     final) e na fonte, nos trechos em que as duas casam (quem le os quadros e o EternalFanEdit_render).
  2. CORES, em RGB:
       - uma CURVA por canal (R, G, B), pela distribuicao dos valores (os quantis da base levados aos da fonte, nos
         mesmos quadros): acerta brilho, contraste, o "lavado" e o tom (quente/frio). Sempre crescente: nenhuma cor
         troca de lugar com outra, nenhum detalhe some ou aparece;
       - depois uma MATRIZ 3x3 (mistura de canais) pelos minimos quadrados, pixel a pixel, presa perto da identidade:
         acerta a saturacao. Os pixels que nao batem (movimento, borda mal alinhada) ficam de fora da conta.
     No FFmpeg: curves (17 pontos por canal) + colorchannelmixer.
  3. NITIDEZ: a quantidade de detalhe em 5 faixas, do mais fino ao medio (o quanto a imagem muda entre borrados
     de larguras diferentes), na base e na fonte. Se a fonte tem mais detalhe, a base ganha uma MASCARA DE NITIDEZ
     (realca as bordas que JA existem: imagem + forca x (imagem - imagem borrada)), com a largura e a forca que deixam
     cada faixa da base o mais perto de 95% da da fonte, com limite (1,5) para nao realcar ruido de compressao.
     No FFmpeg: convolution (borrado gaussiano) + blend grainextract/grainmerge, em 16 bits, so no brilho (o unsharp
     do FFmpeg arredonda o realce numa imagem macia: veja filtro_nitidez).
So vale para os pedacos da base que ja sao recodificados no formato da fonte: a base copiada sem perda (no formato
da propria base) nunca e mexida.
"""
import itertools

import numpy as np
from EternalFanEdit_idioma import VIRGULA, _t

VERSAO_AJUSTE = 1
PONTOS_CURVA = 17            # pontos de cada curva no filtro curves
NITIDEZ_MAX = 1.5            # forca maxima da mascara de nitidez
NITIDEZ_MIN = 0.15           # abaixo disto, nada de realce
ALVO_DETALHE = 0.95          # a nitidez mira 95% do detalhe da fonte (melhor faltar realce do que sobrar)
MELHORA_MIN = 0.03           # a cor so e ajustada se a diferenca media cair pelo menos 3%
PESO_IDENTIDADE = 0.05      # quanto a matriz de cores e puxada para a identidade (sem exagero com poucos dados)


# ============================================================ cores
def _curva_por_quantis(xb, xf):
    """
    LUT (256 valores, 0..255, crescente) que leva a distribuicao do canal xb (base) para a de xf (fonte). Fora da
    faixa medida (os extremos mais raros) a curva continua com inclinacao 1 a partir da ultima medida.
    """
    qs = np.linspace(0.5, 99.5, 199)
    pb, pf = np.percentile(xb, qs), np.percentile(xf, qs)
    # quantis repetidos (muitos pixels iguais, ex.: preto) -> um ponto so, com a media do outro lado
    ub, inv = np.unique(np.round(pb, 3), return_inverse=True)
    uf = np.array([pf[inv == k].mean() for k in range(len(ub))])
    x = np.arange(256, dtype=float)
    if len(ub) < 2:
        return x
    lut = np.interp(x, ub, uf)
    lut = np.where(x < ub[0], uf[0] + (x - ub[0]), lut)
    lut = np.where(x > ub[-1], uf[-1] + (x - ub[-1]), lut)
    # suaviza (+-6 niveis) e garante crescente
    k = np.ones(13) / 13.0
    pad = np.concatenate([np.full(6, lut[0]), lut, np.full(6, lut[-1])])
    lut = np.convolve(pad, k, mode="valid")
    lut = np.maximum.accumulate(np.clip(lut, 0, 255))
    return lut


def aplicar_curvas(img, luts):
    """img (..., 3) em 0..255 (float) -> as curvas de cada canal (interpolacao linear)."""
    out = np.empty_like(img, dtype=float)
    x = np.arange(256, dtype=float)
    for c in range(3):
        out[..., c] = np.interp(img[..., c], x, luts[c])
    return out


def aplicar_matriz(img, m):
    return np.clip(img @ np.asarray(m, float).reshape(3, 3).T, 0, 255)


def _ajustar_matriz(xb, xf, peso):
    """Matriz 3x3 (linhas = saida R, G, B) de minimos quadrados xb -> xf, puxada para a identidade (peso)."""
    a = xb / 255.0
    b = xf / 255.0
    ata = a.T @ a
    lam = peso * np.trace(ata) / 3.0
    m = np.linalg.solve(ata + lam * np.eye(3), a.T @ b + lam * np.eye(3)).T
    d = np.clip(np.diag(m), 0.6, 1.6)
    m = np.clip(m, -0.4, 0.4)
    np.fill_diagonal(m, d)
    return m


def medir_cores(pares):
    """
    pares: [(base, fonte)] imagens RGB uint8 (pequenas: o alinhamento fino nao importa) do mesmo momento e tamanho.
    Devolve {"curvas": [[17], [17], [17]] (0..1), "matriz": [9], "antes": dif. media, "depois": dif. media} ou None.
    """
    if not pares:
        return None
    xb = np.concatenate([b.reshape(-1, 3) for b, _ in pares]).astype(float)
    xf = np.concatenate([f.reshape(-1, 3) for _, f in pares]).astype(float)
    if len(xb) < 500:
        return None
    luts = [_curva_por_quantis(xb[:, c], xf[:, c]) for c in range(3)]
    yb = aplicar_curvas(xb, luts)
    m = _ajustar_matriz(yb, xf, PESO_IDENTIDADE)
    # sem os pixels que nao batem (movimento, borda): os 25% com mais erro, e de novo
    err = np.abs(aplicar_matriz(yb, m) - xf).sum(axis=1)
    bons = err <= np.percentile(err, 75)
    m = _ajustar_matriz(yb[bons], xf[bons], PESO_IDENTIDADE)
    # as curvas sao amostradas nos 17 pontos do filtro curves (e a conta final usa as curvas amostradas, como o FFmpeg)
    xs = np.linspace(0, 255, PONTOS_CURVA)
    pontos = [list(np.round(np.interp(xs, np.arange(256), luts[c]) / 255.0, 4)) for c in range(3)]
    luts17 = [np.interp(np.arange(256), xs, np.array(pontos[c]) * 255.0) for c in range(3)]
    antes = float(np.mean(np.abs(xb[bons] - xf[bons])))
    depois = float(np.mean(np.abs(aplicar_matriz(aplicar_curvas(xb[bons], luts17), m) - xf[bons])))
    return {"curvas": pontos, "matriz": [round(float(v), 4) for v in m.reshape(-1)], "antes": round(antes, 2),
            "depois": round(depois, 2)}


def aplicar_cores(img, aj):
    """O ajuste de cores (medir_cores) aplicado numa imagem RGB (numpy, para medir e para os testes)."""
    xs = np.linspace(0, 255, PONTOS_CURVA)
    luts = [np.interp(np.arange(256), xs, np.array(aj["curvas"][c]) * 255.0) for c in range(3)]
    return aplicar_matriz(aplicar_curvas(img.astype(float), luts), aj["matriz"])


# ============================================================ nitidez
def _binomial(n):
    k = np.array([1.0])
    for _ in range(n - 1):
        k = np.convolve(k, [1.0, 1.0])
    return k / k.sum()


def nucleo_gauss(sigma):
    """Nucleo gaussiano inteiro (soma ~4096), de +-3 sigma: o MESMO no filtro convolution do FFmpeg e na conta."""
    r = int(np.ceil(3 * sigma))
    x = np.arange(-r, r + 1)
    k = np.exp(-x * x / (2.0 * sigma * sigma))
    return np.maximum(1, np.round(k / k.sum() * 4096)).astype(int)


def _gauss(y, sigma):
    """Borrado separavel com o nucleo_gauss (o que o filtro do FFmpeg faz, a menos do arredondamento)."""
    k = nucleo_gauss(sigma).astype(np.float32)
    k /= k.sum()
    r = len(k) // 2
    p = np.pad(y, r, mode="edge")
    h, w = y.shape
    t = sum(k[i] * p[:, i:i + w] for i in range(len(k)))
    return sum(k[i] * t[i:i + h, :] for i in range(len(k)))


def _borrar(y, n):
    """Borrado separavel com o nucleo binomial de n pontos (para medir as faixas de detalhe), so com numpy."""
    k = _binomial(n).astype(np.float32)
    r = len(k) // 2
    p = np.pad(y, r, mode="edge")
    h, w = y.shape
    t = sum(k[i] * p[:, i:i + w] for i in range(len(k)))
    return sum(k[i] * t[i:i + h, :] for i in range(len(k)))


# faixas de detalhe (do mais fino ao medio): diferenca entre dois borrados binomiais de n1 e n2 pontos, e o peso de
# cada uma na conta. A mais fina pesa pouco: num video de 8 bits ela e quase so arredondamento e ruido de compressao.
FAIXAS = ((1, 3, 0.3), (3, 7, 1.0), (7, 15, 1.0), (15, 31, 1.0), (31, 61, 0.7))
# larguras (sigma, em pixels do video final) da mascara de nitidez experimentadas
SIGMAS = (1.0, 1.5, 2.0, 3.0, 4.0)
_rotulos = itertools.count(1)


def _faixas(y):
    """As faixas de detalhe de y (lista de imagens, sem a borda)."""
    borr = {1: y}
    for n1, n2, _ in FAIXAS:
        for n in (n1, n2):
            if n not in borr:
                borr[n] = _borrar(y, n)
    m = 32
    return [(borr[n1] - borr[n2])[m:-m, m:-m] for n1, n2, _ in FAIXAS]


def _energia(x):
    return float(np.mean(np.abs(x)))


def luma(img):
    img = img.astype(np.float32)
    return 0.2126 * img[..., 0] + 0.7152 * img[..., 1] + 0.0722 * img[..., 2]


def medir_nitidez(pares):
    """
    pares: [(luma da base, luma da fonte)] em tamanho cheio (o meio do quadro). O detalhe e medido em 5 faixas, do
    mais fino ao medio (FAIXAS). Procura a mascara de nitidez (largura sigma em SIGMAS, forca 0..NITIDEZ_MAX) que
    deixa a energia de cada faixa da base o mais perto de 95% da da fonte (erro em escala log, com os pesos das
    faixas). A conta e linear (os filtros comutam): F_k(b + a*(b - G*b)) = F_k(b) + a*(F_k(b) - G*F_k(b)).
    Devolve {"forca", "sigma", "detalhe_base", "detalhe_fonte", "detalhe_depois", "faixas_antes", "faixas_depois"}
    (detalhe = media das faixas, na escala da fonte = 1) ou None.
    """
    if not pares:
        return None
    pesos = np.array([w for _, _, w in FAIXAS])
    dados, ff = [], []
    for b, f in pares:
        fk = _faixas(np.asarray(b, np.float32))
        ff.append([_energia(x) for x in _faixas(np.asarray(f, np.float32))])
        dados.append([(x, {sg: x - _gauss(x, sg) for sg in SIGMAS}) for x in fk])
    # alvo: 95% do detalhe da fonte (melhor faltar um pouco de realce do que sobrar: realce demais aparece)
    ef = np.array(ff).sum(axis=0) * ALVO_DETALHE

    def energias(sg, a):
        e = np.zeros(len(FAIXAS))
        for por_faixa in dados:
            for k, (x, h) in enumerate(por_faixa):
                e[k] += _energia(x + a * h[sg]) if a else _energia(x)
        return e

    def erro(e):
        return float(np.sum(pesos * np.log(e / ef) ** 2))
    e0 = energias(SIGMAS[0], 0.0)
    melhor = (erro(e0), 0.0, SIGMAS[0], e0)
    for sg in SIGMAS:
        for a in np.arange(0.1, NITIDEZ_MAX + 1e-9, 0.1):
            e = energias(sg, float(a))
            if erro(e) < melhor[0] - 1e-9:
                melhor = (erro(e), float(a), sg, e)
    _, a, sg, e = melhor
    ef = ef / ALVO_DETALHE                                    # o relatorio e contra a fonte de verdade
    media = lambda x: float(np.exp(np.sum(pesos * np.log(x / ef)) / pesos.sum()))
    res = {"forca": 0.0, "sigma": float(sg), "detalhe_base": round(media(e0), 3), "detalhe_fonte": 1.0,
           "detalhe_depois": round(media(e0), 3), "faixas_antes": [round(float(x), 2) for x in e0 / ef]}
    if a >= NITIDEZ_MIN:
        res.update(forca=round(a, 2), detalhe_depois=round(media(e), 3),
                   faixas_depois=[round(float(x), 2) for x in e / ef])
    return res


# ============================================================ o filtro
def filtro_ajuste(aj, matriz, dez_bits=False, modo="cores_nitidez"):
    """
    Cadeia do FFmpeg (texto) que aplica o ajuste num quadro YUV 4:4:4 da tela do video final (a saida do filtro de
    enquadramento), de volta em YUV 4:4:4 (8 ou 10 bits). `matriz`: a matriz de cor do video final (bt709, bt601...).
    Tudo em 16 bits ate o fim: numa imagem macia o detalhe fino e de menos de 1 nivel, e cada ida e volta YUV <-> RGB
    em 8 bits soma um ruido de arredondamento que a mascara de nitidez realcaria.
    """
    if not aj or modo == "nao":
        return ""
    fim = "yuv444p10le" if dez_bits else "yuv444p"
    partes = []
    cores = aj.get("cores")
    if cores:
        pts = lambda c: " ".join("%s/%s" % (_n(i / float(PONTOS_CURVA - 1)), _n(v))
                                 for i, v in enumerate(cores["curvas"][c]))
        m = cores["matriz"]
        partes += ["format=yuv444p16le",
                   "scale=flags=accurate_rnd+full_chroma_int:in_color_matrix=%s:in_range=tv" % matriz,
                   "format=gbrp16le",
                   "curves=r='%s':g='%s':b='%s'" % (pts(0), pts(1), pts(2)),
                   "colorchannelmixer=rr=%s:rg=%s:rb=%s:gr=%s:gg=%s:gb=%s:br=%s:bg=%s:bb=%s" % tuple(_n(v) for v in m),
                   "scale=flags=accurate_rnd+full_chroma_int:out_color_matrix=%s:out_range=tv" % matriz,
                   "format=yuv444p16le"]
    nit = aj.get("nitidez") or {}
    if modo == "cores_nitidez" and float(nit.get("forca") or 0) > 0:
        partes.append(filtro_nitidez(float(nit["forca"]), float(nit.get("sigma") or 1.5), dez_bits))
    elif partes:
        partes.append("format=%s" % fim)
    return ",".join(partes)


def filtro_nitidez(forca, sigma, dez_bits=False):
    """
    Mascara de nitidez (so no brilho): saida = A + forca * (A - G*A), G = borrado gaussiano (nucleo_gauss, pelo filtro
    convolution em linha, com o quadro girado para a passada vertical). Feita em 16 bits: o unsharp do FFmpeg trabalha com inteiros e, numa imagem
    macia (diferencas de menos de 1 nivel), arredonda o realce para quase nada, seja qual for a forca. A diferenca
    A - G*A vai por blend grainextract e volta somada por grainmerge com opacidade = forca (duas vezes acima de 1).
    O texto tem rotulos proprios ([n<k>...]): entra no meio de uma cadeia de filtros.
    """
    k = next(_rotulos)
    nuc = nucleo_gauss(sigma)
    m = " ".join(str(int(x)) for x in nuc)
    # a passada vertical e a horizontal de novo, com o quadro girado: o modo "column" do convolution erra em
    # quadros pequenos em 16 bits (FFmpeg 6.1: linhas zeradas em 64x36)
    linha = "convolution=0m='%s':0rdiv=1/%d:0mode=row" % (m, int(nuc.sum()))
    conv = "%s,transpose=1,%s,transpose=2" % (linha, linha)
    r = "n%d" % k
    vezes = 2 if forca > 1.0 else 1
    g = ["format=yuv444p16le,split=3[%sa][%sb][%sc]" % (r, r, r),
         "[%sb]%s[%sg]" % (r, conv, r)]
    if vezes == 1:
        g.append("[%sa][%sg]blend=all_mode=grainextract[%sd]" % (r, r, r))
        g.append("[%sc][%sd]blend=all_mode=grainmerge:all_opacity=%s" % (r, r, _n(forca)))
    else:
        g.append("[%sa][%sg]blend=all_mode=grainextract,split=2[%sd][%se]" % (r, r, r, r))
        g.append("[%sc][%sd]blend=all_mode=grainmerge:all_opacity=1[%sf]" % (r, r, r))
        g.append("[%sf][%se]blend=all_mode=grainmerge:all_opacity=%s" % (r, r, _n(forca - 1.0)))
    return ";".join(g) + ",format=%s" % ("yuv444p10le" if dez_bits else "yuv444p")


def _n(v):
    t = ("%.4f" % float(v)).rstrip("0").rstrip(".")
    return "0" if t in ("-0", "") else t


def descrever(aj, modo="cores_nitidez"):
    """Uma linha para o registro: o que foi ajustado e quanto aproximou."""
    if not aj or modo == "nao":
        return _t("sem ajuste")
    partes = []
    c = aj.get("cores")
    if c:
        partes.append(_t("cores (diferença média de %s para %s níveis em 255)") % (
            ("%.1f" % c["antes"]).replace(".", VIRGULA), ("%.1f" % c["depois"]).replace(".", VIRGULA)))
    else:
        partes.append(_t("cores já parecidas (sem ajuste)"))
    n = aj.get("nitidez") or {}
    if modo == "cores_nitidez":
        if float(n.get("forca") or 0) > 0:
            partes.append(_t("nitidez (realce %s, largura %s px: detalhe da base de %d%% para %d%% do da fonte)") % (
                ("%.1f" % n["forca"]).replace(".", VIRGULA), ("%.1f" % float(n.get("sigma") or 1.5)).replace(".", VIRGULA),
                round(100 * float(n["detalhe_base"])), round(100 * float(n["detalhe_depois"]))))
        elif n:
            partes.append(_t("nitidez já parecida (sem realce)"))
    return "; ".join(partes)
