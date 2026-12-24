# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_core.py - nucleo do EternalFanEdit (tudo que NAO e interface grafica nem analise).

O EternalFanEdit monta a VERSAO DEFINITIVA de um filme: um arquivo base de alta qualidade (de preferencia um BDRemux)
recebe cenas que so existem em outras versoes (DVD, TV, VHS, versao estendida, outro fan edit...). As cenas vem de
qualquer arquivo que o FFmpeg leia (MKV, MP4, AVI, VOB, TS...). O resultado e um MKV.

Ideia central (o que fica sem perda e o que e recodificado)
-----------------------------------------------------------
  * VIDEO da base: os pacotes saem do arquivo original byte a byte (como no EternalCut), entre quadros-chave.
    So os poucos quadros entre o ponto exato da emenda e o quadro-chave mais proximo sao recodificados (ponte),
    junto com a cena inserida, num "bloco" de H.264/HEVC de alta qualidade com os mesmos parametros da base.
  * Cada bloco tem conjunto de parametros proprio (SPS/PPS com outro numero) e termina num quadro IDR; a base so
    volta num quadro-chave que passou no PRE-TESTE (um IDR + a copia da base decodificam identicos a base). Assim
    a imagem da base continua identica, quadro a quadro, depois de cada emenda. Tudo e conferido no fim.
  * AUDIO: cada faixa da saida e montada amostra por amostra (as partes da base saem identicas, sem nenhuma
    alteracao) e gravada em FLAC (sem perdas). Nas emendas ha um cruzamento de 8 ms (sem estalos), como no
    EternalDub.
  * LEGENDAS de texto e PGS e os CAPITULOS sao reposicionados na linha do tempo nova.

Este arquivo tem: localizar o FFmpeg, rodar programas, tempos, sondagem de arquivos, lista de pacotes/quadros-chave
e o modelo do PROJETO (base, fontes, segmentos da linha do tempo). A analise (sincronia, cenas extras) esta em
EternalFanEdit_sinc.py, o enquadramento em EternalFanEdit_imagem.py e a geracao do arquivo em EternalFanEdit_render.py.
"""
import hashlib
import dataclasses
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field, asdict
from fractions import Fraction
from pathlib import Path
from EternalFanEdit_idioma import VIRGULA, _t

VERSAO_NUCLEO = "1.11.1"
NOME_APP = "EternalFanEdit"

CRIAR_SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0
PASTA_DADOS = Path.home() / ".eternalfanedit"
CACHE_DIR = PASTA_DADOS / "cache"
EXT_PROJETO = ".efe"

# Legendas de TEXTO (reposicionadas como texto) e de imagem que o EternalFanEdit sabe reposicionar.
LEGENDAS_TEXTO = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
LEGENDAS_PGS = {"hdmv_pgs_subtitle"}
# Marcas de faixa que passam da base para a saida, sem mudar nada.
DISPOSICOES = ("default", "dub", "original", "comment", "lyrics", "karaoke", "forced", "hearing_impaired",
               "visual_impaired", "captions", "descriptions")
# Codecs de video da base que o EternalFanEdit consegue emendar (gera blocos no mesmo codec).
# AV1 (1.3.2): os clipes baixados do YouTube (MKV/WebM/MP4 com AV1 + Opus); blocos no libaom-av1.
# VP9 (1.4): os videos antigos do YouTube e os WebM (VP9 + Opus); blocos no libvpx-vp9.
# MPEG-2 (1.5): gravacoes de TV digital, DVDs e as capturas .mpeg (ex.: a NNN do show do Michael Jackson); blocos no
# proprio mpeg2video do FFmpeg (quantizador 1, entrelacado como a base).
VIDEO_SUPORTADO = {"h264": "libx264", "hevc": "libx265", "av1": "libaom-av1", "vp9": "libvpx-vp9",
                   "mpeg2video": "mpeg2video"}
NOMES_VIDEO = {"h264": "H.264", "hevc": "HEVC", "av1": "AV1", "vp9": "VP9", "mpeg2video": "MPEG-2"}

IDIOMAS_PT = ("por", "pt", "pob", "pt-br", "ptb")


# leitura de audio pelos horarios do arquivo (-copyts): o primeiro horario vira a amostra 0 e um buraco nos horarios
# (um pedaco sem som, comum em capturas e em MP4 emendados) vira silencio do mesmo tamanho, como no player. Ate
# 1,2 ms nao mexe: o Matroska arredonda os horarios ao milissegundo, e esse arredondamento nao e buraco (a leitura
# continua bit a bit). Sem o min_hard_comp, o aresample so preenche buracos de mais de 0,1 s e um buraco de 7 ms
# deixava todo o som depois dele 7 ms adiantado (achado na 1.3.1).
AF_HORARIOS = "aresample=async=1:min_hard_comp=0.0012:first_pts=0"
# 1.11.1: LPCM do DVD. O horario de cada pacote marca o 1o QUADRO de LPCM que comeca nele (1/600 s), mas o FFmpeg o da
# a 1a amostra do pacote: os horarios "tremem" ate 1,67 ms. Seguir cada horario (o AF_HORARIOS corrige a partir de 1,2
# ms) poria e tiraria amostras o tempo todo; ele e lido seguido, pela contagem das amostras (buracos de verdade, de
# mais de 0,1 s, ainda viram silencio), a partir do tempo do 1o pacote.
AF_HORARIOS_LPCM_DVD = "aresample=async=1:min_hard_comp=0.1:first_pts=0"


def af_horarios(codec):
    """O filtro de horarios certo para ler uma faixa de audio com o codec dado (veja AF_HORARIOS_LPCM_DVD)."""
    return AF_HORARIOS_LPCM_DVD if (codec or "").lower() == "pcm_dvd" else AF_HORARIOS


class Cancelado(Exception):
    pass


class ErroFanEdit(RuntimeError):
    pass


class ErroConferencia(RuntimeError):
    def __init__(self, texto, arquivo=None):
        super().__init__(texto)
        self.arquivo = arquivo


# ----------------------------------------------------------------- FFmpeg (a mesma ordem do EternalDub/EternalCut)
def pasta_do_programa():
    """Pasta onde o EternalFanEdit esta: a do .exe (programa empacotado) ou a dos arquivos .py."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _candidatos_ffmpeg(nome):
    exe = nome + (".exe" if sys.platform == "win32" else "")
    base = pasta_do_programa()
    proprios = [base / exe, base / "ffmpeg" / exe, base / "ffmpeg" / "bin" / exe, base / "bin" / exe]
    comuns = []
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            comuns.append(Path(local) / "Microsoft" / "WinGet" / "Links" / exe)
            try:
                comuns += sorted((Path(local) / "Microsoft" / "WinGet" / "Packages").glob(
                    "Gyan.FFmpeg*/ffmpeg-*/bin/" + exe), reverse=True)
            except OSError:
                pass
        for raiz in (os.environ.get("ProgramFiles", r"C:\Program Files"), "C:\\"):
            comuns += [Path(raiz) / "ffmpeg" / "bin" / exe, Path(raiz) / "ffmpeg" / exe]
    return [str(x) for x in proprios], [str(x) for x in comuns]


@dataclass
class Ferramentas:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"


def achar_ferramentas(salvas=None):
    """Caminho salvo nas opcoes > pasta do programa > PATH > pastas comuns do Windows."""
    salvas = salvas or {}
    f = Ferramentas()
    for nome in ("ffmpeg", "ffprobe"):
        salvo = salvas.get(nome) or ""
        proprios, comuns = _candidatos_ffmpeg(nome)
        if salvo and (os.path.isfile(salvo) or shutil.which(salvo)):
            escolhido = salvo
        else:
            escolhido = (next((c for c in proprios if os.path.isfile(c)), None) or shutil.which(nome)
                         or next((c for c in comuns if os.path.isfile(c)), None) or nome)
        setattr(f, nome, escolhido)
    return f


def ffmpeg_ok(f):
    return bool(shutil.which(f.ffmpeg) or os.path.isfile(f.ffmpeg)) and \
        bool(shutil.which(f.ffprobe) or os.path.isfile(f.ffprobe))


def _texto(b):
    return (b or b"").decode("utf-8", "replace")


