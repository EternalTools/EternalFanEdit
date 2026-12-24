# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit - a versao definitiva de um filme: um BDRemux (base) + as cenas que so existem em outras versoes.
Programa irmao do EternalDub, do EternalCut e do EternalRemux.

Janela (no jeito de um editor de video):
  * esquerda ...... a BASE, as FONTES (de onde vem as cenas) e as CENAS ENCONTRADAS pela analise (marque para usar)
  * centro ........ a imagem: o quadro da saida na agulha, ou as quatro imagens das emendas da cena escolhida
                    (antes | comeco da cena  /  fim da cena | depois), para acertar no quadro exato
  * direita ....... o inspetor da cena escolhida: entrada e saida (+-1 quadro), onde entra na base, enquadramento,
                    entrelacamento, som de cada faixa (qual faixa da fonte toca e o ganho), legenda .srt
  * embaixo ....... a LINHA DO TEMPO da saida: video (base e cenas coloridas pela fonte), as faixas de audio e as
                    cenas encontradas que ainda nao entraram (bandeirinhas). Roda do mouse = zoom; Shift+roda = andar.

A analise (EternalFanEdit_sinc.py), o enquadramento (EternalFanEdit_imagem.py) e a geracao do arquivo
(EternalFanEdit_render.py) nao dependem desta janela.
Requisitos: Python 3.10+, numpy, PySide6, FFmpeg 6 ou mais novo.
"""
import contextlib
import copy
import html
import importlib.util
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from fractions import Fraction
from pathlib import Path
from EternalFanEdit_idioma import VIRGULA, _t, seletor_de_idioma

try:
    from PySide6.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QSettings, QSize, QSizeF, QThread, QTimer, QUrl, Signal
    from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter,
                               QPainterPath, QPalette, QPen, QPixmap)
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                                   QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                                   QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                                   QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                                   QScrollBar, QSizePolicy, QSlider, QSpinBox, QSplitter, QStyle,
                                   QStyledItemDelegate, QTableWidget, QTableWidgetItem, QTabWidget, QToolBar,
                                   QToolButton, QTreeWidget,
                                   QTreeWidgetItem, QVBoxLayout, QWidget)
except ImportError:
    print(_t("Falta o PySide6:   python -m pip install PySide6 numpy"))
    sys.exit(1)

try:
    from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
    TEM_AUDIO = True
except Exception:
    TEM_AUDIO = False

if importlib.util.find_spec("numpy") is None:              # usado pela analise (os outros modulos)
    print(_t("Falta o numpy:   python -m pip install PySide6 numpy"))
    sys.exit(1)

VERSAO = "1.11.1"
NOME_APP = "EternalFanEdit"
URL_PROJETO = "https://github.com/EternalTools/EternalFanEdit"
AUTOR = "Moguel0818"
LICENCA = "MIT"

try:
    import EternalFanEdit_core as core
    import EternalFanEdit_aspecto as aspecto
    import EternalFanEdit_imagem as imagem
    import EternalFanEdit_linha as lt
    import EternalFanEdit_ordem as ordem
    import EternalFanEdit_qualidade as qual
    import EternalFanEdit_render as render
    import EternalFanEdit_sinc as sinc
    ERRO_ARQUIVOS = None if getattr(core, "VERSAO_NUCLEO", None) == VERSAO else (
        _t("EternalFanEdit_core.py (versão %s) e EternalFanEdit_gui.py (versão %s) não combinam.")
        % (getattr(core, "VERSAO_NUCLEO", "?"), VERSAO))
except ModuleNotFoundError as _e:
    core = aspecto = imagem = lt = ordem = render = sinc = None
    ERRO_ARQUIVOS = _t("Falta um arquivo do EternalFanEdit ao lado do EternalFanEdit_gui.py (%s).") % _e


# ---------- textos minimos (igual em todos os apps EternalTools): rotulo curto na tela, detalhe no hover
def ui_dica(texto):
    """Tooltip que quebra linha: o Qt so quebra texto rico."""
    t = texto or ""
    if not t or re.search(r"<(b|br|i|span|p|h\d|a|div|qt|table)\b", t):
        return t
    return "<qt>%s</qt>" % html.escape(t, quote=False).replace("\n", "<br>")


def ui_curto(w, texto, detalhe=""):
    """Texto curto no widget; o texto completo vai para o hover e para o leitor de tela."""
    (w.setTitle if hasattr(w, "setTitle") else w.setText)(texto)
    w.setToolTip(ui_dica(detalhe))
    w.setAccessibleName(re.sub(r"<[^>]+>", " ", detalhe).strip() if detalhe else "")
    return w


def ui_rotulo(texto, detalhe=""):
    """Rotulo de formulario (QLabel) curto, com o completo no hover."""
    return ui_curto(QLabel(), texto, detalhe)


def ui_opcao(cb, texto, dado=None, detalhe=""):
    """Item curto num QComboBox, com o completo no hover do item."""
    cb.addItem(texto, dado)
    if detalhe:
        cb.setItemData(cb.count() - 1, ui_dica(detalhe), Qt.ItemDataRole.ToolTipRole)


def ui_info(detalhe):
    """O lugar de um paragrafo de explicacao: so um "i" com o texto no hover."""
    lb = ui_curto(QLabel(), "ⓘ", detalhe)
    lb.setStyleSheet("color:#9aa0b4;")
    return lb


def aba_registro(abas, indice, log, nome=_t("Registro")):
    """A aba do registro mostra quantas linhas tem (o texto todo fica dentro dela)."""
    def conta(*_):
        n = 0 if log.document().isEmpty() else log.document().blockCount()
        abas.setTabText(indice, "%s · %d" % (nome, n) if n else nome)
    log.document().blockCountChanged.connect(conta)
    conta()


def registro_compacto(log, nome=_t("Registro")):
    """Registro de uma janela: contador + ultima linha; a seta abre tudo e o ⧉ copia. Abre sozinho num erro."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    abre = QToolButton()
    abre.setAutoRaise(True)
    abre.setCheckable(True)
    abre.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    ultima = QLabel()
    ultima.setStyleSheet("color:#9aa0b4;")
    ultima.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    copia = QToolButton()
    copia.setAutoRaise(True)
    ui_curto(copia, "⧉", _t("Copiar o registro"))
    copia.clicked.connect(lambda: QApplication.clipboard().setText(log.toPlainText()))
    h.addWidget(abre)
    h.addWidget(ultima, 1)
    h.addWidget(copia)

    def atualiza(*_):
        doc = log.document()
        n = 0 if doc.isEmpty() else doc.blockCount()
        texto = doc.lastBlock().text().strip() if n else ""
        ui_curto(abre, "%s · %d" % (nome, n) if n else nome, _t("Abrir ou fechar o registro"))
        ultima.setText("" if abre.isChecked() else texto)
        ultima.setToolTip(ui_dica(texto))
        copia.setEnabled(n > 0)
        if not abre.isChecked() and re.search(r"ERRO|FALHOU|Traceback", texto):
            abre.setChecked(True)

    def alterna(sim):
        abre.setArrowType(Qt.ArrowType.DownArrow if sim else Qt.ArrowType.RightArrow)
        log.setVisible(sim)
        atualiza()
    abre.toggled.connect(alterna)
    log.textChanged.connect(atualiza)
    alterna(False)
    return w


def fmt(t, casas=3):
    return core.fmt_tempo(t, casas)


def fmt_curto(t):
    t = float(t)
    h, r = divmod(abs(t), 3600)
    m, s = divmod(r, 60)
    if abs(s - round(s)) > 1e-6:
        return ("%d:%02d:%06.3f" % (h, m, s)).rstrip("0").rstrip(".")
    return "%d:%02d:%02d" % (h, m, round(s))


def cena_curta(c):
    """Uma cena encontrada em poucas letras (a frase inteira, de sinc.descrever_cena, fica no hover)."""
    ponta = {"inicio": _t(" · começo"), "fim": _t(" · fim")}.get(c.get("ponta"), "")
    if c["tipo"] == "extra":
        return "+%s · %s%s" % (core.fmt_duracao(c["duracao"]), core.fmt_tempo(c["base_t"], 2) if c.get("base_t") is not None
                               and not ponta else "extra", ponta)
    if c["tipo"] == "diferente":
        return "≠ %s → %s%s" % (core.fmt_tempo(c["base_t"], 2), core.fmt_tempo(c["base_t_fim"], 2), ponta)
    return "−%s · %s" % (core.fmt_duracao(c["base_t_fim"] - c["base_t"]), core.fmt_tempo(c["base_t"], 2))


def texto_origem_imagem(fo):
    """De onde vem a imagem (proporcao e posicao) de uma fonte, em palavras."""
    an = (fo.analise or {}) if fo else {}
    if fo is not None and not fo.igualar:
        return _t("com a proporção da própria fonte (pixels quadrados)")
    enq = an.get("enquadramento") or {}
    if not enq:
        return _t("igual à da base depois da análise")
    if enq.get("metodo") == "quadros":
        return _t("igual à da base (proporção e posição medidas comparando quadros)")
    return _t("não deu para igualar à da base pelos quadros: ficou a proporção da própria fonte")


# ============================================================ tarefas em segundo plano

class Tarefa(QThread):
    """Roda fn(msg, prog, cancelar) numa linha de execucao propria."""
    ok = Signal(object)
    erro = Signal(str)
    msg = Signal(str)
    prog = Signal(float)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.cancelar = threading.Event()

    def run(self):
        try:
            self.ok.emit(self.fn(self.msg.emit, self.prog.emit, self.cancelar))
        except core.Cancelado:
            self.erro.emit("__cancelado__")
        except core.ErroConferencia as e:
            self.erro.emit("__conferencia__" + str(e))
        except core.ErroFanEdit as e:
            self.erro.emit("__erro__" + str(e))
        except Exception:
            self.erro.emit(traceback.format_exc())


class Ultimo(QObject):
    """Um pedido de cada vez; se chegarem varios enquanto um roda, so o ULTIMO e feito (previas de quadro)."""
    pronto = Signal(int, object)
    falhou = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cond = threading.Condition()
        self._pedido = None
        self._n = 0
        self._fim = False
        self._cancelar = threading.Event()
        threading.Thread(target=self._trabalhar, daemon=True).start()

    def pedir(self, fn):
        with self._cond:
            self._n += 1
            self._pedido = (self._n, fn)
            self._cancelar.set()
            self._cond.notify()
            return self._n

    def encerrar(self):
        with self._cond:
            self._fim = True
            self._cancelar.set()
            self._cond.notify()

    def _trabalhar(self):
        while True:
            with self._cond:
                while self._pedido is None and not self._fim:
                    self._cond.wait()
                if self._fim:
                    return
                n, fn = self._pedido
                self._pedido = None
                self._cancelar = cancelar = threading.Event()
            try:
                r = fn(cancelar)
                if not cancelar.is_set():
                    self.pronto.emit(n, r)
            except core.Cancelado:
                pass
            except Exception as e:
                if not cancelar.is_set():
                    self.falhou.emit(n, str(e) or traceback.format_exc())


def combo_estreito(cb, n=18):
    """Combo que nao alarga a janela por causa de um item comprido."""
    cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(n)
    return cb


def ler_quadro(ferr, projeto, q, largura, cancelar):
    """QImage do quadro q da saida (ou None)."""
    cmd, (w, h) = render.comando_quadro_saida(ferr, projeto, q, largura)
    if cmd is None:
        return None
    rc, dados, err = core.rodar_bytes(cmd, cancelar)
    if len(dados) < w * h * 3:
        return None
    return QImage(dados[:w * h * 3], w, h, w * 3, QImage.Format.Format_RGB888).copy()


# ============================================================ tocar a previa (som + imagem), como no EternalCut
class ReprodutorAudio(QObject):
    posicao = Signal(float)
    terminou = Signal()
    falhou = Signal(str)
    mudou = Signal(bool)
    TAXA = 48000
    BYTES_POR_SEGUNDO = TAXA * 2 * 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self._saida = self._io = self._cancelar = self._fila = None
        self._t_ini = 0.0
        self._pendente = b""
        self._gravados = 0
        self._fim = False
        self._timer = QTimer(self)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._bombear)

    def _saida_qt(self):
        if not TEM_AUDIO:
            raise RuntimeError(_t("Esta instalação do Qt não tem suporte a áudio (QtMultimedia)."))
        disp = QMediaDevices.defaultAudioOutput()
        if disp.isNull():
            raise RuntimeError(_t("Não encontrei nenhuma saída de áudio."))
        f = QAudioFormat()
        f.setSampleRate(self.TAXA)
        f.setChannelCount(2)
        f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        s = QAudioSink(disp, f)
        s.setBufferSize(self.BYTES_POR_SEGUNDO // 4)
        return s

    def tocando(self):
        return self._saida is not None

    def tempo_atual(self):
        if self._saida is None:
            return self._t_ini
        return self._t_ini + self._saida.processedUSecs() / 1e6

    def tocar(self, comando, t_ini=0.0):
        self.parar(silencioso=True)
        self._t_ini, self._pendente, self._gravados, self._fim = float(t_ini), b"", 0, False
        try:
            self._saida = self._saida_qt()
            self._io = self._saida.start()
        except Exception as e:
            self._saida = self._io = None
            self.falhou.emit(str(e))
            return False
        cancelar, fila = threading.Event(), queue.Queue(maxsize=40)
        self._cancelar, self._fila = cancelar, fila

        def produzir():
            def colocar(item):
                while not cancelar.is_set():
                    try:
                        fila.put(item, timeout=0.1)
                        return True
                    except queue.Full:
                        continue
                return False
            try:
                p = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL, creationflags=core.CRIAR_SEM_JANELA)
            except Exception as e:
                colocar(("erro", str(e)))
                return
            try:
                while not cancelar.is_set():
                    dados = p.stdout.read(self.BYTES_POR_SEGUNDO // 10)
                    if not dados:
                        break
                    if not colocar(("pcm", dados)):
                        break
                colocar(("fim", None))
            finally:
                core.matar(p)
                p.wait()
                try:
                    p.stdout.close()
                except Exception:
                    pass
        threading.Thread(target=produzir, daemon=True).start()
        self._timer.start()
        self.mudou.emit(True)
        return True

    def parar(self, silencioso=False):
        t = self.tempo_atual()
        self._timer.stop()
        if self._cancelar is not None:
            self._cancelar.set()
        if self._saida is not None:
            try:
                self._saida.stop()
            except Exception:
                pass
        estava = self._saida is not None
        self._saida = self._io = self._fila = self._cancelar = None
        self._t_ini = t
        if estava and not silencioso:
            self.mudou.emit(False)
        return t

    def _bombear(self):
        if self._saida is None:
            return
        while True:
            if not self._pendente:
                try:
                    tipo, dado = self._fila.get_nowait()
                except queue.Empty:
                    break
                if tipo == "erro":
                    self.parar()
                    self.falhou.emit(dado)
                    return
                if tipo == "fim":
                    self._fim = True
                    break
                self._pendente = dado
            livre = int(self._saida.bytesFree())
            livre -= livre % 4
            if livre <= 0:
                break
            n = self._io.write(self._pendente[:livre])
            n = int(n) if n and n > 0 else 0
            self._gravados += n
            self._pendente = self._pendente[n:]
            if n == 0:
                break
        tocado = self._saida.processedUSecs() / 1e6
        self.posicao.emit(self._t_ini + tocado)
        if self._fim and not self._pendente and self._fila.empty():
            if tocado >= self._gravados / self.BYTES_POR_SEGUNDO - 0.02 or \
                    self._saida.state() == QAudio.State.IdleState:
                self.parar(silencioso=True)
                self.mudou.emit(False)
                self.terminou.emit()


class ImagemAoTocar:
    """Enquanto o som toca, o FFmpeg decodifica a imagem da previa para acompanhar."""

    def __init__(self):
        self._fila = self._cancelar = self._prox = None

    def iniciar(self, ferr, caminho, largura, altura, fps):
        self.parar()
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", caminho, "-map", "0:v:0",
               "-vf", "fps=%g,scale=%d:%d,format=rgb24" % (fps, largura, altura), "-f", "rawvideo",
               "-pix_fmt", "rgb24", "pipe:1"]
        fila, cancelar = queue.Queue(maxsize=int(fps * 2)), threading.Event()
        self._fila, self._cancelar, self._prox = fila, cancelar, None
        tam = largura * altura * 3

        def ler():
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL, creationflags=core.CRIAR_SEM_JANELA)
            except Exception:
                return
            i = 0
            try:
                while not cancelar.is_set():
                    dados = p.stdout.read(tam)
                    if len(dados) < tam:
                        break
                    img = QImage(dados, largura, altura, largura * 3, QImage.Format.Format_RGB888).copy()
                    item = (i / fps, img)
                    i += 1
                    while not cancelar.is_set():
                        try:
                            fila.put(item, timeout=0.1)
                            break
                        except queue.Full:
                            continue
            finally:
                core.matar(p)
                p.wait()
        threading.Thread(target=ler, daemon=True).start()

    def quadro_para(self, t):
        if self._fila is None:
            return None
        ultimo = None
        while True:
            if self._prox is None:
                try:
                    self._prox = self._fila.get_nowait()
                except queue.Empty:
                    break
            if self._prox[0] <= t + 0.02:
                ultimo, self._prox = self._prox, None
            else:
                break
        return ultimo[1] if ultimo else None

    def parar(self):
        if self._cancelar is not None:
            self._cancelar.set()
        self._fila = self._cancelar = self._prox = None


# ============================================================ imagem (previa)
class Imagem(QLabel):
    """Uma imagem que se ajusta ao espaco, com uma legenda embaixo."""

    def __init__(self, titulo="", parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 90)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setStyleSheet("background:#000; color:#888; border:1px solid #333;")
        self._img = None
        self._titulo = titulo
        self.setText(titulo)

    def definir(self, img, titulo=None):
        if titulo is not None:
            self._titulo = titulo
        self._img = img
        self._redesenhar()

    def limpar(self, texto=""):
        self._img = None
        self.setPixmap(QPixmap())
        self.setText(texto or self._titulo)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._redesenhar()

    def _redesenhar(self):
        if self._img is None or self._img.isNull():
            return
        pm = QPixmap.fromImage(self._img).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation)
        if self._titulo:
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            f = p.font()
            f.setPointSize(9)
            p.setFont(f)
            caixa = p.fontMetrics().boundingRect(self._titulo).adjusted(-6, -3, 6, 3)
            caixa.moveTopLeft(QPoint(6, 6))
            p.fillRect(caixa, QColor(0, 0, 0, 170))
            p.setPen(QColor(235, 235, 235))
            p.drawText(caixa, Qt.AlignmentFlag.AlignCenter, self._titulo)
            p.end()
        self.setPixmap(pm)


