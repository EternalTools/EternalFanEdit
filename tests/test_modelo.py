# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""Linha do tempo do projeto (sem FFmpeg): inserir, remover, cortar, substituir, mover o ponto, salvar/abrir."""
import json
import os
import sys
import tempfile
import unittest
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import EternalFanEdit_core as core  # noqa: E402

FPS = Fraction(24000, 1001)


def projeto(n=2400):
    p = core.Projeto()
    v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=FPS, largura=1920, altura=1080, sar=Fraction(1),
                   inicio=0.0)
    a = core.Fluxo(idx=1, tipo="audio", codec="dts", idioma="eng", titulo="English", pos=0, taxa=48000, canais=6)
    a2 = core.Fluxo(idx=2, tipo="audio", codec="ac3", idioma="por", titulo="Português", pos=1, taxa=48000, canais=2)
    s = core.Fluxo(idx=3, tipo="subtitle", codec="subrip", idioma="por", pos=0)
    f = core.Filme(caminho="base.mkv", duracao=float(n / FPS), fluxos=[v, a, a2, s], n_quadros=n)
    p.base = "base.mkv"
    p.filme = f
    p.linha = [core.Segmento(tipo="base", ini=0, fim=n)]
    p.faixas = core.faixas_padrao(f)
    return p


class TestLinha(unittest.TestCase):
    def test_inserir_e_remover(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        s = p.inserir_cena(1000, fo.id, 40.0, 50.0, nome="Extra")
        self.assertEqual([x.tipo for x in p.linha], ["base", "fonte", "base"])
        self.assertEqual((p.linha[0].fim, p.linha[2].ini), (1000, 1000))
        self.assertEqual(p.quadros_segmento(s), 240)                 # 10 s a 23,976
        self.assertEqual(p.total_quadros(), 2400 + 240)
        self.assertEqual([q for q, a, b in p.emendas()], [1000, 1240])
        p.remover_segmento(s)
        self.assertEqual(len(p.linha), 1)
        self.assertEqual((p.linha[0].ini, p.linha[0].fim), (0, 2400))

    def test_mover_ponto(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        s = p.inserir_cena(1000, fo.id, 40.0, 50.0)
        self.assertTrue(p.mover_ponto(s, 3))
        self.assertEqual((p.linha[0].fim, p.linha[2].ini), (1003, 1003))
        self.assertTrue(p.mover_ponto(s, -5))
        self.assertEqual(p.linha[0].fim, 998)
        self.assertFalse(p.mover_ponto(s, -5000))

    def test_cortar(self):
        p = projeto()
        p.remover_trecho_base(500, 600)
        self.assertEqual([(s.ini, s.fim) for s in p.linha], [(0, 500), (600, 2400)])
        self.assertEqual(p.total_quadros(), 2300)
        self.assertEqual(len(p.emendas()), 1)

    def test_substituir_e_devolver(self):
        p = projeto()
        fo = p.adicionar_fonte("tv.mkv")
        s = p.substituir_trecho(800, 900, fo.id, 30.0, 36.0, nome="Alternativa")
        self.assertEqual([x.tipo for x in p.linha], ["base", "fonte", "base"])
        self.assertEqual((p.linha[0].fim, p.linha[2].ini), (800, 900))
        p.remover_segmento(s)
        self.assertEqual([(x.ini, x.fim) for x in p.linha], [(0, 2400)])

    def test_mapear_tempo(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(1000, fo.id, 40.0, 50.0)
        p.remover_trecho_base(2000, 2100)
        t_base = float(Fraction(1500) / FPS)
        self.assertAlmostEqual(float(core.mapear_tempo_base(p, t_base)), float(Fraction(1740) / FPS), places=6)
        self.assertIsNone(core.mapear_tempo_base(p, float(Fraction(2050) / FPS)))

    def test_velocidade_pal(self):
        p = projeto()
        fo = p.adicionar_fonte("pal.mkv")
        fo.analise = {"velocidade": 25 / 23.976}
        s = p.inserir_cena(1000, fo.id, 10.0, 19.6)                  # 240 quadros PAL
        self.assertEqual(p.quadros_segmento(s), 240)                 # quadro a quadro na base

    def test_salvar_abrir(self):
        p = projeto()
        fo = p.adicionar_fonte("dvd.mkv")
        fo.analise = {"velocidade": 1.0, "cenas": []}
        p.inserir_cena(1000, fo.id, 40.0, 50.0, nome="Extra")
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "p.efe")
            p.salvar(arq)
            with open(arq, encoding="utf-8") as f:
                j = json.load(f)
            self.assertEqual(j["eternalfanedit"], 1)
            q = core.Projeto.abrir(arq, core.Ferramentas())
            self.assertEqual([(s.tipo, s.ini, s.fim) for s in q.linha], [(s.tipo, s.ini, s.fim) for s in p.linha])
            self.assertEqual(q.fontes[0].analise, {"velocidade": 1.0, "cenas": []})
            self.assertEqual([x.id for x in q.faixas], [x.id for x in p.faixas])

    def test_desfazer(self):
        p = projeto()
        foto = p.foto()
        fo = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(1000, fo.id, 40.0, 50.0)
        p.restaurar(foto)
        self.assertEqual([(s.ini, s.fim) for s in p.linha], [(0, 2400)])

    def test_tempos(self):
        self.assertEqual(core.ler_tempo("1:02:03,456"), Fraction(3723456, 1000))
        self.assertEqual(core.fmt_tempo(3723.456), "1:02:03.456")
        self.assertEqual(core.fps_limpo(Fraction(23976, 1000)), Fraction(24000, 1001))


if __name__ == "__main__":
    unittest.main()


def analise_por_cima(base_ini, fonte_ini, fonte_fim, desloc, r=1.0, cenas=()):
    """Analise de mentira: um trecho da fonte casado com a base (base = r * fonte + desloc)."""
    return {"velocidade": r, "fonte_duracao": fonte_fim + 1.0, "cenas": list(cenas),
            "trechos": [{"fonte_ini": fonte_ini, "fonte_fim": fonte_fim, "base_ini": base_ini, "desloc": desloc}]}


class TestPorCima(unittest.TestCase):
    """Fonte "por cima": onde casa com a base, a imagem dela aparece; a duracao da saida nao muda."""

    def test_cobre_e_devolve(self):
        p = projeto()                                             # 2400 quadros = 100,1 s
        fo = p.adicionar_fonte("remux.mkv")
        fo.analise = analise_por_cima(base_ini=20.0, fonte_ini=0.0, fonte_fim=50.0, desloc=20.0)
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        self.assertEqual([s.tipo for s in p.linha], ["base", "fonte", "base"])
        meio = p.linha[1]
        self.assertEqual(meio.sobreposicao, fo.id)
        self.assertEqual(p.total_quadros(), 2400)                 # a mesma duracao
        q0, q1 = meio.substitui
        self.assertEqual(p.quadros_segmento(meio), q1 - q0)       # ocupa exatamente os quadros que cobre
        # o tempo da fonte no comeco do pedaco e o da base menos o deslocamento
        self.assertAlmostEqual(meio.ini, float(p.tempo_base(q0)) - 20.0, places=6)
        # legendas/capitulos e as faixas das fontes atravessam o pedaco por cima (mesmo tempo da base)
        self.assertAlmostEqual(float(core.mapear_tempo_base(p, 40.0)), 40.0, places=3)
        fo.sobrepor = False
        p.refazer_sobreposicoes()
        self.assertEqual([(s.tipo, s.ini, s.fim) for s in p.linha], [("base", 0, 2400)])

    def test_prioridade_da_fonte_1(self):
        p = projeto()
        f1 = p.adicionar_fonte("um.mkv")
        f2 = p.adicionar_fonte("dois.mkv")
        f1.analise = analise_por_cima(base_ini=30.0, fonte_ini=0.0, fonte_fim=20.0, desloc=30.0)   # 30..50 s
        f2.analise = analise_por_cima(base_ini=20.0, fonte_ini=0.0, fonte_fim=50.0, desloc=20.0)   # 20..70 s
        f1.sobrepor = False                                       # so a 2 primeiro
        p.refazer_sobreposicoes()
        self.assertEqual([(s.fonte if s.tipo == "fonte" else "base") for s in p.linha], ["base", f2.id, "base"])
        f1.sobrepor = True                                        # ligada depois, mas e a Fonte 1: fica em cima
        p.refazer_sobreposicoes()
        quem = [(s.fonte if s.tipo == "fonte" else "base") for s in p.linha]
        self.assertEqual(quem, ["base", f2.id, f1.id, f2.id, "base"])
        self.assertEqual(p.total_quadros(), 2400)

    def test_cena_e_corte_continuam(self):
        p = projeto()
        fo = p.adicionar_fonte("remux.mkv")
        dvd = p.adicionar_fonte("dvd.mkv")
        p.inserir_cena(1200, dvd.id, 10.0, 15.0, nome="Extra")  # uma cena inserida no meio
        fo.analise = analise_por_cima(base_ini=20.0, fonte_ini=0.0, fonte_fim=60.0, desloc=20.0)
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        tipos = [(s.tipo, s.fonte == dvd.id, bool(s.sobreposicao)) for s in p.linha]
        self.assertEqual(tipos, [("base", False, False), ("fonte", False, True), ("fonte", True, False),
                                 ("fonte", False, True), ("base", False, False)])
        self.assertEqual(p.total_quadros(), 2400 + 120)

    def test_desfazer_lembra_por_cima(self):
        p = projeto()
        fo = p.adicionar_fonte("remux.mkv", por_cima=False)
        fo.analise = analise_por_cima(base_ini=20.0, fonte_ini=0.0, fonte_fim=50.0, desloc=20.0)
        antes = p.foto()
        fo.sobrepor = True
        p.refazer_sobreposicoes()
        depois = p.foto()
        p.restaurar(antes)
        self.assertFalse(fo.sobrepor)
        self.assertEqual(len(p.linha), 1)
        p.restaurar(depois)
        self.assertTrue(fo.sobrepor)
        self.assertTrue(p.sobrepoe(fo.id))
        # salvar/abrir guarda a fonte por cima e os pedacos
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "x.efe")
            p.salvar(arq)
            with open(arq, encoding="utf-8") as f:
                dados = json.load(f)
            self.assertTrue(dados["fontes"][0]["sobrepor"])
            self.assertTrue(any(s.get("sobreposicao") == fo.id for s in dados["linha"]))


class TestPorCimaPorPadrao(unittest.TestCase):
    """Desde a 1.2.1 a fonte nova ja fica por cima: depois da analise, ela substitui a base onde casar."""

    def test_fonte_nova_substitui_depois_da_analise(self):
        p = projeto()
        fo = p.adicionar_fonte("remux.mkv")
        self.assertTrue(fo.sobrepor)
        p.refazer_sobreposicoes()                                 # sem analise: nada muda
        self.assertEqual(len(p.linha), 1)
        fo.analise = analise_por_cima(base_ini=20.0, fonte_ini=0.0, fonte_fim=50.0, desloc=20.0)
        p.refazer_sobreposicoes()                                 # o que a janela faz quando a analise termina
        self.assertEqual([(s.tipo, bool(s.sobreposicao)) for s in p.linha],
                         [("base", False), ("fonte", True), ("base", False)])
        self.assertEqual(p.total_quadros(), 2400)

    def test_projeto_antigo(self):
        """Projeto de antes da 1.2.1: a fonte com cenas escolhidas fica como estava; as outras ficam por cima."""
        p = projeto()
        com_cena = p.adicionar_fonte("dvd.mkv", por_cima=False)
        p.adicionar_fonte("remux.mkv", por_cima=False)              # sem cenas: no projeto antigo vira por cima
        p.inserir_cena(1200, com_cena.id, 10.0, 15.0, nome="Extra")
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "x.efe")
            p.salvar(arq)
            with open(arq, encoding="utf-8") as f:
                dados = json.load(f)
            for versao, esperado in (("1.1", [False, True]), ("1.2", [False, True]), ("1.2.1", [False, False])):
                dados["versao"] = versao
                if versao == "1.1":
                    for x in dados["fontes"]:
                        x.pop("sobrepor", None)                   # a 1.1 nem tinha a chave
                with open(arq, "w", encoding="utf-8") as f:
                    json.dump(dados, f)
                q = core.Projeto.abrir(arq, None)
                self.assertEqual([fo.sobrepor for fo in q.fontes], esperado, versao)
        self.assertEqual(core.versao_tupla("1.2.1"), (1, 2, 1))
        self.assertLess(core.versao_tupla("1.2"), (1, 2, 1))
        self.assertEqual(core.versao_tupla(None), (0,))


