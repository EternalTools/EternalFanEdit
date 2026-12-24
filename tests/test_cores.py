# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Testes da 1.8: a base parecida com a fonte (EternalFanEdit_cores): a medida das cores e da nitidez (so numpy) e o
filtro do FFmpeg, que tem de fazer o que a conta preve.
"""
import os
import subprocess
import sys
import unittest

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

import EternalFanEdit_cores as cores  # noqa: E402


def _cena(k, h=270, w=480, seed=1):
    """Uma imagem "nitida" sintetica (ondas de cor + textura fina), RGB float."""
    rng = np.random.default_rng(seed + k)
    yy, xx = np.mgrid[0:h, 0:w]
    f = np.stack([128 + 100 * np.sin(xx / 30.0 + k) * np.cos(yy / 40.0),
                  128 + 90 * np.sin(yy / 25.0 + k),
                  128 + 80 * np.cos((xx + yy) / 35.0 + k)], -1)
    f += rng.normal(0, 10, (h, w, 1))
    return np.clip(f, 0, 255)


def _piorar(f):
    """A "base": borrada (gaussiana 2 px), lavada (contraste 0,75), menos saturada e puxada para o quente."""
    b = np.stack([cores._gauss(f[..., c].astype(np.float32), 2.0) for c in range(3)], -1)
    g = b.mean(-1, keepdims=True)
    b = g + (b - g) * 0.7
    b = 140 + (b - 140) * 0.75
    b[..., 0] += 12
    b[..., 2] -= 10
    return np.clip(b, 0, 255)


def _ffmpeg():
    try:
        return subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0
    except OSError:
        return False


class TestMedida(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fontes = [_cena(k) for k in range(5)]
        cls.bases = [_piorar(f) for f in cls.fontes]

    def test_cores_aproxima(self):
        pares = [(b[::4, ::4].astype(np.uint8), f[::4, ::4].astype(np.uint8)) for b, f in zip(self.bases, self.fontes)]
        aj = cores.medir_cores(pares)
        self.assertLess(aj["depois"], 0.5 * aj["antes"], aj)
        # as curvas sao crescentes (nenhuma cor troca de lugar)
        for c in aj["curvas"]:
            self.assertTrue(all(y >= x - 1e-9 for x, y in zip(c, c[1:])), c)
        # a base ajustada fica mais perto da fonte, tambem no tom: o vermelho a mais e o azul a menos somem
        b = cores.aplicar_cores(self.bases[0], aj)
        f = self.fontes[0]
        self.assertLess(abs(float((b[..., 0] - b[..., 2]).mean() - (f[..., 0] - f[..., 2]).mean())), 4.0)

    def test_nitidez_acha_o_borrado(self):
        lumas = [(cores.luma(b)[60:-60, 60:-60], cores.luma(f)[60:-60, 60:-60])
                 for b, f in zip(self.bases[:3], self.fontes[:3])]
        n = cores.medir_nitidez(lumas)
        self.assertGreater(n["forca"], 0.3, n)
        self.assertLess(n["detalhe_base"], 0.8, n)
        self.assertGreater(n["detalhe_depois"], n["detalhe_base"] + 0.1, n)
        self.assertLessEqual(n["detalhe_depois"], 1.05, n)            # nao passa da fonte

    def test_fonte_igual_nao_mexe(self):
        lumas = [(cores.luma(f)[60:-60, 60:-60], cores.luma(f)[60:-60, 60:-60]) for f in self.fontes[:2]]
        self.assertEqual(cores.medir_nitidez(lumas)["forca"], 0.0)
        pares = [(f[::4, ::4].astype(np.uint8),) * 2 for f in self.fontes[:2]]
        aj = cores.medir_cores(pares)
        self.assertLess(aj["antes"], 0.01)

    def test_filtro_desligado(self):
        aj = {"cores": {"curvas": [[i / 16.0 for i in range(17)]] * 3, "matriz": [1, 0, 0, 0, 1, 0, 0, 0, 1]},
              "nitidez": {"forca": 0.5, "sigma": 2.0}}
        self.assertEqual(cores.filtro_ajuste(aj, "bt709", modo="nao"), "")
        self.assertNotIn("convolution", cores.filtro_ajuste(aj, "bt709", modo="cores"))
        self.assertIn("convolution", cores.filtro_ajuste(aj, "bt709", modo="cores_nitidez"))


@unittest.skipUnless(_ffmpeg(), "sem FFmpeg")
class TestFiltroNoFFmpeg(unittest.TestCase):
    """O filtro do FFmpeg faz o que a conta (numpy) preve: e com a conta que a forca e escolhida."""

    def _rodar(self, img, cadeia):
        h, w = img.shape[:2]
        graf = ("[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv444p,%s"
                "scale=in_color_matrix=bt709:in_range=tv,format=rgb24[o]" % (cadeia + "," if cadeia else ""))
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
                            "-i", "-", "-filter_complex", graf, "-map", "[o]", "-f", "rawvideo", "-"],
                           input=np.clip(np.round(img), 0, 255).astype(np.uint8).tobytes(), capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode()[-500:])
        return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3).astype(np.float32)

    def test_nitidez_como_a_conta(self):
        img = _piorar(_cena(1))
        base = self._rodar(img, "")
        y0 = cores.luma(base)
        for forca, sigma in ((0.5, 1.5), (1.3, 3.0)):
            real = cores.luma(self._rodar(img, cores.filtro_nitidez(forca, sigma) + ",format=yuv444p"))
            conta = y0 + forca * (y0 - cores._gauss(y0, sigma))
            m = 30
            self.assertLess(float(np.abs(real - conta)[m:-m, m:-m].mean()), 0.8)
            # nas faixas de detalhe que contam (sem a mais fina, que e arredondamento), a mesma energia (+-8%)
            for u, v in list(zip(cores._faixas(real), cores._faixas(conta)))[1:]:
                self.assertAlmostEqual(cores._energia(u) / cores._energia(v), 1.0, delta=0.08)

    def test_tela_lisa_continua_lisa(self):
        img = np.full((72, 128, 3), 90.0)
        out = self._rodar(img, cores.filtro_nitidez(1.4, 4.0) + ",format=yuv444p")
        self.assertLess(float(np.abs(out - self._rodar(img, "")).max()), 1.01)

    def test_cores_como_a_conta(self):
        f = _cena(2)
        b = _piorar(f)
        pares = [(b[::4, ::4].astype(np.uint8), f[::4, ::4].astype(np.uint8))]
        aj = cores.medir_cores(pares)
        real = self._rodar(b, cores.filtro_ajuste({"cores": aj}, "bt709"))
        conta = cores.aplicar_cores(self._rodar(b, ""), aj)
        self.assertLess(float(np.abs(real - conta).mean()), 1.5)
        self.assertLess(float(np.abs(real - f).mean()), 0.6 * float(np.abs(self._rodar(b, "") - f).mean()))


if __name__ == "__main__":
    unittest.main()
