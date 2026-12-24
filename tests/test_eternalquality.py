# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Integracao com o EternalQuality (1.4): qual copia tem a melhor imagem decide o papel da fonte.

  * achar a pasta do EternalQuality (EternalQuality-<versao> perto do programa, a mais nova; a das Opcoes);
  * o trecho comum (o maior pedaco casado, sem as pontas, ate 3 min, no tempo da imagem da fonte);
  * veredito: melhor (por cima) / pior ou empate (so completa a base); prioridade das fontes; formato do video final;
  * relatorio pronto do EternalQuality: .eternalquality.json e o .html com o JSON dentro;
  * se o EternalQuality estiver instalado ao lado (ou em ETERNALQUALITY): comparacao de verdade, uma copia "VHS"
    ampliada para 1280x720 perde para a base de 640x360 (mais pixels, menos imagem).
"""
import json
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
import EternalFanEdit_qualidade as qual  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")


def projeto_falso(caminho_base="C:/Shows/base.mp4"):
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=Fraction(30000, 1001), largura=640, altura=480,
                   sar=Fraction(1), inicio=0.0, pix_fmt="yuv420p")
    p.filme = core.Filme(caminho=caminho_base, duracao=600.0, fluxos=[v], n_quadros=17982)
    p.base = caminho_base
    p.linha = [core.Segmento(tipo="base", ini=0, fim=17982)]
    return p


class TestAchar(unittest.TestCase):
    def test_pasta_mais_nova_e_subpasta(self):
        tmp = tempfile.mkdtemp(prefix="efe_eq_")
        try:
            for nome, sub in (("EternalQuality-1.0", ""), ("EternalQuality-1.2", "EternalQuality"),
                              ("EternalQuality-0.9", "")):
                d = os.path.join(tmp, nome, sub)
                os.makedirs(d)
                open(os.path.join(d, qual.ARQUIVO_MOTOR), "w").close()
            self.assertEqual(qual.motor_em(os.path.join(tmp, "EternalQuality-1.2")),
                             os.path.join(tmp, "EternalQuality-1.2", "EternalQuality"))
            self.assertIsNone(qual.motor_em(tmp))
            # a escolhida nas opcoes vem antes de tudo
            self.assertEqual(qual.achar(os.path.join(tmp, "EternalQuality-0.9")),
                             os.path.join(tmp, "EternalQuality-0.9"))
            ordem = [os.path.basename(c) for c in qual.candidatos() if os.path.dirname(c) == tmp]
            self.assertEqual(ordem, [])        # o tmp nao fica acima do programa
            self.assertEqual(sorted(["EternalQuality-1.0", "EternalQuality-1.2", "EternalQuality-0.9"],
                                    key=qual._versao_da_pasta, reverse=True)[0], "EternalQuality-1.2")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestTrechoEVeredito(unittest.TestCase):
    def test_trecho_comum_maior_pedaco_centrado(self):
        an = {"velocidade": 1.0, "av_desloc": 0.0, "fonte_duracao": 875.8,
              "trechos": [{"fonte_ini": 0.0, "fonte_fim": 20.0, "base_ini": 5.0, "desloc": 5.0, "ncc": 0.9},
                          {"fonte_ini": 30.0, "fonte_fim": 658.0, "base_ini": 20.0, "desloc": -10.0, "ncc": 0.9}],
              "cenas": []}
        (b0, b1), (f0, f1) = qual.trecho_comum(an)
        self.assertAlmostEqual(b1 - b0, qual.TRECHO_MAX_S, places=2)
        self.assertAlmostEqual((b0 + b1) / 2, (21.0 + 647.0) / 2, places=2)    # o meio do trecho grande
        self.assertAlmostEqual(f0, b0 + 10.0, places=2)
        an["av_desloc"] = 0.04                     # a imagem da fonte entra pela imagem, como a "por cima"
        (_, _), (g0, _) = qual.trecho_comum(an)
        self.assertAlmostEqual(g0, f0 - 0.04, places=3)
        self.assertIsNone(qual.trecho_comum({"trechos": [{"fonte_ini": 0, "fonte_fim": 5, "base_ini": 0,
                                                           "desloc": 0}]}))

    def test_veredito(self):
        self.assertEqual(qual.veredito({"nota_fonte": 92.1, "nota_base": 97.3}), "pior")
        self.assertEqual(qual.veredito({"nota_fonte": 97.9, "nota_base": 97.3}), "empate")
        self.assertEqual(qual.veredito({"nota_fonte": 99.0, "nota_base": 80.0}), "melhor")
        self.assertIsNone(qual.veredito(None))
        self.assertIn("PIOR", qual.resumo({"nota_fonte": 92.1, "nota_base": 97.3, "origem": "x"}, "F"))
        self.assertIn("só completa", qual.papel({"nota_fonte": 92.1, "nota_base": 97.3}))

    def test_prioridade_e_formato(self):
        p = projeto_falso()
        a = p.adicionar_fonte("a.mkv")
        b = p.adicionar_fonte("b.mkv")
        c = p.adicionar_fonte("c.mkv")
        self.assertIsNone(qual.formato_padrao(p))           # nada medido: vale o criterio antigo
        a.qualidade = {"nota_fonte": 80, "nota_base": 90}
        b.qualidade = {"nota_fonte": 95, "nota_base": 90}
        c.qualidade = {"nota_fonte": 99, "nota_base": 90}
        self.assertTrue(qual.prioridade(p))
        self.assertEqual([f.caminho for f in p.fontes], ["c.mkv", "b.mkv", "a.mkv"])
        self.assertFalse(qual.prioridade(p))
        self.assertEqual(qual.formato_padrao(p), "base")    # nenhuma esta por cima de verdade na linha
        p.sobrepoe = lambda fid: fid in (b.id, c.id)
        self.assertEqual(qual.formato_padrao(p), c.id)


class TestRelatorio(unittest.TestCase):
    DADOS = {"programa": "EternalQuality 1.0", "quando": "2026-12-11 10:00", "referencia": "A",
             "ranking": ["A", "B"], "por_que_venceu": ["Mais detalhe (+6 pontos)"], "onde_perde": [],
             "avisos": [], "fontes": [
                 {"caminho": "D:\\\\Shows\\\\base.mp4", "letra": "A", "nota": 97.3, "trecho": [200, 380],
                  "criterios": {"resolucao": 100}},
                 {"caminho": "D:\\\\Shows\\\\fonte.mkv", "letra": "B", "nota": 92.1, "trecho": [200, 380],
                  "criterios": {"resolucao": 82}}]}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="efe_rel_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_json_e_html(self):
        p = projeto_falso(os.path.join(self.tmp, "base.mp4"))
        fo = p.adicionar_fonte(os.path.join(self.tmp, "fonte.mkv"))
        js = os.path.join(self.tmp, "show.eternalquality.json")
        with open(js, "w", encoding="utf-8") as f:
            json.dump(self.DADOS, f)
        q = qual.de_relatorio(qual.ler_relatorio(js), p, fo, js)     # outra letra de disco: vale o nome
        self.assertEqual((q["nota_base"], q["nota_fonte"], q["veredito"]), (97.3, 92.1, "pior"))
        self.assertEqual(qual.legenda(q), "(A = base, B = fonte)")
        html = os.path.join(self.tmp, "show - EternalQuality.html")
        with open(html, "w", encoding="utf-8") as f:
            f.write('<html><body><script type="application/json" id="dados-eternalquality">%s</script></body>'
                    '</html>' % json.dumps(self.DADOS).replace("</", "<\\/"))
        self.assertEqual(qual.de_relatorio(qual.ler_relatorio(html), p, fo)["veredito"], "pior")
        # achado sozinho ao lado dos arquivos
        self.assertEqual(qual.de_relatorio_perto(p, fo)["nota_fonte"], 92.1)

    def test_relatorio_de_outras_copias(self):
        p = projeto_falso(os.path.join(self.tmp, "outra_base.mp4"))
        fo = p.adicionar_fonte(os.path.join(self.tmp, "fonte.mkv"))
        js = os.path.join(self.tmp, "x.eternalquality.json")
        with open(js, "w", encoding="utf-8") as f:
            json.dump(self.DADOS, f)
        with self.assertRaises(core.ErroFanEdit):
            qual.de_relatorio(qual.ler_relatorio(js), p, fo)
        self.assertIsNone(qual.de_relatorio_perto(p, fo))
        ruim = os.path.join(self.tmp, "ruim.json")
        with open(ruim, "w") as f:
            f.write('{"programa": "outro"}')
        with self.assertRaises(core.ErroFanEdit):
            qual.ler_relatorio(ruim)

    def test_fonte_guarda_a_qualidade_no_projeto(self):
        fo = core.Fonte(id="f1", caminho="x.mkv", qualidade={"nota_base": 1, "nota_fonte": 2, "aplicado": True})
        self.assertEqual(core.Fonte.de_json(json.loads(json.dumps(fo.para_json()))).qualidade["aplicado"], True)
        self.assertIsNone(core.Fonte.de_json({"id": "f", "caminho": "y"}).qualidade)


def tem_eternalquality():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        return False
    return qual.achar() is not None


@unittest.skipUnless(tem_eternalquality(), "precisa do EternalQuality ao lado (ou em ETERNALQUALITY) e do Pillow")
class TestComparacaoDeVerdade(unittest.TestCase):
    def test_ampliada_perde_para_a_base(self):
        midia.gerar(PASTA)
        tmp = tempfile.mkdtemp(prefix="efe_eqreal_")
        try:
            orig = os.path.join(PASTA, "base.mkv")
            fonte = os.path.join(tmp, "vhs_ampliado.mkv")
            # a "fita": reduzida a 240 linhas, borrada, e ampliada de volta para 1280x720 (mais pixels, menos imagem)
            subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", orig, "-map", "0:v:0", "-map",
                            "0:a:1", "-vf", "scale=320:180,gblur=sigma=0.8,scale=1280:720:flags=bicubic",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", fonte],
                           check=True)
            ferr = core.achar_ferramentas()
            p = core.Projeto()
            f = core.sondar(orig, ferr)
            core.medir_video(ferr, f)
            p.definir_base(f.caminho, f)
            fo = p.adicionar_fonte(fonte)
            fo.analise = sinc.analisar(ferr, p, fo)
            q = qual.comparar(ferr, p, fo)
            self.assertEqual(q["veredito"], "pior", q)
            self.assertGreater(q["nota_base"], q["nota_fonte"])
            self.assertTrue(q["origem"].startswith("EternalQuality"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
