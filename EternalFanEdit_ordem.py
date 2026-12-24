# SPDX-License-Identifier: MIT
# EternalFanEdit - Copyright (C) 2026 Moguel0818 e colaboradores / and contributors
# -*- coding: utf-8 -*-
"""
EternalFanEdit_ordem.py - 1.9: reordenar e esticar as cenas de uma fonte "por cima" (a logica, sem tela).

O problema (o caso do Telepath): a sincronia pela imagem pos, em alguns lugares, o MESMO plano da fonte duas vezes
seguidas (a referencia tem ali um plano mais longo, ou outro parecido, e a busca casou os dois pedacos com o mesmo
trecho do clipe). Fica um "efeito de repeticao" que nao existe no original.

A solucao: o usuario arruma a ordem a mao. Cada pedaco "por cima" e um LUGAR do filme (os quadros da base que ele
cobre: o tempo dele no filme, que nao muda) com uma CENA da fonte dentro (um trecho do clipe). Da para:
  - trocar as cenas de dois lugares (subir / descer / trocar as duas escolhidas);
  - juntar dois lugares emendados num so (a cena dos dois, se for o mesmo plano, ocupa o lugar inteiro);
  - mudar o trecho da fonte de um lugar (comeco e fim) ou deixar a base no lugar;
  - escolher o ENCAIXE de cada lugar:
      "esticar": a cena muda de velocidade para durar exatamente o lugar (mais lenta se for mais curta), e o
                 tempo do filme fica igual ao de antes (o que vem depois continua no mesmo ponto);
      "normal":  a cena na velocidade original do arquivo da fonte (1 s da fonte = 1 s do filme); se for mais
                 longa, termina no fim do lugar; se for mais curta, o resto do lugar fica com a base.
O tempo do filme nunca muda: cada lugar continua com os mesmos quadros (o som da base segue igual).

Os lugares mudados viram pedacos "editados" (Segmento.editada): a analise nao os refaz. Um lugar deixado com a base
entra em Fonte.base_fica (a fonte nao cobre mais ali). "Voltar ao da analise" desfaz tudo isso para a fonte.
"""
from dataclasses import dataclass, replace
from fractions import Fraction

import EternalFanEdit_core as core
from EternalFanEdit_idioma import _t

REPETE_MIN = 0.25           # segundos de cena em comum para dizer que dois lugares vizinhos repetem a imagem
REPETE_DISTANCIA = 1.0      # ... se a distancia entre eles no filme for de ate 1 s
TELA_PRETA_MIN = 0.6        # um vao e "tela preta" se pelo menos 60% dos quadros da base nele forem lisos
VAO_JUNTAVEL = 3            # 1.10.1: dois lugares separados por ate 3 quadros da base (nao lisos) podem ser juntados:
#                             o lugar juntado cobre esses quadros tambem (a busca deixa 1 quadro da base entre dois
#                             pedacos do mesmo plano quando a referencia tem ali um quadro repetido ou um corte)


@dataclass(frozen=True)
class Cena:
    """Um trecho da fonte (segundos, ini < fim) e a velocidade natural dele no filme (r = tempo_saida/tempo_fonte)."""
    ini: float
    fim: float
    reverso: bool = False
    r: float = 1.0

    def duracao(self):
        return self.fim - self.ini

    def duracao_no_filme(self):
        return (self.fim - self.ini) * self.r

    def em_comum(self, outra):
        """Segundos da fonte que as duas cenas tem em comum."""
        if outra is None:
            return 0.0
        return max(0.0, min(self.fim, outra.fim) - max(self.ini, outra.ini))


@dataclass
class Lugar:
    """Um lugar do filme (quadros [a, b) da base) e o que toca nele."""
    a: int
    b: int
    cena: Cena = None            # None = a base fica neste lugar
    encaixe: str = "esticar"     # "esticar" | "normal"
    seg: object = None           # o Segmento que estava aqui (None = base_fica)
    q0: int = 0                  # primeiro quadro na saida (para ir ate o lugar)

    def quadros(self):
        return self.b - self.a

    def chave(self):
        return (self.a, self.b, self.cena, self.encaixe if self.cena is not None else None)


