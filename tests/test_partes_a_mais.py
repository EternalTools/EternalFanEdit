# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Partes a mais nas PONTAS da base (1.4): a fonte que continua depois do fim da base (o show com mais partes, de
qualidade pior) ou que comeca antes dela.

  * diferencas_pontas: com caracteristicas de som sinteticas (sem FFmpeg): extra no fim, extra no comeco, final
    diferente (a base tem outra coisa na ponta), e nada quando a fonte acaba junto com a base;
  * ponta a ponta (FFmpeg): base = os primeiros 40 s do filme de teste, fonte = o filme inteiro em outro formato.
    A analise acha a parte a mais do fim no quadro exato (o pedaco da fonte comeca no instante em que a base acaba),
    a linha do tempo mapeia o fim da base, e no arquivo final a base sai copiada sem perda (menos a ponte do ultimo
    GOP, conferida) e a parte a mais vem depois dela;
  * a base que comeca 12 s depois da fonte: a parte a mais do comeco entra antes do primeiro quadro.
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
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")
TX = int(sinc.TAXA)


def feat(n, semente):
    rng = np.random.default_rng(semente)
    x = rng.normal(0, 1, (sinc.N_BANDAS, n)).astype(np.float32)
    return x


def trecho(u0, u1, d):
    return {"u0": float(u0), "u1": float(u1), "d": float(d), "n": 10, "ncc": 0.9}


class TestPontasSinteticas(unittest.TestCase):
    def test_extra_no_fim(self):
        B = feat(60 * TX, 1)                    # fonte: 60 s
        A = B[:, :40 * TX]                       # base: os primeiros 40 s
        res = sinc.diferencas_pontas(A, B, [trecho(0, 39 * TX, 0)])
        self.assertEqual(len(res), 1)
        d = res[0]
        self.assertEqual((d["tipo"], d["ponta"]), ("extra", "fim"))
        self.assertEqual(d["u0"], 40 * TX)       # a fonte continua exatamente de onde a base acaba
        self.assertEqual(d["u1"], 60 * TX)
        self.assertEqual(d["b0"], 40 * TX)

    def test_extra_no_comeco(self):
        B = feat(60 * TX, 2)
        A = B[:, 12 * TX:]                       # a base comeca 12 s depois da fonte
        res = sinc.diferencas_pontas(A, B, [trecho(13 * TX, 60 * TX, -12 * TX)])
        self.assertEqual(len(res), 1)
        d = res[0]
        self.assertEqual((d["tipo"], d["ponta"]), ("extra", "inicio"))
        self.assertEqual((d["u0"], d["u1"], d["b0"]), (0.0, 12 * TX, 0))

    def test_final_diferente(self):
        B = feat(60 * TX, 3)
        A = np.concatenate([B[:, :40 * TX], feat(6 * TX, 4)], axis=1)   # a base tem outro final, de 6 s
        res = sinc.diferencas_pontas(A, B, [trecho(0, 38 * TX, 0)])
        self.assertEqual(len(res), 1)
        d = res[0]
        self.assertEqual((d["tipo"], d["ponta"]), ("diferente", "fim"))
        self.assertLess(abs(d["b0"] - 40 * TX), 0.3 * TX)
        self.assertEqual(d["b1"], 46 * TX)
        self.assertEqual(d["u1"], 60 * TX)

    def test_fonte_que_acaba_junto_nao_tem_ponta(self):
        B = feat(50 * TX, 5)
        self.assertEqual(sinc.diferencas_pontas(B, B, [trecho(0, 49 * TX, 0)]), [])
        # menos de 1 s a mais e arredondamento, nao parte a mais
        self.assertEqual(sinc.diferencas_pontas(B[:, :int(49.5 * TX)], B, [trecho(0, 48 * TX, 0)]), [])

    def test_fonte_fora_de_ordem_nao_tem_ponta(self):
        # o ultimo trecho da fonte cai no MEIO da base (a fonte tem as partes em outra ordem): nada nas pontas
        B = feat(60 * TX, 6)
        A = np.concatenate([B[:, 30 * TX:50 * TX], B[:, :30 * TX]], axis=1)
        trs = [trecho(0, 30 * TX, 20 * TX), trecho(30 * TX, 50 * TX, -30 * TX)]
        self.assertEqual([d for d in sinc.diferencas_pontas(A, B, trs) if d["ponta"] == "fim"], [])


def tem_ffmpeg():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


def md5_quadros(arq):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