class AreaPrevia(QWidget):
    """Uma imagem grande (o quadro da saida) ou quatro (as emendas da cena escolhida)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grande = Imagem(_t("Abra a base"))
        self.quatro = [Imagem(t) for t in (_t("Antes"), _t("1º da cena"),
                                           _t("Último da cena"), _t("Depois"))]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.grande)
        self.grade = QWidget()
        g = QGridLayout(self.grade)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(3)
        for i, w in enumerate(self.quatro):
            g.addWidget(w, i // 2, i % 2)
        lay.addWidget(self.grade)
        self.grade.hide()

    def modo_emendas(self, sim):
        self.grande.setVisible(not sim)
        self.grade.setVisible(sim)

    def em_emendas(self):
        return self.grade.isVisible()


# ============================================================ inspetor da cena
class Inspetor(QScrollArea):
    """Propriedades do segmento escolhido na linha do tempo."""
    mudou = Signal(str)                   # o que mudou (para desfazer e atualizar)
    pedir_previa = Signal()
    pedir_remover = Signal()

    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.seg = None
        self._ocupado = False
        self.setWidgetResizable(True)
        self.setMinimumWidth(380)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget()
        self.setWidget(w)
        self.lay = QVBoxLayout(w)
        self.titulo = QLabel(_t("Nada escolhido"))
        self.titulo.setWordWrap(True)
        self.titulo.setStyleSheet("font-weight:bold; font-size:11pt;")
        self.lay.addWidget(self.titulo)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color:#aaa;")
        self.lay.addWidget(self.info)
        # --- cena
        self.g_cena = QGroupBox(_t("Cena"))
        fl = QFormLayout(self.g_cena)
        fl.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.ed_nome = QLineEdit()
        self.ed_nome.editingFinished.connect(self._nome)
        fl.addRow(_t("Nome:"), self.ed_nome)
        self.lb_ini, self.b_ini = self._linha_tempo(fl, _t("Início:"), self._ajustar_ini)
        self.lb_fim, self.b_fim = self._linha_tempo(fl, _t("Fim:"), self._ajustar_fim)
        self.lb_ponto, self.b_ponto = self._linha_tempo(fl, _t("Ponto:"), self._ajustar_ponto)
        for lb, t in ((self.lb_ini, _t("Começa neste tempo da fonte")), (self.lb_fim, _t("Termina neste tempo da fonte")),
                      (self.lb_ponto, _t("Entra na base antes deste quadro"))):
            lb.setToolTip(t)
            lb.setAccessibleDescription(t)
        self.lb_dur = QLabel("")
        fl.addRow(ui_rotulo(_t("Duração:"), _t("Duração na saída")), self.lb_dur)
        self.lay.addWidget(self.g_cena)
        # --- imagem
        self.g_img = QGroupBox(_t("Imagem"))
        fl2 = QFormLayout(self.g_img)
        fl2.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.cb_enq = combo_estreito(QComboBox())
        for txt, modo, det in ((_t("Automático"), "auto", _t("Automático (da análise)")),
                               (_t("Preencher"), "preencher", _t("Preencher a tela da base")),
                               (_t("Encaixar"), "encaixar", _t("Encaixar inteira (com barras)")),
                               (_t("Esticar"), "esticar", _t("Esticar até a área da base")),
                               ("Manual", "manual", _t("Zoom, proporção e posição à mão"))):
            ui_opcao(self.cb_enq, txt, modo, det)
        self.cb_enq.currentIndexChanged.connect(self._enq)
        fl2.addRow(_t("Enquadramento:"), self.cb_enq)
        self.ck_igualar = ui_curto(QCheckBox(""), _t("Igual à base"), _t("Imagem igual à da base (mesma proporção)"))
        self.ck_igualar.setToolTip(ui_dica((_t("Imagem igual à da base (mesma proporção)")) + "\n" + (_t("Liga: a imagem da fonte entra com a MESMA proporção e a mesma posição da imagem da base, medidas comparando quadros iguais das duas. Assim a imagem não estica nem encolhe quando um trecho dá lugar ao outro (mesmo que um dos dois tenha sido capturado com a proporção um pouco errada, como é comum em VHS). Onde a imagem da fonte não cobre a tela num pedaço \"por cima\", a base aparece por baixo.\nDesliga: cada trecho fica com a proporção dele (a fonte com pixels quadrados, como o arquivo dela diz).\nVale para todos os pedaços desta fonte."))))
        self.ck_igualar.toggled.connect(self._igualar)
        fl2.addRow(self.ck_igualar)
        self.w_manual = QWidget()
        gm = QFormLayout(self.w_manual)
        gm.setContentsMargins(0, 0, 0, 0)
        self.sp_zoom = self._spin(gm, "Zoom (%):", 50, 200, 100, 0.1)
        self.sp_prop = self._spin(gm, _t("Proporção (%):"), 70, 140, 100, 0.1)
        self.sp_dx = self._spin(gm, _t("Mover → (px):"), -2000, 2000, 0, 1)
        self.sp_dy = self._spin(gm, _t("Mover ↓ (px):"), -2000, 2000, 0, 1)
        fl2.addRow(self.w_manual)
        self.lb_enq = QLabel("")
        self.lb_enq.setWordWrap(True)
        self.lb_enq.setStyleSheet("color:#aaa;")
        fl2.addRow(self.lb_enq)
        # proporcao real da cena (EternalFanEdit_aspecto): o que foi medido, e o Manual quando a medida e incerta
        self.lb_asp = QLabel("")
        self.lb_asp.setWordWrap(True)
        fl2.addRow(self.lb_asp)
        ha = QHBoxLayout()
        self.b_asp = ui_curto(QPushButton(""), _t("Medir"), _t("Medir a proporção desta cena"))
        self.b_asp.setToolTip(ui_dica((_t("Medir a proporção desta cena")) + "\n" + (_t("Lê quadros da cena e acha a área útil (sem barras e sem bordas sujas de VHS), a "
                              "proporção real e se a imagem está esticada, recortada ou fora do centro."))))
        self.b_asp.clicked.connect(self._medir_aspecto)
        self.b_mao = ui_curto(QPushButton(""), _t("Ajustar"), _t("Ajustar à mão"))
        self.b_mao.setToolTip(ui_dica((_t("Ajustar à mão")) + "\n" + (_t("Passa o enquadramento desta cena para Manual (zoom, proporção e posição)."))))
        self.b_mao.clicked.connect(lambda: self.cb_enq.setCurrentIndex(self.cb_enq.findData("manual")))
        ha.addWidget(self.b_asp)
        ha.addWidget(self.b_mao)
        ha.addStretch(1)
        fl2.addRow(ha)
        self.cb_entrel = combo_estreito(QComboBox())
        for txt, modo, det in ((_t("Automático"), "auto", _t("Automático (da análise)")), (_t("Progressiva"), "progressivo", ""),
                               ("IVTC", "ivtc", _t("Telecine → IVTC (NTSC 29,97 de filme)")),
                               (_t("Desentrelaçar"), "desentrelacar", "")):
            ui_opcao(self.cb_entrel, txt, modo, det)
        self.cb_entrel.currentIndexChanged.connect(self._entrel)
        fl2.addRow(_t("Entrelaçamento:"), self.cb_entrel)
        self.lay.addWidget(self.g_img)
        # --- som
        self.g_som = QGroupBox(_t("Som da cena"))
        self.l_som = QFormLayout(self.g_som)
        self.l_som.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.lb_vel = QLabel("")
        self.lb_vel.setWordWrap(True)
        self.cb_tom = QComboBox()
        ui_opcao(self.cb_tom, _t("Tom natural"), "fita", _t("Tom natural (como uma fita: desfaz o PAL)"))
        ui_opcao(self.cb_tom, _t("Manter tom"), "tempo", _t("Manter o tom (atempo)"))
        self.cb_tom.currentIndexChanged.connect(self._tom)
        self.lay.addWidget(self.g_som)
        self.combos_som = []
        # --- legenda
        self.g_leg = ui_curto(QGroupBox(""), _t("Legenda"), _t("Legenda da cena (opcional)"))
        hl = QHBoxLayout(self.g_leg)
        self.ed_leg = QLineEdit()
        self.ed_leg.setPlaceholderText(".srt")
        self.ed_leg.setReadOnly(True)
        b = QPushButton(_t("Escolher..."))
        b.clicked.connect(self._legenda)
        b2 = QPushButton(_t("Tirar"))
        b2.clicked.connect(lambda: self._definir_legenda(""))
        hl.addWidget(self.ed_leg, 1)
        hl.addWidget(b)
        hl.addWidget(b2)
        self.lay.addWidget(self.g_leg)
        # --- botoes
        hb = QHBoxLayout()
        self.b_prev = ui_curto(QPushButton(""), _t("▶ Emendas"), _t("▶ Prévia das emendas"))
        self.b_prev.clicked.connect(self.pedir_previa.emit)
        self.b_rem = ui_curto(QPushButton(""), _t("Remover"), _t("Remover da linha do tempo"))
        self.b_rem.clicked.connect(self.pedir_remover.emit)
        hb.addWidget(self.b_prev)
        hb.addWidget(self.b_rem)
        self.lay.addLayout(hb)
        self.lay.addStretch(1)
        self.mostrar(None)

    def _linha_tempo(self, form, rotulo, fn):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        lb = QLabel("-")
        lb.setStyleSheet("font-family:monospace; color:#9cd;")
        h.addWidget(lb, 1)
        bots = []
        for txt, d in (("−1", -1), ("+1", 1)):
            b = QPushButton(txt)
            b.setFixedWidth(34)
            b.setToolTip(_t("Um quadro para %s") % (_t("trás") if d < 0 else _t("a frente")))
            b.clicked.connect(lambda _=False, d=d: fn(d))
            h.addWidget(b)
            bots.append(b)
        form.addRow(rotulo, w)
        return lb, bots

    def _spin(self, form, rotulo, lo, hi, v, passo):
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(1 if passo < 1 else 0)
        sp.setSingleStep(passo)
        sp.setValue(v)
        sp.valueChanged.connect(self._manual)
        form.addRow(rotulo, sp)
        return sp

    # ---------- mostrar
    def mostrar(self, seg):
        self.seg = seg
        self._ocupado = True
        try:
            p = self.j.projeto
            for g in (self.g_cena, self.g_img, self.g_som, self.g_leg):
                g.setVisible(seg is not None and seg.tipo == "fonte")
            self.b_prev.setVisible(seg is not None and seg.tipo == "fonte")
            self.b_rem.setVisible(seg is not None)
            if seg is None or p is None or p.filme is None:
                self.titulo.setText(_t("Nada escolhido"))
                ui_curto(self.info, _t("Escolha um pedaço ou uma cena"), _t("Clique num pedaço da linha do tempo, ou marque uma cena encontrada na lista "
                                  "da esquerda."))
                return
            fps = p.fps()
            if seg.tipo == "base":
                self.titulo.setText("Base")
                n = int(seg.fim) - int(seg.ini)
                ui_curto(self.info, "%s → %s · %s" % (fmt(p.tempo_base(seg.ini)), fmt(p.tempo_base(seg.fim)),
                                                   core.fmt_duracao(float(Fraction(n) / fps))),
                      _t("%d quadros\nSai do arquivo base sem recodificar (só os quadros perto de uma emenda podem ser "
                      "recodificados, se for preciso).") % n)
                ui_curto(self.b_rem, _t("Cortar"), _t("Cortar este pedaço do filme"))
                return
            fo = p.fonte(seg.fonte)
            an = (fo.analise or {}) if fo else {}
            por_cima = seg.por_cima()
            for b in self.b_ini + self.b_fim:
                b.setEnabled(not por_cima)
            self.g_leg.setVisible(not por_cima)
            if seg.editada:
                ui_curto(self.b_rem, _t("↺ Análise"), _t("Voltar este pedaço ao da análise"))
            elif por_cima:
                ui_curto(self.b_rem, _t("Tirar de cima"), _t("Desligar \"por cima\" desta fonte"))
                self.titulo.setText(_t("Por cima: %s") % (fo.nome if fo else "?"))
                ui_curto(self.info, _t("Imagem e som da fonte"), _t("Neste pedaço a fonte está por cima da base: a imagem e o som dela entram no filme, "
                                  "no mesmo tempo da base (os pedaços são refeitos sozinhos pela análise; o começo e o "
                                  "fim não precisam de ajuste). Para ver a base de novo aqui, desligue \"por cima\" na "
                                  "faixa da fonte."))
            else:
                ui_curto(self.b_rem, _t("Remover"), _t("Remover a cena"))
                self.titulo.setText(seg.nome or _t("Cena inserida"))
                ui_curto(self.info, _t("Fonte: %s") % (fo.nome if fo else "?"), fo.caminho if fo else "")
            self.ed_nome.setText(seg.nome or "")
            self.lb_ini.setText(fmt(seg.ini))
            self.lb_fim.setText(fmt(seg.fim))
            antes, depois = p.ponto_na_base(seg)
            if antes is not None:
                self.lb_ponto.setText(_t("%s · q%d") % (fmt(p.tempo_base(depois.ini)), depois.ini))
                for b in self.b_ponto:
                    b.setEnabled(True)
            else:
                self.lb_ponto.setText(_t("substitui") if seg.substitui else "-")
                for b in self.b_ponto:
                    b.setEnabled(False)
            n = p.quadros_segmento(seg)
            ui_curto(self.lb_dur, core.fmt_duracao(float(Fraction(n) / fps)), _t("%d quadros") % n)
            modo = (seg.enquadramento or {}).get("modo", "auto")
            self.cb_enq.setCurrentIndex(max(0, self.cb_enq.findData(modo)))
            self.ck_igualar.setChecked(bool(fo.igualar) if fo else True)
            self.w_manual.setVisible(modo == "manual")
            if modo == "manual":
                e = seg.enquadramento
                for sp, k, pad in ((self.sp_zoom, "zoom", 100), (self.sp_prop, "prop", 100), (self.sp_dx, "dx", 0),
                                   (self.sp_dy, "dy", 0)):
                    sp.setValue(e.get(k, pad))
            self._texto_enq()
            self.cb_entrel.setCurrentIndex(max(0, self.cb_entrel.findData(seg.entrelacamento or "auto")))
            # som
            while self.l_som.rowCount():
                self.l_som.removeRow(0)
            self.lb_vel = QLabel("")
            self.lb_vel.setWordWrap(True)
            r = core.velocidade_segmento(p, seg)
            av = an.get("av_desloc", 0.0)
            txt = (_t("Velocidade: ×%.5f") % r).replace(".", VIRGULA)
            if abs(r - 1) > 1e-6:
                txt += " (%s)" % (_t("fonte PAL acelerada: volta para a velocidade do filme") if r > 1 else _t("fonte mais lenta"))
            if getattr(seg, "reverso", False):
                txt += _t("\nDe trás para frente (a edição da base toca este pedaço da fonte ao contrário).")
            if av:
                txt += _t("\nO som da fonte está %d ms %s em relação à imagem dela: corrigido.") % (
                    round(abs(av) * 1000), _t("atrasado") if av > 0 else _t("adiantado"))
            ui_curto(self.lb_vel, ("×%.5f" % r).replace(".", VIRGULA) + (_t(" · ◀ ao contrário") if getattr(seg, "reverso", False) else "") +
                  (" · %+d ms" % round(-av * 1000) if av else ""), txt)
            self.l_som.addRow(self.lb_vel)
            self.cb_tom = combo_estreito(QComboBox())
            ui_opcao(self.cb_tom, _t("Tom natural"), "fita", _t("Tom natural (como uma fita: desfaz o PAL)"))
            ui_opcao(self.cb_tom, _t("Manter tom"), "tempo", _t("Manter o tom (atempo)"))
            self.cb_tom.setCurrentIndex(0 if (seg.tom or "fita") == "fita" else 1)
            self.cb_tom.currentIndexChanged.connect(self._tom)
            if abs(r - 1) > 1e-6:
                self.l_som.addRow(ui_rotulo(_t("Tom:"), _t("Correção do som")), self.cb_tom)
            self.combos_som = []
            fonte = None
            try:
                fonte = core.sondar(fo.caminho, self.j.ferr) if fo else None
            except Exception:
                fonte = None
            for fx in [x for x in p.faixas if x.tipo == "audio" and x.manter]:
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                cb = combo_estreito(QComboBox(), 14)
                if fonte is not None:
                    for a in fonte.audios:
                        cb.addItem(a.rotulo(), a.pos)
                cb.addItem(_t("Silêncio"), -1)
                esc = render.escolha_audio(p, seg, fx, self.j.ferr)
                cb.setCurrentIndex(cb.findData(-1 if esc is None else esc["faixa"]))
                sp = QDoubleSpinBox()
                sp.setRange(-24, 24)
                sp.setDecimals(1)
                sp.setSuffix(" dB")
                sp.setValue(float(esc.get("ganho_db", 0.0)) if esc else 0.0)
                sp.setToolTip(_t("Ganho do som da cena (o automático iguala o volume da fonte ao da base)"))
                h.addWidget(cb, 1)
                h.addWidget(sp)
                cb.currentIndexChanged.connect(lambda _=0, fx=fx, cb=cb, sp=sp: self._som(fx, cb, sp))
                sp.valueChanged.connect(lambda _=0, fx=fx, cb=cb, sp=sp: self._som(fx, cb, sp))
                self.l_som.addRow((fx.titulo or fx.idioma or fx.id) + ":", w)
                self.combos_som.append((fx, cb, sp))
            self.ed_leg.setText(seg.legenda or "")
        finally:
            self._ocupado = False

    def _texto_enq(self):
        s = self.seg
        p = self.j.projeto
        try:
            fo = p.fonte(s.fonte)
            fonte = core.sondar(fo.caminho, self.j.ferr)
            t = render.enquadramento_do_segmento(p, s, fonte, self.j.ferr)
            txt = imagem.descrever(t, fonte.video, p.filme.video)
            if t.get("metodo") == "aspecto da cena":
                txt += _t(" · pela proporção desta cena")
            elif t.get("modo", "auto") == "auto" and not s.enquadramento:
                txt += " · " + texto_origem_imagem(fo)
            ui_curto(self.lb_enq, "%dx%d" % (round(t["ex"] * fonte.video.largura), round(t["ey"] * fonte.video.altura)), txt)
        except Exception as e:
            self.lb_enq.setText(str(e))
        self._texto_aspecto()

    def _texto_aspecto(self):
        """A proporcao real medida (da cena, ou da fonte inteira) e, se for incerta, o caminho para o Manual."""
        s = self.seg
        p = self.j.projeto
        fo = p.fonte(s.fonte) if s is not None else None
        an = (fo.analise or {}) if fo else {}
        asp_c = aspecto.do_segmento(p, s) if s is not None else None
        asp_f = aspecto.Aspecto.de_json(an.get("aspecto"))
        por_cima = bool(s is not None and s.por_cima())
        self.b_asp.setVisible(not por_cima and fo is not None and fo.analise is not None)
        self.b_asp.setText(_t("Medir de novo") if asp_c is not None else _t("Medir"))
        manual = (s.enquadramento or {}).get("modo") == "manual" if s is not None else False
        incerto = asp_c is not None and asp_c.incerto
        self.b_mao.setVisible(incerto and not manual and not por_cima)
        if asp_c is not None:
            txt = _t("Proporção desta cena: ") + asp_c.descrever()
            if incerto:
                txt += (_t("\nO automático fica com o enquadramento da fonte. Confira na imagem e, se precisar, use "
                        "Ajustar à mão."))
            elif aspecto.difere_da_fonte(asp_c, asp_f) and not manual:
                txt += _t("\nEsta cena tem outro enquadramento que o resto da fonte: o automático usa o dela.")
        elif asp_f is not None:
            txt = _t("Proporção da fonte: ") + asp_f.descrever()
        else:
            txt = ""
        asp = asp_c if asp_c is not None else asp_f
        ui_curto(self.lb_asp, "" if asp is None else "%s%s" % (
            "⚠ " if incerto else "", aspecto.nome_proporcao(asp.dar_corrigido()) if asp.sar_corrigido else
            (asp.nome_util or aspecto.nome_proporcao(asp.dar_util))), txt)
        self.lb_asp.setStyleSheet("color:#e0b050;" if incerto else "color:#aaa;")

    def _medir_aspecto(self):
        s = self.seg
        p = self.j.projeto
        fo = p.fonte(s.fonte) if s is not None else None
        if fo is None or s.tipo != "fonte":
            return
        ferr = self.j.ferr
        ini, fim = float(s.ini), float(s.fim)

        def trabalho(msg, prog, cancelar):
            fonte = core.sondar(fo.caminho, ferr)
            return aspecto.analisar_cena(ferr, fonte, ini, fim, fo.analise, cancelar=cancelar)

        def pronto(asp):
            if s not in p.linha:
                return
            self.j.guardar_desfazer()
            s.aspecto = asp.para_json()
            p.alterado = True
            self.j.escrever(_t("Proporção da cena \"%s\": %s") % (s.nome or _t("sem nome"), asp.descrever()))
            self.mostrar(s)
            self._avisar("imagem")
        self.j.rodar(_t("Medindo a proporção da cena \"%s\"") % (s.nome or _t("sem nome")), trabalho, pronto)

    # ---------- edicoes
    def _avisar(self, o_que):
        if not self._ocupado:
            self.mudou.emit(o_que)

    def _nome(self):
        if self.seg is not None and not self._ocupado:
            self.j.guardar_desfazer()
            self.seg.nome = self.ed_nome.text().strip()
            self.titulo.setText(self.seg.nome or _t("Cena inserida"))
            self._avisar("nome")

    def _passo_fonte(self):
        fo = self.j.projeto.fonte(self.seg.fonte)
        try:
            f = core.sondar(fo.caminho, self.j.ferr)
            return 1.0 / float(f.video.fps or 25)
        except Exception:
            return 0.04

    def _ajustar_ini(self, d):
        s = self.seg
        novo = round(float(s.ini) + d * self._passo_fonte(), 6)
        if novo < 0 or novo >= float(s.fim) - 0.04:
            return
        self.j.guardar_desfazer()
        s.ini = novo
        self.lb_ini.setText(fmt(s.ini))
        self._avisar("borda")
        self.mostrar(s)

    def _ajustar_fim(self, d):
        s = self.seg
        novo = round(float(s.fim) + d * self._passo_fonte(), 6)
        if novo <= float(s.ini) + 0.04:
            return
        self.j.guardar_desfazer()
        s.fim = novo
        self._avisar("borda")
        self.mostrar(s)

    def _ajustar_ponto(self, d):
        self.j.guardar_desfazer()
        if self.j.projeto.mover_ponto(self.seg, d):
            self._avisar("ponto")
            self.mostrar(self.seg)

    def _igualar(self, sim):
        if self._ocupado or self.seg is None:
            return
        self.j.definir_igualar(self.j.projeto.fonte(self.seg.fonte), sim)

    def _enq(self):
        if self._ocupado or self.seg is None:
            return
        self.j.guardar_desfazer()
        modo = self.cb_enq.currentData()
        if modo == "auto":
            self.seg.enquadramento = None
        elif modo == "manual":
            self.seg.enquadramento = {"modo": "manual", "zoom": 100.0, "prop": 100.0, "dx": 0.0, "dy": 0.0}
            self._manual()
        else:
            self.seg.enquadramento = {"modo": modo}
        self.w_manual.setVisible(modo == "manual")
        self._texto_enq()
        self._avisar("imagem")

    def _manual(self):
        if self._ocupado or self.seg is None or self.cb_enq.currentData() != "manual":
            return
        p = self.j.projeto
        s = self.seg
        fo = p.fonte(s.fonte)
        base = (fo.analise or {}).get("enquadramento") if fo else None
        fonte = core.sondar(fo.caminho, self.j.ferr)
        if not base:
            ba = [0, 0, p.filme.video.largura, p.filme.video.altura]
            fa = [0, 0, fonte.video.largura, fonte.video.altura]
            base = imagem.transformacao(p.filme.video, ba, fonte.video, fa, "encaixar")
            base.update(base_ativa=ba, fonte_ativa=fa)
        z, pr = self.sp_zoom.value() / 100.0, self.sp_prop.value() / 100.0
        ex = base["ex"] * z * pr ** 0.5
        ey = base["ey"] * z / pr ** 0.5
        W, H = p.filme.video.largura, p.filme.video.altura
        cx = (W / 2.0 - base["tx"]) / base["ex"]
        cy = (H / 2.0 - base["ty"]) / base["ey"]
        tx = W / 2.0 - ex * cx + self.sp_dx.value()
        ty = H / 2.0 - ey * cy + self.sp_dy.value()
        s.enquadramento = {"modo": "manual", "ex": ex, "ey": ey, "tx": tx, "ty": ty, "zoom": self.sp_zoom.value(),
                           "prop": self.sp_prop.value(), "dx": self.sp_dx.value(), "dy": self.sp_dy.value(),
                           "base_ativa": base.get("base_ativa"), "fonte_ativa": base.get("fonte_ativa")}
        self._texto_enq()
        self._avisar("imagem")

    def _entrel(self):
        if self._ocupado or self.seg is None:
            return
        self.j.guardar_desfazer()
        self.seg.entrelacamento = self.cb_entrel.currentData()
        self._avisar("imagem")

    def _tom(self):
        if self._ocupado or self.seg is None:
            return
        self.seg.tom = self.cb_tom.currentData()
        self._avisar("som")

    def _som(self, fx, cb, sp):
        if self._ocupado or self.seg is None:
            return
        d = dict(self.seg.audio or {})
        if cb.currentData() == -1:
            d[fx.id] = {"silencio": 1}
        else:
            d[fx.id] = {"faixa": int(cb.currentData()), "ganho_db": float(sp.value())}
        self.seg.audio = d
        self._avisar("som")

    def _legenda(self):
        arq, _ = QFileDialog.getOpenFileName(self, _t("Legenda da cena (.srt no tempo da fonte)"),
                                            self.j.pasta_inicial(), _t("Legendas SRT (*.srt)"))
        if arq:
            self._definir_legenda(arq)

    def _definir_legenda(self, arq):
        if self.seg is None:
            return
        self.seg.legenda = arq
        self.ed_leg.setText(arq)
        self._avisar("legenda")


# ============================================================ comparar as duas versoes de uma cena (1.4.1)
def quadro_de_arquivo(ferr, caminho, t, largura, altura):
    """QImage do quadro de um arquivo curto (a previa da comparacao) no tempo t, ou None."""
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-ss", core.dec(max(0.0, t), 3), "-i", caminho,
           "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=%d:%d,format=rgb24" % (largura, altura),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    rc, dados, err = core.rodar_bytes(cmd, None)
    tam = largura * altura * 3
    if len(dados) < tam:
        return None
    return QImage(dados[:tam], largura, altura, largura * 3, QImage.Format.Format_RGB888).copy()


class DialogoComparar(QDialog):
    """
    As duas versoes de uma cena 'diferente', lado a lado e na MESMA MINUTAGEM: o tempo conta do comeco da versao
    (0:00 = onde a base e a fonte comecam a ser diferentes), com 2 s antes e depois para ver as emendas.

      * em video: as duas tocam juntas; o som e o de uma delas (escolha em "Ouvir"); a barra mexe nas duas;
      * em imagens: 7 quadros de cada uma, nos mesmos pontos (2 s antes, comeco, 25%, 50%, 75%, fim, 2 s depois).

    Cada versao sai como no arquivo final (mesmo enquadramento, mesmas emendas e mesmo som). Os botoes de baixo
    escolhem qual fica no filme.
    """
    PONTOS = ((_t("2 s antes"), "antes"), (_t("começo"), 0.0), ("25%", 0.25), ("50%", 0.5), ("75%", 0.75),
              ("fim", 1.0), (_t("2 s depois"), "depois"))
    chegou = Signal(object, object)            # (alvo, dado)

    def __init__(self, janela, fo, c):
        super().__init__(janela)
        self.j, self.fo, self.c = janela, fo, c
        self.dados = None
        self._cancelar = threading.Event()
        self._largura = 480
        self._altura = 360
        self.setWindowTitle(_t("Comparar — %s") % fo.nome)
        self.resize(1100, 820)
        lay = QVBoxLayout(self)
        t = ui_curto(QLabel(), "<b>%s</b>" % html.escape(cena_curta(c)),
                  _t("%s\nAs duas versões na mesma minutagem: 0:00 é onde a base e a fonte começam a ser diferentes. Cada "
                  "uma aparece como vai sair no filme, com 2 s antes e depois para você ver as emendas.")
                  % sinc.descrever_cena(c))
        t.setWordWrap(True)
        lay.addWidget(t)
        g = QGridLayout()
        self.lb_titulo = {}
        self.tela = {}
        for col, lado, nome in ((0, "base", "Base"), (1, "fonte", fo.nome)):
            lb = QLabel("<b>%s</b>" % html.escape(nome))
            lb.setWordWrap(True)
            self.lb_titulo[lado] = lb
            g.addWidget(lb, 0, col)
            im = Imagem(_t("Preparando..."))
            im.setMinimumSize(360, 220)
            self.tela[lado] = im
            g.addWidget(im, 1, col)
        g.setRowStretch(1, 1)
        lay.addLayout(g, 3)
        hc = QHBoxLayout()
        self.b_tocar = QPushButton(_t("▶ Tocar"))
        self.b_tocar.clicked.connect(self.tocar_ou_parar)
        hc.addWidget(self.b_tocar)
        hc.addWidget(QLabel(_t("Ouvir:")))
        self.cb_ouvir = QComboBox()
        self.cb_ouvir.addItem("Base", "base")
        self.cb_ouvir.addItem(_t("Fonte"), "fonte")
        self.cb_ouvir.currentIndexChanged.connect(self._trocar_som)
        hc.addWidget(self.cb_ouvir)
        self.barra = QSlider(Qt.Orientation.Horizontal)
        self.barra.setEnabled(False)
        self.barra.sliderReleased.connect(self._barra_solta)
        self.barra.valueChanged.connect(self._barra_mudou)
        hc.addWidget(self.barra, 1)
        self.lb_tempo = QLabel("")
        self.lb_tempo.setMinimumWidth(150)
        hc.addWidget(self.lb_tempo)
        lay.addLayout(hc)
        # tira de imagens: mesmas posicoes nas duas
        w_tira = QWidget()
        w_tira.setFixedHeight(236)
        gi = QGridLayout(w_tira)
        gi.setContentsMargins(0, 4, 0, 4)
        gi.setSpacing(4)
        self.mini = {"base": [], "fonte": []}
        gi.addWidget(QLabel(""), 0, 0)
        for k, (rot, _) in enumerate(self.PONTOS):
            lb = QLabel(rot)
            lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lb.setStyleSheet("color:#aaa;")
            gi.addWidget(lb, 0, k + 1)
        for r, lado, nome in ((1, "base", "Base"), (2, "fonte", _t("Fonte"))):
            gi.addWidget(QLabel(nome), r, 0)
            for k in range(len(self.PONTOS)):
                im = Imagem("")
                im.setMinimumSize(110, 96)
                self.mini[lado].append(im)
                gi.addWidget(im, r, k + 1)
        gi.setRowStretch(1, 1)
        gi.setRowStretch(2, 1)
        lay.addWidget(w_tira)
        self.lb_estado = ui_curto(QLabel(""), _t("Preparando…"), _t("Preparando as duas versões (como vão sair no filme)..."))
        self.lb_estado.setStyleSheet("color:#aaa;")
        self.lb_estado.setWordWrap(True)
        lay.addWidget(self.lb_estado)
        hb = QHBoxLayout()
        self.b_base = ui_curto(QPushButton(""), "Base", _t("Manter a base"))
        self.b_base.clicked.connect(lambda: self._escolher(False))
        self.b_fonte = ui_curto(QPushButton(""), _t("Fonte"), _t("Usar a versão da fonte"))
        self.b_fonte.clicked.connect(lambda: self._escolher(True))
        b_fechar = QPushButton(_t("Fechar"))
        b_fechar.clicked.connect(self.reject)
        for b in (self.b_base, self.b_fonte):
            b.setEnabled(False)
            hb.addWidget(b)
        hb.addStretch(1)
        hb.addWidget(b_fechar)
        lay.addLayout(hb)
        marcada = any(s.cena == c["id"] and s.fonte == fo.id for s in janela.projeto.linha)
        (self.b_fonte if marcada else self.b_base).setText(
            (_t("Fonte") if marcada else "Base") + "  ✓")
        # tocar
        self.player = ReprodutorAudio(self)
        self.player.falhou.connect(lambda m: self.lb_estado.setText(_t("Som: %s") % m))
        self.player.mudou.connect(self._estado_player)
        self.img = {"base": ImagemAoTocar(), "fonte": ImagemAoTocar()}
        self._relogio = QTimer(self)
        self._relogio.setInterval(30)
        self._relogio.timeout.connect(self._passo)
        self.chegou.connect(self._chegou)
        threading.Thread(target=self._preparar, daemon=True).start()

    # ---------- preparo (linha de execucao)
    def _preparar(self):
        j = self.j
        try:
            os.makedirs(PASTA_PREVIA, exist_ok=True)
            d = render.preparar_comparacao(j.ferr, j.projeto, self.fo.id, self.c, PASTA_PREVIA,
                                           largura=self._largura, cancelar=self._cancelar,
                                           msg=lambda t: self.chegou.emit("msg", t))
            f = core.sondar(d["base"]["arquivo"], j.ferr, cache=False)
            w = self._largura
            h = max(2, int(round(w * f.video.altura / float(f.video.largura) / 2)) * 2)
            self._altura = h
            self.chegou.emit("pronto", d)
            for lado in ("base", "fonte"):
                x = d[lado]
                for k, (_, ponto) in enumerate(self.PONTOS):
                    if self._cancelar.is_set():
                        return
                    if ponto == "antes":
                        t = max(0.0, x["ini"] - render.MARGEM_COMPARAR)
                    elif ponto == "depois":
                        t = min(x["total"] - 0.05, x["fim"] + render.MARGEM_COMPARAR - 0.05)
                    else:
                        t = x["ini"] + ponto * max(0.0, x["fim"] - x["ini"] - 0.04)
                    self.chegou.emit(("mini", lado, k), quadro_de_arquivo(j.ferr, x["arquivo"], t, 240,
                                                                          max(2, h * 240 // w // 2 * 2)))
            self.chegou.emit("telas", None)
        except core.Cancelado:
            return
        except Exception as e:
            self.chegou.emit("erro", str(e))

    def _chegou(self, alvo, dado):
        if alvo == "msg":
            self.lb_estado.setText(dado)
        elif alvo == "erro":
            ui_curto(self.lb_estado, _t("⚠ Sem comparação"), _t("Não consegui preparar a comparação: %s") % dado)
            for lado in ("base", "fonte"):
                self.tela[lado].limpar(_t("(sem prévia)"))
        elif alvo == "pronto":
            self.dados = dado
            for lado, nome in (("base", "Base"), ("fonte", self.fo.nome)):
                x = dado[lado]
                self.lb_titulo[lado].setText(
                    "<b>%s</b><br><span style='color:#9aa0b4'>%s → %s · %s</span>" % (
                        html.escape(nome), fmt(x["minutagem"]), fmt(x["minutagem"] + x["duracao"]),
                        fmt_curto(x["duracao"])))
            g0, g1 = self._limites()
            self.barra.setRange(int(round(g0 * 10)), int(round(g1 * 10)))
            self.barra.setValue(0)
            self.barra.setEnabled(True)
            for b in (self.b_base, self.b_fonte):
                b.setEnabled(True)
            dif = dado["fonte"]["duracao"] - dado["base"]["duracao"]
            ui_curto(self.lb_estado, _t("✓ fonte %s s") % ("%+.2f" % dif).replace(".", VIRGULA) if abs(dif) >= 0.02 else
                  _t("✓ mesma duração"),
                  _t("Pronto. A versão da fonte é %s s %s que a da base. Toque as duas ou arraste a barra; a tira "
                  "de imagens mostra os mesmos pontos das duas.") % (("%.2f" % abs(dif)).replace(".", VIRGULA),
                                                                 _t("mais longa") if dif > 0 else _t("mais curta"))
                  if abs(dif) >= 0.02 else _t("Pronto. As duas versões têm a mesma duração."))
            self._mostrar_em(0.0)
        elif isinstance(alvo, tuple) and alvo[0] == "mini":
            if dado is not None:
                self.mini[alvo[1]][alvo[2]].definir(dado, "")
        elif isinstance(alvo, tuple) and alvo[0] == "tela":
            if dado is not None:
                self.tela[alvo[1]].definir(dado, "")

    # ---------- relogio comum: g = segundos desde o comeco da versao (negativo = antes dela)
    def _limites(self):
        d = self.dados
        g0 = -max(d[l]["ini"] for l in ("base", "fonte"))
        g1 = max(d[l]["total"] - d[l]["ini"] for l in ("base", "fonte"))
        return g0, g1

    def _rotulo(self, g):
        self.lb_tempo.setText(("−" if g < 0 else "") + ("%.1f s" % abs(g)).replace(".", VIRGULA) +
                              (_t(" antes") if g < 0 else ""))

    def _mostrar_em(self, g):
        """Os quadros das duas versoes no mesmo ponto g (parado)."""
        if self.dados is None:
            return
        self._rotulo(g)
        j, w, h = self.j, self._largura, self._altura
        for lado in ("base", "fonte"):
            x = self.dados[lado]
            t = min(max(0.0, x["ini"] + g), max(0.0, x["total"] - 0.05))

            def fazer(lado=lado, t=t, x=x):
                self.chegou.emit(("tela", lado), quadro_de_arquivo(j.ferr, x["arquivo"], t, w, h))
            threading.Thread(target=fazer, daemon=True).start()

    def _barra_mudou(self, v):
        if not self.barra.isSliderDown():
            return
        self._rotulo(v / 10.0)

    def _barra_solta(self):
        g = self.barra.value() / 10.0
        if self._tocando():
            self._tocar_de(g)
        else:
            self._mostrar_em(g)

    def tocar_ou_parar(self):
        if self.dados is None:
            return
        if self._tocando():
            self._parar()
            return
        g0, g1 = self._limites()
        g = self.barra.value() / 10.0
        if g >= g1 - 0.2:
            g = g0
        self._tocar_de(g)

    def _tocar_de(self, g):
        d, ferr = self.dados, self.j.ferr
        g0, g1 = self._limites()
        lado = self.cb_ouvir.currentData()
        x = d[lado]
        fps = min(30.0, float(self.j.projeto.fps()))
        for l in ("base", "fonte"):
            self.img[l].parar()
            self.img[l].iniciar(ferr, d[l]["arquivo"], self._largura, self._altura, fps)
        self._fps_img = fps
        t_local = x["ini"] + g
        cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error"]
        f = core.sondar(x["arquivo"], ferr, cache=False)
        if f.audios:
            cmd += ["-ss", core.dec(max(0.0, t_local), 3), "-i", x["arquivo"], "-map", "0:a:0", "-af", "apad"]
            if t_local < 0:
                cmd[cmd.index("-af") + 1] = "adelay=%d:all=1,apad" % int(round(-t_local * 1000))
        else:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        cmd += ["-t", core.dec(max(0.1, g1 - g), 3), "-ac", "2", "-ar", "48000", "-f", "s16le",
                "-acodec", "pcm_s16le", "pipe:1"]
        self._mudo = None
        if not self.player.tocar(cmd, g):
            # sem saida de som: as imagens andam pelo relogio do computador
            self._mudo = (time.monotonic(), g)
            self.b_tocar.setText(_t("■ Parar"))
        self._relogio.start()

    def _trocar_som(self):
        if self.player.tocando():
            self._tocar_de(self.player.tempo_atual())

    def _tocando(self):
        return self.player.tocando() or getattr(self, "_mudo", None) is not None

    def _passo(self):
        if not self._tocando() or self.dados is None:
            return
        mudo = getattr(self, "_mudo", None)
        g = (mudo[1] + time.monotonic() - mudo[0]) if mudo else self.player.tempo_atual()
        self._rotulo(g)
        if not self.barra.isSliderDown():
            self.barra.blockSignals(True)
            self.barra.setValue(int(round(g * 10)))
            self.barra.blockSignals(False)
        for lado in ("base", "fonte"):
            # as imagens sao decodificadas desde o comeco da previa; o ponto g fica em ini + g em cada uma
            im = self.img[lado].quadro_para(self.dados[lado]["ini"] + g)
            if im is not None:
                self.tela[lado].definir(im, "")
        if g >= self._limites()[1]:
            self._parar()

    def _parar(self):
        if getattr(self, "_mudo", None) is not None:
            self._mudo = None
            self._estado_player(False)
        self.player.parar()

    def _estado_player(self, tocando):
        self.b_tocar.setText(_t("■ Parar") if tocando else _t("▶ Tocar"))
        if not tocando:
            self._relogio.stop()
            for l in ("base", "fonte"):
                self.img[l].parar()

    def _escolher(self, fonte):
        self._fechar_tudo()
        self.j.alternar_cena(self.fo, self.c, fonte)
        self.j.escrever(_t("Comparação: %s — ficou %s.") % (sinc.descrever_cena(self.c),
                                                       _t("a versão da fonte") if fonte else _t("a base")))
        self.accept()

    def _fechar_tudo(self):
        self._cancelar.set()
        self._mudo = None
        self.player.parar(silencioso=True)
        self._relogio.stop()
        for l in ("base", "fonte"):
            self.img[l].parar()

    def done(self, r):
        self._fechar_tudo()
        if self.dados:
            for l in ("base", "fonte"):
                for ext in ("", ".v.mkv", ".a.flac"):
                    try:
                        os.remove(self.dados[l]["arquivo"] + ext)
                    except OSError:
                        pass
        super().done(r)


# ============================================================ janela de gerar
class DialogoGerar(QDialog):
    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela
        self.tarefa = None
        self.setWindowTitle(_t("Gerar o fan edit"))
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        p = janela.projeto
        f = QFormLayout()
        h = QHBoxLayout()
        self.ed_saida = QLineEdit(self._sugestao())
        b = QPushButton(_t("Escolher…"))
        b.clicked.connect(self._escolher)
        h.addWidget(self.ed_saida, 1)
        h.addWidget(b)
        f.addRow(_t("Arquivo:"), h)
        self.ed_titulo = QLineEdit(p.opcoes.get("titulo") or "")
        self.ed_titulo.setPlaceholderText(_t("opcional"))
        f.addRow(_t("Título:"), self.ed_titulo)
        # qualidade dos quadros recodificados: sem perda ate 5 GB (videoclipes); CRF so para remuxes maiores. Os
        # textos dependem do formato do arquivo copiado (HEVC: lossless; H.264: perda minima), ver _atualizar_qualidade
        hq = QHBoxLayout()
        self.cb_qual = QComboBox()
        self.cb_qual.addItem(_t("Sem perda"), "sem_perda")
        self.cb_qual.addItem(_t("Quase"), "minima")
        self._codecs = {"base": p.filme.video.codec}
        q = p.opcoes.get("qualidade")
        self.cb_qual.setCurrentIndex(1 if q == "minima" else 0)
        self.sp_crf = QSpinBox()
        self.sp_crf.setRange(8, 26)
        self.sp_crf.setPrefix("CRF ")
        self.sp_crf.setValue(int(p.opcoes.get("crf", 14)))
        self.sp_crf.setToolTip(ui_dica(_t("Base de mais de 5 GB (o remux de um filme): os quadros recodificados (cenas inseridas "
                               "e pontes) usam CRF. Menor = melhor e maior. 14 é visualmente sem perda.")))
        self.lb_qual = QLabel("")
        self.lb_qual.setStyleSheet("color:#aaa;")
        hq.addWidget(self.cb_qual, 1)
        hq.addWidget(self.sp_crf)
        hq.addWidget(self.lb_qual)
        f.addRow(ui_rotulo(_t("Qualidade:"), _t("Qualidade das cenas (só o que é recodificado)")), hq)
        self.cb_preset = QComboBox()
        for x in ("slow", "medium", "fast", "slower", "veryslow"):
            self.cb_preset.addItem(x)
        self.cb_preset.setCurrentText(p.opcoes.get("preset", "slow"))
        f.addRow(ui_rotulo(_t("Codificador:"), _t("Velocidade do codificador:")), self.cb_preset)
        self.ck_caps = ui_curto(QCheckBox(""), _t("Capítulos"), _t("Criar um capítulo no começo de cada cena inserida"))
        self.ck_caps.setChecked(bool(p.opcoes.get("capitulos_cenas")))
        f.addRow("", self.ck_caps)
        self.ck_conf = ui_curto(QCheckBox(""), _t("Conferir"), _t("Conferir o arquivo no fim (emendas e cenas quadro a quadro, áudio da base)"))
        self.ck_conf.setChecked(True)
        f.addRow("", self.ck_conf)
        # formato do video final: o da base ou o de uma fonte "por cima" (a de melhor imagem vira a copiada sem perda)
        self.cb_formato = QComboBox()
        self.cb_formato.addItem("Base · %s" % lt.resumo_video(p.filme.video), "base")
        melhor, area_melhor = "base", p.filme.video.largura * p.filme.video.altura
        for i, fo in enumerate(p.fontes):
            if not (fo.sobrepor and fo.analise and p.sobrepoe(fo.id)):
                continue
            try:
                v = core.sondar(fo.caminho, janela.ferr).video
            except core.ErroFanEdit:
                continue
            if v is None or v.codec not in core.VIDEO_SUPORTADO:
                # 1.5: so os formatos que o EternalFanEdit copia sem recodificar (antes aparecia e dava erro ao gerar)
                continue
            self.cb_formato.addItem(_t("Fonte %d · %s · %s") % (i + 1, fo.nome, lt.resumo_video(v)),
                                    fo.id)
            self._codecs[fo.id] = v.codec
            if v.largura * v.altura > area_melhor:
                melhor, area_melhor = fo.id, v.largura * v.altura
        # 1.4: com a qualidade medida (EternalQuality), o formato e o da copia de melhor imagem, e nao o de maior
        # resolucao (uma fonte ampliada, como um VHS salvo em 1440x1080, tem mais pixels e menos imagem)
        pela_qualidade = qual.formato_padrao(p)
        if pela_qualidade is not None and self.cb_formato.findData(pela_qualidade) >= 0:
            melhor = pela_qualidade
        escolha = p.opcoes.get("formato", melhor)
        self.cb_formato.setCurrentIndex(max(0, self.cb_formato.findData(escolha if self.cb_formato.findData(escolha)
                                                                          >= 0 else melhor)))
        self.cb_formato.setToolTip(ui_dica(_t("O arquivo escolhido aqui é copiado SEM recodificar onde ele aparece; o resto é "
                                   "recodificado (em alta qualidade) no formato dele.\nUse o de uma fonte \"por "
                                   "cima\" quando ela tem a imagem melhor que a base (ex.: base VHS, fonte remux).")))
        if self.cb_formato.count() > 1:
            f.addRow(ui_rotulo(_t("Formato:"), _t("Vídeo final no formato de:")), self.cb_formato)
        self.cb_formato.currentIndexChanged.connect(self._atualizar_qualidade)
        self._atualizar_qualidade()
        # moldura do video final (1.3.3): sem as bordas pretas, em 4:3 cortando a sobra ou ajustando a proporcao
        self.medida = None
        self.tarefa_medir = None
        self.cb_moldura = QComboBox()
        self.cb_moldura.setToolTip(
            ui_dica(_t("Tira as bordas pretas em volta da imagem e, se quiser, enche um quadro 4:3.\n"
            "• Cortando a sobra: corta um pouquinho dos lados (ou de cima e de baixo) para dar 4:3, sem esticar nada. "
            "Numa captura de TV, a sobra dos lados é a margem que fica fora do quadro 4:3 (e que as TVs de tubo "
            "escondiam).\n"
            "• Ajustando a proporção: muda só o formato do pixel (nenhum pixel é refeito; o player estica na tela). "
            "Só é oferecido até 3% de diferença: acima disso a imagem ficaria esticada artificialmente.\n"
            "A imagem é medida de novo no vídeo pronto (num remux de várias fontes, cada trecho pode ter a imagem "
            "num lugar), e o corte é sempre por dentro: não sobra faixa preta.\n"
            "Cortar exige gravar o vídeo INTEIRO de novo, na qualidade escolhida acima: sem perda, cada pixel que "
            "fica sai idêntico (conferido quadro a quadro), mas o arquivo fica muito maior.")))
        self.lb_moldura = QLabel("")
        self.lb_moldura.setWordWrap(True)
        self.lb_moldura.setStyleSheet("color:#aaa;")
        f.addRow(ui_rotulo(_t("Moldura:"), _t("Imagem do vídeo final")), self.cb_moldura)
        f.addRow("", self.lb_moldura)
        self.cb_formato.currentIndexChanged.connect(self._medir_moldura)
        self._medir_moldura()
        lay.addLayout(f)
        self.prog = QProgressBar()
        self.prog.setRange(0, 1000)
        lay.addWidget(self.prog)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("font-family:monospace;")
        lay.addWidget(registro_compacto(self.log))
        lay.addWidget(self.log, 1)
        lay.addStretch(0)
        hb = QHBoxLayout()
        self.b_ir = QPushButton(_t("Gerar"))
        self.b_ir.setDefault(True)
        self.b_ir.clicked.connect(self.iniciar)
        self.b_cancelar = QPushButton(_t("Cancelar"))
        self.b_cancelar.clicked.connect(self.cancelar)
        self.b_pasta = QPushButton(_t("Pasta"))
        self.b_pasta.clicked.connect(self._abrir_pasta)
        self.b_pasta.setEnabled(False)
        self.b_fechar = QPushButton(_t("Fechar"))
        self.b_fechar.clicked.connect(self.close)
        for b in (self.b_ir, self.b_cancelar, self.b_pasta):
            hb.addWidget(b)
        hb.addStretch(1)
        hb.addWidget(self.b_fechar)
        lay.addLayout(hb)
        self.b_cancelar.setEnabled(False)

    def _grande(self):
        """O arquivo copiado sem perda (a base, ou a fonte do formato escolhido) tem mais de 5 GB?"""
        p = self.j.projeto
        formato = self.cb_formato.currentData() if hasattr(self, "cb_formato") else "base"
        caminho = p.filme.caminho
        if formato and formato != "base" and p.fonte(formato) is not None:
            caminho = p.fonte(formato).caminho
        try:
            return os.path.getsize(caminho) > render.LIMITE_CRF
        except OSError:
            return False

    def _atualizar_qualidade(self, *_):
        grande = self._grande()
        self.cb_qual.setVisible(not grande)
        self.sp_crf.setVisible(grande)
        ui_curto(self.lb_qual, "> 5 GB" if grande else "", _t("Remux de mais de 5 GB") if grande else "")
        formato = self.cb_formato.currentData() if hasattr(self, "cb_formato") else "base"
        codec = self._codecs.get(formato or "base", self._codecs["base"])
        compativel = (_t("Quase sem perda e compatível: CRF 4 no perfil e no nível da própria base, com o limite de taxa "
                      "do Blu-ray. Diferença invisível; toca em tudo que toca a base (TVs, sticks)."))
        if codec in ("av1", "vp9"):
            compativel = (_t("Quase sem perda: %s CRF 4. Diferença invisível e um arquivo bem menor que o sem perda.") %
                          core.NOMES_VIDEO.get(codec, codec.upper()))
        if codec in ("mpeg2video", "mpeg1video"):
            self.cb_qual.setItemText(0, _t("Perda mínima"))
            self.cb_qual.setToolTip(
                ui_dica(_t("Perda mínima (MPEG-2 quantizador 1, ~50 dB): o mais perto de sem perda.\n"
                "O MPEG-2 não tem modo sem perda. As cenas e as pontes das emendas são gravadas com o menor "
                "quantizador (1), entrelaçadas como o vídeo (campo por campo), e conferidas quadro a quadro: "
                "diferença invisível (~50 dB). Tudo o que vem do arquivo MPEG-2 é copiado sem perda nenhuma.")))
            # 1.5.1: no MPEG-2 as duas opcoes davam o mesmo; a segunda some
            self.cb_qual.view().setRowHidden(1, True)
            if self.cb_qual.currentIndex() == 1:
                self.cb_qual.setCurrentIndex(0)
            return
        self.cb_qual.view().setRowHidden(1, False)
        if codec in render.LOSSLESS_EXATO:
            nome = core.NOMES_VIDEO.get(codec, codec.upper())
            self.cb_qual.setItemText(0, _t("Sem perda"))
            self.cb_qual.setToolTip(
                ui_dica(_t("Sem perda: as cenas e as pontes das emendas são gravadas em %s lossless e conferidas quadro a "
                "quadro (cada quadro sai idêntico ao calculado). O arquivo fica bem maior, e a taxa dessas partes "
                "passa do que alguns aparelhos aguentam.\n") % nome + compativel))
        else:
            self.cb_qual.setItemText(0, _t("Perda mínima"))
            self.cb_qual.setToolTip(
                ui_dica(_t("Perda mínima: o H.264 só tem modo sem perda no perfil High 4:4:4 Predictive, e depois de um trecho "
                "nesse perfil os players (VLC, mpv, MPC, Kodi: todos usam o decodificador do FFmpeg) erram a cor dos "
                "quadros copiados da base que vêm em seguida. Por isso as cenas e as pontes são gravadas com o menor "
                "quantizador do perfil da própria base (qp %d): 1 ou 2 níveis em 255 (acima de 60 dB), "
                "conferido quadro a quadro. O arquivo fica bem maior.\n") % render.QP_H264_SEM_PERDA + compativel))
        self.cb_qual.setItemText(1, _t("Quase · CRF 4") if codec in ("av1", "vp9") else _t("Quase · TV"))

    def _arquivo_do_formato(self):
        p = self.j.projeto
        formato = self.cb_formato.currentData() if hasattr(self, "cb_formato") else "base"
        if formato and formato != "base" and p.fonte(formato) is not None:
            return p.fonte(formato).caminho
        return p.filme.caminho

    def _medir_moldura(self, *_):
        """Mede (numa linha de execucao propria) onde esta a imagem do arquivo do formato escolhido."""
        if self.tarefa_medir is not None and self.tarefa_medir.isRunning():
            self.tarefa_medir.cancelar.set()
            self.tarefa_medir.wait(3000)
        self.medida = None
        self.cb_moldura.clear()
        self.cb_moldura.addItem(_t("Medindo…"), "base")
        self.cb_moldura.setEnabled(False)
        ui_curto(self.lb_moldura, _t("Medindo…"), _t("Medindo as bordas pretas da imagem (uns segundos)..."))
        caminho = self._arquivo_do_formato()
        ferr = self.j.ferr

        def trabalho(msg, prog, cancelar):
            filme = core.sondar(caminho, ferr)
            if not filme.n_quadros:
                core.medir_video(ferr, filme, cancelar)
            return aspecto.medir_moldura(ferr, filme, cancelar=cancelar)
        self.tarefa_medir = Tarefa(trabalho)
        self.tarefa_medir.ok.connect(self._moldura_medida)
        self.tarefa_medir.erro.connect(self._moldura_erro)
        self.tarefa_medir.start()

    def _moldura_escolhida(self):
        """A moldura escolhida, se ela pode (um item desligado nao vale: fica como a base)."""
        modo = self.cb_moldura.currentData() or "base"
        i = self.cb_moldura.currentIndex()
        item = self.cb_moldura.model().item(i) if i >= 0 else None
        return modo if (item is None or item.isEnabled()) else "base"

    def _moldura_erro(self, texto):
        if texto == "__cancelado__":
            return
        self.cb_moldura.setEnabled(True)
        ui_curto(self.lb_moldura, _t("⚠ Sem medida"), _t("Não deu para medir a imagem: %s") % texto.replace("__erro__", "").strip()[:300])

    def _moldura_medida(self, m):
        self.medida = m
        ops = aspecto.opcoes_moldura(m)
        rec = aspecto.moldura_recomendada(ops)
        self.cb_moldura.clear()
        modelo = self.cb_moldura.model()
        for modo in render.MOLDURAS:
            o = ops[modo]
            ui_opcao(self.cb_moldura, {"base": _t("Como está"), "bordas": _t("Sem bordas"), "cortar": _t("4:3 cortando"),
                                    "ajustar": _t("4:3 ajustando")}.get(modo, o["texto"]) + ("  ★" if modo == rec else ""), modo,
                  o["texto"] + (_t("  (recomendado)") if modo == rec else ""))
            if not o["pode"]:
                modelo.item(self.cb_moldura.count() - 1).setEnabled(False)
        escolha = self.j.projeto.opcoes.get("moldura") or "base"
        i = self.cb_moldura.findData(escolha)
        self.cb_moldura.setCurrentIndex(i if i >= 0 and ops.get(escolha, {}).get("pode") else 0)
        self.cb_moldura.setEnabled(True)
        txt = aspecto.descrever_moldura(m)
        if rec:
            txt += (_t(" Com a moldura, o vídeo inteiro é gravado de novo na qualidade acima: sem perda, o arquivo fica "
                    "bem maior (num clipe do YouTube, umas 30 vezes; quase sem perda, umas 10)."))
            formato = self.cb_formato.currentData() if hasattr(self, "cb_formato") else "base"
            if self._codecs.get(formato or "base", self._codecs["base"]) == "h264":
                txt += (_t(" No H.264 o vídeo inteiro sai sem perda de verdade (perfil High 4:4:4: toca no computador; "
                        "para TVs e sticks, use Quase sem perda)."))
        ui_curto(self.lb_moldura, _t("⚠ incerto") if m.get("incerto") else "%dx%d%s" % (
            m["area"][2], m["area"][3], _t(" · grava tudo de novo") if rec else ""), txt)

    def _sugestao(self):
        p = self.j.projeto
        raiz, _ = os.path.splitext(p.filme.caminho)
        return raiz + " (EternalFanEdit).mkv"

    def _escolher(self):
        arq, _ = QFileDialog.getSaveFileName(self, _t("Arquivo final"), self.ed_saida.text(), "Matroska (*.mkv)")
        if arq:
            if not arq.lower().endswith(".mkv"):
                arq += ".mkv"
            self.ed_saida.setText(arq)

    def _abrir_pasta(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.ed_saida.text())))

    def escrever(self, texto):
        self.log.appendPlainText(texto)

    def iniciar(self):
        saida = self.ed_saida.text().strip()
        if not saida:
            return
        if os.path.exists(saida):
            r = QMessageBox.question(self, NOME_APP, _t("O arquivo já existe. Substituir?\n\n%s") % saida)
            if r != QMessageBox.StandardButton.Yes:
                return
        p = self.j.projeto
        formato = self.cb_formato.currentData() or "base"
        qualidade = "crf" if self._grande() else (self.cb_qual.currentData() or "sem_perda")
        p.opcoes.update({"crf": self.sp_crf.value(), "preset": self.cb_preset.currentText(),
                         "capitulos_cenas": self.ck_caps.isChecked(), "titulo": self.ed_titulo.text().strip(),
                         "formato": formato, "qualidade": qualidade,
                         "moldura": self._moldura_escolhida()})
        conferir = self.ck_conf.isChecked()
        ferr = self.j.ferr
        self.log.clear()
        self.escrever("%s %s — %s" % (NOME_APP, VERSAO, core.versao_ffmpeg(ferr)))

        def trabalho(msg, prog, cancelar):
            alvo = p
            if formato != "base":
                # o video final no formato da fonte "por cima": ela vira a copiada sem perda, a base vira as cenas
                alvo = render.projeto_no_formato_da_fonte(ferr, p, formato, msg=msg, cancelar=cancelar)
            return render.gerar(ferr, alvo, saida, msg=msg, prog=prog, cancelar=cancelar, conferir=conferir)
        self.tarefa = Tarefa(trabalho)
        self.tarefa.msg.connect(self.escrever)
        self.tarefa.prog.connect(lambda f: self.prog.setValue(int(f * 1000)))
        self.tarefa.ok.connect(self._pronto)
        self.tarefa.erro.connect(self._erro)
        self.b_ir.setEnabled(False)
        self.b_cancelar.setEnabled(True)
        self.b_fechar.setEnabled(False)
        self.tarefa.start()

    def cancelar(self):
        if self.tarefa is not None:
            self.tarefa.cancelar.set()
            self.escrever(_t("Cancelando..."))

    def _fim(self):
        self.b_ir.setEnabled(True)
        self.b_cancelar.setEnabled(False)
        self.b_fechar.setEnabled(True)

    def _pronto(self, res):
        self._fim()
        self.prog.setValue(1000)
        self.b_pasta.setEnabled(True)
        m, s = divmod(int(res.segundos), 60)
        self.escrever(_t("\nPRONTO em %d min %02d s: %s") % (m, s, res.arquivo))
        QMessageBox.information(self, NOME_APP, _t("✓ Pronto\n\n%s\n\n%s") % (
            res.arquivo, res.plano.resumo() if res.plano else ""))

    def _erro(self, texto):
        self._fim()
        if texto == "__cancelado__":
            self.escrever(_t("Cancelado."))
            return
        if texto.startswith("__conferencia__"):
            QMessageBox.warning(self, NOME_APP, _t("⚠ A conferência encontrou problemas. O arquivo ficou como .parcial.mkv:\n\n") + texto[15:])
            return
        if texto.startswith("__erro__"):
            self.escrever(_t("ERRO: ") + texto[8:])
            QMessageBox.critical(self, NOME_APP, texto[8:])
            return
        self.escrever(texto)
        QMessageBox.critical(self, NOME_APP, _t("Erro inesperado. Veja o registro."))

    def closeEvent(self, ev):
        if self.tarefa is not None and self.tarefa.isRunning():
            ev.ignore()
            return
        if self.tarefa_medir is not None and self.tarefa_medir.isRunning():
            self.tarefa_medir.cancelar.set()
            self.tarefa_medir.wait(5000)
        ev.accept()


class Opcoes(QDialog):
    def __init__(self, janela):
        super().__init__(janela)
        self.setWindowTitle(_t("Opções"))
        self.j = janela
        lay = QFormLayout(self)
        lay.addRow("Idioma / Language:", seletor_de_idioma(
            janela, antes=self._ok, argumentos=lambda: [getattr(janela.projeto, "caminho", "")]))
        self.ed_ffmpeg = QLineEdit(janela.ferr.ffmpeg)
        self.ed_ffprobe = QLineEdit(janela.ferr.ffprobe)
        for ed, nome in ((self.ed_ffmpeg, "ffmpeg"), (self.ed_ffprobe, "ffprobe")):
            h = QHBoxLayout()
            h.addWidget(ed, 1)
            b = QPushButton("...")
            b.clicked.connect(lambda _=False, ed=ed, nome=nome: self._escolher(ed, nome))
            h.addWidget(b)
            lay.addRow(nome + ":", h)
        self.lb_versao = QLabel(core.versao_ffmpeg(janela.ferr))
        lay.addRow(_t("Versão:"), self.lb_versao)
        # 1.4: EternalQuality (qual copia tem a melhor imagem)
        self.ed_eq = QLineEdit(janela.cfg.value("eq_pasta", "") or "")
        self.ed_eq.setPlaceholderText(qual.achar() or _t("não encontrado"))
        h = QHBoxLayout()
        h.addWidget(self.ed_eq, 1)
        b = QPushButton("...")
        b.clicked.connect(self._escolher_eq)
        h.addWidget(b)
        lay.addRow("EternalQuality:", h)
        self.ck_eq = ui_curto(QCheckBox(""), _t("Comparar imagem ao analisar"), _t("Depois de analisar uma fonte, comparar a imagem dela com a da base (EternalQuality): "
                               "a melhor fica por cima; a pior só completa o que falta"))
        self.ck_eq.setChecked(janela.cfg.value("eq_auto", "true") not in ("false", False, "0"))
        lay.addRow("", self.ck_eq)
        b = ui_curto(QPushButton(""), _t("Limpar cache"), _t("Limpar o cache (sons já lidos)"))
        b.clicked.connect(self._cache)
        lay.addRow("", b)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def _escolher(self, ed, nome):
        arq, _ = QFileDialog.getOpenFileName(self, nome, "", _t("Programas (*.exe);;Todos (*)"))
        if arq:
            ed.setText(arq)

    def _escolher_eq(self):
        pasta = QFileDialog.getExistingDirectory(self, _t("Pasta do EternalQuality (a que tem o EternalQuality_comparar.py)"),
                                                 self.ed_eq.text() or qual.achar() or "")
        if pasta:
            if qual.motor_em(pasta) is None:
                QMessageBox.warning(self, NOME_APP, _t("Essa pasta não tem o EternalQuality (EternalQuality_comparar.py)."))
                return
            self.ed_eq.setText(pasta)

    def _cache(self):
        n = core.limpar_cache()
        QMessageBox.information(self, NOME_APP, _t("Cache limpo (%.1f MB).") % (n / 1e6))

    def _ok(self):
        self.j.cfg.setValue("ffmpeg", self.ed_ffmpeg.text().strip())
        self.j.cfg.setValue("ffprobe", self.ed_ffprobe.text().strip())
        self.j.cfg.setValue("eq_pasta", self.ed_eq.text().strip())
        self.j.cfg.setValue("eq_auto", "true" if self.ck_eq.isChecked() else "false")
        self.j.ferr = core.achar_ferramentas({"ffmpeg": self.ed_ffmpeg.text().strip(),
                                              "ffprobe": self.ed_ffprobe.text().strip()})
        self.j.miniaturas.ferr = self.j.ferr
        self.accept()


class DialogoInserir(QDialog):
    """Inserir uma cena na mao (quando a analise nao achou, ou para qualquer trecho de qualquer fonte)."""

    def __init__(self, janela, q_saida):
        super().__init__(janela)
        self.j = janela
        self.setWindowTitle(_t("Inserir cena"))
        lay = QFormLayout(self)
        self.cb = QComboBox()
        for fo in janela.projeto.fontes:
            self.cb.addItem(fo.nome, fo.id)
        lay.addRow(_t("Fonte:"), self.cb)
        self.ed_ini = QLineEdit()
        self.ed_ini.setPlaceholderText(_t("ex.: 0:12:31.200"))
        self.ed_fim = QLineEdit()
        self.ed_fim.setPlaceholderText(_t("ex.: 0:13:36.050"))
        lay.addRow(ui_rotulo(_t("Início:"), _t("Começa neste tempo da fonte")), self.ed_ini)
        lay.addRow(ui_rotulo(_t("Fim:"), _t("Termina neste tempo da fonte")), self.ed_fim)
        self.ed_nome = QLineEdit(_t("Cena inserida"))
        lay.addRow(_t("Nome:"), self.ed_nome)
        p = janela.projeto
        idx, s, q0 = p.segmento_em(q_saida)
        self.ponto = None
        if s is not None and (s.tipo == "base" or s.sobreposicao):
            self.ponto = (int(s.ini) if s.tipo == "base" else int(s.substitui[0])) + (q_saida - q0)
            lay.addRow(ui_rotulo(_t("Ponto:"), _t("Entra na base antes deste quadro (o da agulha)")),
                       QLabel(fmt(p.tempo_base(self.ponto))))
        else:
            lay.addRow(ui_curto(QLabel(""), _t("⚠ Agulha fora da base"), _t("Ponha a agulha num pedaço da base, no ponto onde a cena deve entrar.")))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)
        self.resultado = None

    def _ok(self):
        try:
            a = float(core.ler_tempo(self.ed_ini.text()))
            b = float(core.ler_tempo(self.ed_fim.text()))
        except ValueError as e:
            QMessageBox.warning(self, NOME_APP, str(e))
            return
        if b <= a:
            QMessageBox.warning(self, NOME_APP, _t("O fim precisa vir depois do começo."))
            return
        if self.ponto is None or self.cb.currentData() is None:
            return
        self.resultado = (self.ponto, self.cb.currentData(), a, b, self.ed_nome.text().strip())
        self.accept()


# ============================================================ reordenar e esticar cenas (1.9)
class QuadrosExatos(QThread):
    """Miniaturas de quadros EXATOS (e nao do quadro-chave mais perto, como as da linha do tempo): o lugar de uma
    cena curta precisa mostrar a imagem dela, e nao a do plano de antes. Uma por vez, em segundo plano."""
    chegou = Signal(object, object)          # (chave, QImage)

    def __init__(self, ferr, altura=54, parent=None):
        super().__init__(parent)
        self.ferr = ferr
        self.altura = altura
        self._fila = queue.Queue()
        self._fim = False

    def pedir(self, caminho, t):
        self._fila.put((caminho, round(float(t), 3)))

    def parar(self):
        self._fim = True
        self._fila.put(None)
        self.wait(3000)

    def run(self):
        feitos = set()
        while not self._fim:
            item = self._fila.get()
            if item is None or self._fim:
                break
            if item in feitos:
                continue
            feitos.add(item)
            caminho, t = item
            try:
                v = core.sondar(caminho, self.ferr).video
                w = max(2, int(round(self.altura * v.largura * float(v.sar or 1) / v.altura / 2)) * 2)
                rc, dados, _ = core.rodar_bytes(
                    [self.ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-seek_timestamp", "1",
                     "-ss", "%.3f" % t, "-i", caminho, "-map", "0:v:0", "-frames:v", "1",
                     "-vf", "scale=%d:%d" % (w, self.altura), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
                if rc == 0 and len(dados) >= w * self.altura * 3:
                    img = QImage(dados[:w * self.altura * 3], w, self.altura, w * 3,
                                 QImage.Format.Format_RGB888).copy()
                    self.chegou.emit(item, img)
            except Exception:
                pass


class ClipesDoLugar(QObject):
    """
    1.10: as previas de um trecho do filme para "Reordenar cenas", em segundo plano: a REFERENCIA (a base, sem a
    fonte), o ANTES (a linha do tempo como esta) e o DEPOIS (com as mudancas da janela, simuladas numa copia do
    projeto). Pelo mesmo caminho do video final (render.gerar_previa: enquadramento, pontes, troca suave), sem perda
    (H.264 qp 0, lanczos), e os quadros decodificados inteiros na memoria: tocar, voltar e andar quadro a quadro e
    instantaneo e exato. Um pedido novo cancela o que ainda nao terminou. As tres previas sao feitas AO MESMO
    TEMPO (ate 3 de uma vez, pela quantidade de nucleos): mais processamento, menos espera.
    """
    pronto = Signal(object, object)          # (chave, Clipe)
    falhou = Signal(object, str)

    def __init__(self, ferr, largura=640, parent=None):
        super().__init__(parent)
        self.ferr = ferr
        self.largura = largura
        self._fila = queue.Queue()
        self._cancelar = threading.Event()
        self._fim = False
        self._n = 0
        self._trava = threading.Lock()
        self.n_trabalhadores = max(1, min(3, (os.cpu_count() or 2) // 2))
        for _ in range(self.n_trabalhadores):
            threading.Thread(target=self._trabalhar, daemon=True).start()

    def pedir(self, pedidos):
        """pedidos: [(chave, projeto (copia so desta previa), q0, q1, com_som)], na ordem de prioridade."""
        self._cancelar.set()
        self._cancelar = threading.Event()
        while True:
            try:
                self._fila.get_nowait()
            except queue.Empty:
                break
        for pd in pedidos:
            self._fila.put((self._cancelar,) + tuple(pd))

    def parar(self):
        self._fim = True
        self._cancelar.set()
        for _ in range(self.n_trabalhadores):
            self._fila.put(None)

    def _trabalhar(self):
        while not self._fim:
            item = self._fila.get()
            if item is None or self._fim:
                break
            cancelar, chave, proj, q0, q1, com_som = item
            if cancelar.is_set():
                continue
            with self._trava:
                self._n += 1
                arq = os.path.join(PASTA_PREVIA, "ordem_%d_%d.mkv" % (os.getpid(), self._n))
            try:
                os.makedirs(PASTA_PREVIA, exist_ok=True)
                fps = float(proj.fps())
                render.gerar_previa(self.ferr, proj, (q0 + 0.25) / fps, (q1 - 1 + 0.25) / fps, arq,
                                    largura=self.largura, cancelar=cancelar, sem_perda=True, com_som=com_som)
                clipe = Clipe.do_arquivo(self.ferr, arq, q1 - q0, fps, cancelar)
                if not cancelar.is_set():
                    self.pronto.emit(chave, clipe)
            except core.Cancelado:
                pass
            except Exception as e:
                if not cancelar.is_set():
                    self.falhou.emit(chave, str(e))
            finally:
                if not (com_som and not cancelar.is_set()):
                    _apagar(arq)


def _apagar(arq):
    for x in (arq, arq + ".v.mkv", arq + ".a.flac", arq + ".base.mka"):
        try:
            os.remove(x)
        except OSError:
            pass


class Clipe:
    """Os quadros (RGB) de uma previa curta na memoria, e o arquivo (para o som)."""

    def __init__(self, quadros, largura, altura, fps, arquivo=None):
        self.quadros, self.largura, self.altura, self.fps, self.arquivo = quadros, largura, altura, fps, arquivo

    def __len__(self):
        return len(self.quadros)

    def imagem(self, i):
        i = max(0, min(len(self.quadros) - 1, int(i)))
        return QImage(self.quadros[i], self.largura, self.altura, self.largura * 3, QImage.Format.Format_RGB888)

    @staticmethod
    def do_arquivo(ferr, arq, n, fps, cancelar=None):
        v = core.sondar(arq, ferr, cache=False).video
        w, h = v.largura, v.altura
        rc, dados, err = core.rodar_bytes([ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", arq,
                                           "-map", "0:v:0", "-fps_mode", "passthrough", "-f", "rawvideo",
                                           "-pix_fmt", "rgb24", "-"], cancelar)
        if rc != 0:
            raise core.ErroFanEdit(_t("Não consegui ler a prévia: %s") % (err or "").strip()[-300:])
        tam = w * h * 3
        quadros = [bytes(dados[i * tam:(i + 1) * tam]) for i in range(len(dados) // tam)]
        if not quadros:
            raise core.ErroFanEdit(_t("A prévia saiu vazia."))
        while len(quadros) < n:                      # (nunca deveria faltar: o ultimo se repete)
            quadros.append(quadros[-1])
        return Clipe(quadros[:n], w, h, fps, arq)


class BarraTrecho(QWidget):
    """A barra do trecho mostrado: o lugar escolhido em destaque, os outros lugares marcados, a agulha."""
    mudou = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.n = 1
        self.lugar = (0, 1)
        self.marcas = []
        self.agulha = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def definir(self, n, lugar, marcas):
        self.n, self.lugar, self.marcas = max(1, n), lugar, marcas
        self.update()

    def por(self, i):
        self.agulha = max(0, min(self.n - 1, int(i)))
        self.update()

    def _x(self, i):
        return 6 + (self.width() - 12) * i / float(self.n)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        p.fillRect(QRectF(6, 9, self.width() - 12, h - 18), QColor(48, 52, 64))
        a, b = self.lugar
        p.fillRect(QRectF(self._x(a), 6, self._x(b) - self._x(a), h - 12), QColor(232, 140, 40, 200))
        p.setPen(QPen(QColor(150, 156, 172), 1))
        for m in self.marcas:
            p.drawLine(QPointF(self._x(m), 4), QPointF(self._x(m), h - 4))
        x = self._x(self.agulha + 0.5)
        p.setPen(QPen(QColor(255, 70, 70), 2))
        p.drawLine(QPointF(x, 1), QPointF(x, h - 1))
        p.end()

    def _clique(self, ev):
        i = int((ev.position().x() - 6) / max(1.0, self.width() - 12) * self.n)
        self.por(i)
        self.mudou.emit(self.agulha)

    def mousePressEvent(self, ev):
        self._clique(ev)

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.MouseButton.LeftButton:
            self._clique(ev)


class VerLugar(QWidget):
    """
    1.10: ver e tocar o lugar escolhido em "Reordenar cenas", em tres imagens sincronizadas: a referencia (a base),
    o ANTES (como esta) e o DEPOIS (a simulacao com as mudancas da janela). Com um pouco antes e depois do lugar,
    para ver as emendas; anda quadro a quadro; o som e o do filme (o mesmo nos tres: o tempo nao muda).
    """
    CONTEXTO = ((_t("Só o lugar"), 0.0), ("± 0,5 s", 0.5), ("± 1 s", 1.0), ("± 2 s", 2.0))

    def __init__(self, dialogo):
        super().__init__(dialogo)
        self.d = dialogo
        self.j = dialogo.j
        self.clipes = ClipesDoLugar(self.j.ferr, 640, self)
        self.clipes.pronto.connect(self._chegou)
        self.clipes.falhou.connect(self._falhou)
        self.cache = {}                        # chave -> Clipe (os mais recentes)
        self.atual = {"ref": None, "antes": None, "depois": None}
        self.regiao = None                     # (q0, q1) na saida
        self.lugar = None                      # (a, b) dentro da regiao
        self.i = 0
        self.player = ReprodutorAudio(self)
        self.player.mudou.connect(self._estado)
        self._mudo = None
        self._relogio = QTimer(self)
        self._relogio.setInterval(8)
        self._relogio.timeout.connect(self._passo)
        self._depois_timer = QTimer(self)
        self._depois_timer.setSingleShot(True)
        self._depois_timer.setInterval(250)
        self._depois_timer.timeout.connect(self._pedir_depois)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        telas = QHBoxLayout()
        self.telas = {}
        for k, t in (("ref", "Base"), ("antes", _t("Antes")), ("depois", _t("Depois"))):
            im = Imagem(t)
            im.setMinimumSize(240, 135)
            self.telas[k] = im
            telas.addWidget(im, 1)
        lay.addLayout(telas, 1)
        self.barra = BarraTrecho()
        self.barra.mudou.connect(self._barra)
        lay.addWidget(self.barra)
        ctl = QHBoxLayout()

        def botao(txt, fn, dica, atalho=None):
            b = QPushButton(txt)
            b.setToolTip(dica + ("  (%s)" % atalho if atalho else ""))
            b.clicked.connect(fn)
            if atalho:
                b.setShortcut(atalho)
            ctl.addWidget(b)
            return b
        botao("⏮", lambda: self._ir(self.lugar[0] if self.lugar else 0), _t("Volta para o começo do lugar"), "Home")
        botao(_t("◀ quadro"), lambda: self._ir(self.i - 1), _t("Um quadro para trás"), "Ctrl+Left")
        self.b_tocar = botao(_t("▶ Tocar"), self.tocar_ou_parar, _t("Toca o trecho (o lugar e um pouco antes e depois)"),
                             "Space")
        botao(_t("quadro ▶"), lambda: self._ir(self.i + 1), _t("Um quadro para frente"), "Ctrl+Right")
        botao("⏭", lambda: self._ir((self.lugar[1] - 1) if self.lugar else 0), _t("Vai para o fim do lugar"), "End")
        self.cb_contexto = QComboBox()
        self.cb_contexto.setToolTip(_t("Quanto mostrar antes e depois do lugar"))
        self.cb_contexto.setAccessibleName(_t("Quanto mostrar antes e depois do lugar"))
        for t, v in self.CONTEXTO:
            self.cb_contexto.addItem(t, v)
        self.cb_contexto.setCurrentIndex(2)
        self.cb_contexto.currentIndexChanged.connect(lambda _: self.mostrar_lugar(self.d.lugar_escolhido(), True))
        ctl.addWidget(self.cb_contexto)
        self.ck_repetir = QCheckBox(_t("Repetir"))
        self.ck_repetir.setChecked(True)
        ctl.addWidget(self.ck_repetir)
        self.lb_tempo = QLabel()
        ctl.addWidget(self.lb_tempo, 1)
        lay.addLayout(ctl)

    # ---------- o que mostrar
    def mostrar_lugar(self, l, forcar=False):
        """Mostra o lugar `l` (ordem.Lugar da lista da janela) com o contexto escolhido."""
        if l is None:
            self.parar()
            self.regiao = self.lugar = None
            for im in self.telas.values():
                im.limpar(_t("Escolha um lugar"))
            self.lb_tempo.setText("")
            return
        p = self.d.p
        c = int(round(float(self.cb_contexto.currentData() or 0) * float(p.fps())))
        q0 = max(0, l.q0 - c)
        q1 = min(p.total_quadros(), l.q0 + l.quadros() + c)
        q1 = min(q1, q0 + int(30 * float(p.fps())))            # no maximo 30 s
        regiao = (q0, q1)
        if regiao == self.regiao and not forcar:
            self.atualizar_depois()
            return
        self.parar()
        self.regiao = regiao
        self.lugar = (l.q0 - q0, min(q1, l.q0 + l.quadros()) - q0)
        marcas = sorted({x.q0 - q0 for x in self.d.lista if q0 < x.q0 < q1} |
                        {x.q0 + x.quadros() - q0 for x in self.d.lista if q0 < x.q0 + x.quadros() < q1})
        self.barra.definir(q1 - q0, self.lugar, marcas)
        self.i = self.lugar[0]
        self.barra.por(self.i)
        self.atual = {k: self.cache.get(self._chave(k)) for k in self.atual}
        self._pedir_todos()
        self._desenhar()

    def atualizar_depois(self):
        """A lista mudou: refaz so o DEPOIS (daqui a pouco, para juntar varios cliques num pedido)."""
        if self.regiao is not None:
            self._depois_timer.start()

    def _chave(self, k):
        q0, q1 = self.regiao
        if k == "depois":
            if not self._depois_muda():
                return ("antes", q0, q1)
            return ("depois", q0, q1, tuple(x.chave() for x in self._lugares_na_regiao(self.d.lista)))
        return (k, q0, q1)

    def _lugares_na_regiao(self, lista):
        q0, q1 = self.regiao
        return [x for x in lista if x.q0 < q1 and x.q0 + x.quadros() > q0]

    def _depois_muda(self):
        antes = ordem.lugares(self.d.p, self.d.fo)
        return [x.chave() for x in self._lugares_na_regiao(antes)] != \
            [x.chave() for x in self._lugares_na_regiao(self.d.lista)]

    def _pedidos(self, quais):
        q0, q1 = self.regiao
        res = []
        for k in quais:
            ch = self._chave(k)
            if ch in self.cache:
                continue
            if k == "antes" or (k == "depois" and ch[0] == "antes"):
                if any(r[0] == ("antes", q0, q1) for r in res):
                    continue
                proj = copy.deepcopy(self.d.p)
                res.append((("antes", q0, q1), proj, q0, q1, True))
            elif k == "depois":
                proj, lista = copy.deepcopy((self.d.p, self.d.lista))
                fo = proj.fonte(self.d.fo.id)
                try:
                    ordem.aplicar(proj, fo, lista)
                except core.ErroFanEdit:
                    continue
                res.append((ch, proj, q0, q1, False))
            else:
                proj = copy.deepcopy(self.d.p)
                for x in [x for x in proj.linha if x.tipo == "fonte" and x.fonte == self.d.fo.id and x.por_cima()]:
                    proj.remover_segmento(x)
                res.append((ch, proj, q0, q1, False))
        return res

    def _pedir_todos(self):
        self.clipes.pedir(self._pedidos(("antes", "depois", "ref")))
        for k, im in self.telas.items():
            if self.atual.get(k) is None:
                im.limpar(_t("preparando…"))

    def _pedir_depois(self):
        if self.regiao is None:
            return
        ch = self._chave("depois")
        self.atual["depois"] = self.cache.get(ch)
        if self.atual["depois"] is None:
            self.telas["depois"].limpar(_t("preparando a simulação…"))
            # o que ainda falta dos outros vai junto (o pedido novo cancela os antigos)
            self.clipes.pedir(self._pedidos(("depois", "antes", "ref")))
        self._titulos()
        self._desenhar()

    def _chegou(self, chave, clipe):
        self.cache[chave] = clipe
        while len(self.cache) > 6:                           # os mais antigos saem (memoria)
            velho = next(iter(self.cache))
            c = self.cache.pop(velho)
            if c.arquivo:
                _apagar(c.arquivo)
        if self.regiao is None:
            return
        for k in self.atual:
            if self._chave(k) == chave:
                self.atual[k] = clipe
        self._titulos()
        self._desenhar()

    def _falhou(self, chave, erro):
        for k in self.atual:
            if self.regiao is not None and self._chave(k) == chave:
                self.telas[k].limpar(_t("não deu para preparar: %s") % erro[:120])

    def _titulos(self):
        igual = self.regiao is not None and not self._depois_muda()
        self.telas["depois"]._titulo = _t("Depois · igual") if igual else _t("Depois")

    # ---------- tocar
    def _desenhar(self):
        if self.regiao is None:
            return
        for k, im in self.telas.items():
            c = self.atual.get(k)
            if c is not None:
                im.definir(c.imagem(self.i))
        q0, _ = self.regiao
        fps = float(self.d.p.fps())
        a, b = self.lugar
        onde = (_t("no lugar (%d de %d)") % (self.i - a + 1, b - a)) if a <= self.i < b else \
            (_t("%s antes do lugar") % core.fmt_duracao((a - self.i) / fps) if self.i < a else
             _t("%s depois do lugar") % core.fmt_duracao((self.i - b + 1) / fps))
        ui_curto(self.lb_tempo, _t("%s · q%d · %s") % (fmt(q0 / fps + self.i / fps), q0 + self.i,
              "%d/%d" % (self.i - a + 1, b - a) if a <= self.i < b else (_t("antes") if self.i < a else _t("depois"))), onde)

    def _ir(self, i):
        if self.regiao is None:
            return
        tocando = self.tocando()
        self.parar()
        self.i = max(0, min(self.regiao[1] - self.regiao[0] - 1, int(i)))
        self.barra.por(self.i)
        self._desenhar()
        if tocando:
            self.tocar()

    def _barra(self, i):
        self._ir(i)

    def tocando(self):
        return self.player.tocando() or self._mudo is not None

    def tocar_ou_parar(self):
        if self.tocando():
            self.parar()
        else:
            self.tocar()

    def tocar(self):
        if self.regiao is None:
            return
        n = self.regiao[1] - self.regiao[0]
        if self.i >= n - 1:
            self.i = 0
        fps = float(self.d.p.fps())
        g = self.i / fps
        som = self.atual.get("antes")
        if som is not None and som.arquivo and os.path.exists(som.arquivo):
            cmd = [self.j.ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-ss", core.dec(g, 3), "-i",
                   som.arquivo, "-map", "0:a:0?", "-af", "apad", "-t", core.dec(max(0.05, n / fps - g), 3), "-ac", "2",
                   "-ar", "48000", "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"]
        else:
            cmd = None
        self._mudo = None
        if cmd is None or not self.player.tocar(cmd, g):
            self._mudo = (time.monotonic(), g)             # sem som: as imagens andam pelo relogio
            self._estado(True)
        self._relogio.start()

    def parar(self):
        self._relogio.stop()
        if self.player.tocando():
            self.player.parar(silencioso=True)
        self._mudo = None
        self._estado(False)

    def _estado(self, tocando):
        self.b_tocar.setText(_t("■ Parar") if tocando else _t("▶ Tocar"))

    def _passo(self):
        if self.regiao is None:
            return
        fps = float(self.d.p.fps())
        n = self.regiao[1] - self.regiao[0]
        if self._mudo is not None:
            g = self._mudo[1] + time.monotonic() - self._mudo[0]
        elif self.player.tocando():
            g = self.player.tempo_atual()
        else:
            g = n / fps
        i = int(g * fps + 1e-6)
        if i >= n:
            self.parar()
            self.i = n - 1
            if self.ck_repetir.isChecked():
                self.i = 0
                self.barra.por(0)
                self._desenhar()
                self.tocar()
                return
        else:
            self.i = i
        self.barra.por(self.i)
        self._desenhar()

    def fechar(self):
        self.parar()
        self.clipes.parar()
        for c in self.cache.values():
            if c.arquivo:
                _apagar(c.arquivo)
        self.cache.clear()


class DialogoOrdem(QDialog):
    """
    1.9: Reordenar e esticar as cenas de uma fonte "por cima". Cada linha e um LUGAR do filme (o tempo dele no
    filme nao muda) com a cena da fonte que toca nele. Da para trocar as cenas de lugar, juntar dois lugares
    emendados, mudar o trecho da fonte, deixar a base no lugar e escolher o encaixe (esticar a cena para durar o
    lugar, ou tocar na velocidade normal). A logica esta em EternalFanEdit_ordem.
    """
    C_NUM, C_REF, C_CENA, C_LUGAR, C_TRECHO, C_VEL, C_AVISO = range(7)

    def __init__(self, janela, fonte_id=None, q_saida=None):
        super().__init__(janela)
        self.j = janela
        self.p = janela.projeto
        self.setWindowTitle(_t("Reordenar cenas"))
        tela = QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else None
        self.resize(min(1560, tela.width() - 40) if tela else 1400, min(1000, tela.height() - 60) if tela else 900)
        self.fps = float(self.p.fps())
        self.fontes = [fo for fo in self.p.fontes if ordem.lugares(self.p, fo)]
        self.fo = next((fo for fo in self.fontes if fo.id == fonte_id), self.fontes[0] if self.fontes else None)
        self.lista = []
        self.linhas = []                       # linha da tabela -> indice do lugar (ou None = separador)
        self.imagens = {}
        self.quadros = QuadrosExatos(janela.ferr, 54, self)
        self.quadros.chegou.connect(self._imagem_chegou)
        self.quadros.start()
        self.voltar_tudo = False

        lay = QVBoxLayout(self)
        topo = QHBoxLayout()
        topo.addWidget(QLabel(_t("Fonte:")))
        self.cb_fonte = QComboBox()
        for fo in self.fontes:
            self.cb_fonte.addItem(fo.nome, fo.id)
        if self.fo is not None:
            self.cb_fonte.setCurrentIndex(self.fontes.index(self.fo))
        self.cb_fonte.currentIndexChanged.connect(self._trocou_fonte)
        topo.addWidget(self.cb_fonte, 1)
        self.lb_resumo = QLabel()
        topo.addWidget(self.lb_resumo)
        lay.addLayout(topo)
        topo.addWidget(ui_info(
            _t("Cada linha é um <b>lugar</b> do filme (o tempo dele não muda) com a <b>cena da fonte</b> que toca nele. "
            "Troque as cenas de lugar, junte dois lugares emendados (o mesmo plano repetido vira um só, esticado) ou "
            "mude o trecho da fonte. <b>Esticar para caber</b>: a cena fica mais lenta (ou mais rápida) para durar "
            "exatamente o lugar, e o que vem depois continua no mesmo ponto. A coluna da referência mostra o que a "
            "base tem naquele lugar. ⚠ = a mesma imagem de um lugar logo antes (o efeito de repetição).")))

        # 1.10: ver e tocar o lugar escolhido (referencia, antes e depois), em cima da lista
        self.divisor = QSplitter(Qt.Orientation.Vertical)
        self.ver = VerLugar(self)
        self.divisor.addWidget(self.ver)
        baixo_w = QWidget()
        meio = QHBoxLayout(baixo_w)
        meio.setContentsMargins(0, 0, 0, 0)
        self.tab = QTableWidget(0, 7)
        self.tab.setHorizontalHeaderLabels(["#", "Base", _t("Cena"), _t("Lugar"), _t("Trecho"), _t("Vel."), _t("Aviso")])
        self.tab.verticalHeader().setVisible(False)
        self.tab.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tab.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tab.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tab.setIconSize(QSize(96, 54))
        self.tab.verticalHeader().setDefaultSectionSize(60)
        for c, w in ((self.C_NUM, 36), (self.C_REF, 110), (self.C_CENA, 110), (self.C_LUGAR, 170),
                     (self.C_TRECHO, 190), (self.C_VEL, 140)):
            self.tab.setColumnWidth(c, w)
        self.tab.horizontalHeader().setStretchLastSection(True)
        self.tab.itemSelectionChanged.connect(self._escolheu)
        meio.addWidget(self.tab, 1)

        lado = QVBoxLayout()

        def botao(texto, fn, dica):
            b = QPushButton(texto)
            b.setToolTip(dica)
            b.clicked.connect(fn)
            lado.addWidget(b)
            return b
        self.b_sobe = botao(_t("▲  Subir"), lambda: self._mover(-1),
                            _t("Troca a cena deste lugar com a do lugar de cima (Alt+↑)"))
        self.b_desce = botao(_t("▼  Descer"), lambda: self._mover(1),
                             _t("Troca a cena deste lugar com a do lugar de baixo (Alt+↓)"))
        self.b_sobe.setShortcut("Alt+Up")
        self.b_desce.setShortcut("Alt+Down")
        self.b_trocar = botao(_t("⇄  Trocar"), self._trocar_escolhidas,
                              _t("Escolha dois lugares (Ctrl+clique) e troque as cenas deles"))
        self.b_juntar = botao(_t("⊕  Juntar"), self._juntar,
                              _t("Junta este lugar com o seguinte num lugar só (emendados, ou com até 3 quadros da base "
                              "entre eles, que passam a fazer parte do lugar). Se as duas cenas forem o mesmo plano "
                              "(a repetição), fica o plano inteiro, esticado para durar os dois. Com outra cena "
                              "depois (um \"rebobinar\"), fica a primeira, esticada até o fim do lugar juntado."))
        self.b_base = botao("◻  Base", self._base_aqui,
                            _t("Este lugar volta a mostrar a base (a referência); a fonte não entra mais nele"))
        lado.addSpacing(10)
        self.b_rep = botao(_t("⚠  Próxima"), self._proxima_repeticao,
                           _t("Vai para o próximo lugar que repete a imagem de um lugar logo antes"))
        lado.addSpacing(10)
        g = QGroupBox(_t("Lugar"))
        fg = QFormLayout(g)
        self.cb_encaixe = QComboBox()
        self.cb_encaixe.addItem(_t("Esticar"), "esticar")
        self.cb_encaixe.addItem("Normal", "normal")
        self.cb_encaixe.setToolTip(
            ui_dica(_t("Esticar para caber: a cena muda de velocidade para durar exatamente o lugar (o tempo do filme fica "
            "igual).\nVelocidade normal: a cena na velocidade do arquivo da fonte; se for mais longa, termina no fim "
            "do lugar; se for mais curta, o resto do lugar fica com a base.")))
        self.cb_encaixe.currentIndexChanged.connect(self._encaixe)
        fg.addRow(_t("Encaixe:"), self.cb_encaixe)
        self.ed_ini = QLineEdit()
        self.ed_fim = QLineEdit()
        for e in (self.ed_ini, self.ed_fim):
            e.setPlaceholderText(_t("ex.: 0:00:28.100"))
            e.returnPressed.connect(self._usar_trecho)
        fg.addRow(_t("De:"), self.ed_ini)
        fg.addRow(_t("Até:"), self.ed_fim)
        self.b_trecho = QPushButton(_t("Usar este trecho"))
        self.b_trecho.clicked.connect(self._usar_trecho)
        fg.addRow(self.b_trecho)
        self.lb_lugar = QLabel()
        self.lb_lugar.setWordWrap(True)
        self.lb_lugar.setStyleSheet("Usar trecho")
        fg.addRow(self.lb_lugar)
        g.setFixedWidth(260)
        lado.addWidget(g)
        lado.addStretch(1)
        meio.addLayout(lado)
        self.divisor.addWidget(baixo_w)
        self.divisor.setStretchFactor(0, 4)
        self.divisor.setStretchFactor(1, 5)
        lay.addWidget(self.divisor, 1)

        baixo = QHBoxLayout()
        self.b_voltar = ui_curto(QPushButton(""), _t("↺ Análise"), _t("Voltar tudo ao da análise"))
        self.b_voltar.setToolTip(ui_dica((_t("Voltar tudo ao da análise")) + "\n" + (_t("Desfaz tudo o que foi mudado aqui nesta fonte (também o que foi aplicado antes)"))))
        self.b_voltar.clicked.connect(self._voltar)
        baixo.addWidget(self.b_voltar)
        baixo.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(_t("Aplicar"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        baixo.addWidget(bb)
        lay.addLayout(baixo)
        self._carregar()
        if q_saida is not None:
            idx = next((i for i, l in enumerate(self.lista) if l.q0 <= q_saida < l.q0 + l.quadros()), None)
            if idx is not None:
                self._escolher([idx])

    # ---------- dados
    def _carregar(self):
        self.lista = ordem.lugares(self.p, self.fo) if self.fo is not None else []
        self._mostrar()

    def _trocou_fonte(self, i):
        if 0 <= i < len(self.fontes) and self.fontes[i] is not self.fo:
            if self.mudou() and QMessageBox.question(
                    self, NOME_APP, _t("Trocar de fonte perde o que foi mexido nesta (ainda não aplicado). Continuar?")) \
                    != QMessageBox.StandardButton.Yes:
                self.cb_fonte.blockSignals(True)
                self.cb_fonte.setCurrentIndex(self.fontes.index(self.fo))
                self.cb_fonte.blockSignals(False)
                return
            self.fo = self.fontes[i]
            self._carregar()

    def mudou(self):
        if self.fo is None:
            return False
        return [x.chave() for x in self.lista] != [x.chave() for x in ordem.lugares(self.p, self.fo)]

    def _escolhidos(self):
        idx = sorted({self.linhas[i.row()] for i in self.tab.selectionModel().selectedRows()
                      if self.linhas[i.row()] is not None})
        return idx

    def _escolher(self, indices):
        self.tab.blockSignals(True)
        self.tab.clearSelection()
        primeira = None
        for r, k in enumerate(self.linhas):
            if k in indices:
                self.tab.selectRow(r)
                primeira = r if primeira is None else primeira
        self.tab.blockSignals(False)
        if primeira is not None:
            self.tab.scrollToItem(self.tab.item(primeira, 0))
        self._escolheu()

    # ---------- tabela
    def _vel_texto(self, l):
        r = ordem.velocidade(l, self.fps)
        if r is None:
            return "—"
        v = 1.0 / r
        txt = ("%.2f×" % v).replace(".", VIRGULA)
        if v < 0.985:
            txt += " ▼"
        elif v > 1.015:
            txt += " ▲"
        return txt + ("" if l.encaixe == "esticar" else " · normal")

    def _imagem(self, caminho, t):
        chave = (caminho, round(float(t), 3))
        img = self.imagens.get(chave)
        if img is None:
            self.quadros.pedir(caminho, t)
        return img

    def _imagem_chegou(self, chave, img):
        self.imagens[chave] = img
        for r, k in enumerate(self.linhas):
            if k is None:
                continue
            l = self.lista[k]
            for col, ch in ((self.C_REF, self._chave_ref(l)), (self.C_CENA, self._chave_cena(l))):
                if ch == chave:
                    it = self.tab.item(r, col)
                    if it is not None:
                        it.setData(Qt.ItemDataRole.DecorationRole, QPixmap.fromImage(img))

    def _chave_ref(self, l):
        return (self.p.filme.caminho, round(float(self.p.tempo_base((l.a + l.b) // 2)), 3))

    def _chave_cena(self, l):
        if l.cena is None:
            return None
        return (self.fo.caminho, round((l.cena.ini + l.cena.fim) / 2.0, 3))

    def _mostrar(self):
        sel = self._escolhidos() if self.linhas else []
        rep = ordem.repeticoes(self.p, self.lista)
        self.tab.blockSignals(True)
        self.tab.clearSpans()
        self.tab.setRowCount(0)
        self.linhas = []
        for i, l in enumerate(self.lista):
            if i > 0:
                tipo, seg = ordem.vao(self.p, self.fo, self.lista[i - 1], l)
                if tipo != "emendado":
                    r = self.tab.rowCount()
                    self.tab.insertRow(r)
                    self.tab.setRowHeight(r, 20)
                    it = QTableWidgetItem("──  %s · %s  ──" % (tipo, core.fmt_duracao(seg)))
                    it.setFlags(Qt.ItemFlag.NoItemFlags)
                    it.setForeground(QColor(130, 134, 150))
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.tab.setItem(r, 0, it)
                    self.tab.setSpan(r, 0, 1, 7)
                    self.linhas.append(None)
            r = self.tab.rowCount()
            self.tab.insertRow(r)
            self.linhas.append(i)
            t0, t1 = l.q0 / self.fps, (l.q0 + l.quadros()) / self.fps
            itens = {self.C_NUM: str(i + 1),
                     self.C_REF: "",
                     self.C_CENA: "" if l.cena is not None else "(base)",
                     self.C_LUGAR: "%s → %s\n%s" % (fmt(t0, 2), fmt(t1, 2), core.fmt_duracao(l.quadros() / self.fps)),
                     self.C_TRECHO: ("%s → %s\n%s%s" % (fmt(l.cena.ini, 2), fmt(l.cena.fim, 2),
                                                          core.fmt_duracao(l.cena.duracao()),
                                                          " · ◀" if l.cena.reverso else ""))
                     if l.cena is not None else "base",
                     self.C_VEL: self._vel_texto(l),
                     self.C_AVISO: ("⚠ = %d" % (rep[i] + 1)) if i in rep else
                     (_t("mudado") if self._mexido(l) else
                      (_t("reordenada") if l.seg is not None and l.seg.editada else ""))}
            for c, txt in itens.items():
                it = QTableWidgetItem(txt)
                if c == self.C_AVISO and txt:
                    it.setToolTip((_t("Repete a imagem do lugar %d") % (rep[i] + 1)) if i in rep else
                                  (_t("Mudado (ainda não aplicado)") if txt == _t("mudado") else _t("Reordenada")))
                elif c == self.C_TRECHO and l.cena is not None and l.cena.reverso:
                    it.setToolTip(_t("De trás para frente"))
                elif c == self.C_VEL and txt[-1:] in "▼▲":
                    it.setToolTip(_t("Mais lenta") if txt.endswith("▼") else _t("Mais rápida"))
                if c == self.C_AVISO and i in rep:
                    it.setForeground(QColor(240, 190, 90))
                self.tab.setItem(r, c, it)
            img = self._imagem(*self._chave_ref(l))
            if img is not None:
                self.tab.item(r, self.C_REF).setData(Qt.ItemDataRole.DecorationRole, QPixmap.fromImage(img))
            if l.cena is not None:
                img = self._imagem(*self._chave_cena(l))
                if img is not None:
                    self.tab.item(r, self.C_CENA).setData(Qt.ItemDataRole.DecorationRole, QPixmap.fromImage(img))
        self.tab.blockSignals(False)
        n_rep = len(rep)
        ui_curto(self.lb_resumo, _t("%d lugares%s") % (len(self.lista), " · ⚠ %d" % n_rep if n_rep else ""),
              _t("%d repete(m) a imagem de um lugar logo antes") % n_rep if n_rep else "")
        self._escolher([k for k in sel if k < len(self.lista)])
        self.ver.atualizar_depois()

    def lugar_escolhido(self):
        idx = self._escolhidos()
        return self.lista[idx[0]] if len(idx) == 1 else None

    def _mexido(self, l):
        orig = {x.chave() for x in ordem.lugares(self.p, self.fo)}
        return l.chave() not in orig

    # ---------- acoes
    def _escolheu(self):
        idx = self._escolhidos()
        um = len(idx) == 1
        k = idx[0] if um else None
        self.b_sobe.setEnabled(um and k > 0)
        self.b_desce.setEnabled(um and k < len(self.lista) - 1)
        self.b_trocar.setEnabled(len(idx) == 2)
        self.b_juntar.setEnabled(um and ordem.pode_juntar(self.lista, k, self.fo))
        self.b_base.setEnabled(bool(idx))
        for w in (self.cb_encaixe, self.ed_ini, self.ed_fim, self.b_trecho):
            w.setEnabled(um)
        if not um:
            self.lb_lugar.setText("")
            self.ver.mostrar_lugar(None)
            return
        l = self.lista[k]
        self.ver.mostrar_lugar(l)
        self.cb_encaixe.blockSignals(True)
        self.cb_encaixe.setCurrentIndex(max(0, self.cb_encaixe.findData(l.encaixe)))
        self.cb_encaixe.blockSignals(False)
        self.cb_encaixe.setEnabled(l.cena is not None)
        self.ed_ini.setText(fmt(l.cena.ini) if l.cena is not None else "")
        self.ed_fim.setText(fmt(l.cena.fim) if l.cena is not None else "")
        dur = l.quadros() / self.fps
        txt = _t("Lugar: %s (%d quadros).") % (core.fmt_duracao(dur), l.quadros())
        if l.cena is not None:
            txt += _t(" Cena: %s; toca a %s.") % (core.fmt_duracao(l.cena.duracao()), self._vel_texto(l))
        ui_curto(self.lb_lugar, core.fmt_duracao(dur) + (" · " + self._vel_texto(l) if l.cena is not None else ""), txt)
        # a agulha da janela vai para o lugar (a tela grande mostra o que esta la agora)
        self.j.linha.definir_agulha(l.q0)

    def _mover(self, d):
        idx = self._escolhidos()
        if len(idx) != 1:
            return
        k = idx[0]
        if 0 <= k + d < len(self.lista):
            ordem.trocar(self.lista, k, k + d)
            self._mostrar()
            self._escolher([k + d])

    def _trocar_escolhidas(self):
        idx = self._escolhidos()
        if len(idx) == 2:
            ordem.trocar(self.lista, idx[0], idx[1])
            self._mostrar()
            self._escolher(idx)

    def _juntar(self):
        idx = self._escolhidos()
        if len(idx) == 1 and ordem.pode_juntar(self.lista, idx[0], self.fo):
            ordem.juntar(self.lista, idx[0])
            self._mostrar()
            self._escolher(idx)

    def _base_aqui(self):
        idx = self._escolhidos()
        for k in idx:
            self.lista[k] = ordem.replace(self.lista[k], cena=None)
        self._mostrar()
        self._escolher(idx)

    def _encaixe(self):
        idx = self._escolhidos()
        if len(idx) == 1 and self.lista[idx[0]].cena is not None:
            self.lista[idx[0]] = ordem.replace(self.lista[idx[0]], encaixe=self.cb_encaixe.currentData())
            self._mostrar()

    def _usar_trecho(self):
        idx = self._escolhidos()
        if len(idx) != 1:
            return
        try:
            a = float(core.ler_tempo(self.ed_ini.text()))
            b = float(core.ler_tempo(self.ed_fim.text()))
        except ValueError as e:
            QMessageBox.warning(self, NOME_APP, str(e))
            return
        if b - a < 1.0 / self.fps:
            QMessageBox.warning(self, NOME_APP, _t("O fim precisa vir depois do começo."))
            return
        l = self.lista[idx[0]]
        antiga = l.cena or ordem.Cena(a, b)
        self.lista[idx[0]] = ordem.replace(l, cena=ordem.Cena(a, b, antiga.reverso, antiga.r))
        self._mostrar()

    def _proxima_repeticao(self):
        rep = sorted(ordem.repeticoes(self.p, self.lista))
        if not rep:
            QMessageBox.information(self, NOME_APP, _t("Nenhum lugar repete a imagem de um lugar logo antes."))
            return
        idx = self._escolhidos()
        atual = idx[0] if idx else -1
        prox = next((k for k in rep if k > atual), rep[0])
        self._escolher([prox])

    def _voltar(self):
        if QMessageBox.question(self, NOME_APP, _t("Voltar tudo desta fonte ao que a análise pôs (também o que já tinha "
                                "sido aplicado antes)?")) == QMessageBox.StandardButton.Yes:
            self.voltar_tudo = True
            self.accept()

    def done(self, r):
        self.quadros.parar()
        self.ver.fechar()
        super().done(r)


# ============================================================ janela principal
# ============================================================ arquivos: a base e as fontes, a mostra (com miniaturas)
def _duas_linhas(fm, texto, largura):
    """Quebra um nome de arquivo em ate duas linhas (a segunda corta no meio, para o fim do nome continuar visivel)."""
    if fm.horizontalAdvance(texto) <= largura:
        return [texto]
    i = len(texto)
    while i > 1 and fm.horizontalAdvance(texto[:i]) > largura:
        i -= 1
    quebra = max(texto.rfind(c, 0, i) for c in " ._-")
    if quebra > i // 2:
        i = quebra + 1
    return [texto[:i].rstrip(), fm.elidedText(texto[i:].lstrip(), Qt.TextElideMode.ElideMiddle, int(largura))]


def _tamanho(n):
    return ("%.1f GB" % (n / 1e9) if n >= 1e9 else "%.0f MB" % (n / 1e6)).replace(".", VIRGULA)


class CartaoBase(QFrame):
    """A base: miniatura, nome do arquivo e um resumo (os detalhes aparecem ao parar o mouse em cima)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("cartaoBase")
        self.setStyleSheet("#cartaoBase { background:#262a34; border:1px solid #3a4250; border-radius:7px; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)
        self.img = QLabel(_t("sem base"))
        self.img.setFixedSize(144, 81)
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setStyleSheet("background:#0b0b0d; border-radius:4px; color:#666;")
        lay.addWidget(self.img, 0, Qt.AlignmentFlag.AlignTop)
        self.txt = QLabel()
        self.txt.setWordWrap(True)
        self.txt.setTextFormat(Qt.TextFormat.RichText)
        self.txt.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.txt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.txt.setMinimumWidth(80)
        lay.addWidget(self.txt, 1)
        self._chave = None
        self._pix = None
        self._textos = ("", "")
        self._compacto = False
        # 1.8.1: a altura acompanha o texto quebrado em linhas (antes, em tela cheia, a ultima linha saia cortada)
        pol = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        pol.setHeightForWidth(True)
        self.setSizePolicy(pol)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        m = self.layout().contentsMargins()
        larg_txt = max(80, w - m.left() - m.right() - self.img.width() - self.layout().spacing())
        return max(self.img.height(), self.txt.heightForWidth(larg_txt)) + m.top() + m.bottom()

    def minimumSizeHint(self):
        t = super().minimumSizeHint()
        return QSize(t.width(), self.heightForWidth(max(self.width(), 240)))

    def definir_imagem(self, img, chave=None):
        if img is None or (chave is not None and chave == self._chave):
            return
        self._chave = chave
        self._pix = QPixmap.fromImage(img)
        self._mostrar_imagem()

    def _mostrar_imagem(self):
        if self._pix is not None:
            self.img.setPixmap(self._pix.scaled(self.img.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation))

    def definir_texto(self, completo, curto=None):
        """O texto do cartao: o completo e o curto (modo compacto, com os ajustes da fonte abertos)."""
        self._textos = (completo, curto or completo)
        self.txt.setText(self._textos[1] if self._compacto else self._textos[0])
        self.updateGeometry()

    def compacto(self, sim):
        """
        1.8.2: com os ajustes da fonte abertos, o cartao da base fica baixo (miniatura pequena, nome e formato em
        duas linhas) para sobrar altura para os ajustes.
        """
        self._compacto = bool(sim)
        self.img.setFixedSize(*((72, 40) if sim else (144, 81)))
        self.layout().setContentsMargins(*((6, 4, 6, 4) if sim else (8, 8, 8, 8)))
        self.txt.setText(self._textos[1] if sim else self._textos[0])
        self._mostrar_imagem()
        self.updateGeometry()

    def limpar(self, texto):
        self._chave = None
        self._pix = None
        self.img.clear()
        self.img.setText(_t("sem base"))
        self.definir_texto(texto, _t("Sem base"))
        self.setToolTip(_t("Use Escolher a base (o BDRemux) ou arraste o arquivo para a janela."))


class DelegadoCartao(QStyledItemDelegate):
    """Cada fonte como um cartao (miniatura, nome do arquivo, formato e o estado da analise), como a lista de midias
    de um editor de video."""
    LARGURA, ALTURA = 150, 160
    ALTURA_COMPACTO = 58          # 1.8.2: com os ajustes da fonte abertos, cartoes baixos (miniatura do lado)

    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela
        self.compacto = False

    def sizeHint(self, opcao, indice):
        if self.compacto:
            larg = self.j.lista_fontes.viewport().width() - 6
            return QSize(max(200, larg), self.ALTURA_COMPACTO)
        return QSize(self.LARGURA, self.ALTURA)

    def paint(self, p, opcao, indice):
        fo = self.j.projeto.fonte(indice.data(Qt.ItemDataRole.UserRole))
        if fo is None:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(opcao.rect).adjusted(4, 4, -4, -4)
        sel = bool(opcao.state & QStyle.StateFlag.State_Selected)
        sobre = bool(opcao.state & QStyle.StateFlag.State_MouseOver)
        cor = QColor(fo.cor or "#c9772e")
        contorno = QPainterPath()
        contorno.addRoundedRect(r, 7, 7)
        p.fillPath(contorno, QColor(42, 53, 74) if sel else QColor(37, 39, 47))
        p.setPen(QPen(QColor(92, 152, 232) if sel else (QColor(88, 91, 104) if sobre else QColor(52, 54, 64)),
                      2 if sel else 1))
        p.drawPath(contorno)
        # miniatura (16:9, com a tarja da cor da fonte); no compacto, pequena e do lado do texto
        comp = self.compacto
        if comp:
            mr = QRectF(r.left() + 6, r.top() + (r.height() - 40.5) / 2.0, 72, 40.5)
        else:
            mr = QRectF(r.left() + 6, r.top() + 6, r.width() - 12, (r.width() - 12) * 9 / 16.0)
        p.fillRect(mr, QColor(8, 8, 10))
        existe = os.path.isfile(fo.caminho)
        img = self.j.poster(fo.caminho, int(mr.height())) if existe else None
        if img is not None:
            tam = QSizeF(img.width(), img.height()).scaled(mr.size(), Qt.AspectRatioMode.KeepAspectRatio)
            p.drawImage(QRectF(mr.center().x() - tam.width() / 2, mr.center().y() - tam.height() / 2, tam.width(),
                               tam.height()), img)
        else:
            lt.icone("filme", 28, QColor(90, 92, 104)).paint(p, int(mr.center().x() - 14),
                                                              int(mr.center().y() - 14), 28, 28)
        p.fillRect(QRectF(mr.left(), mr.top(), 4, mr.height()), cor)
        n_no_filme = len(self.j.projeto.segmentos_fonte(fo.id))
        fm = p.fontMetrics()
        v_q = qual.veredito(fo.qualidade)
        if v_q is not None and not comp:
            # 1.4: selo da qualidade (EternalQuality): a melhor fica por cima; a pior so completa a base
            selo = {"melhor": _t("★ melhor"), "pior": _t("completa"), "empate": _t("igual")}[v_q]
            sr = QRectF(mr.left() + 8, mr.bottom() - fm.height() - 7, fm.horizontalAdvance(selo) + 10,
                        fm.height() + 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(38, 140, 90, 230) if v_q == "melhor" else QColor(150, 110, 30, 230))
            p.drawRoundedRect(sr, 4, 4)
            p.setPen(QColor(255, 255, 255))
            p.drawText(sr, Qt.AlignmentFlag.AlignCenter, selo)
        if n_no_filme:
            selo = "✓ %d" % n_no_filme
            sr = QRectF(mr.right() - fm.horizontalAdvance(selo) - (6 if comp else 14), mr.top() + (2 if comp else 5),
                        fm.horizontalAdvance(selo) + (4 if comp else 10), fm.height() + 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(38, 140, 90, 230))
            p.drawRoundedRect(sr, 4, 4)
            p.setPen(QColor(255, 255, 255))
            p.drawText(sr, Qt.AlignmentFlag.AlignCenter, selo)
        # nome do arquivo (com a extensao: dois arquivos com o mesmo nome continuam diferentes), formato, estado
        if comp:
            x0, y = mr.right() + 8, r.top() + 3
        else:
            x0, y = r.left() + 6, mr.bottom() + 4
        largura = r.right() - 6 - x0
        negrito = QFont(p.font())
        negrito.setBold(True)
        p.setFont(negrito)
        p.setPen(QColor(234, 235, 240))
        fmn = p.fontMetrics()
        if comp:
            linhas = [fmn.elidedText(os.path.basename(fo.caminho), Qt.TextElideMode.ElideMiddle, int(largura))]
        else:
            linhas = _duas_linhas(fmn, os.path.basename(fo.caminho), largura)[:2]
        for linha in linhas:
            p.drawText(QRectF(x0, y, largura, fmn.height()), Qt.AlignmentFlag.AlignLeft, linha)
            y += fmn.height()
        normal = QFont(negrito)
        normal.setBold(False)
        normal.setPointSizeF(max(7.0, normal.pointSizeF() - 0.5))
        p.setFont(normal)
        fm = p.fontMetrics()
        try:
            f = core.sondar(fo.caminho, self.j.ferr)
            info = "%s · %s · %s" % (lt.resumo_video(f.video), fmt_curto(f.duracao), _tamanho(f.tamanho))
        except Exception:
            info = _t("⚠ não encontrado") if not existe else _t("⚠ ilegível")
        p.setPen(QColor(150, 153, 166) if existe else QColor(230, 100, 100))
        p.drawText(QRectF(x0, y + 1, largura, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   fm.elidedText(info, Qt.TextElideMode.ElideRight, int(largura)))
        y += fm.height() + 2
        vivo = self.j.linha.ao_vivo.get(fo.id)
        an = fo.analise
        if vivo is not None:
            pct = vivo.get("f", 0.0)
            estado = "%s · %d%%" % (vivo.get("texto") or _t("na fila"), round(100 * pct))
            p.setPen(QColor(120, 185, 255))
            p.drawText(QRectF(x0, y, largura, fm.height()), Qt.AlignmentFlag.AlignLeft,
                       fm.elidedText(estado, Qt.TextElideMode.ElideRight, int(largura)))
            barra = QRectF(x0, r.bottom() - 7, largura, 3)
            p.fillRect(barra, QColor(60, 62, 72))
            p.fillRect(QRectF(barra.left(), barra.top(), barra.width() * max(0.0, min(1.0, pct)), 3),
                       QColor(92, 152, 232))
        else:
            if an is None:
                estado, cor_e = _t("não analisada"), QColor(150, 153, 166)
            elif an.get("sinc") == "imagem":
                n = len(an.get("trechos") or [])
                estado = _t("imagem · %d · %d%%") % (n, round(100 * an.get("cobertura_base", 0)))
                cor_e = QColor(120, 210, 150) if n else QColor(190, 190, 120)
            else:
                n = len([c for c in an.get("cenas", []) if c["tipo"] in ("extra", "diferente")])
                estado = _t("%d cena%s · %d%%") % (n, "" if n == 1 else "s", round(100 * an.get("cobertura", 0)))
                if abs(an.get("velocidade", 1.0) - 1.0) > 1e-4:
                    estado += (" · ×%.4f" % an["velocidade"]).replace(".", VIRGULA)
                cor_e = QColor(120, 210, 150) if n else QColor(190, 190, 120)
            p.setPen(cor_e)
            p.drawText(QRectF(x0, y, largura, fm.height()), Qt.AlignmentFlag.AlignLeft,
                       fm.elidedText(estado, Qt.TextElideMode.ElideRight, int(largura)))
        p.restore()


class Janela(QMainWindow):
    imagem_chegou = Signal(object, object)          # (alvo, QImage) vindo de uma linha de execucao
    analise_parcial = Signal(str, object)           # (id da fonte, o que a analise ja sabe) para a linha do tempo

    def __init__(self):
        super().__init__()
        self.cfg = QSettings(NOME_APP, NOME_APP)
        self.ferr = core.achar_ferramentas({"ffmpeg": self.cfg.value("ffmpeg", "") or "",
                                            "ffprobe": self.cfg.value("ffprobe", "") or ""})
        self.projeto = core.Projeto()
        self.tarefa = None
        self.desfazer_pilha = []
        self.refazer_pilha = []
        self.imagem_chegou.connect(self._mostrar_img)
        self._geracao_quatro = 0
        self.previa_quadro = Ultimo(self)
        self.previa_quadro.pronto.connect(self._quadro_pronto)
        self.previa_quadro.falhou.connect(lambda n, e: self.status(_t("Prévia: %s") % e))
        self._pedidos = {}
        self.player = ReprodutorAudio(self)
        self.player.posicao.connect(self._tocando)
        self.player.mudou.connect(self._estado_player)
        self.player.falhou.connect(lambda e: QMessageBox.warning(self, NOME_APP, e))
        self.imagem_tocando = ImagemAoTocar()
        self._previa_arquivo = None
        self.miniaturas = lt.Miniaturas(self.ferr, self)
        self.ondas = lt.Ondas(self)
        self.analise_parcial.connect(self._ao_vivo)
        self.setAcceptDrops(True)
        self._criar_acoes()
        self._criar_tela()
        self.miniaturas.chegou.connect(self._miniaturas_chegaram)
        self._atualizar_tudo()
        g = self.cfg.value("geometria")
        if g:
            self.restoreGeometry(g)
        else:
            self.resize(1500, 920)
        QTimer.singleShot(250, self._conferir_ffmpeg)

    # ---------- montagem
    def _acao(self, texto, slot, atalho=None, icone=None, dica=None):
        a = QAction(texto, self)
        if atalho:
            a.setShortcuts([QKeySequence(x) for x in (atalho if isinstance(atalho, (list, tuple)) else [atalho])])
        if icone is not None:
            a.setIcon(self.style().standardIcon(icone))
        if dica:
            a.setToolTip(dica)
            a.setStatusTip(dica)
        a.triggered.connect(slot)
        self.addAction(a)
        return a

    def _criar_acoes(self):
        S = QStyle.StandardPixmap
        self.a_novo = self._acao(_t("Novo projeto"), self.acao_novo, "Ctrl+N", S.SP_FileIcon)
        self.a_abrir_proj = self._acao(_t("Abrir projeto..."), self.acao_abrir_projeto, "Ctrl+O", S.SP_DialogOpenButton)
        self.a_salvar = self._acao(_t("Salvar projeto"), self.acao_salvar, "Ctrl+S", S.SP_DialogSaveButton)
        self.a_salvar_como = self._acao(_t("Salvar projeto como..."), lambda: self.acao_salvar(como=True), "Ctrl+Shift+S")
        self.a_base = self._acao(_t("Escolher a base..."), self.acao_base, "Ctrl+B", S.SP_DriveDVDIcon,
                                 _t("O arquivo de melhor qualidade (o BDRemux) que recebe as cenas"))
        self.a_fonte = self._acao(_t("Adicionar fontes..."), self.acao_fonte, "Ctrl+F", S.SP_FileDialogNewFolder,
                                  _t("Um ou mais arquivos que têm as cenas extras (DVD, TV, VHS, outra versão...)"))
        self.a_analisar = self._acao(_t("Analisar fontes"), self.acao_analisar, "F5", S.SP_BrowserReload,
                                     _t("Sincroniza cada fonte com a base e acha as cenas que só ela tem"))
        self.a_inserir = self._acao(_t("Inserir cena manualmente..."), self.acao_inserir, "Ctrl+I", None)
        self.a_remover = self._acao(_t("Remover o escolhido"), self.acao_remover, "Delete", S.SP_TrashIcon)
        self.a_ordem = self._acao(_t("Reordenar e esticar cenas..."), self.acao_ordem, "Ctrl+R", None,
                                  _t("Troca as cenas de uma fonte \"por cima\" de lugar, junta repetições e estica as "
                                  "cenas para caber no tempo de cada lugar"))
        self.a_marcar_i = self._acao(_t("Marcar início do corte"), lambda: self.marcar(0), "I")
        self.a_marcar_o = self._acao(_t("Marcar fim do corte"), lambda: self.marcar(1), "O")
        self.a_cortar = self._acao(_t("Cortar o trecho marcado do filme"), self.acao_cortar, "Ctrl+X", None,
                                   _t("Tira do filme os quadros da base entre as marcas I e O"))
        self.a_desfazer = self._acao(_t("Desfazer"), self.desfazer, "Ctrl+Z")
        self.a_refazer = self._acao(_t("Refazer"), self.refazer, ["Ctrl+Y", "Ctrl+Shift+Z"])
        self.a_previa = self._acao(_t("Prévia (tocar)"), self.acao_previa, "Space", S.SP_MediaPlay,
                                   _t("Gera e toca uma prévia da saída a partir da agulha (ou das emendas da cena)"))
        self.a_gerar = self._acao(_t("Gerar fan edit..."), self.acao_gerar, "Ctrl+G", S.SP_DialogApplyButton,
                                  _t("Gera o MKV final"))
        # na barra, so o rotulo minimo (o menu fica com o nome inteiro)
        for a, t in ((self.a_base, "Base"), (self.a_fonte, _t("Fontes")), (self.a_analisar, _t("Analisar")),
                     (self.a_inserir, _t("Inserir")), (self.a_remover, _t("Remover")), (self.a_ordem, _t("Reordenar")),
                     (self.a_previa, _t("Prévia")), (self.a_salvar, _t("Salvar")), (self.a_gerar, _t("Gerar"))):
            a.setIconText(t)
            if a.toolTip() == t:
                a.setToolTip(a.text())
        self.a_opcoes = self._acao(_t("Opções..."), self.acao_opcoes)
        self.a_sobre = self._acao(_t("Sobre o EternalFanEdit"), self.acao_sobre)
        self._acao(_t("Quadro anterior"), lambda: self.mover_agulha(-1), "Left")
        self._acao(_t("Quadro seguinte"), lambda: self.mover_agulha(1), "Right")
        self._acao(_t("Voltar 1 s"), lambda: self.mover_agulha(-int(round(float(self.projeto.fps())))), "Shift+Left")
        self._acao(_t("Avançar 1 s"), lambda: self.mover_agulha(int(round(float(self.projeto.fps())))), "Shift+Right")
        self._acao(_t("Emenda anterior"), lambda: self.ir_emenda(-1), "Ctrl+Left")
        self._acao(_t("Emenda seguinte"), lambda: self.ir_emenda(1), "Ctrl+Right")
        self.a_zoom_mais = self._acao(_t("Aproximar"), lambda: self.linha.zoom(1.6), ["+", "="])
        self.a_zoom_menos = self._acao(_t("Afastar"), lambda: self.linha.zoom(0.625), "-")
        self.a_tudo = self._acao(_t("Ver tudo"), lambda: self.linha.ver_tudo(), "0")
        # icones desenhados (os mesmos em qualquer sistema) para a barra da linha do tempo
        for a, nome in ((self.a_desfazer, "desfazer"), (self.a_refazer, "refazer"), (self.a_remover, "lixeira"),
                        (self.a_cortar, "tesoura"), (self.a_marcar_i, "marca_i"), (self.a_marcar_o, "marca_o"),
                        (self.a_inserir, "inserir"), (self.a_ordem, "ordem"), (self.a_zoom_mais, "zoom_mais"),
                        (self.a_zoom_menos, "zoom_menos"), (self.a_tudo, "ver_tudo")):
            a.setIcon(lt.icone(nome, 20))
        self.a_marcar_i.setToolTip(_t("Marcar o começo do trecho para cortar (I)"))
        self.a_marcar_o.setToolTip(_t("Marcar o fim do trecho para cortar (O)"))
        self.a_cortar.setToolTip(_t("Cortar da base o trecho marcado (Ctrl+X)"))
        self.a_desfazer.setToolTip(_t("Desfazer (Ctrl+Z)"))
        self.a_refazer.setToolTip(_t("Refazer (Ctrl+Y)"))
        self.a_inserir.setToolTip(_t("Inserir uma cena na mão no ponto da agulha (Ctrl+I)"))
        self.a_ordem.setToolTip(_t("Reordenar e esticar as cenas de uma fonte \"por cima\" (Ctrl+R)"))
        self.a_zoom_mais.setToolTip(_t("Aproximar (+ ou roda do mouse)"))
        self.a_zoom_menos.setToolTip(_t("Afastar (−)"))
        self.a_tudo.setToolTip(_t("Ver o filme inteiro (0)"))

    def _criar_tela(self):
        tb = QToolBar(_t("Principal"))
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for a in (self.a_base, self.a_fonte, self.a_analisar, None, self.a_inserir, self.a_remover, None,
                  self.a_previa, None, self.a_salvar, self.a_gerar):
            tb.addSeparator() if a is None else tb.addAction(a)
        self.addToolBar(tb)
        m = self.menuBar()
        arq = m.addMenu(_t("&Arquivo"))
        for a in (self.a_novo, self.a_abrir_proj, self.a_salvar, self.a_salvar_como, None, self.a_base, self.a_fonte,
                  None, self.a_gerar):
            arq.addSeparator() if a is None else arq.addAction(a)
        arq.addSeparator()
        arq.addAction(self._acao(_t("Sair"), self.close, "Ctrl+Q"))
        ed = m.addMenu(_t("&Editar"))
        for a in (self.a_desfazer, self.a_refazer, None, self.a_analisar, self.a_inserir, self.a_ordem,
                  self.a_remover, None, self.a_marcar_i, self.a_marcar_o, self.a_cortar):
            ed.addSeparator() if a is None else ed.addAction(a)
        ver = m.addMenu(_t("&Ver"))
        for a in (self.a_previa, self.a_zoom_mais, self.a_zoom_menos, self.a_tudo):
            ver.addAction(a)
        aj = m.addMenu(_t("A&juda"))
        aj.addAction(self.a_opcoes)
        aj.addAction(self.a_sobre)

        # --- esquerda: base, fontes, cenas
        esq = QTabWidget()
        w_f = QWidget()
        lf = QVBoxLayout(w_f)
        lf.setSpacing(6)
        self.lay_arquivos = lf
        t_base = ui_curto(QLabel(""), "BASE", _t("BASE  ·  o arquivo de melhor qualidade (o BDRemux)"))
        t_base.setStyleSheet("color:#8f93a3; font-size:8pt; font-weight:bold;")
        lf.addWidget(t_base)
        self.cartao_base = CartaoBase()
        lf.addWidget(self.cartao_base)
        hf = QHBoxLayout()
        t_fontes = ui_curto(QLabel(""), _t("FONTES"), _t("FONTES  ·  de onde vêm as cenas"))
        t_fontes.setStyleSheet("color:#8f93a3; font-size:8pt; font-weight:bold;")
        hf.addWidget(t_fontes, 1)
        b_mais = QToolButton()
        b_mais.setDefaultAction(self.a_fonte)
        b_mais.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        b_mais.setIcon(lt.icone("inserir", 18))
        b_mais.setAutoRaise(True)
        hf.addWidget(b_mais)
        lf.addLayout(hf)
        self.lista_fontes = QListWidget()
        self.lista_fontes.setViewMode(QListView.ViewMode.IconMode)
        self.lista_fontes.setFlow(QListView.Flow.LeftToRight)
        self.lista_fontes.setWrapping(True)
        self.lista_fontes.setResizeMode(QListView.ResizeMode.Adjust)
        self.lista_fontes.setMovement(QListView.Movement.Static)
        self.lista_fontes.setUniformItemSizes(True)
        self.lista_fontes.setSpacing(2)
        self.lista_fontes.setMouseTracking(True)
        self.lista_fontes.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.lista_fontes.setItemDelegate(DelegadoCartao(self))
        self.lista_fontes.setStyleSheet("QListWidget { background:#1d1e24; border:1px solid #33353f; "
                                        "border-radius:6px; }")
        self.lista_fontes.setToolTip(_t("Arraste arquivos para cá (ou use \"Adicionar fontes\")"))
        self.lista_fontes.currentRowChanged.connect(self._fonte_escolhida)
        self.lista_fontes.itemDoubleClicked.connect(lambda _it: self._ir_para_fonte())
        self.lista_fontes.setMinimumHeight(DelegadoCartao.ALTURA + 12)   # 1.8.1: um cartao inteiro a vista
        lf.addWidget(self.lista_fontes, 1)
        # ajustes da fonte escolhida: escondidos ate a pessoa pedir (a lista de arquivos fica com o espaco)
        self.b_ajustes = QToolButton()
        ui_curto(self.b_ajustes, _t("Ajustes"), _t("Ajustes da análise da fonte escolhida"))
        self.b_ajustes.setCheckable(True)
        self.b_ajustes.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_ajustes.setArrowType(Qt.ArrowType.RightArrow)
        self.b_ajustes.setAutoRaise(True)
        self.b_ajustes.setStyleSheet("color:#aab0c2;")
        self.b_ajustes.toggled.connect(self._mostrar_ajustes)
        lf.addWidget(self.b_ajustes)
        self.w_fonte = QWidget()
        ff = QFormLayout(self.w_fonte)
        ff.setContentsMargins(0, 0, 0, 0)
        ff.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        # 1.6: sincronizar pelo som ou pela imagem
        self.cb_modo_sinc = combo_estreito(QComboBox(), 14)
        ui_opcao(self.cb_modo_sinc, _t("Som"), "som", _t("Som (se o som for outro, vai pela imagem sozinho)"))
        ui_opcao(self.cb_modo_sinc, _t("Imagem"), "imagem", _t("Imagem (o mesmo vídeo com outra música)"))
        self.cb_modo_sinc.setToolTip(
            ui_dica(_t("Som: a fonte é encontrada na base pelo áudio (o mesmo filme/show com o mesmo som). É o padrão. Se o "
            "som da fonte não tiver nada a ver com o da base, a análise passa sozinha para a imagem.\n"
            "Imagem: cada quadro da base é procurado na fonte. Serve para o mesmo videoclipe com outra música, uma "
            "edição diferente do mesmo material (cenas fora de ordem, repetidas, aceleradas) ou uma fonte sem som. "
            "Nos pedaços \"por cima\" só a IMAGEM da fonte entra: o som continua sempre o da base.\n"
            "Mudar aqui pede uma análise nova (F5).")))
        self.cb_modo_sinc.currentIndexChanged.connect(self._modo_sinc)
        ff.addRow(ui_rotulo(_t("Sincronia:"), _t("Sincronizar pela")), self.cb_modo_sinc)
        # 1.8: troca suave fonte <-> base dentro da mesma cena
        self.cb_transicao = combo_estreito(QComboBox(), 14)
        for txt, seg in ((_t("Suave 0,5 s"), 0.5), (_t("Suave 1 s"), 1.0), (_t("Suave 0,25 s"), 0.25), (_t("Seca"), 0.0)):
            self.cb_transicao.addItem(txt, seg)
        self.cb_transicao.setToolTip(
            ui_dica(_t("Numa fonte sincronizada pela imagem, quando a imagem passa da fonte para a base (ou volta) no meio de "
            "uma cena (a fonte não tem aqueles quadros), a troca de qualidade e de cor aparece de repente. Suave: a "
            "imagem de uma se mistura aos poucos com a da outra, no mesmo momento, durante esse tempo (só nos "
            "quadros da fonte, perto da troca). Nos cortes de cena e nas telas pretas a troca continua seca.\n"
            "Precisa da análise da 1.8 (se a fonte foi analisada antes, analise de novo).")))
        self.cb_transicao.currentIndexChanged.connect(self._transicao)
        ff.addRow(ui_rotulo(_t("Troca:"), _t("Troca fonte ↔ base na mesma cena")), self.cb_transicao)
        # 1.8: no formato desta fonte, a base fica parecida com ela (cores e nitidez; nada inventado)
        self.cb_igualar_base = combo_estreito(QComboBox(), 14)
        for txt, val in ((_t("Cores e nitidez"), "cores_nitidez"), (_t("Só cores"), "cores"), (_t("Não"), "nao")):
            self.cb_igualar_base.addItem(txt, val)
        self.cb_igualar_base.setToolTip(
            ui_dica(_t("Quando o vídeo final sai no formato desta fonte, os pedaços que vêm da base são recodificados nesse "
            "formato. Com isto ligado, eles saem com as cores (brilho, contraste, tom, saturação) e a nitidez "
            "aproximadas das da fonte, para a troca entre as duas aparecer menos.\n"
            "Sem IA e sem nada inventado: só filtros comuns do FFmpeg (curvas de cor, mistura de canais e máscara de "
            "nitidez, que realça as bordas que já existem), medidos nos quadros em que base e fonte são iguais.\n"
            "No formato da base nada muda: a base continua copiada sem perda.")))
        self.cb_igualar_base.currentIndexChanged.connect(self._igualar_base)
        ff.addRow(ui_rotulo(_t("Igualar base:"), _t("Base parecida com a fonte")), self.cb_igualar_base)
        self.cb_faixa_fonte = combo_estreito(QComboBox(), 14)
        self.cb_faixa_fonte.currentIndexChanged.connect(self._faixa_sinc)
        self.cb_faixa_base = combo_estreito(QComboBox(), 14)
        self.cb_faixa_base.currentIndexChanged.connect(self._faixa_sinc)
        ff.addRow(ui_rotulo(_t("Som da fonte:"), _t("Som da fonte para sincronizar")), self.cb_faixa_fonte)
        ff.addRow(ui_rotulo(_t("Som da base:"), _t("Som da base para comparar")), self.cb_faixa_base)
        self.ck_igualar_fonte = ui_curto(QCheckBox(""), _t("Igual à base"), _t("Imagem igual à da base (mesma proporção)"))
        self.ck_igualar_fonte.setToolTip(ui_dica((_t("Imagem igual à da base (mesma proporção)")) + "\n" + (_t("Liga: a imagem da fonte entra com a MESMA proporção e a mesma posição da imagem da base, medidas comparando quadros iguais das duas. Assim a imagem não estica nem encolhe quando um trecho dá lugar ao outro (mesmo que um dos dois tenha sido capturado com a proporção um pouco errada, como é comum em VHS). Onde a imagem da fonte não cobre a tela num pedaço \"por cima\", a base aparece por baixo.\nDesliga: cada trecho fica com a proporção dele (a fonte com pixels quadrados, como o arquivo dela diz).\nVale para todos os pedaços desta fonte."))))
        self.ck_igualar_fonte.toggled.connect(self._igualar_fonte)
        ff.addRow(self.ck_igualar_fonte)
        # 1.4: qualidade da imagem (EternalQuality): decide se a fonte fica por cima ou so completa a base
        self.lb_qual_fonte = QLabel("")
        self.lb_qual_fonte.setWordWrap(True)
        ff.addRow(self.lb_qual_fonte)
        hq = QHBoxLayout()
        self.b_qual_comparar = ui_curto(QPushButton(""), _t("Comparar imagem"), _t("Comparar a imagem (EternalQuality)"))
        self.b_qual_comparar.setToolTip(ui_dica((_t("Comparar a imagem (EternalQuality)")) + "\n" + (_t("Mede qual cópia tem a melhor imagem num trecho que a fonte e a base têm em "
                                        "comum, com o motor do EternalQuality.\nMelhor que a base: a fonte fica por "
                                        "cima. Pior ou empatada: ela só completa o que falta na base."))))
        self.b_qual_comparar.clicked.connect(lambda: self.acao_qualidade())
        self.b_qual_rel = ui_curto(QPushButton(""), _t("Relatório…"), _t("Usar relatório..."))
        self.b_qual_rel.setToolTip(ui_dica((_t("Usar relatório...")) + "\n" + (_t("Um relatório que você já fez no EternalQuality (.eternalquality.json ou o .html) "
                                   "comparando a base com esta fonte."))))
        self.b_qual_rel.clicked.connect(lambda: self.acao_qualidade(relatorio=True))
        hq.addWidget(self.b_qual_comparar, 1)
        hq.addWidget(self.b_qual_rel)
        ff.addRow(hq)
        self.lb_fonte = QLabel("")
        self.lb_fonte.setWordWrap(True)
        self.lb_fonte.setStyleSheet("color:#aaa;")
        ff.addRow(self.lb_fonte)
        # 1.8.1: os ajustes rolam dentro do espaco que sobra (antes, numa tela sem altura para tudo, as linhas eram
        # espremidas umas por cima das outras e a lista de fontes sumia)
        self.rolar_fonte = QScrollArea()
        self.rolar_fonte.setWidget(self.w_fonte)
        self.rolar_fonte.setWidgetResizable(True)
        self.rolar_fonte.setFrameShape(QFrame.Shape.NoFrame)
        self.rolar_fonte.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolar_fonte.setMinimumHeight(90)
        self.rolar_fonte.setVisible(False)
        lf.addWidget(self.rolar_fonte, 2)
        hb = QHBoxLayout()
        for txt, fn in ((_t("Adicionar"), self.acao_fonte), (_t("Remover"), self._remover_fonte),
                        (_t("Analisar"), self.acao_analisar)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            hb.addWidget(b)
        lf.addLayout(hb)
        esq.addTab(w_f, _t("Arquivos"))
        w_c = QWidget()
        lc = QVBoxLayout(w_c)
        self.arvore = QTreeWidget()
        self.arvore.setToolTip(ui_dica(_t("Marque uma cena para ela entrar no filme. Clique para ver onde ela fica.")))
        self.arvore.setAccessibleName(_t("Cenas encontradas"))
        self.arvore.setIconSize(QSize(64, 36))
        self.arvore.setHeaderHidden(True)
        self.arvore.itemChanged.connect(self._cena_marcada)
        self.arvore.itemClicked.connect(self._cena_clicada_lista)
        self.arvore.itemDoubleClicked.connect(lambda it, col: self.acao_comparar(it))
        self.arvore.currentItemChanged.connect(lambda it, _a: self._botao_comparar(it))
        lc.addWidget(self.arvore, 1)
        # 1.4.1: comparar as duas versoes de uma cena "diferente" (video e imagens, na mesma minutagem)
        self.b_comparar = ui_curto(QPushButton(""), _t("Comparar…"), _t("Comparar as versões (base × fonte)..."))
        self.b_comparar.setToolTip(ui_dica((_t("Comparar as versões (base × fonte)...")) + "\n" + (_t("Para uma versão diferente: as duas versões lado a lado, tocando juntas e em "
                                   "imagens nos mesmos pontos, para escolher qual fica no filme. "
                                   "(Também com duplo clique na cena.)"))))
        self.b_comparar.setEnabled(False)
        self.b_comparar.clicked.connect(lambda: self.acao_comparar(self.arvore.currentItem()))
        lc.addWidget(self.b_comparar)
        esq.addTab(w_c, _t("Cenas"))
        esq.setTabToolTip(1, _t("Cenas encontradas"))
        w_x = QWidget()
        lx = QVBoxLayout(w_x)
        lx.addWidget(ui_curto(QLabel(""), _t("Faixas do vídeo final"), _t("Faixas do arquivo final (as da base, na mesma ordem). Para mudar a ordem ou acrescentar dublagens, use o EternalDub depois (ou antes).")))
        self.lista_faixas = QListWidget()
        self.lista_faixas.itemChanged.connect(self._faixa_marcada)
        lx.addWidget(self.lista_faixas, 1)
        esq.addTab(w_x, _t("Faixas"))
        self.abas_esq = esq

        # --- centro: previa + controles
        centro = QWidget()
        lcen = QVBoxLayout(centro)
        lcen.setContentsMargins(0, 0, 0, 0)
        self.previa = AreaPrevia()
        lcen.addWidget(self.previa, 1)
        hc = QHBoxLayout()
        for txt, fn, det in ((_t("⏮ emenda"), lambda: self.ir_emenda(-1), _t("Emenda anterior (Ctrl+←)")),
                              (_t("◀ quadro"), lambda: self.mover_agulha(-1), _t("Quadro anterior (←)")),
                              (_t("▶ Prévia"), self.acao_previa, _t("Gerar e tocar a prévia (Espaço)")),
                              (_t("quadro ▶"), lambda: self.mover_agulha(1), _t("Quadro seguinte (→)")),
                              (_t("emenda ⏭"), lambda: self.ir_emenda(1), _t("Emenda seguinte (Ctrl+→)"))):
            b = QPushButton(txt)
            b.setToolTip(det)
            b.setAccessibleName(det)
            b.clicked.connect(fn)
            hc.addWidget(b)
            if txt.startswith("▶"):
                self.b_tocar = b
        self.ck_emendas = ui_curto(QCheckBox(""), _t("Emendas"), _t("Ver emendas da cena"))
        self.ck_emendas.setToolTip(ui_dica((_t("Ver emendas da cena")) + "\n" + (_t("Com uma cena escolhida: as 4 imagens das duas emendas (antes/depois)"))))
        self.ck_emendas.setChecked(True)
        self.ck_emendas.toggled.connect(lambda _: self._atualizar_previa())
        hc.addWidget(self.ck_emendas)
        hc.addStretch(1)
        self.lb_tempo = QLabel("")
        self.lb_tempo.setStyleSheet("font-family:monospace; color:#9cd; font-size:11pt;")
        hc.addWidget(self.lb_tempo)
        lcen.addLayout(hc)

        # --- direita: inspetor
        self.inspetor = Inspetor(self)
        self.inspetor.mudou.connect(self._inspetor_mudou)
        self.inspetor.pedir_previa.connect(self.acao_previa)
        self.inspetor.pedir_remover.connect(self.acao_remover)

        cima = QSplitter(Qt.Orientation.Horizontal)
        cima.addWidget(esq)
        cima.addWidget(centro)
        cima.addWidget(self.inspetor)
        cima.setSizes([400, 720, 420])
        cima.setStretchFactor(1, 1)

        # --- embaixo: linha do tempo + registro
        baixo = QTabWidget()
        wl = QWidget()
        ll = QVBoxLayout(wl)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        ll.addWidget(self._barra_da_linha())
        self.linha = lt.LinhaTempo(self.miniaturas, self.ondas)
        self.barra = QScrollBar(Qt.Orientation.Horizontal)
        self.vbarra = QScrollBar(Qt.Orientation.Vertical)
        self.linha.barra = self.barra
        self.linha.vbarra = self.vbarra
        self.barra.valueChanged.connect(self.linha.rolar_para)
        self.vbarra.valueChanged.connect(self.linha.rolar_vertical)
        self.linha.agulha_mudou.connect(self._agulha_mudou)
        self.linha.segmento_escolhido.connect(self._segmento_escolhido)
        self.linha.cena_clicada.connect(self._cena_clicada_linha)
        self.linha.cena_alternar.connect(self.alternar_cena)
        self.linha.fonte_clicada.connect(self._fonte_clicada_linha)
        self.linha.sobrepor_alternar.connect(self.alternar_sobreposicao)
        self.linha.qualidade_pedida.connect(lambda fo, rel: self.acao_qualidade(fo, rel))
        self.linha.remover_segmento.connect(self._remover_segmento_linha)
        self.linha.ordem_pedida.connect(lambda seg: self.acao_ordem(seg))
        self.linha.zoom_mudou.connect(self._zoom_mudou)
        grade = QGridLayout()
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setSpacing(0)
        grade.addWidget(self.linha, 0, 0)
        grade.addWidget(self.vbarra, 0, 1)
        grade.addWidget(self.barra, 1, 0)
        ll.addLayout(grade, 1)
        baixo.addTab(wl, _t("Linha do tempo"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("font-family:monospace;")
        baixo.addTab(self.log, _t("Registro"))
        aba_registro(baixo, 1, self.log)
        self.abas_baixo = baixo

        vert = QSplitter(Qt.Orientation.Vertical)
        vert.addWidget(cima)
        vert.addWidget(baixo)
        vert.setSizes([520, 420])
        self.setCentralWidget(vert)
        self.prog = QProgressBar()
        self.prog.setRange(0, 1000)
        self.prog.setMaximumWidth(260)
        self.prog.hide()
        self.b_cancelar = QPushButton(_t("Cancelar"))
        self.b_cancelar.clicked.connect(self._cancelar_tarefa)
        self.b_cancelar.hide()
        self.statusBar().addPermanentWidget(self.prog)
        self.statusBar().addPermanentWidget(self.b_cancelar)

    def _barra_da_linha(self):
        """A barra da linha do tempo, como a dos editores de video: desfazer, cortar, inserir, zoom."""
        w = QWidget()
        w.setObjectName("barraLinha")
        w.setStyleSheet("#barraLinha { background:#23242c; border-bottom:1px solid #15161a; }")
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 2, 8, 2)
        h.setSpacing(2)

        def botao(acao):
            b = QToolButton()
            b.setDefaultAction(acao)
            b.setAutoRaise(True)
            b.setIconSize(QSize(20, 20))
            h.addWidget(b)
            return b

        def separador():
            f = QFrame()
            f.setFrameShape(QFrame.Shape.VLine)
            f.setStyleSheet("color:#3a3c48;")
            h.addSpacing(4)
            h.addWidget(f)
            h.addSpacing(4)
        for a in (self.a_desfazer, self.a_refazer, self.a_remover):
            botao(a)
        separador()
        for a in (self.a_marcar_i, self.a_marcar_o, self.a_cortar):
            botao(a)
        separador()
        b = botao(self.a_inserir)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        b = botao(self.a_ordem)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        h.addStretch(1)
        self.lb_duracao = QLabel("")
        self.lb_duracao.setStyleSheet("color:#9aa0b4;")
        h.addWidget(self.lb_duracao)
        h.addSpacing(18)
        botao(self.a_zoom_menos)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(0, 1000)
        self.zoom_slider.setFixedWidth(150)
        self.zoom_slider.setToolTip(_t("Zoom da linha do tempo (do filme inteiro até quadro a quadro)"))
        self.zoom_slider.valueChanged.connect(lambda v: self.linha.definir_zoom_frac(v / 1000.0))
        h.addWidget(self.zoom_slider)
        botao(self.a_zoom_mais)
        botao(self.a_tudo)
        return w

    def _zoom_mudou(self):
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(int(round(self.linha.zoom_frac() * 1000)))
        self.zoom_slider.blockSignals(False)

    def poster(self, caminho, altura):
        """Miniatura de um arquivo (para os cartoes): None enquanto nao fica pronta."""
        try:
            f = core.sondar(caminho, self.ferr)
        except Exception:
            return None
        return self.miniaturas.obter(caminho, round(lt.tempo_poster(f), 1), altura, passo=1e9)

    def _miniaturas_chegaram(self):
        self.lista_fontes.viewport().update()
        self._imagem_base()
        self._icones_das_cenas()

    def _imagem_base(self):
        f = self.projeto.filme
        if f is None:
            return
        img = self.poster(f.caminho, self.cartao_base.img.height())
        if img is not None:
            self.cartao_base.definir_imagem(img, (f.caminho, img.cacheKey()))

    def _fonte_clicada_linha(self, fo):
        if fo in self.projeto.fontes:
            self.abas_esq.setCurrentIndex(0)
            self.lista_fontes.setCurrentRow(self.projeto.fontes.index(fo))

    def _ir_para_fonte(self):
        """Duplo clique num cartao: analisa a fonte (se ainda nao foi) ou mostra as cenas dela."""
        i = self.lista_fontes.currentRow()
        if not (0 <= i < len(self.projeto.fontes)):
            return
        if self.projeto.fontes[i].analise is None:
            self.acao_analisar()
        else:
            self.abas_esq.setCurrentIndex(1)

    def alternar_sobreposicao(self, fo, ligar=None):
        """
        Liga/desliga uma fonte "por cima" (ligada por padrao): onde ela casa com a base (pela analise), a imagem e
        o som dela entram no filme no lugar da base. A Fonte 1 tem prioridade sobre a 2, e assim por diante; cenas
        inseridas e cortes ficam como estao. Antes (ou durante) a analise so muda a escolha: ela vale quando a
        analise terminar.
        """
        p = self.projeto
        if fo not in p.fontes:
            return
        ligar = (not fo.sobrepor) if ligar is None else bool(ligar)
        if ligar == fo.sobrepor:
            return
        self.guardar_desfazer()
        fo.sobrepor = ligar
        p.refazer_sobreposicoes()
        p.alterado = True
        if not ligar:
            self.escrever(_t("%s não fica mais por cima da base (dela, só entram as cenas que você escolher).")
                          % fo.nome)
        elif fo.analise is None or self.linha.ao_vivo.get(fo.id) is not None:
            self.escrever(_t("%s vai ficar por cima da base assim que a análise dela terminar.") % fo.nome)
        else:
            self._contar_por_cima(fo)
        self.linha.sel = None
        self._atualizar_tudo()

    def _contar_por_cima(self, fo):
        """Diz no registro onde a fonte por cima substitui a base (e avisa se a imagem dela e menor que a da base)."""
        p = self.projeto
        pedacos = [s for s in p.linha if s.sobreposicao == fo.id]
        if not pedacos:
            self.escrever(_t("%s: não sobrou nenhum pedaço da base para ela cobrir (outra fonte por cima ou cenas já "
                          "ocupam esses trechos).") % fo.nome)
            return
        seg = sum(p.quadros_segmento(s) for s in pedacos) / float(p.fps())
        self.escrever(_t("%s fica por cima da base em %d pedaço(s) (%s): ali a imagem e o som dela substituem os da "
                      "base, na prévia e no arquivo final.") % (fo.nome, len(pedacos), fmt_curto(seg)))
        try:
            v = core.sondar(fo.caminho, self.ferr).video
        except core.ErroFanEdit:
            v = None
        b = p.filme.video if p.filme else None
        if v is not None and b is not None and v.largura * v.altura < b.largura * b.altura:
            self.escrever(_t("   Atenção: a imagem de %s (%s) é menor que a da base (%s). Se ela serve só para as "
                          "cenas extras, desligue \"por cima\" na faixa dela.") % (fo.nome, lt.resumo_video(v),
                                                                                 lt.resumo_video(b)))

    def _remover_segmento_linha(self, s):
        self.linha.sel = s
        self.acao_remover()

    def _ao_vivo(self, fid, d):
        """O que a analise em andamento ja sabe vai direto para a linha do tempo e para o cartao da fonte."""
        fo = self.projeto.fonte(fid)
        vivo = self.linha.ao_vivo.get(fid)
        if fo is None or vivo is None:
            return
        fase = d.get("fase")
        if "onda" in d and self.projeto.filme is not None:
            self.ondas.definir(self.projeto.filme.caminho if fase == "audio_base" else fo.caminho, d["pos"],
                               d["onda"])
        for k in ("texto", "r", "janelas", "trechos", "cenas", "f", "fonte_duracao"):
            if k in d:
                vivo[k] = d[k]
        if fase == "cena" and vivo.get("cenas") is not None:
            c = d["cena"]
            vivo["cenas"] = [c if x["id"] == c["id"] else x for x in vivo["cenas"]]
        if fase:
            vivo["fase"] = fase
        self.linha.atualizar_logo()
        self.lista_fontes.viewport().update()

    # ---------- utilidades
    def status(self, texto):
        self.statusBar().showMessage(texto, 8000)

    def escrever(self, texto):
        self.log.appendPlainText(texto)

    def pasta_inicial(self):
        return self.cfg.value("pasta", "") or str(Path.home())

    def _guardar_pasta(self, arq):
        self.cfg.setValue("pasta", os.path.dirname(arq))

    def _conferir_ffmpeg(self):
        problemas, avisos = core.checar_recursos(self.ferr)
        if problemas:
            QMessageBox.warning(self, NOME_APP, "\n".join(problemas) + _t("\n\nNo Prompt de Comando:  winget install "
                                                                       "Gyan.FFmpeg\nou indique o caminho em "
                                                                       "Ajuda > Opções."))
        for a in avisos:
            self.escrever(_t("AVISO: ") + a)
        self.escrever("%s %s — %s" % (NOME_APP, VERSAO, core.versao_ffmpeg(self.ferr)))

    def ocupado(self):
        # ocupada ate o resultado da tarefa ser tratado (nao so ate a linha de execucao acabar)
        return getattr(self, "_tarefa_ativa", False) or (self.tarefa is not None and self.tarefa.isRunning())

    def rodar(self, texto, fn, ao_terminar=None, ao_falhar=None):
        if self.ocupado():
            QMessageBox.information(self, NOME_APP, _t("Espere a tarefa atual terminar (ou cancele)."))
            if ao_falhar:
                ao_falhar()
            return
        self.escrever("\n== " + texto)
        self._tarefa_ativa = True
        self.tarefa = Tarefa(fn)
        self.tarefa.msg.connect(self.escrever)
        self.tarefa.prog.connect(lambda f: self.prog.setValue(int(f * 1000)))

        def ok(r):
            self._tarefa_ativa = False
            self._fim_tarefa()
            if ao_terminar:
                ao_terminar(r)

        def erro(t):
            self._tarefa_ativa = False
            if ao_falhar:
                ao_falhar()
            self._fim_tarefa()
            if t == "__cancelado__":
                self.escrever(_t("Cancelado."))
            elif t.startswith("__erro__"):
                self.escrever(_t("ERRO: ") + t[8:])
                QMessageBox.warning(self, NOME_APP, t[8:])
            else:
                self.escrever(t)
                QMessageBox.critical(self, NOME_APP, _t("Erro inesperado. Veja o Registro."))
        self.tarefa.ok.connect(ok)
        self.tarefa.erro.connect(erro)
        self.prog.setValue(0)
        self.prog.show()
        self.b_cancelar.show()
        self.status(texto)
        self.tarefa.start()

    def _fim_tarefa(self):
        self.prog.hide()
        self.b_cancelar.hide()
        self._atualizar_tudo()

    def _cancelar_tarefa(self):
        if self.tarefa is not None:
            self.tarefa.cancelar.set()

    def _igualar_fonte(self, sim):
        i = self.lista_fontes.currentRow()
        if 0 <= i < len(self.projeto.fontes):
            self.definir_igualar(self.projeto.fontes[i], sim)

    def definir_igualar(self, fo, sim):
        """Imagem da fonte igual a da base (mesma proporcao nos dois trechos) ou com a proporcao dela."""
        if fo is None or bool(fo.igualar) == bool(sim):
            return
        self.guardar_desfazer()
        fo.igualar = bool(sim)
        self.projeto.alterado = True
        self.escrever(_t("Imagem de %s: %s.") % (fo.nome, texto_origem_imagem(fo)))
        self._atualizar_tudo()

    # ---------- desfazer
    def guardar_desfazer(self):
        self.desfazer_pilha.append(self.projeto.foto())
        if len(self.desfazer_pilha) > 100:
            del self.desfazer_pilha[0]
        self.refazer_pilha.clear()

    def desfazer(self):
        if not self.desfazer_pilha:
            return
        self.refazer_pilha.append(self.projeto.foto())
        self.projeto.restaurar(self.desfazer_pilha.pop())
        self.linha.sel = None
        self._atualizar_tudo()

    def refazer(self):
        if not self.refazer_pilha:
            return
        self.desfazer_pilha.append(self.projeto.foto())
        self.projeto.restaurar(self.refazer_pilha.pop())
        self.linha.sel = None
        self._atualizar_tudo()

    # ---------- acoes de arquivo
    def _pode_descartar(self):
        if not self.projeto.alterado or self.projeto.filme is None:
            return True
        r = QMessageBox.question(self, NOME_APP, _t("O projeto tem mudanças não salvas. Salvar agora?"),
                                 QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
                                 QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Save:
            return self.acao_salvar()
        return r == QMessageBox.StandardButton.Discard

    def acao_novo(self):
        if not self._pode_descartar():
            return
        self.projeto = core.Projeto()
        self.desfazer_pilha.clear()
        self.refazer_pilha.clear()
        self.linha.sel = None
        self._atualizar_tudo()

    def acao_abrir_projeto(self, arq=None):
        if not self._pode_descartar():
            return
        if not arq:
            arq, _ = QFileDialog.getOpenFileName(self, _t("Abrir projeto"), self.pasta_inicial(),
                                                 _t("Projetos do EternalFanEdit (*.efe)"))
        if not arq:
            return
        try:
            p = core.Projeto.abrir(arq, self.ferr)
        except Exception as e:
            QMessageBox.warning(self, NOME_APP, _t("Não consegui abrir o projeto:\n%s") % e)
            return
        self._guardar_pasta(arq)
        self.projeto = p
        if p.filme is not None:
            try:
                core.medir_video(self.ferr, p.filme)
            except Exception:
                pass
        faltando = [fo.caminho for fo in p.fontes if not os.path.isfile(fo.caminho)]
        if p.base and not os.path.isfile(p.base):
            faltando.insert(0, p.base)
        if faltando:
            QMessageBox.warning(self, NOME_APP, _t("Estes arquivos do projeto não foram encontrados:\n\n") +
                                "\n".join(faltando))
        if p.filme is not None and any(s.sobreposicao for s in p.linha):
            # 1.4.1: um projeto montado pela 1.4 podia ter pedacos repetidos (fonte por cima + versao diferente);
            # refazer as fontes por cima conserta
            antes = p.total_quadros()
            p.refazer_sobreposicoes()
            dif = (antes - p.total_quadros()) / float(p.fps())
            if dif > 0:
                self.escrever(_t("Projeto consertado: tirei %s de trechos repetidos (fonte por cima + versão "
                              "diferente, um erro da versão 1.4).") % fmt(dif))
            else:
                p.alterado = False
        self.desfazer_pilha.clear()
        self.refazer_pilha.clear()
        self.linha.sel = None
        self.linha.ao_vivo.clear()
        self.miniaturas.esquecer()
        if p.filme is not None:
            self.ondas.carregar_guardadas(p.filme)
        for fo in p.fontes:
            try:
                f = core.sondar(fo.caminho, self.ferr)
                self.ondas.carregar_guardadas(f, [(fo.analise or {}).get("faixa_fonte", fo.faixa_sinc or 0)])
            except core.ErroFanEdit:
                pass
        self._atualizar_tudo()
        self.linha.ver_tudo()

    def acao_salvar(self, como=False):
        p = self.projeto
        if p.filme is None:
            return False
        arq = p.caminho
        if como or not arq:
            sug = os.path.splitext(p.filme.caminho)[0] + core.EXT_PROJETO
            arq, _ = QFileDialog.getSaveFileName(self, _t("Salvar projeto"), sug, _t("Projeto do EternalFanEdit (*.efe)"))
            if not arq:
                return False
            if not arq.lower().endswith(core.EXT_PROJETO):
                arq += core.EXT_PROJETO
        try:
            p.salvar(arq)
        except OSError as e:
            QMessageBox.warning(self, NOME_APP, _t("Não consegui salvar:\n%s") % e)
            return False
        self._guardar_pasta(arq)
        self.status(_t("Projeto salvo: %s") % arq)
        self._titulo()
        return True

    def acao_base(self, arq=None, depois=None):
        if not arq:
            arq, _ = QFileDialog.getOpenFileName(self, _t("Arquivo base (o de melhor qualidade, ex.: BDRemux)"),
                                                 self.pasta_inicial(), _t("Vídeos (*.mkv *.mp4 *.webm *.m2ts *.ts *.mov);;"
                                                                       "Todos (*)"))
        if not arq:
            return
        if self.projeto.filme is not None and self.projeto.segmentos_fonte():
            r = QMessageBox.question(self, NOME_APP, _t("Trocar a base apaga a linha do tempo atual (as cenas "
                                                     "inseridas). Continuar?"))
            if r != QMessageBox.StandardButton.Yes:
                return
        self._guardar_pasta(arq)
        ferr = self.ferr

        def trabalho(msg, prog, cancelar):
            msg(_t("Lendo %s...") % arq)
            f = core.sondar(arq, ferr, cache=False)
            if f.video is None:
                raise core.ErroFanEdit(_t("O arquivo não tem vídeo."))
            core.medir_video(ferr, f, cancelar)
            return f

        def pronto(f):
            problema = core.codificador_da_base(ferr, f.video.codec)
            if problema:
                QMessageBox.warning(self, NOME_APP, problema + _t(" Escolha outro arquivo."))
                return
            self.projeto.definir_base(arq, f)
            self.projeto.caminho = None
            for fo in self.projeto.fontes:
                fo.analise = None
                fo.qualidade = None                 # a imagem foi comparada com a base antiga
            self.miniaturas.esquecer()
            self.linha.ao_vivo.clear()
            self.ondas.carregar_guardadas(f)
            self.desfazer_pilha.clear()
            self.escrever(_t("Base: %s — %s, %d quadros (%s)") % (f.nome(), f.video.rotulo(), f.n_quadros,
                                                             fmt(self.projeto.duracao())))
            self._atualizar_tudo()
            self.linha.ver_tudo()
            if depois:
                depois()
        self.rodar(_t("Abrindo a base"), trabalho, pronto)

    def acao_fonte(self):
        if self.projeto.filme is None:
            QMessageBox.information(self, NOME_APP, _t("Escolha a base primeiro (o BDRemux)."))
            return
        arqs, _ = QFileDialog.getOpenFileNames(self, _t("Adicionar fontes (um ou mais arquivos com as cenas extras)"),
                                               self.pasta_inicial(),
                                               _t("Vídeos (*.mkv *.mp4 *.webm *.avi *.vob *.ts *.m2ts *.mpg *.mov *.wmv);;"
                                               "Todos (*)"))
        self.adicionar_fontes(arqs)

    def adicionar_fontes(self, arqs):
        """Poe os arquivos como fontes (a base e os que ja estao na lista ficam de fora)."""
        p = self.projeto
        if p.filme is None or not arqs:
            return
        mesmo = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))  # noqa
        novos = 0
        for arq in arqs:
            if mesmo(arq, p.filme.caminho):
                self.escrever(_t("%s é a base: não entra como fonte.") % os.path.basename(arq))
                continue
            if any(mesmo(arq, fo.caminho) for fo in p.fontes):
                self.escrever(_t("%s já está nas fontes.") % os.path.basename(arq))
                continue
            try:
                f = core.sondar(arq, self.ferr)
            except core.ErroFanEdit as e:
                QMessageBox.warning(self, NOME_APP, str(e))
                continue
            if f.video is None:
                QMessageBox.warning(self, NOME_APP, _t("%s precisa ter vídeo.") % os.path.basename(arq))
                continue
            fo = p.adicionar_fonte(arq)                 # por padrao, por cima da base (onde casar)
            if not f.audios:
                fo.sinc = "imagem"                      # 1.6: sem som, so pela imagem
            self.ondas.carregar_guardadas(f, [fo.faixa_sinc or 0])
            self.escrever(_t("Fonte: %s — %s (depois da análise, a comparação da imagem decide: melhor que a base, "
                          "ela fica por cima; pior, só completa o que falta. O menu da faixa dela muda isso)") % (
                              f.nome(), f.video.rotulo()))
            self._guardar_pasta(arq)
            novos += 1
        self._atualizar_tudo()
        if novos:
            self.abas_esq.setCurrentIndex(0)
            self.lista_fontes.setCurrentRow(len(p.fontes) - 1)

    def _remover_fonte(self):
        i = self.lista_fontes.currentRow()
        if i < 0 or i >= len(self.projeto.fontes):
            return
        fo = self.projeto.fontes[i]
        usadas = self.projeto.segmentos_fonte(fo.id)
        if usadas:
            r = QMessageBox.question(self, NOME_APP, _t("Esta fonte tem %d cena(s) na linha do tempo; elas saem "
                                                     "também. Continuar?") % len(usadas))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.guardar_desfazer()
        for s in usadas:
            self.projeto.remover_segmento(s)
        self.projeto.fontes.remove(fo)
        self._atualizar_tudo()

    def acao_analisar(self):
        p = self.projeto
        if p.filme is None or not p.fontes:
            QMessageBox.information(self, NOME_APP, _t("Escolha a base e adicione pelo menos uma fonte."))
            return
        if self.ocupado():
            QMessageBox.information(self, NOME_APP, _t("Espere a tarefa atual terminar (ou cancele)."))
            return
        i = self.lista_fontes.currentRow()
        alvo = [p.fontes[i]] if 0 <= i < len(p.fontes) and p.fontes[i].analise is not None else \
            [fo for fo in p.fontes if fo.analise is None] or p.fontes
        alvo = [fo for fo in alvo if os.path.isfile(fo.caminho)]
        if not alvo:
            QMessageBox.information(self, NOME_APP, _t("Os arquivos das fontes não foram encontrados."))
            return
        ferr = self.ferr
        sinal = self.analise_parcial
        comparar_q = self.cfg.value("eq_auto", "true") not in ("false", False, "0")
        pasta_eq = self.pasta_eternalquality() if comparar_q else None      # lido aqui (QSettings: nesta linha)
        # a linha do tempo ja mostra cada fonte na fila; a analise vai mandando o que descobre
        for fo in alvo:
            self.linha.ao_vivo[fo.id] = {"fase": "fila", "texto": _t("Na fila"), "f": 0.0}
        self.linha.update()
        self.lista_fontes.viewport().update()

        def trabalho(msg, prog, cancelar):
            res = {}
            for k, fo in enumerate(alvo):
                msg(_t("--- Fonte %d/%d: %s") % (k + 1, len(alvo), fo.nome))
                ultimo = [0.0, 0.0]                      # (quando, quanto) do ultimo aviso

                def prog_fonte(f, k=k, fid=fo.id, ultimo=ultimo):
                    prog((k + f) / len(alvo))
                    agora = time.monotonic()
                    if agora - ultimo[0] > 0.25 or abs(f - ultimo[1]) >= 0.02 or f >= 1.0:
                        ultimo[0], ultimo[1] = agora, f
                        sinal.emit(fid, {"f": f})
                sinal.emit(fo.id, {"fase": "inicio", "texto": _t("Começando"), "f": 0.0})
                an = sinc.analisar(ferr, p, fo, msg, prog_fonte, cancelar,
                                   parcial=lambda d, fid=fo.id: sinal.emit(fid, d))
                q, erro_q = None, ""
                if comparar_q:
                    # 1.4: qual copia tem a melhor imagem (EternalQuality): decide o papel da fonte
                    sinal.emit(fo.id, {"fase": "texto", "texto": _t("Comparando a imagem (EternalQuality)")})
                    q, erro_q = self.medir_qualidade(fo, an, msg, cancelar, pasta_eq)
                res[fo.id] = {"analise": an, "qualidade": q, "erro_qualidade": erro_q}
            return res

        def acabou():
            for fo in alvo:
                self.linha.ao_vivo.pop(fo.id, None)
            self.linha.update()
            self.lista_fontes.viewport().update()

        def pronto(res):
            acabou()
            self.guardar_desfazer()                # o papel decidido pela qualidade (e as partes a mais) desfaz
            completar = []
            for fid, r in res.items():
                fo = p.fonte(fid)
                if fo is None:
                    continue
                an = r["analise"]
                fo.analise = an
                cenas = [c for c in an["cenas"] if c["tipo"] in ("extra", "diferente")]
                self.escrever(_t("%s: %d cena(s) encontrada(s).") % (fo.nome, len(cenas)))
                for c in an["cenas"]:
                    self.escrever("   " + sinc.descrever_cena(c))
                if r.get("qualidade"):
                    if self.aplicar_qualidade(fo, r["qualidade"]):
                        completar.append(fo)
                elif r.get("erro_qualidade"):
                    self.escrever(_t("   Qualidade da imagem: %s") % r["erro_qualidade"])
            self._fontes_por_qualidade()
            p.refazer_sobreposicoes()              # a analise nova muda onde as fontes "por cima" casam
            for fid in res:
                fo = p.fonte(fid)
                if fo is not None and fo.sobrepor:
                    self._contar_por_cima(fo)
            n_partes = sum(self.completar_com(fo) for fo in completar)
            p.alterado = True
            self._atualizar_tudo()
            if n_partes:
                self.linha.ver_tudo()              # o filme cresceu: mostra ate o fim, com as partes a mais
            self.abas_esq.setCurrentIndex(1)

        def falhou():
            acabou()
            # leitura cancelada no meio: fica so o desenho do som que foi lido inteiro (o do cache)
            if p.filme is not None:
                self.ondas.esquecer(p.filme.caminho)
                self.ondas.carregar_guardadas(p.filme)
        self.rodar(_t("Analisando %d fonte(s)") % len(alvo), trabalho, pronto, ao_falhar=falhou)

    # ---------- qualidade da imagem (EternalQuality, 1.4)
    def pasta_eternalquality(self):
        return qual.achar(self.cfg.value("eq_pasta", "") or None)

    def medir_qualidade(self, fo, an, msg, cancelar, pasta):
        """
        (qualidade, erro) de uma fonte recem-analisada. Primeiro um relatorio do EternalQuality que ja compare a
        base com ela (ao lado dos arquivos); senao o motor do EternalQuality instalado. Roda na linha de execucao da
        analise. Um erro aqui nao derruba a analise: a fonte so fica sem o papel decidido pela qualidade.
        """
        p = self.projeto
        try:
            q = qual.de_relatorio_perto(p, fo)
            if q is not None:
                msg(_t("Qualidade: usando o relatório %s") % os.path.basename(q.get("relatorio") or ""))
                return q, ""
            if not pasta:
                return None, (_t("o EternalQuality não foi encontrado na pasta EternalTools: a fonte fica por cima da "
                              "base, como antes. Escolha a pasta dele em Opções para o EternalFanEdit saber qual "
                              "cópia tem a melhor imagem."))
            return qual.comparar(self.ferr, p, fo, pasta, msg, cancelar, analise=an), ""
        except core.Cancelado:
            raise
        except core.ErroFanEdit as e:
            return None, str(e)
        except Exception as e:                      # o motor e de outro programa: nada dele derruba a analise
            return None, _t("o EternalQuality falhou (%s: %s)") % (type(e).__name__, e)

    def aplicar_qualidade(self, fo, q):
        """
        Guarda a qualidade medida e, na primeira vez, decide o papel da fonte: melhor que a base -> por cima;
        pior ou empatada -> so completa o que falta na base. Devolve True se a fonte deve completar a base agora
        (as partes a mais entram sozinhas). Uma escolha que a pessoa ja fez (aplicado) nao e mudada de novo.
        """
        antes = fo.qualidade or {}
        q = dict(q)
        q["aplicado"] = bool(antes.get("aplicado"))
        fo.qualidade = q
        v = qual.veredito(q)
        self.escrever("   " + qual.resumo(q, fo.nome))
        leg = qual.legenda(q)
        for t in (q.get("porque") or [])[:3]:
            self.escrever("      + %s %s" % (t, leg))
        for t in (q.get("contra") or [])[:2]:
            self.escrever("      − %s %s" % (t, leg))
        if v is None or q["aplicado"]:
            return False
        q["aplicado"] = True
        fo.sobrepor = v == "melhor"
        self.escrever(_t("   Papel: %s %s.") % (fo.nome, qual.papel(q)))
        return v != "melhor"

    def _fontes_por_qualidade(self):
        """Prioridade "por cima" pela qualidade: a fonte de imagem melhor vem primeiro."""
        if qual.prioridade(self.projeto):
            self.escrever(_t("Ordem das fontes pela qualidade da imagem (a primeira tem prioridade por cima): ") +
                          ", ".join(fo.nome for fo in self.projeto.fontes))

    def completar_com(self, fo, so_novas=True):
        """
        Poe no filme as partes a mais que so esta fonte tem (cenas "extra", inclusive antes do comeco e depois do
        fim da base). As versoes diferentes de uma cena ficam para a pessoa escolher (trocariam a base).
        """
        p = self.projeto
        cenas = [c for c in ((fo.analise or {}).get("cenas") or []) if c["tipo"] == "extra" and "base_quadro" in c]
        cenas = [c for c in cenas if not any(s.cena == c["id"] and s.fonte == fo.id for s in p.linha)]
        if not cenas:
            return 0
        n0 = len([x for x in p.segmentos_fonte() if not x.por_cima()])
        with self._sem_sobreposicao():
            # do fim para o comeco: inserir uma cena nao muda o quadro da base onde a proxima entra
            for k, c in enumerate(sorted(cenas, key=lambda c: c["base_quadro"], reverse=True)):
                nome = (_t("Parte a mais %d") if c.get("ponta") else _t("Cena extra %d")) % (n0 + len(cenas) - k)
                p.inserir_cena(c["base_quadro"], fo.id, c["fonte_ini"], c["fonte_fim"], nome=nome, cena=c["id"])
        total = sum(c["duracao"] for c in cenas)
        self.escrever(_t("%s completou a base com %d parte(s) que só ela tem (%s no total): %s") % (
            fo.nome, len(cenas), fmt_curto(total), "; ".join(sinc.descrever_cena(c) for c in cenas)))
        p.alterado = True
        return len(cenas)

    def acao_qualidade(self, fo=None, relatorio=False):
        """Compara de novo (ou le um relatorio do EternalQuality) para a fonte escolhida."""
        p = self.projeto
        if fo is None:
            i = self.lista_fontes.currentRow()
            fo = p.fontes[i] if 0 <= i < len(p.fontes) else None
        if fo is None or p.filme is None:
            return
        if fo.analise is None:
            QMessageBox.information(self, NOME_APP, _t("Analise a fonte primeiro (F5): a comparação da imagem usa um "
                                                    "trecho que ela tem em comum com a base."))
            return
        if relatorio:
            arq, _ = QFileDialog.getOpenFileName(self, _t("Relatório do EternalQuality que compara a base com %s") %
                                                 fo.nome, os.path.dirname(fo.caminho),
                                                 _t("Relatórios do EternalQuality (*.eternalquality.json *.json *.html)"
                                                 ";;Todos (*)"))
            if not arq:
                return
            try:
                q = qual.de_relatorio(qual.ler_relatorio(arq), p, fo, arq)
            except (core.ErroFanEdit, OSError) as e:
                QMessageBox.warning(self, NOME_APP, str(e))
                return
            self._qualidade_chegou(fo, q)
            return
        pasta = self.pasta_eternalquality()
        if not pasta:
            QMessageBox.information(self, NOME_APP, _t("Não achei o EternalQuality na pasta EternalTools. Escolha a "
                                                    "pasta dele em Opções (ou use um relatório que ele já fez)."))
            return

        def trabalho(msg, prog, cancelar):
            return qual.comparar(self.ferr, p, fo, pasta, msg, cancelar, prog)
        self.rodar(_t("Comparando a imagem de %s com a base (EternalQuality)") % fo.nome, trabalho,
                   lambda q: self._qualidade_chegou(fo, q))

    def _qualidade_chegou(self, fo, q):
        """Uma qualidade pedida a mao: a pessoa pediu, entao o papel da fonte segue o resultado."""
        p = self.projeto
        if fo not in p.fontes:
            return
        self.guardar_desfazer()
        if fo.qualidade:
            fo.qualidade["aplicado"] = False
        completar = self.aplicar_qualidade(fo, q)
        self._fontes_por_qualidade()
        p.refazer_sobreposicoes()
        if fo.sobrepor:
            self._contar_por_cima(fo)
        n_partes = self.completar_com(fo) if completar else 0
        p.alterado = True
        self._atualizar_tudo()
        if n_partes:
            self.linha.ver_tudo()

    def acao_inserir(self):
        if self.projeto.filme is None or not self.projeto.fontes:
            QMessageBox.information(self, NOME_APP, _t("Escolha a base e adicione uma fonte primeiro."))
            return
        d = DialogoInserir(self, self.linha.agulha)
        if d.exec() and d.resultado:
            ponto, fid, a, b, nome = d.resultado
            self.guardar_desfazer()
            with self._sem_sobreposicao():
                s = self.projeto.inserir_cena(ponto, fid, a, b, nome=nome or _t("Cena inserida"))
            self.linha.sel = s
            self._atualizar_tudo()

    def acao_ordem(self, seg=None):
        """1.9: reordenar e esticar as cenas de uma fonte "por cima" (DialogoOrdem + EternalFanEdit_ordem)."""
        p = self.projeto
        fontes = [fo for fo in p.fontes if ordem.lugares(p, fo)] if p.filme is not None else []
        if not fontes:
            QMessageBox.information(self, NOME_APP, _t("Nenhuma fonte \"por cima\" no filme ainda: analise uma fonte "
                                    "(F5) e deixe \"por cima\" ligado."))
            return
        s = seg if isinstance(seg, core.Segmento) else self.linha.sel        # (o QAction manda checked=False)
        fid = s.fonte if (s is not None and s.tipo == "fonte") else None
        if fid is None and 0 <= self.lista_fontes.currentRow() < len(p.fontes):
            fid = p.fontes[self.lista_fontes.currentRow()].id
        agulha = self.linha.agulha
        d = DialogoOrdem(self, fid, agulha)
        if not d.exec() or d.fo is None:
            return
        fo = d.fo
        if d.voltar_tudo:
            self.guardar_desfazer()
            ordem.voltar_ao_da_analise(p, fo)
            self.escrever(_t("%s: as cenas voltaram ao que a análise pôs.") % fo.nome)
        elif d.mudou():
            self.guardar_desfazer()
            try:
                n = ordem.aplicar(p, fo, d.lista)
            except core.ErroFanEdit as e:
                QMessageBox.warning(self, NOME_APP, str(e))
                return
            rep = ordem.repeticoes(p, ordem.lugares(p, fo))
            self.escrever(_t("%s: %d lugar(es) mudado(s) (cenas reordenadas/esticadas). O tempo do filme continua o "
                          "mesmo.%s") % (fo.nome, n, (_t(" Ainda há %d lugar(es) repetindo a imagem de um lugar logo antes.")
                                                     % len(rep)) if rep else ""))
        self.linha.sel = None
        self._atualizar_tudo()
        self.linha.definir_agulha(agulha)

    def acao_remover(self):
        s = self.linha.sel
        if s is None:
            return
        if s.sobreposicao:
            # um pedaco "por cima" e refeito sozinho a partir da analise: desliga a fonte de cima
            fo = self.projeto.fonte(s.sobreposicao)
            if fo is not None:
                self.alternar_sobreposicao(fo, False)
            return
        if s.editada:
            # 1.9: um pedaco mudado em "Reordenar cenas" volta a ser o que a analise pos ali
            self.guardar_desfazer()
            self.projeto.remover_segmento(s)
            self.projeto.refazer_sobreposicoes()
            self.escrever(_t("O pedaço voltou ao que a análise tinha posto ali."))
            self.linha.sel = None
            self._atualizar_tudo()
            return
        if s.tipo == "base" and len([x for x in self.projeto.linha if x.tipo == "base"]) <= 1:
            QMessageBox.information(self, NOME_APP, _t("Não dá para tirar a base inteira."))
            return
        self.guardar_desfazer()
        if s.tipo == "base":
            self.projeto.linha.remove(s)
            self.projeto.juntar_vizinhos()
            self.projeto.alterado = True
        else:
            self.projeto.remover_segmento(s)
        self.linha.sel = None
        self._atualizar_tudo()

    def marcar(self, qual):
        self.linha.marcas[qual] = self.linha.agulha
        self.linha.update()
        a, b = self.linha.marcas
        if a is not None and b is not None:
            self.status(_t("Trecho marcado: %d quadros (Ctrl+X corta do filme)") % abs(b - a))

    def acao_cortar(self):
        """1.4.2: corta o trecho marcado (I / O) do filme: base e tambem cenas inseridas da fonte."""
        a, b = self.linha.marcas
        if a is None or b is None or a == b:
            QMessageBox.information(self, NOME_APP, _t("Marque o começo (I) e o fim (O) do trecho na linha do tempo."))
            return
        a, b = sorted((a, b))
        p = self.projeto
        foto = p.foto()
        tirados = p.cortar_saida(a, b)
        if not tirados:
            return
        self.desfazer_pilha.append(foto)
        self.refazer_pilha.clear()
        self.linha.marcas = [None, None]
        self.linha.sel = None
        self.escrever(_t("Cortado do filme: %s (%d quadros).") % (fmt(tirados / float(p.fps())), tirados))
        self._atualizar_tudo()

    @contextlib.contextmanager
    def _sem_sobreposicao(self):
        """Tira as fontes "por cima" durante uma edicao da base (corte, cena inserida) e as poe de volta depois."""
        p = self.projeto
        tinha = any(s.sobreposicao for s in p.linha)
        if tinha:
            for fo in p.fontes:
                p.tirar_sobreposicao(fo.id)
        try:
            yield
        finally:
            if tinha:
                p.refazer_sobreposicoes()

    def acao_gerar(self):
        p = self.projeto
        if p.filme is None:
            QMessageBox.information(self, NOME_APP, _t("Escolha a base primeiro."))
            return
        if self.ocupado():
            QMessageBox.information(self, NOME_APP, _t("Espere a tarefa atual terminar."))
            return
        self.player.parar(silencioso=True)
        self.imagem_tocando.parar()
        DialogoGerar(self).exec()
        self._titulo()

    def acao_opcoes(self):
        Opcoes(self).exec()

    def acao_sobre(self):
        QMessageBox.about(self, _t("Sobre o %s") % NOME_APP, (
            _t("<h3>%s %s</h3><p>A versão definitiva de um filme: um BDRemux recebe as cenas que só existem em outras "
            "versões, com a imagem da base intacta (sem recodificar) e cada cena no enquadramento certo.</p>"
            "<p>Da família EternalDub, EternalCut e EternalRemux. Só usa o FFmpeg.</p>"
            "<p>Licença %s · <a href='%s'>%s</a></p>")) % (NOME_APP, VERSAO, LICENCA, URL_PROJETO, URL_PROJETO))

    # ---------- agulha e navegacao
    def mover_agulha(self, d):
        if self.projeto.filme is None:
            return
        self.linha.definir_agulha(self.linha.agulha + d)
        self.linha.mostrar(self.linha.agulha)

    def ir_emenda(self, d):
        emendas = [q for q, a, b in self.projeto.emendas()]
        if not emendas:
            return
        q = self.linha.agulha
        alvo = [e for e in emendas if (e > q if d > 0 else e < q)]
        if not alvo:
            return
        self.linha.definir_agulha(alvo[0] if d > 0 else alvo[-1])
        self.linha.mostrar(self.linha.agulha)

    def _agulha_mudou(self, q):
        self._atualizar_tempo()
        self._atualizar_previa()

    def _atualizar_tempo(self):
        p = self.projeto
        if p.filme is None:
            self.lb_tempo.setText("")
            return
        q = self.linha.agulha
        fps = p.fps()
        idx, s, q0 = p.segmento_em(q)
        onde = ""
        if s is not None:
            if s.tipo == "base":
                onde = "base %s" % fmt(p.tempo_base(int(s.ini) + q - q0))
            else:
                r = core.velocidade_segmento(p, s)
                d = float(Fraction(q - q0) / fps)
                onde = "%s %s" % ((p.fonte(s.fonte).nome if p.fonte(s.fonte) else _t("fonte"))[:18],
                                  fmt(core.pedaco_da_fonte(s, d, d, r)[0]))
        self.lb_tempo.setText(_t("%s · q%d · %s") % (fmt(float(Fraction(q) / fps)), q, onde))

    def _segmento_escolhido(self, s):
        self.inspetor.mostrar(s)
        self._atualizar_previa()

    def _cena_clicada_linha(self, fo, c):
        t = core.mapear_tempo_base(self.projeto, c["base_t"])
        if t is not None:
            self.linha.definir_agulha(int(round(float(t) * float(self.projeto.fps()))))
            self.linha.mostrar(self.linha.agulha)
        self.status(sinc.descrever_cena(c))

    def _inspetor_mudou(self, o_que):
        self.projeto.alterado = True
        self.linha.update()
        self._titulo()
        self._atualizar_resumo()
        if o_que in ("borda", "ponto", "imagem"):
            self._atualizar_previa()

    # ---------- previa
    def _atualizar_previa(self):
        p = self.projeto
        if p.filme is None:
            self.previa.modo_emendas(False)
            self.previa.grande.limpar(_t("Abra a base"))
            return
        s = self.linha.sel
        if s is not None and s.tipo == "fonte" and self.ck_emendas.isChecked() and s in p.linha \
                and not self.player.tocando():
            self.previa.modo_emendas(True)
            self._geracao_quatro += 1
            q0 = next(q for x, q, n in p.posicoes() if x is s)
            n = p.quadros_segmento(s)
            alvos = [q0 - 1, q0, q0 + n - 1, q0 + n]
            for i, q in enumerate(alvos):
                img = self.previa.quatro[i]
                if q < 0 or q >= p.total_quadros():
                    img.limpar("—")
                    continue
                self._pedir_quadro(q, ("quatro", i), 480)
            return
        self.previa.modo_emendas(False)
        if not self.player.tocando():
            self._pedir_quadro(self.linha.agulha, ("grande", 0), 960)

    def _pedir_quadro(self, q, alvo, largura):
        p, ferr = self.projeto, self.ferr
        if alvo[0] == "quatro":
            # as quatro imagens das emendas: uma linha de execucao para cada; so vale a leva mais recente
            geracao = self._geracao_quatro

            def fazer():
                try:
                    img = ler_quadro(ferr, p, q, largura, None)
                except Exception:
                    img = None
                if geracao == self._geracao_quatro:
                    self.imagem_chegou.emit(alvo, img)
            threading.Thread(target=fazer, daemon=True).start()
            return
        n = self.previa_quadro.pedir(lambda cancelar: ler_quadro(ferr, p, q, largura, cancelar))
        self._pedidos[n] = alvo

    def _quadro_pronto(self, n, img):
        alvo = self._pedidos.pop(n, None)
        if alvo is not None:
            self._mostrar_img(alvo, img)

    def _mostrar_img(self, alvo, img):
        if img is None:
            return
        if alvo[0] == "grande":
            self.previa.grande.definir(img, "")
        else:
            self.previa.quatro[alvo[1]].definir(img)

    def acao_previa(self):
        if self.player.tocando():
            self.player.parar()
            self.imagem_tocando.parar()
            return
        p = self.projeto
        if p.filme is None:
            return
        fps = float(p.fps())
        s = self.linha.sel
        if s is not None and s.tipo == "fonte" and s in p.linha:
            q0 = next(q for x, q, n in p.posicoes() if x is s)
            n = p.quadros_segmento(s)
            if n / fps > 12:
                t0, t1 = q0 / fps - 3.0, q0 / fps + 5.0          # cena longa: a entrada (o fim pelo botao ⏭)
                if self.linha.agulha > q0 + n / 2:
                    t0, t1 = (q0 + n) / fps - 5.0, (q0 + n) / fps + 3.0
            else:
                t0, t1 = q0 / fps - 3.0, (q0 + n) / fps + 3.0
        else:
            t0 = self.linha.agulha / fps
            t1 = t0 + 10.0
        t0 = max(0.0, t0)
        t1 = min(p.duracao(), t1)
        ferr = self.ferr
        arq = arquivo_previa()

        def trabalho(msg, prog, cancelar):
            msg(_t("Prévia de %s a %s (imagem pequena, o mesmo enquadramento e o mesmo som do arquivo final)...") % (
                fmt(t0), fmt(t1)))
            return render.gerar_previa(ferr, p, t0, t1, arq, cancelar=cancelar, msg=msg)

        def pronto(caminho):
            self._tocar_arquivo(caminho, t0)
        self.rodar(_t("Preparando a prévia"), trabalho, pronto)

    def _tocar_arquivo(self, caminho, t0):
        f = core.sondar(caminho, self.ferr, cache=False)
        if f.video is None:
            return
        w = 960
        h = max(2, int(round(w * f.video.altura / float(f.video.largura) / 2)) * 2)
        self._previa_t0 = t0
        self.previa.modo_emendas(False)
        self.imagem_tocando.iniciar(self.ferr, caminho, w, h, 24)
        cmd = [self.ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", caminho, "-map", "0:a:0?",
               "-ac", "2", "-ar", "48000", "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"]
        if not f.audios:
            # sem som: um silencio do tamanho do video, so para o relogio andar
            cmd = [self.ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-t",
                   core.dec(f.duracao), "-i", "anullsrc=r=48000:cl=stereo", "-f", "s16le", "pipe:1"]
        self.player.tocar(cmd, 0.0)

    def _tocando(self, t):
        img = self.imagem_tocando.quadro_para(t)
        if img is not None:
            self.previa.grande.definir(img, _t("Prévia"))
        q = int(round((getattr(self, "_previa_t0", 0.0) + t) * float(self.projeto.fps())))
        self.linha.definir_agulha(q, emitir=False)
        self._atualizar_tempo()

    def _estado_player(self, tocando):
        self.b_tocar.setText(_t("■ Parar") if tocando else _t("▶ Prévia"))
        if not tocando:
            self.imagem_tocando.parar()
            QTimer.singleShot(100, self._atualizar_previa)

    # ---------- listas
    def _atualizar_tudo(self):
        p = self.projeto
        self.linha.projeto = p
        self.linha.updateGeometry()
        self.linha.atualizar()
        self._atualizar_base()
        self._atualizar_fontes()
        self._atualizar_cenas()
        self._atualizar_faixas()
        if self.linha.sel is not None and self.linha.sel not in p.linha:
            self.linha.sel = None
        self.inspetor.mostrar(self.linha.sel)
        self._atualizar_tempo()
        self._atualizar_previa()
        self._atualizar_resumo()
        self._titulo()
        tem = p.filme is not None
        for a in (self.a_fonte, self.a_salvar, self.a_salvar_como, self.a_gerar, self.a_previa, self.a_inserir):
            a.setEnabled(tem)
        self.a_analisar.setEnabled(tem and bool(p.fontes))

    def _titulo(self):
        p = self.projeto
        nome = os.path.basename(p.caminho) if p.caminho else (_t("sem nome") if p.filme else "")
        self.setWindowTitle("%s %s%s%s" % (NOME_APP, VERSAO, (" — " + nome) if nome else
                                           "", " *" if p.alterado else ""))

    def _atualizar_resumo(self):
        p = self.projeto
        if p.filme is None:
            self.statusBar().clearMessage()
            self.lb_duracao.setText("")
            return
        ui_curto(self.lb_duracao, fmt(p.duracao()), _t("Duração do filme"))
        cenas = [s for s in p.segmentos_fonte() if not s.por_cima()]
        por_cima = [s for s in p.segmentos_fonte() if s.por_cima()]
        extra = sum(p.quadros_segmento(s) for s in cenas)
        fps = float(p.fps())
        texto = _t("%s · %d q · base %s · cenas %d (+%s)") % (
            fmt(p.duracao()), p.total_quadros(), fmt(float(core.quadros_totais(p.filme)) / fps), len(cenas),
            core.fmt_duracao(extra / fps))
        if por_cima:
            texto += _t(" · por cima %s") % core.fmt_duracao(sum(p.quadros_segmento(s) for s in por_cima) / fps)
        self.statusBar().showMessage(texto + _t(" · emendas %d") % len(p.emendas()))

    def _atualizar_base(self):
        p = self.projeto
        if p.filme is None:
            self.cartao_base.limpar(_t("Sem base"))
            return
        f = p.filme
        n_q = core.quadros_totais(f)
        nome = f.nome()
        curto = nome if len(nome) <= 30 else nome[:18] + "…" + nome[-10:]
        self.cartao_base.definir_texto(
            "<b>%s</b><br><span style='color:#9aa0b4'>%s<br>%s · %s<br>♪ %d · 💬 %d%s</span>" % (
                html.escape(nome), lt.resumo_video(f.video), fmt_curto(n_q / float(f.video.fps)),
                _tamanho(f.tamanho), len(f.audios), len(f.legendas),
                (_t(" · cap. %d") % len(f.capitulos)) if f.capitulos else ""),
            "<b>%s</b><br><span style='color:#9aa0b4'>%s · %s</span>" % (
                html.escape(curto), lt.resumo_video(f.video), fmt_curto(n_q / float(f.video.fps))))
        linhas = ["<b>%s</b>" % html.escape(f.caminho), html.escape(f.video.rotulo()),
                  _t("%s · %d quadros · %s") % (fmt(n_q / float(f.video.fps)), n_q, _tamanho(f.tamanho))]
        for a in f.audios:
            linhas.append("♪ " + html.escape(a.rotulo()))
        for s in f.legendas:
            linhas.append("💬 " + html.escape(s.rotulo()))
        self.cartao_base.setToolTip("<br>".join(linhas))
        self._imagem_base()

    def _atualizar_fontes(self):
        p = self.projeto
        atual = self.lista_fontes.currentRow()
        self.lista_fontes.blockSignals(True)
        self.lista_fontes.clear()
        for fo in p.fontes:
            # o cartao e desenhado pelo DelegadoCartao (miniatura, nome do arquivo, formato, estado)
            it = QListWidgetItem(os.path.basename(fo.caminho))
            it.setData(Qt.ItemDataRole.UserRole, fo.id)
            it.setToolTip("\n".join([fo.caminho] + self._info_fonte(fo)))
            self.lista_fontes.addItem(it)
        self.lista_fontes.blockSignals(False)
        if p.fontes:
            self.lista_fontes.setCurrentRow(min(max(0, atual), len(p.fontes) - 1))
        self._altura_lista_fontes()
        self._fonte_escolhida(self.lista_fontes.currentRow())

    def _info_fonte(self, fo):
        """Linhas de texto sobre uma fonte (formato e o que a analise achou)."""
        try:
            f = core.sondar(fo.caminho, self.ferr)
        except core.ErroFanEdit:
            return [_t("arquivo não encontrado")]
        txt = [f.video.rotulo()] + ["♪ " + a.rotulo() for a in f.audios]
        an = fo.analise
        if an and self.projeto.filme is not None:
            txt.append(_t("Analisada em %s · velocidade ×%s · enquadramento: %s") % (
                an.get("quando", "?"), ("%.5f" % an.get("velocidade", 1.0)).replace(".", VIRGULA),
                imagem.descrever(render.enquadramento_automatico_da_fonte(fo) or an["enquadramento"], f.video,
                                 self.projeto.filme.video)))
            txt.append(_t("Imagem: ") + texto_origem_imagem(fo))
            if an.get("sinc") == "imagem":
                trs = an.get("trechos") or []
                extra = []
                n_contra = sum(1 for t in trs if float(t.get("r", 1.0)) < 0)
                n_reenq = sum(1 for t in trs if t.get("variante"))
                if n_contra:
                    extra.append(_t("%d de trás para frente") % n_contra)
                if n_reenq:
                    extra.append(_t("%d com a cena reenquadrada pela edição") % n_reenq)
                txt.append(_t("Sincronizada pela IMAGEM%s: %d trecho(s)%s, %d%% da base. Nos pedaços \"por cima\" só a "
                           "imagem dela entra; o som é sempre o da base.") % (
                               _t(" (o som era outro)") if an.get("sinc_auto") else "", len(trs),
                               (" (" + ", ".join(extra) + ")") if extra else "",
                               round(100 * float(an.get("cobertura_base") or 0))))
            if an.get("av_desloc"):
                txt.append(_t("Som da fonte corrigido em %+d ms.") % round(an["av_desloc"] * 1000))
            asp = aspecto.Aspecto.de_json(an.get("aspecto"))
            if asp is not None:
                txt.append(_t("Proporção: ") + asp.descrever())
        return txt

    def _mostrar_qualidade(self, fo):
        q = fo.qualidade
        v = qual.veredito(q)
        if v is None:
            ui_curto(self.lb_qual_fonte, _t("Imagem: —"), _t("Qualidade da imagem: ainda não comparada com a base.") +
                  ("" if self.pasta_eternalquality() else _t(" (EternalQuality não encontrado: veja Opções.)")))
            self.lb_qual_fonte.setStyleSheet("color:#aaa;")
        else:
            txt = qual.resumo(q, _t("A fonte")) + ".\nPapel: " + qual.papel(q) + "."
            if v == "melhor" and not fo.sobrepor:
                txt += _t(" (Você desligou \"por cima\": vale a sua escolha.)")
            elif v != "melhor" and fo.sobrepor:
                txt += _t(" (Você ligou \"por cima\": vale a sua escolha.)")
            ui_curto(self.lb_qual_fonte, {"melhor": _t("★ Melhor"), "pior": _t("Pior"), "empate": _t("Igual")}[v] + (
                _t(" · por cima") if fo.sobrepor else _t(" · completa")), txt)
            self.lb_qual_fonte.setStyleSheet("color:%s;" % ("#7fd39a" if v == "melhor" else "#e0b050"))
            dicas = list(q.get("porque") or []) + [_t("Contra: ") + x for x in (q.get("contra") or [])]
            self.lb_qual_fonte.setToolTip(ui_dica("\n".join([txt] + dicas + ([qual.legenda(q)] if dicas else []))))
        self.b_qual_comparar.setEnabled(fo.analise is not None)
        self.b_qual_rel.setEnabled(fo.analise is not None)

    def _altura_lista_fontes(self):
        """Com os ajustes abertos: a lista de fontes com cartoes baixos, ate 2 a vista (as outras rolam)."""
        if self.b_ajustes.isChecked():
            n = max(1, min(2, self.lista_fontes.count()))
            h = n * (DelegadoCartao.ALTURA_COMPACTO + 4) + 8
            self.lista_fontes.setMinimumHeight(h)
            self.lista_fontes.setMaximumHeight(h)
        else:
            self.lista_fontes.setMinimumHeight(DelegadoCartao.ALTURA + 12)
            self.lista_fontes.setMaximumHeight(16777215)

    def _mostrar_ajustes(self, sim):
        self.b_ajustes.setArrowType(Qt.ArrowType.DownArrow if sim else Qt.ArrowType.RightArrow)
        # 1.8.2: com os ajustes abertos, a base e as fontes encolhem (cartao da base baixo, lista de fontes com uma
        # fileira de cartoes) e o espaco que sobra vai todo para os ajustes
        self.cartao_base.compacto(sim)
        self.lista_fontes.itemDelegate().compacto = bool(sim)
        self._altura_lista_fontes()
        self.lay_arquivos.setStretchFactor(self.lista_fontes, 0 if sim else 1)
        self.lista_fontes.doItemsLayout()
        self._fonte_escolhida(self.lista_fontes.currentRow())

    def _fonte_escolhida(self, i):
        p = self.projeto
        ok = 0 <= i < len(p.fontes)
        self.b_ajustes.setVisible(ok)
        self.rolar_fonte.setVisible(ok and self.b_ajustes.isChecked())
        self.linha.fonte_escolhida = p.fontes[i].id if ok else None
        self.linha.update()
        if not ok:
            return
        fo = p.fontes[i]
        self.cb_faixa_fonte.blockSignals(True)
        self.cb_faixa_base.blockSignals(True)
        self.cb_faixa_fonte.clear()
        self.cb_faixa_base.clear()
        try:
            f = core.sondar(fo.caminho, self.ferr)
            for a in f.audios:
                self.cb_faixa_fonte.addItem(a.rotulo(), a.pos)
            self.cb_faixa_fonte.setCurrentIndex(max(0, self.cb_faixa_fonte.findData(fo.faixa_sinc or 0)))
            ui_opcao(self.cb_faixa_base, _t("Automático"), None, _t("Automático (o mesmo idioma)"))
            for a in p.filme.audios:
                self.cb_faixa_base.addItem(a.rotulo(), a.pos)
            self.cb_faixa_base.setCurrentIndex(max(0, self.cb_faixa_base.findData(fo.faixa_sinc_base)))
            self.ck_igualar_fonte.blockSignals(True)
            self.ck_igualar_fonte.setChecked(bool(fo.igualar))
            self.ck_igualar_fonte.blockSignals(False)
            self.cb_modo_sinc.blockSignals(True)
            self.cb_modo_sinc.setCurrentIndex(max(0, self.cb_modo_sinc.findData(fo.sinc or "som")))
            self.cb_modo_sinc.blockSignals(False)
            self.cb_transicao.blockSignals(True)
            k = self.cb_transicao.findData(float(getattr(fo, "transicao", core.TRANSICAO_PADRAO)))
            self.cb_transicao.setCurrentIndex(max(0, k))
            self.cb_transicao.blockSignals(False)
            self.cb_igualar_base.blockSignals(True)
            k = self.cb_igualar_base.findData(getattr(fo, "igualar_base", core.IGUALAR_BASE_PADRAO))
            self.cb_igualar_base.setCurrentIndex(max(0, k))
            self.cb_igualar_base.blockSignals(False)
            self.cb_faixa_fonte.setEnabled(fo.sinc != "imagem")
            self.cb_faixa_base.setEnabled(fo.sinc != "imagem")
            linhas = self._info_fonte(fo)
            ui_curto(self.lb_fonte, linhas[0], "\n".join(linhas))
        except Exception as e:
            self.lb_fonte.setText(str(e))
        self._mostrar_qualidade(fo)
        self.cb_faixa_fonte.blockSignals(False)
        self.cb_faixa_base.blockSignals(False)

    def _igualar_base(self):
        """1.8: no formato desta fonte, a base fica parecida com ela (cores e nitidez) ou como esta."""
        i = self.lista_fontes.currentRow()
        if not (0 <= i < len(self.projeto.fontes)):
            return
        fo = self.projeto.fontes[i]
        novo = self.cb_igualar_base.currentData() or core.IGUALAR_BASE_PADRAO
        if novo == getattr(fo, "igualar_base", core.IGUALAR_BASE_PADRAO):
            return
        fo.igualar_base = novo
        self.projeto.alterado = True
        self.escrever(_t("Base parecida com %s: %s (vale para o vídeo final no formato dela; medido ao gerar).")
                      % (fo.nome, self.cb_igualar_base.currentText()))

    def _transicao(self):
        """1.8: duracao da troca suave fonte <-> base dentro da mesma cena (refaz os pedacos "por cima")."""
        i = self.lista_fontes.currentRow()
        if not (0 <= i < len(self.projeto.fontes)):
            return
        fo = self.projeto.fontes[i]
        novo = float(self.cb_transicao.currentData() or 0.0)
        if abs(novo - float(getattr(fo, "transicao", core.TRANSICAO_PADRAO))) < 1e-9:
            return
        fo.transicao = novo
        n = self.projeto.marcar_transicoes()
        an = fo.analise or {}
        if fo.pela_imagem() and "cortes_base" not in an and novo > 0:
            self.escrever(_t("A troca suave precisa da análise da 1.8: analise %s de novo (F5).") % fo.nome)
        else:
            self.escrever(_t("Troca na mesma cena: %s (%d troca(s) de qualidade no meio de uma cena).") % (
                self.cb_transicao.currentText(), n))
        self.projeto.alterado = True
        self._atualizar_tudo()

    def _modo_sinc(self):
        """1.6: pelo som ou pela imagem (pede uma analise nova)."""
        i = self.lista_fontes.currentRow()
        if not (0 <= i < len(self.projeto.fontes)):
            return
        fo = self.projeto.fontes[i]
        novo = self.cb_modo_sinc.currentData() or "som"
        if novo == (fo.sinc or "som"):
            return
        fo.sinc = novo
        self.cb_faixa_fonte.setEnabled(novo != "imagem")
        self.cb_faixa_base.setEnabled(novo != "imagem")
        if fo.analise is not None and (fo.analise.get("sinc") or "som") != novo:
            self.escrever(_t("%s vai ser sincronizada pela %s: analise de novo (F5).") % (
                fo.nome, _t("imagem") if novo == "imagem" else _t("som")))
            fo.analise = None
        self.projeto.alterado = True
        self._atualizar_fontes()

    def _faixa_sinc(self):
        i = self.lista_fontes.currentRow()
        if not (0 <= i < len(self.projeto.fontes)):
            return
        fo = self.projeto.fontes[i]
        nova_f = self.cb_faixa_fonte.currentData() or 0
        nova_b = self.cb_faixa_base.currentData()
        if nova_f != (fo.faixa_sinc or 0) or nova_b != fo.faixa_sinc_base:
            fo.faixa_sinc, fo.faixa_sinc_base = nova_f, nova_b
            if fo.analise is not None:
                self.escrever(_t("A faixa de sincronia de %s mudou: analise de novo (F5).") % fo.nome)
                fo.analise = None
            self.projeto.alterado = True
            self._atualizar_fontes()

    def _atualizar_cenas(self):
        p = self.projeto
        self.arvore.blockSignals(True)
        self.arvore.clear()
        for fo in p.fontes:
            v = qual.veredito(fo.qualidade)
            pai = QTreeWidgetItem([fo.nome + {"melhor": "  ★", "pior": "  ↓", "empate": "  ="}.get(v, "")])
            pai.setToolTip(0, {"melhor": _t("Imagem melhor que a base (por cima)"),
                               "pior": _t("Imagem pior: só completa a base"),
                               "empate": _t("Imagem igual: só completa a base")}.get(v, _t("Imagem ainda não comparada")))
            pai.setForeground(0, QColor(fo.cor or "#c9772e"))
            self.arvore.addTopLevelItem(pai)
            an = fo.analise
            if an is None:
                filho = QTreeWidgetItem([_t("não analisada (F5)")])
                pai.addChild(filho)
                continue
            if not an.get("cenas"):
                pai.addChild(QTreeWidgetItem([_t("nenhuma diferença")]))
            for c in an["cenas"]:
                it = QTreeWidgetItem([cena_curta(c)])
                it.setData(0, Qt.ItemDataRole.UserRole, (fo.id, c["id"]))
                it.setData(0, Qt.ItemDataRole.AccessibleTextRole, sinc.descrever_cena(c))
                it.setIcon(0, self._icone_cena(fo, c))
                if c["tipo"] in ("extra", "diferente"):
                    usada = any(s.cena == c["id"] and s.fonte == fo.id for s in p.linha)
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.CheckState.Checked if usada else Qt.CheckState.Unchecked)
                    conf = c.get("confianca", 0)
                    if c.get("ponta") and c["tipo"] == "extra":
                        it.setToolTip(0, sinc.descrever_cena(c) + _t("\nEntra %s da base, emendada pelo atraso medido no som (no quadro exato).") %
                                      (_t("antes do primeiro quadro") if c["ponta"] == "inicio" else
                                       _t("depois do último quadro")))
                    else:
                        it.setToolTip(0, sinc.descrever_cena(c) + _t("\nBordas %s") % (_t("conferidas na imagem (quadro exato)") if conf >= 0.4 else
                                                       _t("medidas pelo som (confira as emendas)")))
                else:
                    it.setToolTip(0, sinc.descrever_cena(c))
                    it.setForeground(0, QColor(140, 140, 140))
                pai.addChild(it)
            pai.setExpanded(True)
        self.arvore.blockSignals(False)

    def _icone_cena(self, fo, c):
        """Miniatura do meio da cena: da fonte, ou da base quando e a fonte que nao tem o trecho."""
        da_fonte = c["tipo"] in ("extra", "diferente")
        arq = fo.caminho if da_fonte else self.projeto.filme.caminho
        a, b = (c["fonte_ini"], c["fonte_fim"]) if da_fonte else (c["base_t"], c["base_t_fim"])
        img = self.miniaturas.obter(arq, round((float(a) + float(b)) / 2, 1), 36, passo=0.5) \
            if os.path.isfile(arq) else None
        pix = QPixmap(64, 36)
        pix.fill(QColor(8, 8, 10))
        if img is not None:
            tam = QSizeF(img.width(), img.height()).scaled(QSizeF(64, 36), Qt.AspectRatioMode.KeepAspectRatio)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(32 - tam.width() / 2, 18 - tam.height() / 2, tam.width(), tam.height()), img)
            p.end()
        return QIcon(pix)

    def _icones_das_cenas(self):
        """As miniaturas que chegaram depois da lista pronta."""
        self.arvore.blockSignals(True)
        for i in range(self.arvore.topLevelItemCount()):
            pai = self.arvore.topLevelItem(i)
            for k in range(pai.childCount()):
                it = pai.child(k)
                par = it.data(0, Qt.ItemDataRole.UserRole)
                fo = self.projeto.fonte(par[0]) if par else None
                c = next((x for x in ((fo.analise or {}).get("cenas") or []) if x["id"] == par[1]), None) if fo else None
                if c is not None:
                    it.setIcon(0, self._icone_cena(fo, c))
        self.arvore.blockSignals(False)

    def _cena_de(self, item):
        d = item.data(0, Qt.ItemDataRole.UserRole)
        if not d:
            return None, None
        fo = self.projeto.fonte(d[0])
        c = next((x for x in ((fo.analise or {}).get("cenas") or []) if x["id"] == d[1]), None) if fo else None
        return fo, c

    def _botao_comparar(self, item):
        fo, c = self._cena_de(item) if item is not None else (None, None)
        self.b_comparar.setEnabled(c is not None and c.get("tipo") == "diferente")

    def acao_comparar(self, item):
        """Abre a comparacao das duas versoes de uma cena 'diferente'."""
        fo, c = self._cena_de(item) if item is not None else (None, None)
        if c is None or c.get("tipo") != "diferente":
            return
        if self.linha.ao_vivo.get(fo.id) is not None or "base_quadro" not in c:
            QMessageBox.information(self, NOME_APP, _t("Espere a análise desta fonte terminar."))
            return
        if self.player.tocando():
            self.player.parar()
        DialogoComparar(self, fo, c).exec()

    def _cena_marcada(self, item, col):
        fo, c = self._cena_de(item)
        if c is None:
            return
        self.alternar_cena(fo, c, item.checkState(0) == Qt.CheckState.Checked)

    def alternar_cena(self, fo, c, marcada=None):
        """Poe (ou tira) uma cena encontrada no filme. marcada=None: o contrario do que esta agora."""
        p = self.projeto
        if fo is None or c is None or c.get("tipo") not in ("extra", "diferente"):
            return
        if self.linha.ao_vivo.get(fo.id) is not None or "base_quadro" not in c:
            QMessageBox.information(self, NOME_APP, _t("Espere a análise desta fonte terminar: o começo e o fim da "
                                                    "cena ainda estão sendo conferidos na imagem."))
            QTimer.singleShot(0, self._atualizar_cenas)
            return
        existente = next((s for s in p.linha if s.cena == c["id"] and s.fonte == fo.id), None)
        if marcada is None:
            marcada = existente is None
        if marcada == (existente is not None):
            return
        self.guardar_desfazer()
        antes = p.total_quadros()
        if marcada and existente is None:
            n = len([x for x in p.segmentos_fonte() if not x.por_cima()]) + 1
            nome = (_t("Cena extra %d") if c["tipo"] == "extra" else _t("Versão alternativa %d")) % n
            s = p.aplicar_cena(fo.id, c, True, nome=nome)
            self.linha.sel = s
            self.escrever(_t("Cena inserida: %s") % sinc.descrever_cena(c))
        elif not marcada and existente is not None:
            p.aplicar_cena(fo.id, c, False)
            if self.linha.sel is existente:
                self.linha.sel = None
        fps = float(p.fps())
        dif = (p.total_quadros() - antes) / fps
        if abs(dif) >= 0.5 / fps:
            self.escrever(_t("   Duração do filme: %s%s") % ("+" if dif > 0 else "−", fmt(abs(dif))))
        QTimer.singleShot(0, self._atualizar_tudo)

    def _cena_clicada_lista(self, item, col):
        fo, c = self._cena_de(item)
        if c is None:
            return
        p = self.projeto
        s = next((x for x in p.linha if x.cena == c["id"] and x.fonte == fo.id), None)
        if s is not None:
            self.linha.sel = s
            q0 = next(q for x, q, n in p.posicoes() if x is s)
            self.linha.definir_agulha(q0)
            self.linha.mostrar(q0)
            self.inspetor.mostrar(s)
            self._atualizar_previa()
        else:
            self._cena_clicada_linha(fo, c)

    def _atualizar_faixas(self):
        p = self.projeto
        self.lista_faixas.blockSignals(True)
        self.lista_faixas.clear()
        for x in p.faixas:
            nome = ("♪ " if x.tipo == "audio" else "💬 ") + (x.titulo or x.idioma or x.id)
            if x.idioma and x.titulo:
                nome += " (%s)" % x.idioma
            if x.padrao:
                nome += _t(" · padrão")
            if x.forcada:
                nome += _t(" · forçada")
            it = QListWidgetItem(nome)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if x.manter else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, x.id)
            self.lista_faixas.addItem(it)
        self.lista_faixas.blockSignals(False)

    def _faixa_marcada(self, item):
        fid = item.data(Qt.ItemDataRole.UserRole)
        x = next((f for f in self.projeto.faixas if f.id == fid), None)
        if x is None:
            return
        x.manter = item.checkState() == Qt.CheckState.Checked
        if x.tipo == "audio" and not any(f.manter for f in self.projeto.faixas if f.tipo == "audio"):
            x.manter = True
            QTimer.singleShot(0, self._atualizar_faixas)
            QMessageBox.information(self, NOME_APP, _t("O arquivo final precisa de pelo menos uma faixa de áudio."))
        self.projeto.alterado = True
        self.linha.updateGeometry()
        self.linha.update()
        self.inspetor.mostrar(self.linha.sel)

    # ---------- arrastar arquivos
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        arqs = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        for a in arqs:
            if a.lower().endswith(core.EXT_PROJETO):
                self.acao_abrir_projeto(a)
                return
        if not arqs:
            return
        if self.projeto.filme is None:
            # o primeiro arquivo vira a base; os outros, fontes (depois que a base abrir)
            resto = arqs[1:]
            self.acao_base(arqs[0], depois=(lambda: self.adicionar_fontes(resto)) if resto else None)
            return
        self.adicionar_fontes(arqs)

    def closeEvent(self, ev):
        if self.ocupado():
            r = QMessageBox.question(self, NOME_APP, _t("Há uma tarefa rodando. Cancelar e sair?"))
            if r != QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
            self.tarefa.cancelar.set()
            self.tarefa.wait(5000)
        if not self._pode_descartar():
            ev.ignore()
            return
        self.player.parar(silencioso=True)
        self.imagem_tocando.parar()
        self.previa_quadro.encerrar()
        self.miniaturas.encerrar()
        limpar_previas(todas_desta_sessao=True)
        self.cfg.setValue("geometria", self.saveGeometry())
        ev.accept()


