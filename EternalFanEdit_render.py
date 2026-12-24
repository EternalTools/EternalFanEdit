# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_render.py - GERAR o fan edit (e as previas): video, audio, legendas, capitulos, conferencia.

VIDEO (so FFmpeg)
  A linha do tempo vira uma lista de PARTES, na ordem:
    copia ... pacotes da base copiados byte a byte (filtro de pacotes 'noise', como no EternalCut), de um quadro-
              chave ate logo antes de outro. Os conjuntos de parametros (SPS/PPS, no HEVC tambem VPS; no AV1 o
              cabecalho de sequencia, que os arquivos AV1 ja trazem em cada quadro-chave) vao junto em cada quadro-
              chave, para o decodificador voltar ao estado da base depois de um bloco.
    bloco ... quadros recodificados (libx264/libx265/libaom-av1 no formato da base): as cenas inseridas e as
              PONTES (os poucos quadros da base entre o ponto exato da emenda e o quadro-chave onde a copia pode
              parar ou recomecar). Cada bloco usa outro numero de SPS/PPS (H.264), comeca e TERMINA num quadro IDR.
              Qualidade (parametros_codificador): base de ate 5 GB, HEVC e AV1 sem perda (lossless) ou H.264 com a
              perda minima (quantizador 1); base maior, CRF.
  A base so volta (copia) num quadro-chave que passou no PRE-TESTE: um quadro IDR igual ao fim de um bloco + a copia
  da base a partir dali sao decodificados e cada quadro tem de sair identico ao da base. Num GOP aberto de Blu-ray
  nem todo quadro-chave serve (o estado do decodificador e diferente); o pre-teste acha o primeiro que serve.
  As partes sao juntadas pelo demuxer concat do FFmpeg (-c copy).

AUDIO
  Cada faixa da saida e montada amostra por amostra a partir de: a faixa da base (copiada antes para um MKA so de
  audio, numa passada so pelo arquivo base) e as faixas das fontes nas cenas inseridas (com correcao de velocidade
  PAL e ganho). As partes da base saem identicas (inteiros de 32 bits, sem mexer). Cada emenda ganha um cruzamento
  de 8 ms depois do ponto (como o EternalDub): a duracao fica exata. Saida em FLAC (sem perdas).

