# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Moldura do video final (1.3.3): tirar as bordas pretas e encher 4:3 "so se nao prejudicar a imagem".

  * as contas das escolhas (4:3 cortando a sobra, 4:3 ajustando a proporcao ate 3%, so sem as bordas) e quando cada
    uma e recusada (esticaria artificialmente / cortaria demais);
  * a medida da imagem em quadros sinteticos: bordas certas mesmo com cenas escuras nas beiradas; um trecho com a
    imagem mais para dentro (faixa preta pura, como num remux de varias fontes) puxa o corte; uma cena escura qualquer
    nao puxa;
  * ponta a ponta (FFmpeg com libaom-av1 e libx264): uma base AV1 com bordas pretas sai em 4:3 cortando a sobra, sem
    perda (cada pixel que fica identico), com a capa; e uma base H.264 sai em 4:3 ajustando a proporcao (o pixel muda
    de formato, a tela mostra 4:3), no H.264 sem perda de verdade.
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
import EternalFanEdit_render as render  # noqa: E402


def medida(W, H, area, sar="1", incerto=False):
    x, y, w, h = area
    return {"largura": W, "altura": H, "sar": sar, "area": list(area), "incerto": incerto, "motivo": "",
            "bordas": {"esq": x, "dir": W - x - w, "topo": y, "pe": H - y - h}, "puxada": {}, "quadros": 50}


class TestEscolhas(unittest.TestCase):
    def test_clipe_da_alice(self):
        # 658x480 com a imagem 598x436 (1,37:1): as duas formas de 4:3 cabem nos limites
        ops = aspecto.opcoes_moldura(medida(658, 480, [32, 22, 598, 436]))
        self.assertTrue(ops["bordas"]["pode"])
        c = ops["cortar"]
        self.assertTrue(c["pode"])
        x, y, w, h = c["area"]
        self.assertEqual((y, h), (22, 436))
        self.assertAlmostEqual(w / h, 4 / 3, delta=0.005)
        self.assertEqual((x % 2, w % 2), (0, 0))
        self.assertLessEqual(abs((x - 32) - (32 + 598 - x - w)), 2)        # centralizado
        a = ops["ajustar"]
        self.assertTrue(a["pode"])
        self.assertAlmostEqual(a["distorcao"], (4 / 3) / (598 / 436) - 1, places=4)
        self.assertAlmostEqual(float(598 * Fraction(a["sar"]) / 436), 4 / 3, places=3)
        self.assertEqual(aspecto.moldura_recomendada(ops), "cortar")

    def test_esticaria_demais(self):
        # imagem 1,45:1: ajustar = 8% mais estreita (recusado); cortar = 8% (cabe)
        ops = aspecto.opcoes_moldura(medida(720, 480, [10, 0, 696, 480]))
        self.assertFalse(ops["ajustar"]["pode"])
        self.assertIn("esticada artificialmente", ops["ajustar"]["texto"])
        self.assertTrue(ops["cortar"]["pode"])

    def test_letterbox_16x9_nao_vira_4x3(self):
        ops = aspecto.opcoes_moldura(medida(640, 480, [0, 60, 640, 360]))
        self.assertFalse(ops["cortar"]["pode"])
        self.assertFalse(ops["ajustar"]["pode"])
        self.assertTrue(ops["bordas"]["pode"])
        self.assertEqual(aspecto.moldura_recomendada(ops), "bordas")

    def test_mais_alta_que_4x3_corta_em_cima_e_embaixo(self):
        ops = aspecto.opcoes_moldura(medida(640, 480, [40, 0, 560, 440]))   # 1,27:1
        x, y, w, h = ops["cortar"]["area"]
        self.assertEqual((x, w), (40, 560))
        self.assertAlmostEqual(w / h, 4 / 3, delta=0.005)
        self.assertIn("de cima e de baixo", ops["cortar"]["texto"])

    def test_sem_bordas_e_incerto(self):
        ops = aspecto.opcoes_moldura(medida(640, 480, [0, 0, 640, 480]))
        self.assertFalse(any(ops[k]["pode"] for k in ("bordas", "cortar", "ajustar")))    # nada a mudar
        self.assertIsNone(aspecto.moldura_recomendada(ops))
        ops = aspecto.opcoes_moldura(medida(658, 480, [32, 22, 598, 436], incerto=True))
        self.assertFalse(any(ops[k]["pode"] for k in ("bordas", "cortar", "ajustar")))

    def test_pixel_nao_quadrado(self):
        # DVD 720x480 com pixel 10:11: a imagem 704x480 ja e 4:3 na tela
        ops = aspecto.opcoes_moldura(medida(720, 480, [8, 0, 704, 480], sar="10/11"))
        self.assertLess(ops["cortar"]["perda"], 0.003)
        self.assertLess(abs(ops["ajustar"]["distorcao"]), 0.003)

    def test_argumentos_so_no_video_principal(self):
        args = render._so_no_video_principal(["-c:v", "libaom-av1", "-usage", "realtime", "-profile:v", "main",
                                              "-pix_fmt", "yuv420p"])
        self.assertEqual(args, ["-c:v:0", "libaom-av1", "-usage:v:0", "realtime", "-profile:v:0", "main",
                                "-pix_fmt:v:0", "yuv420p"])
        self.assertEqual(render.filtro_moldura({"area": [40, 22, 580, 436], "sar": "87/88"}),
                         "crop=580:436:40:22,setsar=87/88")


