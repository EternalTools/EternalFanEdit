# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""Legendas (SRT, ASS e PGS) e capitulos reposicionados na linha do tempo nova (sem FFmpeg)."""
import os
import struct
import sys
import tempfile
import unittest
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import EternalFanEdit_render as render  # noqa: E402
from tests.test_modelo import projeto, FPS  # noqa: E402

SRT = """1
00:00:10,000 --> 00:00:12,000
Antes

2
00:00:41,000 --> 00:00:43,000
Atravessa a cena extra

3
00:01:20,000 --> 00:01:22,000
Num trecho cortado

4
00:01:40,000 --> 00:01:41,000
Depois
"""

ASS = """[Script Info]
ScriptType: v4.00+

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:10.00,0:00:12.00,Default,,0,0,0,,Antes
Dialogue: 0,0:00:41.00,0:00:43.00,Default,,0,0,0,,Atravessa, com vírgula
"""


def _seg(tipo, pts, corpo):
    return b"PG" + struct.pack(">II", pts, 0) + bytes([tipo]) + struct.pack(">H", len(corpo)) + corpo


def _pcs(n_obj, numero, estado=0x80):
    corpo = struct.pack(">HHB", 1920, 1080, 0x10) + struct.pack(">H", numero) + bytes([estado, 0, 0, n_obj])
    if n_obj:
        corpo += struct.pack(">HBBHH", 0, 0, 0, 100, 900)
    return corpo


def sup_teste(caminho):
    """Uma legenda que aparece em 41 s e some em 43 s; outra de 100 s a 101 s."""
    dados = b""
    for t_mostra, t_some, n in ((41.0, 43.0, 1), (100.0, 101.0, 3)):
        p = int(t_mostra * 90000)
        dados += _seg(0x16, p, _pcs(1, n)) + _seg(0x17, p, b"\x01\x00\x00\x00\x00\x00\x10\x00\x10") + \
            _seg(0x14, p, b"\x00\x00") + _seg(0x15, p, b"\x00\x00\x00\x80\x00\x00\x04\x00\x10\x00\x10") + \
            _seg(0x80, p, b"")
        q = int(t_some * 90000)
        dados += _seg(0x16, q, _pcs(0, n + 1, 0x00)) + _seg(0x17, q, b"\x01\x00\x00\x00\x00\x00\x10\x00\x10") + \
            _seg(0x80, q, b"")
    with open(caminho, "wb") as f:
        f.write(dados)


def montar():
    """Base de 2400 quadros; cena de 10 s antes do quadro 1000 (41,7 s); corte de 1900 a 2000 (79,2-83,4 s)."""
    p = projeto()
    fo = p.adicionar_fonte("dvd.mkv")
    p.inserir_cena(1000, fo.id, 40.0, 50.0)
    p.remover_trecho_base(1900, 2000)
    return p


class TestLegendas(unittest.TestCase):
    def test_srt(self):
        p = montar()
        ponto = float(Fraction(1000) / FPS)            # 41,708 s: onde a cena entra
        extra = float(Fraction(240) / FPS)             # 10,01 s de cena
        corte = float(Fraction(100) / FPS)
        with tempfile.TemporaryDirectory() as d:
            ent, sai = os.path.join(d, "a.srt"), os.path.join(d, "b.srt")
            with open(ent, "w", encoding="utf-8") as f:
                f.write(SRT)
            render.retimar_texto(p, ent, sai, "srt")
            ev = render.ler_srt(sai)
        textos = [e[2] for e in ev]
        self.assertEqual(textos.count("Atravessa a cena extra"), 2)        # partida em volta da cena
        self.assertNotIn("Num trecho cortado", textos)
        a = [e for e in ev if e[2] == "Atravessa a cena extra"]
        self.assertAlmostEqual(a[0][0], 41.0, places=2)
        self.assertAlmostEqual(a[0][1], ponto, places=2)
        self.assertAlmostEqual(a[1][0], ponto + extra, places=2)
        self.assertAlmostEqual(a[1][1], 43.0 + extra, places=2)
        dep = next(e for e in ev if e[2] == "Depois")
        self.assertAlmostEqual(dep[0], 100.0 + extra - corte, places=2)

    def test_ass(self):
        p = montar()
        extra = float(Fraction(240) / FPS)
        with tempfile.TemporaryDirectory() as d:
            ent, sai = os.path.join(d, "a.ass"), os.path.join(d, "b.ass")
            with open(ent, "w", encoding="utf-8") as f:
                f.write(ASS)
            render.retimar_texto(p, ent, sai, "ass")
            with open(sai, encoding="utf-8") as f:
                linhas = [l for l in f.read().splitlines() if l.startswith("Dialogue:")]
        self.assertEqual(len(linhas), 3)
        self.assertIn("Atravessa, com vírgula", linhas[-1])
        self.assertIn(render._t_ass(43.0 + extra), linhas[-1])

    def test_pgs(self):
        p = montar()
        extra = float(Fraction(240) / FPS)
        corte = float(Fraction(100) / FPS)
        ponto = float(Fraction(1000) / FPS)
        with tempfile.TemporaryDirectory() as d:
            ent, sai = os.path.join(d, "a.sup"), os.path.join(d, "b.sup")
            sup_teste(ent)
            render.retimar_pgs(p, ent, sai)
            conj = render.ler_sup(sai)
        tempos = [(round(c["pts"] / 90000.0, 2), render._objetos(c)) for c in conj]
        # 41 s aparece; no ponto da cena some; depois da cena reaparece (redesenhada) e some em 43 s + cena
        self.assertIn((41.0, 1), tempos)
        self.assertIn((round(ponto, 2), 0), tempos)
        self.assertIn((round(ponto + extra, 2), 1), tempos)
        self.assertIn((round(43.0 + extra, 2), 0), tempos)
        self.assertIn((round(100.0 + extra - corte, 2), 1), tempos)
        redesenho = next(c for c in conj if round(c["pts"] / 90000.0, 2) == round(ponto + extra, 2) and
                         render._objetos(c) == 1)
        self.assertEqual(render._pcs(redesenho)[3][7], 0x80)          # inicio de epoca: redesenha tudo
        self.assertTrue(render._tem_dados(redesenho))

    def test_capitulos(self):
        p = montar()
        p.filme.capitulos = [(0.0, 30.0, "Abertura"), (30.0, 80.0, "Meio"), (80.0, 100.0, "Final")]
        extra = float(Fraction(240) / FPS)
        corte = float(Fraction(100) / FPS)
        caps = render.capitulos_saida(p)
        self.assertEqual([c[1] for c in caps], ["Abertura", "Meio", "Final"])
        self.assertAlmostEqual(caps[1][0], 30.0, places=3)
        # "Final" comecava em 80 s, dentro do trecho cortado (79,2-83,4): passa para onde a base volta
        self.assertAlmostEqual(caps[2][0], float(Fraction(1900) / FPS) + extra, places=2)
        _ = corte
        caps2 = render.capitulos_saida(p, incluir_cenas=True)
        self.assertEqual(len(caps2), 4)


if __name__ == "__main__":
    unittest.main()
