# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Proporcao (aspect ratio) das fontes e das cenas (EternalFanEdit_aspecto):
  * quadros sinteticos (so numpy): barras, bordas sujas de VHS (apagamento, troca de cabecas, linha de dados),
    legenda dentro da barra, imagem deslocada, cena escura, esticada/achatada/pixel errado, a correcao centrada e
    sem distorcer, a conferencia pela base;
  * de ponta a ponta (FFmpeg com libx264): a analise de fontes esticada 33% e cortada dos lados (pan & scan) contra
    a base de teste acha a proporcao certa pelos quadros (o ajuste sozinho so procura +-8%); e uma fonte 8% mais larga
    que a base entra igualada a ela (1.3.1), com a base por baixo onde ela nao cobre.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_aspecto as aspecto  # noqa: E402
import EternalFanEdit_core as core  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")


def textura(h, w, semente):
    """Imagem "natural" (ruido 1/f): sem padroes repetidos."""
    rng = np.random.default_rng(semente)
    F = np.fft.fft2(rng.normal(size=(h, w)))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    img = np.real(np.fft.ifft2(F / f ** 1.1))
    img = (img - img.min()) / (img.max() - img.min())
    return (30 + 200 * img).astype(np.float32)


def vhs(semente, W=720, H=480, esq=8, dir_=10, desloc=0, troca=6, ruido=3.0):
    """Quadro de VHS: apagamento escuro e chiado nas laterais, 3 linhas pretas e a linha de dados (tracos) no topo,
    troca de cabecas (linhas deslocadas) no pe."""
    rng = np.random.default_rng(semente + 1000)
    q = np.full((H, W), 16.0, np.float32)
    q[4:, esq:W - dir_] = textura(H - 4, W - esq - dir_, semente)
    if desloc:
        q = np.roll(q, desloc, axis=1)
        q[:, :desloc] = 16.0
    for x in range(100, 600, 40):
        q[3, x:x + 20] = 235.0
    for k in range(troca):
        y = H - troca + k
        q[y] = np.roll(q[y], 8 + 5 * k)
    q += rng.normal(0, ruido, q.shape)
    return np.clip(q, 0, 255)