def quadro(rng, W, H, area, brilho=120.0, escura_esq=0):
    """Um quadro cinza com a imagem (textura) dentro de `area` e preto puro (0) fora."""
    q = np.zeros((H, W), np.float32)
    x, y, w, h = area
    q[y:y + h, x:x + w] = np.clip(rng.normal(brilho, 30, (h, w)), 1, 255)
    if escura_esq:
        q[y:y + h, x:x + escura_esq] = np.clip(rng.normal(4, 2, (h, escura_esq)), 1, 12)   # escuro, mas nao preto puro
    return q


class FilmeFalso:
    def __init__(self, W, H):
        self.caminho, self.tamanho, self.mtime, self.duracao = "falso.mkv", 0, 0, 100.0
        self.video = core.Fluxo(idx=0, tipo="video", largura=W, altura=H, sar=Fraction(1))


class TestMedida(unittest.TestCase):
    def test_bordas_com_cenas_escuras_nas_beiradas(self):
        rng = np.random.default_rng(1)
        area = [32, 22, 598, 436]
        qs = []
        for i in range(40):
            # metade dos quadros com a beirada esquerda escura (fundo de palco): a borda vem dos claros
            qs.append((quadro(rng, 658, 480, area, escura_esq=30 if i % 2 else 0), None))
        m = aspecto.medir_moldura(None, FilmeFalso(658, 480), amostras=qs)
        self.assertFalse(m["incerto"])
        self.assertEqual(m["puxada"], {})
        x, y, w, h = m["area"]
        self.assertTrue(32 <= x <= 34 and 22 <= y <= 24, m["area"])
        self.assertTrue(626 <= x + w <= 630 and 456 <= y + h <= 458, m["area"])

    def test_trecho_com_a_imagem_mais_para_dentro_puxa_o_corte(self):
        rng = np.random.default_rng(2)
        qs = [(quadro(rng, 658, 480, [32, 22, 598, 436]), None) for _ in range(24)]
        # um trecho (como num remux de varias fontes) com a imagem 8 px mais para dentro na esquerda: faixa preta pura
        qs += [(quadro(rng, 658, 480, [40, 22, 590, 436]), None) for _ in range(8)]
        m = aspecto.medir_moldura(None, FilmeFalso(658, 480), amostras=qs)
        self.assertIn("esq", m["puxada"])
        self.assertGreaterEqual(m["area"][0], 40)
        self.assertLessEqual(m["area"][0], 42)
        self.assertIn("mais para dentro", aspecto.descrever_moldura(m))

    def test_imagem_no_quadro_todo(self):
        rng = np.random.default_rng(3)
        qs = [(quadro(rng, 640, 480, [0, 0, 640, 480], escura_esq=25 if i % 3 == 0 else 0), None) for i in range(30)]
        m = aspecto.medir_moldura(None, FilmeFalso(640, 480), amostras=qs)
        self.assertEqual(m["area"], [0, 0, 640, 480])
        self.assertEqual(m["puxada"], {})
        self.assertIn("Sem bordas pretas", aspecto.descrever_moldura(m))


def da_para():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = core.achar_ferramentas()
    return core.tem_codificador(f, "libaom-av1") and core.decodifica_av1(f) and core.tem_codificador(f, "libx264")