LEGENDAS: texto (SRT/ASS) e PGS (Blu-ray) reposicionadas; capitulos reposicionados; anexos (fontes do ASS, capa)
mantidos, inclusive a capa que o FFmpeg mostra como "video" (attached_pic: a capa JPEG/PNG dos clipes baixados).
CONFERENCIA: cada emenda e decodificada no arquivo final e os quadros da base sao comparados um a um com os da base
original (MD5 da imagem pronta); o audio da base e comparado amostra por amostra; duracoes conferidas. No modo sem
perda, cada bloco recodificado tambem e comparado quadro a quadro com os quadros calculados (conferir_bloco).
"""
import json
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import threading
import time
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np

import EternalFanEdit_core as core
import EternalFanEdit_aspecto as aspecto
import EternalFanEdit_imagem as imagem
import EternalFanEdit_cores as cores
from EternalFanEdit_idioma import VIRGULA, _t

VERSAO_RENDER = "1.0"
CRUZAMENTO_S = 0.008             # cruzamento nas emendas do audio (o mesmo do EternalDub)
GOP_PRE_TESTE = 3                # quantos GOPs da base entram no pre-teste
ALCANCE_VOLTA_S = 90.0           # ate onde procurar um quadro-chave que sirva para a base voltar
LIMITE_PONTE_S = 600.0           # se nenhum servir ate aqui, desiste (avisando)


# ============================================================ partes do video
@dataclass
class PecaBase:
    """Quadros [a, b) da base, recodificados dentro de um bloco (ponte)."""
    a: int
    b: int

    @property
    def n(self):
        return self.b - self.a


@dataclass
class PecaFonte:
    """
    Uma cena de uma fonte, recodificada dentro de um bloco. fundo: num pedaco "por cima", o primeiro quadro da base
    que fica por baixo (a base aparece onde a imagem da fonte, igualada a da base, nao cobre a tela); None = sem.
    """
    seg: object
    n: int
    fundo: int = None


def fundo_da_base(s, n, desde=0):
    """O quadro da base por baixo do quadro `desde` de um pedaco "por cima" de n quadros (ou None)."""
    if s.por_cima():
        a, b = int(s.substitui[0]), int(s.substitui[1])
        if b - a >= desde + n:
            return a + desde
    return None


@dataclass
class Parte:
    tipo: str                    # "copia" | "bloco"
    q0: int = 0                  # primeiro quadro na saida
    a: int = 0                   # copia: quadros [a, b) da base
    b: int = 0
    pecas: list = field(default_factory=list)   # bloco: [PecaBase | PecaFonte]
    arquivo: str = ""

    @property
    def n(self):
        if self.tipo == "copia":
            return self.b - self.a
        return sum(p.n for p in self.pecas)


@dataclass
class Plano:
    partes: list
    total: int
    recodificados_base: int = 0
    recodificados_cenas: int = 0
    avisos: list = field(default_factory=list)
    voltas: list = field(default_factory=list)       # [(quadro_base, tipo, quadros de ponte)]

    def resumo(self):
        n_copia = sum(p.n for p in self.partes if p.tipo == "copia")
        return (_t("%d quadros: %d copiados sem perda da base (%.3f%%), %d da base recodificados nas emendas, %d das cenas "
                "inseridas.") % (self.total, n_copia, 100.0 * n_copia / max(1, self.total), self.recodificados_base,
                                self.recodificados_cenas)).replace(".", ",", 1)


# ============================================================ indice de quadros da base
class IndiceBase:
    """Quadros (com os quadros-chave) da base em janelas, lidos do arquivo conforme o plano precisa."""

    def __init__(self, ferr, projeto, cancelar=None):
        self.ferr = ferr
        self.p = projeto
        self.f = projeto.filme
        self.v = self.f.video
        self.cancelar = cancelar
        self.lidos = []                 # [(i0, i1)] intervalos de quadros ja lidos
        self.quadros = {}               # indice -> Quadro
        self.total = core.quadros_totais(self.f)
        self.tb = self.v.tb

    def indice(self, pts):
        return self.p.quadro_base(Fraction(pts) * self.tb)

    def ler(self, i0, i1):
        i0, i1 = max(0, int(i0)), min(self.total, int(i1))
        if any(a <= i0 and i1 <= b for a, b in self.lidos):
            return
        t0 = float(self.p.tempo_base(i0)) - 2.0
        t1 = float(self.p.tempo_base(i1)) + 3.0
        pk = core.ler_pacotes(self.ferr, self.f.caminho, max(0.0, t0) if t0 > 0.5 else None, t1, self.v.idx,
                              cancelar=self.cancelar)
        qs = core.quadros_de_pacotes(pk.get(self.v.idx, []), self.f.caminho, self.v.codec, self.f.formato)
        for q in qs:
            i = self.indice(q.pts)
            if i not in self.quadros or q.chave:
                self.quadros[i] = q
        self.lidos.append((i0, i1))
        if qs and max(self.indice(q.pts) for q in qs) >= self.total - 1:
            self.total = max(self.total, max(self.indice(q.pts) for q in qs) + 1)

    def chaves(self, i0, i1):
        """Quadros-chave da base com indice em [i0, i1] (le o que faltar)."""
        self.ler(i0, i1)
        return sorted(i for i, q in self.quadros.items() if q.chave and i0 <= i <= i1)

    def q(self, i):
        return self.quadros.get(i)


# ============================================================ parametros dos blocos
# Qualidade dos quadros recodificados (cenas e pontes):
#   base de ate 5 GB (videoclipes, gravacoes de TV, VHS) -> "sem_perda":
#     HEVC : lossless de verdade (x265 lossless=1): cada quadro recodificado sai IDENTICO ao calculado.
#     H.264: quantizador 1 no perfil da propria base (High / High 10) = a menor perda possivel (poucos niveis em
#            255, ~70 dB). O lossless do H.264 so existe no perfil High 4:4:4 Predictive, e depois de um trecho nesse
#            perfil o decodificador do FFmpeg (o de VLC, mpv, MPC, Kodi...) passa a decodificar os quadros COPIADOS
#            da base com diferencas de 1 nivel na cor, mesmo depois de um IDR (conferido quadro a quadro). Uma perda
#            minima nas cenas e melhor que estragar a base copiada; e o arquivo toca onde a base toca.
#     AV1  : lossless de verdade (libaom-av1 lossless=1, 1.3.2): idem ao HEVC.
#     VP9  : lossless de verdade (libvpx-vp9 -lossless 1, 1.4): idem ao HEVC.
#   base de mais de 5 GB (o remux de um filme) -> "crf": sem perda, um filme inteiro de cenas ficaria enorme.
LIMITE_CRF = 5 * 1024 ** 3
QUALIDADES = ("sem_perda", "minima", "crf")
QP_H264_SEM_PERDA = 1            # o menor quantizador fora do High 4:4:4 (no x264, o 0 liga o lossless e esse perfil)
# conferencia dos blocos de perda minima (H.264 qp 1; medido em VHS, SD, 720p e ruido pesado: no maximo 2 niveis,
# pior quadro acima de 62 dB). Bem alem disso nao e quantizacao, e erro de montagem (quadro trocado, decodificacao
# errada, cor deslocada: +1 em tudo da 48 dB).
LIMITE_DIF_MINIMA = 8            # niveis, na escala de 8 bits
LIMITE_PSNR_MINIMA = 55.0        # dB
# MPEG-2 (1.5): o menor quantizador (1, com o "trellis", a decisao de macrobloco pela taxa-distorcao, o VLC de
# quadro I e o DC de 10 bits) e o mais perto de sem perda que o MPEG-2 chega: ~50 dB (medido em fitas e capturas
# de TV entrelacadas); o MPEG-2 nao tem modo lossless. Erro de montagem (quadro trocado, campo invertido) da bem
# menos que 35 dB.
LIMITES_MPEG2 = (48, 40.0)       # (diferenca maxima em niveis de 8 bits, pior quadro em dB)
QP_MPEG2_SEM_PERDA = 1
# opcoes do mpeg2video, da melhor para a mais simples (cada FFmpeg aceita um conjunto: testadas uma vez)
OPCOES_MPEG2 = (
    ["-mbd", "rd", "-trellis", "2", "-intra_vlc", "1", "-dc", "10"],
    ["-mbd", "rd", "-trellis", "2", "-intra_vlc", "1"],
    ["-mbd", "rd", "-intra_vlc", "1"],
    [],
)
_OPCOES_MPEG2_OK = {}


def opcoes_mpeg2(ferr):
    """As melhores OPCOES_MPEG2 que este FFmpeg aceita (testa codificando 2 quadros cinza; guardado)."""
    if ferr is None or not getattr(ferr, "ffmpeg", None):
        return list(OPCOES_MPEG2[0])
    chave = (ferr.ffmpeg, core.versao_ffmpeg(ferr) if hasattr(core, "versao_ffmpeg") else "")
    if chave in _OPCOES_MPEG2_OK:
        return list(_OPCOES_MPEG2_OK[chave])
    escolhida = []
    for op in OPCOES_MPEG2:
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               "color=c=gray:s=64x48:r=30000/1001", "-frames:v", "2", "-c:v", "mpeg2video", "-q:v", "1"] + op + \
            ["-flags", "+cgop+ilme+ildct", "-sc_threshold", "1000000000", "-alternate_scan", "1", "-f", "null", "-"]
        try:
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                               creationflags=core.CRIAR_SEM_JANELA, timeout=60)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            escolhida = list(op)
            break
    _OPCOES_MPEG2_OK[chave] = escolhida
    return list(escolhida)


def limites_minima(codec):
    """(diferenca maxima em 8 bits, pior quadro em dB) da conferencia dos blocos de perda minima."""
    if codec in ("mpeg2video", "mpeg1video"):
        return LIMITES_MPEG2
    return LIMITE_DIF_MINIMA, LIMITE_PSNR_MINIMA


# AV1 (libaom): sem perda no modo "realtime" (a imagem e a mesma em qualquer velocidade; medido num clipe 658x480:
# 4x mais rapido que o modo "good" e so ~15% maior). CRF: modo "good".
AV1_VELOCIDADE_SEM_PERDA = 8
# VP9 (libvpx): sem perda no modo "realtime" (como no AV1, a imagem sai a mesma em qualquer velocidade). CRF: modo
# "good" (o "realtime" do libvpx ignora a qualidade constante e cai para taxa fixa).
VP9_VELOCIDADE_SEM_PERDA = 8
VP9_VELOCIDADE_CRF = 4
LOSSLESS_EXATO = ("hevc", "av1", "vp9")


def sem_perda_exato(projeto):
    """O modo 'sem_perda' deste projeto e lossless de verdade (HEVC, AV1, VP9)? No H.264 e a perda minima (qp 1)."""
    return projeto.filme.video.codec in LOSSLESS_EXATO


def crf_av1(crf):
    """O CRF do x264/x265 (padrao 14) na escala do libaom (0 a 63): 14 -> 18, qualidade alta parecida."""
    return max(1, min(63, int(round(float(crf) * 1.25))))


def texto_qualidade(projeto, qualidade=None):
    """Uma linha explicando como as cenas e as pontes vao ser gravadas (para o registro e a janela de gerar)."""
    q = qualidade or qualidade_efetiva(projeto)
    codec = projeto.filme.video.codec
    nome = core.NOMES_VIDEO.get(codec, codec.upper())
    if codec in ("mpeg2video", "mpeg1video"):
        if q in ("sem_perda", "minima"):
            return (_t("Cenas e pontes: MPEG-2 com quantizador %d (o mais perto de sem perda que o MPEG-2 chega, ~50 dB; "
                    "o MPEG-2 não tem modo lossless)%s. Tudo o que vem da base é copiado sem perda.") % (
                        QP_MPEG2_SEM_PERDA, _t(", entrelaçado como a base") if projeto.filme.video.entrelacado else ""))
        return _t("Cenas e pontes: MPEG-2 com quantizador 2 (base de mais de 5 GB).")
    if q == "sem_perda":
        if sem_perda_exato(projeto):
            return (_t("Cenas e pontes: SEM PERDA (%s lossless: cada quadro recodificado sai idêntico ao calculado; "
                    "o vídeo fica maior).") % nome)
        return (_t("Cenas e pontes: perda mínima (H.264 com quantizador %d no perfil da base: 1 ou 2 níveis em 255, "
                "invisível). O lossless do H.264 (High 4:4:4) faria os players errarem a cor dos quadros "
                "copiados da base depois de cada cena.") % QP_H264_SEM_PERDA)
    if q == "minima":
        if codec in ("av1", "vp9"):
            return _t("Cenas e pontes: quase sem perda (%s CRF 4).") % nome
        return _t("Cenas e pontes: quase sem perda (CRF 4, no perfil e no nível da base, com o limite de taxa do Blu-ray).")
    if codec in ("av1", "vp9"):
        return _t("Cenas e pontes: %s CRF %d (base de mais de 5 GB).") % (nome, crf_av1(projeto.opcoes.get("crf", 14)))
    return _t("Cenas e pontes: CRF %s (base de mais de 5 GB).") % projeto.opcoes.get("crf", 14)


def qualidade_padrao(projeto):
    """'sem_perda' para uma base de ate 5 GB (videoclipes); 'crf' para remuxes maiores."""
    f = projeto.filme
    tam = int(getattr(f, "tamanho", 0) or 0)
    if not tam and f is not None and os.path.isfile(f.caminho):
        tam = os.path.getsize(f.caminho)
    return "crf" if tam > LIMITE_CRF else "sem_perda"


def qualidade_efetiva(projeto, opcoes=None):
    """
    A qualidade que vale: 'sem_perda' (padrao ate 5 GB), 'minima' (quase sem perda e compativel com qualquer
    aparelho, se a pessoa pedir) ou 'crf' (so para bases de mais de 5 GB).
    """
    op = dict(projeto.opcoes)
    op.update(opcoes or {})
    padrao = qualidade_padrao(projeto)
    q = op.get("qualidade")
    if q not in QUALIDADES:
        q = padrao
    if q == "crf" and padrao != "crf":
        q = "sem_perda"                          # CRF so para os remuxes grandes
    return q


def parametros_codificador(projeto, opcoes=None, previa=False, inteiro=False):
    """
    (codec ffmpeg, [argumentos]) para recodificar no mesmo formato da base (resolucao, cores, fps, perfil e nivel
    da base). Qualidade (qualidade_efetiva):
      sem_perda : HEVC com lossless=1 (perfil Main/Main 10), AV1 com lossless=1 (libaom): os pixels saem
                  identicos aos calculados.
                  H.264 com quantizador 1 em todos os quadros, no perfil High/High 10 da base, sem psy (que troca
                  fidelidade por "nitidez aparente"): a menor perda possivel sem o perfil High 4:4:4 (ver
                  QP_H264_SEM_PERDA: o lossless do H.264 estraga a decodificacao da base copiada depois dele);
      minima    : CRF 4 no perfil e no nivel da base (com o limite de taxa do Blu-ray): diferenca invisivel e
                  toca em qualquer aparelho que toca a base;
      crf       : o CRF escolhido (padrao 14), so para bases de mais de 5 GB.
    inteiro: o video INTEIRO vai ser recodificado (a moldura do video final, 1.3.3): nada da base e copiado, entao
    no H.264 o sem perda e o lossless de verdade (qp 0, perfil High 4:4:4 Predictive; o problema da armadilha 9 so
    existe quando ele e emendado em quadros copiados de outro perfil). Toca no computador (VLC, mpv, MPC, Kodi); para
    TVs e sticks, "Quase sem perda".
    """
    v = projeto.filme.video
    op = dict(projeto.opcoes)
    op.update(opcoes or {})
    preset = op.get("preset", "slow")
    if previa == "sem_perda":
        # 1.10: previa para COMPARAR quadro a quadro (Reordenar cenas): H.264 sem perda (qp 0), ainda rapido
        return "libx264", ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p",
                           "-g", "12", "-bf", "0"]
    if previa:
        return "libx264", ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
                           "-g", "12", "-bf", "0"]
    qualidade = qualidade_efetiva(projeto, opcoes)
    crf = "4" if qualidade == "minima" else str(op.get("crf", 14))
    gop = max(12, int(round(float(v.fps or 24))))
    cores = []
    for opt, val in (("-color_primaries", v.cor_primarias), ("-color_trc", v.cor_transferencia),
                     ("-colorspace", v.cor_matriz), ("-color_range", v.cor_faixa)):
        if val and val not in ("unknown", "reserved"):
            cores += [opt, val]
    if v.codec == "h264":
        sps = id_sps_base(projeto)
        nivel = v.nivel or 41
        x264 = ("sps-id=%d:repeat-headers=1:keyint=%d:min-keyint=1:open-gop=0:bframes=3:b-pyramid=strict:"
                "ref=4:aud=1" % ((sps + 1) % 32, gop))
        perfil = "high10" if v.dez_bits() else "high"
        if qualidade == "sem_perda" and inteiro:
            args = ["-c:v", "libx264", "-preset", preset, "-qp", "0", "-x264-params", x264,
                    "-pix_fmt", v.pix_fmt or "yuv420p"] + cores
            return "libx264", args
        if qualidade == "sem_perda":
            # quantizador constante (sem limite de taxa: ele nao vale assim). pbratio=1: os quadros B no mesmo
            # quantizador dos P (o padrao os poria 2 acima); os I ja ficam no 0 (o ipratio padrao, sem o modo
            # lossless). psy=0 e a cor 2 abaixo (vai a 0): medido em VHS 240p, 480p e 720p, a menor diferenca
            # (no maximo 2 niveis, pior quadro 65-70 dB)
            args = ["-c:v", "libx264", "-preset", preset, "-qp", str(QP_H264_SEM_PERDA), "-profile:v", perfil,
                    "-level:v", "%d.%d" % (nivel // 10, nivel % 10),
                    "-x264-params", x264 + ":pbratio=1:psy=0:chroma-qp-offset=-2",
                    "-pix_fmt", v.pix_fmt or "yuv420p"] + cores
            return "libx264", args
        if nivel <= 41:
            x264 += ":vbv-maxrate=40000:vbv-bufsize=30000"
        args = ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-tune", "film", "-profile:v", perfil,
                "-level:v", "%d.%d" % (nivel // 10, nivel % 10), "-x264-params", x264,
                "-pix_fmt", v.pix_fmt or "yuv420p"] + cores
        return "libx264", args
    if v.codec == "hevc":
        x265 = "repeat-headers=1:keyint=%d:min-keyint=1:open-gop=0:bframes=4:aud=1:log-level=error" % gop
        perfil = "main10" if v.dez_bits() else "main"
        if qualidade == "sem_perda":
            # sem perda, o preset so muda o tamanho e o tempo (a imagem e a mesma); o x265 lossless e muito lento
            # nos presets lentos
            if preset in ("slow", "slower", "veryslow", "placebo"):
                preset = "medium"
            args = ["-c:v", "libx265", "-preset", preset, "-profile:v", perfil, "-x265-params", x265 + ":lossless=1",
                    "-pix_fmt", v.pix_fmt or "yuv420p10le"] + cores
            return "libx265", args
        args = ["-c:v", "libx265", "-preset", preset, "-crf", crf, "-profile:v", perfil, "-x265-params", x265,
                "-pix_fmt", v.pix_fmt or "yuv420p10le"] + cores
        return "libx265", args
    if v.codec == "av1":
        # libaom-av1. O perfil (Main 8/10 bits 4:2:0, High 4:4:4) sai do pix_fmt da base; as cores vao no cabecalho
        # de sequencia. Cada bloco comeca num quadro-chave e termina noutro (-force_key_frames), e o libaom poe o
        # cabecalho de sequencia dentro de cada quadro-chave: o decodificador troca de cabecalho na entrada do bloco
        # e volta ao da base no quadro-chave da base onde a copia recomeca (os AV1 do YouTube, do libaom e do SVT
        # trazem o cabecalho em todo quadro-chave). O cabecalho do bloco nao sai igual ao da base (outro
        # codificador), e o AV1 permite essa troca num quadro-chave.
        comum = ["-g", str(gop), "-row-mt", "1", "-pix_fmt", v.pix_fmt or "yuv420p"] + cores
        if qualidade == "sem_perda":
            args = ["-c:v", "libaom-av1", "-usage", "realtime", "-cpu-used", str(AV1_VELOCIDADE_SEM_PERDA),
                    "-aom-params", "lossless=1"] + comum
            return "libaom-av1", args
        # CRF tambem no modo "realtime": no CRF 4, 15x mais rapido que o "good" (cpu-used 6), ~20% maior, e o pior
        # quadro ate melhor (51 contra 47 dB, num trecho do clipe da Alice). Num video inteiro (a moldura) o modo
        # "good" levaria horas.
        q_av1 = "4" if qualidade == "minima" else str(crf_av1(op.get("crf", 14)))
        args = ["-c:v", "libaom-av1", "-usage", "realtime", "-cpu-used", str(AV1_VELOCIDADE_SEM_PERDA), "-crf", q_av1,
                "-b:v", "0"] + comum
        return "libaom-av1", args
    if v.codec == "vp9":
        # libvpx-vp9 (1.4). O perfil sai do pix_fmt da base (0: 8 bits 4:2:0; 2: 10 bits 4:2:0; 1 e 3: 4:4:4); as
        # cores vao no cabecalho de cada quadro-chave. Cada bloco comeca num quadro-chave e termina noutro: o
        # quadro-chave do VP9 renova as 8 referencias, entao o bloco entra e a base volta sem depender de nada de
        # antes (nao ha cabecalho de sequencia para trocar, como no AV1, nem SPS/PPS, como no H.264).
        comum = ["-g", str(gop), "-row-mt", "1", "-pix_fmt", v.pix_fmt or "yuv420p"] + cores
        if qualidade == "sem_perda":
            args = ["-c:v", "libvpx-vp9", "-lossless", "1", "-deadline", "realtime",
                    "-cpu-used", str(VP9_VELOCIDADE_SEM_PERDA)] + comum
            return "libvpx-vp9", args
        q_vp9 = "4" if qualidade == "minima" else str(crf_av1(op.get("crf", 14)))
        args = ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", str(VP9_VELOCIDADE_CRF), "-crf", q_vp9,
                "-b:v", "0"] + comum
        return "libvpx-vp9", args
    if v.codec == "mpeg2video":
        # mpeg2video do proprio FFmpeg (1.5). Cada bloco e um GOP fechado so de quadros I e P (sem B: nada depende
        # do que vem antes ou depois dele) que comeca com o cabecalho de sequencia; a copia da base volta num quadro I
        # com o cabecalho de sequencia dela (as matrizes de quantizacao voltam a ser as da base), aprovado no
        # pre-teste. Entrelacado como a base: DCT e movimento por campo (+ilme+ildct), varredura alternada; a ordem
        # dos campos vai no filtro (setfield, no comando_bloco: o -top saiu do FFmpeg 8). A proporcao da tela sai do
        # SAR (setsar no grafo).
        flags = "+cgop" + ("+ilme+ildct" if v.entrelacado else "")
        q_m = str(QP_MPEG2_SEM_PERDA) if qualidade in ("sem_perda", "minima") else "2"
        args = ["-c:v", "mpeg2video", "-q:v", q_m, "-qmin", q_m, "-qmax", q_m, "-g", str(gop), "-bf", "0",
                "-flags", flags, "-sc_threshold", "1000000000"] + opcoes_mpeg2(getattr(projeto, "ferr", None))
        if v.entrelacado:
            # a marca de campos do MKV igual a da base (o mpeg2video marcaria "tb" no arquivo, e o MKV final leva a
            # marca da primeira parte)
            args += ["-alternate_scan", "1", "-field_order",
                     v.ordem_campos if v.ordem_campos in ("tt", "bb", "tb", "bt") else "tt"]
        args += ["-pix_fmt", v.pix_fmt if (v.pix_fmt or "").startswith(("yuv420p", "yuv422p")) else "yuv420p"]
        return "mpeg2video", args + cores
    raise core.ErroFanEdit(_t("O vídeo da base é %s. O EternalFanEdit só consegue emendar bases H.264 (AVC) e HEVC "
                           "(H.265), os formatos de quase todos os Blu-ray e UHD, AV1 e VP9 (vídeos do YouTube, "
                           "WebM) e MPEG-2 (TV, DVD).") % v.codec.upper())


_SPS = {}


def id_sps_base(projeto):
    """Numero do SPS que a base usa (para o bloco usar outro). Le o CodecPrivate (avcC) com o ffprobe."""
    f = projeto.filme
    chave = f.caminho
    if chave in _SPS:
        return _SPS[chave]
    sps_id = 0
    try:
        p = subprocess.run([getattr(getattr(projeto, "ferr", None), "ffprobe", "ffprobe"), "-v", "error",
                            "-select_streams", "v:%d" % f.video.pos, "-show_streams", "-show_data", "-of", "json",
                            f.caminho], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                           creationflags=core.CRIAR_SEM_JANELA, timeout=60)
        j = json.loads(core._texto(p.stdout) or "{}")
        hexa = ""
        for s in j.get("streams", []):
            texto = s.get("extradata", "") or ""
            for linha in texto.splitlines():
                m = re.match(r"^[0-9a-f]{8}:\s*((?:[0-9a-f]{4}\s?){1,8})", linha.strip())
                if m:
                    hexa += m.group(1).replace(" ", "")
        dados = bytes.fromhex(hexa) if hexa else b""
        if len(dados) > 8 and dados[0] == 1:
            n_sps = dados[5] & 0x1F
            i = 6
            ids = []
            for _ in range(n_sps):
                tam = struct.unpack(">H", dados[i:i + 2])[0]
                nal = _sem_emulacao(dados[i + 2:i + 2 + tam])
                ids.append(_ue_depois(nal[1:], 24))
                i += 2 + tam
            if ids:
                sps_id = max(x for x in ids if x is not None) if any(x is not None for x in ids) else 0
    except Exception:
        sps_id = 0
    _SPS[chave] = sps_id
    return sps_id


def _sem_emulacao(b):
    return b.replace(b"\x00\x00\x03", b"\x00\x00")


def _ue_depois(b, pular_bits):
    """Le um ue(v) de exp-Golomb depois de pular alguns bits."""
    bits = "".join("{0:08b}".format(x) for x in b[:16])[pular_bits:]
    z = 0
    while z < len(bits) and bits[z] == "0":
        z += 1
    if 2 * z + 1 > len(bits):
        return None
    return int(bits[z:2 * z + 1], 2) - 1


def bsf_parametros(codec):
    """
    Filtros de pacote que poem os conjuntos de parametros dentro de cada quadro-chave (formato Annex B). AV1: nenhum
    (o cabecalho de sequencia ja vem dentro dos quadros-chave; um quadro-chave sem ele nao e marcado como "IDR" e so
    serve de volta se passar no pre-teste). VP9: nenhum (o quadro-chave traz tudo).
    """
    if codec in ("av1", "vp9", "mpeg2video", "mpeg1video"):
        # MPEG-2: o cabecalho de sequencia ja vem antes de cada GOP (TV, DVD e o proprio FFmpeg fazem assim); uma
        # volta num quadro I sem ele nao passa no pre-teste
        return ""
    return ("h264_mp4toannexb" if codec == "h264" else "hevc_mp4toannexb") + ",dump_extra=freq=keyframe"


# ============================================================ plano do video
class Planejador:
    def __init__(self, ferr, projeto, tmp, msg=None, cancelar=None):
        self.ferr = ferr
        self.p = projeto
        self.p.ferr = ferr
        self.tmp = tmp
        self.msg = msg or (lambda m: None)
        self.cancelar = cancelar
        self.ind = IndiceBase(ferr, projeto, cancelar)
        self.pre = {}                    # quadro-chave -> passou no pre-teste?
        self._idr = None
        self.v = projeto.filme.video

    # ---------- pre-teste
    def _clipe_idr(self):
        if self._idr:
            return self._idr
        cod, args = parametros_codificador(self.p)
        v = self.v
        saida = os.path.join(self.tmp, "preteste_idr.mkv")
        # 1.5: o quadro com a mesma proporcao de pixel (e a ordem dos campos) que os blocos de verdade: no MPEG-2,
        # outra proporcao no cabecalho de sequencia faz o decodificador recomecar e perder o quadro do bloco, e o
        # pre-teste recusaria todas as voltas
        filtro = ["-vf", "setsar=%s" % imagem._sar_texto(v.sar)]
        if v.codec in ("mpeg2video", "mpeg1video") and v.entrelacado:
            filtro[1] += ",setfield=%s" % ("bff" if v.ordem_campos in ("bb", "bt") else "tff")
        core.ffmpeg_ou_erro(self.ferr, ["-v", "error", "-f", "lavfi", "-i",
                                        "color=c=gray:s=%dx%d:r=%s" % (v.largura, v.altura, _fps_txt(v.fps)),
                                        "-frames:v", "1"] + filtro + args + ["-an", "-f", "matroska", saida],
                            self.cancelar, explicacao=_t("Não consegui preparar o pré-teste (codificador %s)") % cod)
        self._idr = saida
        return saida

    def md5_base(self, i0, i1):
        """MD5 de cada quadro [i0, i1) da base, decodificando desde antes (estado verdadeiro do decodificador)."""
        chaves = self.ind.chaves(max(0, i0 - 400), i0)
        antes = [k for k in chaves if k <= i0]
        ini = antes[-3] if len(antes) >= 3 else (antes[0] if antes else 0)
        t_ini = float(self.p.tempo_base(ini)) - 0.5 / float(self.v.fps)
        n = i1 - ini + 2
        return md5_quadros(self.ferr, self.p.filme.caminho, self.v.pos, t_ini, n, self.p.quadro_base, i0, i1,
                           self.cancelar)

    def pre_teste(self, k):
        if k in self.pre:
            return self.pre[k]
        if k == 0:
            self.pre[k] = True
            return True
        seg = [x for x in self.ind.chaves(k + 1, k + 400) if x > k][:GOP_PRE_TESTE]
        if seg:
            fim = seg[-1] - self.ind.q(seg[-1]).iniciais
        else:
            fim = min(self.ind.total, k + 72)
        if fim - k < 2:
            self.pre[k] = False
            return False
        self._clipe_idr()                                 # preteste_idr.mkv (feito uma vez so)
        run = os.path.join(self.tmp, "preteste_copia.mkv")
        copiar_base(self.ferr, self.p, k, fim, run, True, self.cancelar)
        lista = os.path.join(self.tmp, "preteste.txt")
        fps = self.p.fps()
        escrever_lista(lista, [("preteste_idr.mkv", 1, fps), ("preteste_copia.mkv", fim - k, fps)])
        junto = os.path.join(self.tmp, "preteste_junto.mkv")
        core.ffmpeg_ou_erro(self.ferr, ["-v", "error", "-f", "concat", "-safe", "0", "-i", lista, "-map", "0:v",
                                        "-c", "copy", "-f", "matroska", junto], self.cancelar,
                            explicacao=_t("Falhou o pré-teste da emenda"))
        obtido = md5_lista(self.ferr, junto, self.cancelar)[1:]
        esperado = self.md5_base(k, fim)
        ok = len(obtido) >= len(esperado) and esperado and obtido[:len(esperado)] == esperado
        self.pre[k] = bool(ok)
        return self.pre[k]

    # ---------- onde a copia pode parar e voltar
    def fim_copia(self, i1, minimo):
        """
        A copia que mostra os quadros ate i1 (exclusivo) para logo antes de um quadro-chave K <= i1 (sem os quadros
        iniciais de K, que dependem dele). Devolve o fim da copia (exclusivo) ou None.
        """
        chaves = self.ind.chaves(max(minimo, i1 - 1200), i1)
        for k in reversed(chaves):
            if k > i1 or not self.ind.q(k).limpo:
                continue
            fim = k - self.ind.q(k).iniciais
            if fim > minimo:
                return fim
        return None

    def inicio_copia(self, i0, depois_de_bloco, maximo, permitir_igual=True):
        """
        Primeiro quadro-chave K >= i0 em que a copia pode recomecar: limpo e aprovado no pre-teste (ou IDR).
        Devolve K ou None (nao ha ate `maximo`).
        """
        fps = float(self.p.fps())
        alcance = int(ALCANCE_VOLTA_S * fps)
        lim = min(maximo, i0 + int(LIMITE_PONTE_S * fps))
        a = i0
        while a < lim:
            b = min(lim, a + alcance)
            for k in self.ind.chaves(a, b):
                if k < i0 or (k == i0 and not permitir_igual):
                    continue
                q = self.ind.q(k)
                if not q.limpo:
                    continue
                if not depois_de_bloco and q.iniciais == 0:
                    return k
                if q.idr and q.iniciais == 0:
                    return k
                if self.pre_teste(k):
                    return k
            a = b + 1
        return None

    # ---------- plano
    def planejar(self):
        p = self.p
        pos = p.posicoes()
        partes = []
        plano = Plano(partes=partes, total=sum(n for _, _, n in pos))

        def bloco_atual():
            if not partes or partes[-1].tipo != "bloco":
                partes.append(Parte(tipo="bloco"))
            return partes[-1]
        for idx, (s, q0, n) in enumerate(pos):
            if self.cancelar is not None and self.cancelar.is_set():
                raise core.Cancelado()
            if s.tipo == "fonte":
                bloco_atual().pecas.append(PecaFonte(seg=s, n=n, fundo=fundo_da_base(s, n)))
                plano.recodificados_cenas += n
                continue
            i0, i1 = int(s.ini), int(s.fim)
            ant = pos[idx - 1][0] if idx > 0 else None
            prox = pos[idx + 1][0] if idx + 1 < len(pos) else None
            # pedacos continuos da base ja foram juntados pelo projeto; aqui ant/prox sao sempre outra coisa
            primeiro = ant is None
            ultimo = prox is None
            # onde a copia comeca
            if primeiro and (i0 == 0 or (self._chave_limpa(i0))):
                k0 = i0
            else:
                depois_de_bloco = True
                permitir = not (partes and partes[-1].tipo == "copia")
                k0 = self.inicio_copia(i0, depois_de_bloco, i1, permitir_igual=permitir or primeiro)
            # onde a copia termina
            if ultimo and i1 >= self.ind.total - 1:
                k1 = i1
            elif k0 is not None:
                k1 = self.fim_copia(i1, k0)
            else:
                k1 = None
            if k0 is None or k1 is None or k1 - k0 < 2:
                # pedaco curto (ou sem ponto de volta): tudo recodificado
                bloco_atual().pecas.append(PecaBase(i0, i1))
                plano.recodificados_base += i1 - i0
                if k0 is None and i1 - i0 > 10 * float(p.fps()):
                    plano.avisos.append(_t("A base não tem um quadro-chave que sirva entre %s e %s: esse trecho foi "
                                        "recodificado inteiro.") % (core.fmt_tempo(p.tempo_base(i0)),
                                                                   core.fmt_tempo(p.tempo_base(i1))))
                continue
            if k0 > i0:
                bloco_atual().pecas.append(PecaBase(i0, k0))
                plano.recodificados_base += k0 - i0
            if not primeiro or k0 > i0:
                q = self.ind.q(k0)
                plano.voltas.append((k0, "IDR" if (q and q.idr) else (_t("fechado") if q and q.iniciais == 0 else _t("aberto")),
                                     k0 - i0))
            partes.append(Parte(tipo="copia", a=k0, b=k1))
            if k1 < i1:
                bloco_atual().pecas.append(PecaBase(k1, i1))
                plano.recodificados_base += i1 - k1
        q = 0
        for pt in partes:
            pt.q0 = q
            q += pt.n
        return plano

    def _chave_limpa(self, i):
        self.ind.chaves(max(0, i - 2), i + 2)
        qq = self.ind.q(i)
        return qq is not None and qq.chave and qq.limpo


def _fps_txt(fps):
    fps = Fraction(fps)
    return "%d/%d" % (fps.numerator, fps.denominator)


# ============================================================ comandos de video
def copiar_base(ferr, projeto, a, b, saida, parametros, cancelar=None):
    """Copia os pacotes que mostram os quadros [a, b) da base (sem recodificar), comecando no tempo 0."""
    v = projeto.filme.video
    meia = Fraction(1, 2) / v.fps
    t_a = projeto.tempo_base(a)
    lo = t_a - meia
    hi = projeto.tempo_base(b - 1) + meia
    bsf = "noise=drop=not(between(pts*tb\\,%s\\,%s))" % (core.dec(lo, 9), core.dec(hi, 9))
    if parametros and bsf_parametros(v.codec):
        bsf += "," + bsf_parametros(v.codec)
    cmd = ["-v", "error", "-nostats", "-copyts", "-seek_timestamp", "1"]
    if float(t_a) > 3:
        cmd += ["-ss", core.dec(float(t_a) - 3)]
    cmd += ["-i", projeto.filme.caminho, "-map", "0:%d" % v.idx, "-c", "copy", "-copyinkf", "-bsf:v", bsf,
            "-to", core.dec(float(hi) + 3), "-output_ts_offset", core.dec(-t_a, 9), "-avoid_negative_ts", "disabled",
            "-map_metadata", "-1", "-map_chapters", "-1", "-f", "matroska", saida]
    core.ffmpeg_ou_erro(ferr, cmd, cancelar, explicacao=_t("Falhou a cópia sem perda da base"))


ATRASO_MAXIMO = 16      # quadros de reordenacao (quadros B) que uma parte pode ter: H.264/HEVC usam bem menos


def bsf_dts_crescente(fps):
    """
    Filtro de pacotes que refaz o horario de DECODIFICACAO (dts) de cada pacote de video da juncao: o N-esimo pacote
    ganha o horario do N-esimo quadro menos ATRASO_MAXIMO quadros. Os quadros sao seguidos (fps constante) e um
    pacote nunca aparece mais de ATRASO_MAXIMO quadros antes de ser exibido, entao o dts sempre cresce e nunca
    passa do pts. O Matroska nem guarda o dts: so a ordem dos pacotes e os pts (intocados).
    """
    # pts=PTS explicito: com so o dts, o setts aplica a mesma expressao nos dois
    return "setts=pts=PTS:dts=STARTPTS+(N-%d)/(TB*%s)" % (ATRASO_MAXIMO, core.dec(Fraction(fps), 9))


def escrever_lista(caminho, itens):
    """Lista do demuxer concat: [(nome_do_arquivo_na_mesma_pasta, quadros, fps)]."""
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write("ffconcat version 1.0\n")
        for nome, n, fps in itens:
            f.write("file '%s'\nduration %s\n" % (nome.replace("'", "'\\''"), core.dec(Fraction(n) / fps, 9)))


def md5_lista(ferr, caminho, cancelar=None, extra=()):
    rc, saida, err = core.rodar_texto([ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"] + list(extra) +
                                      ["-i", caminho, "-map", "0:v:0", "-f", "framemd5", "-"], cancelar)
    return [l.split(",")[-1].strip() for l in saida.splitlines() if l and not l.startswith("#")]


def md5_por_tempo(ferr, caminho, pos_video, t_ini, n_max, cancelar=None):
    """{horario_s: md5} dos quadros decodificados a partir de t_ini (horarios reais do arquivo, -copyts)."""
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-copyts", "-seek_timestamp", "1", "-ss",
           core.dec(max(0.0, t_ini)), "-i", caminho, "-map", "0:v:%d" % pos_video, "-frames:v", str(int(n_max)),
           "-enc_time_base", core.tb_demux(ferr), "-f", "framemd5", "-"]
    rc, saida, err = core.rodar_texto(cmd, cancelar)
    if rc != 0 and "," not in saida:
        # nenhum quadro: e erro do FFmpeg (opcao recusada, arquivo ilegivel), nao "quadros diferentes"
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        raise core.ErroFanEdit(_t("O FFmpeg não conseguiu decodificar %s para conferir os quadros:\n%s") % (
            os.path.basename(caminho), (err or "").strip()[-600:]))
    tb = Fraction(1, 1000)
    res = {}
    for l in saida.splitlines():
        if l.startswith("#tb"):
            m = re.search(r"(\d+)/(\d+)", l)
            if m:
                tb = Fraction(int(m.group(1)), int(m.group(2)))
            continue
        if not l or l.startswith("#"):
            continue
        c = [x.strip() for x in l.split(",")]
        try:
            res[float(Fraction(int(c[2])) * tb)] = c[-1]
        except (ValueError, IndexError):
            continue
    return res


def md5_quadros(ferr, caminho, pos_video, t_ini, n_max, indice_de_tempo, i0, i1, cancelar=None):
    """MD5 dos quadros com indice [i0, i1) (o indice sai do horario: indice_de_tempo(s))."""
    porq = {}
    for t, h in md5_por_tempo(ferr, caminho, pos_video, t_ini, n_max, cancelar).items():
        porq[indice_de_tempo(t)] = h
    return [porq.get(i) for i in range(i0, i1)]


def filtro_peca_fonte(projeto, peca, ferr, previa=False, ampliar=1.0):
    """
    (argumentos de entrada, filtros, fonte, compor) de uma cena da fonte para entrar num bloco: entrelacamento,
    velocidade, enquadramento, cores, numero exato de quadros. O comando usa -copyts: os horarios sao os do arquivo
    da fonte. `ampliar` (so na previa): monta numa tela `ampliar` vezes maior que a da base (imagem.tela_ampliada).
    compor: num pedaco "por cima" cuja imagem (igualada a da base) nao cobre a tela da base, a fonte sai
    transparente fora da area util dela e quem chama poe a base por baixo: {"fundo": quadro da base, "tela": base_v
    da tela, "base_ativa": area ativa na tela}. None = a imagem da fonte cobre tudo (ou nao da para compor: base HDR).
    """
    s = peca.seg
    fonte_obj = projeto.fonte(s.fonte)
    if fonte_obj is None:
        raise core.ErroFanEdit(_t("A fonte da cena \"%s\" não está no projeto.") % (s.nome or s.id))
    if not os.path.isfile(fonte_obj.caminho):
        raise core.ErroFanEdit(_t("O arquivo da fonte não existe mais:\n%s") % fonte_obj.caminho)
    fonte = core.sondar(fonte_obj.caminho, ferr)
    base_v = projeto.filme.video
    an = fonte_obj.analise or {}
    r = core.velocidade_segmento(projeto, s)
    entrel = s.entrelacamento if s.entrelacamento and s.entrelacamento != "auto" else an.get("entrelacamento",
                                                                                           "progressivo")
    enq = enquadramento_do_segmento(projeto, s, fonte, ferr)
    base_ativa = enq.get("base_ativa") or [0, 0, base_v.largura, base_v.altura]
    pre = 1.5 if entrel in ("ivtc", "desentrelacar") else 0.3
    t_ini = max(0.0, float(s.ini) - pre)
    entrada = ["-seek_timestamp", "1", "-ss", core.dec(t_ini), "-i", fonte_obj.caminho]
    fps = projeto.fps()
    meio_q = 0.5 / float(fps)
    filtros = []
    f_ent = imagem.filtro_entrelacamento(entrel, fonte.video)
    if f_ent:
        filtros.append(f_ent)
    if getattr(s, "reverso", False):
        # 1.7: de tras para frente. Os quadros de ini ate o de fim (inclusive) na ordem contraria. O reverse
        # devolve os mesmos horarios em ordem crescente com as imagens trocadas (a do horario p e a de
        # P0 + P1 - p): contado do primeiro horario (PTS-STARTPTS), o horario 0 mostra a imagem de fim, e assim por
        # diante, pelos horarios de verdade (com IVTC, o decimate tira quadros e os horarios continuam certos)
        fps_f = float(fonte.video.fps or fps)
        filtros.append("trim=start=%s:end=%s" % (core.dec(float(s.ini) - 1.0 / fps_f, 6),
                                                 core.dec(float(s.fim) + 0.5 / fps_f, 6)))
        filtros.append("reverse")
        filtros.append("setpts=(PTS-STARTPTS)*%s" % core.dec(r, 9))
    else:
        # horario 0 = o quadro da fonte em s.ini; a velocidade estica (PAL 25 -> 23,976: quadro a quadro)
        filtros.append("setpts=(PTS*TB-%s)*%s/TB" % (core.dec(s.ini, 6), core.dec(r, 9)))
    filtros.append("trim=start=%s" % core.dec(-meio_q, 6))
    filtros.append("setpts=PTS-STARTPTS")
    filtros.append("fps=%s:round=near" % _fps_txt(fps))
    tela_v = base_v
    fundo = getattr(peca, "fundo", None)
    compor = None
    if fundo is not None and not base_v.hdr() and not imagem.cobre(enq, fonte.video, base_ativa):
        compor = {"fundo": int(fundo)}
    if previa:
        enq, tela_v, base_ativa = imagem.tela_ampliada(enq, base_v, base_ativa, ampliar)
    filtros.append(imagem.filtro_enquadramento(enq, fonte.video, tela_v, base_ativa,
                                               flags="bicubic" if previa else "lanczos",
                                               transparente=compor is not None))
    if compor is not None:
        compor.update(tela=tela_v, base_ativa=list(base_ativa))
    elif base_v.hdr() and not fonte.video.hdr():
        filtros.append(imagem.filtro_sdr_para_hdr(base_v))
    elif getattr(fonte_obj, "ajuste_imagem", None):
        # 1.8: a base no formato da fonte, com as cores e a nitidez aproximadas das da fonte (EternalFanEdit_cores)
        f_aj = cores.filtro_ajuste(fonte_obj.ajuste_imagem, imagem.matriz_de_saida(base_v), base_v.dez_bits(),
                                   getattr(fonte_obj, "igualar_base", "cores_nitidez"))
        if f_aj:
            filtros.append(f_aj)
    filtros.append("tpad=stop_mode=clone:stop_duration=2")
    filtros.append("trim=end_frame=%d" % peca.n)
    filtros.append("setpts=N/(%s*TB)" % core.dec(fps, 9))
    return entrada, filtros, fonte, compor


def igualar_imagem(projeto, s):
    """A cena usa a imagem igualada a da base (Fonte.igualar, o padrao)?"""
    fo = projeto.fonte(s.fonte) if s.tipo == "fonte" else None
    return fo is None or getattr(fo, "igualar", True)


def enquadramento_automatico_da_fonte(fo):
    """
    O enquadramento automatico de uma fonte: com "igualar a imagem a da base" (o padrao), o da analise (ajustado
    pelos quadros da base: a imagem da fonte com a mesma proporcao e a mesma posicao da imagem da base, sem pulo nas
    emendas); sem igualar, o da proporcao da propria fonte (pixels quadrados, preenchendo a area da base).
    """
    an = (fo.analise or {}) if fo else {}
    if fo is not None and not getattr(fo, "igualar", True) and an.get("enquadramento_proprio"):
        return an["enquadramento_proprio"]
    return an.get("enquadramento")


def enquadramento_do_segmento(projeto, s, fonte, ferr):
    """
    O enquadramento que vale para a cena:
      manual                       : o da pessoa;
      preencher / encaixar         : a area util da cena (ou da fonte), com o pixel corrigido, sem distorcer
                                     (EternalFanEdit_aspecto); esticar: a area util esticada ate a da base;
      automatico                   : o da fonte (enquadramento_automatico_da_fonte: igualado a imagem da base, ou a
                                     proporcao da propria fonte); uma cena com OUTRO enquadramento que o resto da
                                     fonte (outras barras), medido com confianca, ganha o dela. Se a medida da cena
                                     for incerta (escura, em fade), fica o da fonte (e o inspetor oferece o Manual).
                                     Uma cena inserida ganha o zoom minimo que cobre a area da base quando falta um
                                     pouquinho de imagem numa borda (ate 4%); num pedaco "por cima" a base aparece por
                                     baixo (PecaFonte.fundo), sem zoom: a imagem fica igual a da base dos dois lados.
    Sem "igualar", uma cena que herdou da fonte o pixel medido pela imagem da base volta para o pixel da propria
    fonte; uma cena com pixel proprio (medido nela, outro que o do resto da fonte) fica com o dela.
    """
    base_v = projeto.filme.video
    fo = projeto.fonte(s.fonte)
    an = (fo.analise or {}) if fo else {}
    igualar = igualar_imagem(projeto, s)
    auto = enquadramento_automatico_da_fonte(fo)
    e = s.enquadramento
    ba = (auto or {}).get("base_ativa") or [0, 0, base_v.largura, base_v.altura]
    asp_fonte = aspecto.Aspecto.de_json((an.get("aspecto") if igualar else an.get("aspecto_proprio")) or
                                        an.get("aspecto"))
    asp_cena = aspecto.do_segmento(projeto, s)
    if not igualar and asp_cena is not None and asp_cena.confirmado:
        asp_cena = aspecto.com_pixel_de(asp_cena, asp_fonte)
    confiavel = asp_cena if (asp_cena is not None and not asp_cena.incerto) else asp_fonte
    if e and e.get("modo") in ("preencher", "encaixar") and confiavel is not None:
        t = aspecto.transformacao_corrigida(confiavel, base_v, ba, fonte.video, e["modo"])
        t["modo"] = e["modo"]
        return t
    if e and e.get("modo") in ("preencher", "encaixar", "esticar"):
        fa = (confiavel.area if confiavel is not None else None) or (auto or {}).get("fonte_ativa") or \
            [0, 0, fonte.video.largura, fonte.video.altura]
        t = imagem.transformacao(base_v, ba, fonte.video, fa, e["modo"])
        t.update(base_ativa=ba, fonte_ativa=list(fa), modo=e["modo"])
        return t
    if e and e.get("modo") == "manual":
        return dict(e)
    if (asp_cena is not None and not asp_cena.incerto and not s.por_cima() and
            aspecto.difere_da_fonte(asp_cena, asp_fonte)):
        t = aspecto.transformacao_corrigida(asp_cena, base_v, ba, fonte.video, "preencher")
        t["metodo"] = "aspecto da cena"
        return t
    if auto:
        t = dict(auto)
        zoom = float(t.get("zoom_cobrir") or 1.0)
        if zoom > 1.0 and not s.por_cima():
            t = aspecto.aplicar_zoom(t, zoom, ba)
        return t
    ba = [0, 0, base_v.largura, base_v.altura]
    fa = [0, 0, fonte.video.largura, fonte.video.altura]
    t = imagem.transformacao(base_v, ba, fonte.video, fa, "encaixar")
    t.update(base_ativa=ba, fonte_ativa=fa, modo="auto")
    return t


def tamanho_previa(v, largura, tela=None):
    """(largura, altura) da imagem da previa: `largura` e a altura proporcional, par (a mesma conta nas pecas)."""
    w, h = tela if tela else (v.largura, v.altura)
    return int(largura), max(2, int(round(float(h) * largura / float(w) / 2.0)) * 2)


def _entrada_no_tempo(t, caminho):
    """
    1.7 (armadilha 22): entrada de um comando com -copyts que vai escolher os quadros pelo horario (trim=start=t,
    horario do arquivo). Com -copyts, o FFmpeg soma o comeco do arquivo ao -ss (mesmo com -seek_timestamp 1): num
    arquivo que comeca em 0,067 s, "-ss 28,5" descartava os quadros ate 28,567 e a ponte saia 2 quadros adiantada.
    Aqui o -ss e so para chegar perto (1 s antes); quem escolhe o quadro e o trim.
    """
    return ["-seek_timestamp", "1", "-ss", core.dec(max(0.0, t - 1.0)), "-i", caminho]


# ============================================================ troca suave (1.8)
def _mistura_da_peca(pc):
    """
    A troca suave de uma peca da fonte: {"ini", "fim", "desde", "n"} (quadros da rampa no comeco/fim do PEDACO
    inteiro; a peca comeca "desde" quadros depois do comeco dele, que tem "n" quadros) + "fonte"/"t" (o que fica por
    baixo vem de outra fonte) ou None. So com algo por baixo: os quadros da base que o pedaco substitui (pc.fundo) ou
    a outra fonte.
    """
    m = getattr(pc.seg, "mistura", None)
    if not m or not (int(m.get("ini", 0)) or int(m.get("fim", 0))):
        return None
    if not m.get("fonte") and pc.fundo is None:
        return None
    d = dict(m)
    d["desde"] = int(m.get("desde", 0))
    d["n"] = int(m.get("n", pc.n))
    k1 = max(0, min(pc.n, int(d.get("ini", 0)) - d["desde"]))                 # quadros da rampa de entrada
    k2 = max(k1, min(pc.n, d["n"] - int(d.get("fim", 0)) - d["desde"]))      # onde comeca a rampa de saida
    if k1 == 0 and k2 >= pc.n:
        return None                                                            # este pedaco nao tem rampa
    d["k1"], d["k2"] = k1, k2
    return d


def mistura_recortada(s, desde, n_total):
    """A troca suave de um pedaco recortado de `s` (que tem n_total quadros) a partir do quadro `desde`."""
    m = getattr(s, "mistura", None)
    if not m:
        return None
    d = dict(m)
    d["desde"] = int(m.get("desde", 0)) + int(desde)
    d["n"] = int(m.get("n", n_total))
    if d.get("fonte"):
        d["t"] = float(m.get("t", 0.0))            # o tempo do que fica por baixo e o do pedaco INTEIRO (+ desde)
    return d


def _fundo_da_mistura(ferr, projeto, pc, mist, previa, ampliar, tela):
    """(entrada, filtros) do que fica por baixo durante a troca suave: o mesmo momento, na mesma tela."""
    fps = projeto.fps()
    if mist.get("fonte"):
        t = float(mist.get("t", 0.0)) + float(Fraction(mist["desde"]) / fps)
        seg = core.Segmento(tipo="fonte", ini=t, fim=t + float(Fraction(pc.n) / fps), fonte=mist["fonte"],
                            nome=_t("(por baixo)"))
        ent, cad, fonte, compor = filtro_peca_fonte(projeto, PecaFonte(seg=seg, n=pc.n), ferr, previa=previa,
                                                    ampliar=ampliar)
        return ent, cad
    v = projeto.filme.video
    t = float(projeto.tempo_base(pc.fundo)) - 0.5 / float(fps)
    cad = ["trim=start=%s" % core.dec(t, 6), "trim=end_frame=%d" % pc.n, "setpts=N/(%s*TB)" % core.dec(fps, 9)]
    if tela:
        cad.append("scale=%d:%d:flags=bicubic" % tela)
    cad.append("setsar=%s" % imagem._sar_texto(v.sar))
    return _entrada_no_tempo(t, projeto.filme.caminho), cad


def _alfa_mistura(x):
    """Quanto da cena aparece (0..1), pela posicao x na rampa: curva suave (smoothstep), sem tranco nas pontas."""
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def _grafo_mistura(cena, baixo, saida, n, mist, fps):
    """
    A cena [cena] com a troca suave: nos quadros da rampa de entrada ela aparece aos poucos sobre [baixo] (o mesmo
    momento, na imagem de baixo); nos da rampa de saida, some aos poucos. O meio passa direto, sem conta nenhuma.
    Cada quadro da rampa tem o seu proprio blend com a opacidade FIXA (all_mode=normal:all_opacity): nada depende do
    N nem do T do blend, que mudam de versao para versao do FFmpeg (no 6.1 o N comeca em 1; com -copyts o T do blend
    nao e o horario do quadro). O quadro e escolhido pelo trim (start_frame/end_frame), que conta os quadros que
    chegam, igual em todas as versoes.
    """
    k1, k2 = mist["k1"], mist["k2"]
    ki, kf = max(1, int(mist.get("ini", 0))), max(1, int(mist.get("fim", 0)))
    d, nt = mist["desde"], mist["n"]
    fr = core.dec(fps, 9)
    trechos = []                                   # (de, ate, opacidade da cena ou None = so a cena)
    for j in range(0, k1):
        trechos.append((j, j + 1, _alfa_mistura((d + j + 1) / float(ki + 1))))
    if k2 > k1:
        trechos.append((k1, k2, None))
    for j in range(k2, n):
        trechos.append((j, j + 1, _alfa_mistura((nt - d - j) / float(kf + 1))))
    g = ["[%s]setpts=N/(%s*TB),split=%d%s" % (cena, fr, len(trechos), "".join("[%s_%d]" % (cena, j)
                                                                         for j in range(len(trechos))))]
    precisa_baixo = [j for j, t in enumerate(trechos) if t[2] is not None]
    g.append("[%s]setpts=N/(%s*TB),split=%d%s" % (baixo, fr, len(precisa_baixo),
                                                  "".join("[%s_%d]" % (baixo, j) for j in precisa_baixo)))
    saidas = []
    for j, (a, b, al) in enumerate(trechos):
        corte = "trim=start_frame=%d:end_frame=%d,setpts=N/(%s*TB)" % (a, b, fr)
        if al is None:
            g.append("[%s_%d]%s[%s_s%d]" % (cena, j, corte, cena, j))
        else:
            g.append("[%s_%d]%s[%s_a%d]" % (cena, j, corte, cena, j))
            g.append("[%s_%d]%s[%s_b%d]" % (baixo, j, corte, baixo, j))
            g.append("[%s_a%d][%s_b%d]blend=all_mode=normal:all_opacity=%.6f:eof_action=repeat:shortest=0:repeatlast=1[%s_s%d]"
                     % (cena, j, baixo, j, al, cena, j))
        saidas.append("[%s_s%d]" % (cena, j))
    g.append("%sconcat=n=%d:v=1:a=0[%s]" % ("".join(saidas), len(saidas), saida))
    return ";".join(g)


def comando_bloco(ferr, projeto, parte, saida, previa=False, largura=None, preset_previa=None, crus=None):
    """
    Comando do FFmpeg que recodifica um bloco (pontes da base + cenas), terminando num quadro IDR.
    crus="<pix_fmt>": o mesmo grafo de filtros, mas em vez de codificar solta cada quadro calculado, cru, nesse
    formato (rawvideo): e com isso que o bloco gravado e conferido (conferir_bloco).
    """
    v = projeto.filme.video
    fps = projeto.fps()
    entradas, rotulos, filtros = [], [], []
    n_total = 0
    # previa de uma base pequena (VHS 240p) numa janela maior: tudo e montado numa tela do tamanho da previa, para
    # uma fonte melhor que a base nao passar pelo tamanho da base. O arquivo final nao tem nada disso.
    k = largura / float(v.largura) if (previa and largura) else 1.0
    tela = imagem.tamanho_tela(v, k)
    for i, pc in enumerate(parte.pecas):
        if isinstance(pc, PecaBase):
            t = float(projeto.tempo_base(pc.a)) - 0.5 / float(fps)
            entradas += _entrada_no_tempo(t, projeto.filme.caminho)
            idx = len([x for x in entradas if x == "-i"]) - 1
            # 1.7 (armadilha 22): o primeiro quadro e escolhido pelo HORARIO (trim=start), nao pelo pulo do -ss
            cad = ["trim=start=%s" % core.dec(t, 6), "trim=end_frame=%d" % pc.n, "setpts=PTS-STARTPTS"]
            if tela:
                cad.append("scale=%d:%d:flags=bicubic" % tela)
            filtros.append("[%d:%d]%s,setsar=%s,format=%s[p%d]" % (idx, v.idx, ",".join(cad), imagem._sar_texto(v.sar),
                                                                     v.pix_fmt or "yuv420p", i))
        else:
            ent, cad, fonte, compor = filtro_peca_fonte(projeto, pc, ferr, previa=previa, ampliar=k if tela else 1.0)
            entradas += ent
            idx = len([x for x in entradas if x == "-i"]) - 1
            # 1.8: com troca suave, a cena sai em [c<i>] e a mistura com o que fica por baixo da [p<i>]
            mist = _mistura_da_peca(pc)
            rot = ("c%d" if mist else "p%d") % i
            if compor is None:
                filtros.append("[%d:%d]%s,format=%s[%s]" % (idx, fonte.video.idx, ",".join(cad),
                                                           v.pix_fmt or "yuv420p", rot))
            else:
                # pedaco "por cima" que nao cobre a tela: a base (os mesmos quadros) por baixo, a fonte por cima
                filtros.append("[%d:%d]%s[g%d]" % (idx, fonte.video.idx, ",".join(cad), i))
                t = float(projeto.tempo_base(compor["fundo"])) - 0.5 / float(fps)
                entradas += _entrada_no_tempo(t, projeto.filme.caminho)
                idx_b = len([x for x in entradas if x == "-i"]) - 1
                cad_b = ["trim=start=%s" % core.dec(t, 6), "trim=end_frame=%d" % pc.n,
                         "setpts=N/(%s*TB)" % core.dec(fps, 9)]
                if tela:
                    cad_b.append("scale=%d:%d:flags=bicubic" % tela)
                filtros.append("[%d:%d]%s,setsar=%s[f%d]" % (idx_b, v.idx, ",".join(cad_b), imagem._sar_texto(v.sar),
                                                             i))
                filtros.append("[f%d][g%d]overlay=0:0:format=%s:eof_action=pass,%s,format=%s[%s]" % (
                    i, i, "yuv444p10" if v.dez_bits() else "yuv444",
                    imagem.filtro_barras_base(compor["tela"], compor["base_ativa"]), v.pix_fmt or "yuv420p", rot))
            if mist:
                ent_m, cad_m = _fundo_da_mistura(ferr, projeto, pc, mist, previa, k if tela else 1.0, tela)
                entradas += ent_m
                idx_m = len([x for x in entradas if x == "-i"]) - 1
                filtros.append("[%d:v:0]%s,format=%s[u%d]" % (idx_m, ",".join(cad_m), v.pix_fmt or "yuv420p", i))
                filtros.append(_grafo_mistura("c%d" % i, "u%d" % i, "p%d" % i, pc.n, mist, fps))
        rotulos.append("[p%d]" % i)
        n_total += pc.n
    # cada peca ja tem o numero exato de quadros: depois de juntar, os horarios sao so renumerados (um quadro atras
    # do outro, no fps da base). Nada de filtro fps aqui: ele descartaria quadros com horarios repetidos nas juncoes.
    tb_q = Fraction(1) / Fraction(fps)
    fim = "concat=n=%d:v=1:a=0,settb=%d/%d,setpts=N" % (len(rotulos), tb_q.numerator, tb_q.denominator)
    if not previa and v.codec in ("mpeg2video", "mpeg1video") and v.entrelacado:
        # 1.5: a ordem dos campos da base no MPEG-2 entrelacado (so marca os quadros; a imagem nao muda)
        fim += ",setfield=%s" % ("bff" if v.ordem_campos in ("bb", "bt") else "tff")
    if previa and largura:
        fim += ",scale=%d:%d:flags=%s" % (tamanho_previa(v, largura, tela) +
                                          ("lanczos" if previa == "sem_perda" else "bilinear",))
        tela = imagem.filtro_tela(v, ferr)               # previa de uma base HDR: tone mapping para a tela comum
        if tela:
            fim += "," + tela
    grafo = ";".join(filtros) + ";" + "".join(rotulos) + fim + "[v]"
    if crus:
        cmd = ["-v", "error", "-nostats", "-copyts"] + entradas + \
            ["-filter_complex", grafo, "-map", "[v]", "-an", "-sn", "-dn", "-pix_fmt", crus,
             "-r", _fps_txt(fps), "-frames:v", str(n_total), "-f", "rawvideo", saida]
        return cmd, n_total
    cod, args = parametros_codificador(projeto, previa=previa)
    cmd = ["-v", "error", "-nostats", "-progress", "pipe:2", "-copyts"] + entradas + \
        ["-filter_complex", grafo, "-map", "[v]", "-an", "-sn", "-dn"] + args
    if not previa:
        cmd += ["-force_key_frames", "expr:eq(n,%d)" % (n_total - 1)]
    cmd += ["-r", _fps_txt(fps), "-frames:v", str(n_total), "-f", "matroska", saida]
    return cmd, n_total


# ============================================================ blocos: uma peca por processo (1.5)
# Um bloco recodificado e feito de pecas de arquivos diferentes (uma cena de uma fonte + alguns quadros de ponte da
# base...). Ate a 1.4.2 tudo ia num FFmpeg so, com uma entrada por peca e o filtro concat. No FFmpeg 7 em diante
# (o FFmpeg multitarefa), um grafo assim pode TRAVAR na troca de entrada: no show do MJ (FFmpeg 9.0.2), a cena de
# 11 min da base 1080p foi toda gravada e, na hora de passar para os 9 quadros de ponte da outra entrada, o FFmpeg
# parou de vez (0% de processador, para sempre). Agora cada peca e decodificada por um FFmpeg proprio, uma depois
# da outra, soltando quadros crus no formato da base, e um unico codificador le tudo pela entrada padrao. Cada
# processo tem uma entrada so (ou duas lidas juntas, no "por cima" com a base por baixo): nada fica esperando.
def comandos_pecas(ferr, projeto, parte, pf):
    """[(comando, quadros)]: um FFmpeg por peca do bloco, cada um soltando exatamente `quadros` quadros crus `pf`."""
    res = []
    for pc in parte.pecas:
        cmd, n = comando_bloco(ferr, projeto, Parte(tipo="bloco", pecas=[pc]), "-", crus=pf)
        res.append(([ferr.ffmpeg, "-hide_banner", "-nostdin"] + cmd, n))
    return res


def rodar_pecas(cmds, tam, ao_ler, cancelar=None):
    """
    Roda os FFmpeg das pecas um depois do outro e entrega os quadros crus (`tam` bytes cada) na ordem. Cada peca
    tem de dar exatamente os quadros dela: senao o bloco sairia com os quadros fora do lugar.
    """
    for i, (cmd, n) in enumerate(cmds):
        cont = [0]
        falhou = threading.Event()               # quem recebe parou (o codificador fechou): encerra esta peca
        erro = []

        def chegou(dados, cont=cont, falhou=falhou, erro=erro):
            if falhou.is_set():
                return
            cont[0] += len(dados)
            try:
                ao_ler(dados)
            except Exception as e:
                erro.append(e)
                falhou.set()
        try:
            rc, err = core.executar(cmd, chegou, _Ou(cancelar, falhou), bloco=1 << 20)
        except core.Cancelado:
            if erro:
                raise erro[0]
            raise
        if erro:
            raise erro[0]
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        if rc != 0 or cont[0] != n * tam:
            raise core.ErroFanEdit(_t("A peça %d do bloco saiu com %s quadros em vez de %d:\n%s") % (
                i + 1, ("%.2f" % (cont[0] / float(tam))).replace(".", VIRGULA), n,
                "\n".join((err or "").strip().splitlines()[-8:])))


# nomes que o setparams aceita (FFmpeg 4.4 em diante), por opcao
_SETPARAMS_NOMES = {
    "range": {"tv", "pc", "limited", "full", "mpeg", "jpeg"},
    "color_primaries": {"bt709", "bt470m", "bt470bg", "smpte170m", "smpte240m", "film", "bt2020", "smpte428",
                        "smpte431", "smpte432", "jedec-p22", "ebu3213"},
    "color_trc": {"bt709", "bt470m", "bt470bg", "smpte170m", "smpte240m", "linear", "log100", "log316",
                  "iec61966-2-4", "bt1361e", "iec61966-2-1", "bt2020-10", "bt2020-12", "smpte2084", "smpte428",
                  "arib-std-b67"},
    "colorspace": {"gbr", "bt709", "fcc", "bt470bg", "smpte170m", "smpte240m", "ycgco", "bt2020nc", "bt2020c",
                   "smpte2085", "chroma-derived-nc", "chroma-derived-c", "ictcp"},
}


def marcar_cores(v):
    """
    1.6.1 (armadilha 21): "setparams=..." que marca quadros CRUS com as cores da base, sem mexer em nenhum pixel.
    Os quadros que chegam pelo cano (rawvideo) nao tem cor marcada; do FFmpeg 7.1 em diante, o codificador com
    -colorspace/-color_range da base faz o FFmpeg CONVERTER o que nao tem marca (tratado como BT.601) para a cor
    da base: no Telepath (BT.709), todas as cenas e pontes sairam com as cores um pouco trocadas (ate 11 niveis em
    255; so as telas pretas ficaram identicas). Marcados com as mesmas cores da saida, nada e convertido.
    "" se a base nao tem nenhuma cor marcada (entao o codificador tambem nao recebe nenhuma).
    """
    pares = (("range", v.cor_faixa), ("color_primaries", v.cor_primarias), ("color_trc", v.cor_transferencia),
             ("colorspace", v.cor_matriz))
    ops = ["%s=%s" % (k, val) for k, val in pares if val in _SETPARAMS_NOMES[k]]
    return "setparams=" + ":".join(ops) if ops else ""


def gravar_bloco(ferr, projeto, parte, saida, cancelar=None, ao_erro=None):
    """
    Grava um bloco recodificado: as pecas (comandos_pecas) entram cruas, em ordem, num codificador so (no formato
    da base, terminando num quadro-chave). Devolve o numero de quadros.
    """
    v = projeto.filme.video
    fps = projeto.fps()
    pf, tam, _, _ = _formato_cru(v)
    cmds = comandos_pecas(ferr, projeto, parte, pf)
    n = sum(k for _, k in cmds)
    cod, args = parametros_codificador(projeto)
    vf = "setsar=%s" % imagem._sar_texto(v.sar)
    cores = marcar_cores(v)
    if cores:
        vf = cores + "," + vf                    # 1.6.1: os quadros crus com as cores da base (nada e convertido)
    if v.codec in ("mpeg2video", "mpeg1video") and v.entrelacado:
        vf += ",setfield=%s" % ("bff" if v.ordem_campos in ("bb", "bt") else "tff")
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-y", "-v", "error", "-nostats", "-progress", "pipe:2",
           "-f", "rawvideo", "-pix_fmt", pf, "-s", "%dx%d" % (v.largura, v.altura), "-r", _fps_txt(fps),
           "-i", "pipe:0", "-vf", vf, "-an", "-sn", "-dn"] + args + \
        ["-force_key_frames", "expr:eq(n,%d)" % (n - 1), "-frames:v", str(n), "-f", "matroska", saida]
    rc, err = core.executar(cmd, None, cancelar, ao_erro=ao_erro,
                            entrada=lambda stdin: rodar_pecas(cmds, tam, stdin.write, cancelar))
    if rc != 0:
        raise core.ErroFanEdit(_t("Falhou a gravação do bloco (codificador %s):\n%s") % (
            cod, "\n".join((err or "").strip().splitlines()[-12:])))
    return n


# ============================================================ conferencia dos blocos recodificados
@dataclass
class ConferenciaBloco:
    """Quadros calculados x quadros gravados de um bloco recodificado (ou a soma de varios blocos)."""
    n: int = 0                          # quadros que o bloco tem que ter
    lidos: int = 0                      # quadros comparados (o calculado e o gravado)
    iguais: int = 0                     # identicos bit a bit
    dif_max: int = 0                    # a maior diferenca de uma amostra, na escala do formato (0..pico)
    psnr_min: float = float("inf")      # o pior quadro, em dB (inf: nenhum diferente)
    pico: int = 255                     # 255 (8 bits), 1023 (10 bits)...

    def dif_8bits(self):
        return self.dif_max * 255.0 / max(1, self.pico)

    def ok(self, exato, codec="h264"):
        """exato: todos identicos (lossless). Senao: perda minima (poucos niveis, acima de 55 dB; MPEG-2: 40 dB)."""
        if self.n <= 0 or self.lidos != self.n:
            return False
        if exato:
            return self.iguais == self.n
        dif, psnr = limites_minima(codec)
        return self.dif_8bits() <= dif and self.psnr_min >= psnr

    def somar(self, outra):
        return ConferenciaBloco(self.n + outra.n, self.lidos + outra.lidos, self.iguais + outra.iguais,
                                max(self.dif_max, outra.dif_max), min(self.psnr_min, outra.psnr_min),
                                outra.pico if self.n == 0 else self.pico)

    def texto(self, exato):
        if self.lidos != self.n:
            return (_t("Cenas e pontes recodificadas: só %d de %d quadros puderam ser comparados com os calculados") %
                    (self.lidos, self.n))
        if exato:
            return _t("Cenas e pontes recodificadas sem perda: %d de %d quadros idênticos aos calculados") % (
                self.iguais, self.n)
        if self.iguais == self.n:
            pior = _t("todos idênticos aos calculados")
        else:
            pior = _t("diferença máxima de %d em %d, pior quadro com %s dB; %d de %d idênticos") % (
                self.dif_max, self.pico, ("%.1f" % self.psnr_min).replace(".", VIRGULA), self.iguais, self.n)
        return _t("Cenas e pontes recodificadas com perda mínima (quantizador 1): %d quadros conferidos, %s") % (
            self.n, pior)


def _formato_cru(v):
    """
    (pix_fmt, bytes de um quadro, tipo numpy, pico) para comparar quadros crus no formato da base. Os formatos
    planares comuns (yuv420p, yuv422p10le...) sao comparados como sao; outro qualquer vira yuv444p16le (a mesma
    conversao dos dois lados: quadros iguais continuam iguais, e a diferenca continua medida).
    """
    pf = v.pix_fmt or "yuv420p"
    m = re.match(r"^yuvj?(420|422|440|444|411)p(?:(9|10|12|14|16)le)?$", pf)
    if not m:
        pf = "yuv444p16le"
        m = re.match(r"^yuv(444)p(16)le$", pf)
    sx, sy = {"420": (2, 2), "422": (2, 1), "440": (1, 2), "444": (1, 1), "411": (4, 1)}[m.group(1)]
    bits = int(m.group(2) or 8)
    w, h = int(v.largura), int(v.altura)
    amostras = w * h + 2 * (-(-w // sx)) * (-(-h // sy))
    if bits == 8:
        return pf, amostras, np.dtype(np.uint8), 255
    return pf, 2 * amostras, np.dtype("<u2"), (1 << bits) - 1


class _Ou:
    """Um "Event" ligado quando qualquer um dos eventos esta (o core.executar so pergunta is_set())."""

    def __init__(self, *eventos):
        self.eventos = [e for e in eventos if e is not None]

    def is_set(self):
        return any(e.is_set() for e in self.eventos)


def comparar_quadros_crus(cmd_a, cmd_b, tam, tipo, pico, n, cancelar=None):
    """
    Roda os dois comandos ao mesmo tempo (cada um solta quadros crus de `tam` bytes na saida padrao) e compara
    quadro a quadro, sem guardar nenhum: ConferenciaBloco. O cmd_b roda numa linha de execucao propria e entrega os
    quadros por uma fila curta, para os dois andarem juntos (memoria: poucos quadros).
    """
    res = ConferenciaBloco(n=n, pico=pico)
    fila = queue.Queue(maxsize=4)
    parar_b, parar_a = threading.Event(), threading.Event()
    fim = object()
    larga = np.int32 if pico > 32767 else np.int16       # a diferenca cabe aqui sem estourar

    def produtor():
        buf = bytearray()

        def chegou(dados):
            buf.extend(dados)
            while len(buf) >= tam:
                q = bytes(buf[:tam])
                del buf[:tam]
                while True:
                    if parar_b.is_set() or (cancelar is not None and cancelar.is_set()):
                        raise core.Cancelado()
                    try:
                        fila.put(q, timeout=0.2)
                        break
                    except queue.Full:
                        pass
        try:
            core.executar(cmd_b, chegou, _Ou(cancelar, parar_b), bloco=1 << 20)
        except Exception:
            pass
        finally:
            while not parar_b.is_set():
                try:
                    fila.put(fim, timeout=0.2)
                    break
                except queue.Full:
                    pass

    t = threading.Thread(target=produtor, daemon=True)
    t.start()
    estado = {"b_acabou": False}
    buf_a = bytearray()

    def comparar(qa):
        while True:
            try:
                qb = fila.get(timeout=0.2)
                break
            except queue.Empty:
                if cancelar is not None and cancelar.is_set():
                    raise core.Cancelado()
                if not t.is_alive() and fila.empty():
                    qb = fim
                    break
        if qb is fim:
            estado["b_acabou"] = True
            return
        res.lidos += 1
        if qa == qb:
            res.iguais += 1
            return
        d = np.subtract(np.frombuffer(qa, tipo), np.frombuffer(qb, tipo), dtype=larga)
        np.abs(d, out=d)
        res.dif_max = max(res.dif_max, int(d.max()))
        f = d.astype(np.float32)
        mse = float(np.dot(f, f)) / max(1, f.size)
        if mse > 0:
            res.psnr_min = min(res.psnr_min, 10.0 * math.log10(float(pico) * pico / mse))

    def chegou_a(dados):
        buf_a.extend(dados)
        while len(buf_a) >= tam and not estado["b_acabou"]:
            qa = bytes(buf_a[:tam])
            del buf_a[:tam]
            comparar(qa)
        if estado["b_acabou"]:
            parar_a.set()                       # o gravado acabou antes: nao ha mais com o que comparar
            del buf_a[:]

    try:
        if callable(cmd_a):
            cmd_a(chegou_a, _Ou(cancelar, parar_a))     # 1.5: os quadros calculados vem de varios processos
        else:
            core.executar(cmd_a, chegou_a, _Ou(cancelar, parar_a), bloco=1 << 20)
    except core.Cancelado:
        if cancelar is not None and cancelar.is_set():
            raise
    finally:
        parar_b.set()
        t.join(10)
    return res


def conferir_bloco(ferr, projeto, parte, arquivo, cancelar=None):
    """
    Confere um bloco recodificado: o mesmo grafo de filtros roda de novo soltando cada quadro calculado, o bloco
    gravado e decodificado, e os dois sao comparados quadro a quadro (identicos? diferenca maxima? PSNR do pior?).
    HEVC sem perda: todos identicos. H.264 com a perda minima (qp 1): poucos niveis (ConferenciaBloco.ok).
    """
    pf, tam, tipo, pico = _formato_cru(projeto.filme.video)
    cmds = comandos_pecas(ferr, projeto, parte, pf)
    n = sum(k for _, k in cmds)

    def cmd_a(ao_ler, parar):
        rodar_pecas(cmds, tam, ao_ler, parar)
    cmd_b = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", arquivo, "-map", "0:v:0", "-an", "-sn",
             "-dn", "-pix_fmt", pf, "-r", _fps_txt(projeto.fps()), "-frames:v", str(n), "-f", "rawvideo", "-"]
    return comparar_quadros_crus(cmd_a, cmd_b, tam, tipo, pico, n, cancelar)


def contar_quadros(ferr, caminho, cancelar=None):
    rc, saida, err = core.rodar_texto([ferr.ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets",
                                       "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", caminho], cancelar)
    try:
        return int(saida.strip().split(",")[0])
    except ValueError:
        return -1


# ============================================================ audio
def layout_padrao(canais):
    return {1: "mono", 2: "stereo", 3: "2.1", 4: "quad", 5: "5.0", 6: "5.1", 7: "6.1", 8: "7.1"}.get(canais, "stereo")


class LeitorPCM:
    """
    Le uma faixa de audio como inteiros de 32 bits (amostras intercaladas), em ordem, sabendo a posicao ABSOLUTA de
    cada amostra (`inicio` = posicao da primeira amostra que o FFmpeg entrega). Guarda os ultimos ~4 s para pequenos
    recuos (os cruzamentos das emendas leem um pouco alem do fim de uma peca).
    """
    HISTORICO = 4 * 48000

    def __init__(self, ferr, caminho, mapa, sr, layout, canais, t_ini=0.0, filtro="", decod=(), cancelar=None,
                 inicio=0, codec=""):
        self.C = canais
        self.cancelar = cancelar
        af = core.af_horarios(codec)
        if filtro:
            af += "," + filtro
        af += ",aformat=sample_fmts=s32:sample_rates=%d:channel_layouts=%s" % (sr, layout)
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"] + list(decod)
        # horarios DO ARQUIVO: sem isto o FFmpeg desconta o comeco do arquivo (-0,005 s quando um AC3 comeca antes
        # do video, -0,021 s num AAC) e as amostras saem esses milissegundos fora do lugar
        if t_ini > 0:
            cmd += ["-seek_timestamp", "1", "-ss", core.dec(t_ini)]
        else:
            cmd += ["-copyts"]
        cmd += ["-i", caminho, "-map", mapa, "-vn", "-sn", "-dn", "-af", af, "-f", "s32le", "pipe:1"]
        self.cmd = cmd
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                  creationflags=core.CRIAR_SEM_JANELA)
        self._err = []
        threading.Thread(target=lambda: self._err.append(self.p.stderr.read()), daemon=True).start()
        self.pos = int(inicio)          # posicao absoluta da proxima amostra que vira do FFmpeg
        self.hist = np.zeros((0, canais), np.int32)
        self.hist_ini = int(inicio)     # posicao absoluta de hist[0]
        self.fim = False

    def _ler_bruto(self, n):
        nb = n * 4 * self.C
        dados = bytearray()
        while len(dados) < nb:
            if self.cancelar is not None and self.cancelar.is_set():
                raise core.Cancelado()
            parte = self.p.stdout.read(min(nb - len(dados), 1 << 20))
            if not parte:
                self.fim = True
                break
            dados += parte
        k = len(dados) // (4 * self.C)
        arr = np.frombuffer(bytes(dados[:k * 4 * self.C]), dtype="<i4").reshape(k, self.C)
        self.pos += k
        if k:
            self.hist = np.concatenate([self.hist, arr]) if len(self.hist) else arr.copy()
            self.hist_ini = self.pos - len(self.hist)
            if len(self.hist) > self.HISTORICO:
                corte = len(self.hist) - self.HISTORICO
                self.hist = self.hist[corte:]
                self.hist_ini += corte
        return arr

    def pode(self, ini):
        """Da para ler a partir de `ini` sem reabrir (nao recua alem do historico)?"""
        return ini >= self.hist_ini

    def ler(self, ini, n):
        """Amostras [ini, ini+n) (absolutas). O que passar do fim da faixa vira silencio."""
        out = np.zeros((max(0, n), self.C), np.int32)
        if n <= 0:
            return out
        if ini < self.hist_ini:
            raise RecuoDemais(ini)
        while self.pos < ini + n and not self.fim:          # le ate cobrir o pedido (o historico guarda)
            falta = ini + n - self.pos
            if ini > self.pos + self.HISTORICO:            # pulo grande: descarta sem guardar tudo
                self._ler_bruto(min(ini - self.pos, 1 << 18))
                continue
            self._ler_bruto(min(falta, 1 << 18))
        a = ini - self.hist_ini
        b = min(len(self.hist), a + n)
        if b > a:
            out[:b - a] = self.hist[a:b]
        return out

    def fechar(self):
        try:
            core.matar(self.p)
            self.p.wait(5)
        except Exception:
            pass
        for f in (self.p.stdout, self.p.stderr):
            try:
                f.close()
            except Exception:
                pass


class RecuoDemais(Exception):
    pass


@dataclass
class PecaAudio:
    o0: int                      # primeira amostra na saida
    n: int                       # quantas amostras
    origem: str                  # "base" | "fonte" | "silencio"
    ini: float = 0.0             # base: tempo da base (s); fonte: tempo da fonte (s)
    fonte: str = ""
    faixa: int = 0               # posicao da faixa de audio no arquivo de origem
    r: float = 1.0
    tom: str = "fita"
    ganho_db: float = 0.0
    continua: bool = False       # continua exatamente a peca anterior (mesma origem, sem emenda)


def filme_do_audio(projeto):
    """
    O arquivo de onde vem o som "da base". 1.6: no formato de uma fonte sincronizada pela imagem, a base do projeto
    novo e a fonte, mas o som continua o da base ORIGINAL (projeto_no_formato_da_fonte: audio_original).
    """
    orig = getattr(projeto, "audio_original", None)
    return orig[0].filme if orig else projeto.filme


def plano_audio(projeto, faixa_saida, sr, ferr=None):
    """Pecas de audio de uma faixa da saida, na ordem, cobrindo toda a duracao."""
    orig = getattr(projeto, "audio_original", None)
    if orig is not None:
        # 1.6: o som e o do projeto original, peca por peca (a imagem mudou de formato; o tempo e o mesmo)
        # 1.6: o som e o do projeto original, peca por peca (a imagem mudou de formato; o tempo e o mesmo). Com
        # outros quadros por segundo, o video novo pode ser ate meio quadro mais curto: o som e aparado junto
        p0, faixas0 = orig
        total = int(round(projeto.duracao() * sr))
        pecas = []
        for pc in plano_audio(p0, faixas0[faixa_saida.id], sr, ferr):
            if pc.o0 >= total:
                break
            pc.n = min(pc.n, total - pc.o0)
            pecas.append(pc)
        return pecas
    fps = projeto.fps()
    pecas = []
    # no formato de uma fonte "por cima", a base e essa fonte: se o som dela estava fora da imagem dela (av_desloc),
    # ele e lido deslocado para ficar junto da imagem (e emendar sem pulo no som dos outros pedacos)
    av_base = float(projeto.opcoes.get("audio_base_desloc", 0.0) or 0.0)
    for s, q0, n in projeto.posicoes():
        o0 = int(round(float(Fraction(q0) / fps * sr)))
        o1 = int(round(float(Fraction(q0 + n) / fps * sr)))
        if o1 <= o0:
            continue
        if s.tipo == "base" or som_da_base(projeto, s):
            # 1.6: um pedaco "por cima" de uma fonte sincronizada pela imagem troca so a IMAGEM: o som continua o da
            # base, no mesmo lugar (o som da fonte e outro: outra musica no mesmo clipe)
            if faixa_saida.base_pos is None:
                pecas.append(PecaAudio(o0, o1 - o0, "silencio"))
                continue
            q_base = s.ini if s.tipo == "base" else s.substitui[0]
            pa = PecaAudio(o0, o1 - o0, "base", ini=float(projeto.tempo_base(q_base)) + av_base,
                           faixa=faixa_saida.base_pos)
            ant = pecas[-1] if pecas else None
            if ant is not None and ant.origem == "base" and \
                    abs(ant.ini + ant.n / sr - pa.ini) < 0.5 / sr:
                pa.continua = True
            pecas.append(pa)
            continue
        esc = escolha_audio(projeto, s, faixa_saida, ferr)
        if esc is None:
            pecas.append(PecaAudio(o0, o1 - o0, "silencio"))
            continue
        fo = projeto.fonte(s.fonte)
        av = float(((fo.analise or {}) if fo else {}).get("av_desloc", 0.0))
        pecas.append(PecaAudio(o0, o1 - o0, "fonte", ini=float(s.ini) + av, fonte=s.fonte, faixa=esc["faixa"],
                               r=core.velocidade_segmento(projeto, s), tom=s.tom or "fita",
                               ganho_db=float(esc.get("ganho_db", 0.0))))
    return pecas


def som_da_base(projeto, s):
    """
    1.6: o pedaco toca o som da BASE (e nao o da fonte): um pedaco "por cima" de uma fonte sincronizada pela
    imagem. Ele ocupa exatamente os quadros da base que cobre (substitui), entao o som da base segue sem pulo.
    """
    if not s.por_cima():
        return False
    fo = projeto.fonte(s.fonte)
    return fo is not None and fo.pela_imagem()


def escolha_audio(projeto, s, faixa_saida, ferr=None):
    """
    Qual faixa da fonte toca na cena para esta faixa da saida: a escolhida pela pessoa, senao a do mesmo idioma,
    senao a principal da fonte (o idioma original, normalmente). None = silencio.
    """
    escolha = (s.audio or {}).get(faixa_saida.id)
    fo = projeto.fonte(s.fonte)
    an = (fo.analise or {}) if fo else {}
    ganho_auto = float(an.get("ganho_db", 0.0))
    if escolha:
        if escolha.get("silencio"):
            return None
        return {"faixa": int(escolha.get("faixa", 0)), "ganho_db": float(escolha.get("ganho_db", ganho_auto))}
    if fo is None or ferr is None:
        return {"faixa": 0, "ganho_db": ganho_auto}
    try:
        fonte = core.sondar(fo.caminho, ferr)
    except core.ErroFanEdit:
        return {"faixa": 0, "ganho_db": ganho_auto}
    if not fonte.audios:
        return None
    normais = [a for a in fonte.audios if not core.eh_comentario(a)] or fonte.audios
    if faixa_saida.idioma and faixa_saida.idioma != "und":
        igual = next((a for a in normais if a.idioma == faixa_saida.idioma), None)
        if igual is not None:
            return {"faixa": igual.pos, "ganho_db": ganho_auto}
    principal = an.get("faixa_fonte", 0)
    if principal >= len(fonte.audios):
        principal = 0
    return {"faixa": principal, "ganho_db": ganho_auto}


def filtro_velocidade_audio(r, tom, sr):
    """Filtro que estica o som da fonte pelo fator r (tempo_saida = r * tempo_fonte)."""
    if abs(r - 1.0) < 1e-9:
        return ""
    if tom == "tempo":
        a = 1.0 / r
        partes = []
        while a < 0.5:
            partes.append("atempo=0.5")
            a /= 0.5
        partes.append("atempo=%.9f" % a)
        return ",".join(partes)
    # fita: reinterpreta a taxa (o tom acompanha, como uma fita mais devagar: volta ao tom original do filme)
    K = 4
    nova = int(round(sr * K / r))
    return "aresample=%d,asetrate=%d,aresample=%d" % (sr * K, nova, sr)


def audio_base_direto(filme):
    """
    True quando o audio da base tem de ser lido DIRETO do arquivo (e nao de uma copia num MKA). Num MP4/MOV, o comeco
    de um AAC (o "priming" do codificador, 1024 a 2112 amostras) e pulado por uma lista de edicao: o primeiro pacote
    tem horario negativo e um aviso "pule N amostras". Copiado para um MKA, o aviso se perde e o Matroska empurra a
    faixa inteira para comecar em 0: o som sairia 16 a 46 ms atrasado. O Matroska (que guarda isso como CodecDelay) e o
    MPEG-TS/PS (horarios absolutos, sem listas de edicao) podem ir para o MKA de uma passada so.
    """
    fmt = (filme.formato or "").lower()
    if any(a.codec in LPCM_DE_DISCO for a in (filme.audios or [])):
        return True             # 1.11.1: o MKA nao aceita o LPCM de DVD/Blu-ray como ele esta
    return not any(k in fmt for k in ("matroska", "webm", "mpegts", "mpeg"))


# LPCM de DVD (pcm_dvd) e de Blu-ray (pcm_bluray): o Matroska nao o guarda como ele vem do disco (a copia para um MKA
# falha com "No wav codec tag found"), entao o som da base e lido direto do arquivo. E o do DVD so e decodificado
# certo a partir do COMECO do fluxo: no LPCM de 20/24 bits os blocos de amostras ficam divididos entre pacotes, e um
# pulo (-ss) no meio sai como ruido. Ele e sempre lido do comeco (PCM decodifica rapido).
LPCM_DE_DISCO = ("pcm_dvd", "pcm_bluray")
LPCM_SEM_PULO = ("pcm_dvd",)


def montar_faixa(ferr, projeto, faixa_saida, saida, mka_base, mapa_mka, sr, layout, canais, bits, msg=None,
                 prog=None, cancelar=None, total_amostras=None, formato="flac"):
    """Monta e grava uma faixa de audio da saida (FLAC por padrao). Devolve o numero de amostras."""
    pecas = plano_audio(projeto, faixa_saida, sr, ferr)
    if total_amostras is None:
        total_amostras = int(round(projeto.duracao() * sr))
    F = max(1, int(round(CRUZAMENTO_S * sr)))
    x = (np.arange(F, dtype=np.float64) + 0.5) / F
    sobe, desce = np.sin(0.5 * np.pi * x)[:, None], np.cos(0.5 * np.pi * x)[:, None]
    leitores = {}
    estado = {"saida": 0, "t": time.monotonic()}
    base_codec = filme_do_audio(projeto).audios[faixa_saida.base_pos].codec if faixa_saida.base_pos is not None \
        else ""

    def leitor_base(ini, n):
        lb = leitores.get("base")
        # para a frente, continua lendo (decodificar uns minutos de audio e rapido): uma leitura que nao pula e exata
        # ate a amostra. Um pulo (-ss) cai no horario do pacote, que no Matroska e arredondado ao milissegundo: num
        # AAC (21,33 ms por pacote) ou num DTS (10,67 ms), ate meio milissegundo fora.
        sem_pulo = base_codec in LPCM_SEM_PULO
        if lb is not None and lb.pode(ini) and (ini - lb.pos < sr * 900 or sem_pulo):
            return lb
        if lb is not None:
            lb.fechar()
        # para tras (ou muito longe): reabre pulando direto perto do ponto (o MKA tem os horarios da base)
        t_ini = 0.0 if ini < sr * 30 or sem_pulo else max(0.0, ini / sr - 2.0)
        lb = LeitorPCM(ferr, mka_base, mapa_mka, sr, layout, canais, t_ini, cancelar=cancelar,
                       inicio=int(round(t_ini * sr)), codec=base_codec)
        leitores["base"] = lb
        return lb

    def leitor_fonte(pc):
        chave = ("fonte", pc.fonte, pc.faixa, pc.ini, pc.r, pc.tom)
        if chave in leitores:
            return leitores[chave]
        fo = projeto.fonte(pc.fonte)
        fonte = core.sondar(fo.caminho, ferr)
        fa = fonte.audios[pc.faixa]
        t_ini = max(0.0, pc.ini - 1.0) if fa.codec not in LPCM_SEM_PULO else 0.0    # (LPCM do DVD: do comeco)
        filtro = filtro_velocidade_audio(pc.r, pc.tom, sr)
        decod = ["-core_only", "1"] if False else []
        lf = LeitorPCM(ferr, fo.caminho, "0:%d" % fa.idx, sr, layout, canais, t_ini, filtro, decod, cancelar, inicio=0,
                       codec=fa.codec)
        lf.zero_t = t_ini
        leitores[chave] = lf
        return lf

    def ler_peca(pc, desloc, n):
        """Amostras da peca a partir de `desloc` amostras do seu comeco (pode passar do fim: continuacao)."""
        if pc.origem == "silencio":
            return np.zeros((n, canais), np.int32)
        if pc.origem == "base":
            ini = int(round(pc.ini * sr)) + desloc
            if ini < 0:                    # antes do comeco do arquivo (som da base deslocado): silencio ate ali
                y = np.zeros((n, canais), np.int32)
                k = min(n, -ini)
                if n > k:
                    y[k:] = leitor_base(0, n - k).ler(0, n - k)
                return y
            return leitor_base(ini, n).ler(ini, n)
        lf = leitor_fonte(pc)
        ini = int(round((pc.ini - lf.zero_t) * pc.r * sr)) + desloc
        y = lf.ler(ini, n)
        if pc.ganho_db:
            g = 10 ** (pc.ganho_db / 20.0)
            y = np.clip(np.round(y.astype(np.float64) * g), -2 ** 31, 2 ** 31 - 1).astype(np.int32)
        return y

    def gerar(stdin):
        cauda = None
        for k, pc in enumerate(pecas):
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            feito = 0
            bloco = sr * 2
            while feito < pc.n:
                m = min(bloco, pc.n - feito)
                y = ler_peca(pc, feito, m)
                if feito == 0 and cauda is not None and not pc.continua:
                    j = min(F, len(y))
                    mist = y[:j].astype(np.float64) * sobe[:j] + cauda[:j].astype(np.float64) * desce[:j]
                    y = y.copy()
                    y[:j] = np.clip(np.round(mist), -2 ** 31, 2 ** 31 - 1).astype(np.int32)
                stdin.write(y.astype("<i4").tobytes())
                feito += m
                estado["saida"] += m
                if prog and time.monotonic() - estado["t"] > 0.5:
                    estado["t"] = time.monotonic()
                    prog(min(0.999, estado["saida"] / max(1, total_amostras)))
            prox = pecas[k + 1] if k + 1 < len(pecas) else None
            cauda = ler_peca(pc, pc.n, F) if prox is not None and not prox.continua else None
        if estado["saida"] < total_amostras:
            falta = total_amostras - estado["saida"]
            stdin.write(np.zeros((falta, canais), "<i4").tobytes())
            estado["saida"] += falta
    fmt_saida = []
    if formato == "flac":
        fmt_saida = ["-c:a", "flac", "-compression_level", "5"]
        fmt_saida += ["-sample_fmt", "s16"] if bits == 16 else ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"]
    else:
        fmt_saida = ["-c:a", "aac", "-b:a", "192k"]
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-y", "-f", "s32le", "-ar", str(sr),
           "-ch_layout", layout, "-i", "pipe:0"] + fmt_saida + ["-f", "flac" if formato == "flac" else "matroska",
                                                                  saida]
    try:
        rc, err = core.executar(cmd, None, cancelar, entrada=gerar)
    finally:
        for l in leitores.values():
            l.fechar()
    if rc != 0:
        raise core.ErroFanEdit(_t("Falhou a gravação do áudio (%s):\n%s") % (faixa_saida.titulo or faixa_saida.id,
                                                                     err.strip()[-800:]))
    _ = base_codec
    return estado["saida"]


# ============================================================ legendas
def _t_srt(t):
    t = max(0.0, float(t))
    ms = int(round(t * 1000))
    h, r = divmod(ms, 3600000)
    m, r = divmod(r, 60000)
    s, ms = divmod(r, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _t_ass(t):
    t = max(0.0, float(t))
    cs = int(round(t * 100))
    h, r = divmod(cs, 360000)
    m, r = divmod(r, 6000)
    s, cs = divmod(r, 100)
    return "%d:%02d:%02d.%02d" % (h, m, s, cs)


def _ler_t(texto):
    m = re.match(r"\s*(\d+):(\d+):(\d+)[,.](\d+)", texto)
    if not m:
        return None
    h, mi, s, fr = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(s) + int(fr) / (10 ** len(fr))


def ler_srt(caminho):
    with open(caminho, "r", encoding="utf-8-sig", errors="replace") as f:
        texto = f.read().replace("\r\n", "\n").replace("\r", "\n")
    eventos = []
    for bloco in re.split(r"\n\s*\n", texto):
        linhas = [l for l in bloco.split("\n")]
        while linhas and not linhas[0].strip():
            linhas.pop(0)
        if not linhas:
            continue
        i = 0
        if "-->" not in linhas[0] and len(linhas) > 1:
            i = 1
        if i >= len(linhas) or "-->" not in linhas[i]:
            continue
        a, b = linhas[i].split("-->", 1)
        ta, tb = _ler_t(a), _ler_t(b)
        if ta is None or tb is None:
            continue
        eventos.append((ta, tb, "\n".join(linhas[i + 1:]).rstrip()))
    return eventos


def escrever_srt(caminho, eventos):
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        for n, (a, b, txt) in enumerate(sorted(eventos, key=lambda e: e[0]), 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (n, _t_srt(a), _t_srt(b), txt))


def mapear_intervalos(projeto, a, b):
    """
    Intervalo [a, b) do tempo da base -> lista de intervalos na saida (pode virar varios, se cortado; [] se saiu).
    """
    fps = projeto.fps()
    res = []
    for q_ini, q_fim, q0 in core.pedacos_da_base(projeto):
        x0, x1 = float(projeto.tempo_base(q_ini)), float(projeto.tempo_base(q_fim))
        i0, i1 = max(a, x0), min(b, x1)
        if i1 - i0 > 0.02:
            o = float(Fraction(q0) / fps)
            res.append((o + i0 - x0, o + i1 - x0))
    juntos = []
    for x in res:
        if juntos and abs(juntos[-1][1] - x[0]) < 0.002:
            juntos[-1] = (juntos[-1][0], x[1])
        else:
            juntos.append(x)
    return juntos


def eventos_das_cenas(projeto, faixa_saida):
    """Falas das legendas .srt anexadas as cenas inseridas, ja no tempo da saida."""
    fps = projeto.fps()
    res = []
    for s, q0, n in projeto.posicoes():
        if s.tipo != "fonte" or not s.legenda or not os.path.isfile(s.legenda):
            continue
        destino = (s.audio or {}).get("_legenda_destino")
        if destino and destino != faixa_saida.id:
            continue
        r = core.velocidade_segmento(projeto, s)
        o0 = float(Fraction(q0) / fps)
        o1 = float(Fraction(q0 + n) / fps)
        for a, b, txt in ler_srt(s.legenda):
            if b <= s.ini or a >= s.fim:
                continue
            oa = o0 + (max(a, s.ini) - s.ini) * r
            ob = o0 + (min(b, s.fim) - s.ini) * r
            if ob - oa > 0.05:
                res.append((oa, min(ob, o1), txt))
    return res


def retimar_texto(projeto, entrada, saida, tipo, faixa_saida=None):
    """Legenda de texto (.srt ou .ass) da base -> mesma legenda no tempo da saida."""
    extras = eventos_das_cenas(projeto, faixa_saida) if faixa_saida is not None else []
    if tipo == "srt":
        ev = []
        for a, b, txt in ler_srt(entrada):
            for oa, ob in mapear_intervalos(projeto, a, b):
                ev.append((oa, ob, txt))
        escrever_srt(saida, ev + extras)
        return len(ev) + len(extras)
    # ASS/SSA: so as linhas Dialogue mudam
    with open(entrada, "r", encoding="utf-8-sig", errors="replace") as f:
        linhas = f.read().replace("\r\n", "\n").split("\n")
    out, n, formato = [], 0, None
    em_eventos = False
    for l in linhas:
        if l.strip().lower() == "[events]":
            em_eventos = True
            out.append(l)
            continue
        if em_eventos and l.lower().startswith("format:"):
            formato = [x.strip().lower() for x in l.split(":", 1)[1].split(",")]
            out.append(l)
            continue
        if em_eventos and l.startswith("Dialogue:") and formato and "start" in formato and "end" in formato:
            campos = l.split(":", 1)[1].split(",", len(formato) - 1)
            ia, ib = formato.index("start"), formato.index("end")
            a, b = _ler_t(campos[ia]), _ler_t(campos[ib])
            if a is None or b is None:
                continue
            for oa, ob in mapear_intervalos(projeto, a, b):
                c = list(campos)
                c[ia], c[ib] = _t_ass(oa), _t_ass(ob)
                out.append("Dialogue:" + ",".join(c))
                n += 1
            continue
        out.append(l)
    if extras and formato:
        for a, b, txt in extras:
            c = [""] * len(formato)
            for i, nome in enumerate(formato):
                c[i] = {"layer": "0", "start": _t_ass(a), "end": _t_ass(b), "style": "Default", "name": "",
                        "marginl": "0", "marginr": "0", "marginv": "0", "effect": "",
                        "text": txt.replace("\n", "\\N")}.get(nome, "")
            out.append("Dialogue: " + ",".join(c))
            n += 1
    with open(saida, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    return n


# --- PGS (legendas de Blu-ray)
def ler_sup(caminho):
    """Lista de conjuntos (display sets): [{pts, segs: [(tipo, pts, dts, dados)]}]."""
    with open(caminho, "rb") as f:
        dados = f.read()
    i, conj, atual = 0, [], None
    while i + 13 <= len(dados):
        if dados[i:i + 2] != b"PG":
            i += 1
            continue
        pts, dts = struct.unpack(">II", dados[i + 2:i + 10])
        tipo = dados[i + 10]
        tam = struct.unpack(">H", dados[i + 11:i + 13])[0]
        corpo = dados[i + 13:i + 13 + tam]
        i += 13 + tam
        if tipo == 0x16 or atual is None:
            atual = {"pts": pts, "segs": []}
            conj.append(atual)
        atual["segs"].append((tipo, pts, dts, corpo))
        if tipo == 0x80:
            atual = None
    return conj


def _pcs(conj):
    return next((s for s in conj["segs"] if s[0] == 0x16), None)


def _objetos(conj):
    p = _pcs(conj)
    return p[3][10] if p and len(p[3]) > 10 else 0


def _tem_dados(conj):
    return any(s[0] == 0x15 for s in conj["segs"])


def escrever_sup(caminho, conjuntos):
    with open(caminho, "wb") as f:
        for c in sorted(conjuntos, key=lambda c: c["pts"]):
            for tipo, pts, dts, corpo in c["segs"]:
                f.write(b"PG" + struct.pack(">II", pts & 0xFFFFFFFF, dts & 0xFFFFFFFF) + bytes([tipo]) +
                        struct.pack(">H", len(corpo)) + corpo)


def _copia_conj(c, novo_pts, estado=None):
    d = novo_pts - c["pts"]
    segs = []
    for tipo, pts, dts, corpo in c["segs"]:
        if tipo == 0x16 and estado is not None:
            corpo = bytearray(corpo)
            corpo[7] = estado                # composition_state (0x80 = inicio de epoca: redesenha tudo)
            corpo = bytes(corpo)
        segs.append((tipo, max(0, pts + d), max(0, dts + d) if dts else 0, corpo))
    return {"pts": novo_pts, "segs": segs}


def _limpar_conj(ref, pts, numero):
    """Conjunto que apaga a legenda da tela (composicao sem objetos)."""
    p = _pcs(ref)
    corpo = bytearray(p[3][:11]) if p else bytearray(11)
    corpo[5:7] = struct.pack(">H", numero & 0xFFFF)
    corpo[7] = 0x00
    corpo[8] = 0x00
    corpo[9] = 0x00
    corpo[10] = 0x00
    segs = [(0x16, pts, 0, bytes(corpo[:11]))]
    w = next((s for s in ref["segs"] if s[0] == 0x17), None)
    if w is not None:
        segs.append((0x17, pts, 0, w[3]))
    segs.append((0x80, pts, 0, b""))
    return {"pts": pts, "segs": segs}


def retimar_pgs(projeto, entrada, saida):
    """Legenda PGS da base -> no tempo da saida (com a legenda que ja estava na tela redesenhada e apagada)."""
    conj = ler_sup(entrada)
    if not conj:
        escrever_sup(saida, [])
        return 0
    fps = projeto.fps()
    out = []
    numero = 0
    for q_ini, q_fim, q0 in core.pedacos_da_base(projeto):
        x0, x1 = float(projeto.tempo_base(q_ini)), float(projeto.tempo_base(q_fim))
        o0 = float(Fraction(q0) / fps)
        X0, X1, O0 = int(round(x0 * 90000)), int(round(x1 * 90000)), int(round(o0 * 90000))
        antes = [c for c in conj if c["pts"] < X0]
        if antes and _objetos(antes[-1]) > 0:
            # a legenda na tela no comeco do pedaco: redesenha a partir do ultimo conjunto com as imagens
            k = len(antes) - 1
            while k > 0 and not _tem_dados(antes[k]):
                k -= 1
            for j, c in enumerate(antes[k:]):
                out.append(_copia_conj(c, O0, 0x80 if j == 0 else None))
        dentro = [c for c in conj if X0 <= c["pts"] < X1]
        for c in dentro:
            out.append(_copia_conj(c, O0 + c["pts"] - X0))
        ultimo = (antes + dentro)[-1] if (antes + dentro) else None
        if ultimo is not None and _objetos(ultimo) > 0:
            numero += 1
            out.append(_limpar_conj(ultimo, O0 + X1 - X0, 0xF000 + numero))
    escrever_sup(saida, out)
    return len(out)


# ============================================================ capitulos
def capitulos_saida(projeto, incluir_cenas=False):
    """[(inicio_s, titulo)] na saida."""
    fps = projeto.fps()
    res = []
    total = projeto.duracao()
    for ini, fim, titulo in projeto.filme.capitulos:
        t = core.mapear_tempo_base(projeto, ini)
        if t is None:
            # o comeco do capitulo saiu: vale o primeiro pedaco da base dentro dele
            for q_ini, q_fim, q0 in core.pedacos_da_base(projeto):
                a = float(projeto.tempo_base(q_ini))
                if ini <= a < fim:
                    t = Fraction(q0) / fps
                    break
        if t is not None and float(t) < total - 0.5:
            res.append((float(t), titulo))
    if incluir_cenas:
        for s, q0, n in projeto.posicoes():
            if s.tipo == "fonte":
                res.append((float(Fraction(q0) / fps), s.nome or _t("Cena estendida")))
    res.sort()
    limpo = []
    for t, titulo in res:
        if limpo and t - limpo[-1][0] < 1.0:
            continue
        limpo.append((t, titulo))
    return limpo


def escrever_capitulos(caminho, caps, total, titulo=""):
    def esc(x):
        return re.sub(r"([=;#\\\n])", r"\\\1", x or "")
    linhas = [";FFMETADATA1"]
    if titulo:
        linhas.append("title=" + esc(titulo))
    for i, (t, nome) in enumerate(caps):
        fim = caps[i + 1][0] if i + 1 < len(caps) else total
        linhas += ["[CHAPTER]", "TIMEBASE=1/1000", "START=%d" % int(round(t * 1000)),
                   "END=%d" % int(round(fim * 1000)), "title=" + esc(nome or _t("Capítulo %d") % (i + 1))]
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(linhas) + "\n")


# ============================================================ geracao completa
@dataclass
class Resultado:
    arquivo: str
    plano: Plano
    conferencia: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    segundos: float = 0.0
    moldura: dict = None              # 1.3.3: a moldura aplicada (reenquadrar_saida)


def _progresso_ffmpeg(prog, total_s, ini, peso, n_quadros=None):
    """
    Le o -progress do FFmpeg. Com n_quadros (1.5), conta os quadros ja codificados ("frame="): o horario de saida
    ("out_time") fica parado em N/A ou atrasado enquanto o codificador segura quadros (x264 lento, lookahead), e a
    barra parecia travada numa parte longa.
    """
    def ler(linha):
        if n_quadros and linha.startswith("frame="):
            try:
                prog(ini + peso * min(1.0, int(linha.split("=")[1]) / float(max(1, n_quadros))))
            except ValueError:
                pass
            return
        if n_quadros:
            return
        if linha.startswith("out_time_us=") or linha.startswith("out_time_ms="):
            try:
                t = int(linha.split("=")[1]) / 1e6
                prog(ini + peso * min(1.0, t / max(1e-6, total_s)))
            except ValueError:
                pass
    return ler


# capas que o FFmpeg mostra como uma faixa de "video" (attached_pic): extensao e tipo do arquivo
TIPOS_CAPA = {"mjpeg": ("jpg", "image/jpeg"), "png": ("png", "image/png"), "webp": ("webp", "image/webp"),
              "gif": ("gif", "image/gif"), "bmp": ("bmp", "image/bmp"), "tiff": ("tif", "image/tiff")}


def extrair_capas(ferr, filme, pasta, cancelar=None, msg=None):
    """
    As capas da base que o FFmpeg mostra como "video" (attached_pic): no MKV, um anexo de imagem (a capa JPEG/PNG que
    o yt-dlp poe nos clipes baixados) vira uma faixa de video de um quadro so, e o -dump_attachment nao a enxerga.
    Cada uma e extraida byte a byte (-c copy) para `pasta`, para voltar ao arquivo final como anexo, com o mesmo nome
    e tipo. Devolve [(arquivo, nome, mimetype)].
    """
    res = []
    capas = [f for f in filme.fluxos if f.capa()]
    if not capas:
        return res
    os.makedirs(pasta, exist_ok=True)
    usados = {an.nome_anexo for an in filme.anexos if an.nome_anexo}
    for k, c in enumerate(capas):
        ext, mime = TIPOS_CAPA.get(c.codec, ("bin", "application/octet-stream"))
        nome = os.path.basename(c.nome_anexo or "") or ("cover.%s" % ext if k == 0 else "cover%d.%s" % (k + 1, ext))
        base_nome, ext_nome = os.path.splitext(nome)
        j = 2
        while nome in usados:
            nome = "%s_%d%s" % (base_nome, j, ext_nome)
            j += 1
        usados.add(nome)
        destino = os.path.join(pasta, nome)
        try:
            core.ffmpeg_ou_erro(ferr, ["-v", "error", "-i", filme.caminho, "-map", "0:%d" % c.idx, "-c", "copy",
                                       "-frames:v", "1", "-f", "image2", "-update", "1", destino], cancelar,
                                explicacao=_t("Não consegui copiar a capa %s") % nome)
        except core.ErroFanEdit as e:
            if msg:
                msg(_t("AVISO: a capa %s fica de fora (%s).") % (nome, str(e).splitlines()[0]))
            continue
        if os.path.isfile(destino) and os.path.getsize(destino) > 0:
            res.append((destino, nome, c.mimetype or mime))
    return res


def espaco_livre(pasta):
    try:
        return shutil.disk_usage(pasta).free
    except OSError:
        return None


def nome_parcial(saida):
    raiz, ext = os.path.splitext(saida)
    return raiz + ".parcial" + (ext or ".mkv")


def projeto_no_formato_da_fonte(ferr, projeto, fonte_id, msg=None, cancelar=None):
    """
    O mesmo filme, mas com o VIDEO FINAL no formato de uma fonte "por cima" (ex.: a base e um VHS 240p e a fonte um
    remux 720p). Os pedacos dessa fonte sao copiados dela sem recodificar e os pedacos da base viram cenas
    (recodificadas e enquadradas no quadro da fonte, com o enquadramento inverso do que a analise mediu). As faixas
    de audio continuam as mesmas: nos pedacos da fonte toca o som escolhido para ela; nos pedacos da base, o som da
    base. Devolve um Projeto novo para o gerar(); o original nao muda.
    """
    msg = msg or (lambda m: None)
    p = projeto
    fo = p.fonte(fonte_id)
    an = (fo.analise or {}) if fo else {}
    if fo is None or not an:
        raise core.ErroFanEdit(_t("Analise a fonte antes de usar o formato dela no vídeo final."))
    outras = sorted({p.fonte(x.fonte).nome if p.fonte(x.fonte) else x.fonte
                     for x in p.linha if x.tipo == "fonte" and x.fonte != fonte_id})
    if outras:
        raise core.ErroFanEdit(
            _t("Para o vídeo final ficar no formato de \"%s\", a linha do tempo só pode ter pedaços da base e dessa "
            "fonte, mas tem cenas de: %s.\nEscolha o formato da base ou tire essas cenas.") % (fo.nome, ", ".join(outras)))
    fs = core.sondar(fo.caminho, ferr)
    if fs.video is None or fs.video.codec not in core.VIDEO_SUPORTADO:
        raise core.ErroFanEdit(_t("O vídeo de \"%s\" (%s) não pode ser copiado sem recodificar; escolha o formato da "
                               "base.") % (fo.nome, fs.video.codec if fs.video else _t("sem vídeo")))
    if not fs.n_quadros:
        core.medir_video(ferr, fs, cancelar)
    r = float(an.get("velocidade") or 1.0)
    if abs(r - 1.0) > 0.005:
        msg(_t("AVISO: a fonte roda %.2f%% %s que a base; os pedaços dela são copiados na velocidade dela mesma (sem "
            "recodificar), então a duração final muda um pouco.") % (abs(r - 1) * 100, _t("mais devagar") if r > 1 else
                                                                    _t("mais rápido")))
    novo = core.Projeto()
    novo.definir_base(fo.caminho, fs)
    novo.opcoes = dict(p.opcoes)
    av = float(an.get("av_desloc") or 0.0)
    novo.opcoes["audio_base_desloc"] = av
    if av:
        msg(_t("O som de \"%s\" está %+d ms fora da imagem dele (medido pela análise): no vídeo final ele entra junto "
            "da imagem.") % (fo.nome, round(av * 1000)))
    # a base original entra como uma fonte, com o enquadramento inverso (base -> quadro da fonte). Com "igualar a
    # imagem" (o padrao), a imagem da base fica igual a da fonte dos dois lados de cada emenda; se ela nao cobrir o
    # quadro da fonte por pouco (ate 4%), um zoom minimo cobre.
    bv, sv = p.filme.video, fs.video
    enq = enquadramento_automatico_da_fonte(fo) or {}
    if enq.get("ex") and enq.get("ey"):
        inv = {"ex": 1.0 / enq["ex"], "ey": 1.0 / enq["ey"], "tx": -enq["tx"] / enq["ex"],
               "ty": -enq["ty"] / enq["ey"], "modo": "auto", "metodo": enq.get("metodo", "barras"),
               "base_ativa": list(enq.get("fonte_ativa") or [0, 0, sv.largura, sv.altura]),
               "fonte_ativa": list(enq.get("base_ativa") or [0, 0, bv.largura, bv.altura])}
        zoom = imagem.zoom_para_cobrir(inv, bv, inv["base_ativa"])
        if zoom > 1.0:
            inv = aspecto.aplicar_zoom(inv, zoom, inv["base_ativa"])
            msg(_t("A imagem da base cobre o quadro de \"%s\" com um zoom de %s%% (faltava um pouquinho numa borda).") % (
                fo.nome, ("%.1f" % ((zoom - 1) * 100)).replace(".", VIRGULA)))
    else:
        ba, fa = [0, 0, sv.largura, sv.altura], [0, 0, bv.largura, bv.altura]
        inv = imagem.transformacao(sv, ba, bv, fa, "encaixar")
        inv.update(base_ativa=ba, fonte_ativa=fa, modo="auto")
    try:
        entrel = imagem.detectar_entrelacamento(ferr, p.filme, cancelar)
    except core.Cancelado:
        raise
    except Exception:
        entrel = "desentrelacar" if bv.entrelacado else "progressivo"
    ganho = float(an.get("ganho_db", 0.0))
    bf = core.Fonte(id="base_original", caminho=p.filme.caminho, nome=p.filme.nome(), cor="#4e80d6")
    bf.analise = {"velocidade": 1.0, "entrelacamento": entrel, "enquadramento": inv, "ganho_db": -ganho,
                  "av_desloc": 0.0, "faixa_fonte": 0}
    novo.fontes = [bf]
    if fo.pela_imagem():
        novo = _formato_da_fonte_pela_imagem(p, fo, fs, novo, bf, an, msg)
        return igualar_base_a_fonte(ferr, p, fo, novo, bf, msg, cancelar)
    # faixas de audio: as mesmas da saida; nos pedacos da fonte, a faixa dela que ja tocava ali
    trechos_fonte = [x for x in p.linha if x.tipo == "fonte" and x.fonte == fonte_id]
    faixas = []
    for fx in p.faixas:
        if fx.tipo != "audio" or not fx.manter:
            continue
        esc = None
        for x in trechos_fonte:
            esc = escolha_audio(p, x, fx, ferr)
            if esc is not None:
                break
        pos_f = esc["faixa"] if esc else int(an.get("faixa_fonte", 0))
        if pos_f >= len(fs.audios):
            pos_f = 0
        a_base = p.filme.audios[fx.base_pos] if fx.base_pos is not None and fx.base_pos < len(p.filme.audios) \
            else None
        faixas.append(core.FaixaSaida(id=fx.id, tipo="audio", base_pos=pos_f,
                                      titulo=fx.titulo or (a_base.titulo if a_base else ""),
                                      idioma=fx.idioma or (a_base.idioma if a_base else ""), manter=True,
                                      padrao=fx.padrao, forcada=fx.forcada))
    if not fs.audios:
        faixas = []
    faixas += [x for x in core.faixas_padrao(fs) if x.tipo == "subtitle"]
    if any(x.tipo == "subtitle" and x.manter for x in p.faixas):
        msg(_t("AVISO: no formato da fonte, as legendas que saem são as da fonte (as da base ficam de fora)."))
    novo.faixas = faixas
    # a linha do tempo: base -> cena da "base original"; pedacos da fonte -> pedacos copiados dela
    n_f = core.quadros_totais(fs)
    linha = []
    for x in p.linha:
        if x.tipo == "base":
            seg = core.Segmento(tipo="fonte", ini=float(p.tempo_base(x.ini)), fim=float(p.tempo_base(x.fim)),
                                fonte=bf.id, nome=_t("Base original"))
            seg.audio = {fx.id: {"faixa": fx.base_pos or 0, "ganho_db": -ganho} for fx in p.faixas
                         if fx.tipo == "audio" and fx.manter and fx.base_pos is not None}
            linha.append(seg)
        else:
            i0 = max(0, min(n_f, novo.quadro_base(x.ini)))
            i1 = max(0, min(n_f, novo.quadro_base(x.fim)))
            if i1 > i0:
                linha.append(core.Segmento(tipo="base", ini=i0, fim=i1))
    novo.linha = linha
    novo.juntar_vizinhos()
    novo.alterado = False
    msg(_t("Vídeo final no formato de \"%s\": %s (os pedaços dela são copiados sem recodificar; os da base são "
        "recodificados e enquadrados nesse formato).") % (fo.nome, sv.rotulo()))
    return igualar_base_a_fonte(ferr, p, fo, novo, bf, msg, cancelar)


# ============================================================ base igualada a fonte (1.8)
PARES_AJUSTE = 16            # quadros iguais (base x fonte) medidos para igualar a base a fonte


def _quadro_rgb(ferr, projeto, seg, matriz, cancelar=None):
    """Um quadro (RGB, uint8, no tamanho do video final) de uma cena do projeto, pelo mesmo caminho do video final."""
    v = projeto.filme.video
    ent, cad, fonte, compor = filtro_peca_fonte(projeto, PecaFonte(seg=seg, n=1), ferr)
    graf = "[0:%d]%s,scale=flags=accurate_rnd+full_chroma_int:in_color_matrix=%s:in_range=tv,format=rgb24[v]" % (
        fonte.video.idx, ",".join(cad), matriz)
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-copyts"] + ent + [
        "-filter_complex", graf, "-map", "[v]", "-frames:v", "1", "-f", "rawvideo", "-"]
    rc, dados, err = core.rodar_bytes(cmd, cancelar)
    tam = v.largura * v.altura * 3
    if rc != 0 or len(dados) < tam:
        return None
    return np.frombuffer(dados[:tam], np.uint8).reshape(v.altura, v.largura, 3)


def _pares_para_ajuste(p, fo):
    """[(tempo na base, tempo na fonte)] de quadros iguais: o meio dos trechos "por cima" da fonte, sem velocidade."""
    fps0 = float(p.fps())
    cand = []
    for x in p.linha:
        if x.tipo != "fonte" or x.fonte != fo.id or not x.substitui or getattr(x, "reverso", False):
            continue
        if not x.sobreposicao:                                 # 1.9: reordenada = outra imagem que a da base ali
            continue
        r = float(core.velocidade_segmento(p, x))
        a, b = int(x.substitui[0]), int(x.substitui[1])
        if abs(r - 1.0) > 0.03 or b - a < 12:
            continue
        for fr in ((0.3, 0.7) if b - a >= 40 else (0.5,)):
            q = a + int((b - a) * fr)
            cand.append((float(p.tempo_base(q)), float(x.ini) + (q - a) / fps0 / r))
    if len(cand) > PARES_AJUSTE:
        idx = np.linspace(0, len(cand) - 1, PARES_AJUSTE).round().astype(int)
        cand = [cand[i] for i in sorted(set(idx))]
    return cand


def _reduzir(img, alvo=240):
    """Media em blocos ate ~alvo pixels de largura (o alinhamento fino deixa de importar para as cores)."""
    k = max(1, img.shape[1] // alvo)
    h, w = img.shape[0] // k * k, img.shape[1] // k * k
    x = img[:h, :w].astype(float).reshape(h // k, k, w // k, k, -1).mean(axis=(1, 3))
    return np.clip(np.round(x), 0, 255).astype(np.uint8)


def medir_ajuste_base(ferr, p, fo, novo, bf, msg=None, cancelar=None):
    """
    1.8: mede, nos quadros iguais, o ajuste de cores e de nitidez que deixa a base (no formato da fonte, com o
    enquadramento do video final) mais parecida com a fonte (EternalFanEdit_cores). None se nao der para medir.
    """
    msg = msg or (lambda m: None)
    v = novo.filme.video
    matriz = imagem.matriz_de_saida(v)
    pares_t = _pares_para_ajuste(p, fo)
    if len(pares_t) < 3:
        return None
    an = fo.analise or {}
    w, h = v.largura, v.altura
    ident = imagem.transformacao(v, [0, 0, w, h], v, [0, 0, w, h], "encaixar")
    ident.update(base_ativa=[0, 0, w, h], fonte_ativa=[0, 0, w, h], modo="auto")
    tmp = core.Fonte(id="__fonte_para_medir__", caminho=fo.caminho, nome=fo.nome)
    tmp.analise = {"velocidade": 1.0, "entrelacamento": an.get("entrelacamento", "progressivo"),
                   "enquadramento": ident, "ganho_db": 0.0, "av_desloc": 0.0, "faixa_fonte": 0}
    enq = (bf.analise or {}).get("enquadramento") or {}
    bx, by, bw, bh = enq.get("base_ativa") or [0, 0, w, h]
    mx, my = int(bw * 0.03), int(bh * 0.03)                   # longe das bordas da imagem
    x0, y0, x1, y1 = bx + mx, by + my, bx + bw - mx, by + bh - my
    novo.fontes.append(tmp)
    cor_pares, nit_pares = [], []
    dt = 1.0 / float(novo.fps())
    try:
        msg(_t("Igualando a base à fonte: medindo cores e nitidez em %d quadros iguais...") % len(pares_t))
        for tb, tf in pares_t:
            qb = _quadro_rgb(ferr, novo, core.Segmento(tipo="fonte", ini=tb, fim=tb + dt, fonte=bf.id), matriz,
                             cancelar)
            qf = _quadro_rgb(ferr, novo, core.Segmento(tipo="fonte", ini=tf, fim=tf + dt, fonte=tmp.id), matriz,
                             cancelar)
            if qb is None or qf is None:
                continue
            qb, qf = qb[y0:y1, x0:x1], qf[y0:y1, x0:x1]
            if qf.mean() < 12 or qf.std() < 6:                # tela preta / lisa: nao diz nada
                continue
            cor_pares.append((_reduzir(qb), _reduzir(qf)))
            # nitidez: o meio do quadro, em tamanho cheio (ate 960x540)
            hh, ww = qb.shape[:2]
            ch, cw = min(hh, 540), min(ww, 960)
            sy, sx = (hh - ch) // 2, (ww - cw) // 2
            nit_pares.append((qb[sy:sy + ch, sx:sx + cw], qf[sy:sy + ch, sx:sx + cw]))
    finally:
        novo.fontes.remove(tmp)
    if len(cor_pares) < 3:
        return None
    aj = {"versao": cores.VERSAO_AJUSTE, "pares": len(cor_pares)}
    c = cores.medir_cores(cor_pares)
    if c and c["depois"] < c["antes"] * (1.0 - cores.MELHORA_MIN):
        aj["cores"] = c
    # a nitidez e medida depois das cores (o contraste novo muda o detalhe)
    lumas = []
    for qb, qf in nit_pares:
        b = cores.aplicar_cores(qb, aj["cores"]) if aj.get("cores") else qb
        lumas.append((cores.luma(np.clip(b, 0, 255)), cores.luma(qf)))
    if len(lumas) > 6:                                         # 6 bastam (e a conta e pesada)
        lumas = [lumas[i] for i in np.linspace(0, len(lumas) - 1, 6).round().astype(int)]
    aj["nitidez"] = cores.medir_nitidez(lumas)
    return aj


def igualar_base_a_fonte(ferr, p, fo, novo, bf, msg=None, cancelar=None):
    """
    1.8: no video final no formato da fonte, os pedacos da base (que ja sao recodificados nesse formato) ganham as
    cores e a nitidez aproximadas das da fonte (Fonte.igualar_base). A medida fica guardada na analise da fonte
    ("ajuste_base") e so e refeita quando a fonte e analisada de novo ou o formato muda.
    """
    msg = msg or (lambda m: None)
    modo = getattr(fo, "igualar_base", core.IGUALAR_BASE_PADRAO) or core.IGUALAR_BASE_PADRAO
    v = novo.filme.video
    if modo == "nao" or v is None or v.hdr():
        return novo
    an = fo.analise if fo.analise is not None else {}
    enq = (bf.analise or {}).get("enquadramento") or {}
    chave = "%d|%s|%dx%d|%s" % (cores.VERSAO_AJUSTE, imagem.matriz_de_saida(v), v.largura, v.altura,
                                json.dumps(enq, sort_keys=True, default=str))
    aj = an.get("ajuste_base")
    if not aj or aj.get("chave") != chave:
        try:
            aj = medir_ajuste_base(ferr, p, fo, novo, bf, msg, cancelar)
        except core.Cancelado:
            raise
        except Exception as e:                                 # medir nao pode impedir o video de sair
            msg(_t("AVISO: não deu para igualar a base à fonte (%s); a base fica como está.") % e)
            aj = None
        aj = dict(aj or {"versao": cores.VERSAO_AJUSTE})
        aj["chave"] = chave
        an["ajuste_base"] = aj
        fo.analise = an
        p.alterado = True                                       # a medida vai junto quando o projeto for salvo
    if aj.get("cores") or float((aj.get("nitidez") or {}).get("forca") or 0) > 0:
        bf.ajuste_imagem = aj
        bf.igualar_base = modo
        msg(_t("Base igualada à fonte: %s.") % cores.descrever(aj, modo))
    else:
        msg(_t("Base e fonte já parecidas: a base fica como está."))
    return novo


def _formato_da_fonte_pela_imagem(p, fo, fs, novo, bf, an, msg):
    """
    1.6: projeto_no_formato_da_fonte para uma fonte sincronizada PELA IMAGEM (o mesmo clipe, outra musica). Diferente
    da fonte pelo som:
      - o SOM continua inteiro o da base original (o projeto novo le o som pelo plano do projeto original:
        audio_original), sem nenhuma emenda;
      - cada pedaco comeca no quadro (do formato novo) mais perto de onde ele comecava no filme original, contado do
        comeco (e nao somando a duracao arredondada de cada pedaco): com dezenas de pedacos curtos e quadros por
        segundo diferentes (30 x 29,97), a imagem nunca escorrega do som;
      - um pedaco com a velocidade dele (a edicao acelerou a cena) nao da para copiar: e recodificado da propria fonte
        na velocidade certa.
    """
    fps0, fps1 = p.fps(), novo.fps()
    n_f = core.quadros_totais(fs)
    w, h = fs.video.largura, fs.video.altura
    ident = imagem.transformacao(fs.video, [0, 0, w, h], fs.video, [0, 0, w, h], "encaixar")
    ident.update(base_ativa=[0, 0, w, h], fonte_ativa=[0, 0, w, h], modo="auto")
    # a propria fonte, com o mesmo id: os pedacos com velocidade propria e o som de alguma cena dela (inserida a mao)
    ff = core.Fonte(id=fo.id, caminho=fo.caminho, nome=fo.nome, cor=fo.cor)
    ff.analise = {"velocidade": 1.0, "entrelacamento": an.get("entrelacamento", "progressivo"),
                  "enquadramento": ident, "ganho_db": 0.0, "av_desloc": 0.0, "faixa_fonte": an.get("faixa_fonte", 0)}
    novo.fontes = [bf, ff]
    novo.opcoes["audio_base_desloc"] = 0.0
    faixas0, faixas = {}, []
    for fx in p.faixas:
        if fx.tipo != "audio" or not fx.manter:
            continue
        faixas0[fx.id] = fx
        faixas.append(core.FaixaSaida(id=fx.id, tipo="audio", base_pos=fx.base_pos, titulo=fx.titulo,
                                      idioma=fx.idioma, manter=True, padrao=fx.padrao, forcada=fx.forcada))
    faixas += [x for x in core.faixas_padrao(fs) if x.tipo == "subtitle"]
    if any(x.tipo == "subtitle" and x.manter for x in p.faixas):
        msg(_t("AVISO: no formato da fonte, as legendas que saem são as da fonte (as da base ficam de fora)."))
    novo.faixas = faixas
    novo.audio_original = (p, faixas0)
    linha, copiados, recod = [], 0, 0
    pos = [[x, int(round(Fraction(q0) / fps0 * fps1)), int(round(Fraction(q0 + n) / fps0 * fps1))]
           for x, q0, n in p.posicoes()]
    n0_orig = [N0 for _, N0, _ in pos]
    # 1.7: com o arredondamento para os quadros novos, um pedaco da fonte pode ganhar 1 quadro a mais do que ela
    # tem naquele trecho (o quadro seguinte da fonte: no Telepath, o PRETO depois do corte). Esse quadro passa para
    # o pedaco da base que vem depois (a base comeca 1 quadro antes, com a imagem dela daquele momento)
    for k, (x, N0, N1) in enumerate(pos[:-1]):
        if x.tipo == "fonte" and x.fonte == fo.id and pos[k + 1][0].tipo == "base":
            r = core.velocidade_segmento(p, x)
            cabe = int(round((float(x.fim) - float(x.ini)) * float(fps1) * r))
            if 0 < cabe < N1 - N0:
                pos[k][2] = pos[k + 1][1] = N0 + cabe
    for k_pos, (x, N0, N1) in enumerate(pos):
        m = N1 - N0
        if m <= 0:
            continue
        if x.tipo == "fonte" and x.fonte == fo.id:
            r = core.velocidade_segmento(p, x)
            reverso = getattr(x, "reverso", False)
            # 1.8: troca suave com a base original nas pontas (os quadros contados de novo nos quadros por segundo
            # novos); o que fica por baixo e a base original no mesmo momento
            mist = getattr(x, "mistura", None) or {}
            ki = min(m // 2, int(round(int(mist.get("ini", 0)) * float(fps1) / float(fps0))))
            kf = min(m // 2, int(round(int(mist.get("fim", 0)) * float(fps1) / float(fps0))))
            t_ref = float(p.tempo_base(x.substitui[0])) if x.substitui else 0.0
            if abs(r - 1.0) < 1e-9 and m <= n_f and not reverso:
                i0 = max(0, min(n_f - m, novo.quadro_base(x.ini)))
                if ki:
                    t0 = float(novo.tempo_base(i0))
                    linha.append(core.Segmento(tipo="fonte", ini=t0, fim=t0 + float(Fraction(ki) / fps1), fonte=ff.id,
                                               nome=x.nome or fo.nome, mistura={"ini": ki, "fim": 0, "fonte": bf.id,
                                                                                "t": t_ref}))
                    recod += ki
                if m - ki - kf > 0:
                    linha.append(core.Segmento(tipo="base", ini=i0 + ki, fim=i0 + m - kf))
                    copiados += m - ki - kf
                if kf:
                    t0 = float(novo.tempo_base(i0 + m - kf))
                    linha.append(core.Segmento(tipo="fonte", ini=t0, fim=t0 + float(Fraction(kf) / fps1), fonte=ff.id,
                                               nome=x.nome or fo.nome,
                                               mistura={"ini": 0, "fim": kf, "fonte": bf.id,
                                                        "t": t_ref + float(Fraction(m - kf) / fps1)}))
                    recod += kf
                continue
            dur = Fraction(m) / fps1 / core.frac(r)
            mistura = {"ini": ki, "fim": kf, "fonte": bf.id, "t": t_ref} if (ki or kf) else None
            if reverso:
                # 1.7: de tras para frente: comeca no mesmo quadro (fim) e volta a duracao nova
                fim = core.frac(x.fim)
                linha.append(core.Segmento(tipo="fonte", ini=float(fim - dur), fim=float(fim), fonte=ff.id,
                                           nome=x.nome or fo.nome, velocidade=r, tom=x.tom or "fita", reverso=True,
                                           mistura=mistura))
                recod += m
                continue
            ini = core.frac(x.ini)
            linha.append(core.Segmento(tipo="fonte", ini=float(ini), fim=float(ini + dur),
                                       fonte=ff.id, nome=x.nome or fo.nome, velocidade=r, tom=x.tom or "fita",
                                       mistura=mistura))
            recod += m
        else:
            ini = core.frac(p.tempo_base(x.ini)) if x.tipo == "base" else None
            if ini is None:
                raise core.ErroFanEdit(_t("Pedaço inesperado na linha do tempo: %s") % (x.nome or x.id))
            # comeca antes quando recebeu o quadro a mais do pedaco da fonte de antes (acima)
            ini -= Fraction(n0_orig[k_pos] - N0) / fps1
            linha.append(core.Segmento(tipo="fonte", ini=float(ini), fim=float(ini + Fraction(m) / fps1),
                                       fonte=bf.id, nome=_t("Base original")))
            recod += m
    novo.linha = linha
    novo.alterado = False
    msg(_t("Vídeo final no formato de \"%s\": %s. %s de imagem copiados dela sem recodificar; %s recodificados (a "
        "base onde a fonte não tem a cena e os pedaços que a edição acelerou). O som é o da base, inteiro.") % (
            fo.nome, fs.video.rotulo(), core.fmt_duracao(copiados / float(fps1)),
            core.fmt_duracao(recod / float(fps1))))
    return novo


def gerar(ferr, projeto, saida, msg=None, prog=None, cancelar=None, conferir=True, manter_tmp=False):
    """Gera o fan edit completo em `saida` (MKV). Devolve Resultado."""
    t_ini = time.monotonic()
    msg = msg or (lambda m: None)
    prog_total = prog or (lambda f: None)
    p = projeto
    moldura = p.opcoes.get("moldura") or "base"
    if moldura not in MOLDURAS:
        moldura = "base"
    # com a moldura, o video inteiro ainda e gravado de novo no fim: a montagem vai ate a metade da barra
    prog = (lambda f: prog_total(0.5 * f)) if moldura != "base" else prog_total
    p.ferr = ferr
    if p.filme is None:
        raise core.ErroFanEdit(_t("Escolha o arquivo base primeiro."))
    if not p.filme.n_quadros:
        core.medir_video(ferr, p.filme, cancelar)
    problemas, avisos = core.checar_recursos(ferr)
    if problemas:
        raise core.ErroFanEdit("\n".join(problemas))
    v = p.filme.video
    problema = core.codificador_da_base(ferr, v.codec)
    if problema:
        raise core.ErroFanEdit(problema)
    if os.path.abspath(saida) == os.path.abspath(p.filme.caminho):
        raise core.ErroFanEdit(_t("O arquivo de saída não pode ser o próprio arquivo base."))
    pasta = os.path.dirname(os.path.abspath(saida)) or "."
    tmp = os.path.join(pasta, "." + os.path.splitext(os.path.basename(saida))[0] + ".efe_tmp")
    os.makedirs(tmp, exist_ok=True)
    livre = espaco_livre(pasta)
    estimado = int(p.filme.tamanho * 2.1)
    if moldura != "base":
        # o video inteiro gravado de novo: sem perda, um clipe do YouTube fica umas 30 vezes maior (Alice: 12,5 -> 368 MB)
        estimado += int(p.filme.tamanho * (30 if qualidade_efetiva(p) == "sem_perda" else 12))
    if livre is not None and livre < estimado:
        msg(_t("AVISO: pouco espaço livre em %s (%.1f GB livres; o EternalFanEdit pode precisar de uns %.1f GB durante a "
            "geração: a cópia das partes da base + o arquivo final).") % (pasta, livre / 1e9, estimado / 1e9))
    res = Resultado(arquivo=saida, plano=None)
    try:
        # ---------------------------------------------------------- plano
        msg(_t("Planejando as emendas (lendo os quadros-chave da base perto de cada emenda)..."))
        plan = Planejador(ferr, p, tmp, msg, cancelar)
        plano = plan.planejar()
        res.plano = plano
        for k, tipo, ponte in plano.voltas:
            msg(_t("   a base volta em %s (quadro-chave %s, %d quadro(s) de ponte recodificados)") % (
                core.fmt_tempo(p.tempo_base(k)), tipo, ponte))
        msg(plano.resumo())
        for a in plano.avisos:
            msg(_t("AVISO: ") + a)
        prog(0.05)
        fps = p.fps()
        total_s = float(Fraction(plano.total) / fps)
        # ---------------------------------------------------------- audio e legendas da base (uma passada so)
        faixas_a = [x for x in p.faixas if x.tipo == "audio" and x.manter]
        faixas_s = [x for x in p.faixas if x.tipo == "subtitle" and x.manter]
        mka = os.path.join(tmp, "audio_base.mka")
        mapa_mka = {}
        cmd = ["-v", "error", "-nostats", "-progress", "pipe:2", "-copyts"]
        if p.filme.anexos:
            cmd += ["-dump_attachment:t", ""]
        cmd += ["-i", p.filme.caminho]
        pos_base = sorted({x.base_pos for x in faixas_a if x.base_pos is not None})
        fa_filme = filme_do_audio(p)
        # 1.6: o som vem de outro arquivo (a base original, no formato de uma fonte pela imagem): lido direto dele
        direto = audio_base_direto(fa_filme) or fa_filme is not p.filme
        if direto:
            # MP4/MOV: o montador le cada faixa direto da base (veja audio_base_direto)
            mka = fa_filme.caminho
            mapa_mka = {pb: "0:a:%d" % pb for pb in pos_base}
            pos_base = []
        if pos_base:
            for j, pb in enumerate(pos_base):
                cmd += ["-map", "0:a:%d" % pb]
                mapa_mka[pb] = "0:a:%d" % j
            cmd += ["-c", "copy", "-f", "matroska", mka]
        legs = []
        for x in faixas_s:
            if x.base_pos is None or x.base_pos >= len(p.filme.legendas):
                continue
            fl = p.filme.legendas[x.base_pos]
            if fl.codec in ("subrip", "srt"):
                arq, opc = os.path.join(tmp, "leg_%s.srt" % x.id), ["-c:s", "copy", "-f", "srt"]
            elif fl.codec in ("ass", "ssa"):
                arq, opc = os.path.join(tmp, "leg_%s.ass" % x.id), ["-c:s", "copy", "-f", "ass"]
            elif fl.codec in ("webvtt", "mov_text", "text"):
                arq, opc = os.path.join(tmp, "leg_%s.srt" % x.id), ["-c:s", "srt", "-f", "srt"]
            elif fl.codec in core.LEGENDAS_PGS:
                arq, opc = os.path.join(tmp, "leg_%s.sup" % x.id), ["-c:s", "copy", "-f", "sup"]
            else:
                msg(_t("AVISO: a legenda %s (%s) não pode ser reposicionada e fica de fora.") % (fl.rotulo(), fl.codec))
                continue
            cmd += ["-map", "0:s:%d" % x.base_pos] + opc + [arq]
            legs.append((x, fl, arq))
        if pos_base or legs:
            msg(_t("Lendo o áudio e as legendas da base (uma passada pelo arquivo)...") if pos_base else
                _t("Lendo as legendas da base..."))
            core.ffmpeg_ou_erro(ferr, cmd, cancelar, ao_erro=_progresso_ffmpeg(prog, p.filme.duracao, 0.05, 0.13),
                                explicacao=_t("Não consegui ler o áudio/legendas da base"), cwd=tmp)
        capas = extrair_capas(ferr, p.filme, os.path.join(tmp, "capas"), cancelar, msg)
        prog(0.18)
        # ---------------------------------------------------------- video
        n_partes = len(plano.partes)
        feitos = 0
        qualidade = qualidade_efetiva(p)
        exato = sem_perda_exato(p)
        conf_blocos = ConferenciaBloco()          # soma das conferencias dos blocos (modo sem perda)
        if any(pt.tipo != "copia" for pt in plano.partes):
            msg(texto_qualidade(p, qualidade))
        for i, pt in enumerate(plano.partes):
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            pt.arquivo = "parte%04d.mkv" % i
            caminho = os.path.join(tmp, pt.arquivo)
            if pt.tipo == "copia":
                msg(_t("Parte %d/%d: copiando a base sem perda (%s → %s)...") % (
                    i + 1, n_partes, core.fmt_tempo(p.tempo_base(pt.a)), core.fmt_tempo(p.tempo_base(pt.b))))
                depois_bloco = i > 0
                copiar_base(ferr, p, pt.a, pt.b, caminho, depois_bloco or (n_partes > 1), cancelar)
            else:
                descr = ", ".join((_t("cena \"%s\"") % (pc.seg.nome or _t("sem nome"))) if isinstance(pc, PecaFonte) else
                                  (_t("%d quadro(s) da base") % pc.n) for pc in pt.pecas)
                msg(_t("Parte %d/%d: recodificando %s (%s)...") % (i + 1, n_partes, descr,
                                                              core.fmt_duracao(float(Fraction(pt.n) / fps))))
                n = pt.n
                gravar_bloco(ferr, p, pt, caminho, cancelar,
                             ao_erro=_progresso_ffmpeg(lambda f: prog(0.18 + 0.45 * (feitos + f * pt.n) /
                                                                      max(1, plano.total)),
                                                       float(Fraction(n) / fps), 0, 1, n_quadros=n))
                obtidos = contar_quadros(ferr, caminho, cancelar)
                if obtidos != n:
                    raise core.ErroFanEdit(_t("A parte %d saiu com %d quadros em vez de %d.") % (i + 1, obtidos, n))
                if qualidade == "sem_perda" and conferir:
                    cb = conferir_bloco(ferr, p, pt, caminho, cancelar)
                    conf_blocos = conf_blocos.somar(cb)
                    if not cb.ok(exato, v.codec):
                        msg(_t("   ATENÇÃO na parte %d: %s.") % (i + 1, cb.texto(exato)))
            feitos += pt.n
            prog(0.18 + 0.45 * feitos / max(1, plano.total))
        lista = os.path.join(tmp, "partes.txt")
        escrever_lista(lista, [(pt.arquivo, pt.n, fps) for pt in plano.partes])
        # ---------------------------------------------------------- audio
        audios = []
        bits_de = {}
        for j, x in enumerate(faixas_a):
            if x.base_pos is not None:
                fa = fa_filme.audios[x.base_pos]
                sr = fa.taxa or 48000
                canais = fa.canais or 2
                layout = fa.layout or layout_padrao(canais)
                bits = fa.bits if (fa.bits in (16, 24) and (fa.codec.startswith("pcm") or fa.codec in
                                                            ("flac", "truehd", "mlp", "alac") or
                                                            (fa.codec == "dts" and "MA" in (fa.perfil or "")))) else 24
                if fa.codec == "flac" and fa.bits == 16:
                    bits = 16
            else:
                sr, canais, layout, bits = 48000, 2, "stereo", 24
            arq = os.path.join(tmp, "audio_%s.flac" % x.id)
            msg(_t("Montando o áudio %d/%d: %s...") % (j + 1, len(faixas_a), x.titulo or x.idioma or x.id))
            ini, peso = 0.63 + 0.2 * j / max(1, len(faixas_a)), 0.2 / max(1, len(faixas_a))
            n = montar_faixa(ferr, p, x, arq, mka, mapa_mka.get(x.base_pos, "0:a:0"), sr, layout, canais, bits, msg,
                             lambda f, ini=ini, peso=peso: prog(ini + peso * f), cancelar,
                             total_amostras=int(round(total_s * sr)))
            audios.append((x, arq, sr, n))
            bits_de[x.id] = bits
        prog(0.83)
        # ---------------------------------------------------------- legendas e capitulos
        leg_saida = []
        for x, fl, arq in legs:
            if not os.path.isfile(arq):
                continue
            ext = os.path.splitext(arq)[1]
            novo = os.path.join(tmp, "saida_" + os.path.basename(arq))
            if ext == ".sup":
                n = retimar_pgs(p, arq, novo)
            else:
                n = retimar_texto(p, arq, novo, "srt" if ext == ".srt" else "ass", x)
            leg_saida.append((x, fl, novo))
            msg(_t("%s: %d entradas reposicionadas.") % (fl.rotulo(curto=True), n))
        caps = capitulos_saida(p, p.opcoes.get("capitulos_cenas", False))
        arq_caps = os.path.join(tmp, "capitulos.txt")
        escrever_capitulos(arq_caps, caps, total_s)
        prog(0.85)
        # ---------------------------------------------------------- juntar tudo
        msg(_t("Juntando vídeo, áudio, legendas e capítulos no arquivo final..."))
        parcial = nome_parcial(saida)
        cmd = ["-v", "error", "-nostats", "-progress", "pipe:2", "-f", "concat", "-safe", "0", "-i", lista]
        for x, arq, sr, n in audios:
            cmd += ["-i", arq]
        for x, fl, arq in leg_saida:
            cmd += ["-i", arq]
        cmd += ["-f", "ffmetadata", "-i", arq_caps]
        i_caps = 1 + len(audios) + len(leg_saida)
        cmd += ["-map", "0:v:0"]
        for k in range(len(audios)):
            cmd += ["-map", "%d:a:0" % (1 + k)]
        for k in range(len(leg_saida)):
            cmd += ["-map", "%d:s:0" % (1 + len(audios) + k)]
        cmd += ["-c", "copy", "-map_metadata", "-1", "-map_chapters", str(i_caps) if caps else "-1"]
        # horarios de decodificacao (dts) refeitos: as partes podem ter atrasos de reordenacao diferentes (a base
        # com uma estrutura de quadros B, um bloco com outra, ou com nenhum), e um dts que volta para tras na juncao
        # faz o FFmpeg "consertar" e estragar os horarios de exibicao. Os horarios de exibicao (pts) ficam como estao.
        cmd += ["-bsf:v", bsf_dts_crescente(fps)]
        # anexos (fontes das legendas ASS)
        for an in p.filme.anexos:
            nome = an.nome_anexo
            caminho_an = os.path.join(tmp, nome) if nome else ""
            if nome and os.path.isfile(caminho_an):
                cmd += ["-attach", caminho_an]
        n_anexo = 0
        for an in p.filme.anexos:
            if an.nome_anexo and os.path.isfile(os.path.join(tmp, an.nome_anexo)):
                cmd += ["-metadata:s:t:%d" % n_anexo, "mimetype=%s" % (an.mimetype or
                                                                       "application/x-truetype-font")]
                n_anexo += 1
        # capas (attached_pic): voltam como anexo, com o mesmo nome e tipo
        for arq_capa, nome_capa, mime_capa in capas:
            cmd += ["-attach", arq_capa, "-metadata:s:t:%d" % n_anexo, "mimetype=%s" % mime_capa,
                    "-metadata:s:t:%d" % n_anexo, "filename=%s" % nome_capa]
            n_anexo += 1
        titulo = p.opcoes.get("titulo") or p.filme.tags.get("title") or p.filme.tags.get("TITLE") or ""
        if titulo:
            cmd += ["-metadata", "title=%s" % titulo]
        cmd += ["-metadata", "ETERNALFANEDIT_VERSAO=%s" % core.VERSAO_NUCLEO,
                "-metadata", "ETERNALFANEDIT_BASE=%s" % os.path.basename(p.filme.caminho)]
        vb = p.filme.video
        if vb.idioma:
            cmd += ["-metadata:s:v:0", "language=%s" % vb.idioma]
        if vb.titulo:
            cmd += ["-metadata:s:v:0", "title=%s" % vb.titulo]
        cmd += ["-disposition:v:0", "default"]
        for k, (x, arq, sr, n) in enumerate(audios):
            cmd += ["-metadata:s:a:%d" % k, "language=%s" % (x.idioma or "und"),
                    "-metadata:s:a:%d" % k, "title=%s" % (x.titulo or "")]
            cmd += ["-disposition:a:%d" % k, _disposicao(x, filme_do_audio(p).audios[x.base_pos]
                                                         if x.base_pos is not None else None)]
        for k, (x, fl, arq) in enumerate(leg_saida):
            cmd += ["-metadata:s:s:%d" % k, "language=%s" % (x.idioma or "und"),
                    "-metadata:s:s:%d" % k, "title=%s" % (x.titulo or "")]
            cmd += ["-disposition:s:%d" % k, _disposicao(x, fl)]
        if suporta_default_mode(ferr):
            cmd += ["-default_mode", "passthrough"]
        cmd += ["-f", "matroska", parcial]
        core.ffmpeg_ou_erro(ferr, cmd, cancelar, ao_erro=_progresso_ffmpeg(prog, total_s, 0.85, 0.07),
                            explicacao=_t("Falhou a junção final"))
        prog(0.92)
        # ---------------------------------------------------------- conferencia
        if conferir:
            msg(_t("Conferindo o arquivo gerado (cada emenda, quadro a quadro)..."))
            res.conferencia = conferir_arquivo(ferr, p, plano, parcial, tmp, audios, msg, cancelar,
                                               lambda f: prog(0.92 + 0.07 * f), bits_de)
            if conf_blocos.n:
                res.conferencia.append((conf_blocos.ok(exato, p.filme.video.codec), conf_blocos.texto(exato)))
                c = res.conferencia[-1]
                msg(("   OK      " if c[0] else "   FALHOU  ") + c[1])
            falhas = [c for c in res.conferencia if not c[0]]
            if falhas:
                raise core.ErroConferencia(_t("A conferência encontrou problemas:\n") +
                                           "\n".join("  " + c[1] for c in falhas), parcial)
        # ---------------------------------------------------------- moldura do video final (1.3.3)
        if moldura != "base":
            com_moldura = os.path.join(tmp, "moldura.mkv")
            mol = reenquadrar_saida(ferr, p, parcial, com_moldura, moldura, msg,
                                    lambda f: prog_total(0.5 + 0.5 * f), cancelar, conferir)
            res.moldura = mol
            if mol.get("feito"):
                os.replace(com_moldura, parcial)
                if mol.get("conferencia"):
                    res.conferencia.append(mol["conferencia"])
                    ok, txt = mol["conferencia"]
                    msg(("   OK      " if ok else "   FALHOU  ") + txt)
                    if not ok:
                        raise core.ErroConferencia(_t("A conferência encontrou problemas:\n  ") + txt, parcial)
        if os.path.exists(saida):
            os.replace(parcial, saida)
        else:
            os.rename(parcial, saida)
        prog(1.0)
        res.segundos = time.monotonic() - t_ini
        res.avisos = list(plano.avisos)
        return res
    finally:
        if not manter_tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def _disposicao(x, f_base):
    marcas = []
    if x.padrao:
        marcas.append("default")
    if x.forcada:
        marcas.append("forced")
    if f_base is not None:
        for k in ("original", "comment", "dub", "hearing_impaired", "visual_impaired", "captions", "descriptions"):
            if f_base.disposicao.get(k) and k not in marcas:
                marcas.append(k)
    return "+".join(marcas) or "0"


_DEFAULT_MODE = {}


def suporta_default_mode(ferr):
    if ferr.ffmpeg in _DEFAULT_MODE:
        return _DEFAULT_MODE[ferr.ffmpeg]
    texto = core._ajuda(ferr, "muxer=matroska")
    ok = "default_mode" in texto
    _DEFAULT_MODE[ferr.ffmpeg] = ok
    return ok


# ============================================================ conferencia
def conferir_arquivo(ferr, p, plano, arquivo, tmp, audios, msg, cancelar, prog, bits_de=None):
    """
    Confere o arquivo final: quantidade de quadros, quadros da base em volta de cada emenda (MD5 identico ao da base
    original), quadros dos blocos (identicos ao bloco), audio da base identico, duracoes.
    Devolve [(ok, texto)].
    """
    res = []
    bits_de = bits_de or {}
    fps = p.fps()
    n = contar_quadros(ferr, arquivo, cancelar)
    res.append((n == plano.total, _t("Quadros de vídeo: %d (esperado %d)") % (n, plano.total)))
    partes = plano.partes
    N = 36
    ind = IndiceBase(ferr, p, cancelar)
    for i, pt in enumerate(partes):
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        prog(0.8 * i / max(1, len(partes)))
        if pt.tipo != "copia":
            continue
        trechos = [(pt.a, min(pt.b, pt.a + N))]
        if pt.b - pt.a > N:
            trechos.append((max(pt.a, pt.b - N), pt.b))
        for a, b in trechos:
            esperado = _md5_base_verdade(ferr, p, ind, a, b, cancelar)
            q_a = pt.q0 + (a - pt.a)
            obtido = _md5_saida(ferr, arquivo, p, partes, q_a, q_a + (b - a), cancelar)
            ok = bool(esperado) and None not in esperado and obtido == esperado
            res.append((ok, _t("Emenda: base %s → %s (%d quadros) %s") % (
                core.fmt_tempo(p.tempo_base(a)), core.fmt_tempo(p.tempo_base(b)), b - a,
                _t("idênticos à base") if ok else _t("DIFERENTES da base"))))
    # audio: duracao e as partes da base identicas
    for x, arq, sr, n_am in audios:
        esperado = int(round(float(Fraction(plano.total) / fps) * sr))
        res.append((abs(n_am - esperado) <= 1, _t("Áudio %s: %s (esperado %s)") % (
            x.titulo or x.id, core.fmt_duracao(n_am / sr), core.fmt_duracao(esperado / sr))))
        ok_amostras = _conferir_audio_base(ferr, p, x, arq, sr, cancelar, bits_de.get(x.id, 24))
        if ok_amostras is not None:
            res.append(ok_amostras)
    prog(1.0)
    for ok, texto in res:
        msg(("   OK      " if ok else "   FALHOU  ") + texto)
    return res


def _md5_base_verdade(ferr, p, ind, a, b, cancelar):
    chaves = ind.chaves(max(0, a - 400), a)
    antes = [k for k in chaves if k <= a]
    ini = antes[-3] if len(antes) >= 3 else (antes[0] if antes else 0)
    t_ini = float(p.tempo_base(ini)) - 0.5 / float(p.fps())
    return md5_quadros(ferr, p.filme.caminho, p.filme.video.pos, t_ini, b - ini + 2, p.quadro_base, a, b,
                       cancelar)


def _md5_saida(ferr, arquivo, p, partes, q0, q1, cancelar):
    """
    MD5 dos quadros [q0, q1) do arquivo final, decodificando com o estado certo: logo depois de um bloco, a partir
    do ultimo quadro do bloco (um IDR); no meio de uma copia, uns segundos antes (como quem pula no filme).
    """
    fps = p.fps()
    parte = None
    for i, pt in enumerate(partes):
        if pt.q0 <= q0 < pt.q0 + pt.n:
            parte = (i, pt)
    inicio = q0
    if parte is not None:
        i, pt = parte
        if q0 - pt.q0 < 300:
            inicio = pt.q0 - 1 if (i > 0 and partes[i - 1].tipo == "bloco") else pt.q0
        else:
            inicio = q0 - 150
    inicio = max(0, inicio)
    t_ini = float(Fraction(inicio) / fps) - 0.25 / float(fps)
    return md5_quadros(ferr, arquivo, 0, t_ini, q1 - inicio + 4, lambda t: int(round(t * float(fps))), q0, q1,
                       cancelar)


def _conferir_audio_base(ferr, p, x, arq, sr, cancelar, bits=24):
    """
    Um trecho do meio do maior pedaco da base: as amostras da saida tem de ser identicas as da base (na resolucao
    gravada: 24 ou 16 bits). Num codec com perdas (AC3, DTS...), o decodificador precisa de uns quadros depois de um
    pulo para chegar ao mesmo som: o comeco da leitura nao entra na comparacao.
    """
    if x.base_pos is None or getattr(p, "audio_original", None) is not None:
        return None
    fps = p.fps()
    maior = None
    for s_, q0, n in p.posicoes():
        if s_.tipo == "base" and (maior is None or n > maior[2]):
            maior = (s_, q0, n)
    if maior is None or maior[2] < 5 * float(fps):
        return None
    s_, q0, n = maior
    meio = n // 2
    t_saida = float(Fraction(q0 + meio) / fps)
    t_base = float(p.tempo_base(s_.ini + meio)) + float(p.opcoes.get("audio_base_desloc", 0.0) or 0.0)
    fa = p.filme.audios[x.base_pos]
    c = fa.canais or 2
    folga = 0.25

    def ler(caminho, mapa, t, do_comeco=False):
        if do_comeco:
            # 1.11.1: LPCM do DVD: lido do comeco, como na montagem (um pulo no meio dele pode sair como ruido), com o
            # mesmo filtro de horarios; a amostra 0 e o tempo 0 do arquivo
            i0 = int(round(max(0.0, t - folga) * sr))
            cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-copyts", "-i", caminho, "-map", mapa,
                   "-af", core.af_horarios(fa.codec) + ",aformat=sample_fmts=s32:sample_rates=%d" % sr,
                   "-t", core.dec(t + 1.0 + folga), "-f", "s32le", "pipe:1"]
            rc, dados, err = core.rodar_bytes(cmd, cancelar)
            k = len(dados) // (4 * c)
            a = np.frombuffer(dados[:k * 4 * c], "<i4").reshape(k, c)[i0:]
            return a & np.int32(~((1 << (32 - bits)) - 1))
        # -seek_timestamp: t e o horario do arquivo (num arquivo que comeca em -0,021 s, como os com AAC, o -ss
        # comum somaria o comeco e leria 21 ms fora do lugar)
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-seek_timestamp", "1", "-ss",
               core.dec(max(0.0, t - folga)), "-i", caminho, "-map", mapa, "-t", core.dec(1.0 + folga), "-af", "aformat=sample_fmts=s32",
               "-f", "s32le", "pipe:1"]
        rc, dados, err = core.rodar_bytes(cmd, cancelar)
        k = len(dados) // (4 * c)
        a = np.frombuffer(dados[:k * 4 * c], "<i4").reshape(k, c)
        # a resolucao gravada no FLAC: os bits de baixo nao existem
        return a & np.int32(~((1 << (32 - bits)) - 1))
    try:
        a = ler(p.filme.caminho, "0:a:%d" % x.base_pos, t_base, do_comeco=fa.codec in LPCM_SEM_PULO)
        b = ler(arq, "0:a:0", t_saida)
    except Exception:
        return None
    pula = int(0.15 * sr)
    L = min(len(a), len(b)) - pula - 200
    if L < sr // 4:
        return None
    nome = x.titulo or x.id
    melhor = None
    for d in range(-96, 97):            # os dois pulos (-ss) podem cair ate meio milissegundo diferentes
        y0 = pula + d
        if y0 < 0 or y0 + L > len(b):
            continue
        aa, bb = a[pula:pula + L], b[y0:y0 + L]
        if np.array_equal(aa, bb):
            return (True, _t("Áudio %s: amostras da base idênticas (bit a bit)") % nome)
        dif = np.abs(aa.astype(np.int64) - bb)
        m = float(dif.max())
        if melhor is None or m < melhor[0]:
            melhor = (m, float(dif.mean()))
    if melhor is None:
        return None
    perdas = not (fa.codec in ("flac", "alac", "truehd", "mlp", "tta", "wavpack") or fa.codec.startswith("pcm_"))
    if perdas:
        # AC3/E-AC3 (dither) e AAC (substituicao por ruido) usam numeros aleatorios ao decodificar: um trecho lido com
        # pulo nunca sai bit a bit igual a leitura continua (que foi a usada na montagem). Confere que e o mesmo som,
        # no mesmo lugar e no mesmo volume.
        melhor_c = None
        for d in range(-96, 97):
            y0 = pula + d
            if y0 < 0 or y0 + L > len(b):
                continue
            aa = a[pula:pula + L].astype(np.float64).ravel()
            bb = b[y0:y0 + L].astype(np.float64).ravel()
            den = np.sqrt((aa * aa).sum() * (bb * bb).sum())
            if den <= 0:
                continue
            c = float((aa * bb).sum() / den)
            if melhor_c is None or c > melhor_c[0]:
                melhor_c = (c, 10 * np.log10(max((bb * bb).sum(), 1.0) / max((aa * aa).sum(), 1.0)), d)
        # o lugar tem de ser o mesmo (o pico da semelhanca longe da beira da busca, a menos de 1 ms); o AAC preenche
        # algumas faixas com ruido aleatorio ao decodificar (PNS), entao a semelhanca de um trecho lido com pulo fica
        # um pouco abaixo de 1 mesmo com o som certo
        limite = 0.99 if fa.codec in ("aac", "aac_latm", "opus", "vorbis") else 0.999
        if melhor_c is not None and melhor_c[0] > limite and abs(melhor_c[1]) < 0.05 and abs(melhor_c[2]) <= 48:
            return (True, _t("Áudio %s: o mesmo som da base, no mesmo lugar e volume (semelhança %.4f; codec com perdas "
                          "decodificado do começo)") % (nome, melhor_c[0]))
        return (False, _t("Áudio %s: som DIFERENTE da base (semelhança %.4f)") % (nome, melhor_c[0] if melhor_c else 0))
    pico_db = 20 * np.log10(max(melhor[0], 1.0) / 2 ** 31)
    return (False, _t("Áudio %s: amostras da base DIFERENTES da base (%.0f dB)") % (nome, pico_db))


# ============================================================ moldura do video final (1.3.3)
MOLDURAS = ("base", "bordas", "cortar", "ajustar")


def _so_no_video_principal(args):
    """Os argumentos do codificador valendo so para o video principal (-c:v -> -c:v:0...): a capa embutida (uma faixa
    de "video" attached_pic) continua copiada."""
    res = []
    for i, a in enumerate(args):
        if i % 2 == 0 and a.startswith("-"):
            if a.endswith(":v"):
                a += ":0"
            elif ":" not in a:
                a += ":v:0"
        res.append(a)
    return res


def filtro_moldura(escolha):
    """crop + setsar da escolha (aspecto.opcoes_moldura)."""
    x, y, w, h = escolha["area"]
    sar = Fraction(escolha["sar"] or "1")
    return "crop=%d:%d:%d:%d,setsar=%d/%d" % (w, h, x, y, sar.numerator, sar.denominator)


def reenquadrar_saida(ferr, projeto, entrada, saida, modo, msg=None, prog=None, cancelar=None, conferir=True):
    """
    A moldura do video final: tira as bordas pretas e, se pedido, enche o 4:3 cortando a sobra ("cortar") ou mudando o
    formato do pixel ("ajustar", so ate aspecto.AJUSTE_MAXIMO: nenhum pixel e refeito, o player estica na tela). A
    imagem e medida no PROPRIO arquivo pronto (num remux de varias fontes, cada trecho pode ter a imagem num lugar).
    Corte nao se faz sem recodificar (o AV1 nem tem como marcar um corte; no H.264/HEVC o MKV continuaria com o
    tamanho antigo e alguns players esticariam a imagem): o video inteiro e gravado de novo no formato da base, na
    qualidade escolhida (sem perda: cada pixel que fica sai identico, conferido quadro a quadro). Som, legendas,
    capitulos, anexos e capa sao copiados.
    Devolve {"feito": bool, "modo": o usado, "textos": [...], "conferencia": (ok, texto) ou None}.
    """
    msg = msg or (lambda m: None)
    prog = prog or (lambda f: None)
    filme = core.sondar(entrada, ferr, cache=False)
    v = filme.video
    msg(_t("Medindo a imagem do vídeo pronto (bordas pretas)..."))
    m = aspecto.medir_moldura(ferr, filme, cancelar=cancelar)
    msg("   " + aspecto.descrever_moldura(m))
    ops = aspecto.opcoes_moldura(m)
    usado = modo
    if not ops[modo]["pode"]:
        usado = "bordas" if (modo != "bordas" and ops["bordas"]["pode"]) else "base"
        msg(_t("AVISO: %s. Fica %s.") % (ops[modo]["texto"].replace(_t(": NÃO ("), _t(" não dá (")).rstrip(".") if
                                     ops[modo]["texto"] else modo,
                                     _t("só sem as bordas") if usado == "bordas" else _t("como está")))
    if usado == "base":
        return {"feito": False, "modo": "base", "medida": m, "conferencia": None}
    esc = ops[usado]
    msg(_t("Imagem do vídeo final: %s.") % esc["texto"])
    x, y, w, h = esc["area"]
    qualidade = qualidade_efetiva(projeto)
    cod, args = parametros_codificador(projeto, inteiro=True)
    msg(_t("Gravando o vídeo inteiro de novo com a moldura (%s; %dx%d)...") % (
        {"sem_perda": _t("sem perda"), "minima": _t("quase sem perda")}.get(qualidade, "CRF"), w, h))
    # so o video principal e as outras faixas: com -map 0 a capa (attached_pic) viraria uma faixa de video comum de um
    # quadro so; ela volta como anexo, como em gerar()
    capas = extrair_capas(ferr, filme, os.path.join(os.path.dirname(os.path.abspath(saida)), "capas_moldura"),
                          cancelar, msg)
    cmd = ["-v", "error", "-nostats", "-progress", "pipe:2", "-i", entrada, "-map", "0:%d" % v.idx]
    for tipo in ("a", "s", "d", "t"):
        cmd += ["-map", "0:%s?" % tipo]
    cmd += ["-c", "copy", "-map_metadata", "0", "-map_chapters", "0", "-filter:v:0", filtro_moldura(esc)] + \
        _so_no_video_principal(args)
    n_anexo = len(filme.anexos)
    for arq_capa, nome_capa, mime_capa in capas:
        cmd += ["-attach", arq_capa, "-metadata:s:t:%d" % n_anexo, "mimetype=%s" % mime_capa,
                "-metadata:s:t:%d" % n_anexo, "filename=%s" % nome_capa]
        n_anexo += 1
    if suporta_default_mode(ferr):
        cmd += ["-default_mode", "passthrough"]
    cmd += ["-f", "matroska", saida]
    total_s = float(filme.duracao or 0) or 1.0
    core.ffmpeg_ou_erro(ferr, cmd, cancelar, ao_erro=_progresso_ffmpeg(prog, total_s, 0.0, 0.85),
                        explicacao=_t("Falhou a gravação com a moldura"))
    res = {"feito": True, "modo": usado, "medida": m, "escolha": esc, "conferencia": None}
    if not conferir:
        return res
    # conferencia: cada quadro gravado x o mesmo quadro do arquivo pronto, cortado (sem perda: identicos)
    msg(_t("Conferindo a moldura quadro a quadro..."))
    n_esp = contar_quadros(ferr, entrada, cancelar)
    n_obt = contar_quadros(ferr, saida, cancelar)
    if n_esp != n_obt:
        res["conferencia"] = (False, _t("Moldura: %d quadros em vez de %d") % (n_obt, n_esp))
        return res
    exato = qualidade == "sem_perda"
    fmt, tam, tipo, pico = _formato_cru(core.Fluxo(idx=v.idx, tipo="video", pix_fmt=v.pix_fmt, largura=w, altura=h))
    base_cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"]
    cmd_a = base_cmd + ["-i", entrada, "-map", "0:v:0", "-vf", "crop=%d:%d:%d:%d" % (w, h, x, y), "-fps_mode",
                        "passthrough", "-pix_fmt", fmt, "-f", "rawvideo", "pipe:1"]
    cmd_b = base_cmd + ["-i", saida, "-map", "0:v:0", "-fps_mode", "passthrough", "-pix_fmt", fmt, "-f", "rawvideo",
                        "pipe:1"]
    cb = comparar_quadros_crus(cmd_a, cmd_b, tam, tipo, pico, n_esp, cancelar)
    if cb.lidos != n_esp:
        res["conferencia"] = (False, _t("Moldura: só %d de %d quadros puderam ser comparados") % (cb.lidos, n_esp))
    elif exato:
        ok = cb.iguais == cb.lidos
        res["conferencia"] = (ok, _t("Moldura: %d de %d quadros idênticos aos do vídeo pronto, cortados") % (
            cb.iguais, n_esp))
    else:
        # quase sem perda / CRF: so a medida (nao e para sair identico); a contagem de quadros e o que reprova
        pior = ("%.1f" % cb.psnr_min).replace(".", VIRGULA) if cb.psnr_min != float("inf") else "∞"
        res["conferencia"] = (True, _t("Moldura: %d quadros conferidos com os do vídeo pronto, cortados (%s: pior "
                                    "quadro %s dB)") % (n_esp, {"minima": _t("quase sem perda")}.get(qualidade, "CRF"),
                                                       pior))
    prog(1.0)
    return res


# ============================================================ quadros para a interface
def comando_quadro_saida(ferr, projeto, q, largura=640):
    """
    Comando do FFmpeg que solta o quadro q da SAIDA (RGB24, largura x altura) e o tamanho (largura, altura):
    da base, ou da fonte ja com o enquadramento, o entrelacamento e a velocidade da cena.
    """
    p = projeto
    v = p.filme.video
    alt = int(round(largura * v.altura / float(v.largura * float(v.sar or 1)) / 2.0)) * 2
    alt = max(2, alt)
    idx, s, q0 = p.segmento_em(q)
    if s is None:
        return None, (largura, alt)
    fps = p.fps()
    escala = "scale=%d:%d:flags=bilinear,setsar=1,format=rgb24" % (largura, alt)
    if s.tipo == "base":
        i = int(s.ini) + (q - q0)
        t = float(p.tempo_base(i)) - 0.25 / float(fps)
        tela = imagem.filtro_tela(v, ferr)               # base HDR (UHD): tone mapping so para ver na tela
        if tela:
            escala = "scale=%d:%d:flags=bilinear,setsar=1,%s,format=rgb24" % (largura, alt, tela)
        return [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-seek_timestamp", "1", "-ss",
                core.dec(max(0.0, t)), "-i", p.filme.caminho, "-map", "0:v:%d" % v.pos, "-frames:v", "1", "-an", "-sn", "-dn", "-vf", escala,
                "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], (largura, alt)
    fo = p.fonte(s.fonte)
    fonte = core.sondar(fo.caminho, ferr)
    r = core.velocidade_segmento(p, s)
    d = float(Fraction(q - q0) / fps)
    t = core.pedaco_da_fonte(s, d, d, r)[0]
    enq = enquadramento_do_segmento(p, s, fonte, ferr)
    an = fo.analise or {}
    entrel = s.entrelacamento if s.entrelacamento and s.entrelacamento != "auto" else an.get("entrelacamento", "")
    filtros = []
    pre = 0.0
    if entrel in ("ivtc", "desentrelacar"):
        filtros.append(imagem.filtro_entrelacamento(entrel, fonte.video))
        pre = 0.5
    filtros.append("select='gte(t\\,%s)'" % core.dec(t - 0.3 / float(fonte.video.fps or 25), 6))
    # a cena e montada numa tela do tamanho do visor, nao no da base: uma fonte melhor que a base (um remux por
    # cima de um VHS) aparece com o detalhe dela. Mesmo enquadramento, so com mais pontos.
    ba = enq.get("base_ativa") or [0, 0, v.largura, v.altura]
    enq_t, v_t, ba_t = imagem.tela_ampliada(enq, v, ba, largura / float(v.largura))
    fundo = fundo_da_base(s, 1, q - q0)
    compor = fundo is not None and not v.hdr() and not imagem.cobre(enq, fonte.video, ba)
    filtros.append(imagem.filtro_enquadramento(enq_t, fonte.video, v_t, ba_t, flags="bicubic", transparente=compor))
    entrada_f = ["-copyts", "-seek_timestamp", "1", "-ss", core.dec(max(0.0, t - pre - 0.05)), "-i", fo.caminho]
    if not compor:
        filtros.append(escala)
        return [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"] + entrada_f + \
            ["-map", "0:v:%d" % fonte.video.pos, "-frames:v", "1", "-an", "-sn", "-dn", "-vf", ",".join(filtros),
             "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], (largura, alt)
    # pedaco "por cima" que nao cobre a tela: o quadro da base por baixo (como no arquivo final)
    t_b = float(p.tempo_base(fundo)) - 0.25 / float(fps)
    grafo = ("[1:v:%d]trim=start=%s,trim=end_frame=1,setpts=PTS-STARTPTS,scale=%d:%d:flags=bicubic,setsar=%s[f];"
             "[0:v:%d]%s,setpts=PTS-STARTPTS[g];[f][g]overlay=0:0:format=yuv444:eof_action=pass,%s,%s[v]" % (
                 v.pos, core.dec(t_b, 6), v_t.largura, v_t.altura, imagem._sar_texto(v.sar), fonte.video.pos,
                 ",".join(filtros), imagem.filtro_barras_base(v_t, ba_t), escala))
    return [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"] + entrada_f + \
        _entrada_no_tempo(t_b, p.filme.caminho) + ["-filter_complex", grafo,
         "-map", "[v]", "-frames:v", "1", "-an", "-sn", "-dn", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], \
        (largura, alt)


# ============================================================ previa (para ver e ouvir uma emenda)
MARGEM_COMPARAR = 2.0          # s antes e depois da versao, para ver as emendas


def preparar_comparacao(ferr, projeto, fonte_id, c, pasta, largura=480, margem=MARGEM_COMPARAR, cancelar=None,
                        msg=None):
    """
    1.4.1: as duas versoes de uma cena 'diferente' (a da base e a da fonte), cada uma como ela sairia no filme,
    com `margem` segundos antes e depois (o mesmo enquadramento, as mesmas emendas e o mesmo som do arquivo final).
    Devolve {"base": {...}, "fonte": {...}}, cada um com: arquivo (previa curta), ini e fim da versao DENTRO da
    previa (s), duracao da versao, minutagem (inicio da versao no filme) e quadros (q0, q1 na saida).
    """
    msg = msg or (lambda t: None)
    (pa, qa), (pf, qf) = core.versoes_na_saida(projeto, fonte_id, c)
    res = {}
    for nome, p, (q0, q1) in (("base", pa, qa), ("fonte", pf, qf)):
        fps = float(p.fps())
        t0 = max(0.0, q0 / fps - margem)
        t1 = min(float(p.duracao()), q1 / fps + margem)
        arq = os.path.join(pasta, "comparar_%s_%d.mkv" % (nome, os.getpid()))
        msg(_t("Preparando a versão %s (%s → %s)...") % (_t("da base") if nome == "base" else _t("da fonte"),
                                                     core.fmt_tempo(q0 / fps), core.fmt_tempo(q1 / fps)))
        gerar_previa(ferr, p, t0, t1, arq, largura=largura, cancelar=cancelar, msg=None)
        res[nome] = {"arquivo": arq, "ini": q0 / fps - t0, "fim": q1 / fps - t0, "duracao": (q1 - q0) / fps,
                     "minutagem": q0 / fps, "quadros": (q0, q1), "total": t1 - t0}
    return res


def gerar_previa(ferr, projeto, t0, t1, saida, largura=640, cancelar=None, msg=None, sem_perda=False, com_som=True):
    """
    Previa de [t0, t1) da linha do tempo da saida: tudo recodificado rapido (imagem pequena), com o MESMO
    enquadramento, as mesmas pontes e o mesmo audio (montador, cruzamentos e ganhos) do arquivo final.
    Audio: a primeira faixa marcada da saida, em estereo.
    1.10: sem_perda=True -> imagem sem perda (H.264 qp 0) e redimensionada em lanczos, para comparar quadro a
    quadro; com_som=False -> so a imagem (mais rapido, quando o som vem de outra previa do mesmo trecho).
    """
    modo = "sem_perda" if sem_perda else True
    p = projeto
    p.ferr = ferr
    fps = p.fps()
    q0 = max(0, int(float(t0) * float(fps)))
    q1 = min(p.total_quadros(), int(float(t1) * float(fps)) + 1)
    if q1 - q0 < 2:
        raise core.ErroFanEdit(_t("Trecho curto demais para a prévia."))
    # pecas que cobrem [q0, q1)
    pecas = []
    for s, a, n in p.posicoes():
        i0, i1 = max(q0, a), min(q1, a + n)
        if i1 <= i0:
            continue
        if s.tipo == "base":
            pecas.append(PecaBase(int(s.ini) + (i0 - a), int(s.ini) + (i1 - a)))
        else:
            r = core.velocidade_segmento(p, s)
            ini, fim = core.pedaco_da_fonte(s, float(Fraction(i0 - a) / fps), float(Fraction(i1 - a) / fps), r)
            seg = core.Segmento(tipo="fonte", ini=ini, fim=fim, fonte=s.fonte, nome=s.nome, id=s.id,
                                enquadramento=s.enquadramento, audio=s.audio, velocidade=s.velocidade, tom=s.tom,
                                entrelacamento=s.entrelacamento, cena=s.cena, aspecto=s.aspecto,
                                sobreposicao=s.sobreposicao, editada=s.editada, reverso=getattr(s, "reverso", False),
                                mistura=mistura_recortada(s, i0 - a, n))
            pecas.append(PecaFonte(seg=seg, n=i1 - i0, fundo=fundo_da_base(s, i1 - i0, i0 - a)))
    parte = Parte(tipo="bloco", pecas=pecas)
    tmp_v = saida + ".v.mkv"
    if len(pecas) == 1:
        cmd, n = comando_bloco(ferr, p, parte, tmp_v, previa=modo, largura=largura)
        core.ffmpeg_ou_erro(ferr, cmd, cancelar, explicacao=_t("Falhou a prévia (imagem)"))
    else:
        # 1.5: varias pecas = um FFmpeg por peca (o grafo com varias entradas trava no FFmpeg 7+), quadros crus
        # pequenos para um x264 rapido
        v = p.filme.video
        tela = imagem.tamanho_tela(v, largura / float(v.largura)) if largura else None
        w, h = tamanho_previa(v, largura, tela) if largura else (v.largura, v.altura)
        cmds = []
        for pc in pecas:
            c1, n1 = comando_bloco(ferr, p, Parte(tipo="bloco", pecas=[pc]), "-", previa=modo, largura=largura,
                                   crus="yuv420p")
            cmds.append(([ferr.ffmpeg, "-hide_banner", "-nostdin"] + c1, n1))
        cod, args = parametros_codificador(p, previa=modo)
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
               "-s", "%dx%d" % (w, h), "-r", _fps_txt(fps), "-i", "pipe:0", "-an"] + args + ["-f", "matroska", tmp_v]
        tam = w * h * 3 // 2
        rc, err = core.executar(cmd, None, cancelar, entrada=lambda stdin: rodar_pecas(cmds, tam, stdin.write,
                                                                                        cancelar))
        if rc != 0:
            raise core.ErroFanEdit(_t("Falhou a prévia (imagem):\n%s") % "\n".join((err or "").strip().splitlines()[-8:]))
    # audio da previa: monta com o mesmo montador numa linha do tempo deslocada
    tmp_a = saida + ".a.flac"
    faixa = next((x for x in p.faixas if x.tipo == "audio" and x.manter), None) if com_som else None
    tem_audio = False
    if faixa is not None and faixa.base_pos is not None:
        mka = saida + ".base.mka"
        t_base0 = None
        for s, a, n_ in p.posicoes():
            if s.tipo == "base" and a + n_ > q0 and a < q1:
                t_base0 = float(p.tempo_base(int(s.ini) + max(0, q0 - a)))
                break
        sub = _projeto_recortado(p, q0, q1)
        fa = p.filme.audios[faixa.base_pos]
        # extrai so o trecho do audio da base que interessa (com folga) para um MKA pequeno
        ini_ext = max(0.0, (t_base0 if t_base0 is not None else 0.0) - 5.0)
        dur_ext = float(Fraction(q1 - q0) / fps) + 120.0
        try:
            if audio_base_direto(p.filme):
                origem, mapa = p.filme.caminho, "0:a:%d" % faixa.base_pos       # MP4/MOV: direto da base
            else:
                core.ffmpeg_ou_erro(ferr, ["-v", "error", "-copyts", "-seek_timestamp", "1", "-ss", core.dec(ini_ext),
                                           "-i", p.filme.caminho, "-map", "0:a:%d" % faixa.base_pos, "-t",
                                           core.dec(dur_ext), "-c", "copy", "-f", "matroska", mka], cancelar)
                origem, mapa = mka, "0:a:0"
            sr = fa.taxa or 48000
            montar_faixa(ferr, sub, faixa, tmp_a, origem, mapa, sr, "stereo", 2, 16, cancelar=cancelar,
                         total_amostras=int(round(float(Fraction(q1 - q0) / fps) * sr)))
            tem_audio = True
        except core.Cancelado:
            raise
        except Exception as e:
            if msg:
                msg(_t("(prévia sem som: %s)") % e)
        finally:
            try:
                os.remove(mka)
            except OSError:
                pass
    cmd = ["-v", "error", "-i", tmp_v]
    if tem_audio:
        cmd += ["-i", tmp_a, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-map", "0:v", "-c", "copy"]
    cmd += ["-f", "matroska", saida]
    core.ffmpeg_ou_erro(ferr, cmd, cancelar, explicacao=_t("Falhou a prévia"))
    for x in (tmp_v, tmp_a):
        try:
            os.remove(x)
        except OSError:
            pass
    return saida


def _projeto_recortado(p, q0, q1):
    """Copia do projeto so com o trecho [q0, q1) da saida (para montar o audio da previa)."""
    novo = core.Projeto()
    novo.filme = p.filme
    novo.base = p.base
    novo.fontes = p.fontes
    novo.faixas = p.faixas
    novo.opcoes = p.opcoes
    fps = p.fps()
    for s, a, n in p.posicoes():
        i0, i1 = max(q0, a), min(q1, a + n)
        if i1 <= i0:
            continue
        if s.tipo == "base":
            novo.linha.append(core.Segmento(tipo="base", ini=int(s.ini) + (i0 - a), fim=int(s.ini) + (i1 - a)))
        else:
            r = core.velocidade_segmento(p, s)
            ini, fim = core.pedaco_da_fonte(s, float(Fraction(i0 - a) / fps), float(Fraction(i1 - a) / fps), r)
            x = core.Segmento(tipo="fonte", ini=ini, fim=fim, fonte=s.fonte, nome=s.nome, id=s.id,
                              enquadramento=s.enquadramento, audio=s.audio, velocidade=s.velocidade,
                              tom=s.tom, entrelacamento=s.entrelacamento, reverso=getattr(s, "reverso", False),
                              mistura=mistura_recortada(s, i0 - a, n))
            if s.por_cima():
                # 1.6: um pedaco "por cima" cobre os quadros da base um a um: o recorte cobre os do mesmo trecho
                # (o som da base, numa fonte pela imagem, sai do lugar certo)
                x.sobreposicao = s.sobreposicao
                x.editada = s.editada
                x.substitui = [int(s.substitui[0]) + (i0 - a), int(s.substitui[0]) + (i1 - a)]
            novo.linha.append(x)
    return novo