# ============================================================ ler
def lugares(p, fo):
    """Os lugares "por cima" da fonte `fo` na ordem do filme (os pedacos da analise, os editados e os base_fica)."""
    res = []
    pos = {id(s): q0 for s, q0, _ in p.posicoes()}
    for s in p.linha:
        if s.tipo != "fonte" or s.fonte != fo.id or not s.substitui:
            continue
        if s.sobreposicao == fo.id:
            r = float(core.velocidade_segmento(p, s))
            enc = "esticar"
        elif s.editada and s.editada.get("fonte") == fo.id:
            r = float(s.editada.get("r") or 1.0)
            enc = s.editada.get("encaixe") or "esticar"
        else:
            continue
        a, b = int(s.substitui[0]), int(s.substitui[1])
        res.append(Lugar(a, b, Cena(float(s.ini), float(s.fim), bool(s.reverso), r), enc, s, pos.get(id(s), 0)))
    # os lugares que ficaram com a base: o quadro da saida e o do pedaco da base que os contem
    for a, b in fo.base_fica or []:
        q0 = 0
        for s, qs, n in p.posicoes():
            if s.tipo == "base" and int(s.ini) <= a < int(s.fim):
                q0 = qs + (a - int(s.ini))
                break
        res.append(Lugar(int(a), int(b), None, "esticar", None, q0))
    res.sort(key=lambda x: (x.q0, x.a))
    return res


def vao(p, fo, l1, l2):
    """
    O que fica entre dois lugares seguidos: ("emendado", 0) se l2 comeca onde l1 termina; senao ("tela preta" |
    "base" | "outra coisa", segundos no filme).
    """
    fps = float(p.fps())
    if l2.q0 <= l1.q0 + l1.quadros():
        return "emendado", 0.0
    n = l2.q0 - (l1.q0 + l1.quadros())
    lisos = (fo.analise or {}).get("lisos_base") or []
    if l2.a >= l1.b and l2.a - l1.b == n:
        planos = sum(max(0, min(b, l2.a) - max(a, l1.b)) for a, b in lisos)
        return (_t("tela preta") if planos >= TELA_PRETA_MIN * n else "base"), n / fps
    return _t("outra coisa"), n / fps


def repeticoes(p, lista):
    """
    {indice: indice do lugar repetido}: os lugares cuja cena tem trecho em comum com a de um lugar ANTERIOR que
    termina a ate 1 s dele no filme (a mesma imagem duas vezes, perto: o "efeito de repeticao").
    """
    fps = float(p.fps())
    res = {}
    for i in range(1, len(lista)):
        l2 = lista[i]
        if l2.cena is None:
            continue
        for j in range(i - 1, -1, -1):
            l1 = lista[j]
            if (l2.q0 - (l1.q0 + l1.quadros())) / fps > REPETE_DISTANCIA:
                break
            if l1.cena is None:
                continue
            comum = l1.cena.em_comum(l2.cena)
            if comum >= min(REPETE_MIN, 0.4 * min(l1.cena.duracao(), l2.cena.duracao())):
                res[i] = j
                break
    return res


def velocidade(lugar, fps):
    """A velocidade (tempo_saida/tempo_fonte) com que a cena toca no lugar, pelo encaixe."""
    c = lugar.cena
    if c is None or c.duracao() <= 0:
        return None
    if lugar.encaixe == "esticar":
        return float(Fraction(lugar.quadros()) / Fraction(fps)) / c.duracao()
    return 1.0


# ============================================================ mexer (na lista, antes de aplicar)
def trocar(lista, i, j):
    """Troca as cenas (e o encaixe) dos lugares i e j."""
    li, lj = lista[i], lista[j]
    lista[i] = replace(li, cena=lj.cena, encaixe=lj.encaixe)
    lista[j] = replace(lj, cena=li.cena, encaixe=li.encaixe)


def pode_juntar(lista, i, fo=None):
    """
    O lugar i e o seguinte podem virar um so? Se estao emendados (o i+1 comeca, na base e no filme, onde o i
    termina) ou, desde a 1.10.1, separados so por ate VAO_JUNTAVEL quadros da base que nao sao tela lisa (o lugar
    juntado cobre esses quadros: a imagem da base deles some). Tela preta entre os dois: nao.
    """
    if i is None or i + 1 >= len(lista):
        return False
    l1, l2 = lista[i], lista[i + 1]
    vao_b = l2.a - l1.b
    vao_q = l2.q0 - (l1.q0 + l1.quadros())
    if vao_b != vao_q or not 0 <= vao_b <= VAO_JUNTAVEL:
        return False
    if vao_b and fo is not None:
        lisos = (fo.analise or {}).get("lisos_base") or []
        planos = sum(max(0, min(b, l2.a) - max(a, l1.b)) for a, b in lisos)
        if planos >= TELA_PRETA_MIN * vao_b:
            return False
    return True