def ffmpeg(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y"] + list(a), check=True)


def sondar_video(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,sample_aspect_ratio,display_aspect_ratio", "-of",
                        "default=nw=1", arq], capture_output=True, text=True).stdout
    return dict(l.split("=", 1) for l in r.split() if "=" in l)


def md5s(arq, vf=None):
    cmd = ["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0"] + (["-vf", vf] if vf else []) + ["-f", "framemd5",
                                                                                                  "-"]
    r = subprocess.run(cmd, capture_output=True, text=True).stdout
    return [l.split(",")[-1].strip() for l in r.splitlines() if l and not l.startswith("#")]


@unittest.skipUnless(da_para(), "precisa do FFmpeg com libaom-av1, um decodificador AV1 e libx264")
class TestMolduraPontaAPonta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_moldura_")
        j = lambda n: os.path.join(cls.tmp, n)
        cls.ferr = core.achar_ferramentas()
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:d=0.04", "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2",
               j("capa.jpg"))
        # imagem 600x440 (1,36:1, como uma captura de TV) dentro de um quadro 658x480 com bordas pretas desiguais
        imagem = "testsrc2=s=600x440:r=30000/1001:d=6,pad=658:480:32:20:black"
        som = "sine=f=440:d=6:r=48000"
        ffmpeg("-f", "lavfi", "-i", imagem, "-f", "lavfi", "-i", som, "-c:v", "libaom-av1", "-usage", "realtime",
               "-cpu-used", "8", "-crf", "30", "-b:v", "0", "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "libopus",
               "-attach", j("capa.jpg"), "-metadata:s:t:0", "mimetype=image/jpeg", "-metadata:s:t:0",
               "filename=cover.jpg", j("clipe_av1.mkv"))
        ffmpeg("-f", "lavfi", "-i", imagem, "-f", "lavfi", "-i", som, "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "18", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", j("clipe_h264.mkv"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def gerar(self, base, saida, moldura):
        p = core.Projeto()
        f = core.sondar(base, self.ferr)
        core.medir_video(self.ferr, f)
        p.definir_base(f.caminho, f)
        p.opcoes["moldura"] = moldura
        return render.gerar(self.ferr, p, saida, conferir=True)

    def test_av1_4x3_cortando_sem_perda_e_com_a_capa(self):
        base, saida = os.path.join(self.tmp, "clipe_av1.mkv"), os.path.join(self.tmp, "av1_43.mkv")
        res = self.gerar(base, saida, "cortar")
        self.assertEqual([t for ok, t in res.conferencia if not ok], [])
        self.assertTrue(res.moldura["feito"])
        self.assertEqual(res.moldura["modo"], "cortar")
        x, y, w, h = res.moldura["escolha"]["area"]
        v = sondar_video(saida)
        self.assertEqual((int(v["width"]), int(v["height"])), (w, h))
        self.assertAlmostEqual(w / h, 4 / 3, delta=0.006)
        self.assertTrue(20 <= y <= 22 and 438 <= h <= 440, (x, y, w, h))
        # sem perda: cada quadro e o da base cortado
        self.assertEqual(md5s(saida), md5s(base, "crop=%d:%d:%d:%d" % (w, h, x, y)))
        self.assertTrue(any("Moldura" in t and "idênticos" in t for ok, t in res.conferencia))
        f = core.sondar(saida, self.ferr)
        self.assertEqual([c.nome_anexo for c in f.fluxos if c.capa()], ["cover.jpg"])
        self.assertEqual(len(f.audios), 1)

    def test_h264_4x3_ajustando(self):
        base, saida = os.path.join(self.tmp, "clipe_h264.mkv"), os.path.join(self.tmp, "h264_43.mkv")
        res = self.gerar(base, saida, "ajustar")
        self.assertEqual([t for ok, t in res.conferencia if not ok], [])
        self.assertEqual(res.moldura["modo"], "ajustar")
        x, y, w, h = res.moldura["escolha"]["area"]
        v = sondar_video(saida)
        self.assertEqual((int(v["width"]), int(v["height"])), (w, h))
        sar = Fraction(v["sample_aspect_ratio"].replace(":", "/"))
        self.assertAlmostEqual(float(w * sar / h), 4 / 3, places=2)          # a tela mostra 4:3
        self.assertEqual(md5s(saida), md5s(base, "crop=%d:%d:%d:%d" % (w, h, x, y)))


if __name__ == "__main__":
    unittest.main()
