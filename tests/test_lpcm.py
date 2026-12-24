# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
1.11.1: base de DVD (VOB) com som LPCM (pcm_dvd).

  * o MKA nao aceita o LPCM do disco como ele esta: a copia do som da base para um MKA falhava com "No wav codec tag
    found for codec pcm_dvd". Agora o som da base e lido direto do arquivo (como num MP4);
  * o LPCM de 24 bits mono do DVD so decodifica certo a partir do COMECO do fluxo (os blocos de amostras ficam
    divididos entre pacotes): o leitor nunca pula para o meio dele.
  * ponta a ponta: base VOB (MPEG-2 + LPCM) com claroes e bipes, e um "remux" por cima de um trecho do meio; no arquivo
    final cada bipe tem de cair junto do clarao dele (16 bits estereo e 24 bits mono).
"""
import os
import shutil
import sys
import tempfile
import unittest

import subprocess

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402
from tests.test_sincronia import FPS, SR, claroes, erros_ms, tem_x264  # noqa: E402


def erros_pelos_horarios(arq, codec):
    """
    Como erros_ms, mas lendo o som da base como o EternalFanEdit le (core.af_horarios do codec dela): e com essa
    leitura que o arquivo final e montado.
    """
    r = subprocess.run(["ffmpeg", "-v", "error", "-copyts", "-i", arq, "-map", "0:a:0", "-af",
                        core.af_horarios(codec) + ",highpass=f=2500,lowpass=f=3500", "-ac", "1", "-ar", str(SR),
                        "-f", "f32le", "pipe:1"], capture_output=True)
    x = np.abs(np.frombuffer(r.stdout, "<f4").astype(np.float64))
    env = np.convolve(x, np.ones(48) / 48, mode="same")
    b = []
    for i in np.where(env > 0.35 * env.max())[0]:
        if not b or i / SR - b[-1] > 0.5:
            b.append(i / SR)
    res = []
    for tc in claroes(arq):
        perto = [tb for tb in b if abs(tb - tc) < 0.2]
        res.append((tc, (min(perto, key=lambda tb: abs(tb - tc)) - tc) * 1000 if perto else None))
    return res

N = int(round(40 * FPS))
FLASHES = [int(round(t * FPS)) for t in (2.5, 6.1, 12.2, 17.3, 22.4, 31.5, 36.2)]
R0, R1 = 240, 840


@unittest.skipUnless(tem_x264(), "precisa do FFmpeg com libx264")
class TestBaseDVDComLPCM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_lpcm_")
        j = cls.j_
        en = "+".join("eq(n\\,%d)" % k for k in FLASHES)
        midia.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=480x360:rate=30000/1001", "-frames:v", str(N), "-vf",
                     "format=yuv420p,drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='%s'" % en, "-c:v", "ffv1",
                     j("img.mkv"))
        x = midia._som(int(N / FPS * SR) + SR, 5) * 0.5
        for k in FLASHES:
            a = int(round(k / FPS * SR))
            x[a:a + int(0.012 * SR)] = 0.9 * np.sin(2 * np.pi * 3000 * np.arange(int(0.012 * SR)) / SR)
        midia._grava_wav(j("som.wav"), np.stack([x, x * 0.9], axis=1), canais=2, bits=24)
        a0, a1 = int(round(R0 / FPS * SR)), int(round(R1 / FPS * SR))
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("som.wav"), "-filter_complex",
                     "[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,scale=640:480,setsar=1[v];"
                     "[1:a]atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS[a]" % (R0, R1, a0, a1),
                     "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "60",
                     "-c:a", "aac", "-b:a", "160k", j("remux.mkv"))
        cls.ferr = core.achar_ferramentas()

    @classmethod
    def j_(cls, nome):
        return os.path.join(cls.tmp, nome)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # (-frame_size 80: quadros de LPCM de 1/600 s, como num DVD de verdade; com o padrao do FFmpeg o horario de cada
    #  pacote anda ate 10 ms em relacao as amostras, coisa de arquivo de teste)
    def base_vob(self, nome, opcoes_audio):
        vob = self.j_(nome + ".vob")
        if not os.path.isfile(vob):
            midia.ffmpeg("-i", self.j_("img.mkv"), "-i", self.j_("som.wav"), "-map", "0:v", "-map", "1:a",
                         "-vf", "scale=720:480,setsar=8/9", "-c:v", "mpeg2video", "-b:v", "6M", "-g", "15", "-bf", "0", *opcoes_audio, "-t", "%.6f" % (N / FPS), "-f", "vob", vob)
        return vob

    def caso(self, nome, opcoes_audio, por_cima=True):
        vob = self.base_vob(nome, opcoes_audio)
        f = core.sondar(vob, self.ferr)
        if "pcm" in " ".join(opcoes_audio):
            self.assertIn(f.audios[0].codec, ("pcm_dvd", "pcm_bluray"))
            self.assertTrue(render.audio_base_direto(f))        # o MKA nao aceita: lido direto da base
        core.medir_video(self.ferr, f)
        p = core.Projeto()
        p.definir_base(f.caminho, f)
        if por_cima:
            fo = p.adicionar_fonte(self.j_("remux.mkv"))
            fo.analise = sinc.analisar(self.ferr, p, fo)
            p.refazer_sobreposicoes()
        saida = self.j_("final_%s.mkv" % nome)
        try:
            render.gerar(self.ferr, p, saida)                   # a conferencia levanta erro se algo nao bater
        except core.ErroConferencia as e:
            # Limite antigo (nao e do LPCM; acontece igual com AC3): numa base VOB/M2TS crua, algumas emendas de
            # VIDEO nao saem identicas. O que este teste cobra e o SOM: nenhuma linha de audio na conferencia.
            linhas = [l.strip() for l in str(e).splitlines()[1:] if l.strip()]
            self.assertTrue(linhas and all(l.startswith("Emenda:") for l in linhas), str(e))
            saida = e.arquivo
        erros = erros_ms(saida)
        orig = erros_pelos_horarios(vob, f.audios[0].codec)
        self.assertEqual(len(erros), len(FLASHES), erros)
        self.assertEqual(len(orig), len(FLASHES), orig)
        for (tc, e), (_, eo) in zip(erros, orig):
            self.assertIsNotNone(e, "%s: clarão em %.2f s sem bipe (som estragado?)" % (nome, tc))
            self.assertLess(abs(e - eo), 3.0, "%s: bipe %+.1f ms do clarão em %.2f s (na base: %+.1f ms)"
                            % (nome, e, tc, eo))

    def test_lpcm_16_bits_estereo(self):
        self.caso("lpcm16", ["-c:a", "pcm_dvd", "-sample_fmt", "s16", "-frame_size", "80"])

    def test_lpcm_24_bits_mono(self):
        self.caso("lpcm24", ["-c:a", "pcm_dvd", "-sample_fmt", "s32", "-ac", "1", "-frame_size", "80"])


if __name__ == "__main__":
    unittest.main()
