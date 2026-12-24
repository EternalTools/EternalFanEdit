# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_sinc.py - CASAR uma fonte com a base e achar as CENAS que so a fonte tem.

Parte do metodo do EternalDub (detectar_atraso.py): o som e reduzido a "forma" (energia em 20 faixas de frequencia,
50 vezes por segundo, sem as variacoes lentas). Musica e efeitos sao iguais nas duas versoes do filme, entao a forma
casa mesmo quando a mixagem e diferente (mono de TV x 5.1 do Blu-ray).

O que e diferente do EternalDub: aqui a fonte pode ter MINUTOS a mais (cenas estendidas), entao cada janela da fonte
(8 s, a cada 2 s) e procurada no filme INTEIRO da base (correlacao cruzada por FFT, com a base preparada uma vez so),
e nao so perto do atraso principal. As janelas que casam formam TRECHOS com o mesmo atraso; o que fica entre dois
trechos e a diferenca entre as versoes:
    atraso cai (a fonte "anda mais" que a base) ......... a fonte tem uma CENA EXTRA ali (o que interessa)
    atraso sobe ......................................... a fonte NAO tem um pedaco da base (a base fica)
    as duas tem material diferente no mesmo lugar ....... cena DIFERENTE (versao alternativa)
O ponto exato de cada troca sai primeiro do som (como as emendas do EternalDub) e depois da IMAGEM: quadros da fonte
e da base sao comparados um a um em volta do ponto, e a cena extra comeca no primeiro quadro que nao existe na base
(precisao de quadro). A velocidade (fonte PAL 25 fps x 23,976) e detectada antes, como no EternalDub.

