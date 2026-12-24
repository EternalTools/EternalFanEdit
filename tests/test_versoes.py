# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
1.4.1: versoes diferentes com a fonte "por cima" (sem FFmpeg).

O bug (show do Michael Jackson, 4 h): com a fonte por cima, marcar uma "Versao diferente" deixava o filme quase
1 min MAIS LONGO, e desmarcar aumentava mais 1 min, com trechos repetidos. Dois trechos da analise cobriam o mesmo
pedaco da base e o segundo trocava de novo o que o primeiro ja tinha trocado; e uma troca sem base nenhuma no
intervalo ia parar no fim do filme. Aqui:

  * por cima nunca muda a duracao, mesmo com trechos que se sobrepoem;
  * nenhum quadro da base e trocado duas vezes;
  * marcar uma versao muda a duracao so pela diferenca entre as duas versoes; desmarcar volta exatamente ao que era;
    marcar e desmarcar muitas vezes nao acumula nada;
  * trocar um intervalo que nao tem mais base nao poe nada no fim do filme;
  * comparar as versoes: as duas linhas do tempo (base e fonte) sem mexer no projeto, e (com FFmpeg) as duas
    previas curtas, cada uma com 2 s antes e depois, alinhadas pelo comeco da versao.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
from tests import midia  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")

FPS = Fraction(25)
N = 3000                                   # 120 s de base


def projeto():
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=FPS, largura=720, altura=480, sar=Fraction(1),
                   inicio=0.0, pix_fmt="yuv420p")
    p.filme = core.Filme(caminho="base.mkv", duracao=120.0, fluxos=[v], n_quadros=N)
    p.base = "base.mkv"
    p.linha = [core.Segmento(tipo="base", ini=0, fim=N)]
    fo = p.adicionar_fonte("fonte.mkv")
    # dois trechos que se sobrepoem na base (52 s -> 62 s) e uma versao diferente de 4 s em 70 s
    fo.analise = {
        "velocidade": 1.0, "av_desloc": 0.0, "fonte_duracao": 130.0,
        "trechos": [{"fonte_ini": 0.0, "fonte_fim": 62.0, "base_ini": 0.0, "desloc": 0.0, "ncc": 0.9},
                    {"fonte_ini": 50.0, "fonte_fim": 128.0, "base_ini": 52.0, "desloc": 2.0, "ncc": 0.9}],
        "cenas": [{"id": "c1", "tipo": "diferente", "fonte_ini": 68.0, "fonte_fim": 72.6, "base_t": 70.0,
                   "base_t_fim": 74.0, "d1_s": 2.0, "d2_s": 2.0, "base_quadro": 1750, "base_quadro_fim": 1850,
                   "duracao": 4.6}]}
    return p, fo


def quadros_da_base_trocados(p):
    vistos = []
    for s in p.linha:
        if s.tipo == "base":
            vistos.extend(range(int(s.ini), int(s.fim)))
        elif s.substitui:
            vistos.extend(range(int(s.substitui[0]), int(s.substitui[1])))
    return vistos


