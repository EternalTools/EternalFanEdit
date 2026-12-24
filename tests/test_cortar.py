# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
1.4.2: cortar um trecho do filme (marcas I / O + Ctrl+X) tambem DENTRO de cenas inseridas da fonte (sem FFmpeg).

Caso real: o show do Michael Jackson tinha um noticiario no comeco de uma cena extra da fonte; o corte so tirava
pedacos da base.
"""
import os
import sys
import unittest
from fractions import Fraction

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402

FPS = Fraction(25)
N = 3000


def projeto():
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=FPS, largura=720, altura=480, sar=Fraction(1),
                   inicio=0.0, pix_fmt="yuv420p")
    p.filme = core.Filme(caminho="base.mkv", duracao=120.0, fluxos=[v], n_quadros=N)
    p.base = "base.mkv"
    p.linha = [core.Segmento(tipo="base", ini=0, fim=N)]
    fo = p.adicionar_fonte("fonte.mkv", por_cima=False)
    fo.analise = {"velocidade": 1.0, "av_desloc": 0.0, "fonte_duracao": 400.0, "trechos": [], "cenas": []}
    # cena extra de 100 s (2500 quadros) depois do quadro 1000 da base
    s = p.inserir_cena(1000, fo.id, 200.0, 300.0, nome="Cena extra 1", cena="c1")
    return p, fo, s


class TestCortarDentroDaCena(unittest.TestCase):
    def test_comeco_da_cena(self):
        p, fo, s = projeto()
        self.assertEqual(p.total_quadros(), N + 2500)
        tirados = p.cortar_saida(1000, 1000 + 250)          # os 10 primeiros segundos da cena (o noticiario)
        self.assertEqual(tirados, 250)
        cena = [x for x in p.linha if x.tipo == "fonte"]
        self.assertEqual(len(cena), 1)
        self.assertAlmostEqual(cena[0].ini, 210.0)
        self.assertAlmostEqual(cena[0].fim, 300.0)
        self.assertEqual(cena[0].cena, "c1")

    def test_meio_da_cena_vira_duas(self):
        p, fo, s = projeto()
        tirados = p.cortar_saida(1500, 1750)                  # 20 s a 30 s da cena
        self.assertEqual(tirados, 250)
        cena = [x for x in p.linha if x.tipo == "fonte"]
        self.assertEqual([(round(x.ini, 3), round(x.fim, 3)) for x in cena], [(200.0, 220.0), (230.0, 300.0)])
        self.assertNotEqual(cena[0].id, cena[1].id)
        self.assertEqual(p.total_quadros(), N + 2250)

    def test_corte_que_pega_base_e_cena(self):
        p, fo, s = projeto()
        tirados = p.cortar_saida(900, 1100)                    # 100 da base + 100 da cena
        self.assertEqual(tirados, 200)
        self.assertEqual([(x.tipo, round(x.ini, 3), round(x.fim, 3)) for x in p.linha],
                         [("base", 0, 900), ("fonte", 204.0, 300.0), ("base", 1000, N)])

    def test_cena_inteira_sai(self):
        p, fo, s = projeto()
        p.cortar_saida(1000, 3500)
        self.assertEqual([x.tipo for x in p.linha], ["base"])
        self.assertEqual(p.total_quadros(), N)

    def test_com_fonte_por_cima(self):
        p, fo, s = projeto()
        fo.analise["trechos"] = [{"fonte_ini": 0.0, "fonte_fim": 40.0, "base_ini": 0.0, "desloc": 0.0, "ncc": 0.9}]
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        self.assertTrue(any(x.sobreposicao for x in p.linha))
        antes = p.total_quadros()
        self.assertEqual(p.cortar_saida(500, 600), 100)        # corta dentro do pedaco por cima (base)
        self.assertEqual(p.total_quadros(), antes - 100)
        self.assertTrue(any(x.sobreposicao for x in p.linha))  # a fonte por cima volta


class TestCenaDentroDaFonte(unittest.TestCase):
    def test_cena_que_passa_do_fim_da_fonte(self):
        # a fonte do MJ tem 1h26; a analise de um arquivo com o som quebrado achou uma cena ate 2:59:44
        v = core.Fluxo(idx=0, tipo="video", codec="mpeg2video", fps=Fraction(30000, 1001), largura=720, altura=480,
                       sar=Fraction(1), inicio=0.0, pix_fmt="yuv420p")
        f = core.Filme(caminho="fonte.mkv", duracao=5171.5, fluxos=[v], n_quadros=None)
        cenas = [{"tipo": "extra", "fonte_ini": 5076.0, "fonte_fim": 10784.0},
                 {"tipo": "extra", "fonte_ini": 6000.0, "fonte_fim": 6100.0},
                 {"tipo": "extra", "fonte_ini": 100.0, "fonte_fim": 110.0},
                 {"tipo": "falta", "fonte_ini": 9000.0, "fonte_fim": 9000.0}]
        avisos = []
        ok = sinc.dentro_da_fonte(cenas, f, avisos.append)
        self.assertEqual(len(ok), 3)
        self.assertAlmostEqual(ok[0]["fonte_fim"], 5171.5)
        self.assertTrue(ok[0]["cortada_no_fim"])
        self.assertEqual(ok[1]["fonte_ini"], 100.0)
        self.assertEqual(len(avisos), 2)


if __name__ == "__main__":
    unittest.main()