Tudo aqui so MEDE (audio leve, 8 kHz mono, e quadros pequenos em cinza). Nada e gravado alem do cache.
"""
import os
import time

import numpy as np

import EternalFanEdit_core as core
import EternalFanEdit_aspecto as aspecto
import EternalFanEdit_imagem as imagem
from EternalFanEdit_idioma import VIRGULA, _t

SR = 8000                  # taxa da analise
HOP = 160                  # 20 ms
TAXA = SR / HOP            # 50 pontos por segundo
N_BANDAS = 20

JANELA_S = 8.0             # janela da fonte procurada na base
PASSO_S = 2.0              # passo entre janelas
ALCANCE_LOCAL_S = 3.0      # procura perto do atraso anterior antes de procurar no filme todo
NCC_LOCAL = 0.22           # semelhanca minima (correlacao normalizada) perto do atraso anterior
NCC_GLOBAL = 0.30          # ... e no filme inteiro (muito mais lugares para errar)
Z_GLOBAL = 7.0             # pontuacao minima do pico no filme inteiro
TOL_ATRASO_S = 0.06        # janelas com atrasos ate 60 ms de diferenca contam como o mesmo trecho
MIN_DIFERENCA_S = 0.25     # diferencas menores entre versoes sao ignoradas (arredondamentos)
MIN_PONTA_S = 1.0          # 1.4: a fonte tem pelo menos isto a mais antes do comeco ou depois do fim da base
PONTA_BASE_S = 2.0         # 1.4: ate isto da base sem casar na ponta ainda conta como "a base acaba ali"

# r = tempo_base / tempo_fonte. r > 1: a fonte e mais RAPIDA (PAL 25 fps de um filme de 23,976 fps).
CANDIDATOS_VELOCIDADE = [
    (1.0, _t("mesma velocidade")),
    (25 / 23.976, _t("fonte 4,27% mais rápida (PAL 25 fps × 23,976)")),
    (23.976 / 25, _t("fonte 4,10% mais lenta (23,976 × 25 fps)")),
    (25 / 24, _t("fonte 4,17% mais rápida (PAL 25 fps × 24)")),
    (24 / 25, _t("fonte 4,00% mais lenta (24 × 25 fps)")),
    (24 / 23.976, _t("fonte 0,10% mais rápida (24 × 23,976)")),
    (23.976 / 24, _t("fonte 0,10% mais lenta (23,976 × 24)")),
]


# ----------------------------------------------------------------- audio da analise
def _opcoes_decodificador(codec):
    return ["-core_only", "1"] if (codec or "").lower() == "dts" else []


# -copyts nas leituras: a amostra k e o horario k/8000 DO ARQUIVO. Sem ele, o FFmpeg desconta o comeco do arquivo
# (que fica negativo quando uma faixa comeca antes do video: -0,005 s num AC3, -0,021 s num AAC) e o som inteiro sai
# esses milissegundos fora do lugar. O cache mudou de nome junto (o antigo tinha esse erro).
TIPO_PCM, TIPO_ONDA = "pcm8k4", "onda4"   # 3: buracos nos horarios viram silencio (1.3.1); 4: LPCM do DVD lido seguido (1.11.1)


def ler_pcm(ferr, filme, pos, cancelar=None, prog=None):
    """Faixa de audio inteira em mono 8 kHz int16 (com cache). pos: posicao entre as faixas de audio."""
    f = filme.audios[pos]
    chave = core.chave_arquivo(filme.caminho, TIPO_PCM, pos)
    arq = core.CACHE_DIR / (chave + ".npy")
    if arq.is_file():
        try:
            return np.load(arq)
        except Exception:
            pass
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-nostats", "-progress", "pipe:2"] + \
        _opcoes_decodificador(f.codec) + ["-copyts", "-i", filme.caminho, "-map", "0:a:%d" % pos, "-vn", "-sn", "-dn",
                                          "-af", core.af_horarios(f.codec), "-ac", "1", "-ar", str(SR),
                                          "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
    partes = []
    dur = max(1.0, float(filme.duracao or 1.0))

    def progresso(linha):
        if prog and linha.startswith("out_time_us="):
            try:
                prog(min(1.0, int(linha.split("=")[1]) / 1e6 / dur))
            except ValueError:
                pass
    rc, err = core.executar(cmd, partes.append, cancelar, bloco=1 << 20, ao_erro=progresso)
    dados = b"".join(partes)
    x = np.frombuffer(dados[:len(dados) // 2 * 2], dtype="<i2").copy()
    if rc != 0 and len(x) < SR * 10:
        raise core.ErroFanEdit(_t("Não consegui ler o áudio de %s:\n%s") % (filme.nome(), err.strip()[-600:]))
    try:
        core.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(arq, x)
    except OSError:
        pass
    return x


# ----------------------------------------------------------------- desenho do som (linha do tempo)
ONDA_PASSO = 80            # amostras de 8 kHz por ponto do desenho do som (10 ms)
ONDA_TAXA = SR / ONDA_PASSO


def onda_de(x):
    """O desenho do som: o pico a cada 10 ms (uint16, 0..32768), para a linha do tempo."""
    n = len(x) // ONDA_PASSO
    if n <= 0:
        return np.zeros(0, np.uint16)
    picos = np.abs(np.asarray(x[:n * ONDA_PASSO], dtype=np.int32).reshape(n, ONDA_PASSO)).max(axis=1)
    return np.minimum(picos, 65535).astype(np.uint16)


def _arq_cache(filme_ou_caminho, tipo, pos):
    caminho = getattr(filme_ou_caminho, "caminho", filme_ou_caminho)
    return core.CACHE_DIR / (core.chave_arquivo(caminho, tipo, pos) + ".npy")


def onda_guardada(filme, pos):
    """O desenho do som de uma faixa, se o som dela ja foi lido alguma vez (cache). Nao le o arquivo de video."""
    arq = _arq_cache(filme, TIPO_ONDA, pos)
    if arq.is_file():
        try:
            return np.load(arq)
        except Exception:
            pass
    pcm = _arq_cache(filme, TIPO_PCM, pos)
    if pcm.is_file():
        try:
            o = onda_de(np.load(pcm, mmap_mode="r"))
            np.save(arq, o)
            return o
        except Exception:
            pass
    return None


def _guardar_onda(filme, pos, onda):
    try:
        core.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(_arq_cache(filme, TIPO_ONDA, pos), onda)
    except OSError:
        pass


def ler_pcm_varias(ferr, filme, posicoes, cancelar=None, prog=None, ao_onda=None):
    """
    Le VARIAS faixas de audio numa passada so pelo arquivo (num BDRemux de 50 GB o que demora e ler o arquivo, nao
    decodificar o som). Cada faixa vira o mono 8 kHz da analise (o mesmo de ler_pcm, no mesmo cache) e o desenho do
    som da linha do tempo. ao_onda(pos, onda) recebe o desenho parcial enquanto o arquivo e lido (a linha do tempo
    vai se enchendo) e o final.
    """
    posicoes = [p for p in posicoes if 0 <= p < len(filme.audios)]
    faltam = [p for p in posicoes if not _arq_cache(filme, TIPO_PCM, p).is_file()]
    for p in posicoes:
        if p not in faltam and ao_onda:
            o = onda_guardada(filme, p)
            if o is not None:
                ao_onda(p, o)
    if not faltam:
        if prog:
            prog(1.0)
        return
    core.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    temps = {p: core.CACHE_DIR / ("%s.%d.parcial" % (core.chave_arquivo(filme.caminho, TIPO_PCM, p), os.getpid()))
             for p in faltam}
    dts = any((filme.audios[p].codec or "").lower() == "dts" for p in faltam)
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-nostats", "-progress", "pipe:2"] + \
        (_opcoes_decodificador("dts") if dts else []) + ["-copyts", "-i", filme.caminho]
    for p in faltam:
        # as mesmas opcoes de ler_pcm, uma saida (arquivo) por faixa
        cmd += ["-map", "0:a:%d" % p, "-vn", "-sn", "-dn", "-af", core.af_horarios(filme.audios[p].codec), "-ac", "1",
                "-ar", str(SR), "-c:a", "pcm_s16le", "-f", "s16le", "-y", str(temps[p])]
    ondas = {p: [] for p in faltam}
    lidos = {p: 0 for p in faltam}
    dur = max(1.0, float(filme.duracao or 1.0))
    ultimo = [0.0]
    bloco = 2 * ONDA_PASSO

    def puxar():
        """Le o que o FFmpeg ja escreveu de cada faixa e aumenta o desenho do som."""
        for p in faltam:
            try:
                with open(temps[p], "rb") as f:
                    f.seek(lidos[p])
                    dados = f.read()
            except OSError:
                continue
            n = len(dados) // bloco * bloco
            if n <= 0:
                continue
            ondas[p].append(onda_de(np.frombuffer(dados[:n], dtype="<i2")))
            lidos[p] += n
            if ao_onda:
                ao_onda(p, np.concatenate(ondas[p]))

    def progresso(linha):
        if linha.startswith("out_time_us="):
            try:
                if prog:
                    prog(min(1.0, int(linha.split("=")[1]) / 1e6 / dur))
            except ValueError:
                pass
            if ao_onda and time.monotonic() - ultimo[0] > 0.7:
                ultimo[0] = time.monotonic()
                puxar()
    try:
        rc, err = core.executar(cmd, None, cancelar, ao_erro=progresso)
        for p in faltam:
            try:
                x = np.fromfile(temps[p], dtype="<i2")
            except OSError:
                x = np.zeros(0, np.int16)
            if rc != 0 and len(x) < SR * 10:
                raise core.ErroFanEdit(_t("Não consegui ler o áudio de %s:\n%s") % (filme.nome(), err.strip()[-600:]))
            np.save(_arq_cache(filme, TIPO_PCM, p), x)
            o = onda_de(x)
            _guardar_onda(filme, p, o)
            if ao_onda:
                ao_onda(p, o)
        if prog:
            prog(1.0)
    finally:
        for arq in temps.values():
            try:
                os.remove(arq)
            except OSError:
                pass


def passa_alta(m, janela):
    k = 2 * (int(janela) // 2) + 1
    h = k // 2
    p = np.pad(m, ((0, 0), (h, h)), mode="edge").astype(np.float64)
    c = np.concatenate([np.zeros((m.shape[0], 1)), np.cumsum(p, axis=1)], axis=1)
    media = (c[:, k:] - c[:, :-k]) / k
    return (m - media[:, :m.shape[1]]).astype(np.float32)


def normalizar(m):
    m = m - m.mean(axis=1, keepdims=True)
    return (m / (m.std(axis=1, keepdims=True) + 1e-9)).astype(np.float32)


def caracteristicas(x):
    """A 'forma' do som (a mesma do EternalDub): N_BANDAS x quadros (50 por segundo), normalizada por faixa."""
    x = x.astype(np.float32) / 32768.0
    n = 1024
    if len(x) < 4 * n:
        raise core.ErroFanEdit(_t("Áudio curto demais para analisar."))
    janela = np.hanning(n).astype(np.float32)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    idx = np.unique(np.searchsorted(freqs, np.geomspace(100, 3800, N_BANDAS + 1)))
    quadros = (len(x) - n) // HOP + 1
    visao = np.lib.stride_tricks.sliding_window_view(x, n)[::HOP]
    saida = np.empty((quadros, len(idx) - 1), np.float32)
    for i in range(0, quadros, 4096):
        esp = np.abs(np.fft.rfft(visao[i:i + 4096] * janela, axis=1)) ** 2
        saida[i:i + 4096] = np.add.reduceat(esp[:, :idx[-1]], idx[:-1], axis=1)
    piso = np.median(saida, axis=0) * 1e-2 + 1e-12
    m = np.log(saida + piso).T.copy()
    # as caracteristicas comecam meio janela depois do audio: compensa para o quadro k valer o tempo k/TAXA
    m = np.pad(m, ((0, 0), (n // (2 * HOP), 0)), mode="edge")
    return normalizar(passa_alta(m, 2.0 * TAXA))


def energia(x):
    """RMS a cada 20 ms (mesma linha do tempo das caracteristicas)."""
    x = x.astype(np.float32) / 32768.0
    n = len(x) // HOP
    return np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1) + 1e-12).astype(np.float32)


def reamostrar(b, r):
    """Estica a linha do tempo de b por r (tempo_base = r * tempo_fonte)."""
    if abs(r - 1.0) < 1e-9:
        return b
    n_novo = int(b.shape[-1] * r)
    pos = np.arange(n_novo) / r
    xp = np.arange(b.shape[-1])
    if b.ndim == 1:
        return np.interp(pos, xp, b).astype(np.float32)
    return np.vstack([np.interp(pos, xp, b[i]) for i in range(b.shape[0])]).astype(np.float32)


def prox_pot2(n):
    return 1 << (int(n) - 1).bit_length()


# ----------------------------------------------------------------- busca de uma janela na base
class Casador:
    """Procura janelas (N_BANDAS x W) na base inteira (A). A base e preparada uma vez (FFT por faixa)."""

    def __init__(self, A, W):
        self.A = A
        self.W = W
        self.n = prox_pot2(A.shape[1] + W)
        self.FA = np.fft.rfft(A, self.n, axis=1).astype(np.complex64)
        # energia da base em cada posicao (para a correlacao normalizada)
        q = np.concatenate([np.zeros((A.shape[0], 1), np.float64), np.cumsum(A.astype(np.float64) ** 2, axis=1)],
                           axis=1)
        e = (q[:, W:] - q[:, :-W]).sum(axis=0)          # e[k] = soma de A[:, k:k+W]^2
        self.energia = np.maximum(e, 1e-6)

    def _ncc_curva(self, c, b, lag0):
        eb = float((b.astype(np.float64) ** 2).sum()) + 1e-6
        k = np.arange(len(c)) + lag0
        ok = (k >= 0) & (k < len(self.energia))
        out = np.full(len(c), -1.0)
        out[ok] = c[ok] / np.sqrt(self.energia[k[ok]] * eb)
        return out

    def global_(self, b):
        """Melhor posicao da janela b na base inteira: (posicao, ncc, z)."""
        FB = np.fft.rfft(b, self.n, axis=1)
        S = (self.FA * np.conj(FB)).sum(axis=0)
        c = np.fft.irfft(S, self.n)[:self.A.shape[1] - self.W + 1]
        if len(c) < 10:
            return None, -1.0, 0.0
        k = int(np.argmax(c))
        w = int(TAXA)
        mask = np.ones(len(c), bool)
        mask[max(0, k - w):k + w + 1] = False
        resto = c[mask]
        z = (float(c[k]) - float(resto.mean())) / (float(resto.std()) + 1e-9) if resto.size > 10 else 0.0
        ncc = self._ncc_curva(c[k:k + 1], b, k)[0]
        return k, float(ncc), float(z)

    def local(self, b, centro, alcance):
        """Melhor posicao perto de `centro` (+-alcance pontos): (posicao fracionaria, ncc)."""
        lo = max(0, centro - alcance)
        hi = min(self.A.shape[1] - self.W, centro + alcance)
        if hi < lo:
            return None, -1.0
        seg = self.A[:, lo:hi + self.W]
        n = prox_pot2(seg.shape[1] + self.W)
        S = (np.fft.rfft(seg, n, axis=1) * np.conj(np.fft.rfft(b, n, axis=1))).sum(axis=0)
        c = np.fft.irfft(S, n)[:hi - lo + 1]
        ncc = self._ncc_curva(c, b, lo)
        k = int(np.argmax(ncc))
        delta = 0.0
        if 0 < k < len(ncc) - 1:
            y0, y1, y2 = ncc[k - 1], ncc[k], ncc[k + 1]
            den = y0 - 2 * y1 + y2
            if den != 0:
                delta = max(-1.0, min(1.0, 0.5 * (y0 - y2) / den))
        return lo + k + delta, float(ncc[k])


# ----------------------------------------------------------------- velocidade
def detectar_velocidade(A, B, casador_por_W, msg=None, cancelar=None, dica=None):
    """r (tempo_base = r * tempo_fonte) pela melhor concordancia de 6 janelas espalhadas pela fonte."""
    W = casador_por_W.W
    tabela = []
    cands = list(CANDIDATOS_VELOCIDADE)
    if dica:                                           # a velocidade sugerida pelo fps vem primeiro
        cands.sort(key=lambda c: abs(c[0] - dica))
    for r, desc in cands:
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        Br = reamostrar(B, r)
        posicoes = np.linspace(0.08, 0.88, 6) * max(1, Br.shape[1] - W)
        nccs = []
        for p in posicoes:
            b = Br[:, int(p):int(p) + W]
            if b.shape[1] < W:
                continue
            k, ncc, z = casador_por_W.global_(b)
            nccs.append(ncc if z >= Z_GLOBAL * 0.8 else min(ncc, 0.0))
        nota = float(np.median(nccs)) if nccs else -1.0
        tabela.append((nota, r, desc))
        if msg:
            msg(_t("   velocidade x%.5f (%s): semelhança %.2f") % (r, desc, nota))
    tabela.sort(reverse=True)
    melhor = tabela[0]
    igual = next(t for t in tabela if abs(t[1] - 1.0) < 1e-9)
    if igual[0] >= melhor[0] - 0.03:
        return 1.0, igual[0], tabela
    return melhor[1], melhor[0], tabela


# ----------------------------------------------------------------- casamento das janelas
def casar(A, Br, casador, msg=None, prog=None, cancelar=None, ao_janela=None):
    """
    Casa cada janela da fonte (ja na velocidade da base) com a base.
    Devolve lista de dicts: {u (inicio na fonte, pontos), k (posicao na base), ncc, ok}.
    ao_janela(j): cada janela assim que e procurada (a linha do tempo mostra a fonte se encaixando na base).
    """
    W = casador.W
    H = int(PASSO_S * TAXA)
    AL = int(ALCANCE_LOCAL_S * TAXA)
    res = []
    ultimo = None
    n = Br.shape[1]
    inicios = list(range(0, max(1, n - W + 1), H))
    t_prog = time.monotonic()
    for i, u in enumerate(inicios):
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        if prog and time.monotonic() - t_prog > 0.3:
            t_prog = time.monotonic()
            prog(i / len(inicios))
        b = Br[:, u:u + W]
        if b.shape[1] < W or float(np.abs(b).mean()) < 1e-3:
            res.append({"u": u, "k": None, "ncc": -1.0, "ok": False})
            continue
        achou = None
        if ultimo is not None:
            centro = int(round(u + ultimo))
            k, ncc = casador.local(b, centro, AL)
            if k is not None and ncc >= NCC_LOCAL:
                achou = (k, ncc)
        if achou is None:
            k, ncc, z = casador.global_(b)
            if k is not None and ncc >= NCC_GLOBAL and z >= Z_GLOBAL:
                k2, ncc2 = casador.local(b, k, 3)        # posicao fracionaria
                achou = (k2 if k2 is not None else k, max(ncc, ncc2))
        if achou is None:
            res.append({"u": u, "k": None, "ncc": -1.0, "ok": False})
            continue
        k, ncc = achou
        ultimo = k - u
        res.append({"u": u, "k": float(k), "ncc": float(ncc), "ok": True})
        if ao_janela:
            ao_janela(res[-1])
    if prog:
        prog(1.0)
    return res


def trechos_de(janelas):
    """Agrupa janelas seguidas (na fonte) com o mesmo atraso em trechos: {u0, u1, d, n, ncc} (pontos)."""
    tol = TOL_ATRASO_S * TAXA
    W = int(JANELA_S * TAXA)
    tr = []
    for j in janelas:
        if not j["ok"]:
            continue
        d = j["k"] - j["u"]
        if tr and abs(d - tr[-1]["d_med"]) <= tol and j["u"] - tr[-1]["u1"] <= W:
            t = tr[-1]
            t["ds"].append(d)
            t["nccs"].append(j["ncc"])
            t["u1"] = j["u"] + W
            t["d_med"] = float(np.median(t["ds"]))
        else:
            tr.append({"u0": j["u"], "u1": j["u"] + W, "ds": [d], "nccs": [j["ncc"]], "d_med": d})
    res = []
    for t in tr:
        if len(t["ds"]) < 2 and t["nccs"][0] < 0.45:     # uma janela solta e fraca: provavelmente engano
            continue
        res.append({"u0": t["u0"], "u1": t["u1"], "d": float(np.median(t["ds"])), "n": len(t["ds"]),
                    "ncc": float(np.median(t["nccs"]))})
    # trechos que se sobrepoem na fonte com atrasos diferentes: fica o mais forte na sobreposicao
    res.sort(key=lambda t: t["u0"])
    return res


def _sim_quadros(A, Br, ts, d):
    """Semelhanca quadro a quadro da base (tempo ts, pontos) com a fonte deslocada de d pontos."""
    jb = np.round(ts - d).astype(np.int64)
    ok = (jb >= 0) & (jb < Br.shape[1]) & (ts >= 0) & (ts < A.shape[1])
    s = np.zeros(len(ts), np.float32)
    s[ok] = (A[:, ts[ok]] * Br[:, jb[ok]]).sum(0) / A.shape[0]
    return s


def _suavizar(x, k=5):
    if len(x) < k:
        return x
    c = np.convolve(x, np.ones(k) / k, mode="same")
    return c


def diferencas(A, Br, trechos, r, dur_base_pts):
    """
    Diferencas entre dois trechos seguidos. Cada uma: {tipo, T (base, pontos), u0/u1 (fonte esticada, pontos),
    b0/b1 (base, pontos)}. tipo: 'extra' (so a fonte tem u0..u1), 'falta' (so a base tem b0..b1), 'diferente'.
    """
    res = []
    for A1, A2 in zip(trechos, trechos[1:]):
        d1, d2 = A1["d"], A2["d"]
        delta = d2 - d1
        # regiao incerta, na linha do tempo da base
        lo = int(A1["u1"] + d1 - JANELA_S * TAXA * 0.75)
        hi = int(A2["u0"] + d2 + JANELA_S * TAXA * 0.75)
        lo, hi = max(0, lo), min(A.shape[1] - 1, max(hi, lo + 10))
        ts = np.arange(lo, hi + 1)
        s1 = _suavizar(_sim_quadros(A, Br, ts, d1))
        s2 = _suavizar(_sim_quadros(A, Br, ts, d2))
        # nivel tipico de "casado" dentro de cada trecho
        ref1 = float(np.median(_sim_quadros(A, Br, np.arange(int(A1["u0"] + d1), int(A1["u1"] + d1)), d1))) \
            if A1["u1"] > A1["u0"] else 0.3
        ref2 = float(np.median(_sim_quadros(A, Br, np.arange(int(A2["u0"] + d2), int(A2["u1"] + d2)), d2))) \
            if A2["u1"] > A2["u0"] else 0.3
        th1, th2 = max(0.05, ref1 * 0.45), max(0.05, ref2 * 0.45)
        # fim do trecho 1 e comeco do trecho 2 (somas acumuladas, como numa deteccao de mudanca)
        c1 = np.cumsum(s1 - th1)
        T1 = int(ts[int(np.argmax(c1))]) + 1
        c2 = np.cumsum((s2 - th2)[::-1])[::-1]
        T2 = int(ts[int(np.argmax(c2))])
        if abs(delta) < MIN_DIFERENCA_S * TAXA and T2 - T1 < 1.0 * TAXA:
            continue
        if T2 - T1 < 0.6 * TAXA:
            # um ponto so: o melhor lugar da troca (como as emendas do EternalDub)
            D = np.concatenate([[0.0], np.cumsum(s1 - s2)])
            T = int(ts[0] + int(np.argmax(D)))
            if delta < 0:
                res.append({"tipo": "extra", "T": T, "u0": T - d1, "u1": T - d2, "b0": T, "b1": T,
                            "d1": d1, "d2": d2})
            else:
                res.append({"tipo": "falta", "T": T, "u0": T - d1, "u1": T - d1, "b0": T, "b1": T + delta,
                            "d1": d1, "d2": d2})
        else:
            u0, u1 = T1 - d1, T2 - d2
            if u1 - u0 < 0.3 * TAXA:                     # a fonte nao tem nada ali: falta
                res.append({"tipo": "falta", "T": T1, "u0": u0, "u1": u0, "b0": T1, "b1": T2, "d1": d1, "d2": d2})
            else:
                res.append({"tipo": "diferente", "T": T1, "u0": u0, "u1": u1, "b0": T1, "b1": T2,
                            "d1": d1, "d2": d2})
    return res


def _ponta_casada(A, Br, t, fim):
    """
    Ate onde (fim=True) ou desde onde (fim=False) a fonte casa com a base no trecho t, ponto a ponto, na linha do
    tempo da base (pontos). O trecho vem em janelas de 8 s; aqui a borda e medida som a som, como em diferencas.
    """
    d = t["d"]
    W = int(JANELA_S * TAXA)
    dentro = np.arange(int(max(0, t["u0"] + d)), int(min(A.shape[1], t["u1"] + d)))
    ref = float(np.median(_sim_quadros(A, Br, dentro, d))) if len(dentro) else 0.3
    th = max(0.05, ref * 0.45)
    if fim:
        lo, hi = max(0, int(t["u1"] + d - W)), A.shape[1]
        if hi - lo < 2:
            return hi
        ts = np.arange(lo, hi)
        c = np.cumsum(_suavizar(_sim_quadros(A, Br, ts, d)) - th)
        return int(ts[int(np.argmax(c))]) + 1
    lo, hi = 0, min(A.shape[1], int(t["u0"] + d + W))
    if hi - lo < 2:
        return lo
    ts = np.arange(lo, hi)
    c = np.cumsum((_suavizar(_sim_quadros(A, Br, ts, d)) - th)[::-1])[::-1]
    return int(ts[int(np.argmax(c))])


def diferencas_pontas(A, Br, trechos):
    """
    1.4: o que a fonte tem ANTES do comeco ou DEPOIS do fim da base (o show com mais partes, o clipe com a
    introducao inteira). diferencas() so olha entre dois trechos seguidos; aqui as duas pontas:
      * a base acaba (ou comeca) onde a fonte ainda casa, e a fonte continua (ou comeca antes) pelo menos
        MIN_PONTA_S: 'extra' no fim (ou no comeco) da base, emendado pelo atraso medido no som;
      * a base tem mais de PONTA_BASE_S sem casar na ponta e a fonte tambem tem outra coisa ali: 'diferente' (a
        pessoa escolhe; nada e trocado sozinho).
    So vale quando o primeiro/ultimo trecho da fonte e tambem o primeiro/ultimo na base (fonte na mesma ordem).
    Mesmo formato de diferencas(), com "ponta": "inicio" ou "fim".
    """
    res = []
    if not trechos:
        return res
    nA, nB = A.shape[1], Br.shape[1]
    minimo, folga = MIN_PONTA_S * TAXA, PONTA_BASE_S * TAXA
    # comeco
    t = trechos[0]
    if min(x["u0"] + x["d"] for x in trechos) >= t["u0"] + t["d"] - 1:
        d = t["d"]
        T0 = _ponta_casada(A, Br, t, fim=False)
        if T0 <= folga:
            if -d >= minimo:                               # a fonte comeca antes da base
                res.append({"tipo": "extra", "T": 0, "u0": 0.0, "u1": -d, "b0": 0, "b1": 0, "d1": d, "d2": d,
                            "ponta": "inicio"})
        elif T0 - d >= minimo:                             # as duas tem outra coisa antes
            res.append({"tipo": "diferente", "T": 0, "u0": 0.0, "u1": T0 - d, "b0": 0, "b1": T0, "d1": d,
                        "d2": d, "ponta": "inicio"})
    # fim
    t = trechos[-1]
    if max(x["u1"] + x["d"] for x in trechos) <= t["u1"] + t["d"] + 1:
        d = t["d"]
        T1 = _ponta_casada(A, Br, t, fim=True)
        if nA - T1 <= folga:
            if nB - (nA - d) >= minimo:                    # a fonte continua depois do fim da base
                res.append({"tipo": "extra", "T": nA, "u0": nA - d, "u1": float(nB), "b0": nA, "b1": nA,
                            "d1": d, "d2": d, "ponta": "fim"})
        elif nB - (T1 - d) >= minimo:
            res.append({"tipo": "diferente", "T": T1, "u0": T1 - d, "u1": float(nB), "b0": T1, "b1": nA, "d1": d,
                        "d2": d, "ponta": "fim"})
    return res


# ----------------------------------------------------------------- precisao de quadro (imagem)
def _miniaturas(ferr, filme, t0, dur, filtro, largura=128, altura=72, cancelar=None):
    qs, ts = imagem.ler_quadros_cinza(ferr, filme.caminho, filme.video.pos, t0, dur, largura, altura, filtro,
                                      cancelar)
    out = []
    for q, t in zip(qs, ts):
        if t is None:
            continue
        x = q - q.mean()
        out.append((t, x / (x.std() + 1e-6), float(q.std())))
    return out


def _mais_perto(lista, t):
    if not lista:
        return None
    i = int(np.argmin([abs(x[0] - t) for x in lista]))
    return lista[i]


def _degrau(sim, sobe):
    """
    Melhor ponto k de troca numa sequencia de semelhancas: alto->baixo (sobe=False) ou baixo->alto (sobe=True).
    Devolve (k, forca): forca = tamanho do degrau dividido pela variacao de cada lado (>= 4: troca clara).
    """
    sim = np.asarray(sim, np.float64)
    n = len(sim)
    if n < 4:
        return None, 0.0
    melhor, k_m = -1e9, None
    for k in range(2, n - 1):
        a, b = sim[:k], sim[k:]
        dif = (b.mean() - a.mean()) if sobe else (a.mean() - b.mean())
        if dif < 0.04:
            continue
        v = dif / (a.std() + b.std() + 0.01)
        if v > melhor:
            melhor, k_m = v, k
    if k_m is None:
        return None, 0.0
    return k_m, float(melhor)


def refinar_com_imagem(ferr, base, fonte, dif, r, filtro_fonte, filtro_base, cancelar=None, lados=("ini", "fim")):
    """
    Acerta as bordas de uma cena 'extra' ou 'diferente' no quadro exato, comparando miniaturas da fonte (ja
    enquadradas como na base) com as da base. Altera `dif` (tempos em segundos) e devolve uma nota de confianca.
    lados: as bordas que tem a base dos dois lados (numa cena da ponta da base, so a de dentro).
    """
    fps_f = float(fonte.video.fps or 25)
    janela = 1.6

    def borda(t_f, d_s, sobe):
        """t_f: tempo aproximado na fonte; d_s: atraso (s) do lado que CASA com a base (tb = r*tf + d)."""
        fq = _miniaturas(ferr, fonte, t_f - janela, 2 * janela, filtro_fonte, cancelar=cancelar)
        bq = _miniaturas(ferr, base, r * (t_f - janela) + d_s - 0.3, r * 2 * janela + 0.6, filtro_base,
                         cancelar=cancelar)
        if len(fq) < 5 or len(bq) < 5:
            return t_f, 0.0
        sims = []
        for tf, img, std in fq:
            m = _mais_perto(bq, r * tf + d_s)
            sims.append(float((img * m[1]).mean()) if m is not None and std > 2 else 0.0)
        k, forca = _degrau(sims, sobe)
        if k is None:
            return t_f, 0.0
        return fq[k][0], forca

    conf = []
    if dif["tipo"] in ("extra", "diferente"):
        # comeco da cena: a fonte deixa de casar com a base (lado 1)
        t0, f0 = borda(dif["fonte_ini"], dif["d1_s"], sobe=False) if "ini" in lados else (dif["fonte_ini"], 0.0)
        # fim da cena: a fonte volta a casar com a base (lado 2)
        t1, f1 = borda(dif["fonte_fim"], dif["d2_s"], sobe=True) if "fim" in lados else (dif["fonte_fim"], 0.0)
        if f0 >= 4.0 and abs(t0 - dif["fonte_ini"]) < 1.2:
            dif["fonte_ini"] = t0
            conf.append(min(1.0, f0 / 10.0))
        if f1 >= 4.0 and abs(t1 - dif["fonte_fim"]) < 1.2:
            dif["fonte_fim"] = t1
            conf.append(min(1.0, f1 / 10.0))
        # onde a cena entra na base: o quadro da base que vem logo depois do ultimo quadro comum
        if "ini" in lados:
            dif["base_t"] = r * dif["fonte_ini"] + dif["d1_s"]
        if dif["tipo"] == "diferente" and "fim" in lados:
            dif["base_t_fim"] = r * dif["fonte_fim"] + dif["d2_s"]
        if dif["tipo"] == "extra" and conf:
            # confere na imagem: o quadro da fonte logo antes da cena e o logo depois, contra os quadros da base
            # em volta do ponto; a cena entra entre o quadro da base igual ao "antes" e o igual ao "depois"
            T = dif["base_t"]
            bq = _miniaturas(ferr, base, T - 0.35, 0.7, filtro_base, cancelar=cancelar)
            antes = _miniaturas(ferr, fonte, dif["fonte_ini"] - 1.5 / fps_f, 1.0 / fps_f, filtro_fonte,
                                cancelar=cancelar)
            depois = _miniaturas(ferr, fonte, dif["fonte_fim"], 0.5 / fps_f, filtro_fonte, cancelar=cancelar)
            if len(bq) >= 3 and antes and depois:
                ia, idp = antes[-1][1], depois[0][1]
                sa = [float((b[1] * ia).mean()) for b in bq]
                sd = [float((b[1] * idp).mean()) for b in bq]

                def pico_claro(v):
                    j = int(np.argmax(v))
                    viz = [v[x] for x in (j - 1, j + 1) if 0 <= x < len(v)]
                    return j, (v[j] > 0.1 and (not viz or v[j] - max(viz) > 0.03))
                ja, ca = pico_claro(sa)
                jd, cd = pico_claro(sd)
                # so muda o ponto se a imagem for clara (um corte de cena na base): quadros vizinhos quase iguais
                # (movimento lento) deixam o ponto medido pelo som, que ja cai no quadro certo
                if ca and cd and jd == ja + 1:
                    dif["base_t"] = bq[jd][0]
                elif cd and not ca and abs(bq[jd][0] - T) < 0.6 / fps_f:
                    dif["base_t"] = bq[jd][0]
    _ = fps_f
    return float(np.mean(conf)) if conf else 0.0


def momentos_para_comparar(trechos, r, n=16, margem=0.5):
    """
    [(t_fonte, t_base)] de momentos iguais nos trechos casados, para comparar a imagem da fonte com a da base (o
    enquadramento). Dois por trecho perto das pontas (1 s para dentro: e ali que fica a emenda de um pedaco "por
    cima", onde um pulo na imagem aparece) nos 4 trechos mais longos, e o resto espalhado pelos trechos na proporcao do
    tamanho deles, longe das pontas. Um clipe inteiro num trecho so ganha ~16 momentos, e nao 2: um momento escuro ou
    com um corte de cena no meio nao derruba a comparacao.
    """
    uteis = [t for t in trechos if t["fonte_fim"] - t["fonte_ini"] > 2 * margem + 0.2]
    if not uteis:
        return []
    uteis.sort(key=lambda t: t["fonte_fim"] - t["fonte_ini"], reverse=True)
    res = []

    def par(t, tf):
        tf = round(tf, 4)
        return (tf, float(t.get("r", r)) * tf + t["desloc"])
    for t in uteis[:4]:
        if t["fonte_fim"] - t["fonte_ini"] >= 4.0:
            res.append(par(t, t["fonte_ini"] + 1.0))
            res.append(par(t, t["fonte_fim"] - 1.0))
    resto = max(0, n - len(res))
    total = sum(t["fonte_fim"] - t["fonte_ini"] - 2 * margem for t in uteis)
    for t in uteis:
        if resto <= 0:
            break
        d = t["fonte_fim"] - t["fonte_ini"] - 2 * margem
        k = min(resto, max(1, int(round(n * d / total))))
        for j in range(k):
            res.append(par(t, t["fonte_ini"] + margem + d * (j + 0.5) / k))
        resto -= k
    return res


def medir_av(ferr, base, fonte, trechos, r, filtro_fonte, filtro_base, cancelar=None, msg=None):
    """
    Dessincronia entre o som e a imagem DA FONTE, comparada com a base. O atraso de cada trecho foi medido pelo
    som; aqui ele e medido de novo pela imagem (quadros da fonte x quadros da base). Se a imagem disser outra coisa,
    o som da fonte esta fora do lugar (rip com o audio atrasado, por exemplo) e as cenas inseridas sao corrigidas.

    Pela imagem, o tempo so e conhecido com a precisao de um quadro: cada janela da um INTERVALO de deslocamentos
    possiveis (precisa de movimento na imagem para ser estreito). Os intervalos das janelas sao cruzados; so ha
    correcao se o zero ficar fora (dessincronia certa). Devolve (desloc_s no tempo da fonte, janelas_validas): o som
    certo de um quadro da fonte em t esta em t + desloc.
    """
    msg = msg or (lambda m: None)
    fps_b = float(base.video.fps or 24)
    longos = sorted(trechos, key=lambda t: t["fonte_fim"] - t["fonte_ini"], reverse=True)[:3]
    intervalos = []
    for t in longos:
        dur = t["fonte_fim"] - t["fonte_ini"]
        if dur < 6:
            continue
        for f in (0.2, 0.4, 0.6, 0.8):
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            tf = t["fonte_ini"] + dur * f
            d = t["desloc"]
            fq = _miniaturas(ferr, fonte, tf, 2.0, filtro_fonte, cancelar=cancelar)
            bq = _miniaturas(ferr, base, r * tf + d - 0.4, r * 2.0 + 0.8, filtro_base, cancelar=cancelar)
            if len(fq) < 10 or len(bq) < 10:
                continue
            tb = np.array([b[0] for b in bq])
            deltas = np.arange(-0.3, 0.3001, 0.002)
            notas = []
            for dl in deltas:
                tot = 0.0
                for tf_i, img, std in fq:
                    k = int(np.searchsorted(tb, r * tf_i + d + dl + 1e-6) - 1)
                    if 0 <= k < len(bq):
                        tot += float((img * bq[k][1]).mean())
                notas.append(tot / len(fq))
            notas = np.array(notas)
            topo = notas.max()
            perto = deltas[notas >= topo - 0.002]
            largura = perto.max() - perto.min()
            if topo >= 0.25 and largura <= 1.6 / fps_b:
                intervalos.append((float(perto.min()), float(perto.max())))
    if not intervalos:
        return 0.0, 0
    # Um quadro da fonte "casa" com o quadro da base que esta na tela durante [verdade, verdade + 1 quadro): o
    # deslocamento certo e o COMECO de cada intervalo, nao o meio (o meio erraria meio quadro: 17 ms a 29,97 fps).
    comecos = [a for a, b in intervalos]
    if max(comecos) - min(comecos) <= 0.0045:
        # a imagem da fonte esta na mesma grade de quadros da base (mesmo fps, ou PAL/telecine voltados quadro a
        # quadro): todas as janelas dao o mesmo comeco, que e exato
        av = max(comecos)
    else:
        # fonte reamostrada para outro fps (um remux de 30 fps sobre uma base de 29,97): cada quadro dela mostra uma
        # imagem que vai e volta ate meio quadro em relacao ao horario dele. Isso nao e dessincronia do som; so conta
        # se o atraso tipico passar de um quadro inteiro e as janelas concordarem nisso
        med = float(np.median(comecos))
        if max(abs(c - med) for c in comecos) > 1.0 / fps_b or abs(med) < 1.0 / fps_b:
            return 0.0, len(intervalos)
        av = med
    if abs(av) <= 0.004:                              # o zero (quase) cabe: nao ha dessincronia
        return 0.0, len(intervalos)
    return av / r, len(intervalos)


# ----------------------------------------------------------------- analise completa
def escolher_faixas(base, fonte, faixa_fonte=0, faixa_base=None):
    """Faixa da base para comparar: a do mesmo idioma da faixa escolhida da fonte (senao a primeira normal)."""
    fa = fonte.audios[faixa_fonte] if fonte.audios else None
    if faixa_base is not None and 0 <= faixa_base < len(base.audios):
        return faixa_base, faixa_fonte
    normais = [a for a in base.audios if not core.eh_comentario(a)] or base.audios
    if fa is not None and fa.idioma and fa.idioma != "und":
        igual = next((a for a in normais if a.idioma == fa.idioma), None)
        if igual is not None:
            return igual.pos, faixa_fonte
    nao_pt = next((a for a in normais if not core.eh_portugues(a.idioma)), None)
    return (nao_pt or normais[0]).pos, faixa_fonte


def enquadramento_proprio(asp_proprio, enq, base_v, fonte_v):
    """
    O enquadramento da fonte com a proporcao DELA (sem igualar a imagem a da base): a area util e o pixel medidos so
    no conteudo da fonte, preenchendo a area da base sem distorcer. Sem essa medida (ou incerta): as barras e o pixel
    que o arquivo diz.
    """
    ba = list(enq.get("base_ativa") or [0, 0, base_v.largura, base_v.altura])
    if asp_proprio is not None and not asp_proprio.incerto:
        t = aspecto.transformacao_corrigida(asp_proprio, base_v, ba, fonte_v, "preencher")
    else:
        fa = list(enq.get("fonte_ativa") or [0, 0, fonte_v.largura, fonte_v.altura])
        t = imagem.transformacao(base_v, ba, fonte_v, fa, "preencher")
        t.update(base_ativa=ba, fonte_ativa=fa)
    t.update(modo="auto", metodo="proprio")
    return t


def diferenca_de_proporcao(enq, proprio):
    """Quanto a imagem igualada a da base e mais larga (+) ou mais estreita (-) que a da propria fonte."""
    try:
        return (enq["ex"] / enq["ey"]) / (proprio["ex"] / proprio["ey"]) - 1.0
    except (KeyError, TypeError, ZeroDivisionError):
        return 0.0


def medir_aspectos(ferr, base, fonte, msg, avisar, cancelar):
    """
    A area util e a proporcao real da base e da fonte (EternalFanEdit_aspecto: barras, bordas sujas de VHS, pixel
    esticado). (asp_b, asp_f); (None, None) se nao deu para medir pelos quadros (vai pelas barras pretas).
    """
    msg(_t("Medindo o enquadramento (área útil, proporção, barras e bordas)..."))
    avisar({"fase": "texto", "texto": _t("Medindo o enquadramento")})
    try:
        asp_b = aspecto.analisar(ferr, base, esperado=0.0, cancelar=cancelar)     # a base e a referencia
        asp_f = aspecto.analisar(ferr, fonte, esperado=asp_b.dar_util, nome_esperado=asp_b.nome_util,
                                 cancelar=cancelar)
        msg("Base: %s" % asp_b.descrever())
        return asp_b, asp_f
    except core.Cancelado:
        raise
    except Exception as e:
        msg(_t("(não deu para medir a proporção pelos quadros: %s; vai pelas barras pretas)") % e)
        return None, None


def medir_imagem(ferr, base, fonte, trechos, r, asp_b, asp_f, msg, avisar, cancelar):
    """
    O enquadramento e o entrelacamento da fonte, a partir dos trechos casados (pelo som ou pela imagem):
    1) a area util e a proporcao real de cada um (medir_aspectos); 2) o ajuste pelos quadros (pares do mesmo
    momento, dos trechos casados), partindo do melhor de varios pontos de partida (o ajuste so procura +-8% em
    volta); 3) a comparacao com a base decide o que o conteudo sozinho nao decide (esticada ou recortada) e mede o
    que falta de imagem nas bordas. Devolve (asp_proprio, enq, proprio, entrel).
    """
    pares = momentos_para_comparar(trechos, r)
    candidatos = (aspecto.candidatos_iniciais(asp_f, base.video, asp_b.area, fonte.video)
                  if asp_b is not None and asp_f is not None else None)
    enq = imagem.enquadramento_automatico(ferr, base, fonte, pares, msg=msg, cancelar=cancelar,
                                          base_ativa=asp_b.area if asp_b is not None else None,
                                          fonte_ativa=asp_f.area if asp_f is not None else None,
                                          candidatos=candidatos)
    # a proporcao da PROPRIA fonte (so pelo conteudo dela, sem a base): e o enquadramento da opcao "igualar a imagem
    # a da base" desligada. Guardado junto, para a opcao poder mudar sem analisar de novo.
    asp_proprio = aspecto.Aspecto.de_json(asp_f.para_json()) if asp_f is not None else None
    if asp_f is not None:
        if enq["metodo"] == "quadros":
            aspecto.confirmar_com_referencia(asp_f, enq, base.video, asp_b.area, fonte.video)
            # o zoom minimo que cobre a area da base quando falta um pouquinho de imagem numa borda (ate 4%) fica
            # guardado a parte: uma cena usa; um pedaco "por cima" nao precisa (a base aparece por baixo)
            enq["zoom_cobrir"] = asp_f.zoom_cobrir
        elif not asp_f.incerto:
            # sem quadros iguais para comparar: a correcao pela proporcao real e melhor que so as barras
            t = aspecto.transformacao_corrigida(asp_f, base.video, asp_b.area, fonte.video, "preencher")
            enq.update({k: t[k] for k in ("ex", "ey", "tx", "ty", "base_ativa", "fonte_ativa")})
            enq["metodo"] = "aspecto"
        msg(_t("Fonte: %s") % asp_f.descrever())
    proprio = enquadramento_proprio(asp_proprio, enq, base.video, fonte.video)
    msg(_t("Enquadramento: %s (%s)") % (imagem.descrever(enq, fonte.video, base.video),
                                    {"quadros": _t("ajustado pelos quadros da base"),
                                     "aspecto": _t("pela proporção real da fonte")}.get(enq["metodo"],
                                                                                    _t("pelas barras pretas"))))
    dif = diferenca_de_proporcao(enq, proprio)
    if enq["metodo"] == "quadros" and abs(dif) >= 0.01:
        x = 1.0 / (1.0 + dif) - 1.0                 # a imagem da fonte em relacao a da base
        msg(_t("   A imagem da fonte é %s%% mais %s que a da base: com \"Imagem igual à da base\" (o padrão), ela entra "
            "igualada à da base, sem pulo nas emendas.") % (("%.1f" % (abs(x) * 100)).replace(".", VIRGULA),
                                                         _t("larga") if x > 0 else _t("estreita")))
    elif enq["metodo"] != "quadros":
        msg(_t("   Não deu para comparar a imagem da fonte com a da base (%s): ficou a proporção da própria fonte. Confira "
            "nas emendas; se a imagem pular, ajuste à mão no inspetor.") % (
                _t("poucos quadros com imagem nos trechos casados") if enq.get("pares", 0) < 2 else
                _t("as imagens não ficaram parecidas o bastante")))
    msg(_t("Verificando o entrelaçamento da fonte..."))
    entrel = imagem.detectar_entrelacamento(ferr, fonte, cancelar)
    msg(_t("Imagem da fonte: %s") % {"progressivo": _t("progressiva"), "ivtc": _t("telecine (vai passar por IVTC)"),
                                 "desentrelacar": _t("entrelaçada (vai ser desentrelaçada)")}[entrel])
    return asp_proprio, enq, proprio, entrel


SOM_DIFERENTE = 0.12      # semelhanca de som abaixo disso (e quase nada casado): a fonte vai pela imagem


def analisar_pela_imagem(ferr, projeto, fonte_obj, fonte, msg, prog, cancelar, avisar, auto=False):
    """
    1.6: a analise PELA IMAGEM (EternalFanEdit_visual): para quando o som nao serve (o mesmo videoclipe com outra
    musica, uma fonte sem som). Cada quadro da base e procurado na fonte; os trechos casados podem estar fora de
    ordem, repetidos e com velocidade propria (uma edicao diferente do mesmo material). Depois o enquadramento e o
    entrelacamento, como na analise pelo som. O som continua sempre o da base.
    """
    import EternalFanEdit_visual as visual
    base = projeto.filme
    asp_b, asp_f = medir_aspectos(ferr, base, fonte, msg, avisar, cancelar)
    areas = (asp_b.area, asp_f.area) if asp_b is not None and asp_f is not None else None

    def medir(trechos, r):
        # 1.7: o enquadramento da fonte e medido nos trechos que a edicao NAO reenquadrou (se houver)
        iguais = [t for t in trechos if not t.get("variante")] or trechos
        asp_proprio, enq, proprio, entrel = medir_imagem(ferr, base, fonte, iguais, r, asp_b, asp_f, msg, avisar,
                                                         cancelar)
        return {"enquadramento": enq, "entrelacamento": entrel, "enquadramento_proprio": proprio,
                "aspecto": asp_f.para_json() if asp_f is not None else None,
                "aspecto_proprio": asp_proprio.para_json() if asp_proprio is not None else None,
                "aspecto_base": asp_b.para_json() if asp_b is not None else None}
    an = visual.analisar_imagem(ferr, projeto, fonte_obj, fonte, msg=msg, prog=prog, cancelar=cancelar,
                                avisar=avisar, medir_enquadramento=medir, areas=areas)
    if auto:
        an["sinc_auto"] = True
    return an


def analisar(ferr, projeto, fonte_obj, msg=None, prog=None, cancelar=None, parcial=None):
    """
    Analisa uma fonte contra a base do projeto. Devolve o dict guardado em Fonte.analise:
      velocidade, trechos [{fonte_ini, fonte_fim, base_ini, desloc}], cenas [...], enquadramento, entrelacamento.
    parcial(dict): o que ja se sabe, enquanto a analise anda (para a linha do tempo mostrar ao vivo). Chaves:
      fase ("audio_base", "audio_fonte", "velocidade", "casando", "trechos", "cena", "texto"), texto, e conforme a
      fase: pos + onda (desenho do som), r, janelas [(base_ini_s, base_fim_s, fonte_ini_s)], trechos, cenas, cena.
    """
    msg = msg or (lambda m: None)
    prog = prog or (lambda f: None)
    avisar = parcial or (lambda d: None)
    base = projeto.filme
    fonte = core.sondar(fonte_obj.caminho, ferr)
    if fonte.video is None:
        raise core.ErroFanEdit(_t("A fonte não tem vídeo: %s") % fonte.nome())
    if (getattr(fonte_obj, "sinc", "som") or "som") == "imagem":
        return analisar_pela_imagem(ferr, projeto, fonte_obj, fonte, msg, prog, cancelar, avisar)
    if not fonte.audios or not base.audios:
        msg(_t("Sem áudio na %s: sincronizando pela imagem.") % (_t("fonte") if not fonte.audios else "base"))
        return analisar_pela_imagem(ferr, projeto, fonte_obj, fonte, msg, prog, cancelar, avisar, auto=True)
    pb, pf = escolher_faixas(base, fonte, fonte_obj.faixa_sinc or 0, fonte_obj.faixa_sinc_base)
    msg(_t("Base: comparando a faixa %s") % base.audios[pb].rotulo())
    msg(_t("Fonte: comparando a faixa %s") % fonte.audios[pf].rotulo())

    msg(_t("Lendo o som da base (só na primeira vez; depois fica guardado)..."))
    avisar({"fase": "audio_base", "texto": _t("Lendo o som da base")})
    try:
        # todas as faixas da base numa passada so: a da analise e o desenho do som de cada uma
        ler_pcm_varias(ferr, base, range(len(base.audios)), cancelar, lambda f: prog(0.30 * f),
                       ao_onda=lambda pos, o: avisar({"fase": "audio_base", "pos": pos, "onda": o}))
    except core.Cancelado:
        raise
    except Exception as e:
        msg(_t("(não deu para ler todas as faixas de uma vez: %s; lendo só a da análise)") % e)
    xa = ler_pcm(ferr, base, pb, cancelar, lambda f: prog(0.30 * f))
    msg(_t("Lendo o som da fonte..."))
    avisar({"fase": "audio_fonte", "texto": _t("Lendo o som da fonte")})
    xb = ler_pcm(ferr, fonte, pf, cancelar, lambda f: prog(0.30 + 0.15 * f))
    ob = onda_de(xb)
    _guardar_onda(fonte, pf, ob)
    avisar({"fase": "audio_fonte", "pos": pf, "onda": ob})
    A = caracteristicas(xa)
    B = caracteristicas(xb)
    W = int(JANELA_S * TAXA)
    casador = Casador(A, W)
    prog(0.5)

    dica = None
    fb, ff = float(base.video.fps or 0), float(fonte.video.fps or 0)
    if fb and ff and abs(ff - 25) < 0.1 and abs(fb - 25) > 0.5:
        dica = 25 / fb
    msg(_t("Medindo a velocidade da fonte..."))
    avisar({"fase": "velocidade", "texto": _t("Medindo a velocidade da fonte")})
    r, nota_r, tabela = detectar_velocidade(A, B, casador, msg=msg, cancelar=cancelar, dica=dica)
    avisar({"fase": "velocidade", "r": r, "texto": _t("Velocidade ×%.4f") % r})
    msg(_t("Velocidade: x%.5f (%s)") % (r, next((d for x, rr, d in tabela if rr == r), "")))
    if nota_r < 0.15:
        msg(_t("ATENÇÃO: a fonte quase não se parece com a base pelo som (semelhança %.2f). Confira se é o mesmo "
            "filme e se a faixa de áudio escolhida é a certa.") % nota_r)
    Br = reamostrar(B, r)
    prog(0.55)

    msg(_t("Procurando cada pedaço da fonte no filme inteiro da base..."))
    casadas = []
    ultimo_aviso = [0.0]

    def ao_janela(j):
        # (inicio e fim na base, inicio na fonte), em segundos
        casadas.append((j["k"] / TAXA, (j["k"] + W) / TAXA, j["u"] / TAXA / r))
        if time.monotonic() - ultimo_aviso[0] > 0.3:
            ultimo_aviso[0] = time.monotonic()
            avisar({"fase": "casando", "janelas": list(casadas), "texto": _t("Encaixando a fonte na base")})
    avisar({"fase": "casando", "janelas": [], "texto": _t("Encaixando a fonte na base")})
    janelas = casar(A, Br, casador, msg, lambda f: prog(0.55 + 0.25 * f), cancelar, ao_janela=ao_janela)
    avisar({"fase": "casando", "janelas": list(casadas), "texto": _t("Encaixando a fonte na base")})
    trs = trechos_de(janelas)
    ok = sum(1 for j in janelas if j["ok"])
    msg(_t("%d de %d janelas casaram (%d trechos com o mesmo atraso).") % (ok, len(janelas), len(trs)))
    if nota_r < SOM_DIFERENTE and (not trs or ok < 0.15 * max(1, len(janelas))):
        # 1.6: o som nao tem nada a ver com o da base (outra musica no mesmo clipe, outra mixagem): vai pela imagem
        msg(_t("O som da fonte é diferente do da base: sincronizando pela imagem."))
        return analisar_pela_imagem(ferr, projeto, fonte_obj, fonte, msg, prog, cancelar, avisar, auto=True)
    difs = diferencas(A, Br, trs, r, A.shape[1])
    # 1.4: o que a fonte tem antes do comeco e depois do fim da base (ex.: o show com mais partes)
    pontas = diferencas_pontas(A, Br, trs)
    difs = [d for d in pontas if d["ponta"] == "inicio"] + difs + [d for d in pontas if d["ponta"] == "fim"]

    # tempos em segundos (fonte: tempo ORIGINAL da fonte; base: tempo do arquivo da base)
    def fonte_s(u):
        return float(u) / TAXA / r

    def base_s(k):
        return float(k) / TAXA

    trechos = [{"fonte_ini": fonte_s(t["u0"]), "fonte_fim": fonte_s(t["u1"]), "base_ini": base_s(t["u0"] + t["d"]),
                "desloc": base_s(t["d"]), "ncc": t["ncc"]} for t in trs]
    cenas = []
    for i, d in enumerate(difs):
        c = {"id": "c%d" % (i + 1), "tipo": d["tipo"], "fonte_ini": fonte_s(d["u0"]), "fonte_fim": fonte_s(d["u1"]),
             "base_t": base_s(d["b0"]), "base_t_fim": base_s(d["b1"]), "d1_s": base_s(d["d1"]),
             "d2_s": base_s(d["d2"]), "confianca": 0.0}
        if d.get("ponta"):
            c["ponta"] = d["ponta"]
        cenas.append(c)
    prog(0.82)
    avisar({"fase": "trechos", "r": r, "trechos": [dict(t) for t in trechos], "fonte_duracao": fonte.duracao,
            "cenas": [dict(c, duracao=(c["fonte_fim"] - c["fonte_ini"]) * r) for c in cenas],
            "texto": _t("%d cena(s) achada(s); conferindo na imagem") % len(
                [c for c in cenas if c["tipo"] in ("extra", "diferente")])})

    asp_b, asp_f = medir_aspectos(ferr, base, fonte, msg, avisar, cancelar)
    asp_proprio, enq, proprio, entrel = medir_imagem(ferr, base, fonte, trechos, r, asp_b, asp_f, msg, avisar,
                                                     cancelar)
    prog(0.88)

    # bordas no quadro exato
    extras = [c for c in cenas if c["tipo"] in ("extra", "diferente")]
    if extras:
        msg(_t("Acertando o começo e o fim de %d cena(s) no quadro exato...") % len(extras))
        filtro_f = imagem.filtro_enquadramento(enq, fonte.video, base.video, enq["base_ativa"])
        pre = imagem.filtro_entrelacamento(entrel, fonte.video)
        filtro_f = (pre + "," + filtro_f) if pre else filtro_f
        # compara so a imagem de verdade (as barras pretas iguais nos dois lados nao contam)
        bx, by, bw, bh = enq["base_ativa"]
        corte = "crop=%d:%d:%d:%d" % (bw, bh, bx, by)
        filtro_f += "," + corte
        filtro_b = corte
        for i, c in enumerate(extras):
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            avisar({"fase": "texto", "texto": _t("Acertando a cena %d de %d no quadro exato") % (i + 1, len(extras))})
            try:
                if c.get("ponta") and c["tipo"] == "extra":
                    # emendada no fim (ou no comeco) da base pelo atraso do som: nao ha quadro da base do outro
                    # lado para comparar; o ponto e o proprio fim (comeco) da base
                    c["confianca"] = 1.0
                else:
                    c["confianca"] = refinar_com_imagem(ferr, base, fonte, c, r, filtro_f, filtro_b, cancelar,
                                                        lados=(("fim",) if c.get("ponta") == "inicio" else
                                                               ("ini",) if c.get("ponta") == "fim" else
                                                               ("ini", "fim")))
            except core.Cancelado:
                raise
            except Exception as e:
                msg(_t("   (não deu para conferir pela imagem a cena %s: %s)") % (c["id"], e))
            if asp_f is not None:
                try:
                    ac = aspecto.analisar_cena(ferr, fonte, c["fonte_ini"], c["fonte_fim"],
                                               {"aspecto": asp_f.para_json(),
                                                "aspecto_base": asp_b.para_json() if asp_b is not None else None},
                                               cancelar=cancelar)
                    c["aspecto"] = ac.para_json()
                    if aspecto.difere_da_fonte(ac, asp_f):
                        msg(_t("   cena %s com outro enquadramento: %s") % (c["id"], ac.descrever()))
                except core.Cancelado:
                    raise
                except Exception as e:
                    msg(_t("   (não deu para medir a proporção da cena %s: %s)") % (c["id"], e))
            avisar({"fase": "cena", "cena": dict(c, duracao=(c["fonte_fim"] - c["fonte_ini"]) * r, refinada=True)})
            prog(0.9 + 0.08 * (i + 1) / len(extras))
    # dessincronia som x imagem da fonte (rip com o audio atrasado, por exemplo)
    avisar({"fase": "texto", "texto": _t("Conferindo a sincronia som × imagem da fonte")})
    av = 0.0
    try:
        bx, by, bw, bh = enq["base_ativa"]
        corte = "crop=%d:%d:%d:%d" % (bw, bh, bx, by)
        f_f = imagem.filtro_enquadramento(enq, fonte.video, base.video, enq["base_ativa"]) + "," + corte
        pre = imagem.filtro_entrelacamento(entrel, fonte.video)
        f_f = (pre + "," + f_f) if pre else f_f
        av, n_av = medir_av(ferr, base, fonte, trechos, r, f_f, corte, cancelar, msg)
        if av != 0.0:
            msg(_t("O som da fonte está %d ms %s em relação à imagem dela: as cenas inseridas vão ser corrigidas.") % (
                round(abs(av) * 1000), _t("atrasado") if av > 0 else _t("adiantado")))
        else:
            msg(_t("Som e imagem da fonte estão em sincronia (medido pela imagem em %d trechos).") % n_av)
            av = 0.0
    except core.Cancelado:
        raise
    except Exception as e:
        msg(_t("(não deu para conferir a sincronia som x imagem da fonte: %s)") % e)
        av = 0.0
    # nivel do som: fonte x base nos trechos casados
    ganho = 0.0
    try:
        ea, eb = energia(xa), reamostrar(energia(xb), r)
        razoes = []
        for t in trs:
            u0, u1 = int(t["u0"]), int(t["u1"])
            ka, kb = int(u0 + t["d"]), int(u1 + t["d"])
            if u1 - u0 < 50 or ka < 0 or kb > len(ea):
                continue
            rb = float(np.sqrt(np.mean(eb[u0:u1] ** 2)))
            ra = float(np.sqrt(np.mean(ea[ka:kb] ** 2)))
            if rb > 1e-4 and ra > 1e-4:
                razoes.append(20 * np.log10(ra / rb))
        if razoes:
            ganho = float(np.clip(np.median(razoes), -12, 12))
    except Exception:
        pass
    acertar_pontas(ferr, projeto, fonte, cenas, r, av)
    cenas = dentro_da_fonte(cenas, fonte, msg)
    for c in cenas:
        c["duracao"] = (c["fonte_fim"] - c["fonte_ini"]) * r
        if "base_quadro" not in c:
            c["base_quadro"] = projeto.quadro_base(c["base_t"])
        if c["tipo"] in ("diferente", "falta") and "base_quadro_fim" not in c:
            c["base_quadro_fim"] = projeto.quadro_base(c["base_t_fim"])
    cobertura = 0.0
    if trechos:
        cobertura = sum(t["fonte_fim"] - t["fonte_ini"] for t in trechos) / max(1e-6, fonte.duracao)
    prog(1.0)
    return {"velocidade": r, "nota_velocidade": nota_r, "faixa_base": pb, "faixa_fonte": pf,
            "trechos": trechos, "cenas": cenas, "enquadramento": enq, "entrelacamento": entrel,
            "enquadramento_proprio": proprio,
            "aspecto": asp_f.para_json() if asp_f is not None else None,
            "aspecto_proprio": asp_proprio.para_json() if asp_proprio is not None else None,
            "aspecto_base": asp_b.para_json() if asp_b is not None else None,
            "ganho_db": ganho, "av_desloc": av, "cobertura": min(1.0, cobertura), "versao": core.VERSAO_NUCLEO,
            "fonte_duracao": fonte.duracao, "quando": time.strftime("%Y-%m-%d %H:%M")}


def dentro_da_fonte(cenas, fonte, msg=None):
    """
    1.4.2: nenhuma cena pede um pedaco da fonte que nao existe. Um arquivo com o som quebrado (ex.: um MKV gravado
    com o som inteiro no fim, que alguns FFmpeg leem com buracos) fazia a analise achar uma "cena extra" de 95 min
    numa fonte de 1h26 - o visor ficava parado no ultimo quadro. Cena que passa do fim e cortada no fim do video
    da fonte (com aviso); cena que comeca depois do fim sai.
    """
    v = fonte.video
    fim = float(fonte.duracao or 0.0)
    if v is not None and getattr(fonte, "n_quadros", None) and v.fps:
        fim = float(v.inicio or 0.0) + fonte.n_quadros / float(v.fps)
    if fim <= 0:
        return cenas
    ok = []
    for c in cenas:
        if c.get("tipo") == "falta":
            ok.append(c)
            continue
        if c["fonte_ini"] >= fim - 0.05:
            if msg:
                msg(_t("Aviso: uma cena começava em %s na fonte, depois do fim dela (%s): ignorada.") % (
                    core.fmt_tempo(c["fonte_ini"]), core.fmt_tempo(fim)))
            continue
        if c["fonte_fim"] > fim + 0.5:
            if msg:
                msg(_t("Aviso: uma cena ia até %s na fonte, mas a fonte acaba em %s: cortada no fim da fonte.") % (
                    core.fmt_tempo(c["fonte_fim"]), core.fmt_tempo(fim)))
            c["fonte_fim"] = fim
            c["cortada_no_fim"] = True
        ok.append(c)
    return ok


def acertar_pontas(ferr, projeto, fonte, cenas, r, av=0.0):
    """
    As cenas das pontas da base no quadro exato (1.4). O fim (comeco) da base e o do VIDEO dela: o ultimo quadro
    medido (medir_video), e nao o fim do som. A cena entra ali, e o pedaco da fonte comeca (acaba) exatamente no
    momento da fonte que corresponde a esse ponto, pelo atraso medido no som (base = r x fonte + atraso) e pela
    imagem da fonte (av_desloc: o som da fonte pode estar fora da imagem dela; a imagem entra pela imagem, como na
    fonte "por cima"). A outra ponta vai ate o primeiro (ultimo) quadro de verdade da fonte.
    """
    if not any(c.get("ponta") for c in cenas):
        return
    try:
        core.medir_video(ferr, fonte)                 # primeiro quadro e numero de quadros da fonte
    except Exception:
        pass
    v = fonte.video
    fps_f = float(v.fps or 25)
    ini_f = float(v.inicio or 0.0)
    fim_f = ini_f + (fonte.n_quadros / fps_f if fonte.n_quadros else float(v.duracao or fonte.duracao or 0.0))
    n_base = core.quadros_totais(projeto.filme)
    for c in cenas:
        ponta = c.get("ponta")
        if not ponta:
            continue
        d = float(c["d1_s"])
        if ponta == "fim":
            q = n_base if c["tipo"] == "extra" else c.get("base_quadro", projeto.quadro_base(c["base_t"]))
            tb = float(projeto.tempo_base(q))
            c["base_t"], c["base_quadro"] = tb, q
            c["fonte_ini"] = (tb - d) / r - av
            c["fonte_fim"] = max(c["fonte_ini"], fim_f)
            if c["tipo"] == "diferente":
                c["base_t_fim"], c["base_quadro_fim"] = float(projeto.tempo_base(n_base)), n_base
        else:
            c["fonte_ini"] = ini_f
            c["base_t"], c["base_quadro"] = float(projeto.tempo_base(0)), 0
            if c["tipo"] == "extra":
                c["base_t_fim"] = c["base_t"]
                c["fonte_fim"] = (c["base_t"] - d) / r - av
            else:
                q = projeto.quadro_base(c["base_t_fim"])
                c["base_t_fim"], c["base_quadro_fim"] = float(projeto.tempo_base(q)), q
                c["fonte_fim"] = (c["base_t_fim"] - d) / r - av
            c["fonte_fim"] = max(c["fonte_ini"], c["fonte_fim"])


def descrever_cena(c, fps=None):
    """Texto de uma cena encontrada para a lista."""
    if c["tipo"] == "extra" and c.get("ponta") in ("inicio", "fim"):
        return _t("Parte a mais de %s %s da base (fonte %s → %s)") % (
            core.fmt_duracao(c["duracao"]), _t("antes do começo") if c["ponta"] == "inicio" else _t("depois do fim"),
            core.fmt_tempo(c["fonte_ini"], 2), core.fmt_tempo(c["fonte_fim"], 2))
    if c["tipo"] == "diferente" and c.get("ponta") in ("inicio", "fim"):
        return _t("%s diferente: base %s → %s, fonte %s → %s") % (
            _t("Começo") if c["ponta"] == "inicio" else _t("Final"), core.fmt_tempo(c["base_t"], 2),
            core.fmt_tempo(c["base_t_fim"], 2), core.fmt_tempo(c["fonte_ini"], 2), core.fmt_tempo(c["fonte_fim"], 2))
    if c["tipo"] == "extra":
        return _t("Cena extra de %s em %s da base (fonte %s → %s)") % (
            core.fmt_duracao(c["duracao"]), core.fmt_tempo(c["base_t"], 2), core.fmt_tempo(c["fonte_ini"], 2),
            core.fmt_tempo(c["fonte_fim"], 2))
    if c["tipo"] == "diferente":
        return _t("Versão diferente: base %s → %s, fonte %s → %s") % (
            core.fmt_tempo(c["base_t"], 2), core.fmt_tempo(c["base_t_fim"], 2), core.fmt_tempo(c["fonte_ini"], 2),
            core.fmt_tempo(c["fonte_fim"], 2))
    return _t("A fonte não tem %s da base em %s") % (core.fmt_duracao(c["base_t_fim"] - c["base_t"]),
                                                  core.fmt_tempo(c["base_t"], 2))
