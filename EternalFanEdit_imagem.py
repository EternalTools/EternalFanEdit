# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_imagem.py - a IMAGEM das cenas inseridas: enquadramento (aspect ratio), entrelacamento, cores.

O problema que este modulo resolve (o caso do Killer Klowns): uma cena tirada de outra fonte (DVD 4:3, gravacao de
TV, VHS) precisa entrar no BDRemux com o MESMO enquadramento da base: mesma proporcao, mesma posicao, as mesmas
barras pretas. Nada de imagem achatada, esticada ou com barras diferentes no meio do filme.

Como o enquadramento e calculado
--------------------------------
  1. AREA ATIVA: onde esta a imagem de verdade (sem as barras pretas), na base e na fonte (cropdetect do FFmpeg em
     varios pontos do arquivo; vale a maior area vista).
  2. PROPORCAO REAL: a fonte e medida em pixels "de tela" (com o formato do pixel, SAR: um DVD 720x480 16:9 tem
     pixels largos). E isso que evita a imagem achatada ou esticada.
  3. MODO: 'preencher' (padrao: a imagem da fonte cobre a area da base, cortando a sobra, como a base faz);
     'encaixar' (cabe inteira, com barras); 'esticar' (so para fontes com a proporcao marcada errada).
  4. AJUSTE PELOS QUADROS (automatico, quando a fonte foi sincronizada): quadros iguais da base e da fonte
     (mesmo momento do filme; ate 8 dos ~16 momentos espalhados pelos trechos casados, os com menos movimento) sao
     comparados e o EternalFanEdit acha a escala (+-8%), a PROPORCAO (+-12%) e a posicao exatas em que a imagem da
     fonte coincide com a da base (correlacao de fase, so numpy; grade grossa em meia resolucao, depois fina). Assim
     a cena inserida fica com o mesmo zoom, a mesma proporcao e a mesma posicao da base em volta: a imagem nao estica
     numa emenda, mesmo quando um VHS e um remux do mesmo clipe foram capturados com proporcoes diferentes.
O resultado e uma transformacao: pixel (x, y) da fonte -> (ex*x + tx, ey*y + ty) na tela da base, aplicada com
scale + crop + pad do FFmpeg e com as barras da base restauradas (preto puro).