class TestTelaAmpliada(unittest.TestCase):
    """Visor/previa: a mesma montagem numa tela maior que a da base (fonte 720p por cima de uma base 240p)."""

    def test_mesmo_enquadramento_com_mais_pontos(self):
        import EternalFanEdit_imagem as imagem
        base = core.Fluxo(idx=0, tipo="video", codec="h264", largura=426, altura=240, sar=Fraction(1),
                          pix_fmt="yuv420p")
        fonte = core.Fluxo(idx=0, tipo="video", codec="h264", largura=1280, altura=720, sar=Fraction(1),
                           pix_fmt="yuv420p", cor_matriz="bt709")
        t = {"ex": 0.3327, "ey": 0.333, "tx": -0.31, "ty": -4.0}
        ba = [0, 10, 426, 220]
        t2, b2, ba2 = imagem.tela_ampliada(t, base, ba, 960 / 426.0)
        self.assertEqual((b2.largura, b2.altura), (960, 540))
        kx, ky = 960 / 426.0, 540 / 240.0
        self.assertAlmostEqual(t2["ex"], t["ex"] * kx)
        self.assertAlmostEqual(t2["ty"], t["ty"] * ky)
        self.assertEqual(ba2, [0, 22, 960, 495])
        self.assertEqual(b2.cor_matriz, "bt601")       # a cor que a base de 240 linhas teria (nao a de 540)
        self.assertEqual((base.largura, base.altura), (426, 240))     # a base nao muda
        # o filtro monta na tela grande: a fonte escalada ~1:1, a tela com o tamanho do visor
        f = imagem.filtro_enquadramento(t2, fonte, b2, ba2, flags="bicubic")
        self.assertIn("scale=w=960:h=539:", f)           # 1280x720 x 0,333 x 2,25: quase 1:1
        self.assertIn("pad=960:540", f)
        # visor menor que a base, ou do mesmo tamanho: nada muda
        self.assertIs(imagem.tela_ampliada(t, base, ba, 0.9)[1], base)
        self.assertIsNone(imagem.tamanho_tela(base, 1.02))