def versao_ffmpeg(f):
    try:
        p = subprocess.run([f.ffmpeg, "-hide_banner", "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL, creationflags=CRIAR_SEM_JANELA, timeout=20)
        linha = _texto(p.stdout).strip().splitlines()[0]
        return " ".join(linha.split()[:3])
    except Exception:
        return "ffmpeg (?)"


_RECURSOS = {}


def _ajuda(f, tipo):
    try:
        p = subprocess.run([f.ffmpeg, "-hide_banner", "-h", tipo], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL, creationflags=CRIAR_SEM_JANELA, timeout=20)
        return _texto(p.stdout) + _texto(p.stderr)
    except Exception as e:
        return str(e)


def checar_recursos(f):
    """
    Confere se este FFmpeg tem o que o EternalFanEdit usa. Devolve (problemas, avisos): problemas impedem de gerar o
    arquivo; avisos so limitam (ex.: sem libx265 nao da para emendar uma base HEVC).
    """
    chave = (f.ffmpeg, f.ffprobe)
    if chave in _RECURSOS:
        return _RECURSOS[chave]
    problemas, avisos = [], []
    if not ffmpeg_ok(f):
        problemas.append(_t("O FFmpeg não foi encontrado (ffmpeg e ffprobe)."))
    else:
        for bsf, opcao in (("noise", "drop"), ("setts", "pts"), ("dump_extra", "freq")):
            if not re.search(r"^\s*-%s\b" % opcao, _ajuda(f, "bsf=" + bsf), re.M):
                problemas.append(_t("Este FFmpeg é antigo demais (falta o filtro '%s' com a opção '%s'). Instale o "
                                 "FFmpeg 6 ou mais novo (winget install Gyan.FFmpeg).") % (bsf, opcao))
        if "libx264" not in _ajuda(f, "encoder=libx264").lower() or "unknown encoder" in \
                _ajuda(f, "encoder=libx264").lower():
            avisos.append(_t("Este FFmpeg não tem o libx264: não dá para emendar bases H.264 (a maioria dos Blu-ray)."))
        aj = _ajuda(f, "encoder=libx265").lower()
        if "unknown encoder" in aj or "libx265" not in aj:
            avisos.append(_t("Este FFmpeg não tem o libx265: não dá para emendar bases HEVC (UHD)."))
        if not tem_codificador(f, "libaom-av1"):
            avisos.append(_t("Este FFmpeg não tem o libaom-av1: não dá para emendar bases AV1 (clipes do YouTube)."))
        if not tem_codificador(f, "libvpx-vp9"):
            avisos.append(_t("Este FFmpeg não tem o libvpx-vp9: não dá para emendar bases VP9 (vídeos antigos do "
                          "YouTube, WebM)."))
        if not decodifica_av1(f):
            avisos.append(_t("Este FFmpeg não decodifica AV1 sem placa de vídeo (falta o libdav1d e o libaom): arquivos "
                          "AV1 não abrem."))
        for filtro in ("fieldmatch", "decimate", "bwdif", "cropdetect"):
            if "unknown filter" in _ajuda(f, "filter=" + filtro).lower():
                avisos.append(_t("Falta o filtro '%s' neste FFmpeg.") % filtro)
    _RECURSOS[chave] = (problemas, avisos)
    return problemas, avisos


def tb_demux(f):
    """
    Valor do -enc_time_base que mantem a base de tempo do arquivo (os horarios do proprio arquivo, sem arredondar) na
    conferencia quadro a quadro: "demux" (FFmpeg 6.1 em diante) ou o antigo -1. O FFmpeg master (futuro 9) nao aceita
    mais o -1 ("Invalid time base: -1": a conferencia nao lia quadro nenhum e acusava toda emenda de DIFERENTE; achado
    na 1.3.2). Testado uma vez por FFmpeg.
    """
    chave = (f.ffmpeg, "tb_demux")
    if chave not in _RECURSOS:
        valor = "-1"
        try:
            p = subprocess.run([f.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                                "color=c=black:s=16x16:d=0.1", "-frames:v", "1", "-enc_time_base", "demux",
                                "-f", "framemd5", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, creationflags=CRIAR_SEM_JANELA, timeout=30)
            if p.returncode == 0 and b"," in p.stdout:
                valor = "demux"
        except Exception:
            pass
        _RECURSOS[chave] = valor
    return _RECURSOS[chave]


def tem_codificador(f, nome):
    """Este FFmpeg tem o codificador `nome` (libx264, libaom-av1...)? (guardado)"""
    chave = (f.ffmpeg, "codificador", nome)
    if chave not in _RECURSOS:
        aj = _ajuda(f, "encoder=" + nome).lower() if ffmpeg_ok(f) else ""
        _RECURSOS[chave] = bool(aj) and nome.lower() in aj and "unknown encoder" not in aj and \
            "not recognized" not in aj
    return _RECURSOS[chave]


def tem_decodificador(f, nome):
    chave = (f.ffmpeg, "decodificador", nome)
    if chave not in _RECURSOS:
        aj = _ajuda(f, "decoder=" + nome).lower() if ffmpeg_ok(f) else ""
        _RECURSOS[chave] = bool(aj) and nome.lower() in aj and "unknown decoder" not in aj and \
            "not recognized" not in aj
    return _RECURSOS[chave]


def decodifica_av1(f):
    """
    AV1 precisa de um decodificador de software: o libdav1d (o preferido do FFmpeg) ou o libaom-av1 (o build
    "essentials" do gyan.dev so tem este). O decodificador "av1" do proprio FFmpeg so funciona com placa de video.
    """
    return tem_decodificador(f, "libdav1d") or tem_decodificador(f, "libaom-av1")


def codificador_da_base(f, codec):
    """None se este FFmpeg consegue gravar blocos no codec da base; senao, o texto do problema."""
    nome = VIDEO_SUPORTADO.get(codec)
    if nome is None:
        return (_t("O vídeo desta base é %s. O EternalFanEdit emenda bases H.264 e HEVC (quase todos os Blu-ray e UHD), "
                "AV1 e VP9 (vídeos do YouTube e WebM) e MPEG-2 (TV, DVD, capturas .mpeg).") % (codec or "?").upper())
    if ffmpeg_ok(f) and not tem_codificador(f, nome):
        return (_t("A base é %s, mas este FFmpeg não tem o codificador %s, que grava as cenas e as emendas nesse "
                "formato. Instale um FFmpeg completo (winget install Gyan.FFmpeg).") % (NOMES_VIDEO.get(codec, codec),
                                                                                       nome))
    return None


def tem_filtro(f, nome):
    """Este FFmpeg tem o filtro `nome`? (guardado: pergunta uma vez so)"""
    chave = (f.ffmpeg, "filtro", nome)
    if chave not in _RECURSOS:
        _RECURSOS[chave] = bool(ffmpeg_ok(f)) and "unknown filter" not in _ajuda(f, "filter=" + nome).lower()
    return _RECURSOS[chave]


# ----------------------------------------------------------------- rodar programas
def matar(p):
    """Encerra o programa (no Windows, tambem os processos filhos: o ffmpeg.exe de alguns instaladores e um atalho)."""
    if p.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=CRIAR_SEM_JANELA,
                           timeout=10)
        except Exception:
            pass
    try:
        p.kill()
    except OSError:
        pass


def executar(cmd, ao_ler=None, cancelar=None, bloco=1 << 16, ao_erro=None, entrada=None, cwd=None):
    """
    Roda um programa lendo a saida padrao em pedacos (ao_ler(bytes)). `cancelar` (Event) encerra o programa em
    ~0,2 s. ao_erro(linha): cada linha do stderr assim que sai (progresso). entrada(stdin): funcao que escreve na
    entrada padrao numa linha de execucao propria (e fecha). Devolve (codigo_de_saida, texto_de_erro).
    """
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.PIPE if entrada else subprocess.DEVNULL,
                             creationflags=CRIAR_SEM_JANELA, cwd=cwd)
    except FileNotFoundError:
        raise ErroFanEdit(_t("Programa não encontrado (%s). Instale o FFmpeg ou indique o caminho em Opções.") % cmd[0])
    erros = []

    def ler_erros():
        if ao_erro is None:
            erros.append(p.stderr.read())
            return
        partes = []
        for linha in iter(p.stderr.readline, b""):
            partes.append(linha)
            if len(partes) > 4000:
                del partes[:2000]
            try:
                ao_erro(_texto(linha).rstrip())
            except Exception:
                pass
        erros.append(b"".join(partes))
    t_err = threading.Thread(target=ler_erros, daemon=True)
    t_err.start()
    motivo = {"v": None, "erro_entrada": None}
    t_ent = None
    if entrada:
        def escrever():
            try:
                entrada(p.stdin)
            except Cancelado:
                motivo["v"] = "cancelado"
            except (BrokenPipeError, OSError, ValueError):
                pass
            except Exception as e:                       # erro de quem gera os dados: guarda para levantar
                motivo["erro_entrada"] = e
            finally:
                try:
                    p.stdin.close()
                except Exception:
                    pass
        t_ent = threading.Thread(target=escrever, daemon=True)
        t_ent.start()

    def vigiar():
        while p.poll() is None:
            if cancelar is not None and cancelar.is_set():
                motivo["v"] = "cancelado"
                matar(p)
                return
            time.sleep(0.2)
    t_vig = threading.Thread(target=vigiar, daemon=True)
    t_vig.start()
    try:
        while True:
            dados = p.stdout.read1(bloco) if hasattr(p.stdout, "read1") else p.stdout.read(bloco)
            if not dados:
                break
            if ao_ler:
                ao_ler(dados)
            if cancelar is not None and cancelar.is_set():
                motivo["v"] = "cancelado"
                break
    finally:
        if p.poll() is None and (motivo["v"] == "cancelado" or t_ent is None):
            if motivo["v"] == "cancelado":
                matar(p)
        if t_ent is not None:
            t_ent.join()
        rc = p.wait()
        t_err.join(5)
        t_vig.join(1)
        for fl in (p.stdout, p.stderr):
            try:
                fl.close()
            except Exception:
                pass
    if motivo["v"] == "cancelado":
        raise Cancelado()
    if motivo["erro_entrada"] is not None:
        raise motivo["erro_entrada"]
    return rc, _texto(erros[0] if erros else b"")


def rodar_texto(cmd, cancelar=None):
    partes = []
    rc, err = executar(cmd, partes.append, cancelar)
    return rc, _texto(b"".join(partes)), err


def rodar_bytes(cmd, cancelar=None):
    partes = []
    rc, err = executar(cmd, partes.append, cancelar)
    return rc, b"".join(partes), err


def ffmpeg_ou_erro(ferr, args, cancelar=None, ao_erro=None, explicacao=_t("O FFmpeg falhou"), cwd=None):
    """Roda o FFmpeg (sem saida padrao) e levanta ErroFanEdit com o fim do texto de erro se der errado."""
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-y"] + [str(a) for a in args]
    rc, err = executar(cmd, None, cancelar, ao_erro=ao_erro, cwd=cwd)
    if rc != 0:
        texto = "\n".join(err.strip().splitlines()[-12:])
        raise ErroFanEdit("%s:\n%s" % (explicacao, texto))
    return err


# ----------------------------------------------------------------- tempo
def frac(x):
    """Numero -> Fraction exata em segundos (floats sao arredondados ao microssegundo)."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    return Fraction(int(round(float(x) * 1_000_000)), 1_000_000)


def fmt_tempo(t, casas=3):
    """Segundos -> 'h:mm:ss.mmm' (sempre com a hora)."""
    if t is None:
        return "-"
    sinal = "-" if t < 0 else ""
    q = 10 ** casas
    n = int(round(abs(float(t)) * q))
    seg, resto = divmod(n, q)
    h, seg = divmod(seg, 3600)
    m, s = divmod(seg, 60)
    return ("%s%d:%02d:%02d.%0*d" % (sinal, h, m, s, casas, resto)) if casas else "%s%d:%02d:%02d" % (sinal, h, m, s)


def fmt_duracao(t):
    """Duracao curta e legivel: '2 min 56,544 s', '850 ms'."""
    t = float(t)
    if abs(t) < 1:
        return "%d ms" % int(round(t * 1000))
    m, s = divmod(abs(t), 60)
    texto = ("%.3f s" % s).replace(".", VIRGULA)
    if m >= 1:
        h, m = divmod(int(m), 60)
        texto = ("%d h %d min " % (h, m) if h else "%d min " % m) + texto
    return ("-" if t < 0 else "") + texto


def ler_tempo(texto, fps=None):
    """
    Texto digitado -> Fraction (s). Aceita '1:02:03.456', '1:02:03,456', '62:03.5', '3723.456', '1h2m3.456s',
    '45s', '850ms' e, com fps, '01:02:03:12' (quadros).
    """
    t = (texto or "").strip().lower().replace(",", ".").replace(" ", "")
    if not t:
        raise ValueError(_t("Digite um tempo (por exemplo 1:02:03.456)."))
    m = re.fullmatch(r"(\d+):(\d{1,2}):(\d{1,2})[:;](\d{1,3})", t)
    if m:
        if not fps:
            raise ValueError(_t("Para usar quadros (hh:mm:ss:qq) o filme precisa estar aberto."))
        h, mi, s, q = (int(x) for x in m.groups())
        return Fraction(h * 3600 + mi * 60 + s) + Fraction(q) / Fraction(fps)
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", t)
    if m and any(m.groups()) and not re.fullmatch(r"[\d.]+", t):
        h, mi, s, ms = (frac(Fraction(x)) if x else Fraction(0) for x in m.groups())
        return h * 3600 + mi * 60 + s + ms / 1000
    partes = t.split(":")
    if 1 <= len(partes) <= 3 and all(re.fullmatch(r"\d+(\.\d+)?", p) for p in partes):
        total = Fraction(0)
        for p in partes:
            total = total * 60 + Fraction(p)
        return total
    raise ValueError(_t("Não entendi o tempo \"%s\". Use por exemplo 1:02:03.456") % texto)


def dec(x, casas=6):
    """Fraction/float -> texto decimal para o FFmpeg."""
    v = "%.*f" % (casas, float(x))
    if "." in v:
        v = v.rstrip("0").rstrip(".")
    return v if v not in ("-0", "") else "0"


# ----------------------------------------------------------------- arquivos e faixas
def _flt(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def razao(texto):
    """'24000/1001' ou '4:3' -> Fraction (None se vazio, zero ou invalido)."""
    try:
        if not texto or texto in ("0/0", "0:1", "N/A"):
            return None
        r = Fraction(str(texto).replace(":", "/"))
        return r if r > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def _segundos_tag(texto):
    m = re.match(r"^\s*(\d+):(\d+):(\d+(?:\.\d+)?)\s*$", texto or "")
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def fps_limpo(fps):
    """23.976... -> 24000/1001 exato (os tempos do MKV sao arredondados ao ms; o fps medio pode sair torto)."""
    if fps is None:
        return None
    for exato in (Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
                  Fraction(48000, 1001), Fraction(48), Fraction(50), Fraction(60000, 1001), Fraction(60),
                  Fraction(15000, 1001), Fraction(15), Fraction(12)):
        if abs(float(fps) - float(exato)) < 0.002:
            return exato
    return fps.limit_denominator(1001)


@dataclass
class Fluxo:
    idx: int
    tipo: str
    codec: str = ""
    tb: Fraction = Fraction(1, 1000)
    inicio: float = None
    duracao: float = None
    idioma: str = ""
    titulo: str = ""
    disposicao: dict = field(default_factory=dict)
    tags: dict = field(default_factory=dict)
    largura: int = 0
    altura: int = 0
    fps: Fraction = None
    sar: Fraction = None
    dar: float = 0.0
    entrelacado: bool = False
    ordem_campos: str = ""
    pix_fmt: str = ""
    cor_matriz: str = ""
    cor_primarias: str = ""
    cor_transferencia: str = ""
    cor_faixa: str = ""
    perfil: str = ""
    nivel: int = 0
    canais: int = 0
    layout: str = ""
    taxa: int = 0
    bits: int = 0
    formato_amostra: str = ""
    nome_anexo: str = ""
    mimetype: str = ""
    pos: int = 0

    def capa(self):
        return self.tipo == "video" and bool(self.disposicao.get("attached_pic"))

    def legenda_texto(self):
        return self.codec in LEGENDAS_TEXTO

    def legenda_pgs(self):
        return self.codec in LEGENDAS_PGS

    def hdr(self):
        return self.cor_transferencia in ("smpte2084", "arib-std-b67")

    def dez_bits(self):
        return "10" in (self.pix_fmt or "") or "p010" in (self.pix_fmt or "")

    def rotulo(self, curto=False):
        nomes = {"video": _t("Vídeo"), "audio": _t("Áudio"), "subtitle": _t("Legenda"), "attachment": _t("Anexo"), "data": _t("Dados")}
        partes = ["%s %d" % (nomes.get(self.tipo, self.tipo), self.pos + 1)]
        if self.idioma and self.idioma != "und":
            partes.append(self.idioma)
        if self.titulo:
            partes.append(self.titulo)
        if not curto:
            partes.append(self.codec)
            if self.tipo == "video" and self.largura:
                partes.append("%dx%d" % (self.largura, self.altura))
                if self.fps:
                    partes.append(("%.3f fps" % float(self.fps)).replace(".", VIRGULA))
                if self.entrelacado:
                    partes.append(_t("entrelaçado"))
            if self.canais:
                partes.append(self.layout or (_t("%d canais") % self.canais))
            if self.nome_anexo:
                partes.append(self.nome_anexo)
            for k, nome in (("default", _t("padrão")), ("forced", _t("forçada")), ("comment", _t("comentário"))):
                if self.disposicao.get(k):
                    partes.append(nome)
        return " · ".join(p for p in partes if p)


@dataclass
class Filme:
    caminho: str
    formato: str = ""
    duracao: float = 0.0
    inicio: float = 0.0
    tamanho: int = 0
    mtime: float = 0.0
    fluxos: list = field(default_factory=list)
    capitulos: list = field(default_factory=list)   # [(inicio_s, fim_s, titulo)]
    tags: dict = field(default_factory=dict)
    n_quadros: int = 0          # quadros do video (medido pelos pacotes do fim do arquivo)
    t0_video: float = None      # horario do primeiro quadro do video (s)

    def do_tipo(self, tipo):
        return [f for f in self.fluxos if f.tipo == tipo]

    @property
    def video(self):
        return next((f for f in self.fluxos if f.tipo == "video" and not f.capa()), None)

    @property
    def audios(self):
        return self.do_tipo("audio")

    @property
    def legendas(self):
        return self.do_tipo("subtitle")

    @property
    def anexos(self):
        return self.do_tipo("attachment")

    def fluxo(self, idx):
        return next((f for f in self.fluxos if f.idx == idx), None)

    def fim(self):
        return (self.inicio or 0.0) + (self.duracao or 0.0)

    def nome(self):
        return os.path.basename(self.caminho)


_SONDAS = {}


def sondar(caminho, ferr, cache=True):
    """Le as faixas, os capitulos e as informacoes do arquivo (ffprobe)."""
    try:
        st = os.stat(caminho)
        chave = (os.path.abspath(caminho), st.st_size, st.st_mtime)
    except OSError:
        raise ErroFanEdit(_t("O arquivo não existe ou não pode ser lido:\n%s") % caminho)
    if cache and chave in _SONDAS:
        return _SONDAS[chave]
    cmd = [ferr.ffprobe, "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", caminho]
    rc, saida, err = rodar_texto(cmd)
    if rc != 0:
        raise ErroFanEdit(_t("Não consegui abrir o arquivo:\n%s\n%s") % (caminho, err.strip()))
    j = json.loads(saida or "{}")
    fmt = j.get("format", {}) or {}
    filme = Filme(caminho=caminho, formato=fmt.get("format_name", ""), duracao=_flt(fmt.get("duration")) or 0.0,
                  inicio=_flt(fmt.get("start_time")) or 0.0, tamanho=int(_flt(fmt.get("size")) or st.st_size),
                  mtime=st.st_mtime, tags={str(k): str(v) for k, v in (fmt.get("tags") or {}).items()})
    contagem = {}
    for s in j.get("streams", []) or []:
        tipo = s.get("codec_type", "") or "data"
        tags = {str(k): str(v) for k, v in (s.get("tags") or {}).items()}
        tl = {k.lower(): v for k, v in tags.items()}
        pos = contagem.get(tipo, 0)
        contagem[tipo] = pos + 1
        disp = {k: int(v) for k, v in (s.get("disposition") or {}).items() if str(v).isdigit()}
        f = Fluxo(idx=int(s.get("index", 0)), tipo=tipo, codec=s.get("codec_name", "") or "",
                  tb=razao(s.get("time_base")) or Fraction(1, 1000), inicio=_flt(s.get("start_time")),
                  duracao=_flt(s.get("duration")) or _segundos_tag(tl.get("duration")),
                  idioma=(tl.get("language") or "").lower(), titulo=tl.get("title", ""), disposicao=disp, tags=tags,
                  largura=int(s.get("width") or 0), altura=int(s.get("height") or 0),
                  canais=int(s.get("channels") or 0), layout=s.get("channel_layout", "") or "",
                  taxa=int(_flt(s.get("sample_rate")) or 0),
                  bits=int(_flt(s.get("bits_per_raw_sample")) or 0), formato_amostra=s.get("sample_fmt", "") or "",
                  perfil=s.get("profile", "") or "", nivel=int(_flt(s.get("level")) or 0),
                  pix_fmt=s.get("pix_fmt", "") or "", cor_matriz=s.get("color_space", "") or "",
                  cor_primarias=s.get("color_primaries", "") or "", cor_transferencia=s.get("color_transfer", "") or "",
                  cor_faixa=s.get("color_range", "") or "", nome_anexo=tl.get("filename", ""),
                  mimetype=tl.get("mimetype", ""), pos=pos)
        if tipo == "video":
            f.fps = fps_limpo(razao(s.get("r_frame_rate")) or razao(s.get("avg_frame_rate")))
            avg = razao(s.get("avg_frame_rate"))
            if avg and f.fps and abs(float(avg) - float(f.fps)) > 0.05 and float(avg) < 200:
                f.fps = fps_limpo(avg)
            f.sar = razao(s.get("sample_aspect_ratio")) or Fraction(1)
            dar = razao(s.get("display_aspect_ratio"))
            if dar:
                f.dar = float(dar)
            elif f.altura:
                f.dar = f.largura * float(f.sar) / f.altura
            f.ordem_campos = s.get("field_order") or ""
            f.entrelacado = f.ordem_campos not in ("progressive", "unknown", "")
        filme.fluxos.append(f)
    for c in j.get("chapters", []) or []:
        ini, fim = _flt(c.get("start_time")), _flt(c.get("end_time"))
        if ini is not None and fim is not None:
            filme.capitulos.append((ini, fim, ((c.get("tags") or {}).get("title") or "")))
    if not filme.duracao:
        filme.duracao = max([(f.inicio or 0) + (f.duracao or 0) for f in filme.fluxos] or [0.0])
    _SONDAS[chave] = filme
    return filme


def eh_portugues(idioma):
    return (idioma or "").strip().lower() in IDIOMAS_PT


def eh_comentario(f):
    t = (f.titulo or "").lower()
    return bool(f.disposicao.get("comment")) or any(x in t for x in ("comment", "coment", "kommentar"))


# ----------------------------------------------------------------- pacotes e quadros-chave
@dataclass(slots=True)
class Pacote:
    fluxo: int
    pts: int
    dts: int
    dur: int
    chave: bool
    tamanho: int
    pos: int
    hash: object = b""


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _hash(texto):
    h = (texto or "").split(":")[-1]
    try:
        return bytes.fromhex(h) if h else b""
    except ValueError:
        return h.encode("ascii", "replace")


def ler_pacotes(ferr, caminho, t0=None, t1=None, fluxo=None, com_hash=False, cancelar=None):
    """
    Pacotes (ordem do arquivo = ordem de decodificacao) de [t0, t1] s: {indice_do_fluxo: [Pacote, ...]}.
    O ffprobe pula direto para o quadro-chave antes de t0. com_hash: MD5 do conteudo de cada pacote.
    """
    campos = "stream_index,pts,dts,duration,size,pos,flags" + (",data_hash" if com_hash else "")
    cmd = [ferr.ffprobe, "-v", "error"]
    if t0 is not None or t1 is not None:
        ini = dec(t0) if t0 is not None and t0 > 0 else ""
        fim = ("%" + dec(t1)) if t1 is not None else ""
        if ini or fim:
            cmd += ["-read_intervals", ini + fim]
    if fluxo is not None:
        cmd += ["-select_streams", str(int(fluxo))]
    cmd += ["-show_entries", "packet=" + campos]
    if com_hash:
        cmd += ["-show_data_hash", "MD5"]
    cmd += ["-of", "compact=p=0:nk=0", caminho]
    pacotes = {}
    sobra = [b""]

    def linha(texto):
        d = dict(parte.split("=", 1) for parte in texto.split("|") if "=" in parte)
        idx = _int(d.get("stream_index"))
        if idx is None:
            return
        p = Pacote(fluxo=idx, pts=_int(d.get("pts")), dts=_int(d.get("dts")), dur=_int(d.get("duration")) or 0,
                   chave="K" in d.get("flags", ""), tamanho=_int(d.get("size")) or 0, pos=_int(d.get("pos")) or -1,
                   hash=_hash(d.get("data_hash")) if com_hash else b"")
        pacotes.setdefault(idx, []).append(p)

    def bloco(dados):
        partes = (sobra[0] + dados).split(b"\n")
        sobra[0] = partes.pop()
        for l in partes:
            l = l.strip()
            if l:
                linha(l.decode("utf-8", "replace"))
    rc, err = executar(cmd, bloco, cancelar)
    if sobra[0].strip():
        linha(sobra[0].strip().decode("utf-8", "replace"))
    if rc != 0:
        raise ErroFanEdit(_t("O ffprobe não conseguiu ler os pacotes:\n%s") % err.strip())
    return pacotes


def _vint_len(b0):
    n = 1
    while n <= 8 and not (b0 & (0x80 >> (n - 1))):
        n += 1
    return n


def _leb128(d, i):
    """Numero leb128 (AV1) em d[i:]: (valor, proxima posicao) ou (None, i)."""
    v = 0
    for k in range(8):
        if i >= len(d):
            return None, i
        b = d[i]
        i += 1
        v |= (b & 0x7F) << (7 * k)
        if not b & 0x80:
            return v, i
    return None, i


def obus_av1(d):
    """
    As OBUs de um pacote AV1 (formato "low overhead" do MKV/MP4/WebM: cada OBU com o tamanho): [(tipo, carga)].
    None se os tamanhos nao fecham exatamente com o pacote (nao era o comeco do pacote, ou nao e AV1).
    """
    res, i = [], 0
    while i < len(d):
        h = d[i]
        if h & 0x81:                     # bit proibido e bit reservado: tem de ser 0
            return None
        tipo, ext, tem_tamanho = (h >> 3) & 0x0F, (h >> 2) & 1, (h >> 1) & 1
        i += 1 + ext
        if tem_tamanho:
            n, i = _leb128(d, i)
            if n is None or i + n > len(d):
                return None
        else:
            n = len(d) - i               # so a ultima OBU pode vir sem tamanho
        res.append((tipo, d[i:i + n]))
        i += n
    return res or None


# tipos de OBU do AV1 (especificacao, 6.2.2)
OBU_SEQUENCIA, OBU_DELIMITADOR, OBU_CAB_QUADRO, OBU_QUADRO = 1, 2, 3, 6


def tipos_av1(obus):
    """
    Resumo das OBUs de um pacote AV1 para o plano das emendas: "seq" (cabecalho de sequencia: o equivalente ao SPS),
    "chave" (quadro-chave exibido: zera todas as referencias), "chave_oculta", "mostra" (show_existing_frame, mostra
    um quadro decodificado antes), "quadro" (os outros) e o numero do tipo para o resto (metadados etc.).
    Os primeiros bits do cabecalho do quadro (show_existing_frame, frame_type, show_frame) valem para qualquer video
    (so as imagens AVIF usam o reduced_still_picture_header).
    """
    tipos = []
    for tipo, carga in obus:
        if tipo == OBU_SEQUENCIA:
            tipos.append("seq")
        elif tipo in (OBU_CAB_QUADRO, OBU_QUADRO) and carga:
            b = carga[0]
            if b & 0x80:
                tipos.append("mostra")
            elif (b >> 5) & 3 == 0:
                tipos.append("chave" if (b >> 4) & 1 else "chave_oculta")
            else:
                tipos.append("quadro")
        else:
            tipos.append(str(tipo))
    return tipos


# ------------------------------------------------------------ VP9 (1.4)
def quadros_vp9(d):
    """
    Os quadros de um pacote VP9: um so, ou varios num "superquadro" (o libvpx junta o quadro oculto de referencia,
    o "alt-ref", com o quadro exibido seguinte; o indice fica no fim do pacote: um byte 110xxxxx, os tamanhos em
    little-endian e o mesmo byte de novo). None se o indice nao fecha com o pacote.
    """
    if not d:
        return None
    ult = d[-1]
    if ult & 0xE0 == 0xC0:
        n, mag = (ult & 7) + 1, ((ult >> 3) & 3) + 1
        tam_idx = 2 + mag * n
        if len(d) >= tam_idx and d[-tam_idx] == ult:
            ini, fim_dados = len(d) - tam_idx + 1, len(d) - tam_idx
            partes, pos = [], 0
            for k in range(n):
                t = int.from_bytes(d[ini + k * mag:ini + (k + 1) * mag], "little")
                if t <= 0 or pos + t > fim_dados:
                    return None
                partes.append(d[pos:pos + t])
                pos += t
            return partes if pos == fim_dados else None
    return [d]


VP9_SINCRONIA = b"\x49\x83\x42"           # frame_sync_code dos quadros-chave (especificacao do VP9, 6.2)


def tipo_quadro_vp9(q):
    """
    Comeco do cabecalho de um quadro VP9 (uncompressed_header): "chave" (quadro-chave exibido: zera as 8
    referencias e traz tamanho e cores, o "IDR" do VP9), "chave_oculta", "mostra" (show_existing_frame) ou "quadro".
    None se nao parece VP9 (frame_marker errado, ou quadro-chave sem o codigo de sincronia).
    """
    if not q:
        return None
    bits = int.from_bytes(q[:8].ljust(8, b"\x00"), "big")
    pos = [0]

    def ler(n):
        pos[0] += n
        return (bits >> (64 - pos[0])) & ((1 << n) - 1)

    if ler(2) != 2:                          # frame_marker
        return None
    perfil = ler(1) | (ler(1) << 1)
    if perfil == 3 and ler(1):               # reserved_zero
        return None
    if ler(1):                               # show_existing_frame
        return "mostra"
    tipo, mostra = ler(1), ler(1)
    ler(1)                                   # error_resilient_mode
    if tipo == 0:
        p = pos[0]
        sinc = int.from_bytes(q[p // 8:p // 8 + 5].ljust(5, b"\x00"), "big") >> (40 - 24 - p % 8)
        if (sinc & 0xFFFFFF) != int.from_bytes(VP9_SINCRONIA, "big"):
            return None
        return "chave" if mostra else "chave_oculta"
    return "quadro"


def tipos_vp9(d):
    """Resumo de um pacote VP9 para o plano das emendas (a lista dos tipos dos quadros), ou None."""
    partes = quadros_vp9(d)
    if not partes:
        return None
    tipos = [tipo_quadro_vp9(q) for q in partes]
    return None if any(t is None for t in tipos) else tipos


def tipos_mpeg2(d):
    """
    1.5: os cabecalhos no comeco de um pacote MPEG-1/2 (um quadro por pacote, como no MKV e no MPEG-PS remuxado):
    "seq" (sequence header: tamanho, taxa e as matrizes de quantizacao), "gop" ou "gop_fechado" (closed_gop) e o tipo
    do quadro, "I", "P" ou "B". None se o pacote nao comeca num codigo de inicio do MPEG.
    """
    if len(d) < 6 or d[:3] != b"\x00\x00\x01":
        return None
    tipos, i = [], 0
    while True:
        j = d.find(b"\x00\x00\x01", i)
        if j < 0 or j + 4 > len(d):
            break
        c = d[j + 3]
        if c == 0xB3:
            tipos.append("seq")
        elif c == 0xB8 and j + 8 <= len(d):
            # time_code (25 bits), closed_gop, broken_link
            tipos.append("gop_fechado" if (d[j + 7] >> 6) & 1 else "gop")
        elif c == 0x00 and j + 6 <= len(d):
            # temporal_reference (10 bits), picture_coding_type (3 bits): 1 I, 2 P, 3 B
            tipos.append({1: "I", 2: "P", 3: "B"}.get((d[j + 5] >> 3) & 7, "?"))
            break
        i = j + 3
    return tipos or None


def tipos_nal(caminho, pacote, codec, formato=""):
    """
    Tipos das unidades NAL de um pacote de video (H.264/HEVC), lendo o arquivo direto (MKV ou MP4); no AV1, o resumo
    das OBUs (tipos_av1). Devolve a lista de tipos ou None se nao deu para ler com seguranca.
    """
    if pacote.pos is None or pacote.pos < 0 or pacote.tamanho <= 0:
        return None
    try:
        with open(caminho, "rb") as f:
            f.seek(pacote.pos)
            cab = f.read(16)
            candidatos = []
            if "matroska" in formato or "webm" in formato:
                candidatos.append(pacote.pos + _vint_len(cab[0]) + 3)   # SimpleBlock: faixa, tempo, marcas
            candidatos.append(pacote.pos)                                # MP4/MOV: o pacote comeca direto
            for ini in candidatos:
                f.seek(ini)
                d = f.read(pacote.tamanho)
                if codec == "av1":
                    obus = obus_av1(d) if len(d) == pacote.tamanho else None
                    if obus:
                        return tipos_av1(obus)
                    continue
                if codec == "vp9":
                    tipos = tipos_vp9(d) if len(d) == pacote.tamanho else None
                    if tipos:
                        return tipos
                    continue
                if codec in ("mpeg2video", "mpeg1video"):
                    tipos = tipos_mpeg2(d) if len(d) == pacote.tamanho else None
                    if tipos:
                        return tipos
                    continue
                tipos, i = [], 0
                while i + 4 < len(d):
                    n = struct.unpack(">I", d[i:i + 4])[0]
                    if n <= 0 or i + 4 + n > len(d):
                        break
                    h = d[i + 4]
                    tipos.append((h >> 1) & 0x3F if codec == "hevc" else h & 0x1F)
                    i += 4 + n
                if i == len(d) and tipos:
                    return tipos
    except OSError:
        return None
    return None


def eh_idr(tipos, codec):
    if not tipos:
        return False
    if codec == "av1":
        # quadro-chave exibido COM o cabecalho de sequencia no proprio pacote: o decodificador recomeca do zero ali
        # (cabecalho novo + todas as referencias trocadas), como num IDR do H.264
        return "seq" in tipos and "chave" in tipos
    if codec == "vp9":
        # o quadro-chave do VP9 renova as 8 referencias e traz tamanho, perfil e cores: e sempre um recomeco
        return tipos[0] == "chave"
    if codec in ("mpeg2video", "mpeg1video"):
        # quadro I com o cabecalho de sequencia (matrizes de quantizacao) e GOP fechado: nada depois dele usa um
        # quadro de antes. Num GOP aberto (o comum na TV) os quadros B logo depois do I usam o GOP anterior: a copia
        # os tira (eles aparecem antes do I) e o pre-teste confere o resto.
        return "I" in tipos and "seq" in tipos and "gop_fechado" in tipos
    if codec == "hevc":
        return any(t in (19, 20) for t in tipos)          # IDR_W_RADL, IDR_N_LP
    return 5 in tipos


def tem_parametros(tipos, codec):
    """O pacote ja traz os conjuntos de parametros (SPS/PPS; no HEVC tambem o VPS; no AV1 o cabecalho de sequencia)?"""
    if not tipos:
        return False
    if codec == "av1":
        return "seq" in tipos
    if codec == "vp9":
        return tipos[0] == "chave"
    if codec in ("mpeg2video", "mpeg1video"):
        return "seq" in tipos
    if codec == "hevc":
        return 33 in tipos and 34 in tipos
    return 7 in tipos and 8 in tipos


@dataclass
class Quadro:
    """Um quadro do video perto de uma emenda (ordem de exibicao)."""
    pts: int                 # unidades do time_base
    n: int                   # ordem no arquivo (decodificacao)
    chave: bool = False
    iniciais: int = 0        # quadro-chave: quantos quadros vem depois dele no arquivo mas aparecem antes (GOP aberto)
    idr: bool = False
    limpo: bool = True       # quadro-chave: nenhum quadro de antes (no arquivo) aparece depois dele


def quadros_de_pacotes(pk, caminho=None, codec="", formato=""):
    """Lista de Quadro (ordem de exibicao) a partir dos pacotes de video (ordem do arquivo)."""
    seq = [p for p in pk if p.pts is not None]
    res = []
    for i, p in enumerate(seq):
        q = Quadro(pts=p.pts, n=i, chave=p.chave)
        if p.chave:
            n = 0
            for j in range(i + 1, len(seq)):
                if seq[j].chave:
                    break
                if seq[j].pts < p.pts:
                    n += 1
            q.iniciais = n
            q.limpo = not any(x.pts >= p.pts for x in seq[max(0, i - 40):i])
            if caminho:
                q.idr = eh_idr(tipos_nal(caminho, p, codec, formato), codec)
        res.append(q)
    res.sort(key=lambda q: q.pts)
    return res


# ----------------------------------------------------------------- projeto
def versao_tupla(texto):
    """'1.2.1' -> (1, 2, 1); vazio ou estranho -> (0,)."""
    try:
        return tuple(int(x) for x in str(texto).strip().split("."))
    except (TypeError, ValueError):
        return (0,)


def novo_id(prefixo="s"):
    return prefixo + uuid.uuid4().hex[:8]


TRANSICAO_PADRAO = 0.5                  # 1.8: troca suave (s) entre a fonte e a base dentro da mesma cena
IGUALAR_BASE_PADRAO = "cores_nitidez"   # 1.8: no formato da fonte, a base fica parecida com ela (cores e nitidez)


@dataclass
class Fonte:
    """Um arquivo de onde vem cenas (DVD, TV, VHS, outra versao...)."""
    id: str
    caminho: str
    nome: str = ""
    faixa_sinc: int = 0                 # faixa de audio da FONTE usada na sincronia
    faixa_sinc_base: int = None         # faixa de audio da BASE usada na sincronia (None = automatico)
    analise: dict = None                # resultado da analise (EternalFanEdit_sinc.analisar)
    cor: str = ""                       # cor na linha do tempo
    sobrepor: bool = False              # "por cima": onde casa com a base, a imagem desta fonte aparece no lugar
    igualar: bool = True                # imagem igual a da base (mesma proporcao e posicao, medidas pelos quadros):
    #                                     sem pulo nas emendas. False: a proporcao da propria fonte (pixels quadrados)
    qualidade: dict = None              # 1.4: imagem da fonte x base pelo EternalQuality (EternalFanEdit_qualidade):
    #                                     notas, veredito ('melhor' | 'pior' | 'empate'), por que; "aplicado": o papel
    #                                     da fonte (por cima / so completa) ja foi decidido por ela
    sinc: str = "som"                   # 1.6: como a fonte e sincronizada com a base: "som" (pelo audio; se o som for
    #                                     outro, a analise passa sozinha para a imagem) | "imagem" (quadro a quadro)
    transicao: float = TRANSICAO_PADRAO  # 1.8: segundos da troca suave fonte <-> base no meio de uma cena (0 = seca)
    igualar_base: str = IGUALAR_BASE_PADRAO  # 1.8: no formato DESTA fonte, a base (recodificada) fica parecida com ela:
    #                                     "cores_nitidez" | "cores" | "nao" (EternalFanEdit_cores). So filtros comuns
    #                                     de cor e de nitidez, medidos nos quadros iguais: nada inventado
    base_fica: list = field(default_factory=list)  # 1.9: [[q0, q1], ...] quadros da base onde esta fonte NAO entra
    #                                     por cima (escolhido em "Reordenar cenas"): a base fica ali

    def pela_imagem(self):
        """A fonte esta sincronizada pela imagem (escolhido ou porque o som era outro)? O som fica o da base."""
        return bool(self.analise and self.analise.get("sinc") == "imagem")

    def para_json(self):
        return {"id": self.id, "caminho": self.caminho, "nome": self.nome, "faixa_sinc": self.faixa_sinc,
                "faixa_sinc_base": self.faixa_sinc_base, "analise": self.analise, "cor": self.cor,
                "sobrepor": self.sobrepor, "igualar": self.igualar, "qualidade": self.qualidade,
                "sinc": self.sinc, "transicao": self.transicao, "igualar_base": self.igualar_base,
                "base_fica": [list(map(int, x)) for x in (self.base_fica or [])]}

    @staticmethod
    def de_json(d):
        return Fonte(id=d["id"], caminho=d["caminho"], nome=d.get("nome", ""), faixa_sinc=d.get("faixa_sinc", 0),
                     faixa_sinc_base=d.get("faixa_sinc_base"), analise=d.get("analise"), cor=d.get("cor", ""),
                     sobrepor=bool(d.get("sobrepor", False)), igualar=bool(d.get("igualar", True)),
                     qualidade=d.get("qualidade"), sinc=d.get("sinc") or "som",
                     transicao=float(d.get("transicao", TRANSICAO_PADRAO)),
                     igualar_base=d.get("igualar_base") or IGUALAR_BASE_PADRAO,
                     base_fica=[[int(a), int(b)] for a, b in (d.get("base_fica") or [])])


@dataclass
class Segmento:
    """
    Um pedaco da linha do tempo da saida.
      base:  ini/fim = quadros da base (fim exclusivo, ordem de exibicao).
      fonte: ini/fim = tempo da fonte (s); a cena e esticada pela velocidade (r) para a velocidade da base.
    """
    tipo: str
    ini: float
    fim: float
    fonte: str = "base"
    nome: str = ""
    id: str = field(default_factory=novo_id)
    enquadramento: dict = None          # None = o da analise da fonte (automatico)
    audio: dict = None                  # {id_faixa_saida: {"fonte": id, "faixa": pos, "ganho_db": x} | {"silencio": 1}}
    velocidade: float = None            # r = tempo_saida / tempo_fonte (None = o da analise)
    tom: str = "fita"                   # correcao de velocidade do som: "fita" (tom natural) | "tempo" (mantem o tom)
    entrelacamento: str = "auto"        # auto | progressivo | ivtc | desentrelacar
    legenda: str = ""                   # .srt opcional (no tempo da fonte) para as falas da cena
    cena: str = ""                      # id da cena encontrada na analise (se veio dela)
    substitui: list = None              # [q0, q1]: quadros da base que esta cena substitui (versao diferente)
    sobreposicao: str = ""              # id da fonte "por cima" que criou este pedaco (refeito sozinho)
    aspecto: dict = None                # proporcao medida NESTA cena (EternalFanEdit_aspecto.Aspecto), se pedida
    reverso: bool = False               # 1.7: a cena toca a fonte de TRAS PARA FRENTE: o primeiro quadro e o de `fim`
    #                                     e o ultimo o de `ini` (ini < fim sempre; a velocidade continua positiva)
    editada: dict = None                # 1.9: pedaco de uma fonte "por cima" mudado em "Reordenar cenas": {"fonte": id,
    #                                     "r": velocidade natural da cena, "encaixe": "esticar" | "normal"}. Fica como
    #                                     esta (nao e refeito pela analise) ate "Voltar ao da analise"
    mistura: dict = None                # 1.8: troca suave com o que fica por baixo: {"ini": quadros, "fim": quadros}
    #                                     (rampa no comeco/fim do pedaco; "desde"/"n": pedaco recortado de um maior;
    #                                     "fonte"/"t": o que fica por baixo vem de uma fonte a partir do tempo t, em vez
    #                                     dos quadros da base que o pedaco substitui)

    def por_cima(self):
        """1.9: pedaco de uma fonte "por cima" (o que a analise pos ou o mesmo mudado em "Reordenar cenas"): ocupa os
        quadros da base que cobre (substitui) e, numa fonte pela imagem, toca o som da base."""
        return self.tipo == "fonte" and bool(self.sobreposicao or self.editada) and bool(self.substitui)

    def para_json(self):
        d = asdict(self)
        return {k: v for k, v in d.items() if v not in (None, "") or k in ("tipo", "ini", "fim")}

    @staticmethod
    def de_json(d):
        s = Segmento(tipo=d["tipo"], ini=d["ini"], fim=d["fim"])
        for k, v in d.items():
            if hasattr(s, k):
                setattr(s, k, v)
        if s.tipo == "base":
            s.ini, s.fim = int(s.ini), int(s.fim)
        return s


@dataclass
class FaixaSaida:
    """Uma faixa de audio ou legenda do arquivo final."""
    id: str
    tipo: str                           # "audio" | "subtitle"
    base_pos: int = None                # posicao da faixa na base (dentro do tipo); None = faixa nova
    titulo: str = ""
    idioma: str = ""
    manter: bool = True
    padrao: bool = False
    forcada: bool = False

    def para_json(self):
        return asdict(self)

    @staticmethod
    def de_json(d):
        return FaixaSaida(**{k: v for k, v in d.items() if k in FaixaSaida.__dataclass_fields__})


class Projeto:
    """Base + fontes + linha do tempo (lista de segmentos) + faixas da saida."""

    def __init__(self):
        self.caminho = None              # arquivo .efe
        self.base = None                 # caminho do arquivo base
        self.filme = None                # Filme da base (sondado)
        self.fontes = []                 # [Fonte]
        self.linha = []                  # [Segmento] na ordem da saida
        self.faixas = []                 # [FaixaSaida]
        self.opcoes = {"crf": 14, "preset": "slow", "capitulos_cenas": False, "titulo": "",
                       "conferencia": "emendas"}
        self.alterado = False

    # -- base e fontes
    def definir_base(self, caminho, filme):
        self.base = caminho
        self.filme = filme
        v = filme.video
        if v is None:
            raise ErroFanEdit(_t("O arquivo base não tem vídeo."))
        n = quadros_totais(filme)
        self.linha = [Segmento(tipo="base", ini=0, fim=n)]
        self.faixas = faixas_padrao(filme)
        self.alterado = True

    def fonte(self, fid):
        return next((f for f in self.fontes if f.id == fid), None)

    def adicionar_fonte(self, caminho, por_cima=True):
        """
        Fonte nova. Por padrao ela fica POR CIMA da base (como a faixa de cima num editor de video): depois da
        analise, onde ela casa com a base, a imagem e o som dela substituem os da base. Desliga-se por fonte.
        """
        cores = ["#c9772e", "#8e5bd6", "#2fa37a", "#c94f6d", "#3f8fd2", "#b5a12a"]
        f = Fonte(id=novo_id("f"), caminho=caminho, nome=os.path.splitext(os.path.basename(caminho))[0],
                  cor=cores[len(self.fontes) % len(cores)], sobrepor=bool(por_cima))
        self.fontes.append(f)
        self.alterado = True
        return f

    # -- linha do tempo
    def fps(self):
        return self.filme.video.fps if self.filme and self.filme.video else Fraction(24000, 1001)

    def quadros_segmento(self, s):
        """Quantos quadros o segmento ocupa na saida."""
        if s.tipo == "base":
            return max(0, int(s.fim) - int(s.ini))
        r = velocidade_segmento(self, s)
        return max(1, int(round(float((frac(s.fim) - frac(s.ini)) * frac(r) * self.fps()))))

    def posicoes(self):
        """[(segmento, quadro_inicial_na_saida, quadros)] na ordem."""
        res, q = [], 0
        for s in self.linha:
            n = self.quadros_segmento(s)
            res.append((s, q, n))
            q += n
        return res

    def total_quadros(self):
        return sum(self.quadros_segmento(s) for s in self.linha)

    def duracao(self):
        return float(Fraction(self.total_quadros()) / self.fps())

    def segmento_em(self, quadro):
        """(indice, segmento, quadro_inicial) do segmento que mostra o quadro da saida."""
        q = 0
        for i, s in enumerate(self.linha):
            n = self.quadros_segmento(s)
            if quadro < q + n:
                return i, s, q
            q += n
        if self.linha:
            s = self.linha[-1]
            return len(self.linha) - 1, s, q - self.quadros_segmento(s)
        return None, None, 0

    def tempo_base(self, quadro):
        """Tempo (s) da base de um quadro da base (indice de exibicao)."""
        v = self.filme.video
        t0 = Fraction(0) if v.inicio is None else frac(v.inicio)
        return t0 + Fraction(int(quadro)) / v.fps

    def quadro_base(self, t):
        v = self.filme.video
        t0 = Fraction(0) if v.inicio is None else frac(v.inicio)
        return int(round(float((frac(t) - t0) * v.fps)))

    def dividir_base(self, quadro_base):
        """Divide o segmento da base que contem o quadro (da base). Devolve o indice do segundo pedaco ou None."""
        for i, s in enumerate(self.linha):
            if s.tipo == "base" and s.ini < quadro_base < s.fim:
                novo = Segmento(tipo="base", ini=int(quadro_base), fim=int(s.fim))
                s.fim = int(quadro_base)
                self.linha.insert(i + 1, novo)
                self.alterado = True
                return i + 1
            if s.tipo == "base" and quadro_base == s.ini:
                return i
            if s.tipo == "base" and quadro_base == s.fim:
                return i + 1
        return None

    def inserir_cena(self, quadro_base, fonte_id, ini, fim, nome="", cena=""):
        """Insere uma cena da fonte logo ANTES do quadro da base (o que a base mostra continua depois dela)."""
        pos = self.dividir_base(quadro_base)
        if pos is None:
            # o ponto nao esta num pedaco da base (fica dentro de outra cena): no comeco da base, antes de tudo;
            # senao, no fim
            pos = 0 if int(quadro_base) <= 0 else len(self.linha)
        s = Segmento(tipo="fonte", ini=float(ini), fim=float(fim), fonte=fonte_id, nome=nome, cena=cena)
        self.linha.insert(pos, s)
        self.alterado = True
        return s

    def substituir_trecho(self, q0, q1, fonte_id, ini, fim, nome="", cena=""):
        """Troca os quadros [q0, q1) da base pela cena da fonte (versao alternativa de uma cena)."""
        self.dividir_base(q0)
        self.dividir_base(q1)
        pos = None
        for i, s in enumerate(list(self.linha)):
            if s.tipo == "base" and s.ini >= q0 and s.fim <= q1:
                if pos is None:
                    pos = self.linha.index(s)
                self.linha.remove(s)
        if pos is None:
            # 1.4.1: nada da base nesse intervalo (ja trocado por outra cena ou por uma fonte "por cima"). Antes a
            # cena ia para o FIM do filme sem tirar nada: o filme crescia e o trecho saia repetido.
            self.juntar_vizinhos()
            return None
        s = Segmento(tipo="fonte", ini=float(ini), fim=float(fim), fonte=fonte_id, nome=nome, cena=cena,
                     substitui=[int(q0), int(q1)])
        self.linha.insert(pos, s)
        self.juntar_vizinhos()
        self.alterado = True
        return s

    def remover_trecho_base(self, q0, q1):
        """Tira os quadros [q0, q1) da base da linha do tempo (corte de fan edit)."""
        self.dividir_base(q0)
        self.dividir_base(q1)
        self.linha = [s for s in self.linha if not (s.tipo == "base" and s.ini >= q0 and s.fim <= q1)]
        self.juntar_vizinhos()
        self.alterado = True

    def cortar_saida(self, a, b):
        """
        1.4.2: tira do filme os quadros [a, b) da SAIDA, seja la o que estiver neles: pedacos da base e tambem
        cenas inseridas (cena extra, versao diferente, parte a mais). Uma cena cortada no meio vira duas; cortada
        numa ponta, fica mais curta. As fontes "por cima" saem antes e sao refeitas depois (elas so cobrem a base, e
        cada pedaco delas ocupa exatamente os quadros da base que cobre, entao as posicoes sao as mesmas).
        Devolve quantos quadros sairam.
        """
        a, b = int(min(a, b)), int(max(a, b))
        if b <= a:
            return 0
        tinha = any(s.sobreposicao for s in self.linha)
        if tinha:
            for fo in self.fontes:
                self.tirar_sobreposicao(fo.id)
        antes = self.total_quadros()
        try:
            cortes_base, nova = [], []
            for s, q0, n in self.posicoes():
                i0, i1 = max(a, q0), min(b, q0 + n)
                if i1 <= i0:
                    nova.append(s)
                    continue
                if s.tipo == "base":
                    cortes_base.append((int(s.ini) + i0 - q0, int(s.ini) + i1 - q0))
                    nova.append(s)
                    continue
                # cena da fonte: o tempo da fonte que cada quadro da saida mostra
                passo = (frac(s.fim) - frac(s.ini)) / n
                pedacos = []
                if i0 > q0:
                    pedacos.append((frac(s.ini), frac(s.ini) + passo * (i0 - q0)))
                if i1 < q0 + n:
                    pedacos.append((frac(s.ini) + passo * (i1 - q0), frac(s.fim)))
                for k, (x, y) in enumerate(pedacos):
                    novo = dataclasses.replace(s, ini=float(x), fim=float(y), id=novo_id() if k else s.id,
                                               substitui=None,
                                               nome=s.nome if len(pedacos) == 1 else "%s (%d)" % (s.nome, k + 1))
                    nova.append(novo)
            self.linha = nova
            for x0, x1 in cortes_base:
                self.remover_trecho_base(x0, x1)
            self.juntar_vizinhos()
        finally:
            if tinha:
                self.refazer_sobreposicoes()
        self.alterado = True
        return antes - self.total_quadros()

    def remover_segmento(self, seg):
        """
        Tira um segmento da linha. Uma cena inserida sai e a base volta a ficar continua; uma cena que substituia
        um trecho da base devolve esse trecho.
        """
        if seg in self.linha:
            i = self.linha.index(seg)
            self.linha.remove(seg)
            if seg.tipo == "fonte" and seg.substitui:
                self.linha.insert(i, Segmento(tipo="base", ini=int(seg.substitui[0]), fim=int(seg.substitui[1])))
            self.juntar_vizinhos()
            self.alterado = True

    def ponto_na_base(self, seg):
        """
        Para uma cena inserida ENTRE dois pedacos continuos da base: (antes, depois) = os dois segmentos da base em
        volta, se antes.fim == depois.ini (a cena entra num ponto). Senao (None, None).
        """
        if seg not in self.linha:
            return None, None
        i = self.linha.index(seg)
        antes = self.linha[i - 1] if i > 0 else None
        depois = self.linha[i + 1] if i + 1 < len(self.linha) else None
        if antes is not None and depois is not None and antes.tipo == "base" and depois.tipo == "base" and \
                antes.fim == depois.ini:
            return antes, depois
        return None, None

    def mover_ponto(self, seg, delta):
        """Move o ponto da base onde a cena entra (delta quadros). Devolve True se moveu."""
        antes, depois = self.ponto_na_base(seg)
        if antes is None:
            return False
        novo = antes.fim + int(delta)
        if novo <= antes.ini or novo >= depois.fim:
            return False
        antes.fim = depois.ini = novo
        self.alterado = True
        return True

    # -- desfazer
    def foto(self):
        """Retrato da linha do tempo para desfazer/refazer (com as fontes "por cima" e as de imagem igualada)."""
        return json.dumps({"linha": [s.para_json() for s in self.linha],
                           "sobrepor": [fo.id for fo in self.fontes if fo.sobrepor],
                           "sem_igualar": [fo.id for fo in self.fontes if not fo.igualar]})

    def restaurar(self, foto):
        d = json.loads(foto)
        if isinstance(d, list):                        # retrato antigo: so a linha
            d = {"linha": d}
        self.linha = [Segmento.de_json(x) for x in d["linha"]]
        if "sobrepor" in d:
            for fo in self.fontes:
                fo.sobrepor = fo.id in d["sobrepor"]
        if "sem_igualar" in d:
            for fo in self.fontes:
                fo.igualar = fo.id not in d["sem_igualar"]
        self.alterado = True

    def juntar_vizinhos(self):
        """Junta pedacos seguidos da base (fim de um = inicio do outro) e tira pedacos vazios."""
        nova = []
        for s in self.linha:
            if s.tipo == "base" and s.fim <= s.ini:
                continue
            if nova and s.tipo == "base" and nova[-1].tipo == "base" and nova[-1].fim == s.ini:
                nova[-1].fim = s.fim
                continue
            nova.append(s)
        self.linha = nova

    # -- fontes "por cima" (prioridade sobre a base)
    def sobrepoe(self, fonte_id):
        return any(s.sobreposicao == fonte_id for s in self.linha)

    def tirar_sobreposicao(self, fonte_id):
        """Tira os pedacos que a fonte "por cima" colocou; a base volta a aparecer ali."""
        for s in [s for s in self.linha if s.sobreposicao == fonte_id]:
            self.remover_segmento(s)

    def aplicar_sobreposicao(self, fonte_id):
        """
        A fonte fica POR CIMA da base: em todo trecho onde ela casa com a base (pela analise), a imagem (e o som)
        da fonte aparecem no lugar da base. So troca o que ainda e base na linha do tempo (cenas inseridas e cortes
        ficam como estao). A duracao da saida nao muda: cada pedaco da fonte ocupa exatamente os quadros da base
        que ele cobre. Devolve quantos pedacos foram trocados.
        """
        fo = self.fonte(fonte_id)
        an = (fo.analise or {}) if fo else {}
        if not an.get("trechos"):
            return 0
        r = float(an.get("velocidade") or 1.0)
        # o deslocamento dos trechos foi medido pelo SOM. A imagem entra pelo deslocamento da imagem (o som da
        # fonte pode estar fora da imagem dela: av_desloc); o som da cena e lido em ini + av_desloc (plano_audio),
        # ou seja, de novo exatamente onde o som casa com a base. Os dois emendam na base sem pulo.
        av = float(an.get("av_desloc") or 0.0)
        dur_fonte = float(an.get("fonte_duracao") or 0.0)
        n_base = quadros_totais(self.filme)
        n = 0
        for b0, b1, desloc, rt in trechos_na_base(an["trechos"], an.get("cenas"), r, an.get("fonte_duracao"),
                                                  com_velocidade=True):
            q0 = max(0, self.quadro_base(b0))
            q1 = min(n_base, self.quadro_base(b1))

            # 1.6: um trecho achado pela imagem pode ter a velocidade dele (a edicao da base acelerou a cena)
            def tempo_fonte(q, desloc=desloc, rt=rt):
                return (float(self.tempo_base(q)) - desloc) / rt - av
            # 1.4.1: os pedacos da base sao lidos de novo a cada trecho (e nao uma vez so, antes de trocar
            # nada). Dois trechos da analise podem cobrir o mesmo pedaco da base (as janelas de 8 s passam do
            # ponto, sobretudo em volta de uma versao diferente): o segundo so pega o que ainda e base. Antes ele
            # trocava de novo o que o primeiro ja tinha trocado e o filme ficava mais longo, com trechos repetidos.
            livres = [(max(q0, int(s.ini)), min(q1, int(s.fim))) for s in self.linha if s.tipo == "base"]
            # 1.9: onde o usuario mandou a base ficar ("Reordenar cenas"), a fonte nao entra
            livres = tirar_intervalos(livres, fo.base_fica or [])
            for a, b in livres:
                # a imagem (e o som, que vem av depois) tem de existir na fonte: as pontas que caem fora ficam na
                # base
                def fora(q):
                    t = tempo_fonte(q)
                    return t < 0.0 or (dur_fonte and t > dur_fonte)
                while a < b and fora(a):
                    a += 1
                while b > a and fora(b):
                    b -= 1
                if b - a < 2:
                    continue
                if rt < 0:
                    # 1.7: de tras para frente: a cena vai do tempo de b (o mais cedo) ao de a; comeca pelo de a
                    ini, fim = tempo_fonte(b), tempo_fonte(a)
                else:
                    ini, fim = tempo_fonte(a), tempo_fonte(b)
                seg = self.substituir_trecho(a, b, fonte_id, ini, fim, nome=_t("%s (por cima)") % fo.nome)
                if seg is None:
                    continue
                seg.sobreposicao = fonte_id
                if rt < 0:
                    seg.reverso = True
                    seg.velocidade = -rt
                elif rt != r:
                    seg.velocidade = rt
                n += 1
        return n

    def refazer_sobreposicoes(self):
        """Refaz as fontes "por cima" na ordem das fontes: a Fonte 1 tem prioridade sobre a 2, que tem sobre a base."""
        ativas = [fo for fo in self.fontes if fo.sobrepor]
        for fo in self.fontes:
            self.tirar_sobreposicao(fo.id)
        self.sem_base_repetida()
        for fo in ativas:
            self.aplicar_sobreposicao(fo.id)
        self.marcar_transicoes()
        self.alterado = True

    def marcar_transicoes(self):
        """
        1.8: onde um pedaco "por cima" de uma fonte sincronizada pela imagem encosta num pedaco da BASE dentro da mesma
        cena (sem corte nem tela lisa na base ali), a troca de qualidade nao e seca: nos primeiros/ultimos quadros do
        pedaco a imagem da fonte se mistura aos poucos com a da base (Segmento.mistura). Nos cortes de cena a troca
        continua seca (ali a imagem ja muda toda). Precisa da analise da 1.8 ("cortes_base"). Devolve quantas trocas.
        """
        n_trocas = 0
        fps = self.fps() if self.filme is not None else None
        for i, s in enumerate(self.linha):
            if s.tipo != "fonte" or not s.sobreposicao or not s.substitui:
                continue
            s.mistura = None
            fo = self.fonte(s.fonte)
            an = (fo.analise or {}) if fo else {}
            if fo is None or not fo.pela_imagem() or "cortes_base" not in an or not fps:
                continue
            k = int(round(float(getattr(fo, "transicao", TRANSICAO_PADRAO) or 0) * float(fps)))
            n = int(s.substitui[1]) - int(s.substitui[0])
            if k <= 0 or n < 4:
                continue
            cortes = set(an.get("cortes_base") or [])
            lisos = an.get("lisos_base") or []

            def liso(q):
                return any(a <= q < b for a, b in lisos)

            def mesma_cena(q):
                """A troca entre os quadros q-1 e q da base fica no meio de uma cena (nem corte nem tela lisa)."""
                return q > 0 and q not in cortes and not liso(q - 1) and not liso(q)
            ant = self.linha[i - 1] if i > 0 else None
            prox = self.linha[i + 1] if i + 1 < len(self.linha) else None
            a, b = int(s.substitui[0]), int(s.substitui[1])
            k_ini = k if (ant is not None and ant.tipo == "base" and int(ant.fim) == a and mesma_cena(a)) else 0
            k_fim = k if (prox is not None and prox.tipo == "base" and int(prox.ini) == b and mesma_cena(b)) else 0
            if k_ini and k_fim and k_ini + k_fim > n:
                k_ini = k_fim = n // 2
            else:
                k_ini, k_fim = min(k_ini, n // 2), min(k_fim, n // 2)
            if k_ini or k_fim:
                s.mistura = {"ini": k_ini, "fim": k_fim}
                n_trocas += bool(k_ini) + bool(k_fim)
        return n_trocas

    def sem_base_repetida(self):
        """
        Cada quadro da base aparece uma vez so na linha do tempo (1.4.1). Conserta projetos montados pela 1.4, em
        que a fonte "por cima" podia trocar duas vezes o mesmo pedaco: ao tirar as fontes por cima, esse pedaco
        voltava em dobro. Fica a primeira vez que o quadro aparece. Devolve quantos quadros repetidos sairam.
        """
        vistos, nova, tirados = [], [], 0
        for s in self.linha:
            if s.tipo != "base":
                nova.append(s)
                continue
            pedacos = [(int(s.ini), int(s.fim))]
            for a, b in vistos:
                resto = []
                for x, y in pedacos:
                    if b <= x or a >= y:
                        resto.append((x, y))
                        continue
                    if x < a:
                        resto.append((x, a))
                    if b < y:
                        resto.append((b, y))
                pedacos = resto
            tirados += (int(s.fim) - int(s.ini)) - sum(y - x for x, y in pedacos)
            for x, y in pedacos:
                if y > x:
                    nova.append(Segmento(tipo="base", ini=x, fim=y) if (x, y) != (int(s.ini), int(s.fim)) else s)
                    vistos.append((x, y))
        if tirados:
            self.linha = nova
            self.juntar_vizinhos()
            self.alterado = True
        return tirados

    def aplicar_cena(self, fonte_id, c, marcada, nome=""):
        """
        Poe (marcada=True) ou tira uma cena encontrada pela analise: 'extra' entra num ponto da base; 'diferente'
        troca um trecho da base pela versao da fonte. As fontes "por cima" saem antes e voltam depois (elas so
        cobrem o que e base). Devolve o segmento posto (ou None).
        """
        tinha = any(s.sobreposicao for s in self.linha)
        if tinha:
            for fo in self.fontes:
                self.tirar_sobreposicao(fo.id)
        novo = None
        try:
            existente = next((s for s in self.linha if s.cena == c["id"] and s.fonte == fonte_id), None)
            if marcada and existente is None:
                if c["tipo"] == "extra":
                    novo = self.inserir_cena(c["base_quadro"], fonte_id, c["fonte_ini"], c["fonte_fim"], nome=nome,
                                             cena=c["id"])
                else:
                    novo = self.substituir_trecho(c["base_quadro"], c.get("base_quadro_fim", c["base_quadro"]),
                                                  fonte_id, c["fonte_ini"], c["fonte_fim"], nome=nome, cena=c["id"])
            elif not marcada and existente is not None:
                self.remover_segmento(existente)
        finally:
            if tinha:
                self.refazer_sobreposicoes()
        return novo

    def segmentos_fonte(self, fonte_id=None):
        return [s for s in self.linha if s.tipo == "fonte" and (fonte_id is None or s.fonte == fonte_id)]

    def emendas(self):
        """[(quadro_da_saida, segmento_antes, segmento_depois)] onde a linha do tempo troca de pedaco."""
        res = []
        pos = self.posicoes()
        for (a, qa, na), (b, qb, nb) in zip(pos, pos[1:]):
            continua = a.tipo == "base" and b.tipo == "base" and a.fim == b.ini
            if not continua:
                res.append((qb, a, b))
        return res

    # -- arquivo do projeto
    def para_json(self):
        return {"eternalfanedit": 1, "versao": VERSAO_NUCLEO, "base": self.base,
                "fontes": [f.para_json() for f in self.fontes], "linha": [s.para_json() for s in self.linha],
                "faixas": [x.para_json() for x in self.faixas], "opcoes": dict(self.opcoes)}

    def salvar(self, caminho):
        dados = self.para_json()
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
        os.replace(tmp, caminho)
        self.caminho = caminho
        self.alterado = False

    @staticmethod
    def abrir(caminho, ferr):
        with open(caminho, "r", encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict) or "eternalfanedit" not in d:
            raise ErroFanEdit(_t("Este arquivo não é um projeto do EternalFanEdit."))
        p = Projeto()
        p.caminho = caminho
        p.base = d.get("base")
        if p.base and os.path.isfile(p.base):
            p.filme = sondar(p.base, ferr)
        p.fontes = [Fonte.de_json(x) for x in d.get("fontes", [])]
        p.linha = [Segmento.de_json(x) for x in d.get("linha", [])]
        p.faixas = [FaixaSaida.de_json(x) for x in d.get("faixas", [])]
        p.opcoes.update(d.get("opcoes") or {})
        # ate a 1.2 a fonte so ficava por cima se a pessoa ligasse; desde a 1.2.1 e o padrao. Num projeto antigo, a
        # fonte que ja tem cenas escolhidas na linha do tempo continua como estava (so as cenas); as outras ficam
        # por cima, como uma fonte nova.
        mudou = False
        if versao_tupla(d.get("versao")) < (1, 2, 1):
            padrao = [fo for fo in p.fontes if not fo.sobrepor and not any(s.fonte == fo.id for s in p.linha)]
            for fo in padrao:
                fo.sobrepor = True
            if p.filme is not None and any(fo.analise for fo in padrao):
                p.refazer_sobreposicoes()
                mudou = any(s.sobreposicao for s in p.linha)
        p.alterado = mudou
        return p


def medir_video(ferr, filme, cancelar=None):
    """
    Horario exato do primeiro quadro e numero de quadros do video (lendo so os pacotes do comeco e do fim do
    arquivo). Guarda em filme.t0_video e filme.n_quadros.
    """
    v = filme.video
    if v is None:
        return
    pk = ler_pacotes(ferr, filme.caminho, None, 3.0, v.idx, cancelar=cancelar).get(v.idx, [])
    pts = [p.pts for p in pk if p.pts is not None]
    if pts:
        filme.t0_video = float(Fraction(min(pts)) * v.tb)
        v.inicio = filme.t0_video
    fim = max(0.0, float(filme.fim()) - 8.0)
    pk = ler_pacotes(ferr, filme.caminho, fim, None, v.idx, cancelar=cancelar).get(v.idx, [])
    pts = [p.pts for p in pk if p.pts is not None]
    if pts and v.fps:
        t_ult = Fraction(max(pts)) * v.tb
        t0 = frac(filme.t0_video or 0.0)
        filme.n_quadros = int(round(float((t_ult - t0) * v.fps))) + 1


def quadros_totais(filme):
    """Numero de quadros do video da base (medido; senao pela duracao e fps)."""
    if filme.n_quadros:
        return filme.n_quadros
    v = filme.video
    dur = v.duracao or filme.duracao
    t0 = v.inicio or 0.0
    if v.duracao is None:
        dur = (filme.duracao or 0.0) - (t0 - (filme.inicio or 0.0))
    return max(1, int(round(float(dur) * float(v.fps))))


def faixas_padrao(filme):
    """As faixas de audio e legenda da base, na mesma ordem e com as mesmas marcas."""
    res = []
    for f in filme.audios:
        res.append(FaixaSaida(id="a%d" % f.pos, tipo="audio", base_pos=f.pos, titulo=f.titulo, idioma=f.idioma,
                              manter=True, padrao=bool(f.disposicao.get("default")),
                              forcada=bool(f.disposicao.get("forced"))))
    for f in filme.legendas:
        res.append(FaixaSaida(id="s%d" % f.pos, tipo="subtitle", base_pos=f.pos, titulo=f.titulo, idioma=f.idioma,
                              manter=True, padrao=bool(f.disposicao.get("default")),
                              forcada=bool(f.disposicao.get("forced"))))
    if res and not any(x.padrao for x in res if x.tipo == "audio"):
        for x in res:
            if x.tipo == "audio":
                x.padrao = True
                break
    return res


def trechos_na_base(trechos, cenas, r, dur_fonte=None, com_velocidade=False):
    """
    Os trechos casados de uma fonte na linha do tempo da BASE: [(b0, b1, desloc)] em segundos (base = r * fonte +
    desloc). Os trechos da analise sao medidos em janelas de 8 s (podem passar do ponto ou parar antes dele); as
    bordas certas sao as das cenas (conferidas no quadro): o trecho de antes de uma cena acaba exatamente onde ela
    entra e o de depois comeca exatamente onde ela acaba. Nunca antes do comeco nem depois do fim da fonte.
    1.6: um trecho pode ter a velocidade dele ("r", da analise pela imagem); com_velocidade=True devolve
    [(b0, b1, desloc, r_do_trecho)]. 1.7: r negativo = a fonte de tras para frente (base = r * fonte + desloc do
    mesmo jeito; base_ini casa com fonte_fim).
    """
    r_geral = r
    perto = 12.0                                          # ate onde uma borda de trecho e "a mesma" da cena
    res = []
    for t in trechos or []:
        r = float(t.get("r") or r_geral)
        b0 = float(t["base_ini"])
        b1 = b0 + (float(t["fonte_fim"]) - float(t["fonte_ini"])) * abs(r)
        if r < 0:
            # ao contrario: o tempo da fonte cai ao longo do trecho; nunca abaixo de 0 nem acima da duracao
            d = float(t["desloc"])
            b1 = min(b1, d)                               # fonte = (base - d) / r >= 0
            if dur_fonte:
                b0 = max(b0, d + r * float(dur_fonte))    # fonte <= duracao
            if b1 - b0 > 0.04:
                res.append((b0, b1, d, r) if com_velocidade else (b0, b1, d))
            continue
        b0 = max(b0, float(t["base_ini"]) - float(t["fonte_ini"]) * r)
        if dur_fonte:
            b1 = min(b1, float(t["base_ini"]) + (float(dur_fonte) - float(t["fonte_ini"])) * r)
        for c in cenas or []:
            fim_c = c["base_t"] if c["tipo"] == "extra" else c.get("base_t_fim", c["base_t"])
            if abs(t["desloc"] - c.get("d1_s", 1e9)) < 0.05 and abs(c["base_t"] - b1) < perto and \
                    c["base_t"] > b0:
                b1 = c["base_t"]                          # o trecho de ANTES da cena
            if abs(t["desloc"] - c.get("d2_s", 1e9)) < 0.05 and abs(fim_c - b0) < perto and fim_c < b1:
                b0 = fim_c                                # o trecho de DEPOIS da cena
        if b1 - b0 > 0.04:
            res.append((b0, b1, float(t["desloc"]), r) if com_velocidade else (b0, b1, float(t["desloc"])))
    return res


def pedaco_da_fonte(s, d0, d1, r):
    """
    1.7: o pedaco da fonte (ini, fim) que aparece entre d0 e d1 segundos (tempo da SAIDA) depois do comeco da cena
    `s` (velocidade r). Para frente: a partir de s.ini; de tras para frente (s.reverso): a partir de s.fim, voltando.
    """
    if getattr(s, "reverso", False):
        return float(s.fim) - d1 / r, float(s.fim) - d0 / r
    return float(s.ini) + d0 / r, float(s.ini) + d1 / r


def velocidade_segmento(projeto, s):
    """r = tempo_saida / tempo_fonte para um segmento da fonte (1.0 = mesma velocidade)."""
    if s.tipo == "base":
        return 1.0
    if s.velocidade:
        return float(s.velocidade)
    f = projeto.fonte(s.fonte)
    if f is not None and f.analise and f.analise.get("velocidade"):
        return float(f.analise["velocidade"])
    return 1.0


def pedacos_da_base(projeto):
    """
    Os pedacos da saida que seguem o TEMPO da base: [(quadro_ini_base, quadro_fim_base, q0_saida)]. Sao os pedacos
    da base e tambem os de uma fonte "por cima" (ela ocupa exatamente os quadros da base que cobre, no mesmo tempo:
    legendas, capitulos e as faixas das fontes continuam no lugar). Uma versao diferente (cena que substitui) nao
    entra: o conteudo e outro.
    """
    res = []
    for s, q0, n in projeto.posicoes():
        if s.tipo == "base":
            res.append((int(s.ini), int(s.fim), q0))
        elif (s.sobreposicao or s.editada) and s.substitui:
            # 1.9: um pedaco reordenado continua ocupando os quadros da base que cobre
            res.append((int(s.substitui[0]), int(s.substitui[1]), q0))
    return res


def tirar_intervalos(pedacos, tirar):
    """[(a, b)] menos os intervalos [x, y) de `tirar` (o que sobra de cada pedaco, em ordem)."""
    res = []
    for a, b in pedacos:
        partes = [(int(a), int(b))]
        for x, y in tirar:
            x, y = int(x), int(y)
            nova = []
            for c, d in partes:
                if y <= c or x >= d:
                    nova.append((c, d))
                    continue
                if c < x:
                    nova.append((c, x))
                if y < d:
                    nova.append((y, d))
            partes = nova
        res.extend(p for p in partes if p[1] > p[0])
    return res


def quadro_saida_da_base(projeto, qb):
    """O quadro da saida que mostra o quadro qb da base (pela base ou por uma fonte por cima), ou None."""
    for i0, i1, q0 in pedacos_da_base(projeto):
        if i0 <= qb < i1:
            return q0 + (qb - i0)
    for i0, i1, q0 in pedacos_da_base(projeto):          # o fim exato de um pedaco (o quadro logo depois)
        if qb == i1:
            return q0 + (i1 - i0)
    return None


def versoes_na_saida(projeto, fonte_id, c):
    """
    1.4.1: as duas versoes de uma cena 'diferente', cada uma na linha do tempo em que ela entra no filme.
    Devolve (projeto_base, (q0, q1)), (projeto_fonte, (q0, q1)): copias do projeto, uma com a versao da base e outra
    com a da fonte, e os quadros da SAIDA que cada versao ocupa nela. O projeto original nao muda.
    """
    import copy
    pa, pb = copy.deepcopy(projeto), copy.deepcopy(projeto)
    pa.aplicar_cena(fonte_id, c, False)
    s = pb.aplicar_cena(fonte_id, c, True, nome=_t("Versão da fonte"))
    if s is None:
        s = next((x for x in pb.linha if x.cena == c["id"] and x.fonte == fonte_id), None)
    if s is None:
        raise ErroFanEdit(_t("Não consegui pôr a versão da fonte na linha do tempo para comparar."))
    qb0 = next(q for x, q, n in pb.posicoes() if x is s)
    fb = (qb0, qb0 + pb.quadros_segmento(s))
    a, b = int(c["base_quadro"]), int(c.get("base_quadro_fim", c["base_quadro"]))
    qa0, qa1 = quadro_saida_da_base(pa, a), quadro_saida_da_base(pa, b)
    if qa0 is None or qa1 is None or qa1 < qa0:
        raise ErroFanEdit(_t("Esse trecho da base não está no filme (foi cortado?)."))
    return (pa, (qa0, qa1)), (pb, fb)


def mapear_tempo_base(projeto, t_base):
    """
    Tempo da base -> tempo da saida (None se aquele ponto da base nao esta na saida). Usado por legendas e
    capitulos.
    """
    fps = projeto.fps()
    t = frac(t_base)
    pedacos = pedacos_da_base(projeto)
    for i0, i1, q0 in pedacos:
        a, b = projeto.tempo_base(i0), projeto.tempo_base(i1)
        if a <= t < b:
            return Fraction(q0) / fps + (t - a)
    # o fim exato da base (onde entra uma parte a mais do fim, 1.4): o fim do pedaco que mostra o ultimo quadro
    n = quadros_totais(projeto.filme) if projeto.filme is not None else 0
    for i0, i1, q0 in pedacos:
        if i1 == n and abs(t - projeto.tempo_base(n)) < Fraction(1, 2) / fps:
            return Fraction(q0 + i1 - i0) / fps
    return None


# ----------------------------------------------------------------- cache
def chave_arquivo(caminho, *extra):
    try:
        st = os.stat(caminho)
        base = "%s|%d|%d" % (os.path.abspath(caminho), st.st_size, int(st.st_mtime))
    except OSError:
        base = os.path.abspath(caminho)
    return hashlib.sha1(("|".join([base] + [str(x) for x in extra])).encode("utf-8")).hexdigest()[:20]


def limpar_cache():
    n = 0
    if CACHE_DIR.is_dir():
        for p in CACHE_DIR.glob("*"):
            try:
                n += p.stat().st_size
                p.unlink()
            except OSError:
                pass
    return n
