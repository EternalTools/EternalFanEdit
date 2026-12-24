# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Desenho do som e faixas das fontes na linha do tempo:
  * onda_de: o pico a cada 10 ms;
  * trechos_efetivos: os trechos da fonte acabam/comecam exatamente nas bordas das cenas e nunca passam do arquivo;
  * ler_pcm_varias (precisa do FFmpeg): varias faixas numa passada so dao exatamente o mesmo som da analise que
    ler uma de cada vez, e o desenho do som chega aos pedacos enquanto le.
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
import EternalFanEdit_sinc as sinc  # noqa: E402


class TestOnda(unittest.TestCase):
    def test_picos(self):
        x = np.zeros(8000, np.int16)
        x[100] = -32768
        x[5000] = 1234
        o = sinc.onda_de(x)
        self.assertEqual(len(o), 100)                       # 1 s = 100 pontos de 10 ms
        self.assertEqual(o.dtype, np.uint16)
        self.assertEqual(int(o[1]), 32768)                  # -32768 vira 32768 (sem estourar)
        self.assertEqual(int(o[62]), 1234)
        self.assertEqual(int(o.sum()), 32768 + 1234)

    def test_curto(self):
        self.assertEqual(len(sinc.onda_de(np.zeros(10, np.int16))), 0)


class TestTrechos(unittest.TestCase):
    def setUp(self):
        import EternalFanEdit_linha as lt
        self.lt = lt

    def test_bordas_das_cenas(self):
        # fonte com 10 s a mais no tempo 40 da base; os trechos (janelas de 8 s) passam/param antes do ponto certo
        trechos = [{"fonte_ini": 0.0, "fonte_fim": 44.0, "base_ini": 0.0, "desloc": 0.0},
                   {"fonte_ini": 52.0, "fonte_fim": 110.0, "base_ini": 42.0, "desloc": -10.0}]
        cenas = [{"tipo": "extra", "base_t": 40.0, "base_t_fim": 40.0, "d1_s": 0.0, "d2_s": -10.0}]
        r = self.lt.trechos_efetivos(trechos, cenas, 1.0, dur_fonte=105.0)
        self.assertEqual(len(r), 2)
        self.assertAlmostEqual(r[0][1], 40.0)               # o de antes acaba onde a cena entra
        self.assertAlmostEqual(r[1][0], 40.0)               # o de depois comeca logo depois dela (na base)
        self.assertAlmostEqual(r[1][1], 95.0)               # e nao passa do fim do arquivo da fonte (105 - 10)

    def test_versao_diferente(self):
        trechos = [{"fonte_ini": 0.0, "fonte_fim": 30.0, "base_ini": 0.0, "desloc": 0.0},
                   {"fonte_ini": 28.0, "fonte_fim": 60.0, "base_ini": 30.0, "desloc": 2.0}]
        cenas = [{"tipo": "diferente", "base_t": 25.0, "base_t_fim": 33.0, "d1_s": 0.0, "d2_s": 2.0}]
        r = self.lt.trechos_efetivos(trechos, cenas, 1.0)
        self.assertAlmostEqual(r[0][1], 25.0)
        self.assertAlmostEqual(r[1][0], 33.0)


def tem_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg")
class TestLerVarias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_onda_")
        cls.arq = os.path.join(cls.tmp, "duas_faixas.mkv")
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "anoisesrc=d=40:c=pink:r=48000:a=0.3", "-f", "lavfi", "-i", "sine=f=440:d=40:r=44100",
                        "-map", "0", "-map", "1", "-c:a:0", "flac", "-c:a:1", "ac3", "-b:a:1", "192k", cls.arq],
                       check=True)
        cls.ferr = core.achar_ferramentas()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _limpar_cache(self, f):
        for p in range(len(f.audios)):
            for tipo in (sinc.TIPO_PCM, sinc.TIPO_ONDA):
                a = sinc._arq_cache(f, tipo, p)
                if a.is_file():
                    a.unlink()

    def test_igual_a_uma_de_cada_vez(self):
        f = core.sondar(self.arq, self.ferr, cache=False)
        self._limpar_cache(f)
        separadas = [sinc.ler_pcm(self.ferr, f, p) for p in range(2)]
        self._limpar_cache(f)
        eventos = []
        sinc.ler_pcm_varias(self.ferr, f, range(2), ao_onda=lambda p, o: eventos.append((p, len(o))))
        for p in range(2):
            juntas = sinc.ler_pcm(self.ferr, f, p)              # agora vem do cache que ler_pcm_varias encheu
            self.assertTrue(np.array_equal(separadas[p], juntas), "faixa %d diferente" % p)
            o = sinc.onda_guardada(f, p)
            self.assertTrue(np.array_equal(o, sinc.onda_de(juntas)))
            self.assertIn((p, len(o)), eventos)                 # o desenho final foi avisado
        self._limpar_cache(f)


if __name__ == "__main__":
    unittest.main()
