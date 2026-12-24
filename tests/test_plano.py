# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Plano do video (sem FFmpeg): onde a copia sem perda para e volta, quais quadros viram ponte recodificada.
O indice de quadros e o pre-teste sao simulados: GOP de 24 quadros, quadros-chave abertos (com 2 quadros iniciais)
e alguns fechados; o pre-teste aprova so os quadros-chave de uma lista.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
from tests.test_modelo import projeto  # noqa: E402

FECHADOS = {240, 480, 960}                 # quadros-chave sem quadros iniciais
APROVADOS = {72, 264, 480, 1008}           # passam no pre-teste (alem dos IDR)


class IndiceFalso(render.IndiceBase):
    def __init__(self, p):
        self.p = p
        self.f = p.filme
        self.v = p.filme.video
        self.total = p.filme.n_quadros
        self.quadros = {}
        for k in range(0, self.total, 24):
            self.quadros[k] = core.Quadro(pts=k, n=k, chave=True, iniciais=0 if (k in FECHADOS or k == 0) else 2,
                                          idr=(k == 0), limpo=True)
        self.lidos = [(0, self.total)]

    def ler(self, i0, i1):
        pass


class PlanejadorFalso(render.Planejador):
    def __init__(self, p):
        self.p = p
        self.ind = IndiceFalso(p)
        self.pre = {}
        self.cancelar = None
        self.v = p.filme.video

    def pre_teste(self, k):
        return k in APROVADOS


class TestPlano(unittest.TestCase):
    def plano(self, p):
        return PlanejadorFalso(p).planejar()

    def test_insercao_no_meio_de_gop(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(250, fo.id, 10.0, 20.0)
        pl = self.plano(p)
        tipos = [(x.tipo, x.a, x.b) if x.tipo == "copia" else ("bloco",) for x in pl.partes]
        # a copia para antes do quadro-chave 240 (fechado: sem iniciais); ponte 240..250; cena; ponte 250..264;
        # a copia volta no 264 (aprovado no pre-teste; os quadros-chave abertos 240+24 e 264 tem 2 iniciais)
        self.assertEqual(tipos[0], ("copia", 0, 240))
        self.assertEqual(tipos[1], ("bloco",))
        self.assertEqual(tipos[2], ("copia", 264, 2400))
        bloco = pl.partes[1]
        self.assertEqual([(x.a, x.b) if isinstance(x, render.PecaBase) else "cena" for x in bloco.pecas],
                         [(240, 250), "cena", (250, 264)])
        self.assertEqual(pl.total, p.total_quadros())
        self.assertEqual(sum(x.n for x in pl.partes), pl.total)

    def test_insercao_em_quadro_chave_aprovado(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(480, fo.id, 10.0, 20.0)
        pl = self.plano(p)
        # 480 e fechado e aprovado: a copia para exatamente ali e volta exatamente ali (nenhuma ponte)
        self.assertEqual([(x.a, x.b) for x in pl.partes if x.tipo == "copia"], [(0, 480), (480, 2400)])
        self.assertEqual(pl.recodificados_base, 0)

    def test_copia_termina_antes_dos_iniciais(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(100, fo.id, 10.0, 20.0)
        pl = self.plano(p)
        # o quadro-chave 96 e aberto (2 iniciais: 94 e 95 dependem dele): a copia vai so ate 94
        self.assertEqual((pl.partes[0].a, pl.partes[0].b), (0, 94))
        self.assertEqual((pl.partes[1].pecas[0].a, pl.partes[1].pecas[0].b), (94, 100))

    def test_corte_base_base(self):
        p = projeto()
        p.remover_trecho_base(480, 960)
        pl = self.plano(p)
        # 480 e 960 sao fechados, mas entre duas copias precisa de um bloco (o IDR que zera o decodificador):
        # a base depois do corte volta no proximo aprovado (1008), com ponte 960..1008
        copias = [(x.a, x.b) for x in pl.partes if x.tipo == "copia"]
        self.assertEqual(copias, [(0, 480), (1008, 2400)])
        self.assertEqual(pl.recodificados_base, 48)

    def test_pedaco_curto_recodificado(self):
        p = projeto()
        p.remover_trecho_base(100, 300)
        p.remover_trecho_base(310, 1000)
        pl = self.plano(p)
        # o pedaco 300..310 nao tem quadro-chave aprovado dentro: entra todo recodificado
        blocos = [x for x in pl.partes if x.tipo == "bloco"]
        pecas = [(pc.a, pc.b) for b in blocos for pc in b.pecas]
        self.assertIn((300, 310), pecas)
        self.assertEqual(sum(x.n for x in pl.partes), p.total_quadros())


if __name__ == "__main__":
    unittest.main()
