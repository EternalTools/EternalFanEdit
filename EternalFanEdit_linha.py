# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalFanEdit_linha.py - a linha do tempo, no estilo dos editores de video (como o Movavi):

  * regua com o tempo e a agulha;
  * "Cenas encontradas": etiquetas das cenas que as fontes tem e a base nao (duplo clique poe/tira do filme);
  * uma faixa para cada FONTE, mostrando onde ela se encaixa na base, ao vivo enquanto a analise anda;
  * a faixa de VIDEO da saida com miniaturas dos quadros (base e cenas inseridas) e as emendas;
  * uma faixa para cada AUDIO da saida com o desenho do som.

As miniaturas sao tiradas dos quadros-chave (rapido, em segundo plano, com tone mapping numa base HDR) e o desenho do
som vem da mesma leitura que a analise faz (uma passada so pelo arquivo). Nada aqui muda o projeto: a janela
(EternalFanEdit_gui.py) recebe os sinais e faz as mudancas.
"""
import bisect
import collections
import math
import os
import threading

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QMenu, QWidget

import EternalFanEdit_core as core
import EternalFanEdit_imagem as imagem
import EternalFanEdit_render as render
import EternalFanEdit_sinc as sinc
from EternalFanEdit_idioma import VIRGULA, _t

# ----------------------------------------------------------------- cores
COR_FUNDO = QColor(21, 22, 27)
COR_TRILHA = QColor(28, 29, 36)
COR_TRILHA_ALT = QColor(31, 32, 40)
COR_CABECA = QColor(35, 36, 45)
COR_REGUA = QColor(31, 32, 40)
COR_TEXTO = QColor(218, 220, 228)
COR_TEXTO2 = QColor(140, 143, 158)
COR_BASE = QColor(78, 128, 214)          # borda dos pedacos da base
COR_BASE_FUNDO = QColor(27, 38, 58)
COR_ONDA = QColor(56, 200, 170)          # som da base (verde-agua)
COR_ONDA_FUNDO = QColor(24, 60, 55)
COR_SEL = QColor(255, 210, 60)
COR_AGULHA = QColor(242, 66, 66)
COR_MARCA = QColor(255, 90, 90)


def _hms(t, casas=0):
    t = max(0.0, float(t))
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    if casas:
        return "%d:%02d:%0*.*f" % (h, m, 3 + casas, casas, s)
    return "%d:%02d:%02d" % (h, m, int(s))


def _duracao_curta(s):
    s = float(s)
    if s < 60:
        return ("%.1f s" % s).replace(".", VIRGULA)
    m, s = divmod(int(round(s)), 60)
    return "%d min %02d s" % (m, s)


# ----------------------------------------------------------------- icones desenhados (iguais em qualquer sistema)
_ICONES = {}


def icone(nome, tam=20, cor=None):
    """Icone simples desenhado com linhas (desfazer, refazer, lixeira, tesoura, ...)."""
    cor = cor or QColor(222, 224, 232)
    chave = (nome, tam, cor.rgba())
    if chave not in _ICONES:
        _ICONES[chave] = _desenhar_icone(nome, tam, cor)
    return _ICONES[chave]


def _desenhar_icone(nome, tam, cor):
    pm = QPixmap(tam * 2, tam * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(tam * 2 / 20.0, tam * 2 / 20.0)
    caneta = QPen(cor, 1.6)
    caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
    caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(caneta)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def linha(*pts):
        for a, b in zip(pts, pts[1:]):
            p.drawLine(QPointF(*a), QPointF(*b))

    if nome in ("desfazer", "refazer"):
        if nome == "refazer":
            p.translate(20, 0)
            p.scale(-1, 1)
        c = QPainterPath(QPointF(15.5, 15.5))
        c.cubicTo(QPointF(16, 9.5), QPointF(12, 7.5), QPointF(5, 7.5))
        p.drawPath(c)
        linha((8, 4.5), (5, 7.5), (8, 10.5))
    elif nome == "lixeira":
        linha((3.5, 5.5), (16.5, 5.5))
        linha((8, 5.5), (8, 3.5), (12, 3.5), (12, 5.5))
        c = QPainterPath(QPointF(5, 5.5))
        c.lineTo(6, 16.5)
        c.lineTo(14, 16.5)
        c.lineTo(15, 5.5)
        p.drawPath(c)
        linha((8.5, 8.5), (8.5, 13.5))
        linha((11.5, 8.5), (11.5, 13.5))
    elif nome == "tesoura":
        p.drawEllipse(QPointF(6, 14.5), 2.6, 2.6)
        p.drawEllipse(QPointF(14, 14.5), 2.6, 2.6)
        linha((7.6, 12.4), (14.5, 3))
        linha((12.4, 12.4), (5.5, 3))
    elif nome == "marca_i":
        linha((11, 3.5), (6.5, 3.5), (6.5, 16.5), (11, 16.5))
        linha((10, 10), (15.5, 10))
        linha((13, 7.5), (15.5, 10), (13, 12.5))
    elif nome == "marca_o":
        linha((9, 3.5), (13.5, 3.5), (13.5, 16.5), (9, 16.5))
        linha((4.5, 10), (10, 10))
        linha((7.5, 7.5), (10, 10), (7.5, 12.5))
    elif nome == "inserir":
        p.drawRoundedRect(QRectF(2.5, 5, 15, 10), 2, 2)
        linha((10, 7.5), (10, 12.5))
        linha((7.5, 10), (12.5, 10))
    elif nome == "ordem":
        # 1.9: dois blocos trocando de lugar (seta para cima e para baixo)
        p.drawRoundedRect(QRectF(2.5, 3, 8, 5.5), 1.2, 1.2)
        p.drawRoundedRect(QRectF(2.5, 11.5, 8, 5.5), 1.2, 1.2)
        linha((14.5, 16), (14.5, 4))
        linha((12.5, 6), (14.5, 4), (16.5, 6))
        linha((12.5, 14), (14.5, 16), (16.5, 14))
    elif nome in ("zoom_mais", "zoom_menos"):
        p.drawEllipse(QPointF(8.5, 8.5), 5, 5)
        linha((12.2, 12.2), (16.5, 16.5))
        linha((6.3, 8.5), (10.7, 8.5))
        if nome == "zoom_mais":
            linha((8.5, 6.3), (8.5, 10.7))
    elif nome == "ver_tudo":
        linha((2.5, 5), (2.5, 15))
        linha((17.5, 5), (17.5, 15))
        linha((5, 10), (15, 10))
        linha((7.5, 7.5), (5, 10), (7.5, 12.5))
        linha((12.5, 7.5), (15, 10), (12.5, 12.5))
    elif nome == "filme":
        p.drawRoundedRect(QRectF(2.5, 4.5, 15, 11), 1.5, 1.5)
        for x in (5, 8.3, 11.7, 15):
            p.drawPoint(QPointF(x, 6.6))
            p.drawPoint(QPointF(x, 13.4))
    elif nome == "som":
        c = QPainterPath(QPointF(3, 8))
        for pt in ((6, 8), (10, 4.5), (10, 15.5), (6, 12), (3, 12)):
            c.lineTo(*pt)
        c.closeSubpath()
        p.drawPath(c)
        p.drawArc(QRectF(9.5, 6.5, 6, 7), -60 * 16, 120 * 16)
        p.drawArc(QRectF(10, 3.8, 9, 12.4), -60 * 16, 120 * 16)
    elif nome == "cena":
        c = QPainterPath(QPointF(10, 3))
        for pt in ((17, 10), (10, 17), (3, 10)):
            c.lineTo(*pt)
        c.closeSubpath()
        p.drawPath(c)
        linha((10, 7), (10, 13))
        linha((7, 10), (13, 10))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return QIcon(pm)


# ----------------------------------------------------------------- miniaturas dos quadros
class Miniaturas(QObject):
    """
    Miniaturas de quadros feitas em segundo plano (so os quadros-chave: rapido, mesmo numa base UHD de 60 GB).
    obter(arquivo, tempo, altura, passo) devolve a imagem se ja existe; senao pede e devolve a mais perto do mesmo
    arquivo (a menos de `passo` segundos) ou None. O sinal `chegou` avisa quando chegam imagens novas.
    """
    chegou = Signal()
    _pronta = Signal()

    def __init__(self, ferr, parent=None, linhas=2, limite=1600):
        super().__init__(parent)
        self.ferr = ferr
        self._cache = collections.OrderedDict()      # (caminho, t, altura) -> QImage | None (falhou)
        self._prontos = {}                             # (caminho, altura) -> lista ordenada de tempos prontos
        self._pedidos = collections.OrderedDict()     # chave -> None (a ordem e a prioridade: o ultimo primeiro)
        self._limite = limite
        self._aspectos = {}
        self._cond = threading.Condition()
        self._fim = False
        self._aviso = QTimer(self)
        self._aviso.setSingleShot(True)
        self._aviso.setInterval(90)
        self._aviso.timeout.connect(self.chegou.emit)
        self._pronta.connect(self._aviso.start)
        for _ in range(linhas):
            threading.Thread(target=self._trabalhar, daemon=True).start()

    def encerrar(self):
        with self._cond:
            self._fim = True
            self._pedidos.clear()
            self._cond.notify_all()

    def esquecer(self):
        """Joga fora as pendentes (ex.: trocou a base)."""
        with self._cond:
            self._pedidos.clear()

    def aspecto(self, caminho):
        """Largura/altura de exibicao do video do arquivo (com o formato do pixel)."""
        if caminho not in self._aspectos:
            try:
                v = core.sondar(caminho, self.ferr).video
                self._aspectos[caminho] = max(0.5, min(3.0, v.largura * float(v.sar or 1) / float(v.altura)))
            except Exception:
                return 16 / 9.0
        return self._aspectos[caminho]

    def obter(self, caminho, t, altura, passo=1.0):
        chave = (caminho, round(float(t), 3), int(altura))
        with self._cond:
            if chave in self._cache:
                self._cache.move_to_end(chave)
                img = self._cache[chave]
                if img is not None:
                    return img
            else:
                if chave in self._pedidos:
                    self._pedidos.move_to_end(chave)
                else:
                    self._pedidos[chave] = None
                    while len(self._pedidos) > 400:
                        self._pedidos.popitem(last=False)
                self._cond.notify()
            # enquanto nao chega: a pronta mais perto do mesmo arquivo
            lista = self._prontos.get((caminho, int(altura)))
            if lista:
                i = bisect.bisect_left(lista, chave[1])
                melhor = None
                for j in (i - 1, i):
                    if 0 <= j < len(lista) and abs(lista[j] - chave[1]) <= passo:
                        if melhor is None or abs(lista[j] - chave[1]) < abs(melhor - chave[1]):
                            melhor = lista[j]
                if melhor is not None:
                    return self._cache.get((caminho, melhor, int(altura)))
        return None

    def _trabalhar(self):
        while True:
            with self._cond:
                while not self._pedidos and not self._fim:
                    self._cond.wait()
                if self._fim:
                    return
                chave, _ = self._pedidos.popitem(last=True)
                if chave in self._cache:
                    continue
            try:
                img = self._fazer(*chave)
            except Exception:
                img = None
            with self._cond:
                self._cache[chave] = img
                if img is not None:
                    lista = self._prontos.setdefault((chave[0], chave[2]), [])
                    bisect.insort(lista, chave[1])
                while len(self._cache) > self._limite:
                    velha, im = self._cache.popitem(last=False)
                    lista = self._prontos.get((velha[0], velha[2]))
                    if im is not None and lista:
                        i = bisect.bisect_left(lista, velha[1])
                        if i < len(lista) and lista[i] == velha[1]:
                            del lista[i]
            self._pronta.emit()

    def _fazer(self, caminho, t, altura):
        ferr = self.ferr
        filme = core.sondar(caminho, ferr)
        v = filme.video
        if v is None:
            return None
        larg = max(8, int(round(altura * v.largura * float(v.sar or 1) / float(v.altura) / 2)) * 2)
        alt = max(8, int(altura) // 2 * 2)
        filtros = "scale=%d:%d:flags=bilinear,setsar=1" % (larg, alt)
        tela = imagem.filtro_tela(v, ferr)
        if tela:
            filtros += "," + tela
        filtros += ",format=rgb24"
        t_rel = max(0.0, float(t) - float(filme.inicio or 0.0))
        tam = larg * alt * 3
        # primeiro so os quadros intra (rapido); alguns arquivos nao soltam nada assim (o ultimo quadro-chave de um
        # GOP aberto, por exemplo): ai decodifica normal a partir do quadro-chave
        for pular in (["-skip_frame", "nointra"], []):
            cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-noaccurate_seek", "-ss",
                   core.dec(t_rel)] + pular + ["-i", caminho, "-map", "0:v:%d" % v.pos, "-frames:v", "1", "-an",
                                               "-sn", "-dn", "-vf", filtros, "-f", "rawvideo", "-pix_fmt", "rgb24",
                                               "pipe:1"]
            rc, dados, err = core.rodar_bytes(cmd)
            if len(dados) >= tam:
                return QImage(dados[:tam], larg, alt, larg * 3, QImage.Format.Format_RGB888).copy()
        return None


# ----------------------------------------------------------------- desenho do som
class Ondas(QObject):
    """O desenho do som de cada faixa: (arquivo, faixa) -> picos a cada 10 ms (uint16). Pode receber de qualquer
    linha de execucao (a analise manda pedacos enquanto le)."""
    mudou = Signal()
    _chegou = Signal(str, int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._d = {}
        self._chegou.connect(self._definir)

    def definir(self, caminho, pos, onda):
        self._chegou.emit(os.path.abspath(caminho), int(pos), onda)

    def _definir(self, caminho, pos, onda):
        self._d[(caminho, pos)] = onda
        self.mudou.emit()

    def obter(self, caminho, pos):
        return self._d.get((os.path.abspath(caminho), pos))

    def esquecer(self, caminho):
        """Tira o desenho do som de um arquivo (ex.: a leitura foi cancelada no meio)."""
        c = os.path.abspath(caminho)
        for k in [k for k in self._d if k[0] == c]:
            del self._d[k]
        self.mudou.emit()

    def carregar_guardadas(self, filme, posicoes=None):
        """Em segundo plano: o desenho do som que ja foi lido antes (cache), sem ler o arquivo de video."""
        if filme is None:
            return
        posicoes = list(range(len(filme.audios))) if posicoes is None else list(posicoes)

        def fazer():
            for pos in posicoes:
                try:
                    o = sinc.onda_guardada(filme, pos)
                except Exception:
                    o = None
                if o is not None:
                    self.definir(filme.caminho, pos, o)
        threading.Thread(target=fazer, daemon=True).start()


# ----------------------------------------------------------------- linha do tempo
class LinhaTempo(QWidget):
    """A linha do tempo da SAIDA (em quadros), com as faixas das fontes, do video e de cada audio."""
    agulha_mudou = Signal(int)
    segmento_escolhido = Signal(object)
    cena_clicada = Signal(object, object)         # (Fonte, cena)
    cena_alternar = Signal(object, object)        # duplo clique: poe/tira a cena do filme
    fonte_clicada = Signal(object)                # Fonte
    sobrepor_alternar = Signal(object)            # Fonte: liga/desliga "por cima" (prioridade sobre a base)
    qualidade_pedida = Signal(object, bool)       # Fonte, relatorio?: comparar a imagem com o EternalQuality (1.4)
    remover_segmento = Signal(object)
    ordem_pedida = Signal(object)          # 1.9: "Reordenar e esticar cenas" a partir de um pedaco
    zoom_mudou = Signal()

    ESQ = 172
    H_REGUA = 28
    H_CENAS = 26
    H_FONTE = 46
    H_VIDEO = 60
    H_AUDIO = 38
    PPQ_MAX = 40.0

    def __init__(self, miniaturas, ondas, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.miniaturas = miniaturas
        self.ondas = ondas
        self.projeto = None
        self.agulha = 0
        self.sel = None
        self.marcas = [None, None]
        self.q0 = 0.0                     # primeiro quadro visivel
        self.ppq = 0.05                   # pixels por quadro
        self.y0 = 0                       # rolagem vertical das faixas
        self.barra = None                 # rolagem horizontal (QScrollBar)
        self.vbarra = None                # rolagem vertical (QScrollBar)
        self.ao_vivo = {}                 # id da fonte -> o que a analise em andamento ja mostrou
        self.fonte_escolhida = None       # id da fonte destacada
        self._arrastando = False
        self._chips = []                  # [(QRectF, Fonte, cena)]
        self._botoes_por_cima = []        # [(QRectF, Fonte)]: o botao "por cima" na cabeca de cada fonte
        self._emendas_pos = []            # [(QRectF, quadro)]
        self._faixas_pos = []             # [(tipo, y, h, ref)]
        self._cache_onda = {}
        self._repintar = QTimer(self)
        self._repintar.setSingleShot(True)
        self._repintar.setInterval(60)
        self._repintar.timeout.connect(self.update)
        miniaturas.chegou.connect(self._repintar.start)
        ondas.mudou.connect(self._ondas_mudaram)

    def _ondas_mudaram(self):
        self._cache_onda.clear()
        self._repintar.start()

    def atualizar_logo(self):
        self._repintar.start()

    # ---------- geometria
    def total(self):
        return max(1, self.projeto.total_quadros()) if self.projeto and self.projeto.filme else 1

    def fps(self):
        return float(self.projeto.fps()) if self.projeto and self.projeto.filme else 24000 / 1001.0

    def largura_util(self):
        return max(10, self.width() - self.ESQ - 8)

    def x_de(self, q):
        return self.ESQ + (q - self.q0) * self.ppq

    def q_de(self, x):
        return self.q0 + (x - self.ESQ) / self.ppq

    def ppq_min(self):
        return self.largura_util() / float(self.total())

    def ver_tudo(self):
        self.ppq = self.ppq_min()
        self.q0 = 0.0
        self.atualizar()
        self.zoom_mudou.emit()

    def zoom(self, fator, x=None):
        self._definir_ppq(self.ppq * fator, x)

    def _definir_ppq(self, ppq, x=None):
        if x is None:
            x = self.x_de(self.agulha)
            if not (self.ESQ <= x <= self.width()):
                x = self.ESQ + self.largura_util() / 2.0
        q = self.q_de(x)
        self.ppq = max(self.ppq_min(), min(self.PPQ_MAX, ppq))
        self.q0 = q - (x - self.ESQ) / self.ppq
        self._limitar()
        self.atualizar()
        self.zoom_mudou.emit()

    def zoom_frac(self):
        """Posicao do zoom de 0 (filme inteiro) a 1 (quadro a quadro), em escala logaritmica."""
        a, b = self.ppq_min(), self.PPQ_MAX
        if b <= a:
            return 0.0
        return max(0.0, min(1.0, math.log(self.ppq / a) / math.log(b / a)))

    def definir_zoom_frac(self, f):
        a, b = self.ppq_min(), self.PPQ_MAX
        self._definir_ppq(a * (b / a) ** max(0.0, min(1.0, f)) if b > a else a)

    def mostrar(self, q):
        """Rola para o quadro q ficar visivel."""
        x = self.x_de(q)
        if x < self.ESQ + 20 or x > self.width() - 30:
            self.q0 = q - self.largura_util() * 0.3 / self.ppq
            self._limitar()
            self.atualizar()

    def _limitar(self):
        vis = self.largura_util() / self.ppq
        self.q0 = max(0.0, min(self.q0, max(0.0, self.total() - vis * 0.9)))

    def atualizar(self):
        self._ajustar_barra()
        self._ajustar_vbarra()
        self.update()

    def _ajustar_barra(self):
        if self.barra is None:
            return
        vis = int(self.largura_util() / self.ppq)
        self.barra.blockSignals(True)
        self.barra.setRange(0, max(0, self.total() - vis))
        self.barra.setPageStep(max(1, vis))
        self.barra.setSingleStep(max(1, vis // 20))
        self.barra.setValue(int(self.q0))
        self.barra.blockSignals(False)

    def altura_conteudo(self):
        return sum(h for _, h, _ in self.faixas())

    def _ajustar_vbarra(self):
        vis = max(0, self.height() - self.H_REGUA)
        maximo = max(0, self.altura_conteudo() - vis)
        self.y0 = max(0, min(self.y0, maximo))
        if self.vbarra is None:
            return
        self.vbarra.blockSignals(True)
        self.vbarra.setRange(0, maximo)
        self.vbarra.setPageStep(max(1, vis))
        self.vbarra.setSingleStep(12)
        self.vbarra.setValue(self.y0)
        self.vbarra.setVisible(maximo > 0)
        self.vbarra.blockSignals(False)

    def rolar_para(self, v):
        self.q0 = float(v)
        self.update()

    def rolar_vertical(self, v):
        self.y0 = int(v)
        self.update()

    def faixas_audio(self):
        if not self.projeto:
            return []
        return [x for x in self.projeto.faixas if x.tipo == "audio" and x.manter]

    def faixas(self):
        """[(tipo, altura, referencia)] de cima para baixo (abaixo da regua)."""
        if not self.projeto or not self.projeto.filme:
            return []
        res = [("cenas", self.H_CENAS, None)]
        for fo in self.projeto.fontes:
            res.append(("fonte", self.H_FONTE, fo))
        res.append(("video", self.H_VIDEO, None))
        for fx in self.faixas_audio():
            res.append(("audio", self.H_AUDIO, fx))
        return res

    def sizeHint(self):
        return QSize(800, self.H_REGUA + self.altura_conteudo() + 4)

    def nome_faixa_audio(self, fx):
        """Nome de uma faixa de audio da saida para a cabeca da faixa."""
        if fx.titulo:
            return fx.titulo
        f = self.projeto.filme if self.projeto else None
        if fx.base_pos is not None and f is not None and fx.base_pos < len(f.audios):
            a = f.audios[fx.base_pos]
            partes = [_t("Áudio %d") % (fx.base_pos + 1)]
            if a.idioma and a.idioma != "und":
                partes.append(a.idioma)
            partes.append(a.codec)
            if a.layout:
                partes.append(a.layout)
            return " · ".join(partes)
        return fx.idioma or fx.id

    # ---------- tempo de cada ponto
    def _intervalos_base(self, b0, b1, posicoes):
        """Onde o trecho [b0, b1) da BASE (s) aparece na saida: [(q_ini, q_fim, q0_seg, t0_seg)] (quadros)."""
        p = self.projeto
        fps = self.fps()
        res = []
        for q_ini, q_fim, q0 in core.pedacos_da_base(p):
            a = float(p.tempo_base(q_ini))
            b = float(p.tempo_base(q_fim))
            i0, i1 = max(a, b0), min(b, b1)
            if i1 > i0:
                res.append((q0 + (i0 - a) * fps, q0 + (i1 - a) * fps, q0, a))
        return res

    # ---------- desenho
    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), COR_FUNDO)
        if not self.projeto or not self.projeto.filme:
            p.setPen(COR_TEXTO2)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       _t("Sem base"))
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = p.font()
        f.setPointSizeF(8.5)
        p.setFont(f)
        W, H = self.width(), self.height()
        posicoes = self.projeto.posicoes()
        self._chips, self._emendas_pos, self._faixas_pos, self._botoes_por_cima = [], [], [], []
        y = self.H_REGUA - self.y0
        for i, (tipo, h, ref) in enumerate(self.faixas()):
            self._faixas_pos.append((tipo, y, h, ref))
            if y + h >= self.H_REGUA and y < H:
                p.save()
                p.setClipRect(QRectF(0, self.H_REGUA, W, H - self.H_REGUA))
                p.fillRect(QRectF(self.ESQ, y, W - self.ESQ, h), COR_TRILHA if i % 2 else COR_TRILHA_ALT)
                p.setPen(QPen(QColor(16, 16, 20), 1))
                p.drawLine(QPointF(0, y + h - 0.5), QPointF(W, y + h - 0.5))
                p.restore()
            y += h
        # conteudo das faixas (so a area a direita das cabecas e abaixo da regua)
        p.save()
        p.setClipRect(QRectF(self.ESQ, self.H_REGUA, W - self.ESQ, H - self.H_REGUA))
        for tipo, y, h, ref in self._faixas_pos:
            if y + h < self.H_REGUA or y > H:
                continue
            if tipo == "cenas":
                self._pintar_cenas(p, y, h, posicoes)
            elif tipo == "fonte":
                self._pintar_fonte(p, ref, y, h, posicoes)
            elif tipo == "video":
                self._pintar_video(p, y, h, posicoes)
            elif tipo == "audio":
                self._pintar_audio(p, ref, y, h, posicoes)
        self._pintar_marcas_e_agulha(p)
        p.restore()
        # cabecas das faixas (por cima, fixas a esquerda)
        p.save()
        p.setClipRect(QRectF(0, self.H_REGUA, self.ESQ, H - self.H_REGUA))
        for tipo, y, h, ref in self._faixas_pos:
            if y + h >= self.H_REGUA and y < H:
                self._pintar_cabeca(p, tipo, y, h, ref)
        p.restore()
        self._pintar_regua(p)

    # -- cabeca
    def _pintar_cabeca(self, p, tipo, y, h, ref):
        r = QRectF(0, y, self.ESQ - 2, h - 1)
        p.fillRect(r, COR_CABECA)
        p.fillRect(QRectF(self.ESQ - 2, y, 2, h - 1), QColor(18, 18, 22))
        x = 8
        nomes = {"cenas": _t("Cenas"), "video": _t("Vídeo")}
        icones = {"cenas": "cena", "video": "filme", "audio": "som"}
        if tipo == "fonte":
            cor = QColor(ref.cor or "#c9772e")
            destaque = ref.id == self.fonte_escolhida
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cor)
            p.drawRoundedRect(QRectF(x, y + 9, 12, 12), 3, 3)
            p.setPen(COR_TEXTO)
            normal = QFont(p.font())
            negrito = QFont(normal)
            negrito.setBold(destaque)
            p.setFont(negrito)
            i = self.projeto.fontes.index(ref) + 1 if ref in self.projeto.fontes else 0
            p.drawText(QRectF(x + 18, y + 4, self.ESQ - x - 26, 20), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(_t("Fonte %d · %s") % (i, ref.nome), Qt.TextElideMode.ElideRight,
                                                  int(self.ESQ - x - 26)))
            p.setFont(normal)
            # botao "por cima": onde a fonte casa com a base, a imagem dela e a que aparece no filme
            b = QRectF(self.ESQ - 72, y + 25, 64, 16)
            ligado = bool(getattr(ref, "sobrepor", False))
            p.setPen(QPen(cor if ligado else QColor(110, 113, 126), 1))
            p.setBrush(cor if ligado else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(b, 8, 8)
            p.setPen(QColor(255, 255, 255) if ligado else (COR_TEXTO2 if ref.analise else QColor(80, 82, 92)))
            p.drawText(b, Qt.AlignmentFlag.AlignCenter, _t("▲ por cima") if ligado else _t("por cima"))
            self._botoes_por_cima.append((b, ref))
            p.setPen(COR_TEXTO2)
            p.drawText(QRectF(x + 18, y + 24, self.ESQ - x - 26 - 74, 18), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(self._estado_fonte(ref), Qt.TextElideMode.ElideRight,
                                                  int(self.ESQ - x - 26 - 74)))
            if destaque:
                p.fillRect(QRectF(0, y, 3, h - 1), cor)
            return
        icone(icones[tipo], 16, COR_TEXTO2).paint(p, int(x), int(y + (h - 16) / 2), 16, 16)
        texto = nomes.get(tipo) or self.nome_faixa_audio(ref)
        p.setPen(COR_TEXTO)
        p.drawText(QRectF(x + 22, y, self.ESQ - x - 28, h), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(texto, Qt.TextElideMode.ElideRight, int(self.ESQ - x - 28)))

    def _estado_fonte(self, fo):
        vivo = self.ao_vivo.get(fo.id)
        if vivo is not None:
            pct = int(round(100 * vivo.get("f", 0.0)))
            return "%s · %d%%" % (vivo.get("texto") or _t("analisando"), pct) if pct else (vivo.get("texto") or
                                                                                      _t("na fila"))
        if not os.path.isfile(fo.caminho):
            return _t("⚠ não encontrado")
        an = fo.analise
        if an is None:
            return _t("não analisada (F5)")
        n = len([c for c in an.get("cenas", []) if c["tipo"] in ("extra", "diferente")])
        txt = _t("%d cena%s · %d%%") % (n, "" if n == 1 else "s", round(100 * an.get("cobertura", 0)))
        q = fo.qualidade or {}
        if q.get("veredito") == "melhor":
            txt += " · ★"
        elif q.get("veredito") in ("pior", "empate"):
            txt += _t(" · completa")
        return txt

    # -- regua
    def _pintar_regua(self, p):
        W = self.width()
        fps = self.fps()
        p.fillRect(QRectF(0, 0, W, self.H_REGUA), COR_REGUA)
        p.setPen(QPen(QColor(16, 16, 20), 1))
        p.drawLine(QPointF(0, self.H_REGUA - 0.5), QPointF(W, self.H_REGUA - 0.5))
        # tempo da agulha no canto
        normal = QFont(p.font())
        mono = QFont(normal)
        mono.setFamilies(["Consolas", "Menlo", "DejaVu Sans Mono", "monospace"])
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSizeF(9.5)
        p.setFont(mono)
        p.setPen(QColor(150, 205, 255))
        p.drawText(QRectF(8, 0, self.ESQ - 12, self.H_REGUA), Qt.AlignmentFlag.AlignVCenter,
                   _hms(self.agulha / fps, 3))
        p.setFont(normal)
        p.save()
        p.setClipRect(QRectF(self.ESQ, 0, W - self.ESQ, self.H_REGUA))
        passo = 3600.0
        for c in (1 / fps, 2 / fps, 5 / fps, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600):
            if c * fps * self.ppq >= 84:
                passo = c
                break
        sub = 5 if passo * fps * self.ppq >= 60 else 2
        t = math.floor(self.q_de(self.ESQ) / fps / passo) * passo
        while True:
            x = self.x_de(t * fps)
            if x > W:
                break
            p.setPen(QPen(QColor(120, 123, 138), 1))
            p.drawLine(QPointF(x, self.H_REGUA - 10), QPointF(x, self.H_REGUA - 1))
            for k in range(1, sub):
                xs = self.x_de((t + passo * k / sub) * fps)
                p.drawLine(QPointF(xs, self.H_REGUA - 5), QPointF(xs, self.H_REGUA - 1))
            p.setPen(QColor(170, 173, 188))
            p.drawText(QPointF(x + 4, 13), _hms(t) if passo >= 1 else _hms(t, 3))
            t += passo
        # marcas I/O
        for i, q in enumerate(self.marcas):
            if q is None:
                continue
            x = self.x_de(q)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(COR_MARCA)
            caminho = QPainterPath(QPointF(x, 16))
            caminho.lineTo(x + (8 if i == 0 else -8), 16)
            caminho.lineTo(x, self.H_REGUA - 2)
            caminho.closeSubpath()
            p.drawPath(caminho)
        # agulha (alfinete vermelho)
        x = self.x_de(self.agulha)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(COR_AGULHA)
        p.drawRoundedRect(QRectF(x - 6, 2, 12, 14), 3, 3)
        tri = QPolygonF([QPointF(x - 6, 14), QPointF(x + 6, 14), QPointF(x, self.H_REGUA - 2)])
        p.drawPolygon(tri)
        p.restore()

    # -- etiquetas
    def _etiqueta(self, p, x, y, texto, limite, cor_fundo=QColor(0, 0, 0, 160), cor=QColor(240, 240, 240)):
        fm = p.fontMetrics()
        if limite < 24:
            return
        texto = fm.elidedText(texto, Qt.TextElideMode.ElideRight, int(limite - 10))
        r = QRectF(x, y, fm.horizontalAdvance(texto) + 10, fm.height() + 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cor_fundo)
        p.drawRoundedRect(r, 3, 3)
        p.setPen(cor)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)

    def _visivel(self, x0, x1):
        return x1 >= self.ESQ and x0 <= self.width()

    # -- miniaturas lado a lado
    def _tira(self, p, r, x_ancora, caminho, tempo_em_x, limites=None):
        """
        Miniaturas lado a lado dentro de r (QRectF), comecando em x_ancora. tempo_em_x(x): tempo no arquivo;
        limites: (inicio, fim) do pedaco no arquivo (a ultima miniatura nao pede um quadro depois do fim).
        """
        if self.miniaturas is None or r.width() < 3:
            return
        alt = int(r.height())
        if alt < 12:
            return
        larg = alt * self.miniaturas.aspecto(caminho)
        xa = max(r.left(), self.ESQ)
        xb = min(r.right(), self.width())
        if xb <= xa:
            return
        dur_ladrilho = abs(tempo_em_x(x_ancora + larg) - tempo_em_x(x_ancora))
        passo = 2.0 ** math.floor(math.log2(max(0.5, dur_ladrilho))) if dur_ladrilho > 0 else 1.0
        passo = max(0.5, passo)
        i = math.floor((xa - x_ancora) / larg)
        p.save()
        p.setClipRect(r.intersected(QRectF(self.ESQ, 0, self.width() - self.ESQ, self.height())))
        while True:
            x = x_ancora + i * larg
            if x >= xb:
                break
            t = tempo_em_x(x + larg * 0.5)
            tq = round(t / passo) * passo
            if limites is not None:
                tq = min(max(tq, limites[0]), max(limites[0], limites[1] - 0.3))
            img = self.miniaturas.obter(caminho, max(0.0, tq), alt, passo)
            if img is not None:
                p.drawImage(QRectF(x, r.top(), larg, r.height()), img)
            i += 1
        p.restore()

    # -- desenho do som
    def _onda(self, p, r, onda, t_esq, t_dir, cor, chave=None):
        """Desenha o som (picos a cada 10 ms) no retangulo r: t_esq/t_dir = tempo no arquivo nas bordas de r."""
        xa = max(int(r.left()), self.ESQ)
        xb = min(int(r.right()), self.width())
        n = xb - xa
        if onda is None or len(onda) < 2 or n <= 0 or r.width() <= 0:
            return
        k = (chave, xa, xb, round(t_esq, 4), round(t_dir, 4), int(r.height()), len(onda)) if chave else None
        poli = self._cache_onda.get(k) if k else None
        if poli is None:
            esc = (t_dir - t_esq) / r.width()
            ts = t_esq + (np.arange(n + 1) + (xa - r.left())) * esc
            idx = np.clip(np.floor(ts * sinc.ONDA_TAXA).astype(np.int64), 0, len(onda))
            ini, fim = idx[:-1], np.maximum(idx[1:], idx[:-1] + 1)
            dentro = ini < len(onda)
            vals = np.zeros(n, np.float32)
            if dentro.any():
                a = int(ini[dentro][0])
                b = int(min(len(onda), fim[dentro][-1]))
                trecho = np.asarray(onda[a:b], dtype=np.float32)
                if len(trecho):
                    rel = np.clip(ini[dentro] - a, 0, len(trecho) - 1)
                    vals[dentro] = np.maximum.reduceat(trecho, rel)
            meio = r.center().y()
            amp = np.sqrt(np.clip(vals / 32768.0, 0, 1)) * (r.height() / 2.0 - 2)
            amp = np.maximum(amp, 0.6)
            xs = xa + np.arange(n) + 0.5
            pts = [QPointF(float(x), float(meio - a)) for x, a in zip(xs, amp)]
            pts += [QPointF(float(x), float(meio + a)) for x, a in zip(xs[::-1], amp[::-1])]
            poli = QPolygonF(pts)
            if k:
                if len(self._cache_onda) > 300:
                    self._cache_onda.clear()
                self._cache_onda[k] = poli
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cor)
        p.drawPolygon(poli)

    # -- cenas encontradas (etiquetas)
    def _cenas_da_fonte(self, fo):
        vivo = self.ao_vivo.get(fo.id)
        if vivo is not None and vivo.get("cenas") is not None:
            return vivo["cenas"], True
        return ((fo.analise or {}).get("cenas") or []), False

    def _pintar_cenas(self, p, y, h, posicoes):
        proj = self.projeto
        fps = self.fps()
        fm = p.fontMetrics()
        for fo in proj.fontes:
            cor = QColor(fo.cor or "#c9772e")
            cenas, ao_vivo = self._cenas_da_fonte(fo)
            for c in cenas:
                if c["tipo"] not in ("extra", "diferente"):
                    continue
                seg = next((s for s in proj.linha if s.tipo == "fonte" and s.cena == c["id"] and s.fonte == fo.id),
                           None)
                sinal = "+" if c["tipo"] == "extra" else "≠ "
                texto = "%s%s" % (sinal, _duracao_curta(c.get("duracao") or (c["fonte_fim"] - c["fonte_ini"])))
                if seg is not None:
                    q0 = next((q for s, q, n in posicoes if s is seg), None)
                    if q0 is None:
                        continue
                    x0, x1 = self.x_de(q0), self.x_de(q0 + proj.quadros_segmento(seg))
                    r = QRectF(x0, y + 4, max(x1 - x0, fm.horizontalAdvance("✓ " + texto) + 12), h - 8)
                    texto = "✓ " + (seg.nome or _t("cena")) + " · " + texto.lstrip("+≠ ")
                    fundo = QColor(cor).darker(160)
                    borda = QPen(cor, 1)
                else:
                    t_out = core.mapear_tempo_base(proj, c["base_t"])
                    if t_out is None:
                        continue
                    x0 = self.x_de(float(t_out) * fps)
                    r = QRectF(x0 - 4, y + 4, fm.horizontalAdvance(texto) + 14, h - 8)
                    if c.get("ponta") == "fim":
                        # parte a mais DEPOIS do fim da base: a etiqueta fica encostada no fim, para dentro
                        r.moveRight(min(r.right(), self.x_de(self.total())))
                    fundo = QColor(cor)
                    borda = QPen(QColor(255, 255, 255, 200), 1, Qt.PenStyle.DashLine) if (
                        ao_vivo and not c.get("refinada")) else QPen(cor.lighter(140), 1)
                    # fio ate a faixa de video: onde a cena entra
                    p.setPen(QPen(QColor(cor.red(), cor.green(), cor.blue(), 110), 1, Qt.PenStyle.DotLine))
                    yv = next((yy + hh for t, yy, hh, _ in self._faixas_pos if t == "video"), y + h)
                    p.drawLine(QPointF(x0, y + h - 3), QPointF(x0, yv - 3))
                if not self._visivel(r.left(), r.right()):
                    continue
                p.setPen(borda)
                p.setBrush(fundo)
                p.drawRoundedRect(r, 4, 4)
                p.setPen(QColor(255, 255, 255))
                p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter,
                           fm.elidedText(texto, Qt.TextElideMode.ElideRight, int(max(0, r.width() - 10))))
                self._chips.append((r, fo, c))

    # -- faixa de uma fonte
    def _pintar_fonte(self, p, fo, y, h, posicoes):
        cor = QColor(fo.cor or "#c9772e")
        vivo = self.ao_vivo.get(fo.id)
        an = fo.analise
        caixa = QRectF(self.ESQ, y + 4, self.width() - self.ESQ, h - 8)
        if vivo is None and an is None:
            p.setPen(QPen(QColor(cor.red(), cor.green(), cor.blue(), 120), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(caixa.adjusted(4, 2, -6, -2), 5, 5)
            p.setPen(COR_TEXTO2)
            p.drawText(caixa.adjusted(14, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter,
                       _t("Não analisada · F5"))
            return
        trechos = (vivo or {}).get("trechos") if vivo is not None else (an or {}).get("trechos")
        r_vel = ((vivo or {}).get("r") if vivo is not None else (an or {}).get("velocidade")) or 1.0
        if vivo is not None and trechos is None:
            # ainda encaixando: os pedacos que ja casaram
            blocos = sorted(vivo.get("janelas") or [])
            juntos = []
            for b0, b1, _ in blocos:
                if juntos and b0 <= juntos[-1][1] + 0.5:
                    juntos[-1][1] = max(juntos[-1][1], b1)
                else:
                    juntos.append([b0, b1])
            fundo = QColor(cor.red(), cor.green(), cor.blue(), 150)
            for b0, b1 in juntos:
                for qa, qb, _, _ in self._intervalos_base(b0, b1, posicoes):
                    xa, xb = self.x_de(qa), self.x_de(qb)
                    if self._visivel(xa, xb):
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(fundo)
                        p.drawRoundedRect(QRectF(xa, y + 6, max(1.5, xb - xa), h - 12), 3, 3)
        fps = self.fps()
        cenas, _ = self._cenas_da_fonte(fo)
        dur_fonte = (vivo or {}).get("fonte_duracao") if vivo is not None else (an or {}).get("fonte_duracao")
        r_geral = r_vel
        for b0, b1, desloc, r_vel in trechos_efetivos(trechos, cenas, r_geral, dur_fonte, com_velocidade=True):
            for qa, qb, q0s, t0s in self._intervalos_base(b0, b1, posicoes):
                xa, xb = self.x_de(qa), self.x_de(qb)
                if not self._visivel(xa, xb):
                    continue
                r = QRectF(xa, y + 4, max(1.5, xb - xa), h - 8)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(cor.darker(250))
                p.drawRoundedRect(r, 4, 4)

                def tempo_fonte(x, q0s=q0s, t0s=t0s, desloc=desloc, r_vel=r_vel):
                    tb = t0s + (self.q_de(x) - q0s) / fps
                    return (tb - desloc) / r_vel
                lim = ((t0s + (qa - q0s) / fps - desloc) / r_vel, (t0s + (qb - q0s) / fps - desloc) / r_vel)
                self._tira(p, r.adjusted(2, 2, -2, -2), xa + 2, fo.caminho, tempo_fonte, lim)
                p.setPen(QPen(cor, 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 4, 4)
        # cenas: onde entram (extra) e o que trocam (diferente)
        for c in cenas:
            if c["tipo"] == "extra":
                t_out = core.mapear_tempo_base(self.projeto, c["base_t"])
                if t_out is None:
                    continue
                x = self.x_de(float(t_out) * fps)
                if self._visivel(x - 6, x + 6):
                    p.setPen(QPen(QColor(10, 10, 12), 1))
                    p.setBrush(cor.lighter(130))
                    p.drawPolygon(QPolygonF([QPointF(x - 6, y + 3), QPointF(x + 6, y + 3), QPointF(x, y + 12)]))
            elif c["tipo"] == "diferente":
                for qa, qb, _, _ in self._intervalos_base(c["base_t"], c["base_t_fim"], posicoes):
                    xa, xb = self.x_de(qa), self.x_de(qb)
                    if self._visivel(xa, xb):
                        p.fillRect(QRectF(xa, y + 4, max(2.0, xb - xa), h - 8),
                                   QBrush(cor.lighter(120), Qt.BrushStyle.BDiagPattern))
        if vivo is not None:
            texto = "%s…%s" % (vivo.get("texto") or _t("Analisando"), (" %d%%" % round(100 * vivo["f"])) if vivo.get(
                "f") else "")
            self._etiqueta(p, max(self.ESQ, 0) + 8, y + h / 2 - 9, texto, self.width() - self.ESQ - 16,
                           QColor(0, 0, 0, 190))
            f = max(0.0, min(1.0, vivo.get("f", 0.0)))
            p.fillRect(QRectF(self.ESQ, y + h - 4, (self.width() - self.ESQ) * f, 2), cor)

    # -- video
    def _pintar_video(self, p, y, h, posicoes):
        proj = self.projeto
        fps = self.fps()
        cores = {fo.id: QColor(fo.cor or "#c9772e") for fo in proj.fontes}
        for s, q0, n in posicoes:
            x0, x1 = self.x_de(q0), self.x_de(q0 + n)
            if not self._visivel(x0, x1):
                continue
            r = QRectF(x0 + 0.5, y + 4, max(1.0, x1 - x0 - 1), h - 8)
            if s.tipo == "base":
                cor, fundo = COR_BASE, COR_BASE_FUNDO
                caminho = proj.filme.caminho
                t_seg = float(proj.tempo_base(s.ini))

                def tempo(x, q0=q0, t_seg=t_seg):
                    return t_seg + (self.q_de(x) - q0) / fps
                lim = (t_seg, float(proj.tempo_base(s.fim)))
                texto = "Base %s → %s" % (_hms(float(proj.tempo_base(s.ini))), _hms(float(proj.tempo_base(s.fim))))
            else:
                cor = cores.get(s.fonte, QColor(201, 119, 46))
                fundo = cor.darker(260)
                fo = proj.fonte(s.fonte)
                caminho = fo.caminho if fo else None
                rv = core.velocidade_segmento(proj, s)

                def tempo(x, q0=q0, s=s, rv=rv):
                    d = (self.q_de(x) - q0) / fps
                    return core.pedaco_da_fonte(s, d, d, rv)[0]
                lim = (float(s.ini), float(s.fim))
                texto = "%s · %s" % (s.nome or _t("Cena"), _duracao_curta(n / fps))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fundo)
            p.drawRoundedRect(r, 4, 4)
            if caminho and os.path.isfile(caminho):
                self._tira(p, r.adjusted(2, 2, -2, -2), x0 + 2, caminho, tempo, lim)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(COR_SEL if s is self.sel else cor, 2.0 if (s is self.sel or s.tipo != "base") else 1.2))
            p.drawRoundedRect(r, 4, 4)
            self._etiqueta(p, max(x0, self.ESQ) + 5, y + 7, texto, min(x1, self.width()) - max(x0, self.ESQ) - 6)
        # emendas (como as transicoes de um editor): um selo em cada troca de pedaco
        for q, a, b in proj.emendas():
            x = self.x_de(q)
            if not self._visivel(x - 8, x + 8):
                continue
            r = QRectF(x - 7, y + h - 21, 14, 14)
            p.setPen(QPen(QColor(200, 202, 214), 1))
            p.setBrush(QColor(44, 46, 58))
            p.drawRoundedRect(r, 3, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(220, 222, 232))
            c = r.center()
            p.drawPolygon(QPolygonF([QPointF(c.x() - 4, c.y() - 3.5), QPointF(c.x() - 0.5, c.y()),
                                     QPointF(c.x() - 4, c.y() + 3.5)]))
            p.drawPolygon(QPolygonF([QPointF(c.x() + 4, c.y() - 3.5), QPointF(c.x() + 0.5, c.y()),
                                     QPointF(c.x() + 4, c.y() + 3.5)]))
            self._emendas_pos.append((r, q))

    # -- audio
    def _pintar_audio(self, p, fx, y, h, posicoes):
        proj = self.projeto
        fps = self.fps()
        cores = {fo.id: QColor(fo.cor or "#c9772e") for fo in proj.fontes}
        sem_onda = False
        for s, q0, n in posicoes:
            x0, x1 = self.x_de(q0), self.x_de(q0 + n)
            if not self._visivel(x0, x1):
                continue
            r = QRectF(x0 + 0.5, y + 4, max(1.0, x1 - x0 - 1), h - 8)
            if s.tipo == "base":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(COR_ONDA_FUNDO)
                p.drawRoundedRect(r, 4, 4)
                onda = self.ondas.obter(proj.filme.caminho, fx.base_pos) if fx.base_pos is not None else None
                if onda is None:
                    sem_onda = True
                    p.setPen(QPen(COR_ONDA.darker(170), 1))
                    p.drawLine(QPointF(max(r.left(), self.ESQ), r.center().y()),
                               QPointF(min(r.right(), self.width()), r.center().y()))
                else:
                    t0 = float(proj.tempo_base(s.ini))
                    self._onda(p, r, onda, t0, t0 + (r.width()) / self.ppq / fps, COR_ONDA, chave=(fx.id, s.id))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(COR_SEL if s is self.sel else COR_ONDA.darker(150), 2 if s is self.sel else 1))
                p.drawRoundedRect(r, 4, 4)
                self._etiqueta(p, max(x0, self.ESQ) + 5, y + 6, self.nome_faixa_audio(fx),
                               min(x1, self.width()) - max(x0, self.ESQ) - 6, QColor(0, 0, 0, 130))
            else:
                cor = cores.get(s.fonte, QColor(201, 119, 46))
                esc = render.escolha_audio(proj, s, fx, self.miniaturas.ferr)
                if esc is None:
                    p.fillRect(r, QBrush(QColor(110, 110, 120), Qt.BrushStyle.BDiagPattern))
                    p.setPen(QPen(QColor(110, 110, 120), 1))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(r, 4, 4)
                    self._etiqueta(p, max(x0, self.ESQ) + 5, y + 6, _t("silêncio"),
                                   min(x1, self.width()) - max(x0, self.ESQ) - 6)
                    continue
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(cor.darker(300))
                p.drawRoundedRect(r, 4, 4)
                fo = proj.fonte(s.fonte)
                onda = self.ondas.obter(fo.caminho, esc["faixa"]) if fo else None
                if onda is not None:
                    rv = core.velocidade_segmento(proj, s)
                    t0 = float(s.ini)
                    self._onda(p, r, onda, t0, t0 + r.width() / self.ppq / fps / rv, cor.lighter(120),
                               chave=(fx.id, s.id, rv))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(COR_SEL if s is self.sel else cor, 2 if s is self.sel else 1.4))
                p.drawRoundedRect(r, 4, 4)
                self._etiqueta(p, max(x0, self.ESQ) + 5, y + 6, "♪ %d" % (esc["faixa"] + 1),
                               min(x1, self.width()) - max(x0, self.ESQ) - 6, QColor(0, 0, 0, 130))
        if sem_onda and fx is next(iter(self.faixas_audio()), None):
            self._etiqueta(p, self.width() - 330, y + h - 20,
                           _t("♪ onda: F5"), 320, QColor(0, 0, 0, 120),
                           COR_TEXTO2)

    def _pintar_marcas_e_agulha(self, p):
        H = self.height()
        if self.marcas[0] is not None or self.marcas[1] is not None:
            a = self.marcas[0] if self.marcas[0] is not None else self.marcas[1]
            b = self.marcas[1] if self.marcas[1] is not None else self.marcas[0]
            xa, xb = self.x_de(min(a, b)), self.x_de(max(a, b))
            p.fillRect(QRectF(xa, self.H_REGUA, max(2.0, xb - xa), H - self.H_REGUA), QColor(255, 80, 80, 45))
            p.setPen(QPen(COR_MARCA, 1, Qt.PenStyle.DashLine))
            for x in (xa, xb):
                p.drawLine(QPointF(x, self.H_REGUA), QPointF(x, H))
        x = self.x_de(self.agulha)
        p.setPen(QPen(COR_AGULHA, 1.6))
        p.drawLine(QPointF(x, self.H_REGUA), QPointF(x, H))

    # ---------- mouse
    def _faixa_em(self, y):
        for tipo, yy, h, ref in self._faixas_pos:
            if yy <= y < yy + h:
                return tipo, ref
        return None, None

    def _chip_em(self, pos):
        for r, fo, c in reversed(self._chips):
            if r.adjusted(-2, -2, 2, 2).contains(pos):
                return fo, c
        return None, None

    def mousePressEvent(self, ev):
        if not self.projeto or not self.projeto.filme:
            return
        pos = ev.position()
        x, y = pos.x(), pos.y()
        if ev.button() == Qt.MouseButton.RightButton:
            return
        tipo, ref = self._faixa_em(y) if y >= self.H_REGUA else ("regua", None)
        if x < self.ESQ:
            if tipo == "fonte":
                for r, fo in self._botoes_por_cima:
                    if r.adjusted(-3, -3, 3, 3).contains(pos):
                        self.sobrepor_alternar.emit(fo)
                        return
                self.fonte_clicada.emit(ref)
            return
        q = int(max(0, min(self.total() - 1, round(self.q_de(x)))))
        if tipo == "cenas":
            fo, c = self._chip_em(pos)
            if c is not None:
                self.cena_clicada.emit(fo, c)
                return
        if tipo == "video":
            for r, qe in self._emendas_pos:
                if r.adjusted(-2, -2, 2, 2).contains(pos):
                    self.definir_agulha(qe)
                    _, s, _ = self.projeto.segmento_em(qe)
                    _, s_antes, _ = self.projeto.segmento_em(max(0, qe - 1))
                    escolha = s if (s is not None and s.tipo == "fonte") else s_antes
                    if escolha is not None:
                        self.sel = escolha
                        self.segmento_escolhido.emit(escolha)
                    return
        if tipo in ("video", "audio"):
            idx, s, q0 = self.projeto.segmento_em(q)
            if s is not None:
                self.sel = s
                self.segmento_escolhido.emit(s)
        if tipo == "fonte":
            self.fonte_clicada.emit(ref)
        self._arrastando = True
        self.definir_agulha(q)

    def mouseDoubleClickEvent(self, ev):
        if not self.projeto or not self.projeto.filme:
            return
        fo, c = self._chip_em(ev.position())
        if c is not None:
            self.cena_alternar.emit(fo, c)

    def contextMenuEvent(self, ev):
        if not self.projeto or not self.projeto.filme:
            return
        pos = QPointF(ev.pos())
        fo, c = self._chip_em(pos)
        menu = QMenu(self)
        if c is not None:
            usada = any(s.cena == c["id"] and s.fonte == fo.id for s in self.projeto.linha)
            a = menu.addAction(_t("Tirar do filme") if usada else _t("Pôr no filme"))
            a.triggered.connect(lambda: self.cena_alternar.emit(fo, c))
            b = menu.addAction(_t("Ir para a cena"))
            b.triggered.connect(lambda: self.cena_clicada.emit(fo, c))
        else:
            tipo, ref = self._faixa_em(pos.y())
            if tipo == "fonte":
                a = menu.addAction(_t("Por cima da base"))
                a.setCheckable(True)
                a.setChecked(bool(ref.sobrepor))
                a.setEnabled(ref.analise is not None)
                a.triggered.connect(lambda _=False, fo=ref: self.sobrepor_alternar.emit(fo))
                menu.addSeparator()
                b = menu.addAction(_t("Comparar imagem"))
                b.setEnabled(ref.analise is not None)
                b.triggered.connect(lambda _=False, fo=ref: self.qualidade_pedida.emit(fo, False))
                b = menu.addAction(_t("Usar relatório..."))
                b.setEnabled(ref.analise is not None)
                b.triggered.connect(lambda _=False, fo=ref: self.qualidade_pedida.emit(fo, True))
            if tipo in ("video", "audio") and pos.x() >= self.ESQ:
                q = int(max(0, min(self.total() - 1, round(self.q_de(pos.x())))))
                _, s, _ = self.projeto.segmento_em(q)
                if s is not None and s.tipo == "fonte":
                    if s.por_cima():
                        b = menu.addAction(_t("Reordenar cenas..."))
                        b.triggered.connect(lambda: self.ordem_pedida.emit(s))
                    a = menu.addAction(_t("Voltar ao da análise") if s.editada else
                                       _t("Remover \"%s\"") % (s.nome or _t("cena")))
                    a.triggered.connect(lambda: self.remover_segmento.emit(s))
        if not menu.isEmpty():
            menu.exec(ev.globalPos())

    def mouseMoveEvent(self, ev):
        if self._arrastando:
            q = int(max(0, min(self.total() - 1, round(self.q_de(ev.position().x())))))
            self.definir_agulha(q)
            return
        pos = ev.position()
        fo, c = self._chip_em(pos)
        botao = next((f for r, f in self._botoes_por_cima if r.adjusted(-3, -3, 3, 3).contains(pos)), None)
        if c is not None:
            self.setToolTip(sinc.descrever_cena(c) + _t("\nDuplo clique: põe/tira a cena do filme."))
        elif botao is not None:
            self.setToolTip(_t("Por cima (ligado por padrão): onde esta fonte casa com a base, a imagem (e o som) "
                            "dela substitui a da base, na prévia e no arquivo final. A Fonte 1 tem prioridade "
                            "sobre a 2, e assim por diante.\nClique para desligar: aí, desta fonte, só entram as "
                            "cenas que você escolher."))
        elif self.toolTip():
            self.setToolTip("")

    def mouseReleaseEvent(self, ev):
        self._arrastando = False

    def wheelEvent(self, ev):
        d = ev.angleDelta().y() or ev.angleDelta().x()
        if ev.position().x() < self.ESQ or ev.modifiers() & Qt.KeyboardModifier.AltModifier:
            self.y0 -= int(d / 120.0 * 36)
            self._ajustar_vbarra()
            self.update()
        elif ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.q0 -= d / 120.0 * (self.largura_util() / self.ppq) * 0.1
            self._limitar()
            self.atualizar()
        else:
            self.zoom(1.25 if d > 0 else 0.8, ev.position().x())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.ppq < self.ppq_min():
            self.ppq = self.ppq_min()
        self._limitar()
        self._ajustar_barra()
        self._ajustar_vbarra()
        self.zoom_mudou.emit()

    def definir_agulha(self, q, emitir=True):
        q = int(max(0, min(self.total() - 1, q)))
        self.agulha = q
        self.update()
        if emitir:
            self.agulha_mudou.emit(q)


# ----------------------------------------------------------------- contas usadas fora daqui
# os trechos da fonte na linha do tempo da base (a mesma conta que a fonte "por cima" usa)
trechos_efetivos = core.trechos_na_base


def resumo_video(v):
    """'2160p · HEVC 10 bits · HDR · 24 fps' de um fluxo de video."""
    if v is None:
        return ""
    alt = v.altura
    nome = {2160: "2160p", 1080: "1080p", 720: "720p", 576: "576", 480: "480"}.get(alt, "%dp" % alt)
    if alt in (576, 480):
        nome += "i" if v.entrelacado else "p"
    partes = [nome, (v.codec or "").upper().replace("H264", "H.264")]
    if v.dez_bits():
        partes[-1] += " 10 bits"
    if v.hdr():
        partes.append("HLG" if v.cor_transferencia == "arib-std-b67" else "HDR10")
    if v.fps:
        partes.append(("%.3f" % float(v.fps)).rstrip("0").rstrip(".").replace(".", VIRGULA) + " fps")
    return " · ".join(p for p in partes if p)


def tempo_poster(filme):
    """Um bom quadro para a miniatura de um arquivo (longe das vinhetas do comeco)."""
    d = float(filme.duracao or 0.0)
    return float(filme.inicio or 0.0) + (min(d * 0.2, 600.0) if d > 60 else d * 0.3)