def projeto_com(ferr, base, fonte):
    p = core.Projeto()
    f = core.sondar(base, ferr)
    core.medir_video(ferr, f)
    p.definir_base(f.caminho, f)
    fo = p.adicionar_fonte(fonte, por_cima=False)        # pior que a base: so completa o que falta
    fo.analise = sinc.analisar(ferr, p, fo)
    return p, fo


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg com libx264")
class TestPartesAMaisDeVerdade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        midia.gerar(PASTA)
        cls.tmp = tempfile.mkdtemp(prefix="efe_pontas_")
        j = lambda n: os.path.join(cls.tmp, n)
        orig = os.path.join(PASTA, "base.mkv")
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", "48", "-pix_fmt", "yuv420p"]
        # base de "qualidade melhor", mas so com os primeiros 40 s (o show que acaba antes)
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", orig, "-map", "0:v:0", "-map", "0:a:1",
                        "-t", "40"] + enc + ["-c:a", "aac", "-b:a", "192k", j("base_curta.mkv")], check=True)
        # base que comeca 12 s depois
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-ss", "12", "-i", orig, "-map", "0:v:0",
                        "-map", "0:a:1"] + enc + ["-c:a", "aac", "-b:a", "192k", j("base_tarde.mkv")], check=True)
        # a fonte: o filme inteiro, "ampliado" e mais comprimido (como o show com mais partes)
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", orig, "-map", "0:v:0", "-map", "0:a:1",
                        "-vf", "scale=960:540", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
                        "-c:a", "aac", "-b:a", "128k", j("fonte_inteira.mkv")], check=True)
        cls.ferr = core.achar_ferramentas()
        cls.base, cls.fonte = j("base_curta.mkv"), j("fonte_inteira.mkv")
        cls.p, cls.fo = projeto_com(cls.ferr, cls.base, cls.fonte)
        cls.cenas = [c for c in cls.fo.analise["cenas"] if c.get("ponta")]
        cls.saida = j("saida.mkv")
        for c in cls.cenas:
            if c["tipo"] == "extra":
                cls.p.inserir_cena(c["base_quadro"], cls.fo.id, c["fonte_ini"], c["fonte_fim"], nome="Parte a mais",
                                   cena=c["id"])
        cls.res = render.gerar(cls.ferr, cls.p, cls.saida, conferir=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_acha_a_parte_do_fim(self):
        self.assertEqual(len(self.cenas), 1, self.fo.analise["cenas"])
        c = self.cenas[0]
        self.assertEqual((c["tipo"], c["ponta"]), ("extra", "fim"))
        n = core.quadros_totais(self.p.filme)
        self.assertEqual(c["base_quadro"], n)
        fim_base = float(self.p.tempo_base(n))
        self.assertAlmostEqual(c["base_t"], fim_base, places=6)
        # o pedaco da fonte comeca no instante em que a base acaba (mesmo filme: atraso ~0), ate o fim da fonte
        self.assertLess(abs(c["fonte_ini"] - fim_base), 0.5 / 23.976)
        self.assertGreater(c["fonte_fim"], 55.5)
        self.assertIn("depois do fim", sinc.descrever_cena(c))

    def test_2_linha_do_tempo_mapeia_o_fim(self):
        p = core.Projeto()
        p.filme, p.base = self.p.filme, self.p.base
        n = core.quadros_totais(p.filme)
        p.linha = [core.Segmento(tipo="base", ini=0, fim=n)]
        t = core.mapear_tempo_base(p, self.cenas[0]["base_t"])
        self.assertIsNotNone(t)
        self.assertAlmostEqual(float(t) * float(p.fps()), n, places=3)

    def test_3_base_identica_e_parte_a_mais_depois(self):
        self.assertEqual([t for ok, t in self.res.conferencia if not ok], [])
        base, saida = md5_quadros(self.base), md5_quadros(self.saida)
        self.assertGreater(len(saida), len(base) + 15 * 24)       # ~16 s a mais
        # a base no comeco, copiada sem perda; so a ponte da emenda (os quadros do ultimo GOP da base, H.264
        # recodificado com perda minima e conferido) pode diferir
        dif = [i for i in range(len(base)) if base[i] != saida[i]]
        self.assertTrue(all(i >= len(base) - 48 for i in dif), dif[:5])
        self.assertLess(len(dif), 48)
        self.assertAlmostEqual(core.sondar(self.saida, self.ferr).duracao, 56.0, delta=0.6)

    def test_4_parte_a_mais_do_comeco(self):
        p, fo = projeto_com(self.ferr, os.path.join(self.tmp, "base_tarde.mkv"), self.fonte)
        cenas = [c for c in fo.analise["cenas"] if c.get("ponta")]
        self.assertEqual(len(cenas), 1, fo.analise["cenas"])
        c = cenas[0]
        self.assertEqual((c["tipo"], c["ponta"], c["base_quadro"]), ("extra", "inicio", 0))
        self.assertLess(abs(c["fonte_ini"]), 0.05)
        self.assertLess(abs(c["fonte_fim"] - (12.0 + c["base_t"])), 1.0 / 23.976)
        s = p.inserir_cena(0, fo.id, c["fonte_ini"], c["fonte_fim"], nome="Parte a mais", cena=c["id"])
        self.assertIs(p.linha[0], s)


if __name__ == "__main__":
    unittest.main()
