# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Teste de ponta a ponta (precisa do FFmpeg com libx264; leva uns 2 minutos na primeira vez):
  base BDRemux de teste (H.264 com GOP aberto, 5.1 FLAC + AC3, legenda, capitulos) + fonte DVD PAL 4:3 com uma cena
  extra de 144 quadros -> analise -> inserir a cena -> gerar -> conferir:
    * a analise acha a velocidade PAL, a cena (quadro exato) e o enquadramento (a fonte tem a proporcao errada);
    * o arquivo final tem os quadros certos, as partes da base identicas, o audio da base identico;
    * o quadro branco da cena extra cai no quadro certo da saida e o bipe junto com ele (sincronia);
    * a legenda e os capitulos andaram o tamanho da cena.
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

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA", os.path.join(os.path.dirname(AQUI), "midia_teste"))


def tem_ffmpeg():
    if not shutil.which(midia.FFMPEG):
        return False
    p = subprocess.run([midia.FFMPEG, "-hide_banner", "-encoders"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return b"libx264" in p.stdout


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg com libx264")
class TestFanEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        midia.gerar(PASTA)
        cls.ferr = core.achar_ferramentas()
        cls.tmp = tempfile.mkdtemp(prefix="efe_teste_")
        p = core.Projeto()
        f = core.sondar(os.path.join(PASTA, "base.mkv"), cls.ferr)
        core.medir_video(cls.ferr, f)
        p.definir_base(f.caminho, f)
        fo = p.adicionar_fonte(os.path.join(PASTA, "fonte_pal.mkv"))
        fo.analise = sinc.analisar(cls.ferr, p, fo)
        cls.p, cls.fo = p, fo

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_analise(self):
        an = self.fo.analise
        self.assertAlmostEqual(an["velocidade"], 25 / 23.976, places=4)
        extras = [c for c in an["cenas"] if c["tipo"] == "extra"]
        self.assertEqual(len(extras), 1)
        c = extras[0]
        self.assertEqual(c["base_quadro"], midia.EXTRA_QUADRO)
        self.assertAlmostEqual(c["fonte_ini"], midia.EXTRA_QUADRO / 25.0, delta=0.021)
        self.assertAlmostEqual(c["fonte_fim"], (midia.EXTRA_QUADRO + midia.EXTRA_DUR_Q) / 25.0, delta=0.021)
        e = an["enquadramento"]
        self.assertEqual(e["metodo"], "quadros")
        self.assertGreater(e["nota"], 0.8)
        # a fonte de teste esta esticada 3,8% na horizontal: o ajuste pelos quadros tem de achar isso
        self.assertAlmostEqual(e["ex"] / e["ey"], 1.0276, delta=0.006)
        # o som da fonte de teste NAO esta atrasado: nada de "corrigir" uma dessincronia que nao existe (o AAC comeca
        # em -0,021 s; lendo sem os horarios do arquivo isso parecia 21 ms de atraso)
        self.assertLess(abs(an.get("av_desloc", 0.0)), 0.005)

    def test_2_gerar(self):
        p = self.p
        c = next(c for c in self.fo.analise["cenas"] if c["tipo"] == "extra")
        p.inserir_cena(c["base_quadro"], self.fo.id, c["fonte_ini"], c["fonte_fim"], nome="Cena extra", cena=c["id"])
        saida = os.path.join(self.tmp, "fanedit.mkv")
        res = render.gerar(self.ferr, p, saida, conferir=True)
        self.assertTrue(os.path.isfile(saida))
        self.assertTrue(all(ok for ok, _ in res.conferencia), res.conferencia)
        n_base = core.quadros_totais(p.filme)
        self.assertEqual(res.plano.total, n_base + midia.EXTRA_DUR_Q)
        # o quadro branco da cena extra
        fps = 24000 / 1001
        alvo = midia.EXTRA_QUADRO + midia.FLASH_Q
        cmd = [midia.FFMPEG, "-v", "error", "-i", saida, "-map", "0:v", "-vf",
               "select='between(n\\,%d\\,%d)',scale=64:36,format=gray" % (alvo - 20, alvo + 20), "-fps_mode",
               "passthrough", "-f", "rawvideo", "-"]
        # stderr calado: ao recomecar num quadro-chave I que nao e IDR (GOP aberto) o decodificador do FFmpeg avisa
        # "mmco: unref short failure", o mesmo aviso de quando um player pula de capitulo num Blu-ray. A imagem sai
        # identica a da base (a conferencia compara o MD5 de cada quadro em volta das emendas).
        q = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout,
                          np.uint8).reshape(-1, 64 * 36)
        self.assertEqual(alvo - 20 + int(np.argmax(q.mean(1))), alvo)
        # o bipe junto com o quadro branco (medido: menos de 1 ms; a tolerancia de 10 ms pega qualquer audio lido
        # fora dos horarios do arquivo, como os 5 a 21 ms de antes)
        t_flash = alvo / fps
        a = np.frombuffer(subprocess.run([midia.FFMPEG, "-v", "error", "-i", saida, "-map", "0:a:0", "-ac", "1",
                                          "-af", "highpass=f=2500,lowpass=f=3500", "-f", "f32le", "-ar", "48000",
                                          "-"], stdout=subprocess.PIPE).stdout, "<f4")
        j = a[int((t_flash - 1) * 48000):int((t_flash + 1) * 48000)]
        e = np.convolve(j ** 2, np.ones(96), mode="same")
        i = int(np.argmax(e))
        while i > 0 and e[i] > e.max() * 0.1:
            i -= 1
        t_bipe = t_flash - 1 + i / 48000.0
        self.assertLess(abs(t_bipe - t_flash), 0.010)
        # legenda e capitulos
        texto = subprocess.run([midia.FFMPEG, "-v", "error", "-i", saida, "-map", "0:s:0", "-f", "srt", "-"],
                               stdout=subprocess.PIPE).stdout.decode("utf-8")
        self.assertEqual(texto.count("Fala que passa pela cena extra"), 2)
        self.assertIn("00:00:46,006 --> 00:00:48,006", texto)
        caps = core.sondar(saida, self.ferr, cache=False).capitulos
        self.assertAlmostEqual(caps[1][0], 25.0 + midia.EXTRA_DUR_Q / fps, places=2)


if __name__ == "__main__":
    unittest.main()