def caixa(semente, W, H, x, y, w, h, legenda=False):
    q = np.full((H, W), 16.0, np.float32)
    q[y:y + h, x:x + w] = textura(h, w, semente)
    if legenda:
        rng = np.random.default_rng(semente)
        q[y + h + 20:y + h + 50, W // 2 - 150:W // 2 + 150] = 235.0 * (rng.random((30, 300)) > 0.6)
    q += np.random.default_rng(semente + 7).normal(0, 1.5, q.shape)
    return np.clip(q, 0, 255)


def medir(quadros, W, H, sar, esperado=None, **kw):
    a = aspecto.medir([(q, q) for q in quadros], W, H, sar, **kw)
    return aspecto.diagnosticar(a, esperado)


class TestAreaUtil(unittest.TestCase):
    def test_vhs_bordas_sujas(self):
        a = medir([vhs(s) for s in range(10)], 720, 480, Fraction(10, 11))
        self.assertEqual(a.bordas["esq"][0], 8)
        self.assertEqual(a.bordas["dir"][0], 10)
        self.assertEqual(sum(a.bordas["topo"]), 4)              # 3 linhas pretas + a linha de dados
        self.assertEqual(a.bordas["pe"][1], 6)                  # troca de cabecas, mesmo sem chiado nenhum
        self.assertEqual(a.area, [8, 4, 702, 470])
        self.assertIn("ok", a.diagnostico)                      # 4:3 (o esperado de uma fonte SD)
        self.assertEqual(a.nome_util, "4:3")
        self.assertFalse(a.incerto)

    def test_legenda_dentro_da_barra_nao_e_imagem(self):
        a = medir([caixa(s, 1280, 720, 0, 92, 1280, 536, legenda=(s % 2 == 0)) for s in range(10)], 1280, 720, 1)
        self.assertEqual(a.area, [0, 92, 1280, 536])
        self.assertEqual(a.nome_util, "2,39:1")

    def test_pillarbox_4_3_em_16_9(self):
        a = medir([caixa(s, 1280, 720, 160, 0, 960, 720) for s in range(10)], 1280, 720, 1, esperado=4 / 3)
        self.assertEqual(a.area, [160, 0, 960, 720])
        self.assertIn("barras", a.diagnostico)
        self.assertIn("ok", a.diagnostico)

    def test_imagem_deslocada_e_borda_faltando(self):
        a = medir([vhs(s, esq=8, dir_=0, desloc=20) for s in range(10)], 720, 480, Fraction(10, 11))
        self.assertEqual(a.bordas["esq"][0], 28)
        self.assertIn("falta_borda", a.diagnostico)
        b = medir([caixa(s, 720, 480, 40, 0, 660, 480) for s in range(10)], 720, 480, Fraction(10, 11))
        self.assertIn("deslocada", b.diagnostico)              # barras de 40 e 20 px

    def test_cena_escura_e_incerta(self):
        escuros = [np.clip(caixa(s, 720, 480, 0, 0, 720, 480) * 0.12, 0, 255) for s in range(10)]
        a = medir(escuros, 720, 480, Fraction(8, 9))
        self.assertTrue(a.incerto)
        self.assertIn("escura", a.motivo)

    def test_esticada_sem_referencia_e_incerta(self):
        # 4:3 enchendo um quadro 16:9: esticada ou cortada? Sem a base, nao da para saber
        a = medir([caixa(s, 640, 360, 0, 0, 640, 360) for s in range(8)], 640, 360, 1, esperado=4 / 3)
        self.assertIn("esticada", a.diagnostico)
        self.assertEqual(a.sar_corrigido, "3/4")
        self.assertTrue(a.incerto)

    def test_pixel_quadrado_em_ntsc(self):
        # 720x480 marcado 1:1: 3:2 nao e proporcao de video; com o pixel do NTSC 4:3 vira 4:3. Sem duvida.
        a = medir([caixa(s, 720, 480, 0, 0, 720, 480) for s in range(8)], 720, 480, 1)
        self.assertEqual(a.sar_corrigido, "8/9")
        self.assertFalse(a.incerto)
        self.assertAlmostEqual(a.dar_corrigido(), 4 / 3, places=3)

    def test_cena_herda_a_sujeira_da_captura(self):
        fonte = medir([vhs(s) for s in range(10)], 720, 480, Fraction(10, 11))
        cena = medir([vhs(s + 50) for s in range(6)], 720, 480, Fraction(10, 11), sujeira_fixa=fonte.bordas)
        self.assertEqual(cena.area, fonte.area)
        self.assertFalse(aspecto.difere_da_fonte(cena, fonte))
        outra = medir([caixa(s, 720, 480, 90, 0, 540, 480) for s in range(6)], 720, 480, Fraction(10, 11),
                      sujeira_fixa=fonte.bordas)
        self.assertTrue(aspecto.difere_da_fonte(outra, fonte))   # pillarbox: veio de outro lugar


class TestCorrecao(unittest.TestCase):
    def base(self, W=1280, H=720, sar=1):
        return core.Fluxo(idx=0, tipo="video", codec="h264", largura=W, altura=H, sar=Fraction(sar),
                          pix_fmt="yuv420p")

    def test_encaixar_centrado_sem_distorcer(self):
        a = medir([vhs(s) for s in range(10)], 720, 480, Fraction(10, 11))
        fonte_v = self.base(720, 480, Fraction(10, 11))
        t = aspecto.transformacao_corrigida(a, self.base(), [0, 0, 1280, 720], fonte_v, "encaixar")
        x, y, w, h = a.area
        larg, alt = t["ex"] * w, t["ey"] * h
        self.assertAlmostEqual(alt, 720, places=3)               # cabe inteira na altura
        self.assertAlmostEqual(larg / alt, a.dar_util, places=4)  # sem distorcer (pixel 1:1 na tela)
        self.assertAlmostEqual(t["tx"] + t["ex"] * x + larg / 2, 640, places=3)   # no centro

    def test_pixel_corrigido_volta_a_proporcao(self):
        a = medir([caixa(s, 640, 360, 0, 0, 640, 360) for s in range(8)], 640, 360, 1, esperado=4 / 3)
        t = aspecto.transformacao_corrigida(a, self.base(960, 720), [0, 0, 960, 720], self.base(640, 360), "preencher")
        self.assertAlmostEqual(t["ex"] * 640 / (t["ey"] * 360), 4 / 3, places=4)

    def test_deslocada_volta_para_o_centro(self):
        a = medir([vhs(s, esq=8, dir_=0, desloc=20) for s in range(10)], 720, 480, Fraction(10, 11))
        t = aspecto.transformacao_corrigida(a, self.base(720, 480, Fraction(10, 11)), [0, 0, 720, 480],
                                            self.base(720, 480, Fraction(10, 11)), "encaixar")
        x, y, w, h = a.area
        esq = t["tx"] + t["ex"] * x
        dir_ = 720 - (t["tx"] + t["ex"] * (x + w))
        self.assertAlmostEqual(esq, dir_, places=3)              # barras iguais dos dois lados

    def test_conferencia_pela_base(self):
        a = medir([caixa(s, 640, 360, 0, 0, 640, 360) for s in range(8)], 640, 360, 1, esperado=4 / 3)
        self.assertTrue(a.incerto)
        # o ajuste pelos quadros achou: escala vertical 2 e horizontal 1,5 (o pixel da fonte e 3/4)
        enq = {"metodo": "quadros", "ex": 1.5, "ey": 2.0, "tx": 0.0, "ty": 0.0, "nota": 0.7}
        aspecto.confirmar_com_referencia(a, enq, self.base(960, 720), [0, 0, 960, 720], self.base(640, 360))
        self.assertFalse(a.incerto)
        self.assertTrue(a.confirmado)
        self.assertIn("esticada", a.diagnostico)
        self.assertEqual(a.sar_corrigido, "3/4")
        # a fonte cobre um pouco menos que a base (falta 1% embaixo): zoom minimo para cobrir
        enq2 = {"metodo": "quadros", "ex": 1.5, "ey": 1.98, "tx": 0.0, "ty": 0.0, "nota": 0.7}
        aspecto.confirmar_com_referencia(a, enq2, self.base(960, 720), [0, 0, 960, 720], self.base(640, 360))
        self.assertGreater(a.zoom_cobrir, 1.0)
        self.assertLess(a.zoom_cobrir, 1.04)
        t = aspecto.aplicar_zoom(dict(enq2), a.zoom_cobrir, [0, 0, 960, 720])
        self.assertGreaterEqual(t["ty"] + t["ey"] * 360, 720 - 1e-6)

    def test_json_e_cena_da_analise(self):
        a = medir([vhs(s) for s in range(6)], 720, 480, Fraction(10, 11))
        b = aspecto.Aspecto.de_json(a.para_json())
        self.assertEqual(b.area, a.area)
        p = core.Projeto()
        fo = p.adicionar_fonte("vhs.mkv")
        fo.analise = {"cenas": [{"id": "c1", "aspecto": a.para_json()}]}
        s = core.Segmento(tipo="fonte", ini=1.0, fim=2.0, fonte=fo.id, cena="c1")
        self.assertEqual(aspecto.do_segmento(p, s).area, a.area)
        s.aspecto = dict(a.para_json(), area=[0, 0, 720, 480])
        self.assertEqual(aspecto.do_segmento(p, s).area, [0, 0, 720, 480])
        self.assertEqual(core.Segmento.de_json(s.para_json()).aspecto["area"], [0, 0, 720, 480])


def tem_x264():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


@unittest.skipUnless(tem_x264(), "precisa do FFmpeg com libx264")
class TestAspectoComABase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests import midia
        midia.gerar(PASTA)
        cls.tmp = tempfile.mkdtemp(prefix="efe_aspecto_")
        base = os.path.join(PASTA, "base.mkv")
        for nome, vf in (("esticada", "scale=640:270,setsar=1"),                       # 33% esticada na largura
                         ("panscan", "crop=480:360:80:0,scale=640:480,setsar=1"),     # 4:3 cortado dos lados
                         # uma fonte HD em que a imagem e 8,75% mais larga que a da base (como o remux do clipe do
                         # Gonzaguinha sobre o VHS dele) e corta um pouco dos lados que a base mostra
                         ("larga", "scale=1392:720,crop=1280:720:56:0,setsar=1")):
            subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", base, "-map", "0:v:0", "-map",
                            "0:a:0", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a",
                            "aac", "-ac", "2", "-b:a", "160k", os.path.join(cls.tmp, nome + ".mkv")], check=True)
        cls.ferr = core.achar_ferramentas()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def analisar(self, nome):
        import EternalFanEdit_sinc as sinc
        p = core.Projeto()
        f = core.sondar(os.path.join(PASTA, "base.mkv"), self.ferr)
        core.medir_video(self.ferr, f)
        p.definir_base(f.caminho, f)
        fo = p.adicionar_fonte(os.path.join(self.tmp, nome + ".mkv"))
        fo.analise = sinc.analisar(self.ferr, p, fo)
        return p, fo

    def test_fonte_esticada(self):
        p, fo = self.analisar("esticada")
        enq, asp = fo.analise["enquadramento"], aspecto.Aspecto.de_json(fo.analise["aspecto"])
        self.assertEqual(enq["metodo"], "quadros")
        self.assertAlmostEqual(enq["ex"] / enq["ey"], 0.75, delta=0.01)    # a largura volta 3/4
        self.assertIn("esticada", asp.diagnostico)
        self.assertEqual(asp.sar_corrigido, "3/4")
        self.assertTrue(asp.confirmado)

    def test_fonte_pan_and_scan(self):
        p, fo = self.analisar("panscan")
        enq, asp = fo.analise["enquadramento"], aspecto.Aspecto.de_json(fo.analise["aspecto"])
        self.assertEqual(enq["metodo"], "quadros")
        self.assertAlmostEqual(enq["ex"], 0.75, delta=0.01)                 # 640 px da fonte = 480 da base
        self.assertAlmostEqual(enq["ex"] / enq["ey"], 1.0, delta=0.01)      # sem distorcer
        self.assertAlmostEqual(enq["tx"], 80, delta=2)                      # o meio da base
        self.assertIn("recortada", asp.diagnostico)

    def test_fonte_larga_igualada_a_base(self):
        """
        1.3.1: a imagem da fonte entra IGUAL a da base (8% mais estreita que a dela), sem pulo nas emendas; a
        proporcao da propria fonte fica guardada para a opcao desligada; e num pedaco "por cima" a base aparece
        por baixo onde a fonte nao cobre (as faixas dos lados), em vez de barras pretas.
        """
        import EternalFanEdit_render as render
        p, fo = self.analisar("larga")
        enq, proprio = fo.analise["enquadramento"], fo.analise["enquadramento_proprio"]
        self.assertEqual(enq["metodo"], "quadros")
        self.assertAlmostEqual(enq["ex"] / enq["ey"], 1280 / 1392.0, delta=0.008)
        self.assertAlmostEqual(enq["ex"], 640 / 1392.0, delta=0.005)
        self.assertAlmostEqual(enq["tx"], 56 * 640 / 1392.0, delta=2.0)
        self.assertAlmostEqual(proprio["ex"] / proprio["ey"], 1.0, delta=0.01)    # sem igualar: pixels quadrados
        # por cima: um quadro do meio do pedaco no visor, com a base por baixo nas faixas dos lados
        p.refazer_sobreposicoes()
        seg = next(s for s in p.linha if s.tipo == "fonte")
        q0, n = next((q, n) for s, q, n in p.posicoes() if s is seg)
        q = q0 + n // 2
        cmd, (w, h) = render.comando_quadro_saida(self.ferr, p, q, largura=640)
        visor = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout,
                              np.uint8).reshape(h, w, 3).astype(np.float64).mean(axis=2)
        i_base = int(seg.substitui[0]) + (q - q0)
        t = float(p.tempo_base(i_base)) - 0.25 / float(p.fps())
        cru = subprocess.run(["ffmpeg", "-v", "error", "-seek_timestamp", "1", "-ss", "%.4f" % t, "-i",
                              p.filme.caminho, "-frames:v", "1", "-vf", "scale=%d:%d,format=gray" % (w, h), "-f",
                              "rawvideo", "-"], stdout=subprocess.PIPE, check=True).stdout
        base = np.frombuffer(cru, np.uint8).reshape(h, w).astype(np.float64)
        faixa = slice(2, 22)                                   # a faixa da esquerda (a fonte comeca em ~25,7)
        self.assertGreater(visor[:, faixa].mean(), 40)         # nao e barra preta
        a, b = visor[:, faixa].ravel(), base[:, faixa].ravel()
        a, b = a - a.mean(), b - b.mean()
        self.assertGreater(float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum())), 0.9)   # e a base


if __name__ == "__main__":
    unittest.main()
