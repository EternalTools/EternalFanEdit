# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
"Imagem igual a da base" (1.3.1): a fonte entra com a mesma proporcao e a mesma posicao da imagem da base, sem
pulo nas emendas (o caso do clipe do Gonzaguinha: o VHS 8% mais estreito que o remux).
  * sem midia: os momentos comparados (espalhados, perto das emendas), cobertura e zoom, o filtro transparente, a
    escolha do enquadramento (igualar ou a proporcao da propria fonte), o zoom so nas cenas, a base por baixo de um
    pedaco "por cima", desfazer;
  * com o FFmpeg: a leitura continua do som respeita um buraco nos horarios (como o player), sem adiantar o resto.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_imagem as imagem  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402

FPS = Fraction(30000, 1001)


def video(largura, altura, sar=Fraction(1), codec="h264"):
    return core.Fluxo(idx=0, tipo="video", codec=codec, fps=FPS, largura=largura, altura=altura, sar=sar,
                      inicio=0.0, pix_fmt="yuv420p")


def projeto_por_cima():
    """Base VHS 320x240 com uma fonte 1280x720 (pixel 3:4) por cima nos quadros 300..900."""
    p = core.Projeto()
    p.filme = core.Filme(caminho="vhs.mp4", duracao=60.0, fluxos=[video(320, 240)], n_quadros=1798)
    p.base = p.filme.caminho
    fo = core.Fonte(id="f1", caminho="remux.mkv", nome="remux")
    casado = {"ex": 0.2352, "ey": 0.3403, "tx": 10.0, "ty": -4.0, "modo": "auto", "metodo": "quadros",
              "base_ativa": [0, 0, 320, 240], "fonte_ativa": [0, 0, 1280, 720], "zoom_cobrir": 1.03}
    proprio = {"ex": 0.25, "ey": 1 / 3.0, "tx": 0.0, "ty": 0.0, "modo": "auto", "metodo": "proprio",
               "base_ativa": [0, 0, 320, 240], "fonte_ativa": [0, 0, 1280, 720]}
    fo.analise = {"velocidade": 1.0, "enquadramento": casado, "enquadramento_proprio": proprio, "trechos": [],
                  "cenas": []}
    p.fontes = [fo]
    cima = core.Segmento(tipo="fonte", ini=10.0, fim=30.0, fonte="f1", substitui=[300, 900], sobreposicao="f1")
    cena = core.Segmento(tipo="fonte", ini=40.0, fim=45.0, fonte="f1")
    p.linha = [core.Segmento(tipo="base", ini=0, fim=300), cima, core.Segmento(tipo="base", ini=900, fim=1798),
               cena]
    return p, fo, cima, cena


class TestMomentos(unittest.TestCase):
    def test_clipe_num_trecho_so_ganha_muitos_momentos(self):
        trechos = [{"fonte_ini": 0.0, "fonte_fim": 216.0, "desloc": 15.0}]
        m = sinc.momentos_para_comparar(trechos, 1.0)
        self.assertGreaterEqual(len(m), 14)                 # antes: 2 (um momento escuro derrubava tudo)
        tfs = sorted(t for t, _ in m)
        self.assertAlmostEqual(tfs[0], 1.0, places=3)       # perto da emenda do comeco...
        self.assertAlmostEqual(tfs[-1], 215.0, places=3)    # ... e da do fim
        for tf, tb in m:
            self.assertAlmostEqual(tb, tf + 15.0, places=6)

    def test_muitos_trechos_curtos_e_nenhum(self):
        trechos = [{"fonte_ini": 10.0 * i, "fonte_fim": 10.0 * i + 3.0, "desloc": 0.5} for i in range(40)]
        m = sinc.momentos_para_comparar(trechos, 1.001)
        self.assertLessEqual(len(m), 16)
        self.assertEqual(sinc.momentos_para_comparar([], 1.0), [])
        self.assertEqual(sinc.momentos_para_comparar([{"fonte_ini": 0, "fonte_fim": 0.8, "desloc": 0}], 1.0), [])


class TestCobertura(unittest.TestCase):
    def test_cobre_e_zoom(self):
        fv = video(1280, 720, Fraction(3, 4))
        casado = {"ex": 0.2352, "ey": 0.3403, "tx": 10.0, "ty": -4.0, "fonte_ativa": [0, 0, 1280, 720]}
        self.assertFalse(imagem.cobre(casado, fv, [0, 0, 320, 240]))          # faltam 10 px de cada lado
        self.assertEqual(imagem.zoom_para_cobrir(casado, fv, [0, 0, 320, 240]), 1.0)   # 6% > 4%: nada
        k = imagem.zoom_para_cobrir(casado, fv, [0, 0, 320, 240], limite=1.10)
        self.assertAlmostEqual(k, 160.0 / 150.0, delta=0.005)
        cheio = {"ex": 0.25, "ey": 1 / 3.0, "tx": 0.0, "ty": 0.0}
        self.assertTrue(imagem.cobre(cheio, fv, [0, 0, 320, 240]))

    def test_filtro_transparente(self):
        fv, bv = video(1280, 720, Fraction(3, 4)), video(320, 240)
        t = {"ex": 0.2352, "ey": 0.3403, "tx": 10.0, "ty": -4.0, "fonte_ativa": [0, 0, 1280, 720]}
        f = imagem.filtro_enquadramento(t, fv, bv, [0, 0, 320, 240], transparente=True)
        self.assertIn("format=yuva444p", f)
        self.assertIn("color=black@0", f)
        self.assertIn("pad=320:240:10:0", f)                 # no lugar medido; o que sai em cima e cortado
        self.assertIn("crop=301:240:0:4", f)
        self.assertEqual(imagem.filtro_barras_base(bv, [0, 30, 320, 180]),
                         "crop=320:180:0:30,pad=320:240:0:30:black,setsar=%s" % imagem._sar_texto(bv.sar))


