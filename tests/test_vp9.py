# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Base VP9 (1.4: os videos antigos do YouTube e os WebM, VP9 + Opus + capa; ex.: o show do 'Til Tuesday em NYC):

  * leitura dos quadros de um pacote VP9 (superquadros com o alt-ref oculto; o quadro-chave exibido = o "IDR");
  * parametros dos blocos (libvpx-vp9: -lossless 1 no modo sem perda; CRF nas bases grandes);
  * ponta a ponta: base VP9 (com superquadros, como as do YouTube) + Opus + capa JPEG, com um "remux" H.264 por
    cima: a conferencia passa, todo quadro fora da cena sai identico ao da base e cada quadro-chave da saida e um
    recomeco limpo.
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
import EternalFanEdit_sinc as sinc  # noqa: E402
from tests import midia  # noqa: E402

PASTA = os.environ.get("ETERNALFANEDIT_MIDIA") or os.path.join(os.path.dirname(AQUI), "midia_teste")
INICIO, DURACAO = 10.0, 35.0                    # o "remux" e o trecho 10 s -> 45 s da base


def quadro_vp9(chave, mostra=True, n=40):
    """Um quadro VP9 perfil 0 (so o comeco do cabecalho importa)."""
    if chave:
        # frame_marker 10, perfil 00, show_existing 0, frame_type 0, show_frame, error_res 0 | sync 49 83 42
        b0 = 0b10000000 | (0b10 if mostra else 0)
        return bytes([b0, 0x49, 0x83, 0x42]) + bytes(n)
    return bytes([0b10000100 | (0b10 if mostra else 0)]) + bytes(n)     # frame_type 1 (INTER)


def superquadro(*quadros, mag=2):
    marca = 0xC0 | ((mag - 1) << 3) | (len(quadros) - 1)
    idx = bytes([marca]) + b"".join(len(q).to_bytes(mag, "little") for q in quadros) + bytes([marca])
    return b"".join(quadros) + idx


MOSTRA_VP9 = bytes([0b10001000])                    # show_existing_frame 1 (+ indice 0)


