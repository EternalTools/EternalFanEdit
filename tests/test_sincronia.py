# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Sincronia som x imagem de ponta a ponta com uma fonte "por cima" (precisa do FFmpeg com libx264):

  * um "master" com claroes (quadros brancos) e um bipe no MESMO instante de cada um;
  * a base e um "VHS" 320x240 em MP4 com AAC (o comeco do AAC e pulado por uma lista de edicao: copiado para um MKA,
    ele empurrava o som da base 16 ms para tras);
  * a fonte e um "remux" maior de um trecho do meio, por cima da base:
      - "atrasado": mesmo fps, mas com o som 40 ms atrasado em relacao a imagem dele (rip ruim);
      - "30fps": reamostrado para 30 fps, com o som certo (como o remux do usuario sobre o VHS de 29,97);
  * no arquivo final, nos dois formatos (o da base e o da fonte), cada bipe tem de cair junto do clarao dele.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402

SR = 48000
FPS = 30000 / 1001.0
N = int(round(36 * FPS))                                     # 36 s
FLASHES = [int(round(t * FPS)) for t in (2.5, 6.1, 12.2, 17.3, 22.4, 31.5)]
R0, R1 = 240, 840                                            # o remux: quadros 240..840 (8,0 s -> 28,0 s)


def tem_x264():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


def claroes(arq):
    """Horario (s) do comeco de cada quadro branco, pelos horarios do proprio arquivo."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                        "-of", "csv=p=0", arq], capture_output=True, text=True)
    tempos = [float(x.split(",")[0]) for x in r.stdout.split() if x.strip() and x.split(",")[0] != "N/A"]
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf",
                        "scale=32:18,format=gray", "-f", "rawvideo", "pipe:1"], capture_output=True)
    y = np.frombuffer(r.stdout, np.uint8).reshape(-1, 18 * 32).mean(axis=1)
    tempos = sorted(tempos)[:len(y)]
    lim = np.median(y) + 0.5 * (y.max() - np.median(y))
    out = []
    for i in np.where(y > lim)[0]:
        if i < len(tempos) and (not out or tempos[i] - out[-1] > 0.5):
            out.append(tempos[i])
    return out


def bipes(arq):
    """Comeco de cada bipe de 3 kHz (s), nos horarios do arquivo."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-copyts", "-i", arq, "-map", "0:a:0", "-af",
                        "aresample=async=1:first_pts=0,highpass=f=2500,lowpass=f=3500", "-ac", "1", "-ar", str(SR),
                        "-f", "f32le", "pipe:1"], capture_output=True)
    x = np.abs(np.frombuffer(r.stdout, "<f4").astype(np.float64))
    env = np.convolve(x, np.ones(48) / 48, mode="same")
    out = []
    for i in np.where(env > 0.35 * env.max())[0]:
        if not out or i / SR - out[-1] > 0.5:
            out.append(i / SR)
    return out


def erros_ms(arq):
    """[(horario do clarao, bipe - clarao em ms)]."""
    b = bipes(arq)
    res = []
    for tc in claroes(arq):
        perto = [tb for tb in b if abs(tb - tc) < 0.2]
        res.append((tc, (min(perto, key=lambda tb: abs(tb - tc)) - tc) * 1000 if perto else None))
    return res


