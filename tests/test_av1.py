# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Base AV1 (1.3.2: os clipes baixados do YouTube, AV1 + Opus + capa):

  * leitura das OBUs de um pacote AV1 (o cabecalho de sequencia e o quadro-chave exibido = o "IDR" do AV1);
  * parametros dos blocos (libaom-av1: lossless=1 no modo sem perda; CRF nas bases grandes);
  * o -enc_time_base que este FFmpeg aceita (o FFmpeg master recusa o antigo -1);
  * ponta a ponta: base AV1 (com quadros ocultos e show_existing_frame, como os do YouTube) + Opus + capa JPEG, com
    um "remux" H.264 por cima: a conferencia passa, todo quadro fora da cena sai identico ao da base, cada quadro-
    chave da saida traz o cabecalho de sequencia e a capa volta byte a byte.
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


def obu(tipo, carga, tamanho=True, ext=None):
    """Uma OBU no formato do MKV (com o tamanho em leb128)."""
    h = (tipo << 3) | (0x04 if ext is not None else 0) | (0x02 if tamanho else 0)
    d = bytes([h]) + (bytes([ext]) if ext is not None else b"")
    if tamanho:
        n, leb = len(carga), b""
        while True:
            b = n & 0x7F
            n >>= 7
            leb += bytes([b | (0x80 if n else 0)])
            if not n:
                break
        d += leb
    return d + carga


SEQ = obu(1, bytes(14))
CHAVE = obu(6, bytes([0x10]) + bytes(40))           # show_existing 0, frame_type 0 (KEY), show_frame 1
INTER = obu(6, bytes([0x30]) + bytes(300))          # frame_type 1 (INTER), show_frame 1
MOSTRA = obu(3, bytes([0x80]))                      # show_existing_frame 1