class TestVersoesComPorCima(unittest.TestCase):
    def test_por_cima_nao_muda_a_duracao(self):
        p, fo = projeto()
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        self.assertEqual(p.total_quadros(), N)
        base = quadros_da_base_trocados(p)
        self.assertEqual(sorted(base), list(range(N)))          # cada quadro da base uma vez so

    def test_marcar_e_desmarcar_a_versao(self):
        p, fo = projeto()
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        c = fo.analise["cenas"][0]
        s = p.aplicar_cena(fo.id, c, True, nome="Versão alternativa 1")
        self.assertIsNotNone(s)
        n_versao = p.quadros_segmento(s)
        self.assertEqual(p.total_quadros(), N - 100 + n_versao)  # so a diferenca entre as versoes
        self.assertEqual(sorted(quadros_da_base_trocados(p)), list(range(N)))
        for _ in range(5):
            p.aplicar_cena(fo.id, c, False)
            self.assertEqual(p.total_quadros(), N)
            p.aplicar_cena(fo.id, c, True)
            self.assertEqual(p.total_quadros(), N - 100 + n_versao)
        p.aplicar_cena(fo.id, c, False)
        self.assertEqual(p.total_quadros(), N)
        self.assertFalse(any(x.cena == "c1" for x in p.linha))

    def test_troca_sem_base_nao_vai_para_o_fim(self):
        p, fo = projeto()
        s1 = p.substituir_trecho(100, 200, fo.id, 4.0, 8.0)
        self.assertIsNotNone(s1)
        antes = [x.id for x in p.linha]
        self.assertIsNone(p.substituir_trecho(120, 180, fo.id, 4.8, 7.2))  # ja nao e base
        self.assertEqual([x.id for x in p.linha], antes)

    def test_conserta_projeto_da_1_4(self):
        # como a 1.4 deixava: um pedaco da base que voltou em dobro ao tirar a fonte por cima
        p, fo = projeto()
        p.linha = [core.Segmento(tipo="base", ini=0, fim=1500), core.Segmento(tipo="base", ini=1300, fim=N)]
        self.assertEqual(p.total_quadros(), N + 200)
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        self.assertEqual(p.total_quadros(), N)
        self.assertEqual(sorted(quadros_da_base_trocados(p)), list(range(N)))
        # cortes e cenas inseridas continuam no lugar
        p2, _ = projeto()
        p2.linha = [core.Segmento(tipo="base", ini=0, fim=1000), core.Segmento(tipo="fonte", ini=0, fim=4, fonte="x"),
                    core.Segmento(tipo="base", ini=1200, fim=N)]
        self.assertEqual(p2.sem_base_repetida(), 0)
        self.assertEqual([s.tipo for s in p2.linha], ["base", "fonte", "base"])

    def test_versoes_na_saida_nao_mexe_no_projeto(self):
        p, fo = projeto()
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        antes = p.foto()
        c = fo.analise["cenas"][0]
        (pa, qa), (pf, qf) = core.versoes_na_saida(p, fo.id, c)
        self.assertEqual(p.foto(), antes)
        self.assertEqual(qa, (1750, 1850))                        # sem cenas antes: o mesmo quadro na saida
        self.assertEqual(qf[0], 1750)
        self.assertEqual(qf[1] - qf[0], round(4.6 * 25))
        self.assertEqual(pa.total_quadros(), N)
        self.assertEqual(pf.total_quadros(), N - 100 + round(4.6 * 25))


def tem_x264():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


@unittest.skipUnless(tem_x264(), "precisa do FFmpeg com libx264")
class TestCompararDeVerdade(unittest.TestCase):
    def test_previas_das_duas_versoes(self):
        midia.gerar(PASTA)
        ferr = core.achar_ferramentas()
        p = core.Projeto()
        f = core.sondar(os.path.join(PASTA, "base.mkv"), ferr)
        core.medir_video(ferr, f)
        p.definir_base(f.caminho, f)
        fo = p.adicionar_fonte(os.path.join(PASTA, "base.mkv"), por_cima=False)
        fps = float(p.fps())
        q0, q1 = p.quadro_base(20.0), p.quadro_base(24.0)
        c = {"id": "c9", "tipo": "diferente", "fonte_ini": 30.0, "fonte_fim": 34.5, "base_t": 20.0,
             "base_t_fim": 24.0, "d1_s": 0.0, "d2_s": 0.0, "base_quadro": q0, "base_quadro_fim": q1,
             "duracao": 4.5}
        fo.analise = {"velocidade": 1.0, "av_desloc": 0.0, "fonte_duracao": f.duracao, "trechos": [], "cenas": [c]}
        tmp = tempfile.mkdtemp(prefix="efe_comparar_")
        try:
            d = render.preparar_comparacao(ferr, p, fo.id, c, tmp, largura=320)
            for lado, dur in (("base", (q1 - q0) / fps), ("fonte", 4.5)):
                x = d[lado]
                self.assertTrue(os.path.isfile(x["arquivo"]))
                self.assertAlmostEqual(x["duracao"], dur, delta=1.5 / fps)
                self.assertAlmostEqual(x["ini"], render.MARGEM_COMPARAR, delta=1.5 / fps)
                self.assertAlmostEqual(x["minutagem"], q0 / fps, delta=1.5 / fps)
                real = core.sondar(x["arquivo"], ferr, cache=False).duracao
                self.assertAlmostEqual(real, x["total"], delta=0.2)
            self.assertFalse(any(s.cena == "c9" for s in p.linha))       # o projeto nao mudou
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