class TestEscolha(unittest.TestCase):
    def test_igualar_ou_proporcao_propria(self):
        p, fo, cima, cena = projeto_por_cima()
        fv = core.Filme(caminho="remux.mkv", fluxos=[video(1280, 720, Fraction(3, 4))])
        t = render.enquadramento_do_segmento(p, cima, fv, None)
        self.assertAlmostEqual(t["ex"], 0.2352, places=4)        # por cima: o casado, sem zoom (a base vai por baixo)
        t = render.enquadramento_do_segmento(p, cena, fv, None)
        self.assertAlmostEqual(t["ex"], 0.2352 * 1.03, places=4)  # cena: o casado com o zoom que cobre
        fo.igualar = False
        for s in (cima, cena):
            t = render.enquadramento_do_segmento(p, s, fv, None)
            self.assertAlmostEqual(t["ex"], 0.25, places=4)
            self.assertAlmostEqual(t["ey"], 1 / 3.0, places=4)
        self.assertEqual(render.enquadramento_automatico_da_fonte(fo)["metodo"], "proprio")

    def test_fundo_da_base(self):
        p, fo, cima, cena = projeto_por_cima()
        self.assertEqual(render.fundo_da_base(cima, 600), 300)
        self.assertEqual(render.fundo_da_base(cima, 10, 25), 325)
        self.assertIsNone(render.fundo_da_base(cima, 601))       # passaria do pedaco da base
        self.assertIsNone(render.fundo_da_base(cena, 30))        # cena inserida: nada por baixo

    def test_pedacos_por_cima_tem_a_base_por_baixo(self):
        p, fo, cima, cena = projeto_por_cima()
        fundos = [render.fundo_da_base(s, n) for s, q0, n in p.posicoes() if s.tipo == "fonte"]
        self.assertEqual(fundos, [300, None])

    def test_desfazer_e_projeto(self):
        p, fo, cima, cena = projeto_por_cima()
        foto = p.foto()
        fo.igualar = False
        p.restaurar(foto)
        self.assertTrue(fo.igualar)
        d = fo.para_json()
        self.assertTrue(core.Fonte.de_json(d).igualar)
        d.pop("igualar")
        self.assertTrue(core.Fonte.de_json(d).igualar)          # projeto antigo: igualar e o padrao
        fo.igualar = False
        self.assertFalse(core.Fonte.de_json(fo.para_json()).igualar)

    def test_diferenca_de_proporcao(self):
        p, fo, cima, cena = projeto_por_cima()
        an = fo.analise
        d = sinc.diferenca_de_proporcao(an["enquadramento"], an["enquadramento_proprio"])
        self.assertAlmostEqual(d, (0.2352 / 0.3403) / 0.75 - 1, places=6)   # a base ~7,8% mais estreita
        self.assertLess(d, -0.07)


@unittest.skipUnless(shutil.which("ffmpeg"), "precisa do FFmpeg")
class TestBuracoNosHorarios(unittest.TestCase):
    """Um buraco de 7 ms nos horarios do som (um MP4 emendado, uma captura) vira silencio, como no player."""

    def test_leitura_continua_respeita_o_buraco(self):
        tmp = tempfile.mkdtemp(prefix="efe_buraco_")
        try:
            arq = os.path.join(tmp, "buraco.mka")
            # 6 s de som com textura; depois de 2 s, os horarios pulam 336 amostras (7 ms) para a frente
            subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "anoisesrc=d=6:c=brown:r=48000:seed=7,lowpass=f=3000", "-af",
                            "asetpts=PTS+if(gte(PTS*TB\\,2)\\,336\\,0)", "-c:a", "flac", arq], check=True)
            ferr = core.achar_ferramentas()
            sr = 48000
            alvo = 4 * sr
            lb = render.LeitorPCM(ferr, arq, "0:a:0", sr, "mono", 1, 0.0, inicio=0)
            x = lb.ler(alvo, sr // 2)[:, 0].astype(np.float64)       # lendo direto do comeco
            lb.fechar()
            lb2 = render.LeitorPCM(ferr, arq, "0:a:0", sr, "mono", 1, 3.0, inicio=3 * sr)
            y = lb2.ler(alvo, sr // 2)[:, 0].astype(np.float64)      # pulando para perto
            lb2.fechar()
            m = len(x)
            c = np.fft.irfft(np.fft.rfft(x, 2 * m) * np.conj(np.fft.rfft(y, 2 * m)))
            k = int(np.argmax(np.abs(c)))
            k = k - 2 * m if k > m else k
            self.assertLessEqual(abs(k), 48, "a leitura continua ficou %d amostras fora" % k)   # < 1 ms
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
