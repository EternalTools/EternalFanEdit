# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalFanEdit -- sincronia pela IMAGEM (1.6).

Quando a fonte e a base tem a MESMA imagem mas o som e OUTRO (o mesmo videoclipe com outra musica, outra mixagem,
uma versao dublada sem a trilha original...), a sincronia pelo som nao tem o que comparar. Aqui a fonte e encaixada
na base pelos quadros:

  1. Assinatura de cada quadro: a area util (sem barras pretas) reduzida a 48x27 em tons de cinza, sem a media e
     normalizada (a correlacao entre duas assinaturas nao liga para brilho e contraste diferentes, nem para a
     compressao ou o tamanho do arquivo). Quadro "liso" (preto, branco, uma cor so): marcado a parte, porque a
     correlacao dele nao quer dizer nada.
  2. Caminho: para cada quadro da base, qual quadro da fonte (ou nenhum). Programacao dinamica (como o Viterbi do
     EternalDub, mas na imagem): andar quadro a quadro na fonte custa pouco (0, 1 ou 2 quadros por quadro da base:
     acompanha uma fonte um pouco mais lenta ou mais rapida, e os quadros repetidos de filmagens com poucos quadros
     por segundo), PULAR para qualquer lugar da fonte custa um corte (a base pode ter a imagem da fonte em outra
     ordem, repetida, com pedacos a menos ou a mais), e "nenhum quadro da fonte" vale um limiar fixo de semelhanca.
     Um quadro preto que so a base tem (um "flash" da edicao) puxa para "nenhum": a base continua aparecendo ali.
  3. Trechos: cada pedaco seguido do caminho vira trechos de deslocamento constante (base = fonte + desloc). Quando
     a fonte anda um pouco mais devagar ou mais depressa num pedaco, ele e dividido onde o deslocamento muda um
     quadro (um quadro repetido ou pulado na emenda, como faria um "slow"/"fast" de edicao).

1.7 (quadros iguais mais bem achados):
  4. Reenquadramento: a edicao da base pode ter ampliado ou deslocado uma cena (no Telepath, uma cena inteira 3%
     para o lado: semelhanca 0,85, abaixo do limiar, e a cena toda ficava com a imagem da base). Os quadros que o
     caminho nao casou sao procurados de novo comparando com a fonte ampliada (1,00 / 1,06 / 1,12) e deslocada
     (-3% / 0 / +3% na horizontal e na vertical): 27 jeitos. A assinatura e tirada de uma captura de 96x54 (com
     folga para ampliar e deslocar). O caminho e refeito com a melhor semelhanca de cada par (o jeito "igual"
     continua valendo um pouco mais).
  5. Cena inteira: um trecho casado e esticado para os lados, quadro a quadro, na mesma reta (mesmo deslocamento e
     velocidade), enquanto a cena continua (sem corte na base nem na fonte) e o quadro ainda e parecido
     (QUADRO_ESTENDER, mais baixo que o do caminho): sem a qualidade trocando do nada no meio de uma cena (o comeco
     de um movimento rapido, um desfoque, um efeito da edicao em poucos quadros).
  6. De tras para frente: a edicao pode tocar um pedaco ao contrario (o "vai e volta" do vaporwave: no Telepath, a
     cena vai ate o fim e volta, 2x mais rapido). O caminho so anda para frente; depois dele, as pontas dos pedacos
     sao seguidas tambem para tras na fonte, e os quadros sem par cujo melhor quadro da fonte anda para tras viram
     trechos "ao contrario" (velocidade negativa: a fonte e tocada de tras para frente nesse pedaco).