Cores: fonte SD (DVD/TV/VHS) usa a matriz BT.601; a base HD usa BT.709. A conversao e feita no scale do FFmpeg.
Entrelacamento: 'ivtc' (telecine 3:2 de filme em NTSC: fieldmatch + decimate), 'desentrelacar' (bwdif) ou
'progressivo'. A deteccao automatica usa o filtro idet.
"""
import dataclasses
import re
from fractions import Fraction

import numpy as np

import EternalFanEdit_core as core
from EternalFanEdit_idioma import VIRGULA, _t

LIMITE_CROP = 0.1          # cropdetect: o que for mais escuro que isto (fracao do branco) conta como barra


# ----------------------------------------------------------------- medidas
def area_ativa(ferr, filme, tempos=None, cancelar=None):
    """
    Area da imagem sem as barras pretas: (x, y, w, h) em pixels do quadro gravado. Mede em varios pontos
    (cropdetect) e fica com a uniao (uma cena escura nao pode "encolher" a area).
    """
    v = filme.video
    if v is None:
        raise core.ErroFanEdit(_t("Sem vídeo: %s") % filme.caminho)
    dur = max(1.0, float(filme.duracao or 1.0))
    if tempos is None:
        tempos = [dur * f for f in (0.12, 0.2, 0.3, 0.38, 0.47, 0.55, 0.63, 0.72, 0.8, 0.88)]
    caixas = []
    for t in tempos:
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "info", "-ss", core.dec(max(0.0, t)), "-i",
               filme.caminho, "-map", "0:v:%d" % v.pos, "-frames:v", "24", "-an", "-sn", "-dn",
               "-vf", "cropdetect=limit=%g:round=2:reset=0" % LIMITE_CROP, "-f", "null", "-"]
        rc, err = core.executar(cmd, None, cancelar)
        achados = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", err)
        if achados:
            w, h, x, y = (int(n) for n in achados[-1])
            if w >= 16 and h >= 16:
                caixas.append((x, y, w, h))
    W, H = v.largura, v.altura
    if not caixas:
        return (0, 0, W, H)
    x0 = min(c[0] for c in caixas)
    y0 = min(c[1] for c in caixas)
    x1 = max(c[0] + c[2] for c in caixas)
    y1 = max(c[1] + c[3] for c in caixas)
    # quase o quadro todo: e o quadro todo (uma linha escura na borda nao e barra)
    if x0 <= max(4, W // 100):
        x0 = 0
    if W - x1 <= max(4, W // 100):
        x1 = W
    if y0 <= max(4, H // 100):
        y0 = 0
    if H - y1 <= max(4, H // 100):
        y1 = H
    return (x0, y0, x1 - x0, y1 - y0)


def detectar_entrelacamento(ferr, filme, cancelar=None):
    """
    'progressivo', 'ivtc' (filme com telecine 3:2, NTSC 29,97) ou 'desentrelacar' (video entrelacado de verdade).
    Usa o filtro idet em 3 trechos de ~10 s.
    """
    v = filme.video
    if v is None:
        return "progressivo"
    dur = max(1.0, float(filme.duracao or 1.0))
    tff = bff = prog = und = rep = 0
    for f in (0.25, 0.5, 0.75):
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "info", "-ss", core.dec(dur * f), "-i", filme.caminho,
               "-map", "0:v:%d" % v.pos, "-frames:v", "300", "-an", "-sn", "-dn", "-vf", "idet", "-f", "null", "-"]
        rc, err = core.executar(cmd, None, cancelar)
        m = re.findall(r"Multi frame detection:\s*TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*Progressive:\s*(\d+)\s*Undetermined:"
                       r"\s*(\d+)", err)
        if m:
            a, b, c, d = (int(x) for x in m[-1])
            tff, bff, prog, und = tff + a, bff + b, prog + c, und + d
        r = re.findall(r"Repeated Fields:\s*Neither:\s*(\d+)\s*Top:\s*(\d+)\s*Bottom:\s*(\d+)", err)
        if r:
            rep += int(r[-1][1]) + int(r[-1][2])
    total = tff + bff + prog
    if total == 0:
        return "desentrelacar" if v.entrelacado else "progressivo"
    entrel = (tff + bff) / total
    fps = float(v.fps or 0)
    if entrel < 0.25:
        return "progressivo"
    if abs(fps - 29.97) < 0.05:
        return "ivtc"                         # NTSC: quase sempre e filme com telecine; o decimate confirma
    return "desentrelacar"


# ----------------------------------------------------------------- transformacao
def transformacao(base_v, base_ativa, fonte_v, fonte_ativa, modo="preencher"):
    """
    Transformacao fonte -> tela da base: {'ex','ey','tx','ty'}: pixel (x, y) do quadro gravado da fonte vai para
    (ex*x + tx, ey*y + ty) na base. As proporcoes usam o formato do pixel (SAR) dos dois arquivos.
    """
    sar_b = float(base_v.sar or 1)
    sar_f = float(fonte_v.sar or 1)
    bx, by, bw, bh = base_ativa
    fx, fy, fw, fh = fonte_ativa
    # em unidades de tela (pixels quadrados) da base: largura da base = bw*sar_b
    dw, dh = fw * sar_f, float(fh)
    BW, BH = bw * sar_b, float(bh)
    if modo == "esticar":
        kx, ky = BW / dw, BH / dh
    elif modo == "encaixar":
        kx = ky = min(BW / dw, BH / dh)
    else:
        kx = ky = max(BW / dw, BH / dh)
    # escala em pixels da base (a base pode ter pixel nao quadrado: divide por sar_b na horizontal)
    ex = kx * sar_f / sar_b
    ey = ky
    larg, alt = ex * fw, ey * fh                       # area ativa da fonte, ja escalada, em pixels da base
    tx = bx + (bw - larg) / 2.0 - ex * fx
    ty = by + (bh - alt) / 2.0 - ey * fy
    return {"ex": float(ex), "ey": float(ey), "tx": float(tx), "ty": float(ty)}


def _par(n):
    return int(round(n / 2.0)) * 2


def cobre(t, fonte_v, base_ativa, folga=0.6):
    """A area util da fonte, levada pelo enquadramento t, cobre toda a area ativa da base?"""
    fx, fy, fw, fh = t.get("fonte_ativa") or [0, 0, fonte_v.largura, fonte_v.altura]
    bx, by, bw, bh = base_ativa
    L, T = t["tx"] + t["ex"] * fx, t["ty"] + t["ey"] * fy
    R, B = L + t["ex"] * fw, T + t["ey"] * fh
    return L <= bx + folga and T <= by + folga and R >= bx + bw - folga and B >= by + bh - folga


def zoom_para_cobrir(t, fonte_v, base_ativa, limite=1.04):
    """
    O zoom minimo (do centro da area da base) com que a area util da fonte, levada por t, cobre a area ativa da base;
    1.0 se ja cobre ou se precisaria de mais que `limite` (ai fica como esta: zoom grande muda a imagem demais).
    """
    fx, fy, fw, fh = t.get("fonte_ativa") or [0, 0, fonte_v.largura, fonte_v.altura]
    bx, by, bw, bh = base_ativa
    L, T = t["tx"] + t["ex"] * fx, t["ty"] + t["ey"] * fy
    R, B = L + t["ex"] * fw, T + t["ey"] * fh
    cx, cy = bx + bw / 2.0, by + bh / 2.0
    k = 1.0
    for borda, centro, lado in ((L, cx, bx), (R, cx, bx + bw), (T, cy, by), (B, cy, by + bh)):
        if abs(borda - centro) > 1e-6 and abs(lado - centro) > abs(borda - centro) + 0.5:
            k = max(k, abs(lado - centro) / abs(borda - centro))
    return round(k, 5) if k <= limite else 1.0


def matriz_de_saida(v):
    """A matriz de cor (nome do scale do FFmpeg) com que os quadros saem na tela do video `v` (BT.709 no HD)."""
    m = v.cor_matriz or ("bt709" if v.altura > 576 else "bt601")
    m = {"bt470bg": "bt601", "smpte170m": "bt601", "bt709": "bt709", "bt2020nc": "bt709", "bt2020c": "bt709",
         "bt601": "bt601", "fcc": "fcc", "smpte240m": "smpte240m"}.get(m, "bt709")
    return m


def filtro_enquadramento(t, fonte_v, base_v, base_ativa, matriz_entrada="", flags="lanczos", transparente=False):
    """
    Cadeia de filtros do FFmpeg que leva o quadro da fonte para a tela da base (mesmo tamanho, barras da base).
    O posicionamento e feito em 4:4:4 (qualquer pixel, nao so os pares); quem chama converte para o formato da base.
    transparente=True: so a area util da fonte (t['fonte_ativa']) fica opaca, o resto da tela fica transparente
    (yuva444p) e as barras da base nao sao refeitas: e para pôr a fonte POR CIMA da base (filtro overlay) num
    pedaco "por cima" em que a imagem da fonte, igualada a da base, nao cobre a tela toda. Quem chama compoe e
    refaz as barras (filtro_barras_base).
    Devolve o texto (sem rotulos).
    """
    W, H = base_v.largura, base_v.altura
    sw, sh = max(2, int(round(t["ex"] * fonte_v.largura))), max(2, int(round(t["ey"] * fonte_v.altura)))
    tx, ty = int(round(t["tx"])), int(round(t["ty"]))
    partes = []
    # cores: SD (ate 576 linhas) usa BT.601 se o arquivo nao disser; a base diz a dela
    m_in = matriz_entrada or fonte_v.cor_matriz or ("bt601" if fonte_v.altura <= 576 else "bt709")
    m_out = base_v.cor_matriz or ("bt709" if base_v.altura > 576 else "bt601")
    mapa = {"bt470bg": "bt601", "smpte170m": "bt601", "bt709": "bt709", "bt2020nc": "bt2020", "bt2020c": "bt2020",
            "bt601": "bt601", "fcc": "fcc", "smpte240m": "smpte240m"}
    m_in, m_out = mapa.get(m_in, "bt601"), mapa.get(m_out, "bt709")
    if m_out == "bt2020":
        m_out = "bt709"              # base HDR: a conversao de cor (BT.2020/PQ) e feita depois, no zscale
    fmt444 = "yuv444p10le" if base_v.dez_bits() else "yuv444p"
    partes.append("scale=w=%d:h=%d:flags=%s+accurate_rnd+full_chroma_int:in_color_matrix=%s:out_color_matrix=%s"
                  ":in_range=tv:out_range=tv" % (sw, sh, flags, m_in, m_out))
    if transparente:
        # so a area util da fonte (sem as barras dela), no lugar dela na tela; o resto transparente
        fx, fy, fw, fh = t.get("fonte_ativa") or [0, 0, fonte_v.largura, fonte_v.altura]
        ax = max(0, min(sw - 1, int(round(t["ex"] * fx))))
        ay = max(0, min(sh - 1, int(round(t["ey"] * fy))))
        aw = max(1, min(sw - ax, int(round(t["ex"] * (fx + fw))) - ax))
        ah = max(1, min(sh - ay, int(round(t["ey"] * (fy + fh))) - ay))
        X0, Y0 = tx + ax, ty + ay
        cx, cy = max(0, -X0), max(0, -Y0)
        cw, ch = min(aw - cx, W - max(0, X0)), min(ah - cy, H - max(0, Y0))
        partes.append("format=%s" % ("yuva444p10le" if base_v.dez_bits() else "yuva444p"))
        if cw < 1 or ch < 1:                                  # nada da fonte na tela
            partes.append("crop=2:2:0:0,pad=%d:%d:0:0:color=black@0" % (W, H))
        else:
            partes.append("crop=%d:%d:%d:%d" % (cw, ch, ax + cx, ay + cy))
            partes.append("pad=%d:%d:%d:%d:color=black@0" % (W, H, max(0, X0), max(0, Y0)))
        partes.append("setsar=%s" % _sar_texto(base_v.sar))
        return ",".join(partes)
    partes.append("format=%s" % fmt444)
    # recorta o que sai da tela e poe no lugar (pad com preto)
    cx, cy = max(0, -tx), max(0, -ty)
    cw, ch = min(sw - cx, W - max(0, tx)), min(sh - cy, H - max(0, ty))
    cw, ch = max(1, cw), max(1, ch)
    if cx or cy or cw != sw or ch != sh:
        partes.append("crop=%d:%d:%d:%d" % (cw, ch, cx, cy))
    px, py = max(0, tx), max(0, ty)
    if px or py or cw != W or ch != H:
        partes.append("pad=%d:%d:%d:%d:black" % (W, H, px, py))
    # barras da base: o que esta fora da area ativa fica preto puro
    bx, by, bw, bh = base_ativa
    if (bx, by, bw, bh) != (0, 0, W, H):
        partes.append("crop=%d:%d:%d:%d" % (bw, bh, bx, by))
        partes.append("pad=%d:%d:%d:%d:black" % (W, H, bx, by))
    partes.append("setsar=%s" % _sar_texto(base_v.sar))
    return ",".join(partes)


def filtro_barras_base(base_v, base_ativa):
    """O que esta fora da area ativa da base fica preto puro (as barras da base), e o formato do pixel da base."""
    W, H = base_v.largura, base_v.altura
    bx, by, bw, bh = base_ativa
    partes = []
    if (bx, by, bw, bh) != (0, 0, W, H):
        partes.append("crop=%d:%d:%d:%d" % (bw, bh, bx, by))
        partes.append("pad=%d:%d:%d:%d:black" % (W, H, bx, by))
    partes.append("setsar=%s" % _sar_texto(base_v.sar))
    return ",".join(partes)


def tamanho_tela(base_v, k):
    """
    (largura, altura) de uma tela k vezes maior que a da base, em numeros pares e com o mesmo formato de pixel
    (SAR) -- ou None quando nao vale a pena (k ate 1,05). k vai no maximo a 4.
    """
    if not k or k <= 1.05:
        return None
    k = min(float(k), 4.0)
    return (max(2, int(round(base_v.largura * k / 2.0)) * 2), max(2, int(round(base_v.altura * k / 2.0)) * 2))


def tela_ampliada(t, base_v, base_ativa, k):
    """
    O MESMO enquadramento numa tela k vezes maior que a da base -- so para VER (visor e previa). Uma fonte de 720p
    por cima de uma base de 240p aparece com o detalhe dela, em vez de ser espremida nos 240 pontos da base e
    esticada de novo na tela. O arquivo final nunca passa por aqui.
    Devolve (t, base_v, base_ativa) para o filtro_enquadramento; com k ate 1,05 devolve tudo como veio.
    """
    tam = tamanho_tela(base_v, k)
    if tam is None:
        return t, base_v, base_ativa
    W, H = tam
    kx, ky = W / float(base_v.largura), H / float(base_v.altura)
    t2 = dict(t)
    t2.update(ex=float(t["ex"]) * kx, ey=float(t["ey"]) * ky, tx=float(t["tx"]) * kx, ty=float(t["ty"]) * ky)
    bx, by, bw, bh = base_ativa
    x, y = int(round(bx * kx)), int(round(by * ky))
    ba2 = [x, y, min(W - x, int(round(bw * kx))), min(H - y, int(round(bh * ky)))]
    # a matriz de cor que a base teria (a escolha automatica olha a altura: 240 linhas = BT.601, 720 = BT.709)
    matriz = base_v.cor_matriz or ("bt709" if base_v.altura > 576 else "bt601")
    return t2, dataclasses.replace(base_v, largura=W, altura=H, cor_matriz=matriz), ba2


def filtro_sdr_para_hdr(base_v):
    """
    Cena SDR (BT.709) numa base HDR10 (PQ, BT.2020): o branco de referencia do SDR vira 203 nits (BT.2408), as cores
    passam para BT.2020. Precisa do zscale (libzimg) no FFmpeg.
    """
    fmt = base_v.pix_fmt or "yuv420p10le"
    return ("zscale=transferin=bt709:primariesin=bt709:matrixin=bt709:rangein=tv:t=linear:npl=203,"
            "format=gbrpf32le,zscale=p=bt2020:t=smpte2084:m=bt2020nc:r=tv:npl=203,format=%s" % fmt)


def filtro_tela(video, ferr=None):
    """
    Para MOSTRAR na tela (miniaturas, previas) um quadro HDR (PQ ou HLG, como o de um UHD): tone mapping para SDR
    BT.709, senao a imagem aparece lavada (cinza, sem contraste). Devolve '' se o video nao e HDR ou se este FFmpeg
    nao tem o zscale e o tonemap. So para ver: o arquivo final continua HDR.
    """
    if video is None or not video.hdr():
        return ""
    if ferr is not None and not (core.tem_filtro(ferr, "zscale") and core.tem_filtro(ferr, "tonemap")):
        return ""
    tin = "arib-std-b67" if video.cor_transferencia == "arib-std-b67" else "smpte2084"
    matriz = video.cor_matriz if video.cor_matriz in ("bt2020nc", "bt2020c") else "bt2020nc"
    return ("zscale=tin=%s:pin=bt2020:min=%s:rin=tv:t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p" % (tin, matriz))


def _sar_texto(sar):
    sar = Fraction(sar or 1)
    return "%d/%d" % (sar.numerator, sar.denominator)


def filtro_entrelacamento(modo, fonte_v):
    if modo == "ivtc":
        return "fieldmatch=order=auto:combmatch=full,yadif=deint=interlaced,decimate"
    if modo == "desentrelacar":
        return "bwdif=mode=send_frame:parity=auto:deint=all"
    return ""


# ----------------------------------------------------------------- quadros para analise (cinza, pequenos)
def ler_quadros_cinza(ferr, caminho, idx_video, t0, dur, largura, altura, filtro_antes="", cancelar=None,
                      fps=None):
    """
    Quadros em cinza (float32, altura x largura) de [t0, t0+dur) com o horario de cada um (s, tempo do arquivo).
    filtro_antes: filtros aplicados antes de reduzir (ex.: recorte das barras).
    """
    vf = []
    if filtro_antes:
        vf.append(filtro_antes)
    if fps:
        vf.append("fps=%s" % fps)
    vf.append("scale=%d:%d:flags=area,format=gray" % (largura, altura))
    vf.append("showinfo")
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "info", "-copyts", "-seek_timestamp", "1", "-ss",
           core.dec(max(0.0, t0)),
           "-t", core.dec(dur), "-i", caminho, "-map", "0:v:%d" % idx_video, "-an", "-sn", "-dn",
           "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    partes = []
    rc, err = core.executar(cmd, partes.append, cancelar)
    dados = b"".join(partes)
    n = len(dados) // (largura * altura)
    qs = np.frombuffer(dados[:n * largura * altura], np.uint8).reshape(n, altura, largura).astype(np.float32)
    tempos = [float(x) for x in re.findall(r"pts_time:\s*(-?[\d.]+)", err)]
    if len(tempos) != n:
        tempos = (tempos + [None] * n)[:n]
    return qs, tempos


def quadro_cinza(ferr, caminho, idx_video, t, largura, altura, filtro_antes="", cancelar=None):
    """Um quadro (o primeiro com horario >= t)."""
    qs, ts = ler_quadros_cinza(ferr, caminho, idx_video, t, 0.5, largura, altura, filtro_antes, cancelar)
    return qs[0] if len(qs) else None


# ----------------------------------------------------------------- ajuste do enquadramento pelos quadros
def _passa_alta(img):
    """Tira a iluminacao/cor geral (gradacoes diferentes entre lancamentos): fica com as bordas e os detalhes."""
    k = 9
    pad = np.pad(img, k, mode="edge")
    c = pad.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    n = 2 * k + 1
    soma = c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]
    media = soma[:img.shape[0], :img.shape[1]] / (n * n)
    d = img - media
    return d / (d.std() + 1e-6)


def _amostrar(img, ex, ey, tx, ty, W, H):
    """Leva a imagem da fonte (h x w) para uma tela W x H: tela(X, Y) = fonte((X-tx)/ex, (Y-ty)/ey). Bilinear."""
    h, w = img.shape
    X = (np.arange(W, dtype=np.float32) - tx) / ex
    Y = (np.arange(H, dtype=np.float32) - ty) / ey
    vx = (X >= 0) & (X <= w - 1)
    vy = (Y >= 0) & (Y <= h - 1)
    Xc, Yc = np.clip(X, 0, w - 1.001), np.clip(Y, 0, h - 1.001)
    x0, y0 = Xc.astype(np.int32), Yc.astype(np.int32)
    fx, fy = Xc - x0, Yc - y0
    a = img[np.ix_(y0, x0)]
    b = img[np.ix_(y0, x0 + 1)]
    c = img[np.ix_(y0 + 1, x0)]
    d = img[np.ix_(y0 + 1, x0 + 1)]
    top = a + (b - a) * fx[None, :]
    bot = c + (d - c) * fx[None, :]
    out = top + (bot - top) * fy[:, None]
    mask = vy[:, None] & vx[None, :]
    return out, mask


def _deslocamento(a, b):
    """Correlacao de fase: deslocamento (dy, dx) (com fracao de pixel) que leva b em a, e a forca do pico."""
    wy = np.hanning(a.shape[0])[:, None]
    wx = np.hanning(a.shape[1])[None, :]
    A = np.fft.rfft2(a * wy * wx)
    B = np.fft.rfft2(b * wy * wx)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-9
    c = np.fft.irfft2(R, s=a.shape)
    k = int(np.argmax(c))
    py, px = divmod(k, c.shape[1])

    def fino(y0, y1, y2):
        den = y0 - 2 * y1 + y2
        return max(-0.5, min(0.5, 0.5 * (y0 - y2) / den)) if den != 0 else 0.0
    H, W = c.shape
    fy = fino(c[(py - 1) % H, px], c[py, px], c[(py + 1) % H, px])
    fx = fino(c[py, (px - 1) % W], c[py, px], c[py, (px + 1) % W])
    dy, dx = py + fy, px + fx
    if dy > H / 2:
        dy -= H
    if dx > W / 2:
        dx -= W
    return dy, dx, float(c.max())


def _ncc(a, b, mask):
    m = mask
    if m.sum() < 100:
        return -1.0
    x, y = a[m], b[m]
    x = x - x.mean()
    y = y - y.mean()
    return float((x * y).sum() / (np.sqrt((x * x).sum() * (y * y).sum()) + 1e-9))


def _sem_barras(img, caixa):
    """Imagem com tudo fora da area ativa trocado pela media da area (as bordas das barras nao contam)."""
    x, y, w, h = caixa
    out = np.empty_like(img)
    dentro = img[y:y + h, x:x + w]
    out[:] = dentro.mean() if dentro.size else img.mean()
    out[y:y + h, x:x + w] = dentro
    return out


class Comparador:
    """
    Compara a imagem da fonte, levada para a tela da base por um enquadramento (ex, ey, tx, ty), com a imagem da
    base, em pares de quadros do MESMO momento do filme.
      pares: [(base (H'xW' float, na escala de analise), fonte (h'xw' float, reduzida))]
      escala_analise: s = largura_analise / largura_base;  escala_fonte: (sx, sy) da fonte reduzida
      fonte_ativa: area util da fonte (pixels da fonte, escala cheia)
    """

    def __init__(self, pares, base_ativa, escala_analise, fonte_ativa=None, escala_fonte=None):
        s = self.s = escala_analise
        self.sfx, self.sfy = escala_fonte or (s, s)
        self.Wa, self.Ha = pares[0][0].shape[1], pares[0][0].shape[0]
        bx, by, bw, bh = (int(round(v * s)) for v in base_ativa)
        self.mascara_base = np.zeros((self.Ha, self.Wa), bool)
        self.mascara_base[by + 1:by + bh - 1, bx + 1:bx + bw - 1] = True
        hf, wf = pares[0][1].shape
        if fonte_ativa is not None:
            fx, fy, fw, fh = fonte_ativa
            caixa_f = (int(round(fx * self.sfx)), int(round(fy * self.sfy)), max(2, int(round(fw * self.sfx))),
                       max(2, int(round(fh * self.sfy))))
        else:
            caixa_f = (0, 0, wf, hf)
        # as imagens ja sem barras e com os detalhes realcados (a gradacao de cor de cada lancamento nao conta)
        self.bases = [_passa_alta(_sem_barras(p[0], (bx, by, bw, bh))) for p in pares]
        self.fontes = [_passa_alta(_sem_barras(p[1], caixa_f)) for p in pares]
        self.mf = np.zeros((hf, wf), np.float32)
        cx, cy, cw, ch = caixa_f
        self.mf[cy + 1:cy + ch - 1, cx + 1:cx + cw - 1] = 1.0

    def levar(self, img, ex, ey, tx, ty):
        """fonte reduzida -> tela de analise da base (escalas convertidas para a reducao de cada lado)."""
        s = self.s
        return _amostrar(img, ex * s / self.sfx, ey * s / self.sfy, tx * s, ty * s, self.Wa, self.Ha)

    def nota(self, ex, ey, tx, ty, refinar=True):
        """Mediana da semelhanca dos pares; com refinar, corrige a posicao pela correlacao de fase."""
        s = self.s
        ms, _ = self.levar(self.mf, ex, ey, tx, ty)
        m = (ms > 0.99) & self.mascara_base
        if m.sum() < 200:
            return -1.0, tx, ty
        if refinar:
            dys, dxs = [], []
            for bimg, fimg in zip(self.bases, self.fontes):
                amost, _ = self.levar(fimg, ex, ey, tx, ty)
                dy, dx, _ = _deslocamento(np.where(m, bimg, 0), np.where(m, amost, 0))
                dys.append(dy)
                dxs.append(dx)
            tx = tx + float(np.median(dxs)) / s
            ty = ty + float(np.median(dys)) / s
            ms, _ = self.levar(self.mf, ex, ey, tx, ty)
            m = (ms > 0.99) & self.mascara_base
        notas = []
        for bimg, fimg in zip(self.bases, self.fontes):
            amost, _ = self.levar(fimg, ex, ey, tx, ty)
            notas.append(_ncc(bimg, amost, m))
        return float(np.median(notas)), tx, ty


def reduzir_metade(img):
    """A imagem com a metade da largura e da altura (media de 2 x 2 pontos)."""
    h, w = img.shape
    i = img[:h // 2 * 2, :w // 2 * 2]
    return (i[0::2, 0::2] + i[1::2, 0::2] + i[0::2, 1::2] + i[1::2, 1::2]) * 0.25


def _com_centro(t, W, H, dk, da):
    """(ex, ey, tx, ty): a escala de t mudada em dk (as duas) e da (a proporcao), mantendo o centro da tela."""
    bex, bey, btx, bty = t
    ex, ey = bex * (1 + dk + da / 2.0), bey * (1 + dk - da / 2.0)
    cxf = (W / 2.0 - btx) / bex
    cyf = (H / 2.0 - bty) / bey
    return ex, ey, W / 2.0 - ex * cxf, H / 2.0 - ey * cyf


def ajustar_por_quadros(pares, t_ini, base_ativa, W, H, escala_analise, msg=None, fonte_ativa=None,
                        escala_fonte=None, comparador=None, grosso=None, alcance_escala=0.08,
                        alcance_proporcao=0.12):
    """
    Refina a transformacao com pares de quadros (imagem_base, imagem_fonte) do MESMO momento do filme: escala (ate
    +-8%), proporcao (ate +-12%: capturas de VHS e remuxes do mesmo clipe chegam a diferir uns 10%) e posicao, em
    volta de t_ini. Primeiro uma grade grossa (passos de 2%, no comparador `grosso`, em metade da resolucao: rapido),
    depois uma busca fina por padrao na resolucao cheia (passos de 1% ate 0,1%). Devolve (transformacao, nota 0..1,
    nota_inicial).
    """
    if not pares:
        return t_ini, 0.0, 0.0
    cmp_ = comparador or Comparador(pares, base_ativa, escala_analise, fonte_ativa, escala_fonte)
    cmp_g = grosso or cmp_
    ex0, ey0, tx0, ty0 = t_ini["ex"], t_ini["ey"], t_ini["tx"], t_ini["ty"]
    inicial, _, _ = cmp_.nota(ex0, ey0, tx0, ty0, refinar=False)
    # 1) grade grossa em volta do inicial (o centro da imagem fica no lugar ao mudar a escala)
    n0, tx0r, ty0r = cmp_g.nota(ex0, ey0, tx0, ty0)
    partida = (ex0, ey0, tx0r, ty0r)
    melhor = (n0,) + partida
    for dk in np.arange(-alcance_escala, alcance_escala + 1e-9, 0.02):
        for da in np.arange(-alcance_proporcao, alcance_proporcao + 1e-9, 0.02):
            if abs(dk) < 1e-9 and abs(da) < 1e-9:
                continue
            ex, ey, tx, ty = _com_centro(partida, W, H, dk, da)
            n, tx2, ty2 = cmp_g.nota(ex, ey, tx, ty)
            if n > melhor[0] + 1e-4:
                melhor = (n, ex, ey, tx2, ty2)
    # 2) busca fina por padrao, na resolucao cheia
    n, tx, ty = cmp_.nota(melhor[1], melhor[2], melhor[3], melhor[4])
    atual = (n, melhor[1], melhor[2], tx, ty)
    for passo in (0.01, 0.005, 0.0025, 0.001):
        for _ in range(12):
            andou = False
            for dk, da in ((passo, 0.0), (-passo, 0.0), (0.0, passo), (0.0, -passo)):
                ex, ey, tx, ty = _com_centro(atual[1:], W, H, dk, da)
                n, tx2, ty2 = cmp_.nota(ex, ey, tx, ty)
                if n > atual[0] + 1e-4:
                    atual = (n, ex, ey, tx2, ty2)
                    andou = True
                    break
            if not andou:
                break
    # posicao final: mais uma volta de correlacao de fase na melhor escala
    n, ex, ey, tx, ty = atual
    for _ in range(2):
        n2, tx2, ty2 = cmp_.nota(ex, ey, tx, ty)
        if n2 >= n - 1e-4:
            n, tx, ty = n2, tx2, ty2
    return {"ex": float(ex), "ey": float(ey), "tx": float(tx), "ty": float(ty)}, float(n), float(inicial)


def _ler_par(ferr, base, fonte, tf, tb, Wa, Ha, wf, hf, cancelar=None):
    """
    (movimento, quadro da base, quadro da fonte) de um momento: o quadro da base mais perto do momento da fonte e o
    movimento (a diferenca para o quadro vizinho, relativa ao contraste). None se nao der para ler.
    """
    bv, fv = base.video, fonte.video
    passo_b = 1.0 / float(bv.fps or 24)
    try:
        qs, ts = ler_quadros_cinza(ferr, base.caminho, bv.pos, tb - passo_b, 3.5 * passo_b, Wa, Ha,
                                   cancelar=cancelar)
        qf = quadro_cinza(ferr, fonte.caminho, fv.pos, tf, wf, hf, cancelar=cancelar)
    except core.Cancelado:
        raise
    except Exception:
        return None
    if len(qs) < 2 or qf is None:
        return None
    i = int(np.argmin([abs((t if t is not None else 1e9) - tb) for t in ts]))
    qb = qs[i]
    viz = qs[i + 1] if i + 1 < len(qs) else qs[i - 1]
    movimento = float(np.abs(qb - viz).mean()) / (float(qb.std()) + 1e-6)
    return movimento, qb, qf


def enquadramento_automatico(ferr, base, fonte, pares_tempos, base_ativa=None, fonte_ativa=None, msg=None,
                             cancelar=None, largura_analise=480, candidatos=None, max_pares=8):
    """
    Enquadramento da fonte na base. pares_tempos: [(t_fonte, t_base)] de momentos iguais (da sincronia): podem ser
    muitos; os quadros escuros ou lisos ficam de fora e entram os `max_pares` com MENOS movimento (um quadro da base
    meio quadro fora do tempo da fonte nao engana a posicao).
    candidatos: outros pontos de partida para o ajuste (EternalFanEdit_aspecto.candidatos_iniciais: o pixel
    corrigido de uma fonte esticada, encaixar em vez de preencher...). O ajuste procura +-8% de escala e +-12% de
    proporcao em volta do ponto de partida: os candidatos sao comparados com a base primeiro e o ajuste parte do
    melhor.
    Devolve dict: modo, ex, ey, tx, ty, nota (semelhanca com a base), base_ativa, fonte_ativa, metodo, pares.
    """
    from concurrent.futures import ThreadPoolExecutor
    msg = msg or (lambda m: None)
    bv, fv = base.video, fonte.video
    if base_ativa is None:
        base_ativa = area_ativa(ferr, base, cancelar=cancelar)
    if fonte_ativa is None:
        fonte_ativa = area_ativa(ferr, fonte, cancelar=cancelar)
    t0 = transformacao(bv, base_ativa, fv, fonte_ativa, "preencher")
    res = dict(t0, modo="auto", metodo="barras", nota=0.0, nota_inicial=0.0, base_ativa=list(base_ativa),
               fonte_ativa=list(fonte_ativa), pares=0)
    if not pares_tempos:
        return res
    s = largura_analise / float(bv.largura)
    Wa, Ha = int(round(bv.largura * s)), int(round(bv.altura * s))
    # a fonte e lida mais ou menos do tamanho em que aparece na tela de analise (com folga para as escalas que o
    # ajuste prova). Reduzida pelo FFmpeg (filtro de area), sem serrilhado: um quadro HD lido grande e amostrado a
    # cada 3 ou 4 pontos (um remux sobre um VHS) vira chiado e engana a comparacao. Nunca maior que o original.
    k = 1.25
    wf = max(32, int(round(min(float(fv.largura), fv.largura * t0["ex"] * s * k))))
    hf = max(32, int(round(min(float(fv.altura), fv.altura * t0["ey"] * s * k))))
    candidatos_q = []
    with ThreadPoolExecutor(max_workers=4) as ex_:
        futuros = [ex_.submit(_ler_par, ferr, base, fonte, tf, tb, Wa, Ha, wf, hf, cancelar)
                   for tf, tb in pares_tempos]
        for fu in futuros:
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            c = fu.result()
            if c is None:
                continue
            movimento, qb, qf = c
            if qb.std() < 5 or qf.std() < 5:          # quadro escuro/liso: nao serve para comparar
                continue
            candidatos_q.append(c)
    candidatos_q.sort(key=lambda c: c[0])
    pares = [(qb, qf) for m, qb, qf in candidatos_q[:max_pares]]
    res["pares"] = len(pares)
    if len(pares) < 2:
        return res
    escala_f = (wf / float(fv.largura), hf / float(fv.altura))
    cmp_ = Comparador(pares, base_ativa, s, fonte_ativa, escala_f)
    cmp_g = Comparador([(reduzir_metade(b), reduzir_metade(f)) for b, f in pares], base_ativa, s / 2.0,
                       fonte_ativa, (escala_f[0] / 2.0, escala_f[1] / 2.0))
    inicial, _, _ = cmp_.nota(t0["ex"], t0["ey"], t0["tx"], t0["ty"], refinar=False)
    # pontos de partida: o das barras e os candidatos, do mais parecido com a base para o menos
    partidas = []
    for t in [t0] + list(candidatos or []):
        n, tx, ty = cmp_g.nota(t["ex"], t["ey"], t["tx"], t["ty"])
        partidas.append((n, dict(t, tx=tx, ty=ty)))
    partidas.sort(key=lambda a: -a[0])
    melhor = None
    for n_ini, t in partidas[:2]:
        if melhor is not None and n_ini < partidas[0][0] - 0.05:
            break
        t_aj, nota, _ = ajustar_por_quadros(pares, t, base_ativa, bv.largura, bv.altura, s, msg,
                                            comparador=cmp_, grosso=cmp_g)
        if melhor is None or nota > melhor[1]:
            melhor = (t_aj, nota)
    t_aj, nota = melhor
    res["nota_inicial"] = inicial
    # com muitos pares a mediana ja e firme: basta uma semelhanca menor (VHS chiado x remux limpo dao ~0,2-0,4)
    limiar = 0.15 if len(pares) >= 4 else 0.25
    if nota > inicial + 0.02 and nota > limiar:
        res.update(t_aj)
        res["metodo"] = "quadros"
    res["nota"] = max(nota, inicial)
    return res


def descrever(t, fonte_v, base_v):
    """Texto curto do enquadramento para a interface."""
    larg = t["ex"] * fonte_v.largura
    alt = t["ey"] * fonte_v.altura
    prop = (larg / alt) if alt else 0
    return (_t("%dx%d na tela (proporção %.2f:1), posição %+d, %+d") % (round(larg), round(alt), prop, round(t["tx"]),
                                                                   round(t["ty"]))).replace(".", VIRGULA)