@unittest.skipUnless(tem_x264(), "precisa do FFmpeg com libx264")
class TestSincroniaPorCima(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_sinc_")

        def j(n):
            return os.path.join(cls.tmp, n)
        en = "+".join("eq(n\\,%d)" % k for k in FLASHES)
        midia.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=480x360:rate=30000/1001", "-frames:v", str(N), "-vf",
                     "format=yuv420p,drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='%s'" % en, "-c:v", "ffv1",
                     j("img.mkv"))
        x = midia._som(int(N / FPS * SR) + SR, 5) * 0.5
        for k in FLASHES:
            a = int(round(k / FPS * SR))
            x[a:a + int(0.012 * SR)] = 0.9 * np.sin(2 * np.pi * 3000 * np.arange(int(0.012 * SR)) / SR)
        midia._grava_wav(j("som.wav"), np.stack([x, x * 0.9], axis=1), canais=2, bits=16)
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("som.wav"), "-map", "0:v", "-map", "1:a", "-vf", "scale=320:240",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-g", "60", "-c:a", "aac", "-b:a", "128k",
                     "-t", "%.6f" % (N / FPS), j("vhs.mp4"))
        a0, a1 = int(round(R0 / FPS * SR)), int(round(R1 / FPS * SR))
        filtro = ("[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,scale=640:480,setsar=1%s[v];"
                  "[1:a]atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS%s[a]")
        for nome, fps, atraso in (("atrasado", "", ",adelay=40:all=1"), ("30fps", ",fps=30", "")):
            midia.ffmpeg("-i", j("img.mkv"), "-i", j("som.wav"), "-filter_complex",
                         filtro % (R0, R1, fps, a0, a1, atraso), "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                         "-preset", "veryfast", "-crf", "20", "-g", "60", "-c:a", "aac", "-b:a", "160k",
                         j("remux_%s.mkv" % nome))
        cls.ferr = core.achar_ferramentas()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def j(self, nome):
        return os.path.join(self.tmp, nome)

    def montar(self, nome):
        p = core.Projeto()
        f = core.sondar(self.j("vhs.mp4"), self.ferr)
        core.medir_video(self.ferr, f)
        p.definir_base(f.caminho, f)
        fo = p.adicionar_fonte(self.j("remux_%s.mkv" % nome))
        self.assertTrue(fo.sobrepor)                            # por cima por padrao
        fo.analise = sinc.analisar(self.ferr, p, fo)
        p.refazer_sobreposicoes()
        self.assertEqual(len([s for s in p.linha if s.sobreposicao == fo.id]), 1)
        self.assertEqual(p.total_quadros(), core.quadros_totais(p.filme))
        return p, fo

    def gerar(self, projeto, nome):
        saida = self.j(nome)
        render.gerar(self.ferr, projeto, saida)                 # a conferencia levanta erro se algo nao bater
        return erros_ms(saida)

    def test_mp4_base_e_som_atrasado_da_fonte(self):
        p, fo = self.montar("atrasado")
        # a imagem diz que o som da fonte esta ~40 ms atrasado (medido no comeco do intervalo, nao no meio)
        self.assertAlmostEqual(fo.analise["av_desloc"], 0.040, delta=0.006)
        for formato, projeto in (("base", p), ("fonte", render.projeto_no_formato_da_fonte(self.ferr, p, fo.id))):
            erros = self.gerar(projeto, "final_atrasado_%s.mkv" % formato)
            self.assertEqual(len(erros), len(FLASHES), formato)
            for tc, e in erros:
                self.assertIsNotNone(e, "%s: clarao em %.2f s sem bipe" % (formato, tc))
                self.assertLess(abs(e), 3.0, "%s: bipe %+.1f ms do clarao em %.2f s" % (formato, e, tc))

    def test_remux_30fps_sobre_base_2997(self):
        p, fo = self.montar("30fps")
        # reamostrado para 30 fps nao e "som fora da imagem": nada a corrigir
        self.assertEqual(fo.analise["av_desloc"], 0.0)
        erros = self.gerar(p, "final_30fps_base.mkv")
        for tc, e in erros:
            self.assertIsNotNone(e)
            self.assertLess(abs(e), 3.0, "bipe %+.1f ms do clarao em %.2f s" % (e, tc))
        # no formato do remux (30 fps), o que vem do VHS cai na grade de 30 fps: no maximo meio quadro
        erros = self.gerar(render.projeto_no_formato_da_fonte(self.ferr, p, fo.id), "final_30fps_fonte.mkv")
        for tc, e in erros:
            self.assertIsNotNone(e)
            self.assertLess(abs(e), 0.5 * 1000 / 30 + 1.0, "bipe %+.1f ms do clarao em %.2f s" % (e, tc))


if __name__ == "__main__":
    unittest.main()