O resultado tem o mesmo formato da analise pelo som (trechos, enquadramento, entrelacamento...), com
"sinc": "imagem": a fonte "por cima" troca so a IMAGEM; o som continua o da base o tempo todo (EternalFanEdit_render).
"""
import math
import os
import time

import numpy as np

import EternalFanEdit_core as core
from EternalFanEdit_idioma import _t

VERSAO_VISUAL = "2"
LARG, ALT = 48, 27               # assinatura de cada quadro
CAPT_L, CAPT_A = 96, 54          # captura (2x), com folga para ampliar/deslocar (1.7)
LISO = 4.0                       # desvio padrao (0..255) abaixo disso = quadro liso (preto, branco, cor unica)
LIMIAR = 0.92                    # semelhanca do "nenhum quadro da fonte" (casado de verdade: 0,95 a 1,00)
CORTE = 0.6                      # custo de um pulo (corte) no caminho: ~8 quadros de casamento bom pagam um corte
PASSO_FORA = 0.02                # custo por quadro de andar diferente do esperado (fonte mais lenta/rapida)
MIN_TRECHO_S = 0.25              # pedacos casados mais curtos que isso ficam na base
QUADRO_OK = 0.90                 # semelhanca minima de CADA quadro de um trecho (um fade, um flash ou um corte que so
#                                  um dos dois tem fica com a base)
BRILHO = (0.7, 1.43)             # e o brilho medio dos dois quadros nessa proporcao (o fade para o preto da edicao)
MAX_CELULAS = 2.0e8              # base x fonte (em quadros analisados): acima disso, analisa 1 a cada k quadros
# 1.7: reenquadramento (zoom, deslocamento em fracao da largura/altura). O primeiro e o "igual".
VARIANTES = [(1.0, 0.0, 0.0)] + [(z, dx, dy) for z in (1.0, 1.06, 1.12) for dx in (-0.03, 0.0, 0.03)
                                 for dy in (-0.03, 0.0, 0.03) if (z, dx, dy) != (1.0, 0.0, 0.0)]
PENA_VARIANTE = 0.01             # um jeito reenquadrado vale um pouco menos que o igual (desempate)
MAX_CONTAS_RESGATE = 3.0e12      # base nao casada x fonte x jeitos x 1296: acima disso, menos jeitos
QUADRO_ESTENDER = 0.85           # semelhanca minima para esticar um trecho dentro da mesma cena (1.7)
CORTE_CENA = 0.6                 # dois quadros seguidos com semelhanca abaixo disso: corte de cena
MIN_CONTRARIO = 6                # quadros seguidos para virar um pedaco ao contrario (1.7)


# ============================================================ assinaturas
def _arq_cache(filme, area):
    return core.CACHE_DIR / (core.chave_arquivo(filme.caminho, "visual%s_%d_%d_%d_%d" % (
        VERSAO_VISUAL, *[int(x) for x in area]), 0) + ".npz")


def _pesos(n_saida, n_entrada, tam, centro):
    """
    Matriz (n_saida x n_entrada) que amostra uma janela de `tam` pixels em volta de `centro` (bilinear, 2 pontos por
    pixel de saida, na media): uma dimensao do reenquadramento.
    """
    pos = np.clip((centro - tam / 2.0) + (np.arange(2 * n_saida) + 0.5) * tam / (2 * n_saida) - 0.5, 0,
                  n_entrada - 1.001)
    p0 = np.floor(pos).astype(int)
    f = pos - p0
    W = np.zeros((2 * n_saida, n_entrada), np.float64)
    W[np.arange(2 * n_saida), p0] = 1 - f
    W[np.arange(2 * n_saida), p0 + 1] += f
    return (W.reshape(n_saida, 2, n_entrada).mean(axis=1)).astype(np.float32)


def amostrar(G, variante=(1.0, 0.0, 0.0), bloco=4096):
    """
    Assinaturas (n, 48*27) float32 (media 0, norma 1) das capturas G (n, 54, 96) uint8, com a imagem ampliada
    `zoom` vezes em volta do centro e deslocada (dx, dy) (fracao da largura/altura): a janela do mesmo pedaco da
    imagem, amostrada (bilinear, 2x2 pontos por pixel da assinatura; separavel: duas multiplicacoes de matrizes).
    (1, 0, 0) = a imagem inteira (a media de cada 2x2 da captura).
    """
    zoom, dx, dy = variante
    n, h, w = G.shape
    Wx = _pesos(LARG, w, w / zoom, w / 2.0 + dx * w)          # (48, 96)
    Wy = _pesos(ALT, h, h / zoom, h / 2.0 + dy * h)           # (27, 54)
    res = np.empty((n, LARG * ALT), np.float32)
    for i in range(0, n, bloco):
        g = G[i:i + bloco].astype(np.float32)
        I = np.matmul(Wy, np.matmul(g, Wx.T)).reshape(len(g), -1)
        I -= I.mean(axis=1, keepdims=True)
        I /= np.maximum(np.linalg.norm(I, axis=1, keepdims=True), 1e-3)
        res[i:i + bloco] = I
    return res


def assinaturas(ferr, filme, area=None, cancelar=None, prog=None):
    """
    (S, desvio, media, tempos, G): S (n, 48*27) float32 normalizada (media 0, norma 1); desvio e media do quadro
    (0..255); tempos = horario de cada quadro no arquivo (inicio + i/fps, como no resto do programa); G = a captura
    (n, 54, 96) uint8, para as comparacoes reenquadradas (1.7). `area` = (x, y, w, h) da imagem util (sem barras).
    Guardado no cache.
    """
    v = filme.video
    if v is None:
        raise core.ErroFanEdit(_t("Sem vídeo: %s") % filme.caminho)
    area = tuple(int(x) for x in (area or (0, 0, v.largura, v.altura)))
    arq = _arq_cache(filme, area)
    if arq.is_file():
        try:
            z = np.load(arq)
            return z["S"], z["desvio"], z["media"], z["t"], z["G"]
        except Exception:
            pass
    x, y, w, h = area
    filtro = []
    if (w, h) != (v.largura, v.altura):
        filtro.append("crop=%d:%d:%d:%d" % (w, h, x, y))
    filtro.append("scale=%d:%d:flags=area,format=gray" % (CAPT_L, CAPT_A))
    cmd = [ferr.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", filme.caminho, "-map", "0:v:0", "-an",
           "-sn", "-dn", "-vf", ",".join(filtro), "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    tam = CAPT_L * CAPT_A
    partes = []
    total = max(1, int((filme.duracao or 1) * float(v.fps or 25)))
    lidos = [0]

    def chegou(d):
        partes.append(d)
        lidos[0] += len(d)
        if prog:
            prog(min(1.0, lidos[0] / float(tam * total)))
    rc, err = core.executar(cmd, chegou, cancelar, bloco=1 << 20)
    dados = b"".join(partes)
    n = len(dados) // tam
    if rc != 0 or n == 0:
        raise core.ErroFanEdit(_t("Não deu para ler os quadros de %s:\n%s") % (filme.nome(), (err or "").strip()[-600:]))
    G = np.frombuffer(dados[:n * tam], np.uint8).reshape(n, CAPT_A, CAPT_L).copy()
    partes.clear()
    del dados
    # a assinatura "igual": 48x27 (media de 2x2 da captura)
    q = G.reshape(n, ALT, 2, LARG, 2).astype(np.float32).mean(axis=(2, 4)).reshape(n, -1)
    media = q.mean(axis=1)
    q -= media[:, None]
    norma = np.linalg.norm(q, axis=1)
    desvio = norma / math.sqrt(LARG * ALT)
    S = (q / np.maximum(norma, 1e-3)[:, None]).astype(np.float32)
    t = float(v.inicio or 0.0) + np.arange(n, dtype=np.float64) / float(v.fps or 25)
    try:
        core.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = str(arq) + ".tmp.npz"
        np.savez(tmp, S=S, desvio=desvio.astype(np.float32), media=media.astype(np.float32), t=t, G=G)
        os.replace(tmp, arq)
    except OSError:
        pass
    return S, desvio.astype(np.float32), media.astype(np.float32), t, G


# ============================================================ o caminho (programacao dinamica)
def semelhancas(A, B, i0, i1):
    """Linhas [i0, i1) da matriz de semelhanca base x fonte (correlacao das assinaturas)."""
    return A[i0:i1] @ B.T


def emissao(C, la, lb, ma, mb):
    """
    O quanto cada par (quadro da base, quadro da fonte) vale no caminho. Dois quadros lisos parecidos (os dois
    pretos): um pouco abaixo do "nenhum" (nao atraem o caminho, mas tambem nao o quebram). Um liso e o outro nao
    (o flash preto que so a base tem): -1, o caminho sai para "nenhum" e a base aparece ali.
    """
    E = C.astype(np.float32, copy=True)
    if la.any() or lb.any():
        um = la[:, None] | lb[None, :]
        dois = la[:, None] & lb[None, :] & (np.abs(ma[:, None] - mb[None, :]) < 16)
        E[um] = -1.0
        E[dois] = LIMIAR - 0.01
    return E


def caminho(A, B, la, lb, ma, mb, passo_esperado=1.0, cancelar=None, prog=None, sem=None):
    """
    Para cada quadro da base (linha de A), o quadro da fonte (linha de B) ou -1 (nenhum). Programacao dinamica:
    estados = quadro da fonte + "nenhum". Continuar: a fonte anda 0..K quadros (custo PASSO_FORA x a diferenca para
    o passo esperado); pular para qualquer lugar (ou para "nenhum"): CORTE. Devolve o quadro da fonte de cada quadro
    da base (-1 = nenhum). sem(i0, i1): as linhas [i0, i1) da semelhanca (padrao: semelhancas(A, B, ...)).
    """
    sem = sem or (lambda i0, i1: semelhancas(A, B, i0, i1))
    N, M = len(A), len(B)
    K = max(2, int(math.ceil(2 * passo_esperado)))
    pen = np.array([PASSO_FORA * abs(k - passo_esperado) for k in range(K + 1)], np.float32)
    volta = np.zeros((N, M), np.uint8)          # 0..K: andou k; 254: veio de um pulo; 255: veio de "nenhum"
    de_onde = np.zeros(N, np.int64)             # o estado de onde veio um pulo nesta linha (-1 = nenhum)
    nenhum_volta = np.zeros(N, np.int8)         # "nenhum" veio de: 0 = nenhum, 1 = de um quadro (corte)
    nenhum_de = np.zeros(N, np.int64)
    ant = np.full(M, -1e9, np.float32)
    ant_nenhum = 0.0
    bloco = 256
    E = None
    for i in range(N):
        if i % bloco == 0:
            if cancelar is not None and cancelar.is_set():
                raise core.Cancelado()
            i1 = min(N, i + bloco)
            E = emissao(sem(i, i1), la[i:i1], lb, ma[i:i1], mb)
            if prog:
                prog(i / float(N))
        e = E[i % bloco]
        if i == 0:
            cur = e.copy()
            volta[0, :] = 254
            de_onde[0] = -1
            cur_nenhum = LIMIAR
            nenhum_volta[0] = 0
        else:
            jm = int(np.argmax(ant))
            melhor, origem = (float(ant[jm]), jm) if ant[jm] > ant_nenhum else (ant_nenhum, -1)
            cont = ant - pen[0]
            escolha = np.zeros(M, np.uint8)
            for k in range(1, K + 1):
                c = np.full(M, -1e9, np.float32)
                c[k:] = ant[:-k] - pen[k]
                m = c > cont
                cont = np.where(m, c, cont)
                escolha[m] = k
            pulo = melhor - CORTE
            m = pulo > cont
            cur = np.where(m, pulo, cont) + e
            escolha[m] = 254 if origem >= 0 else 255
            volta[i] = escolha
            de_onde[i] = origem
            # "nenhum": continua nenhum de graca; sair de um quadro para nenhum custa um corte
            if ant_nenhum >= float(ant[jm]) - CORTE:
                cur_nenhum, nenhum_volta[i] = ant_nenhum + LIMIAR, 0
            else:
                cur_nenhum, nenhum_volta[i] = float(ant[jm]) - CORTE + LIMIAR, 1
                nenhum_de[i] = jm
        ant, ant_nenhum = cur.astype(np.float32), cur_nenhum
    # volta pelo caminho
    js = np.full(N, -1, np.int64)
    j = int(np.argmax(ant))
    estado = j if ant[j] > ant_nenhum else -1
    for i in range(N - 1, -1, -1):
        js[i] = estado
        if i == 0:
            break
        if estado < 0:
            estado = int(nenhum_de[i]) if nenhum_volta[i] == 1 else -1
        else:
            k = int(volta[i, estado])
            if k == 254:
                estado = int(de_onde[i])
            elif k == 255:
                estado = -1
            else:
                estado = estado - k
    return js


# ============================================================ reenquadramento (1.7)
class Semelhanca:
    """
    Semelhanca de pares (quadro da base, quadro da fonte), com a fonte reenquadrada quando o jeito "igual" nao basta:
    pares(ia, jb) -> (semelhanca, indice do jeito em VARIANTES). Os jeitos so sao calculados para os pares abaixo
    de 0,95 (os outros ja sao o mesmo quadro).
    """

    def __init__(self, A, B, GB, variantes=None):
        self.A, self.B, self.GB = A, B, GB
        self.variantes = VARIANTES if variantes is None else variantes

    def pares(self, ia, jb):
        ia, jb = np.asarray(ia, np.int64), np.asarray(jb, np.int64)
        c = np.einsum("ij,ij->i", self.A[ia], self.B[jb])
        qual = np.zeros(len(ia), np.int64)
        baixo = np.nonzero(c < 0.95)[0]
        if len(baixo) and self.GB is not None and len(self.variantes) > 1:
            Ab, Gb = self.A[ia[baixo]], self.GB[jb[baixo]]
            for k, v in enumerate(self.variantes[1:], 1):
                cv = np.einsum("ij,ij->i", Ab, amostrar(Gb, v)) - PENA_VARIANTE
                m = cv > c[baixo]
                c[baixo[m]] = cv[m]
                qual[baixo[m]] = k
        return c, qual

    def __call__(self, ia, jb):
        return self.pares(ia, jb)[0]


def resgatar(A, B, GB, linhas, cancelar=None, prog=None, msg=None):
    """
    As linhas da base que o caminho nao casou, comparadas de novo com a fonte reenquadrada (VARIANTES: ampliada e
    deslocada). Devolve (Sm, qual): a melhor semelhanca de cada par (len(linhas) x len(B)) e o jeito; ou None quando
    seria conta demais (filmes muito longos com muita coisa sem casar).
    """
    n, M = len(linhas), len(B)
    if n == 0 or n * M > 6e7:
        if n and msg:
            msg(_t("(muita coisa sem casar para procurar reenquadrada: %d × %d quadros; ficou só a comparação direta)")
                % (n, M))
        return None
    nv = max(1, min(len(VARIANTES), int(MAX_CONTAS_RESGATE / (float(n) * M * LARG * ALT))))
    if nv < len(VARIANTES) and msg:
        msg(_t("(arquivos longos: procurando a imagem reenquadrada de %d jeitos, e não de %d)") % (nv, len(VARIANTES)))
    Ar = A[linhas]
    Sm = Ar @ B.T
    qual = np.zeros(Sm.shape, np.uint8)
    for k, v in enumerate(VARIANTES[1:nv], 1):
        if cancelar is not None and cancelar.is_set():
            raise core.Cancelado()
        Sv = Ar @ amostrar(GB, v).T
        Sv -= PENA_VARIANTE
        m = Sv > Sm
        Sm[m] = Sv[m]
        qual[m] = k
        if prog:
            prog(k / float(max(1, nv - 1)))
    return Sm, qual


def cortes(S):
    """Para cada i, a semelhanca entre o quadro i e o i+1 (o ultimo: 1). Abaixo de CORTE_CENA = corte de cena."""
    adj = np.ones(len(S), np.float32)
    if len(S) > 1:
        adj[:-1] = np.einsum("ij,ij->i", S[:-1], S[1:])
    return adj


def estender(js, ta, tb, fps_b, la, lb, ma, mb, adj_a, adj_b, C_de):
    """
    1.7: cada pedaco casado e esticado para os lados na mesma reta (o deslocamento e a velocidade das pontas),
    quadro a quadro, enquanto: o quadro da base nao e liso; nao ha corte de cena na base nem na fonte; o quadro da
    fonte existe e anda 0..3 quadros; e a semelhanca (com reenquadramento) passa de QUADRO_ESTENDER, com o brilho
    perto. Assim a imagem da fonte cobre a cena inteira, sem trocar de qualidade no meio dela por uns quadros um
    pouco menos parecidos (desfoque de movimento, um efeito da edicao). Devolve (js novo, quantos quadros a mais).
    """
    js = js.copy()
    N, M = len(js), len(tb)
    pedacos, i = [], 0
    while i < N:
        if js[i] < 0:
            i += 1
            continue
        a = i
        i += 1
        while i < N and js[i] >= 0 and 0 <= js[i] - js[i - 1] <= 3:
            i += 1
        pedacos.append((a, i))
    t0b = float(tb[0])
    mais = 0

    def reta(idx):
        x, y = ta[idx], tb[js[idx]]
        if len(idx) >= 8:
            v, c = np.polyfit(x - x[0], y, 1)
            if 0.3 <= v <= 3.0 and abs(v - 1.0) >= MESMO_RITMO:
                return float(v), float(c) - float(v) * float(x[0])
        return 1.0, float(np.median(y - x))

    def passo(i, ant, v, c, para_frente):
        if la[i]:
            return None
        if (adj_a[i - 1] if para_frente else adj_a[i]) < CORTE_CENA:
            return None
        j = int(round((v * float(ta[i]) + c - t0b) * fps_b))
        if not (0 <= j < M) or lb[j]:
            return None
        d = (j - ant) if para_frente else (ant - j)
        if not (0 <= d <= 3):
            return None
        lo, hi = (ant, j) if para_frente else (j, ant)
        if hi > lo and float(adj_b[lo:hi].min()) < CORTE_CENA:
            return None
        razao = (ma[i] + 5.0) / (mb[j] + 5.0)
        if not (BRILHO[0] <= razao <= BRILHO[1]):
            return None
        if float(C_de(np.array([i]), np.array([j]))[0]) < QUADRO_ESTENDER:
            return None
        return j

    for a, b in pedacos:
        if (b - a) < 4:
            continue                               # pedaco curto demais para dar a reta
        v, c = reta(np.arange(max(a, b - 30), b))
        i, ant = b, int(js[b - 1])
        while i < N and js[i] < 0:
            j = passo(i, ant, v, c, True)
            if j is None:
                break
            js[i], ant, i, mais = j, j, i + 1, mais + 1
        v, c = reta(np.arange(a, min(b, a + 30)))
        i, ant = a - 1, int(js[a])
        while i >= 0 and js[i] < 0:
            j = passo(i, ant, v, c, False)
            if j is None:
                break
            js[i], ant, i, mais = j, j, i - 1, mais + 1
    return js, mais


def ao_contrario(js, ta, la, lb, ma, mb, adj_a, adj_b, C_de, melhor=None):
    """
    1.7: pedacos que a base mostra de TRAS PARA FRENTE (a fonte voltando). Duas maneiras:
      - seguindo: na ponta final de um pedaco casado, a base continua (sem corte) e a fonte VOLTA: o quadro seguinte
        e procurado entre 0 e 4 quadros para tras (o mais parecido), enquanto passar de QUADRO_ESTENDER sem corte
        na fonte; o mesmo no comeco de um pedaco (a base vinha voltando ate ali);
      - sozinhos: `melhor` = (j, semelhanca) do melhor quadro da fonte de cada quadro da base (ou None); quadros sem
        par cujo melhor anda para tras (0 a 4 quadros por quadro, pelo menos um passo de verdade), com semelhanca de
        pelo menos LIMIAR.
    Pedacos com menos de MIN_CONTRARIO quadros, ou que nao andam para tras de verdade, sao desfeitos. Devolve (js,
    quantos quadros a mais).
    """
    js = js.copy()
    N, M = len(js), len(lb)
    mais = 0

    def ok_par(i, j, ant):
        if la[i] or not (0 <= j < M) or lb[j]:
            return False
        lo, hi = min(ant, j), max(ant, j)
        if hi > lo and float(adj_b[lo:hi].min()) < CORTE_CENA:
            return False
        razao = (ma[i] + 5.0) / (mb[j] + 5.0)
        return BRILHO[0] <= razao <= BRILHO[1]

    def seguir(i0, ant, passo_base, sinal):
        """Da base i0 em diante (passo_base = +1 ou -1), a fonte andando `sinal` (-1 = voltando)."""
        novos, i = [], i0
        while 0 <= i < N and js[i] < 0:
            vizinho = i - 1 if passo_base > 0 else i
            if not (0 <= vizinho < N - 1) or adj_a[vizinho] < CORTE_CENA:
                break
            cand = [ant + sinal * d for d in range(0, 5) if 0 <= ant + sinal * d < M]
            cand = [j for j in cand if ok_par(i, j, ant)]
            if not cand:
                break
            c = C_de(np.full(len(cand), i), np.array(cand))
            k = int(np.argmax(c))
            if float(c[k]) < QUADRO_ESTENDER:
                break
            novos.append((i, cand[k]))
            ant = cand[k]
            i += passo_base
        return novos

    def aceitar(novos):
        nonlocal mais
        if len(novos) < MIN_CONTRARIO:
            return
        j = [x[1] for x in novos]
        if abs(j[-1] - j[0]) < max(2, len(novos) // 4):
            return                                    # quase parado: nao e um "ao contrario" de verdade
        for i, jj in novos:
            js[i] = jj
        mais += len(novos)

    # 1) seguindo as pontas dos pedacos casados
    i = 0
    pedacos = []
    while i < N:
        if js[i] < 0:
            i += 1
            continue
        a = i
        i += 1
        while i < N and js[i] >= 0 and abs(int(js[i]) - int(js[i - 1])) <= 3:
            i += 1
        pedacos.append((a, i))
    for a, b in pedacos:
        if b < N and js[b] < 0:
            aceitar(seguir(b, int(js[b - 1]), +1, -1))     # a base continua e a fonte volta
        if a > 0 and js[a - 1] < 0:
            aceitar(seguir(a - 1, int(js[a]), -1, +1))     # antes daqui, a fonte vinha voltando ate js[a]
    # 2) sozinhos: quadros sem par, na mesma cena da base, cujo melhor quadro da fonte vai voltando. O melhor de
    #    cada quadro e ruidoso (quadros repetidos, quadros quase iguais): vale a reta que passa por eles
    if melhor is not None:
        jm, cm = melhor
        i = 0
        while i < N:
            if js[i] >= 0 or la[i] or jm[i] < 0 or cm[i] < LIMIAR:
                i += 1
                continue
            g = [i]
            i += 1
            while i < N and js[i] < 0 and not la[i] and adj_a[i - 1] >= CORTE_CENA:
                if jm[i] >= 0 and cm[i] >= LIMIAR:
                    g.append(i)
                i += 1
            if len(g) < MIN_CONTRARIO:
                continue
            x = np.array(g, np.float64)
            y = jm[g].astype(np.float64)
            bom = np.ones(len(g), bool)
            inc, c0 = 0.0, 0.0
            for _ in range(3):
                if bom.sum() < MIN_CONTRARIO:
                    break
                inc, c0 = np.polyfit(x[bom], y[bom], 1)
                bom = np.abs(y - (inc * x + c0)) <= 4.0
            # o melhor de cada quadro so da a reta; quem decide e a semelhanca de cada quadro na reta (abaixo)
            if bom.mean() < 0.6 or not (-4.0 <= inc <= -0.3):
                continue
            novos = []
            for q in range(g[0], g[-1] + 1):
                j = int(round(inc * q + c0))
                if js[q] >= 0 or not (0 <= j < M) or (novos and not ok_par(q, j, novos[-1][1])) or \
                        (not novos and (la[q] or lb[j])) or float(C_de(np.array([q]), np.array([j]))[0]) < QUADRO_ESTENDER:
                    aceitar(novos)
                    novos = []
                    continue
                novos.append((q, j))
            aceitar(novos)
    return js, mais


# ============================================================ trechos
MESMO_RITMO = 0.004              # fonte e base no mesmo ritmo: |velocidade - 1| abaixo disso (~1 quadro em 8 s)


def _retas(x, y, tol, minimo=10):
    """
    Divide a serie (x, y) em pedacos que uma reta acompanha a menos de `tol` (robusto: os quadros repetidos fazem o
    caminho escorregar um ou dois quadros para os lados). Devolve [(i0, i1, inclinacao, intercepto)].
    """
    n = len(x)
    if n < 2:
        return [(0, n, 0.0, float(y[0]) if n else 0.0)]
    bom = np.ones(n, bool)
    p = np.polyfit(x, y, 1) if n >= 2 else (0.0, float(y[0]))
    for _ in range(3):
        res = y - np.polyval(p, x)
        lim = max(tol, 2.5 * float(np.median(np.abs(res[bom]))) if bom.any() else tol)
        bom = np.abs(res) <= lim
        if bom.sum() >= 4:
            p = np.polyfit(x[bom], y[bom], 1)
    res = np.abs(y - np.polyval(p, x))
    # cabe numa reta: 90% dos pontos a menos de tol (os outros sao quadros repetidos fora do lugar)
    if n < 2 * minimo or float(np.percentile(res, 90)) <= tol:
        return [(0, n, float(p[0]), float(p[1]))]
    # nao cabe (a velocidade muda no meio): divide onde a reta erra mais, longe das pontas
    suav = np.convolve(res, np.ones(5) / 5.0, mode="same")
    k = int(np.argmax(suav[minimo:n - minimo])) + minimo
    esq = _retas(x[:k], y[:k], tol, minimo)
    dir_ = _retas(x[k:], y[k:], tol, minimo)
    return esq + [(a + k, b + k, s, c) for a, b, s, c in dir_]


def conferir_quadros(js, C_de, la, lb, ma, mb):
    """
    O caminho quadro a quadro: o caminho atravessa um ou dois quadros diferentes (um flash, o comeco de um fade, um
    corte que a fonte tem um quadro antes) para nao pagar dois cortes. Aqui cada quadro tem de valer por si: parecido
    (QUADRO_OK), os dois lisos ou nenhum, e o brilho perto (BRILHO). Os que nao valem ficam com a base (-1).
    """
    js = js.copy()
    i = np.nonzero(js >= 0)[0]
    if not len(i):
        return js
    j = js[i]
    c = C_de(i, j)
    dois_lisos = la[i] & lb[j]
    um_liso = la[i] ^ lb[j]
    razao = (ma[i] + 5.0) / (mb[j] + 5.0)
    # dois lisos (tela preta com tela preta) nao vira trecho: preto e preto nas duas, e a base ja tem; e um trecho so
    # de preto nao tem como saber onde a imagem volta (ficaria um quadro da fonte com imagem sobre o preto da base)
    ok = (c >= QUADRO_OK) & ~um_liso & ~dois_lisos & (razao >= BRILHO[0]) & (razao <= BRILHO[1])
    js[i[~ok]] = -1
    return js


def trechos_do_caminho(js, ta, tb, C_de, fps_b, V_de=None):
    """
    Os pedacos seguidos do caminho viram trechos {fonte_ini, fonte_fim, base_ini, desloc, ncc[, r]}: tempo da base =
    r * tempo da fonte + desloc. Num pedaco em que a edicao da base acelerou ou desacelerou a imagem (um "slow"),
    o ritmo e seguido por retas: cada uma vira um trecho com a sua velocidade (r); no mesmo ritmo, r = 1.
    1.7: um pedaco em que a fonte VOLTA vira um trecho com r NEGATIVO (a fonte de tras para frente): o tempo da
    base continua r * tempo da fonte + desloc; fonte_fim e o tempo da fonte no comeco do trecho (base_ini) e
    fonte_ini o do fim.
    V_de(ia, jb) -> (semelhanca, jeito): 1.7, o trecho casado com a fonte reenquadrada ganha "variante"
    [zoom, dx, dy] (o jeito da maioria dos quadros).
    """
    N = len(js)
    fd_a = float(ta[1] - ta[0]) if len(ta) > 1 else 1 / 30.0
    fd_b = 1.0 / fps_b
    res = []
    i = 0
    while i < N:
        if js[i] < 0:
            i += 1
            continue
        a = i
        i += 1
        # seguido: a fonte nao pula mais de 3 quadros entre dois quadros da base, sempre para o mesmo lado (para
        # frente ou, 1.7, para tras)
        sentido = 0
        while i < N and js[i] >= 0:
            d = int(js[i]) - int(js[i - 1])
            if abs(d) > 3 or (sentido > 0 and d < 0) or (sentido < 0 and d > 0):
                break
            if d and not sentido:
                sentido = 1 if d > 0 else -1
            i += 1
        b = i
        if (b - a) * fd_a < MIN_TRECHO_S:
            continue
        x = ta[a:b] - ta[a]
        y = tb[js[a:b]]
        for i0, i1, v, c in _retas(x, y, 1.5 * fd_b):
            if (i1 - i0) * fd_a < MIN_TRECHO_S:
                continue
            idx = np.arange(a + i0, a + i1)
            b0 = float(ta[idx[0]])
            b1 = float(ta[idx[-1]]) + fd_a
            if sentido < 0 and v < -0.05:
                # ao contrario (1.7): no mesmo ritmo (-1) ou com a velocidade dele
                if abs(v + 1.0) < MESMO_RITMO:
                    v = -1.0
                    f0 = float(np.median(y[i0:i1] + x[i0:i1])) - (b0 - ta[a])
                else:
                    f0 = v * (b0 - ta[a]) + c
            elif abs(v - 1.0) < MESMO_RITMO or v <= 0.05:
                v = 1.0
                o = float(np.median(y[i0:i1] - x[i0:i1])) - 0.0
                f0 = o + (b0 - ta[a])          # tempo da fonte no comeco
            else:
                f0 = v * (b0 - ta[a]) + c
            # o comeco cai exatamente num quadro da fonte (o mais perto do que o caminho achou)
            f0 = float(tb[0]) + round((f0 - float(tb[0])) * fps_b) / fps_b
            # 1.7: a reta nao passa do que o caminho achou. Nas pontas, o quadro que a reta da para cada quadro da
            # base tem de estar entre os do pedaco (um quadro de folga) e ser parecido: no Telepath, uma reta com
            # velocidade 1,05 passava do ultimo quadro da cena e punha um quadro PRETO da fonte (depois do corte)
            # no lugar do quadro da base
            jj = js[idx]
            pred = np.rint((f0 + (ta[idx] - b0) * v - float(tb[0])) * fps_b).astype(np.int64)
            ok = (pred >= max(0, int(jj.min()) - 1)) & (pred <= min(len(tb) - 1, int(jj.max()) + 1))
            if ok.any():
                ok[ok] = np.asarray(C_de(idx[ok], pred[ok])) >= QUADRO_ESTENDER
            bons = np.nonzero(ok)[0]
            if not len(bons) or (bons[-1] + 1 - bons[0]) * fd_a < MIN_TRECHO_S:
                continue
            if bons[0] > 0 or bons[-1] + 1 < len(idx):
                idx = idx[bons[0]:bons[-1] + 1]
                f0 = f0 + (float(ta[idx[0]]) - b0) * v
                f0 = float(tb[0]) + round((f0 - float(tb[0])) * fps_b) / fps_b
                b0 = float(ta[idx[0]])
                b1 = float(ta[idx[-1]]) + fd_a
            f1 = f0 + (b1 - b0) * v
            r = 1.0 / v
            if V_de is not None:
                cc, qual = V_de(idx, js[idx])
                ncc = float(np.mean(cc))
                k = int(np.bincount(qual, minlength=len(VARIANTES)).argmax())
            else:
                ncc, k = float(np.mean(C_de(idx, js[idx]))), 0
            if v < 0:
                if f1 < 0:
                    continue                   # voltaria para antes do comeco da fonte
                t = {"fonte_ini": f1, "fonte_fim": f0, "base_ini": b0, "desloc": b0 - r * f0, "ncc": ncc}
            else:
                t = {"fonte_ini": f0, "fonte_fim": f1, "base_ini": b0, "desloc": b0 - r * f0, "ncc": ncc}
            if k:
                t["variante"] = list(VARIANTES[k])
            if v != 1.0:
                t["r"] = r
            res.append(t)
    return res


# ============================================================ analise completa
def analisar_imagem(ferr, projeto, fonte_obj, fonte, msg=None, prog=None, cancelar=None, avisar=None,
                    medir_enquadramento=None, areas=None):
    """
    Analise de uma fonte contra a base PELA IMAGEM. Devolve o mesmo dict da analise pelo som (velocidade 1, trechos,
    enquadramento, entrelacamento...) com "sinc": "imagem" e sem cenas (a fonte so troca a imagem onde casa).
    medir_enquadramento(trechos, r) -> dict com enquadramento & cia. (o mesmo da analise pelo som).
    areas: (area util da base, area util da fonte) ja medidas; None = mede aqui.
    """
    import EternalFanEdit_aspecto as aspecto
    msg = msg or (lambda m: None)
    prog = prog or (lambda f: None)
    avisar = avisar or (lambda d: None)
    base = projeto.filme
    if base.video is None or fonte.video is None:
        raise core.ErroFanEdit(_t("Para sincronizar pela imagem, a base e a fonte precisam ter vídeo."))
    t_ini = time.monotonic()
    avisar({"fase": "texto", "texto": _t("Medindo a área útil das imagens")})
    area_b, area_f = areas if areas else (None, None)
    try:
        if areas:
            pass
        else:
            area_b = aspecto.analisar(ferr, base, esperado=0.0, cancelar=cancelar).area
            area_f = aspecto.analisar(ferr, fonte, esperado=0.0, cancelar=cancelar).area
    except core.Cancelado:
        raise
    except Exception as e:
        msg(_t("(não deu para medir as barras pretas: %s; comparando o quadro inteiro)") % e)
    prog(0.05)
    msg(_t("Lendo os quadros da base (só na primeira vez; depois fica guardado)..."))
    avisar({"fase": "texto", "texto": _t("Lendo os quadros da base")})
    A, da, ma, ta, GA = assinaturas(ferr, base, area_b, cancelar, lambda f: prog(0.05 + 0.2 * f))
    msg(_t("Lendo os quadros da fonte..."))
    avisar({"fase": "texto", "texto": _t("Lendo os quadros da fonte")})
    B, db, mb, tb, GB = assinaturas(ferr, fonte, area_f, cancelar, lambda f: prog(0.25 + 0.2 * f))
    la, lb = da < LISO, db < LISO
    fps_a = float(base.video.fps or 25)
    fps_b = float(fonte.video.fps or 25)
    # base x fonte grande demais (filmes longos): analisa 1 a cada k quadros dos dois
    k = max(1, int(math.ceil(math.sqrt(len(A) * len(B) / MAX_CELULAS))))
    if k > 1:
        msg(_t("(arquivos longos: o caminho é procurado em 1 a cada %d quadros e conferido no quadro exato depois)") % k)
    As, Bs = A[::k], B[::k]
    passo = (fps_b / k) / (fps_a / k)
    msg(_t("Procurando cada quadro da base na fonte (%d × %d quadros)...") % (len(As), len(Bs)))
    avisar({"fase": "texto", "texto": _t("Encaixando a fonte na base pela imagem")})
    las, lbs, mas, mbs = la[::k], lb[::k], ma[::k], mb[::k]
    js_s = caminho(As, Bs, las, lbs, mas, mbs, passo, cancelar, lambda f: prog(0.45 + 0.2 * f))

    def quadro_exato(js_s):
        """Do caminho em 1 a cada k quadros de volta ao quadro exato (o mesmo deslocamento do quadro analisado)."""
        if k == 1:
            return js_s.copy()
        js = np.full(len(A), -1, np.int64)
        for i in range(len(A)):
            s = js_s[min(len(js_s) - 1, i // k)]
            if s >= 0:
                tf = tb[s * k] + (ta[i] - ta[(i // k) * k])
                js[i] = int(np.clip(round((tf - tb[0]) * fps_b), 0, len(B) - 1))
        return js

    sim = Semelhanca(A, B, GB)
    adj_a, adj_b = cortes(A), cortes(B)

    def acabamento(js):
        """Cada quadro conferido; pontas esticadas ate o fim da cena; pedacos de tras para frente."""
        js = conferir_quadros(js, sim, la, lb, ma, mb)
        js, mais = estender(js, ta, tb, fps_b, la, lb, ma, mb, adj_a, adj_b, sim)
        melhor = None
        sem_par = np.nonzero((js < 0) & ~la)[0]
        if len(sem_par) and len(sem_par) * len(B) <= 6e7:
            jm = np.full(len(A), -1, np.int64)
            cm = np.zeros(len(A), np.float32)
            for i0 in range(0, len(sem_par), 1024):
                linhas = sem_par[i0:i0 + 1024]
                C = A[linhas] @ B.T
                jm[linhas] = C.argmax(axis=1)
                cm[linhas] = C.max(axis=1)
            melhor = (jm, cm)
        js, contra = ao_contrario(js, ta, la, lb, ma, mb, adj_a, adj_b, sim, melhor)
        return js, mais, contra

    js, mais, contra = acabamento(quadro_exato(js_s))
    # 1.7: o que ainda nao casou e procurado de novo na fonte reenquadrada (a edicao ampliou ou deslocou a cena).
    # O caminho novo so vale para esses quadros (o resto, inclusive os pedacos de tras para frente, fica como esta)
    nao_full = (js < 0) & ~la
    nao = np.nonzero(nao_full[::k][:len(As)] & ~las)[0]
    resgatados = 0
    if len(nao):
        msg(_t("Procurando de novo %d quadro(s) sem par, com a imagem da fonte ampliada e deslocada...") % len(nao))
        avisar({"fase": "texto", "texto": _t("Procurando cenas reenquadradas")})
        res = resgatar(As, Bs, GB[::k], nao, cancelar, lambda f: prog(0.65 + 0.1 * f), msg)
        if res is not None and int((res[0].max(axis=1) >= LIMIAR).sum()):
            Sm = res[0]
            pos = np.full(len(As), -1, np.int64)
            pos[nao] = np.arange(len(nao))

            def sem2(i0, i1):
                C = semelhancas(As, Bs, i0, i1)
                p = pos[i0:i1]
                m = p >= 0
                if m.any():
                    C[m] = Sm[p[m]]
                return C
            js2 = quadro_exato(caminho(As, Bs, las, lbs, mas, mbs, passo, cancelar, lambda f: prog(0.75 + 0.05 * f),
                                       sem2))
            junto = js.copy()
            junto[nao_full] = js2[nao_full]
            js, mais2, contra2 = acabamento(junto)
            mais, contra = mais + mais2, contra + contra2
            resgatados = int(((js >= 0) & nao_full).sum())
    if mais:
        msg(_t("%d quadro(s) a mais nas pontas das cenas casadas (a mesma cena até o corte).") % mais)
    if contra:
        msg(_t("%d quadro(s) em que a base toca a fonte de trás para frente.") % contra)
    if resgatados:
        msg(_t("%d quadro(s) achados com a imagem da fonte reenquadrada.") % resgatados)
    trechos = trechos_do_caminho(js, ta, tb, sim, fps_b, V_de=sim.pares)
    reenq = [t for t in trechos if t.get("variante")]
    if reenq:
        msg(_t("%d trecho(s) casado(s) com a imagem da fonte reenquadrada (a edição ampliou ou deslocou a cena).")
            % len(reenq))
    casados = int((js >= 0).sum())
    msg(_t("%d de %d quadros da base têm a imagem da fonte (%d trecho(s); %d quadro(s) liso(s) na base, como "
        "telas pretas, ficam com a base).") % (casados, len(A), len(trechos), int(la.sum())))
    if not trechos:
        raise core.ErroFanEdit(_t("A imagem da fonte não foi achada na base. Confira se é o mesmo vídeo."))
    prog(0.82)
    avisar({"fase": "trechos", "r": 1.0, "trechos": [dict(t) for t in trechos], "fonte_duracao": fonte.duracao,
            "cenas": [], "texto": _t("%d trecho(s) casados pela imagem") % len(trechos)})
    extra = medir_enquadramento(trechos, 1.0) if medir_enquadramento else {}
    prog(0.95)
    cobertura = sum(t["fonte_fim"] - t["fonte_ini"] for t in trechos) / max(1e-6, fonte.duracao or 1.0)
    msg(_t("Sincronia pela imagem: %.1f s.") % (time.monotonic() - t_ini))
    # 1.8: onde a base corta de cena (e onde e tela lisa): a troca fonte <-> base no meio de uma cena e suavizada
    novo_plano = np.zeros(len(A), bool)
    novo_plano[1:] = (adj_a[:-1] < CORTE_CENA) | (la[1:] != la[:-1])
    lisos, i = [], 0
    while i < len(la):
        if la[i]:
            j = i
            while j < len(la) and la[j]:
                j += 1
            lisos.append([int(i), int(j)])
            i = j
        else:
            i += 1
    an = {"velocidade": 1.0, "nota_velocidade": 1.0, "sinc": "imagem", "faixa_base": 0, "faixa_fonte": 0,
          "cortes_base": [int(x) for x in np.nonzero(novo_plano)[0]], "lisos_base": lisos,
          "trechos": trechos, "cenas": [], "ganho_db": 0.0, "av_desloc": 0.0,
          "cobertura": min(1.0, cobertura), "cobertura_base": casados / float(max(1, len(A))),
          "versao": core.VERSAO_NUCLEO, "fonte_duracao": fonte.duracao, "quando": time.strftime("%Y-%m-%d %H:%M")}
    an.update(extra)
    prog(1.0)
    return an
