# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
MPEG-2 (1.5: gravacoes de TV, DVDs e capturas .mpeg; ex.: a NNN do show do Michael Jackson, 720x480 entrelacada):

  * leitura dos cabecalhos de um pacote MPEG-2 (sequencia, GOP aberto/fechado, tipo do quadro);
  * parametros dos blocos (mpeg2video quantizador 1, GOP fechado so de I e P, entrelacado como a base);
  * ponta a ponta, o caso do usuario: base H.264 "1080p falso" a 30 fps (aqui 1280x720) com o show inteiro, e por
    cima uma gravacao de TV MPEG-2 entrelacada (campos de verdade, GOP aberto com quadros B, AC3, num MKV como o que
    o EternalCut grava) com um trecho do meio. Video final no formato da fonte: os quadros da TV saem identicos
    (copiados sem recodificar), o resto vira MPEG-2 entrelacado, a conferencia passa e cada bipe cai junto do clarao
    dele.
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
from tests.test_sincronia import erros_ms, FPS, SR  # noqa: E402

N = int(round(40 * FPS))                                     # 40 s
FLASHES = [int(round(t * FPS)) for t in (2.5, 7.1, 13.2, 19.9, 24.4, 33.5, 37.0)]
R0, R1 = 300, 1020                                           # a "TV": 10,0 s -> 34,0 s


def seq(largura=720, altura=480):
    return b"\x00\x00\x01\xB3" + bytes([largura >> 4, ((largura & 15) << 4) | (altura >> 8), altura & 255, 0x34]) + \
        bytes(4)


def gop(fechado):
    return b"\x00\x00\x01\xB8" + bytes([0, 0, 0, 0x40 if fechado else 0x00])


def quadro(tipo, tr=0):
    pct = {"I": 1, "P": 2, "B": 3}[tipo]
    return b"\x00\x00\x01\x00" + bytes([tr >> 2, ((tr & 3) << 6) | (pct << 3), 0xFF, 0xF8]) + bytes(20)