def juntar(lista, i):
    """
    Junta o lugar i com o seguinte num lugar so. A cena: se as duas tem trecho em comum ou se encostam na fonte (o
    mesmo plano), o trecho que cobre as duas; senao a do lugar i (ou a do outro, se o i estiver com a base).
    Encaixe "esticar": a cena dura o lugar inteiro.
    """
    l1, l2 = lista[i], lista.pop(i + 1)
    c1, c2 = l1.cena, l2.cena
    if c1 is not None and c2 is not None and c1.reverso == c2.reverso and \
            min(c1.fim, c2.fim) >= max(c1.ini, c2.ini) - 0.05:
        cena = Cena(min(c1.ini, c2.ini), max(c1.fim, c2.fim), c1.reverso, c1.r)
    else:
        cena = c1 if c1 is not None else c2
    lista[i] = Lugar(l1.a, l2.b, cena, "esticar", None, l1.q0)


# ============================================================ aplicar
def aplicar(p, fo, novos):
    """
    Poe na linha do tempo a arrumacao `novos` (a lista de lugares, ja mexida) da fonte `fo`. Os lugares iguais ao
    que ja esta ficam como estao (um pedaco da analise continua da analise). Devolve quantos lugares mudaram.
    Os lugares tem de cobrir os mesmos quadros da base que antes (so juntar muda a divisao); a mais, so quadros que
    ainda sao da base (os vaos de ate VAO_JUNTAVEL quadros que um lugar juntado engoliu).
    """
    fps = Fraction(p.fps())
    antes = lugares(p, fo)
    cobre = _uniao((x.a, x.b) for x in antes)
    cobre_novo = _uniao((x.a, x.b) for x in novos)
    faltam = core.tirar_intervalos(cobre, cobre_novo)
    sobram = core.tirar_intervalos(cobre_novo, cobre)
    livres = [(int(s.ini), int(s.fim)) for s in p.linha if s.tipo == "base"]
    if faltam or core.tirar_intervalos(sobram, livres):
        raise core.ErroFanEdit(_t("Os lugares mudaram enquanto a janela estava aberta: abra \"Reordenar cenas\" de novo."))
    iguais = {x.chave() for x in antes} & {x.chave() for x in novos}
    for x in antes:
        if x.chave() in iguais:
            continue
        if x.seg is not None:
            p.remover_segmento(x.seg)
        else:
            fo.base_fica = [v for v in fo.base_fica if (int(v[0]), int(v[1])) != (x.a, x.b)]
    mudou = 0
    for x in novos:
        if x.chave() in iguais:
            continue
        mudou += 1
        if x.cena is None:
            fo.base_fica.append([x.a, x.b])
            continue
        c = x.cena
        ini, fim, b = c.ini, c.fim, x.b
        if x.encaixe == "esticar":
            r = Fraction(x.quadros()) / fps / Fraction(c.duracao()).limit_denominator(10 ** 9)
        else:
            r = Fraction(1)
            n_cena = int(round(float(Fraction(c.duracao()).limit_denominator(10 ** 9) * r * fps)))
            if n_cena >= x.quadros():
                # mais longa: so o comeco da cena (de tras para frente, o comeco e o fim do trecho)
                dur = float(Fraction(x.quadros()) / fps / r)
                if c.reverso:
                    ini = fim - dur
                else:
                    fim = ini + dur
            else:
                # mais curta: o resto do lugar fica com a base
                b = x.a + max(1, n_cena)
                fo.base_fica.append([b, x.b])
        seg = p.substituir_trecho(x.a, b, fo.id, ini, fim, nome=_t("%s (reordenada)") % fo.nome)
        if seg is None:
            continue
        seg.reverso = bool(c.reverso)
        seg.velocidade = float(r)
        seg.editada = {"fonte": fo.id, "r": float(c.r), "encaixe": x.encaixe}
        # a conta de quadros tem de dar exatamente o lugar
        n = p.quadros_segmento(seg)
        if n != b - x.a:
            seg.velocidade = float(Fraction(b - x.a) / fps / Fraction(fim - ini).limit_denominator(10 ** 9))
    fo.base_fica = [list(v) for v in _uniao(fo.base_fica)]
    p.marcar_transicoes()
    p.alterado = True
    return mudou


def voltar_ao_da_analise(p, fo):
    """Tira tudo o que foi mudado em "Reordenar cenas" nesta fonte: volta o que a analise poe."""
    for s in [s for s in p.linha if s.editada and s.editada.get("fonte") == fo.id]:
        p.remover_segmento(s)
    fo.base_fica = []
    p.refazer_sobreposicoes()


def _uniao(intervalos):
    res = []
    for a, b in sorted((int(a), int(b)) for a, b in intervalos):
        if res and a <= res[-1][1]:
            res[-1] = (res[-1][0], max(res[-1][1], b))
        else:
            res.append((a, b))
    return res
