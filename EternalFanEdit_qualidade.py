# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalFanEdit - qualidade das fontes pelo EternalQuality (1.4).

O EternalQuality (outro programa da familia EternalTools) compara copias do mesmo video e diz qual tem a melhor
imagem: resolucao de verdade (pega as ampliadas, como um VHS de 480 linhas salvo em 1440x1080), compressao, ruido,
movimento, cores. O EternalFanEdit usa essa comparacao para saber o PAPEL de cada fonte:

  * fonte MELHOR que a base -> fica "por cima" (onde casa, a imagem dela substitui a da base);
  * fonte PIOR ou empatada  -> nao cobre a base: so completa o que falta nela (as partes a mais que so ela tem,
    inclusive antes do comeco e depois do fim da base, entram sozinhas no filme).

Duas formas de saber:
  1. comparar agora: o motor do EternalQuality instalado na pasta EternalTools (a versao mais nova que achar) mede
     um trecho que as duas tem em comum (o maior trecho casado pela analise do som, ate 3 min);
  2. um relatorio que a pessoa ja fez no EternalQuality: o .eternalquality.json ou o relatorio .html (o JSON vai
     dentro dele).

Sem Qt: so numpy e Pillow (o EternalQuality precisa do Pillow).
"""
import json
import os
import re
import sys
import threading
import time

import EternalFanEdit_core as core
from EternalFanEdit_idioma import VIRGULA, _t

PASTA_ENV = "ETERNALQUALITY"            # variavel de ambiente: a pasta do EternalQuality (opcional)
ARQUIVO_MOTOR = "EternalQuality_comparar.py"
TRECHO_MAX_S = 180.0                     # o EternalQuality mede ate 3 min do trecho comum
TRECHO_MIN_S = 8.0
MOMENTOS = 12                            # quadros comparados (o EternalQuality usa 16 sozinho; 12 basta para 2 fontes)
EMPATE = 1.0                             # pontos: abaixo disto o EternalQuality chama de "empate tecnico"

_lock = threading.Lock()
_motor = {}


# ----------------------------------------------------------------- achar e carregar o EternalQuality
def _versao_da_pasta(nome):
    nums = re.findall(r"\d+", nome)
    return tuple(int(x) for x in nums) if nums else (0,)


def motor_em(pasta):
    """A pasta do motor dentro de `pasta` (ela mesma ou a subpasta EternalQuality), ou None."""
    for p in (pasta, os.path.join(pasta, "EternalQuality")):
        if os.path.isfile(os.path.join(p, ARQUIVO_MOTOR)):
            return p
    return None


def candidatos(salva=None):
    """Pastas onde procurar, na ordem: a escolhida nas opcoes, a variavel ETERNALQUALITY, e as EternalQuality-<versao>
    nas pastas acima do programa (a pasta EternalTools), da mais nova para a mais velha."""
    res = []
    for p in (salva, os.environ.get(PASTA_ENV)):
        if p:
            res.append(p)
    vistos = set()
    pasta = os.path.abspath(core.pasta_do_programa())
    for _ in range(6):
        pai = os.path.dirname(pasta)
        if pai == pasta:
            break
        pasta = pai
        try:
            nomes = os.listdir(pasta)
        except OSError:
            continue
        achadas = [n for n in nomes if n.lower().startswith("eternalquality") and
                   os.path.isdir(os.path.join(pasta, n))]
        for n in sorted(achadas, key=_versao_da_pasta, reverse=True):
            c = os.path.normcase(os.path.join(pasta, n))
            if c not in vistos:
                vistos.add(c)
                res.append(os.path.join(pasta, n))
    return res


def achar(salva=None):
    """A pasta do motor do EternalQuality, ou None."""
    for c in candidatos(salva):
        m = motor_em(c)
        if m:
            return m
    return None


def carregar(pasta):
    """
    Os modulos do motor (comparar, core) do EternalQuality dessa pasta. Importados uma vez por sessao: os nomes
    (EternalQuality_*) nao batem com os do EternalFanEdit. A pasta entra no FIM do sys.path, para nada do
    EternalQuality passar na frente de um modulo do EternalFanEdit.
    """
    with _lock:
        if "comparar" in _motor:
            return _motor
        if not pasta or not motor_em(pasta):
            raise core.ErroFanEdit(_t("Não achei o EternalQuality (a pasta EternalQuality-1.0 dentro da pasta "
                                   "EternalTools). Escolha a pasta dele em Opções."))
        pasta = motor_em(pasta)
        if pasta not in sys.path:
            sys.path.append(pasta)
        try:
            import EternalQuality_core as eqc            # noqa: F401
            import EternalQuality_comparar as eqcmp      # noqa: F401
        except ImportError as e:
            falta = getattr(e, "name", "") or str(e)
            if "PIL" in falta:
                raise core.ErroFanEdit(_t("O EternalQuality precisa do Pillow, que não está instalado neste Python. "
                                       "Rode o Iniciar_EternalFanEdit.bat (ele instala) ou: pip install Pillow"))
            raise core.ErroFanEdit(_t("Não consegui carregar o EternalQuality de %s: %s") % (pasta, e))
        _motor.update(comparar=eqcmp, core=eqc, pasta=pasta, versao=getattr(eqc, "VERSAO", "?"))
        return _motor


# ----------------------------------------------------------------- o trecho comum
def trecho_comum(analise, max_s=TRECHO_MAX_S):
    """
    O trecho para comparar: o maior pedaco em que a fonte casa com a base (pela analise do som), sem 1 s de cada
    ponta, centrado e de ate max_s. Devolve ((b0, b1) na base, (f0, f1) na fonte) ou None se nao ha nada longo o
    bastante. A fonte entra pelo tempo da IMAGEM (av_desloc), como na fonte "por cima".
    """
    an = analise or {}
    r = float(an.get("velocidade") or 1.0)
    av = float(an.get("av_desloc") or 0.0)
    pedacos = core.trechos_na_base(an.get("trechos"), an.get("cenas"), r, an.get("fonte_duracao"),
                                   com_velocidade=True)
    pedacos = [(b0 + 1.0, b1 - 1.0, d, rt) for b0, b1, d, rt in pedacos if b1 - b0 - 2.0 >= TRECHO_MIN_S]
    if not pedacos:
        return None
    # 1.6: de preferencia um trecho na mesma velocidade (os achados pela imagem podem ter a velocidade deles)
    b0, b1, d, r = max(pedacos, key=lambda x: (x[1] - x[0]) * (1.0 if abs(x[3] - 1.0) < 1e-6 else 0.5))
    if b1 - b0 > max_s:
        meio = (b0 + b1) / 2.0
        b0, b1 = meio - max_s / 2.0, meio + max_s / 2.0
    f0, f1 = (b0 - d) / r - av, (b1 - d) / r - av
    if f0 < 0:
        b0, f0 = b0 - f0 * r, 0.0
    return (round(b0, 3), round(b1, 3)), (round(f0, 3), round(f1, 3))


# ----------------------------------------------------------------- veredito
def veredito(q):
    """'melhor' | 'pior' | 'empate' (fonte em relacao a base), ou None se nao sabe."""
    if not q or q.get("nota_fonte") is None or q.get("nota_base") is None:
        return None
    dif = float(q["nota_fonte"]) - float(q["nota_base"])
    if dif >= EMPATE:
        return "melhor"
    if dif <= -EMPATE:
        return "pior"
    return "empate"


def resumo(q, nome_fonte=_t("a fonte")):
    """Uma linha para o registro e o cartao da fonte."""
    v = veredito(q)
    if v is None:
        return ""
    nf, nb = core.dec(q["nota_fonte"], 1).replace(".", VIRGULA), core.dec(q["nota_base"], 1).replace(".", VIRGULA)
    if v == "melhor":
        txt = _t("%s tem a imagem MELHOR que a base (nota %s × %s)") % (nome_fonte, nf, nb)
    elif v == "pior":
        txt = _t("%s tem a imagem PIOR que a base (nota %s × %s)") % (nome_fonte, nf, nb)
    else:
        txt = _t("%s e a base estão empatadas na imagem (nota %s × %s)") % (nome_fonte, nf, nb)
    return txt + " · " + (q.get("origem") or "EternalQuality")


def papel(q):
    """O que a fonte faz no filme, por extenso."""
    v = veredito(q)
    if v == "melhor":
        return _t("fica por cima da base onde casa (a imagem dela substitui a da base) e as partes que só ela tem " \
               "podem entrar também")
    if v in ("pior", "empate"):
        return _t("não cobre a base: só completa o que falta nela (as partes a mais que só ela tem)")
    return ""


# ----------------------------------------------------------------- comparar agora
def comparar(ferr, projeto, fonte_obj, pasta=None, msg=None, cancelar=None, prog=None, analise=None):
    """
    Compara a imagem da base com a da fonte (ja analisada) no motor do EternalQuality. Devolve o dict guardado em
    Fonte.qualidade: {origem, versao, quando, nota_base, nota_fonte, criterios_base, criterios_fonte, porque,
    contra, avisos, trecho_base, trecho_fonte, veredito}. analise: a da fonte (se ainda nao foi guardada nela).
    """
    msg = msg or (lambda m: None)
    m = carregar(pasta or achar())
    eqc, eqcmp = m["core"], m["comparar"]
    tre = trecho_comum(analise if analise is not None else fonte_obj.analise)
    if tre is None:
        raise core.ErroFanEdit(_t("A fonte não tem um trecho casado com a base longo o bastante (%d s) para comparar "
                               "a imagem.") % TRECHO_MIN_S)
    (b0, b1), (f0, f1) = tre
    msg(_t("Comparando a imagem com o EternalQuality %s (base %s → %s, fonte %s → %s)...") % (
        m["versao"], core.fmt_tempo(b0), core.fmt_tempo(b1), core.fmt_tempo(f0), core.fmt_tempo(f1)))
    eferr = eqc.achar_ferramentas({"ffmpeg": ferr.ffmpeg, "ffprobe": ferr.ffprobe})
    try:
        base = eqc.sondar(eferr, projeto.filme.caminho)
        fonte = eqc.sondar(eferr, fonte_obj.caminho)
        entradas = [eqcmp.Entrada(base, (b0, b1), True), eqcmp.Entrada(fonte, (f0, f1), False)]
        res = eqcmp.comparar(eferr, entradas, clipe=os.path.basename(projeto.filme.caminho),
                             opcoes={"momentos": MOMENTOS}, cancelar=cancelar,
                             msg=lambda t: msg("   " + t), prog=prog)
    except eqc.Cancelado:
        raise core.Cancelado()
    except eqc.ErroQualidade as e:
        raise core.ErroFanEdit("EternalQuality: %s" % e)
    if len(res.notas) < 2:
        raise core.ErroFanEdit(_t("O EternalQuality não conseguiu dar nota para as duas cópias."))
    q = {"origem": "EternalQuality %s" % m["versao"], "versao": m["versao"],
         "quando": time.strftime("%Y-%m-%d %H:%M"),
         "nota_base": round(float(res.notas[0]["total"]), 2), "nota_fonte": round(float(res.notas[1]["total"]), 2),
         "criterios_base": {k: round(float(v), 1) for k, v in res.notas[0]["criterios"].items()},
         "criterios_fonte": {k: round(float(v), 1) for k, v in res.notas[1]["criterios"].items()},
         "porque": list(res.porque or []), "contra": list(res.contra or []), "avisos": list(res.avisos or []),
         "trecho_base": [b0, b1], "trecho_fonte": [f0, f1],
         "letras": {"base": res.participantes[0].letra, "fonte": res.participantes[1].letra}}
    q["veredito"] = veredito(q)
    return q


# ----------------------------------------------------------------- relatorio pronto
def ler_relatorio(caminho):
    """O JSON de um relatorio do EternalQuality (.eternalquality.json ou o .html com o JSON dentro)."""
    with open(caminho, "r", encoding="utf-8", errors="replace") as f:
        texto = f.read()
    if caminho.lower().endswith((".html", ".htm")) or texto.lstrip().startswith("<"):
        m_ = re.search(r'<script[^>]*id="dados-eternalquality"[^>]*>(.*?)</script>', texto, re.S)
        if not m_:
            raise core.ErroFanEdit(_t("Este HTML não é um relatório do EternalQuality (não tem os dados dentro)."))
        texto = m_.group(1).replace("<\\/", "</")
    try:
        d = json.loads(texto)
    except ValueError:
        raise core.ErroFanEdit(_t("Não consegui ler o relatório do EternalQuality: %s") % os.path.basename(caminho))
    if not isinstance(d, dict) or not str(d.get("programa", "")).startswith("EternalQuality") or \
            not d.get("fontes"):
        raise core.ErroFanEdit(_t("Este arquivo não é um relatório do EternalQuality."))
    return d


def _mesmo_arquivo(a, b):
    if not a or not b:
        return False
    na, nb = os.path.normcase(os.path.abspath(a)), os.path.normcase(os.path.abspath(b))
    if na == nb:
        return True
    # o relatorio pode ter sido feito em outro computador / outra letra de disco: vale o nome do arquivo (com as
    # barras do Windows e as do resto, venha de onde vier)
    nome = lambda c: re.split(r"[\\/]+", c.strip())[-1].lower()     # noqa: E731
    return nome(a) == nome(b)


def de_relatorio(dados, projeto, fonte_obj, caminho=""):
    """Fonte.qualidade a partir de um relatorio que tem a base E a fonte (achadas pelo caminho ou nome do arquivo)."""
    fontes = dados.get("fontes") or []
    fb = next((x for x in fontes if _mesmo_arquivo(x.get("caminho"), projeto.filme.caminho)), None)
    ff = next((x for x in fontes if _mesmo_arquivo(x.get("caminho"), fonte_obj.caminho)), None)
    if fb is None or ff is None or fb is ff:
        faltam = [n for n, x in ((_t("a base"), fb), (_t("esta fonte"), ff)) if x is None]
        raise core.ErroFanEdit(_t("Este relatório do EternalQuality não tem %s (ele compara: %s).") % (
            _t(" nem ").join(faltam) or _t("as duas"), ", ".join(os.path.basename(x.get("caminho") or "?") for x in fontes)))
    if fb.get("nota") is None or ff.get("nota") is None:
        raise core.ErroFanEdit(_t("O relatório não traz as notas das cópias."))
    q = {"origem": _t("relatório do %s") % dados.get("programa", "EternalQuality"),
         "versao": str(dados.get("programa", "")).replace("EternalQuality", "").strip(),
         "quando": dados.get("quando") or "", "relatorio": caminho,
         "nota_base": round(float(fb["nota"]), 2), "nota_fonte": round(float(ff["nota"]), 2),
         "criterios_base": fb.get("criterios") or {}, "criterios_fonte": ff.get("criterios") or {},
         "porque": list(dados.get("por_que_venceu") or []), "contra": list(dados.get("onde_perde") or []),
         "avisos": list(dados.get("avisos") or []),
         "trecho_base": fb.get("trecho"), "trecho_fonte": ff.get("trecho"),
         "letras": {"base": fb.get("letra"), "fonte": ff.get("letra")},
         "vencedor": (dados.get("ranking") or [None])[0]}
    q["veredito"] = veredito(q)
    return q


def relatorios_perto(projeto, fonte_obj):
    """Relatorios do EternalQuality (.eternalquality.json) nas pastas da base e da fonte, do mais novo ao mais velho."""
    achados = []
    for pasta in {os.path.dirname(os.path.abspath(projeto.filme.caminho)),
                  os.path.dirname(os.path.abspath(fonte_obj.caminho))}:
        try:
            for n in os.listdir(pasta):
                if n.lower().endswith(".eternalquality.json"):
                    c = os.path.join(pasta, n)
                    achados.append((os.path.getmtime(c), c))
        except OSError:
            continue
    return [c for _, c in sorted(achados, reverse=True)]


def legenda(q):
    """Os textos do EternalQuality falam em letras: qual e qual."""
    le = q.get("letras") or {}
    if le.get("base") and le.get("fonte"):
        return _t("(%s = base, %s = fonte)") % (le["base"], le["fonte"])
    return ""


def de_relatorio_perto(projeto, fonte_obj):
    """O primeiro relatorio por perto que compara a base com esta fonte, ou None."""
    for c in relatorios_perto(projeto, fonte_obj):
        try:
            return de_relatorio(ler_relatorio(c), projeto, fonte_obj, c)
        except (core.ErroFanEdit, OSError):
            continue
    return None


# ----------------------------------------------------------------- o que muda no projeto
def prioridade(projeto):
    """
    As fontes na ordem de prioridade "por cima": as que o EternalQuality achou melhores que a base primeiro, da de
    maior vantagem para a de menor; as outras depois, na ordem em que estavam. Muda projeto.fontes (a Fonte 1 tem
    prioridade sobre a 2). Devolve True se a ordem mudou.
    """
    def chave(par):
        i, fo = par
        q = fo.qualidade
        if veredito(q) == "melhor":
            return (0, -(float(q["nota_fonte"]) - float(q["nota_base"])), i)
        return (1, 0.0, i)
    nova = [fo for _, fo in sorted(enumerate(projeto.fontes), key=chave)]
    mudou = nova != projeto.fontes
    projeto.fontes = nova
    return mudou


def formato_padrao(projeto):
    """
    O formato do video final que o EternalQuality indica: a fonte "por cima" de maior vantagem sobre a base (ela
    vira a copiada sem perda), ou 'base'. None se nenhuma fonte tem a qualidade medida (vale o criterio antigo).
    """
    medidas = [fo for fo in projeto.fontes if veredito(fo.qualidade) is not None]
    if not medidas:
        return None
    melhores = [fo for fo in medidas if veredito(fo.qualidade) == "melhor" and fo.sobrepor and
                projeto.sobrepoe(fo.id)]
    if not melhores:
        return "base"
    fo = max(melhores, key=lambda f: float(f.qualidade["nota_fonte"]) - float(f.qualidade["nota_base"]))
    return fo.id