class TestCabecalhosMPEG2(unittest.TestCase):
    def test_quadro_i_com_sequencia_e_gop(self):
        t = core.tipos_mpeg2(seq() + gop(False) + quadro("I", 2))
        self.assertEqual(t, ["seq", "gop", "I"])
        self.assertFalse(core.eh_idr(t, "mpeg2video"))          # GOP aberto: pre-teste
        self.assertTrue(core.tem_parametros(t, "mpeg2video"))
        t = core.tipos_mpeg2(seq() + gop(True) + quadro("I"))
        self.assertEqual(t, ["seq", "gop_fechado", "I"])
        self.assertTrue(core.eh_idr(t, "mpeg2video"))

    def test_quadros_p_e_b(self):
        self.assertEqual(core.tipos_mpeg2(quadro("P", 5)), ["P"])
        self.assertEqual(core.tipos_mpeg2(quadro("B", 1023)), ["B"])
        self.assertFalse(core.eh_idr(["P"], "mpeg2video"))
        self.assertFalse(core.eh_idr(["gop_fechado", "I"], "mpeg2video"))   # sem o cabecalho de sequencia

    def test_pacote_que_nao_e_mpeg2(self):
        self.assertIsNone(core.tipos_mpeg2(b""))
        self.assertIsNone(core.tipos_mpeg2(b"\x00\x00\x00\x01\x67" + bytes(10)))   # H.264 Annex B
        self.assertIsNone(core.tipos_mpeg2(bytes(12)))

    def test_tipos_nal_le_o_pacote_no_arquivo(self):
        tmp = tempfile.mkdtemp(prefix="efe_m2_")
        try:
            arq = os.path.join(tmp, "x.mkv")
            dados = seq() + gop(False) + quadro("I")
            with open(arq, "wb") as f:
                f.write(b"\x00" * 10 + b"\x81\x00\x00\x80" + dados + b"\x00" * 8)
            p = core.Pacote(fluxo=0, pts=0, dts=0, dur=1, chave=True, tamanho=len(dados), pos=10)
            self.assertEqual(core.tipos_nal(arq, p, "mpeg2video", "matroska,webm"), ["seq", "gop", "I"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def projeto(entrelacado=True, tamanho=3 * 1024 ** 3):
    from fractions import Fraction
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec="mpeg2video", fps=Fraction(30000, 1001), largura=720, altura=480,
                   sar=Fraction(8, 9), inicio=0.0, pix_fmt="yuv420p")
    v.entrelacado, v.ordem_campos = entrelacado, ("tt" if entrelacado else "progressive")
    p.filme = core.Filme(caminho="nao_existe.mkv", duracao=100.0, fluxos=[v], n_quadros=2997, tamanho=tamanho)
    p.base = p.filme.caminho
    p.linha = [core.Segmento(tipo="base", ini=0, fim=2997)]
    return p


def valor(args, opcao):
    return args[args.index(opcao) + 1]


class TestParametrosMPEG2(unittest.TestCase):
    def test_entrelacado_quantizador_1(self):
        cod, args = render.parametros_codificador(projeto())
        self.assertEqual(cod, "mpeg2video")
        self.assertEqual(valor(args, "-q:v"), "1")
        self.assertEqual(valor(args, "-bf"), "0")
        self.assertIn("+cgop", valor(args, "-flags"))
        self.assertIn("+ilme+ildct", valor(args, "-flags"))
        self.assertEqual(valor(args, "-alternate_scan"), "1")
        self.assertNotIn("-top", args)                       # saiu do FFmpeg 8: a ordem vai no setfield
        self.assertFalse(render.sem_perda_exato(projeto()))
        self.assertIn("MPEG-2", render.texto_qualidade(projeto()))

    def test_progressivo_e_base_grande(self):
        cod, args = render.parametros_codificador(projeto(entrelacado=False, tamanho=render.LIMITE_CRF + 1))
        self.assertNotIn("+ilme", valor(args, "-flags"))
        self.assertNotIn("-alternate_scan", args)
        self.assertEqual(valor(args, "-q:v"), "2")

    def test_mpeg2_agora_e_aceito(self):
        sem = core.Ferramentas(ffmpeg="nao_existe", ffprobe="nao_existe")
        self.assertIsNone(core.codificador_da_base(sem, "mpeg2video"))
        self.assertIsNotNone(core.codificador_da_base(sem, "vc1"))
        self.assertEqual(render.bsf_parametros("mpeg2video"), "")


def tem_ffmpeg():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout and "mpeg2video" in r.stdout and " ac3 " in r.stdout


def md5s(arq):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


def sonda(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,width,height,field_order,r_frame_rate,sample_aspect_ratio", "-of",
                        "default=nw=1", arq], capture_output=True, text=True)
    return dict(l.split("=", 1) for l in r.stdout.split() if "=" in l)


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg com libx264, mpeg2video e ac3")
class TestFormatoDaFonteMPEG2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="efe_mpeg2_")
        j = lambda n: os.path.join(cls.tmp, n)
        # o "show": imagem a 59,94 quadros/s (vira 2 campos por quadro na TV) com claroes e um bipe junto de cada um
        en = "+".join("between(n\\,%d\\,%d)" % (2 * k, 2 * k + 1) for k in FLASHES)
        midia.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x480:rate=60000/1001", "-frames:v", str(2 * N), "-vf",
                     "format=yuv420p,drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='%s'" % en,
                     "-c:v", "ffv1", j("img.mkv"))
        x = midia._som(int(N / FPS * SR) + SR, 7) * 0.5
        for k in FLASHES:
            a = int(round(k / FPS * SR))
            x[a:a + int(0.012 * SR)] = 0.9 * np.sin(2 * np.pi * 3000 * np.arange(int(0.012 * SR)) / SR)
        midia._grava_wav(j("som.wav"), np.stack([x, x * 0.9], axis=1), canais=2, bits=16)
        # a base: o show inteiro, ampliado ("1080p falso", aqui 1280x720) a 30 fps, H.264 + AAC
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("som.wav"), "-map", "0:v", "-map", "1:a", "-vf",
                     "fps=30000/1001,scale=1280:720,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                     "-g", "60", "-c:a", "aac", "-b:a", "128k", "-t", "%.6f" % (N / FPS), j("base.mkv"))
        # a TV: o trecho do meio, entrelacado de verdade (campo de cima = o quadro par), MPEG-2 com GOP aberto e
        # quadros B (como a transmissao), AC3, num MKV
        a0, a1 = int(round(R0 / FPS * SR)), int(round(R1 / FPS * SR))
        midia.ffmpeg("-i", j("img.mkv"), "-i", j("som.wav"), "-filter_complex",
                     "[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,tinterlace=mode=interleave_top,"
                     "setfield=tff,setsar=8/9[v];[1:a]atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS[a]"
                     % (2 * R0, 2 * R1, a0, a1), "-map", "[v]", "-map", "[a]", "-c:v", "mpeg2video", "-b:v", "6M",
                     "-maxrate", "9M", "-bufsize", "1835k", "-g", "15", "-bf", "2", "-flags", "+ilme+ildct",
                     "-alternate_scan", "1", "-field_order", "tt", "-c:a", "ac3", "-b:a", "192k", j("tv.mkv"))
        cls.ferr = core.achar_ferramentas()
        p = core.Projeto()
        f = core.sondar(j("base.mkv"), cls.ferr)
        core.medir_video(cls.ferr, f)
        p.definir_base(f.caminho, f)
        cls.fo = p.adicionar_fonte(j("tv.mkv"))
        cls.fo.analise = sinc.analisar(cls.ferr, p, cls.fo)
        p.refazer_sobreposicoes()
        cls.p = p
        cls.alvo = render.projeto_no_formato_da_fonte(cls.ferr, p, cls.fo.id)
        cls.saida = j("final.mkv")
        cls.log = []
        cls.res = render.gerar(cls.ferr, cls.alvo, cls.saida, msg=cls.log.append, conferir=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def j(self, nome):
        return os.path.join(self.tmp, nome)

    def test_1_fonte_mpeg2_entrelacada_por_cima(self):
        tv = core.sondar(self.j("tv.mkv"), self.ferr)
        self.assertEqual(tv.video.codec, "mpeg2video")
        self.assertTrue(tv.video.entrelacado)
        self.assertTrue([s for s in self.p.linha if s.sobreposicao == self.fo.id])

    def test_2_conferencia_passa(self):
        self.assertTrue(self.res.conferencia, "sem conferencia")
        for ok, texto in self.res.conferencia:
            self.assertTrue(ok, texto)

    def test_3_formato_da_tv(self):
        s = sonda(self.saida)
        self.assertEqual(s["codec_name"], "mpeg2video")
        self.assertEqual((s["width"], s["height"]), ("720", "480"))
        self.assertEqual(s["field_order"], "tt")
        self.assertEqual(s["r_frame_rate"], "30000/1001")
        self.assertEqual(s["sample_aspect_ratio"], "8:9")

    def test_4_quadros_da_tv_copiados_identicos(self):
        saida, tv = md5s(self.saida), md5s(self.j("tv.mkv"))
        self.assertEqual(len(tv), R1 - R0)
        pos = {}
        for i, h in enumerate(saida):
            pos.setdefault(h, i)                    # o primeiro (os claroes brancos sao todos iguais)
        iguais = sum(1 for h in tv if h in pos)
        # o que a TV cobre por cima (a analise casa em janelas: pode parar um pouco antes do fim dela); so as pontes
        # nas duas emendas (ate um GOP de 15 de cada lado) sao recodificadas
        cobre = sum(self.alvo.quadros_segmento(s) for s in self.alvo.linha if s.tipo == "base")
        self.assertGreater(cobre, 0.85 * len(tv))
        self.assertGreaterEqual(iguais, cobre - 2 * 16, "%d de %d quadros da TV identicos" % (iguais, cobre))
        # os quadros copiados vem em ordem e seguidos, como na TV
        unicos = [h for h in tv if tv.count(h) == 1 and saida.count(h) == 1]
        seguidos = [pos[h] for h in unicos]
        self.assertEqual(seguidos, sorted(seguidos))

    def test_5_som_junto_da_imagem(self):
        erros = erros_ms(self.saida)
        self.assertEqual(len(erros), len(FLASHES))
        for tc, e in erros:
            self.assertIsNotNone(e, "clarao em %.2f s sem bipe" % tc)
            self.assertLess(abs(e), 0.5 * 1000 / FPS + 1.0, "bipe %+.1f ms do clarao em %.2f s" % (e, tc))


if __name__ == "__main__":
    unittest.main()
