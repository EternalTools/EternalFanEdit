# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Sincronia PELA IMAGEM (1.6: o mesmo videoclipe com outra musica; ex.: o clipe do Telepath em 1080p com o som errado
e a "referencia" vaporwave com a musica certa, editada de outro jeito).

  * a fonte: 6 cenas diferentes (18 s, 640x360, 29,97 quadros/s, nitida) com um som qualquer;
  * a base: uma EDICAO dela, como a referencia: 30 quadros/s, 1280x720, borrada, com OUTRO som; um trecho que nao
    existe na fonte, uma tela preta, cenas fora de ordem, uma cena acelerada 25% e uma repetida.

Confere: a analise pelo som percebe que o som e outro e passa sozinha para a imagem; os trechos achados sao os da
edicao (no quadro certo, a cena acelerada com a velocidade dela); o que a fonte nao tem fica com a base; no video
final (no formato da base e no da fonte) a imagem e a da fonte onde ela casa e o SOM e o da base, inteiro e no
lugar.
"""
import copy
import math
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
import EternalFanEdit_core as core  # noqa: E402
import EternalFanEdit_render as render  # noqa: E402
import EternalFanEdit_sinc as sinc  # noqa: E402
import EternalFanEdit_visual as visual  # noqa: E402
from tests import midia  # noqa: E402

SR = 48000
FPS_F = 30000 / 1001.0
# 1.8: sementes fixas (life, cellauto e gradients sorteavam a imagem a cada execucao: a analise mudava um pouco
# de uma vez para outra)
CENAS = ["mandelbrot=size=640x360:rate=30000/1001:start_scale=2:end_scale=0.05",
         "life=size=640x360:rate=30000/1001:mold=10:ratio=0.3:seed=7:death_color=#802010:life_color=#20c040",
         "cellauto=size=640x360:rate=30000/1001:rule=110:seed=7",
         "gradients=size=640x360:rate=30000/1001:speed=0.03:n=5:seed=7",
         "testsrc2=size=640x360:rate=30000/1001",
         "cellauto=size=640x360:rate=30000/1001:rule=30:scroll=0:seed=7,hue=h=120"]
DUR_CENA = 3.0
# a edicao (a base): (tipo, fonte_ini, fonte_fim, velocidade da imagem). "fora" = imagem que a fonte nao tem;
# "contrario" = o pedaco da fonte de tras para frente (1.7); "reenq" = ampliado 1,06x e deslocado 3% (1.7)
EDICAO = [("fora", 0, 1.0, 1), ("fonte", 1.0, 4.0, 1), ("preto", 0, 0.5, 1), ("contrario", 6.5, 8.0, 1),
          ("fonte", 9.0, 11.0, 1.25), ("fonte", 12.0, 14.5, 1), ("fonte", 1.5, 3.0, 1), ("reenq", 4.0, 5.5, 1),
          ("fonte", 15.0, 17.5, 1)]
REENQ = (1.06, 0.03, 0.0)
# 1.7 (armadilha 22): a fonte comeca em 0,1 s (como os MKV do YouTube, que comecam em 0,067 s). No formato da fonte,
# ela vira a base do projeto novo, e as pontes da base eram escolhidas pelo -ss, que com -copyts soma esse comeco
COMECO_FONTE = 0.1


def verdade(tipos=("fonte", "contrario", "reenq")):
    """
    [(base_ini, base_fim, tempo da fonte em base_ini, velocidade com sinal, tipo)] dos pedacos da fonte na base
    (segundos); e a duracao da base.
    """
    res, t = [], 0.0
    for tipo, a, b, v in EDICAO:
        d = (b - a) / v
        if tipo in tipos:
            # (de tras para frente, o primeiro quadro e o ultimo ANTES de b: o trim deixa b de fora)
            f0 = (math.ceil(b * FPS_F - 1e-6) - 1) / FPS_F if tipo == "contrario" else a
            res.append((t, t + d, f0, -v if tipo == "contrario" else v, tipo))
        t += d
    return res, t


def tem_ffmpeg():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


def quadros_cinza(arq, w=160, h=90):
    # passthrough: sem isso, um arquivo que comeca depois do zero ganha quadros repetidos no comeco (armadilha 12)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-vf", "scale=%d:%d,format=gray" % (w, h),
                        "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w).astype(np.float32)


def som(arq, sr=8000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:a:0", "-ac", "1", "-ar", str(sr), "-f", "f32le",
                        "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.float32)


def md5s(arq):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


def sonda(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,width,height,r_frame_rate", "-of", "default=nw=1", arq],
                       capture_output=True, text=True)
    return dict(l.split("=", 1) for l in r.stdout.split() if "=" in l)


def duracao(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arq],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


class TestTrechosDoCaminho(unittest.TestCase):
    def test_cena_acelerada_vira_trecho_com_velocidade(self):
        fps = 30.0
        ta = np.arange(300) / fps
        tb = np.arange(600) / fps
        js = np.full(300, -1, np.int64)
        js[0:100] = 50 + np.arange(100)                       # mesma velocidade
        js[150:250] = 300 + np.round(np.arange(100) * 1.25)   # acelerada 25%
        tr = visual.trechos_do_caminho(js, ta, tb, lambda i, j: np.ones(len(i)), fps)
        self.assertEqual(len(tr), 2)
        self.assertNotIn("r", tr[0])
        self.assertAlmostEqual(tr[0]["fonte_ini"], 50 / fps, places=4)
        self.assertAlmostEqual(tr[0]["desloc"], -50 / fps, places=4)
        self.assertAlmostEqual(tr[1]["r"], 0.8, delta=0.01)
        self.assertAlmostEqual(tr[1]["base_ini"], 150 / fps, places=4)

    def test_quadros_repetidos_nao_quebram_o_trecho(self):
        fps = 30.0
        ta = np.arange(200) / fps
        tb = np.arange(400) / fps
        # a fonte tem quadros repetidos (filmagem a 15 q/s): o caminho escorrega 1 quadro para os lados
        js = 100 + np.arange(200) + np.where(np.arange(200) % 2 == 1, -1, 0)
        tr = visual.trechos_do_caminho(js.astype(np.int64), ta, tb, lambda i, j: np.ones(len(i)), fps)
        self.assertEqual(len(tr), 1)
        self.assertNotIn("r", tr[0])

    def test_trechos_na_base_com_velocidade_propria(self):
        trs = [{"fonte_ini": 9.0, "fonte_fim": 11.0, "base_ini": 4.5, "desloc": 4.5 - 0.8 * 9.0, "r": 0.8}]
        (b0, b1, d, r), = core.trechos_na_base(trs, [], 1.0, 18.0, com_velocidade=True)
        self.assertAlmostEqual(b1 - b0, 1.6, places=6)
        self.assertAlmostEqual(r, 0.8)
        self.assertEqual(len(core.trechos_na_base(trs, [], 1.0, 18.0)[0]), 3)


class TestCoresDosQuadrosCrus(unittest.TestCase):
    """1.6.1 (armadilha 21): os quadros crus entram no codificador marcados com as cores da base."""

    def test_marcar_cores(self):
        v = core.Fluxo(idx=0, tipo="video", cor_matriz="bt709", cor_primarias="bt709", cor_transferencia="bt709",
                       cor_faixa="tv")
        self.assertEqual(render.marcar_cores(v),
                         "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
        v2 = core.Fluxo(idx=0, tipo="video", cor_matriz="bt2020nc", cor_primarias="bt2020",
                        cor_transferencia="smpte2084", cor_faixa="tv")
        self.assertIn("color_trc=smpte2084", render.marcar_cores(v2))
        self.assertEqual(render.marcar_cores(core.Fluxo(idx=0, tipo="video")), "")
        v3 = core.Fluxo(idx=0, tipo="video", cor_matriz="unknown", cor_faixa="tv")
        self.assertEqual(render.marcar_cores(v3), "setparams=range=tv")

    @unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg com libx264")
    def test_setparams_nao_mexe_nos_pixels(self):
        tmp = tempfile.mkdtemp(prefix="efe_cores_")
        try:
            e, o = os.path.join(tmp, "e.yuv"), os.path.join(tmp, "o.mkv")
            midia.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x240:r=30", "-frames:v", "5", "-pix_fmt", "yuv420p",
                         "-f", "rawvideo", e)
            v = core.Fluxo(idx=0, tipo="video", cor_matriz="bt709", cor_primarias="bt709",
                           cor_transferencia="bt709", cor_faixa="tv")
            midia.ffmpeg("-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "320x240", "-r", "30", "-i", e, "-vf",
                         render.marcar_cores(v) + ",setsar=1", "-c:v", "libx264", "-qp", "0", "-colorspace", "bt709",
                         "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", o)
            md5 = lambda *a: subprocess.run(["ffmpeg", "-v", "error"] + list(a) + ["-f", "md5", "-"],
                                            capture_output=True, text=True).stdout
            self.assertEqual(md5("-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "320x240", "-i", e),
                             md5("-i", o, "-f", "rawvideo", "-pix_fmt", "yuv420p"))
            self.assertIn("bt709", sonda_cores(o))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def sonda_cores(arq):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=color_space,color_range", "-of", "csv=p=0", arq], capture_output=True,
                          text=True).stdout


class TestFonteSinc(unittest.TestCase):
    def test_json(self):
        fo = core.Fonte(id="f1", caminho="x.mkv", sinc="imagem")
        self.assertEqual(core.Fonte.de_json(fo.para_json()).sinc, "imagem")
        d = fo.para_json()
        del d["sinc"]                                         # projeto de antes da 1.6
        self.assertEqual(core.Fonte.de_json(d).sinc, "som")
        self.assertFalse(fo.pela_imagem())
        fo.analise = {"sinc": "imagem"}
        self.assertTrue(fo.pela_imagem())


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg com libx264")
class TestSincroniaPelaImagem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_visual_")
        j = lambda n: os.path.join(cls.tmp, n)
        # a fonte: 6 cenas, nitida, 29,97 q/s, com um som (que nao e o da base)
        entradas, cadeia = [], ""
        for i, c in enumerate(CENAS):
            entradas += ["-f", "lavfi", "-t", "%.3f" % DUR_CENA, "-i", c]
            cadeia += "[%d:v]format=yuv420p,setsar=1[c%d];" % (i, i)
        cadeia += "".join("[c%d]" % i for i in range(len(CENAS))) + "concat=n=%d:v=1:a=0[v]" % len(CENAS)
        midia.ffmpeg(*entradas, "-filter_complex", cadeia, "-map", "[v]", "-c:v", "ffv1", j("img.mkv"))
        dur_f = DUR_CENA * len(CENAS)
        x = midia._som(int(dur_f * SR) + SR, 3) * 0.5
        midia._grava_wav(j("som_fonte.wav"), np.stack([x, x], axis=1), canais=2, bits=16)
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("som_fonte.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                     "-preset", "veryfast", "-crf", "16", "-g", "30", "-c:a", "aac", "-b:a", "128k", "-t",
                     "%.6f" % dur_f, "-output_ts_offset", "%.3f" % COMECO_FONTE, j("fonte.mkv"))
        # a base: a edicao, a 30 q/s, ampliada e borrada, com outro som (a "musica certa")
        partes, k = [], 0
        cadeia = ""
        for tipo, a, b, v in EDICAO:
            if tipo == "fonte":
                cadeia += ("[0:v]trim=start=%.6f:end=%.6f,setpts=(PTS-STARTPTS)/%.6f,fps=30[p%d];"
                           % (a, b, v, k))
            elif tipo == "contrario":
                cadeia += "[0:v]trim=start=%.6f:end=%.6f,reverse,setpts=PTS-STARTPTS,fps=30[p%d];" % (a, b, k)
            elif tipo == "reenq":
                z, dx, dy = REENQ
                cadeia += ("[0:v]trim=start=%.6f:end=%.6f,setpts=PTS-STARTPTS,crop=w=iw/%.4f:h=ih/%.4f:"
                           "x=(iw-ow)/2+%.4f*iw:y=(ih-oh)/2+%.4f*ih,scale=640:360,setsar=1,fps=30[p%d];"
                           % (a, b, z, z, dx, dy, k))
            elif tipo == "preto":
                cadeia += "color=c=black:size=640x360:rate=30:duration=%.6f,format=yuv420p[p%d];" % (b - a, k)
            else:
                cadeia += ("color=c=0x305070:size=640x360:rate=30:duration=%.6f,format=yuv420p,"
                           "noise=alls=60:allf=t[p%d];" % (b - a, k))
            partes.append("[p%d]" % k)
            k += 1
        cadeia += "".join(partes) + "concat=n=%d:v=1:a=0,scale=1280:720,gblur=sigma=2.5[v]" % k
        _, cls.dur_base = verdade()
        y = midia._som(int(cls.dur_base * SR) + SR, 11) * 0.5
        midia._grava_wav(j("musica.wav"), np.stack([y, 0.7 * y], axis=1), canais=2, bits=16)
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("musica.wav"), "-filter_complex", cadeia, "-map", "[v]", "-map",
                     "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-g", "60", "-c:a", "flac",
                     "-t", "%.6f" % cls.dur_base, j("base.mkv"))
        cls.ferr = core.achar_ferramentas()
        p = core.Projeto()
        f = core.sondar(j("base.mkv"), cls.ferr)
        core.medir_video(cls.ferr, f)
        p.definir_base(f.caminho, f)
        cls.fo = p.adicionar_fonte(j("fonte.mkv"))            # "som" (o padrao): tem de passar sozinha para a imagem
        cls.log = []
        cls.fo.analise = sinc.analisar(cls.ferr, p, cls.fo, msg=cls.log.append)
        # as cenas sinteticas (automatos celulares) enganam o detector de telecine (acha IVTC), e o decimate tira 1
        # de cada 5 quadros de uma fonte que e progressiva: aqui a fonte e o que ela e de verdade
        cls.entrelacamento_achado = cls.fo.analise.get("entrelacamento")
        cls.fo.analise["entrelacamento"] = "progressivo"
        cls.fo.sobrepor = True
        p.refazer_sobreposicoes()
        cls.p = p
        cls.saida = j("final_base.mkv")
        cls.res = render.gerar(cls.ferr, p, cls.saida, msg=cls.log.append, conferir=True)
        cls.alvo = render.projeto_no_formato_da_fonte(cls.ferr, p, cls.fo.id, msg=cls.log.append)
        cls.saida_f = j("final_fonte.mkv")
        cls.res_f = render.gerar(cls.ferr, cls.alvo, cls.saida_f, msg=cls.log.append, conferir=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def j(self, nome):
        return os.path.join(self.tmp, nome)

    def test_1_som_diferente_vai_pela_imagem(self):
        an = self.fo.analise
        self.assertEqual(an["sinc"], "imagem", "\n".join(self.log))
        self.assertTrue(an.get("sinc_auto"))
        self.assertTrue(self.fo.pela_imagem())
        self.assertEqual(an["cenas"], [])
        self.assertIn("enquadramento", an)

    def test_2_trechos_no_lugar_certo(self):
        trs = self.fo.analise["trechos"]
        certos, _ = verdade()
        fps_b = 30.0
        for b0, b1, f0, v, tipo in certos:
            # cada pedaco da edicao: coberto (quase todo) por trechos com o tempo da fonte certo (ate 1,5 quadro)
            cobertos = 0
            for t in np.arange(b0 + 0.5 / fps_b, b1, 1.0 / fps_b):
                for tr in trs:
                    r = float(tr.get("r", 1.0))
                    bi, bf = tr["base_ini"], tr["base_ini"] + (tr["fonte_fim"] - tr["fonte_ini"]) * abs(r)
                    if bi <= t < bf:
                        tf = (t - tr["desloc"]) / r
                        certo = f0 + (t - b0) * v + COMECO_FONTE
                        self.assertLess(abs(tf - certo), 1.5 / FPS_F,
                                        "base %.3f: fonte %.3f, devia ser %.3f (%s)" % (t, tf, certo, tr))
                        cobertos += 1
                        break
            self.assertGreater(cobertos, 0.8 * (b1 - b0) * fps_b, "pedaco %.2f-%.2f (%s) pouco coberto" % (
                b0, b1, tipo))
        # a cena acelerada: velocidade dela (base = 0,8 x fonte)
        acel = [tr for tr in trs if tr.get("r", 1.0) > 0 and "r" in tr]
        self.assertTrue(acel)
        for tr in acel:
            self.assertAlmostEqual(tr["r"], 0.8, delta=0.03)
        # 1.7: a cena de tras para frente (r = -1) e a reenquadrada (com o jeito dela)
        contra = [tr for tr in trs if tr.get("r", 1.0) < 0]
        self.assertTrue(contra)
        for tr in contra:
            self.assertAlmostEqual(tr["r"], -1.0, delta=0.03)
        reenq = [tr for tr in trs if tr.get("variante")]
        self.assertTrue(reenq)
        for tr in reenq:
            self.assertEqual(tr["variante"], list(REENQ))
        # nada no trecho que a fonte nao tem nem na tela preta
        for tr in trs:
            self.assertGreaterEqual(tr["base_ini"], 1.0 - 0.5 / fps_b)
            r = float(tr.get("r", 1.0))
            bf = tr["base_ini"] + (tr["fonte_fim"] - tr["fonte_ini"]) * abs(r)
            self.assertFalse(tr["base_ini"] < 4.5 - 0.02 and bf > 4.0 + 0.02, tr)

    def test_3_por_cima_com_a_velocidade_do_trecho(self):
        por_cima = [s for s in self.p.linha if s.sobreposicao == self.fo.id]
        self.assertTrue(por_cima)
        self.assertTrue(any(s.velocidade and abs(s.velocidade - 0.8) < 0.03 for s in por_cima))
        self.assertTrue(any(s.reverso for s in por_cima))
        self.assertEqual(self.p.total_quadros(), core.quadros_totais(self.p.filme))

    def _som_igual_ao_da_base(self, arq):
        a, b = som(self.j("base.mkv")), som(arq)
        self.assertLess(abs(len(a) - len(b)), 8000 * 0.05)
        n = min(len(a), len(b)) - 400
        # no lugar (sem atraso) e o mesmo som, do comeco ao fim
        c = [float(np.dot(a[200:n], b[200 + d:n + d])) for d in range(-40, 41)]
        self.assertEqual(int(np.argmax(c)) - 40, 0)
        rel = np.corrcoef(a[200:n], b[200:n])[0, 1]
        self.assertGreater(rel, 0.995)

    def test_4_formato_da_base_imagem_da_fonte_som_da_base(self):
        self.assertTrue(self.res.conferencia)
        self.assertEqual(sonda(self.saida)["width"], "1280")
        self._som_igual_ao_da_base(self.saida)
        # onde a fonte casa, a imagem e a dela (nitida): mais perto da fonte ampliada que da base borrada
        q_s, q_b = quadros_cinza(self.saida), quadros_cinza(self.j("base.mkv"))
        self.assertEqual(len(q_s), len(q_b))
        nitidez = lambda q: float(np.mean(np.abs(np.diff(q, axis=1))))
        certos, _ = verdade(("fonte",))
        b0, b1 = certos[2][0], certos[2][1]
        dentro = list(range(int(b0 * 30) + 5, int(b1 * 30) - 5))
        self.assertGreater(np.mean([nitidez(q_s[i]) for i in dentro]),
                           1.3 * np.mean([nitidez(q_b[i]) for i in dentro]))
        # o trecho que a fonte nao tem continua o da base
        for i in range(3, 25):
            self.assertLess(float(np.mean(np.abs(q_s[i] - q_b[i]))), 6.0)
        # 1.7: a cena de tras para frente e a reenquadrada tem a imagem da fonte do momento certo
        self._quadros_da_fonte_certos(q_s, 30.0)

    def _quadros_da_fonte_certos(self, q_s, fps):
        """
        Na cena de tras para frente e na reenquadrada, o quadro da fonte mais parecido com o da saida e o da edicao
        (ate 1,6 quadro).
        """
        q_f = quadros_cinza(self.j("fonte.mkv"))
        nf = q_f - q_f.mean(axis=(1, 2), keepdims=True)
        nf /= np.linalg.norm(nf.reshape(len(nf), -1), axis=1)[:, None, None]
        for b0, b1, f0, v, tipo in verdade(("contrario", "reenq"))[0]:
            for t in np.arange(b0 + 0.1, b1 - 0.1, 0.2):
                q = q_s[int(round(t * fps))]
                q = (q - q.mean()) / np.linalg.norm(q - q.mean())
                j = int(np.argmax(np.einsum("hw,nhw->n", q, nf)))
                certo = f0 + (t - b0) * v
                self.assertLess(abs(j / FPS_F - certo), 1.6 / FPS_F,
                                "%s, base %.2f: saiu o quadro %.3f da fonte, devia ser %.3f" % (tipo, t, j / FPS_F,
                                                                                               certo))

    def test_5_formato_da_fonte(self):
        s = sonda(self.saida_f)
        self.assertEqual((s["codec_name"], s["width"], s["height"], s["r_frame_rate"]),
                         ("h264", "640", "360", "30000/1001"))
        self.assertAlmostEqual(duracao(self.saida_f), self.dur_base, delta=0.08)
        self._som_igual_ao_da_base(self.saida_f)
        # os pedacos da fonte saem copiados (quadros identicos aos dela)
        mf, ms = set(md5s(self.j("fonte.mkv"))), md5s(self.saida_f)
        iguais = sum(1 for h in ms if h in mf)
        copiados = sum(self.alvo.quadros_segmento(x) for x in self.alvo.linha if x.tipo == "base")
        self.assertGreater(copiados, 0)
        self.assertGreaterEqual(iguais, copiados - 30 * 4)
        # cada pedaco no lugar: o quadro da saida e o da base no mesmo tempo (a base passou de 29,97 para 30 q/s,
        # com quadros repetidos, e a imagem anda devagar: ate 2 quadros de folga na comparacao)
        q_s = quadros_cinza(self.saida_f)
        q_b = quadros_cinza(self.j("base.mkv"))
        self._quadros_da_fonte_certos(q_s, FPS_F)
        # 1.7: os pedacos copiados da fonte (e as pontes recodificadas em volta deles) sao os quadros dela, no quadro
        # exato (a fonte comeca em 0,1 s: antes, as pontes saiam 3 quadros adiantadas)
        q_f = quadros_cinza(self.j("fonte.mkv"))
        conferidos = 0
        for x, q0, n in self.alvo.posicoes():
            if x.tipo != "base":
                continue
            for k in sorted({0, 1, n // 2, n - 2, n - 1}):
                if not (0 <= k < n) or q0 + k >= len(q_s):
                    continue
                j = int(x.ini) + k
                d = {dj: float(np.mean(np.abs(q_s[q0 + k] - q_f[j + dj]))) for dj in range(-3, 4)
                     if 0 <= j + dj < len(q_f)}
                melhor = min(d, key=d.get)
                self.assertTrue(d[melhor] == d[0] or d[0] < 1.0,
                                "saida %d: devia ser o quadro %d da fonte, parece o %d (%s)" % (q0 + k, j, j + melhor,
                                                                                               d))
                conferidos += 1
        self.assertGreater(conferidos, 5)
        certos, _ = verdade(("fonte",))
        for b0, b1, f0, v, tipo in certos:
            for t in (b0 + 0.3, (b0 + b1) / 2, b1 - 0.3):
                i_s, i_b = int(round(t * FPS_F)), int(round(t * 30))
                ks = [k for k in range(-8, 9) if 0 <= i_b + k < len(q_b)]
                d = [float(np.mean(np.abs(q_s[i_s] - q_b[i_b + k]))) for k in ks]
                self.assertLessEqual(abs(ks[int(np.argmin(d))]), 2,
                                     "base %.2f: a imagem da saida esta fora do lugar (%s)" % (t, d))

    def _troca_suave(self):
        """
        1.8: a mesma edicao, mas a fonte "por cima" da primeira cena deixa de cobrir 15 quadros no comeco e 35 no fim
        (a base fica ali, na mesma cena): nas duas trocas a imagem tem de passar aos poucos de uma para a outra.
        """
        if getattr(type(self), "p2", None) is not None:
            return type(self).p2
        p2 = copy.deepcopy(self.p)
        fo = p2.fonte(self.fo.id)
        i = next(k for k, x in enumerate(p2.linha) if x.tipo == "fonte" and x.substitui and int(x.substitui[0]) == 30 and int(x.substitui[1]) >= 110)
        s = p2.linha[i]
        r = core.velocidade_segmento(p2, s)
        s.ini = float(core.frac(s.ini) + core.frac(r) * Fraction(15, 30))
        s.fim = float(core.frac(s.fim) - core.frac(r) * Fraction(35, 30))
        fim0 = int(s.substitui[1])
        s.fim = float(core.frac(s.fim) + core.frac(r) * Fraction(120 - fim0, 30))
        s.substitui = [45, 85]
        p2.linha[i - 1].fim = 45
        p2.linha.insert(i + 1, core.Segmento(tipo="base", ini=85, fim=fim0))
        fo.transicao = 0.0
        self.assertEqual(p2.marcar_transicoes(), 0)
        self.assertIsNone(s.mistura)
        fo.transicao = 0.5
        self.assertEqual(p2.marcar_transicoes(), 2)
        self.assertEqual(s.mistura, {"ini": 15, "fim": 15})
        # nos cortes de cena e depois da tela lisa (o ruido de 120 a 135) a troca continua seca
        self.assertEqual([x.substitui for x in p2.linha if x.mistura], [[45, 85]])
        type(self).p2 = p2
        return p2

    @staticmethod
    def _fracao_da_fonte(q_out, q_baixo, q_cima):
        """0 = a imagem e a de baixo; 1 = e a da fonte."""
        a = np.mean(np.abs(q_out - q_baixo))
        b = np.mean(np.abs(q_out - q_cima))
        return float(a / max(a + b, 1e-6))

    def test_6_troca_suave_formato_da_base(self):
        p2 = self._troca_suave()
        saida = self.j("final_suave.mkv")
        res = render.gerar(self.ferr, p2, saida, msg=self.log.append, conferir=True)
        self.assertTrue(res.conferencia)
        q_s, q_b, q_c = quadros_cinza(saida), quadros_cinza(self.j("base.mkv")), quadros_cinza(self.saida)
        self.assertEqual(len(q_s), len(q_b))
        fr = [self._fracao_da_fonte(q_s[k], q_b[k], q_c[k]) for k in range(38, 92)]
        f = dict(zip(range(38, 92), fr))
        for k in range(38, 45):
            self.assertLess(f[k], 0.15, "antes da troca: %s" % fr)
        for k in range(85, 92):
            self.assertLess(f[k], 0.15, "depois da troca: %s" % fr)
        for k in range(62, 68):
            self.assertGreater(f[k], 0.85, "no meio: %s" % fr)
        entrada, saida_r = [f[k] for k in range(45, 60)], [f[k] for k in range(70, 85)]
        # sobe/desce aos poucos (com folga para a compressao), sem pular de uma vez
        self.assertTrue(all(b >= a - 0.08 for a, b in zip(entrada, entrada[1:])), entrada)
        self.assertTrue(all(b <= a + 0.08 for a, b in zip(saida_r, saida_r[1:])), saida_r)
        self.assertLess(entrada[0], 0.3, entrada)
        self.assertGreater(entrada[-1], 0.7, entrada)
        self.assertTrue(any(0.3 < x < 0.7 for x in entrada), entrada)
        self.assertGreater(saida_r[0], 0.7, saida_r)
        self.assertLess(saida_r[-1], 0.3, saida_r)

    def test_7_troca_suave_formato_da_fonte(self):
        p2 = self._troca_suave()
        alvo = render.projeto_no_formato_da_fonte(self.ferr, p2, self.fo.id, msg=self.log.append)
        com = [x for x in alvo.linha if x.mistura]
        self.assertEqual(len(com), 2)
        self.assertTrue(all(x.mistura.get("fonte") for x in com))
        saida = self.j("final_suave_fonte.mkv")
        res = render.gerar(self.ferr, alvo, saida, msg=self.log.append, conferir=True)
        self.assertTrue(res.conferencia)
        self.assertAlmostEqual(duracao(saida), self.dur_base, delta=0.08)
        # o que fica por baixo: a mesma linha, com a base original no lugar das pontas com troca suave (a base passa
        # para o formato da fonte com a conversao de cores de HD para SD: nao da para comparar com o base.mkv)
        baixo = copy.deepcopy(alvo)
        for k, x in enumerate(baixo.linha):
            if x.mistura:
                r = core.velocidade_segmento(baixo, x)
                dur = float(core.frac(x.fim) - core.frac(x.ini)) / float(r)
                t = float(x.mistura["t"])
                baixo.linha[k] = core.Segmento(tipo="fonte", ini=t, fim=t + dur, fonte=x.mistura["fonte"])
        render.gerar(self.ferr, baixo, self.j("baixo_fonte.mkv"), msg=self.log.append)
        q_s, q_c, q_u = quadros_cinza(saida), quadros_cinza(self.saida_f), quadros_cinza(self.j("baixo_fonte.mkv"))
        self.assertEqual(len(q_s), len(q_c))
        self.assertEqual(len(q_s), len(q_u))
        f = {k: self._fracao_da_fonte(q_s[k], q_u[k], q_c[k]) for k in range(38, 92)}
        pos = {id(x): (q0, n) for x, q0, n in alvo.posicoes()}
        rampas = [pos[id(x)] for x in com]
        (a0, na), (b0, nb) = sorted(rampas)
        entrada, saida_r = [f[k] for k in range(a0, a0 + na)], [f[k] for k in range(b0, b0 + nb)]
        self.assertTrue(all(y >= x - 0.08 for x, y in zip(entrada, entrada[1:])), entrada)
        self.assertTrue(all(y <= x + 0.08 for x, y in zip(saida_r, saida_r[1:])), saida_r)
        self.assertLess(entrada[0], 0.3, entrada)
        self.assertGreater(entrada[-1], 0.7, entrada)
        self.assertTrue(any(0.3 < x < 0.7 for x in entrada), entrada)
        self.assertGreater(saida_r[0], 0.7, saida_r)
        self.assertLess(saida_r[-1], 0.3, saida_r)
        for k in range(38, a0):
            self.assertLess(f[k], 0.15, "antes da troca: %s" % f)
        # o meio continua a imagem da fonte pura (aqui sao so 10 quadros no meio de um GOP: saem recodificados com
        # perda minima; num pedaco longo, copiados)
        for k in range(a0 + na, b0):
            self.assertLess(float(np.mean(np.abs(q_s[k] - q_c[k]))), 1.0)

    def test_8_base_parecida_com_a_fonte(self):
        """
        1.8: no formato da fonte, a base (borrada e com a conversao de cores de HD para SD) sai mais parecida com a
        fonte nos quadros iguais: cores e nitidez, medidas na analise da fonte e guardadas nela.
        """
        aj = self.fo.analise.get("ajuste_base")
        self.assertIsNotNone(aj)
        self.assertTrue(aj.get("cores"), aj)
        self.assertGreater(float(aj["nitidez"]["forca"]), 0.2, aj["nitidez"])
        self.assertIn("Base igualada à fonte", "\n".join(self.log))
        bf = self.alvo.fonte("base_original")
        matriz = render.imagem.matriz_de_saida(self.alvo.filme.video)
        dt = 1.0 / float(self.alvo.fps())
        w, h = self.alvo.filme.video.largura, self.alvo.filme.video.altura
        ident = render.imagem.transformacao(self.alvo.filme.video, [0, 0, w, h], self.alvo.filme.video,
                                            [0, 0, w, h], "encaixar")
        ident.update(base_ativa=[0, 0, w, h], fonte_ativa=[0, 0, w, h], modo="auto")
        hq = core.Fonte(id="hq", caminho=self.fo.caminho, nome="hq")
        hq.analise = {"velocidade": 1.0, "entrelacamento": "progressivo", "enquadramento": ident, "ganho_db": 0.0,
                      "av_desloc": 0.0, "faixa_fonte": 0}
        self.alvo.fontes.append(hq)
        dif = {"sem": [], "com": []}
        det = {"sem": [], "com": [], "fonte": []}
        try:
            for tb, tf in render._pares_para_ajuste(self.p, self.fo)[:6]:
                f = render._quadro_rgb(self.ferr, self.alvo, core.Segmento(tipo="fonte", ini=tf, fim=tf + dt,
                                                                           fonte="hq"), matriz).astype(float)
                det["fonte"].append(cores_det(f))
                for nome, a in (("com", aj), ("sem", None)):
                    bf.ajuste_imagem = a
                    b = render._quadro_rgb(self.ferr, self.alvo, core.Segmento(tipo="fonte", ini=tb, fim=tb + dt,
                                                                               fonte=bf.id), matriz).astype(float)
                    dif[nome].append(float(np.abs(b - f)[20:-20, 20:-20].mean()))
                    det[nome].append(cores_det(b))
        finally:
            bf.ajuste_imagem = aj
            self.alvo.fontes.remove(hq)
        self.assertLess(np.mean(dif["com"]), 0.85 * np.mean(dif["sem"]), dif)
        # o detalhe da base fica mais perto do da fonte, sem passar muito dele
        r_sem = np.mean(det["sem"]) / np.mean(det["fonte"])
        r_com = np.mean(det["com"]) / np.mean(det["fonte"])
        self.assertGreater(r_com, r_sem + 0.1, (r_sem, r_com))
        self.assertLess(r_com, 1.15, (r_sem, r_com))

    def test_9_reordenar_e_esticar(self):
        """
        1.9: "Reordenar e esticar cenas": troca as cenas de dois lugares (cada uma esticada/encolhida para durar o
        lugar novo), poe um trecho mais curto na velocidade normal (o resto do lugar fica com a base) e junta dois
        lugares emendados. O tempo do filme nao muda; cada quadro da saida e o da fonte no tempo certo; as mudancas
        ficam depois de refazer as fontes por cima; "Voltar ao da analise" desfaz tudo.
        """
        import EternalFanEdit_ordem as ordem
        p3 = copy.deepcopy(self.p)
        fo = p3.fonte(self.fo.id)
        total = p3.total_quadros()
        L = ordem.lugares(p3, fo)
        self.assertEqual([(x.a, x.b) for x in L][:7], [(30, 120), (135, 180), (180, 228), (228, 303), (303, 348),
                                                        (348, 393), (393, 468)])
        self.assertEqual(ordem.vao(p3, fo, L[0], L[1])[0], "tela preta")
        c3, c5 = L[3].cena, L[5].cena
        ordem.trocar(L, 3, 5)
        L[6] = ordem.replace(L[6], cena=ordem.Cena(L[6].cena.ini, L[6].cena.ini + 1.0), encaixe="normal")
        self.assertTrue(ordem.pode_juntar(L, 1))
        ordem.juntar(L, 1)                     # o de tras para frente (135-180) com o seguinte (180-228)
        self.assertEqual(ordem.aplicar(p3, fo, L), 4)
        self.assertEqual(p3.total_quadros(), total)
        L2 = ordem.lugares(p3, fo)
        self.assertEqual(L2[2].cena, c5)
        self.assertEqual(L2[2].encaixe, "esticar")
        self.assertEqual(L2[4].cena, c3)
        self.assertEqual([[423, 468]], fo.base_fica)
        self.assertTrue(all(x.seg is None or p3.quadros_segmento(x.seg) == x.quadros() for x in L2))
        # as mudancas ficam (a analise so cobre o que ainda e base, e nao o base_fica)
        p3.refazer_sobreposicoes()
        self.assertEqual([x.chave() for x in ordem.lugares(p3, fo)], [x.chave() for x in L2])
        self.assertEqual(p3.total_quadros(), total)
        # no video: cada lugar com a cena nova, no tempo certo
        saida = self.j("reordenado.mkv")
        res = render.gerar(self.ferr, p3, saida, msg=self.log.append, conferir=True)
        self.assertTrue(res.conferencia)
        q_s = quadros_cinza(saida)
        self.assertEqual(len(q_s), total)
        q_f = quadros_cinza(self.j("fonte.mkv"))
        nf = q_f - q_f.mean(axis=(1, 2), keepdims=True)
        nf /= np.linalg.norm(nf.reshape(len(nf), -1), axis=1)[:, None, None]

        def quadro_da_fonte(q):
            x = q_s[q] - q_s[q].mean()
            x /= np.linalg.norm(x)
            return int(np.argmax(np.einsum("hw,nhw->n", x, nf))) / FPS_F
        fps = 30.0
        for lugar, cena, k in ((L2[2], c5, (0, 30, 60)), (L2[4], c3, (0, 20, 40))):
            v = cena.duracao() / (lugar.quadros() / fps)        # quanto da fonte anda por segundo do filme
            for d in k:
                certo = (cena.ini - COMECO_FONTE) + d / fps * v
                self.assertLess(abs(quadro_da_fonte(lugar.q0 + d) - certo), 1.6 / FPS_F,
                                "lugar %d, quadro %d" % (lugar.a, d))
        # velocidade normal: 1 s da fonte e depois a base
        for d in (0, 15, 28):
            certo = (L2[5].cena.ini - COMECO_FONTE) + d / fps
            self.assertLess(abs(quadro_da_fonte(393 + d) - certo), 1.6 / FPS_F)
        q_b = quadros_cinza(self.j("base.mkv"))
        for q in (425, 445, 466):
            self.assertLess(float(np.abs(q_s[q] - q_b[q]).mean()), 3.0)
        # o que foi juntado: o de tras para frente ocupa os dois lugares
        self.assertEqual((L2[1].a, L2[1].b), (135, 228))
        self.assertTrue(L2[1].cena.reverso)
        # 1.10: a simulacao da janela (copia do projeto + aplicar + previa sem perda) mostra o mesmo que o video final
        sim_p, sim_l = copy.deepcopy((self.p, L))
        ordem.aplicar(sim_p, sim_p.fonte(fo.id), sim_l)
        q0, q1 = 210, 420
        sim = self.j("simulacao.mkv")
        render.gerar_previa(self.ferr, sim_p, (q0 + 0.25) / fps, (q1 - 1 + 0.25) / fps, sim, largura=640,
                            sem_perda=True, com_som=False)
        q_sim = quadros_cinza(sim)
        self.assertEqual(len(q_sim), q1 - q0)
        dif = [float(np.abs(q_sim[k] - q_s[q0 + k]).mean()) for k in range(0, q1 - q0, 5)]
        self.assertLess(max(dif), 4.0, dif)
        # no formato da fonte tambem (os lugares mudados sao recodificados; o tempo nao muda)
        alvo = render.projeto_no_formato_da_fonte(self.ferr, p3, fo.id, msg=self.log.append)
        saida_f = self.j("reordenado_fonte.mkv")
        res = render.gerar(self.ferr, alvo, saida_f, msg=self.log.append, conferir=True)
        self.assertTrue(res.conferencia)
        self.assertAlmostEqual(duracao(saida_f), self.dur_base, delta=0.08)
        q_sf = quadros_cinza(saida_f)
        for lugar, cena in ((L2[2], c5), (L2[4], c3)):
            q = int(round((lugar.q0 + 10) / fps * FPS_F))
            x = q_sf[q] - q_sf[q].mean()
            x /= np.linalg.norm(x)
            achado = int(np.argmax(np.einsum("hw,nhw->n", x, nf))) / FPS_F
            v = cena.duracao() / (lugar.quadros() / fps)
            self.assertLess(abs(achado - ((cena.ini - COMECO_FONTE) + 10 / fps * v)), 2.6 / FPS_F)
        # voltar ao da analise
        ordem.voltar_ao_da_analise(p3, fo)
        self.assertEqual(fo.base_fica, [])
        self.assertEqual([x.chave() for x in ordem.lugares(p3, fo)],
                         [x.chave() for x in ordem.lugares(self.p, self.fo)])
        self.assertEqual(p3.total_quadros(), total)
        # 1.10.1: dois lugares com 2 quadros da base entre eles (nao lisos) tambem se juntam; o lugar juntado cobre os
        # 2 quadros; com tela preta entre eles, nao
        seg4 = next(x.seg for x in ordem.lugares(p3, fo) if (x.a, x.b) == (303, 348))
        ini4, fim4, nome4 = seg4.ini, seg4.fim, seg4.nome
        p3.remover_segmento(seg4)
        novo = p3.substituir_trecho(305, 348, fo.id, ini4 + 2 / 30.0, fim4, nome=nome4)
        novo.sobreposicao = fo.id
        L4 = ordem.lugares(p3, fo)
        k = next(i for i, x in enumerate(L4) if (x.a, x.b) == (228, 303))
        self.assertEqual((L4[k + 1].a, L4[k + 1].b), (305, 348))
        self.assertTrue(ordem.pode_juntar(L4, k, fo))
        self.assertFalse(ordem.pode_juntar(L4, 0, fo))          # 30-120 e 135-180: tela preta entre os dois
        ordem.juntar(L4, k)
        self.assertEqual((L4[k].a, L4[k].b), (228, 348))
        ordem.aplicar(p3, fo, L4)
        self.assertEqual(p3.total_quadros(), total)
        junto = next(x for x in ordem.lugares(p3, fo) if (x.a, x.b) == (228, 348))
        self.assertEqual(p3.quadros_segmento(junto.seg), 120)


def cores_det(img):
    """Detalhe medio (faixas de 3 a 31 pontos) do brilho de uma imagem RGB."""
    import EternalFanEdit_cores as cores
    f = cores._faixas(cores.luma(img))
    return float(np.mean([cores._energia(x) for x in f[1:4]]))

if __name__ == "__main__":
    unittest.main()
