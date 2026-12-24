# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Qualidade dos quadros recodificados (1.3):

  * base de ate 5 GB: HEVC sem perda (lossless=1); H.264 com a perda minima (quantizador 1 no perfil High da base,
    NUNCA o High 4:4:4, que faz o decodificador errar a base copiada depois dele); base maior: CRF;
  * a conferencia de um bloco compara quadro a quadro (identicos? diferenca maxima? PSNR do pior?) e reprova um
    bloco que acabou antes ou que tem um quadro errado.
Os testes da conferencia precisam do FFmpeg (fontes lavfi, nada de arquivos).
"""
import os
import shutil
import sys
import unittest
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402


def projeto(codec="h264", pix_fmt="yuv420p", tamanho=700 * 1024 ** 2):
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec=codec, fps=Fraction(30000, 1001), largura=720, altura=480,
                   sar=Fraction(8, 9), inicio=0.0, pix_fmt=pix_fmt, nivel=41)
    p.filme = core.Filme(caminho="nao_existe.mkv", duracao=60.0, fluxos=[v], n_quadros=1798, tamanho=tamanho)
    p.base = p.filme.caminho
    p.linha = [core.Segmento(tipo="base", ini=0, fim=1798)]
    return p


def valor(args, opcao):
    return args[args.index(opcao) + 1]


class TestParametros(unittest.TestCase):
    def test_h264_sem_perda_e_qp1_no_perfil_high(self):
        cod, args = render.parametros_codificador(projeto())
        self.assertEqual(cod, "libx264")
        self.assertEqual(valor(args, "-qp"), str(render.QP_H264_SEM_PERDA))
        self.assertEqual(valor(args, "-profile:v"), "high")
        self.assertNotIn("high444", args)
        self.assertNotIn("-crf", args)
        x264 = valor(args, "-x264-params")
        self.assertIn("pbratio=1", x264)
        self.assertIn("sps-id=1", x264)                 # outro SPS que o da base (0)
        self.assertNotIn("vbv", x264)
        self.assertFalse(render.sem_perda_exato(projeto()))

    def test_h264_10_bits_fica_no_high10(self):
        cod, args = render.parametros_codificador(projeto(pix_fmt="yuv420p10le"))
        self.assertEqual(valor(args, "-profile:v"), "high10")
        self.assertEqual(valor(args, "-qp"), str(render.QP_H264_SEM_PERDA))

    def test_hevc_sem_perda_e_lossless(self):
        p = projeto(codec="hevc", pix_fmt="yuv420p10le")
        cod, args = render.parametros_codificador(p)
        self.assertEqual(cod, "libx265")
        self.assertIn("lossless=1", valor(args, "-x265-params"))
        self.assertNotIn("-crf", args)
        self.assertTrue(render.sem_perda_exato(p))

    def test_minima_e_crf4_com_limite_de_taxa(self):
        p = projeto()
        p.opcoes["qualidade"] = "minima"
        cod, args = render.parametros_codificador(p)
        self.assertEqual(valor(args, "-crf"), "4")
        self.assertIn("vbv-maxrate", valor(args, "-x264-params"))

    def test_crf_so_acima_de_5_gb(self):
        pequeno = projeto()
        pequeno.opcoes["qualidade"] = "crf"                     # pedido numa base pequena: nao vale
        self.assertEqual(render.qualidade_efetiva(pequeno), "sem_perda")
        grande = projeto(tamanho=render.LIMITE_CRF + 1)
        self.assertEqual(render.qualidade_padrao(grande), "crf")
        self.assertEqual(render.qualidade_efetiva(grande), "crf")
        cod, args = render.parametros_codificador(grande)
        self.assertEqual(valor(args, "-crf"), "14")

    def test_textos(self):
        self.assertIn("perda mínima", render.texto_qualidade(projeto()))
        self.assertIn("SEM PERDA", render.texto_qualidade(projeto(codec="hevc")))
        self.assertIn("CRF", render.texto_qualidade(projeto(tamanho=render.LIMITE_CRF + 1)))


class TestConferenciaBloco(unittest.TestCase):
    def test_limites(self):
        c = render.ConferenciaBloco(n=10, lidos=10, iguais=0, dif_max=2, psnr_min=63.0)
        self.assertTrue(c.ok(exato=False))
        self.assertFalse(c.ok(exato=True))
        self.assertFalse(render.ConferenciaBloco(n=10, lidos=10, dif_max=40, psnr_min=30.0).ok(False))
        self.assertFalse(render.ConferenciaBloco(n=10, lidos=9, iguais=9).ok(True))     # acabou antes
        # 10 bits: 8 niveis em 1023 = 2 em 255
        self.assertTrue(render.ConferenciaBloco(n=5, lidos=5, dif_max=8, psnr_min=70.0, pico=1023).ok(False))
        soma = render.ConferenciaBloco().somar(c).somar(render.ConferenciaBloco(n=5, lidos=5, iguais=5))
        self.assertEqual((soma.n, soma.lidos, soma.iguais, soma.dif_max), (15, 15, 5, 2))
        self.assertIn("2 em 255", soma.texto(False))

    def test_formato_cru(self):
        v = projeto().filme.video
        self.assertEqual(render._formato_cru(v)[:2], ("yuv420p", 720 * 480 * 3 // 2))
        v.pix_fmt = "yuv420p10le"
        pf, tam, tipo, pico = render._formato_cru(v)
        self.assertEqual((tam, pico), (720 * 480 * 3, 1023))
        v.pix_fmt = "nv12"                                      # outro: comparado em 4:4:4 de 16 bits
        self.assertEqual(render._formato_cru(v)[0], "yuv444p16le")


@unittest.skipUnless(shutil.which("ffmpeg"), "precisa do FFmpeg")
class TestCompararQuadros(unittest.TestCase):
    N = 24

    def cmd(self, filtro, n=None):
        return ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                "testsrc2=s=160x120:r=24," + filtro, "-frames:v", str(n or self.N), "-pix_fmt", "yuv420p",
                "-f", "rawvideo", "-"]

    def comparar(self, a, b):
        return render.comparar_quadros_crus(a, b, 160 * 120 * 3 // 2, render.np.dtype("uint8"), 255, self.N)

    def test_identicos(self):
        c = self.comparar(self.cmd("null"), self.cmd("null"))
        self.assertEqual((c.lidos, c.iguais, c.dif_max), (self.N, self.N, 0))
        self.assertTrue(c.ok(exato=True))

    def test_um_nivel_de_diferenca(self):
        c = self.comparar(self.cmd("null"), self.cmd("lutyuv=y='clip(val+1,0,255)'"))
        self.assertEqual(c.lidos, self.N)
        self.assertEqual(c.dif_max, 1)
        self.assertGreater(c.psnr_min, 45.0)
        self.assertFalse(c.ok(exato=True))

    def test_quadro_adiantado_e_reprovado(self):
        c = self.comparar(self.cmd("null"), self.cmd("select='gte(n,1)'"))     # tudo um quadro adiantado
        self.assertEqual(c.lidos, self.N)
        self.assertGreater(c.dif_max, render.LIMITE_DIF_MINIMA)
        self.assertFalse(c.ok(exato=False))

    def test_gravado_mais_curto(self):
        c = self.comparar(self.cmd("null"), self.cmd("null", n=self.N - 5))
        self.assertEqual(c.lidos, self.N - 5)
        self.assertFalse(c.ok(exato=True))
        self.assertIn("só", c.texto(True))


if __name__ == "__main__":
    unittest.main()