class TestQuadrosVP9(unittest.TestCase):
    def test_quadro_chave_e_idr(self):
        tipos = core.tipos_vp9(quadro_vp9(True))
        self.assertEqual(tipos, ["chave"])
        self.assertTrue(core.eh_idr(tipos, "vp9"))
        self.assertTrue(core.tem_parametros(tipos, "vp9"))

    def test_superquadro_com_alt_ref_oculto(self):
        tipos = core.tipos_vp9(superquadro(quadro_vp9(False, mostra=False), quadro_vp9(False)))
        self.assertEqual(tipos, ["quadro", "quadro"])
        self.assertFalse(core.eh_idr(tipos, "vp9"))
        self.assertEqual(core.tipos_vp9(MOSTRA_VP9), ["mostra"])
        self.assertEqual(core.tipos_vp9(quadro_vp9(True, mostra=False)), ["chave_oculta"])
        self.assertFalse(core.eh_idr(["chave_oculta"], "vp9"))
        self.assertEqual(core.tipos_vp9(superquadro(quadro_vp9(True), quadro_vp9(False, n=300), mag=3)),
                         ["chave", "quadro"])

    def test_pacote_que_nao_e_vp9_e_recusado(self):
        self.assertIsNone(core.tipos_vp9(b""))
        self.assertIsNone(core.tipos_vp9(bytes([0x40]) + bytes(10)))                 # frame_marker errado
        self.assertIsNone(core.tipos_vp9(bytes([0x80, 1, 2, 3]) + bytes(10)))        # chave sem sincronia
        ruim = bytearray(superquadro(quadro_vp9(False), quadro_vp9(False)))
        ruim[-2] = 0xFF                                                              # tamanho que nao fecha
        self.assertIsNone(core.tipos_vp9(bytes(ruim)))

    def test_tipos_nal_le_o_pacote_no_arquivo(self):
        tmp = tempfile.mkdtemp(prefix="efe_vp9_")
        try:
            arq = os.path.join(tmp, "x.webm")
            dados = superquadro(quadro_vp9(False, mostra=False), quadro_vp9(False))
            with open(arq, "wb") as f:
                f.write(b"\x00" * 10 + b"\x81\x00\x00\x80" + dados + b"\x00" * 8)
            p = core.Pacote(fluxo=0, pts=0, dts=0, dur=1, chave=False, tamanho=len(dados), pos=10)
            self.assertEqual(core.tipos_nal(arq, p, "vp9", "matroska,webm"), ["quadro", "quadro"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def projeto(codec="vp9", pix_fmt="yuv420p", tamanho=12 * 1024 ** 2):
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec=codec, fps=Fraction(30000, 1001), largura=658, altura=480,
                   sar=Fraction(1), inicio=0.0, pix_fmt=pix_fmt, cor_primarias="bt709", cor_transferencia="bt709",
                   cor_matriz="bt709", cor_faixa="tv")
    p.filme = core.Filme(caminho="nao_existe.mkv", duracao=185.0, fluxos=[v], n_quadros=5561, tamanho=tamanho)
    p.base = p.filme.caminho
    p.linha = [core.Segmento(tipo="base", ini=0, fim=5561)]
    return p


def valor(args, opcao):
    return args[args.index(opcao) + 1]


class TestParametrosVP9(unittest.TestCase):
    def test_sem_perda_e_lossless(self):
        p = projeto()
        cod, args = render.parametros_codificador(p)
        self.assertEqual(cod, "libvpx-vp9")
        self.assertEqual(valor(args, "-c:v"), "libvpx-vp9")
        self.assertEqual(valor(args, "-lossless"), "1")
        self.assertEqual(valor(args, "-deadline"), "realtime")
        self.assertEqual(valor(args, "-pix_fmt"), "yuv420p")
        self.assertEqual(valor(args, "-colorspace"), "bt709")
        self.assertNotIn("-crf", args)
        self.assertTrue(render.sem_perda_exato(p))
        self.assertIn("VP9 lossless", render.texto_qualidade(p))
        self.assertEqual(render.bsf_parametros("vp9"), "")

    def test_minima_e_crf(self):
        p = projeto()
        p.opcoes["qualidade"] = "minima"
        cod, args = render.parametros_codificador(p)
        self.assertEqual(valor(args, "-crf"), "4")
        self.assertEqual(valor(args, "-deadline"), "good")
        self.assertNotIn("-lossless", args)
        grande = projeto(tamanho=render.LIMITE_CRF + 1)
        cod, args = render.parametros_codificador(grande)
        self.assertEqual(valor(args, "-crf"), str(render.crf_av1(14)))
        self.assertEqual(valor(args, "-b:v"), "0")
        self.assertIn("VP9 CRF", render.texto_qualidade(grande))

    def test_vp9_agora_e_aceito(self):
        sem = core.Ferramentas(ffmpeg="nao_existe", ffprobe="nao_existe")
        self.assertIsNone(core.codificador_da_base(sem, "vp9"))
        self.assertIsNotNone(core.codificador_da_base(sem, "vc1"))


def tem_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def da_para_vp9():
    if not tem_ffmpeg():
        return False
    f = core.achar_ferramentas()
    return core.tem_codificador(f, "libvpx-vp9") and core.tem_codificador(f, "libx264")


def md5_quadros(arq):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


@unittest.skipUnless(da_para_vp9(), "precisa do FFmpeg com libvpx-vp9 e libx264")
class TestBaseVP9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        midia.gerar(PASTA)
        cls.tmp = tempfile.mkdtemp(prefix="efe_vp9_")
        j = lambda n: os.path.join(cls.tmp, n)
        # capa JPEG (no MKV ela vira uma faixa de "video" attached_pic, como a dos clipes do yt-dlp)
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:d=0.04", "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2", j("capa.jpg")],
                       check=True)
        # base VP9 como as do YouTube: duas passadas (so assim o libvpx usa o alt-ref oculto -> superquadros),
        # quadro-chave a cada ~5 s, Opus, capa
        cls.base = j("show_vp9.mkv")
        vp9 = ["-map", "0:v:0", "-vf", "scale=480:360", "-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "5",
               "-row-mt", "1", "-crf", "36", "-b:v", "0", "-g", "120", "-auto-alt-ref", "1", "-lag-in-frames", "16",
               "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
               "-passlogfile", j("passadas")]
        entrada = ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", os.path.join(PASTA, "base.mkv")]
        subprocess.run(entrada + vp9 + ["-pass", "1", "-an", "-f", "null", "-"], check=True)
        subprocess.run(entrada + vp9 + ["-pass", "2", "-map", "0:a:1", "-c:a", "libopus", "-b:a", "128k",
                                        "-attach", j("capa.jpg"), "-metadata:s:t:0", "mimetype=image/jpeg",
                                        "-metadata:s:t:0", "filename=cover.jpg", cls.base], check=True)
        cls.remux = j("remux.mkv")
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-ss", str(INICIO), "-t", str(DURACAO), "-i",
                        os.path.join(PASTA, "base.mkv"), "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=1280:720",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", "48", "-c:a", "aac", "-b:a",
                        "192k", cls.remux], check=True)
        cls.ferr = core.achar_ferramentas()
        p = core.Projeto()
        f = core.sondar(cls.base, cls.ferr)
        core.medir_video(cls.ferr, f)
        p.definir_base(f.caminho, f)
        cls.fo = p.adicionar_fonte(cls.remux)
        cls.fo.analise = sinc.analisar(cls.ferr, p, cls.fo)
        p.refazer_sobreposicoes()
        cls.p = p
        cls.saida = j("saida.mkv")
        cls.res = render.gerar(cls.ferr, p, cls.saida, conferir=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_base_e_vp9_com_capa(self):
        f = core.sondar(self.base, self.ferr)
        self.assertEqual(f.video.codec, "vp9")
        self.assertIsNone(core.codificador_da_base(self.ferr, "vp9"))
        self.assertTrue(any(x.capa() for x in f.fluxos))
        pk = core.ler_pacotes(self.ferr, self.base, fluxo=f.video.idx)[f.video.idx]
        qs = core.quadros_de_pacotes(pk, self.base, "vp9", f.formato)
        chaves = [q for q in qs if q.chave]
        self.assertGreaterEqual(len(chaves), 5)
        self.assertTrue(all(q.idr and q.iniciais == 0 for q in chaves))
        lidos = [core.tipos_nal(self.base, p, "vp9", f.formato) for p in pk]
        self.assertTrue(all(lidos))                      # todo pacote lido
        self.assertTrue(any(len(t) > 1 for t in lidos))  # tem superquadros (alt-ref), como os do YouTube

    def test_2_conferencia_passa(self):
        self.assertTrue(self.res.conferencia)
        falhas = [t for ok, t in self.res.conferencia if not ok]
        self.assertEqual(falhas, [])
        textos = " ".join(t for ok, t in self.res.conferencia)
        self.assertIn("idênticos à base", textos)
        self.assertIn("sem perda", textos)

    def test_3_fora_da_cena_tudo_identico(self):
        seg = next(s for s in self.p.linha if s.tipo == "fonte")
        a, b = seg.substitui
        base, saida = md5_quadros(self.base), md5_quadros(self.saida)
        self.assertEqual(len(base), len(saida))
        fora = [i for i in range(len(base)) if not a <= i < b]
        self.assertEqual(sum(base[i] != saida[i] for i in fora), 0)
        self.assertGreater(sum(base[i] != saida[i] for i in range(a, b)), (b - a) // 2)

    def test_4_cada_quadro_chave_e_recomeco(self):
        f = core.sondar(self.saida, self.ferr)
        self.assertEqual(f.video.codec, "vp9")
        pk = core.ler_pacotes(self.ferr, self.saida, fluxo=f.video.idx)[f.video.idx]
        chaves = [p for p in pk if p.chave]
        self.assertGreaterEqual(len(chaves), 5)
        for p in chaves:
            self.assertTrue(core.eh_idr(core.tipos_nal(self.saida, p, "vp9", f.formato), "vp9"), p.pts)

    def test_5_capa_volta_igual(self):
        f = core.sondar(self.saida, self.ferr)
        capas = [x for x in f.fluxos if x.capa()]
        self.assertEqual(len(capas), 1)
        self.assertEqual(capas[0].nome_anexo, "cover.jpg")
        extraida = os.path.join(self.tmp, "capa_saida.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", self.saida, "-map", "0:%d" % capas[0].idx, "-c", "copy",
                        "-frames:v", "1", "-f", "image2", "-update", "1", extraida], check=True)
        with open(extraida, "rb") as a, open(os.path.join(self.tmp, "capa.jpg"), "rb") as b:
            self.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