class TestObus(unittest.TestCase):
    def test_quadro_chave_com_cabecalho_e_idr(self):
        tipos = core.tipos_av1(core.obus_av1(SEQ + CHAVE))
        self.assertEqual(tipos, ["seq", "chave"])
        self.assertTrue(core.eh_idr(tipos, "av1"))
        self.assertTrue(core.tem_parametros(tipos, "av1"))

    def test_chave_sem_cabecalho_nao_e_idr(self):
        tipos = core.tipos_av1(core.obus_av1(CHAVE))
        self.assertEqual(tipos, ["chave"])
        self.assertFalse(core.eh_idr(tipos, "av1"))      # so volta se passar no pre-teste

    def test_outros_quadros(self):
        self.assertEqual(core.tipos_av1(core.obus_av1(INTER)), ["quadro"])
        self.assertEqual(core.tipos_av1(core.obus_av1(MOSTRA)), ["mostra"])
        oculta = obu(6, bytes([0x00]) + bytes(10))       # quadro-chave nao exibido (vai ser mostrado depois)
        self.assertEqual(core.tipos_av1(core.obus_av1(SEQ + oculta + MOSTRA)), ["seq", "chave_oculta", "mostra"])
        self.assertFalse(core.eh_idr(["seq", "chave_oculta", "mostra"], "av1"))

    def test_tamanho_grande_extensao_e_ultima_sem_tamanho(self):
        grande = obu(6, bytes([0x30]) + bytes(70000), ext=0x08)   # leb128 de 3 bytes + byte de extensao
        self.assertEqual(core.tipos_av1(core.obus_av1(SEQ + grande)), ["seq", "quadro"])
        self.assertEqual(core.tipos_av1(core.obus_av1(SEQ + obu(6, bytes([0x10, 1, 2]), tamanho=False))),
                         ["seq", "chave"])

    def test_pacote_que_nao_fecha_e_recusado(self):
        self.assertIsNone(core.obus_av1(SEQ + CHAVE[:-3]))      # tamanho maior que o que sobrou
        self.assertIsNone(core.obus_av1(bytes([0x80]) + SEQ))   # bit proibido
        self.assertIsNone(core.obus_av1(b""))

    def test_tipos_nal_le_o_pacote_no_arquivo(self):
        tmp = tempfile.mkdtemp(prefix="efe_obu_")
        try:
            arq = os.path.join(tmp, "x.mkv")
            dados = SEQ + CHAVE
            with open(arq, "wb") as f:
                f.write(b"\x00" * 10 + b"\x81\x00\x00\x80" + dados + b"\x00" * 8)   # faixa 1, tempo 0, marcas
            p = core.Pacote(fluxo=0, pts=0, dts=0, dur=1, chave=True, tamanho=len(dados), pos=10)
            self.assertEqual(core.tipos_nal(arq, p, "av1", "matroska,webm"), ["seq", "chave"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def projeto(codec="av1", pix_fmt="yuv420p", tamanho=12 * 1024 ** 2):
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


class TestParametrosAV1(unittest.TestCase):
    def test_sem_perda_e_lossless(self):
        p = projeto()
        cod, args = render.parametros_codificador(p)
        self.assertEqual(cod, "libaom-av1")
        self.assertEqual(valor(args, "-c:v"), "libaom-av1")
        self.assertIn("lossless=1", valor(args, "-aom-params"))
        self.assertEqual(valor(args, "-usage"), "realtime")
        self.assertEqual(valor(args, "-pix_fmt"), "yuv420p")
        self.assertEqual(valor(args, "-colorspace"), "bt709")
        self.assertNotIn("-crf", args)
        self.assertTrue(render.sem_perda_exato(p))
        self.assertIn("AV1 lossless", render.texto_qualidade(p))
        self.assertEqual(render.bsf_parametros("av1"), "")     # o cabecalho ja vem nos quadros-chave

    def test_dez_bits(self):
        cod, args = render.parametros_codificador(projeto(pix_fmt="yuv420p10le"))
        self.assertEqual(valor(args, "-pix_fmt"), "yuv420p10le")

    def test_minima_e_crf(self):
        p = projeto()
        p.opcoes["qualidade"] = "minima"
        cod, args = render.parametros_codificador(p)
        self.assertEqual(valor(args, "-crf"), "4")
        self.assertNotIn("-aom-params", args)
        grande = projeto(tamanho=render.LIMITE_CRF + 1)
        cod, args = render.parametros_codificador(grande)
        self.assertEqual(valor(args, "-crf"), str(render.crf_av1(14)))
        self.assertEqual(valor(args, "-b:v"), "0")
        self.assertIn("AV1 CRF", render.texto_qualidade(grande))

    def test_codec_que_nao_da(self):
        self.assertIsNotNone(core.codificador_da_base(core.Ferramentas(ffmpeg="nao_existe", ffprobe="nao_existe"),
                                                      "vc1"))
        self.assertIsNone(core.codificador_da_base(core.Ferramentas(ffmpeg="nao_existe", ffprobe="nao_existe"),
                                                   "av1"))


def tem_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@unittest.skipUnless(tem_ffmpeg(), "precisa do FFmpeg")
class TestBaseDeTempo(unittest.TestCase):
    def test_opcao_que_este_ffmpeg_aceita(self):
        ferr = core.achar_ferramentas()
        p = subprocess.run([ferr.ffmpeg, "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "testsrc2=d=0.2",
                            "-c:v", "rawvideo", "-enc_time_base", core.tb_demux(ferr), "-f", "framemd5", "-"],
                           capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))


def da_para_av1():
    if not tem_ffmpeg():
        return False
    f = core.achar_ferramentas()
    return core.tem_codificador(f, "libaom-av1") and core.decodifica_av1(f) and core.tem_codificador(f, "libx264")


def md5_quadros(arq):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


@unittest.skipUnless(da_para_av1(), "precisa do FFmpeg com libaom-av1, um decodificador AV1 e libx264")
class TestBaseAV1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        midia.gerar(PASTA)
        cls.tmp = tempfile.mkdtemp(prefix="efe_av1_")
        j = lambda n: os.path.join(cls.tmp, n)
        # capa JPEG (no MKV ela vira uma faixa de "video" attached_pic, como a dos clipes do yt-dlp)
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:d=0.04", "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2", j("capa.jpg")],
                       check=True)
        # base AV1 como as do YouTube: modo "good" (quadros ocultos + show_existing_frame), quadro-chave a cada ~5 s,
        # Opus, capa
        cls.base = j("clipe_av1.mkv")
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", os.path.join(PASTA, "base.mkv"),
                        "-map", "0:v:0", "-map", "0:a:1", "-c:v", "libaom-av1", "-cpu-used", "8", "-row-mt", "1",
                        "-crf", "40", "-b:v", "0", "-g", "120", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "libopus", "-b:a", "128k",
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

    def test_1_base_e_av1_com_capa(self):
        f = core.sondar(self.base, self.ferr)
        self.assertEqual(f.video.codec, "av1")
        self.assertIsNone(core.codificador_da_base(self.ferr, "av1"))
        self.assertTrue(any(x.capa() for x in f.fluxos))
        # quadros-chave da base: o leitor de OBUs os reconhece como pontos de volta (cabecalho + chave exibida)
        pk = core.ler_pacotes(self.ferr, self.base, fluxo=f.video.idx)[f.video.idx]
        qs = core.quadros_de_pacotes(pk, self.base, "av1", f.formato)
        chaves = [q for q in qs if q.chave]
        self.assertGreaterEqual(len(chaves), 5)
        self.assertTrue(all(q.idr and q.iniciais == 0 for q in chaves))
        tipos = [t for p in pk[:120] for t in (core.tipos_nal(self.base, p, "av1", f.formato) or [])]
        self.assertIn("mostra", tipos)                   # tem show_existing_frame, como os do YouTube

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

    def test_4_cada_quadro_chave_com_cabecalho(self):
        f = core.sondar(self.saida, self.ferr)
        self.assertEqual(f.video.codec, "av1")
        pk = core.ler_pacotes(self.ferr, self.saida, fluxo=f.video.idx)[f.video.idx]
        chaves = [p for p in pk if p.chave]
        self.assertGreaterEqual(len(chaves), 5)
        for p in chaves:
            self.assertTrue(core.eh_idr(core.tipos_nal(self.saida, p, "av1", f.formato), "av1"), p.pts)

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
