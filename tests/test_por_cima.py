# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Ponta a ponta da fonte "por cima" (precisa do FFmpeg com libx264):

  * a base de teste (360p) faz o papel do VHS; um "remux" 720p tirado do meio dela faz o papel da fonte melhor;
  * a analise acha o remux no lugar certo e, "por cima", ele cobre esse trecho sem mudar a duracao;
  * o video final no formato do remux sai em 720p, os quadros do remux saem IDENTICOS (copiados sem recodificar),
    o som do remux no lugar certo e a conferencia passa.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")
INICIO, DURACAO = 10.0, 35.0                    # o "remux" e o trecho 10 s -> 45 s da base


def tem_x264():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


def md5_quadros(arq):
    """MD5 de cada quadro decodificado, na ordem."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


@unittest.skipUnless(tem_x264(), "precisa do FFmpeg com libx264")
class TestPorCima(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        midia.gerar(PASTA)
        cls.tmp = tempfile.mkdtemp(prefix="efe_porcima_")
        cls.remux = os.path.join(cls.tmp, "remux.mkv")
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-ss", str(INICIO), "-t", str(DURACAO), "-i",
                        os.path.join(PASTA, "base.mkv"), "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=1280:720",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", "48", "-c:a", "aac", "-b:a",
                        "192k", cls.remux], check=True)
        cls.ferr = core.achar_ferramentas()
        p = core.Projeto()
        f = core.sondar(os.path.join(PASTA, "base.mkv"), cls.ferr)
        core.medir_video(cls.ferr, f)
        p.definir_base(f.caminho, f)
        cls.fo = p.adicionar_fonte(cls.remux)
        cls.fo.analise = sinc.analisar(cls.ferr, p, cls.fo)
        cls.p = p

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_por_cima(self):
        p, fo = self.p, self.fo
        self.assertAlmostEqual(fo.analise["velocidade"], 1.0, places=3)
        total = p.total_quadros()
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        meio = [s for s in p.linha if s.sobreposicao == fo.id]
        self.assertEqual(len(meio), 1)
        self.assertEqual(p.total_quadros(), total)
        # o remux cobre (quase) todo o trecho dele: as bordas vem das janelas de 8 s da analise
        a, b = meio[0].substitui
        self.assertLess(abs(float(p.tempo_base(a)) - INICIO), 2.1)
        self.assertLess(abs(float(p.tempo_base(b)) - (INICIO + DURACAO)), 2.1)
        # o pedaco comeca no remux exatamente no tempo da base (o "remux" comeca em 10 s da base)
        self.assertAlmostEqual(meio[0].ini, float(p.tempo_base(a)) - INICIO, delta=0.021)

    def test_2_formato_do_remux(self):
        p, fo = self.p, self.fo
        if not p.sobrepoe(fo.id):
            fo.sobrepor = True
            p.refazer_sobreposicoes()
        alvo = render.projeto_no_formato_da_fonte(self.ferr, p, fo.id)
        saida = os.path.join(self.tmp, "final.mkv")
        res = render.gerar(self.ferr, alvo, saida)              # a conferencia levanta erro se algo nao bater
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", saida], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "1280,720")
        md5_saida, md5_remux = md5_quadros(saida), md5_quadros(self.remux)
        self.assertEqual(len(md5_saida), p.total_quadros())
        # os quadros do remux sao copiados sem recodificar: identicos, na posicao certa (so as pontes das emendas,
        # entre o ultimo quadro-chave e o corte, sao recodificadas)
        copiados = 0
        for pt in res.plano.partes:
            if pt.tipo == "copia":
                self.assertEqual(md5_saida[pt.q0:pt.q0 + pt.n], md5_remux[pt.a:pt.b])
                copiados += pt.n
        n_remux = sum(alvo.quadros_segmento(s) for s in alvo.linha if s.tipo == "base")
        self.assertGreater(copiados, 0.9 * n_remux)

    def test_3_visor_com_o_detalhe_do_remux(self):
        """O visor (960 de largura) mostra o remux com o detalhe dele, nao espremido nos 360 pontos da base."""
        import numpy as np
        import EternalFanEdit_imagem as imagem
        p, fo = self.p, self.fo
        if not p.sobrepoe(fo.id):
            fo.sobrepor = True
            p.refazer_sobreposicoes()
        seg = [s for s in p.linha if s.sobreposicao == fo.id][0]
        q = next(q0 for x, q0, n in p.posicoes() if x is seg) + 200

        def quadro():
            cmd, (w, h) = render.comando_quadro_saida(self.ferr, p, q, 960)
            r = subprocess.run(cmd, capture_output=True)
            self.assertGreaterEqual(len(r.stdout), w * h * 3)
            g = np.frombuffer(r.stdout[:w * h * 3], np.uint8).reshape(h, w, 3).astype(np.float64).mean(axis=2)
            return g, float(np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean())

        novo, nitido_novo = quadro()
        original = imagem.tela_ampliada
        imagem.tela_ampliada = lambda t, b, ba, k: (t, b, ba)       # como era: montado na tela da base
        try:
            velho, nitido_velho = quadro()
        finally:
            imagem.tela_ampliada = original
        self.assertGreater(nitido_novo, 1.3 * nitido_velho)
        # o mesmo enquadramento: borradas, as duas imagens coincidem
        k = 16
        h, w = (novo.shape[0] // k) * k, (novo.shape[1] // k) * k
        media = lambda g: g[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3))  # noqa: E731
        self.assertLess(np.abs(media(novo) - media(velho)).mean(), 3.0)


if __name__ == "__main__":
    unittest.main()