# ============================================================ arquivos da previa
PASTA_PREVIA = os.path.join(tempfile.gettempdir(), "eternalfanedit_previa")


def arquivo_previa():
    """O arquivo da previa desta sessao (um por programa aberto). Apaga sobras antigas de sessoes que fecharam mal."""
    os.makedirs(PASTA_PREVIA, exist_ok=True)
    limpar_previas()
    return os.path.join(PASTA_PREVIA, "previa_%d.mkv" % os.getpid())


def limpar_previas(todas_desta_sessao=False):
    """Apaga as previas desta sessao (ao fechar) e as de outras sessoes com mais de um dia (programa que travou)."""
    try:
        nomes = os.listdir(PASTA_PREVIA)
    except OSError:
        return
    minha = "previa_%d." % os.getpid()
    agora = time.time()
    for nome in nomes:
        if not nome.startswith("previa_"):
            continue
        cam = os.path.join(PASTA_PREVIA, nome)
        try:
            if (todas_desta_sessao and nome.startswith(minha)) or agora - os.path.getmtime(cam) > 86400:
                os.remove(cam)
        except OSError:
            pass


# ============================================================ inicio
def tema_escuro(app):
    app.setStyle("Fusion")
    p = QPalette()
    R = QPalette.ColorRole
    p.setColor(R.Window, QColor(37, 37, 38))
    p.setColor(R.WindowText, QColor(225, 225, 225))
    p.setColor(R.Base, QColor(28, 28, 28))
    p.setColor(R.AlternateBase, QColor(36, 36, 38))
    p.setColor(R.ToolTipBase, QColor(50, 50, 50))
    p.setColor(R.ToolTipText, QColor(230, 230, 230))
    p.setColor(R.Text, QColor(225, 225, 225))
    p.setColor(R.Button, QColor(52, 52, 54))
    p.setColor(R.ButtonText, QColor(230, 230, 230))
    p.setColor(R.Highlight, QColor(0, 102, 180))
    p.setColor(R.HighlightedText, QColor(255, 255, 255))
    p.setColor(R.PlaceholderText, QColor(130, 130, 130))
    p.setColor(R.Link, QColor(110, 170, 255))
    for papel in (R.WindowText, R.Text, R.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, papel, QColor(120, 120, 120))
    app.setPalette(p)


def pasta_de_recursos():
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def autoteste(destino=None):
    """
    Confere se o programa abre e se as pecas principais funcionam, sem usar a tela (serve para testar o .exe):
    `EternalFanEdit.exe --autoteste resultado.txt`. Devolve 0 se tudo estiver bem.
    """
    linhas, ok = [], [True]

    def passo(nome, fn):
        try:
            linhas.append("OK      %s %s" % (nome, fn() or ""))
        except Exception:
            ok[0] = False
            linhas.append("FALHOU  %s\n%s" % (nome, traceback.format_exc()))

    def modelo():
        p = core.Projeto()
        v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=Fraction(24000, 1001), largura=1920, altura=1080,
                       sar=Fraction(1), inicio=0.0)
        f = core.Filme(caminho="x.mkv", duracao=100.0, fluxos=[v], n_quadros=2398)
        p.filme = f
        p.base = "x.mkv"
        p.linha = [core.Segmento(tipo="base", ini=0, fim=2398)]
        fo = p.adicionar_fonte("y.mkv")
        p.inserir_cena(1000, fo.id, 10.0, 20.0)
        assert p.total_quadros() == 2398 + 240, p.total_quadros()
        assert len(p.emendas()) == 2
        p.remover_segmento(p.linha[1])
        assert len(p.linha) == 1 and p.linha[0].fim == 2398
        t = imagem.transformacao(v, (0, 20, 1920, 1040), core.Fluxo(idx=0, tipo="video", largura=720, altura=480,
                                                                    sar=Fraction(8, 9)), (0, 60, 720, 360), "preencher")
        assert abs(t["ex"] * 720 * 9 / 8 - 1920) < 2 or t["ex"] > 0

    def janela():
        j = Janela()
        j.show()
        QApplication.processEvents()
        j.close()
        QApplication.processEvents()

    def linha_do_tempo():
        # desenha a linha do tempo de um projeto de mentira (base + fonte analisada + cena inserida)
        import numpy as np
        p = core.Projeto()
        v = core.Fluxo(idx=0, tipo="video", codec="h264", fps=Fraction(24000, 1001), largura=1920, altura=1080,
                       sar=Fraction(1), inicio=0.0)
        a = core.Fluxo(idx=1, tipo="audio", codec="flac", canais=2, taxa=48000, pos=0)
        p.filme = core.Filme(caminho="x.mkv", duracao=100.0, fluxos=[v, a], n_quadros=2398)
        p.base = "x.mkv"
        p.linha = [core.Segmento(tipo="base", ini=0, fim=2398)]
        p.faixas = [core.FaixaSaida(id="a0", tipo="audio", base_pos=0)]
        fo = p.adicionar_fonte("y.mkv")
        fo.analise = {"velocidade": 1.0, "cobertura": 0.9, "fonte_duracao": 110.0,
                      "trechos": [{"fonte_ini": 0.0, "fonte_fim": 40.0, "base_ini": 0.0, "desloc": 0.0},
                                  {"fonte_ini": 50.0, "fonte_fim": 110.0, "base_ini": 40.0, "desloc": -10.0}],
                      "cenas": [{"id": "c1", "tipo": "extra", "fonte_ini": 40.0, "fonte_fim": 50.0, "base_t": 40.0,
                                 "base_t_fim": 40.0, "d1_s": 0.0, "d2_s": -10.0, "duracao": 10.0,
                                 "base_quadro": 959}]}
        p.inserir_cena(959, fo.id, 40.0, 50.0, nome="Cena extra 1", cena="c1")
        m = lt.Miniaturas(core.achar_ferramentas(), linhas=1)
        o = lt.Ondas()
        o._definir(os.path.abspath("x.mkv"), 0, np.full(10000, 9000, dtype=np.uint16))
        w = lt.LinhaTempo(m, o)
        w.projeto = p
        w.resize(1200, 400)
        w.ver_tudo()
        w.ao_vivo[fo.id] = {"fase": "casando", "texto": "Encaixando", "f": 0.5, "janelas": [(0.0, 8.0, 0.0)]}
        img = w.grab()
        w.ao_vivo.clear()
        img2 = w.grab()
        m.encerrar()
        assert not img.isNull() and not img2.isNull()
        return "%d faixas" % len(w.faixas())

    def ferramentas():
        f = core.achar_ferramentas()
        if not core.ffmpeg_ok(f):
            return _t("(FFmpeg não encontrado: normal neste teste)")
        problemas, avisos = core.checar_recursos(f)
        return core.versao_ffmpeg(f) + " " + (",".join(problemas) or _t("recursos ok"))

    passo("versao", lambda: VERSAO)
    passo("modelo", modelo)

    def pela_imagem():
        # 1.6: a sincronia pela imagem (o modulo vai junto no .exe)
        import numpy as np
        import EternalFanEdit_visual as visual
        js = np.arange(60, dtype=np.int64) + 10
        tr = visual.trechos_do_caminho(js, np.arange(60) / 30.0, np.arange(100) / 30.0,
                                       lambda i, j: np.ones(len(i)), 30.0)
        assert len(tr) == 1 and abs(tr[0]["desloc"] + 10 / 30.0) < 1e-6, tr
    passo("sincronia pela imagem", pela_imagem)

    def base_parecida():
        # 1.8: o filtro que deixa a base parecida com a fonte (curves + colorchannelmixer + mascara de nitidez com
        # convolution e blend) roda neste FFmpeg
        # e muda a imagem do jeito medido (um cinza escuro fica mais claro, como a curva manda)
        import numpy as np
        import EternalFanEdit_cores as cores
        f = core.achar_ferramentas()
        if not core.ffmpeg_ok(f):
            return _t("(FFmpeg não encontrado: normal neste teste)")
        aj = {"cores": {"curvas": [[min(1.0, i / 16.0 * 1.2) for i in range(17)]] * 3,
                        "matriz": [1, 0, 0, 0, 1, 0, 0, 0, 1]},
              "nitidez": {"forca": 1.2, "sigma": 2.0}}
        graf = "color=c=0x404040:s=64x36:d=0.1,format=yuv444p,%s,format=rgb24" % cores.filtro_ajuste(aj, "bt709")
        rc, dados, err = core.rodar_bytes([f.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                                           graf, "-frames:v", "1", "-f", "rawvideo", "-"])
        assert rc == 0 and len(dados) >= 64 * 36 * 3, err
        v = float(np.frombuffer(dados[:64 * 36 * 3], np.uint8).mean())
        assert 70 < v < 85, v                                  # 0x40 = 64 -> ~77 (x1,2)
        return "ok (%.0f)" % v
    passo("base parecida com a fonte", base_parecida)

    def cartoes_das_fontes():
        # 1.7.1: desenha os cartoes das fontes em todos os estados (sem analise, pelo som, pela imagem): um erro no
        # desenho (como o da 1.7: "cor_e" sem valor numa fonte analisada pela imagem) nao derruba o Qt, so aparece
        # no gancho de excecoes; aqui ele e pego
        erros = []
        antigo = sys.excepthook
        sys.excepthook = lambda tipo, valor, tb: erros.append("%s: %s" % (tipo.__name__, valor))
        try:
            j = Janela()
            p = core.Projeto()
            sem = p.adicionar_fonte("sem_analise.mkv")
            som = p.adicionar_fonte("pelo_som.mkv")
            som.analise = {"velocidade": 1.0, "cobertura": 0.9, "trechos": [], "cenas": []}
            img = p.adicionar_fonte("pela_imagem.mkv")
            img.sinc = "imagem"
            img.analise = {"sinc": "imagem", "velocidade": 1.0, "cobertura": 0.6, "cobertura_base": 0.6, "cenas": [],
                           "trechos": [{"fonte_ini": 1.0, "fonte_fim": 2.0, "base_ini": 0.0, "desloc": 3.0, "r": -1.0},
                                       {"fonte_ini": 5.0, "fonte_fim": 6.0, "base_ini": 2.0, "desloc": -3.0,
                                        "variante": [1.06, 0.03, 0.0]}]}
            j.projeto = p
            j._atualizar_fontes()
            j.show()
            QApplication.processEvents()
            for k in range(j.lista_fontes.count()):
                j.lista_fontes.setCurrentRow(k)
                QApplication.processEvents()
            assert not j.lista_fontes.grab().isNull()
            QApplication.processEvents()
            j.projeto.alterado = False
            j.close()
            j.deleteLater()
            QApplication.processEvents()
            del sem
        finally:
            sys.excepthook = antigo
        assert not erros, "; ".join(erros)
        return "3 cartões"
    def ajustes_sem_sobrepor():
        # 1.8.1: com os ajustes da fonte abertos numa janela baixa, nada fica espremido por cima de nada: os ajustes
        # rolam, a lista de fontes mostra um cartao inteiro e o cartao da base nao encolhe (1.8.2: os dois ficam
        # compactos e o espaco vai para os ajustes); fechando os ajustes, os cartoes grandes voltam
        erros = []
        antigo = sys.excepthook
        sys.excepthook = lambda tipo, valor, tb: erros.append("%s: %s" % (tipo.__name__, valor))
        j = Janela()
        try:
            p = core.Projeto()
            fo = p.adicionar_fonte("pela_imagem.mkv")
            fo.sinc = "imagem"
            fo.analise = {"sinc": "imagem", "velocidade": 1.0, "cobertura": 0.6, "cobertura_base": 0.6, "cenas": [],
                          "trechos": []}
            j.projeto = p
            j._atualizar_fontes()
            j.show()
            j.lista_fontes.setCurrentRow(0)
            j.b_ajustes.setChecked(True)
            j.cartao_base.definir_texto("<b>REFERENCIA COM MUSICA DESEJADA_musica.mkv</b><br>720p · AV1 · 30 fps<br>"
                                        "0:03:05.1 · 31 MB<br>1 áudio(s) · 0 legenda(s)",
                                        "<b>REFERENCIA COM MUSI…_musica.mkv</b><br>720p · AV1 · 30 fps · 0:03:05")
            for w, h in ((1920, 1040), (1280, 700)):
                j.resize(w, h)
                for _ in range(4):
                    QApplication.processEvents()
                assert j.rolar_fonte.isVisible()
                # 1.8.2: com os ajustes abertos, cartoes baixos e os ajustes com mais altura que a lista
                assert j.lista_fontes.height() >= DelegadoCartao.ALTURA_COMPACTO, j.lista_fontes.height()
                assert j.rolar_fonte.height() > j.lista_fontes.height(), (j.rolar_fonte.height(),
                                                                          j.lista_fontes.height())
                assert not j.lista_fontes.grab().isNull()            # desenha os cartoes compactos
                cb = j.cartao_base
                assert cb.height() >= cb.heightForWidth(cb.width()) - 1, (cb.height(), cb.heightForWidth(cb.width()))
                filhos = sorted((x.geometry() for x in j.w_fonte.findChildren(QWidget)
                                 if x.parentWidget() is j.w_fonte and x.isVisible()), key=lambda r: r.top())
                for a, b in zip(filhos, filhos[1:]):
                    if a.right() > b.left() and b.right() > a.left():          # na mesma coluna
                        assert b.top() >= a.bottom() - 1, "ajustes sobrepostos"
            j.b_ajustes.setChecked(False)
            QApplication.processEvents()
            assert not j.lista_fontes.itemDelegate().compacto and j.lista_fontes.height() >= DelegadoCartao.ALTURA
            assert not j.lista_fontes.grab().isNull()
            assert not erros, "; ".join(erros)
            return "ok"
        finally:
            sys.excepthook = antigo
            j.projeto.alterado = False
            j.close()
            j.deleteLater()
            QApplication.processEvents()
    passo("ajustes da fonte (tela)", ajustes_sem_sobrepor)
    passo("audio-qt", lambda: "QtMultimedia " + ("ok" if TEM_AUDIO else "AUSENTE"))
    passo("janela", janela)
    passo("cartões das fontes", cartoes_das_fontes)
    passo("linha do tempo", linha_do_tempo)
    passo("ffmpeg", ferramentas)
    texto = "\n".join(linhas) + "\n" + ("AUTOTESTE OK" if ok[0] else "AUTOTESTE FALHOU") + "\n"
    if destino:
        try:
            Path(destino).write_text(texto, encoding="utf-8")
        except OSError:
            pass
    try:
        if sys.stdout:
            print(texto)
    except Exception:
        pass
    return 0 if ok[0] else 1


def principal():
    app = QApplication(sys.argv)
    app.setApplicationName(NOME_APP)
    app.setApplicationVersion(VERSAO)
    icone = pasta_de_recursos() / "icone.png"
    if icone.is_file():
        app.setWindowIcon(QIcon(str(icone)))
    tema_escuro(app)
    if ERRO_ARQUIVOS:
        QMessageBox.critical(None, NOME_APP, _t("Os arquivos do EternalFanEdit não combinam:\n\n%s\n\nExtraia o "
                                             "EternalFanEdit numa pasta nova e vazia.") % ERRO_ARQUIVOS)
        sys.exit(2)
    if "--autoteste" in sys.argv:
        resto = sys.argv[sys.argv.index("--autoteste") + 1:]
        sys.exit(autoteste(resto[0] if resto and not resto[0].startswith("-") else None))

    def gancho(tipo, valor, tb):
        texto = "".join(traceback.format_exception(tipo, valor, tb))
        try:
            core.PASTA_DADOS.mkdir(parents=True, exist_ok=True)
            (core.PASTA_DADOS / "erro.log").write_text(texto, encoding="utf-8")
        except OSError:
            pass
        try:
            if sys.stderr:
                print(texto, file=sys.stderr)
        except Exception:
            pass
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Critical)
        box.setText(_t("Ocorreu um erro inesperado."))
        box.setInformativeText(_t("Copie o texto dos detalhes e relate o problema em:\n%s/issues") % URL_PROJETO)
        box.setDetailedText(texto)
        box.exec()
    sys.excepthook = gancho
    j = Janela()
    j.show()
    for a in sys.argv[1:]:
        if os.path.isfile(a):
            if a.lower().endswith(core.EXT_PROJETO):
                j.acao_abrir_projeto(os.path.normpath(a))
            else:
                j.acao_base(os.path.normpath(a))
            break
    sys.exit(app.exec())


if __name__ == "__main__":
    principal()
