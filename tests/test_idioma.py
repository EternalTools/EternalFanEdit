# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""O catálogo em inglês: todo texto passado a _t() tem tradução, com os mesmos campos, e nada sobra."""
import ast
import re
import string
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from EternalFanEdit_en import EN  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def textos_do_codigo():
    """{texto passado a _t(): arquivo:linha}, mais as constantes de texto (há listas traduzidas só ao mostrar)."""
    diretos, constantes = {}, set()
    for arquivo in sorted(RAIZ.glob("*.py")):
        if arquivo.name.endswith(("_en.py", "_idioma.py")):
            continue
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8-sig"))):
            if isinstance(no, ast.Constant) and isinstance(no.value, str):
                constantes.add(no.value)
            if isinstance(no, ast.Call) and getattr(no.func, "id", "") == "_t" and isinstance(no.args[0], ast.Constant):
                diretos.setdefault(no.args[0].value, "%s:%d" % (arquivo.name, no.lineno))
    idioma = next(RAIZ.glob("*_idioma.py")).read_text(encoding="utf-8")
    constantes.update(no.value for no in ast.walk(ast.parse(idioma)) if isinstance(no, ast.Constant) and isinstance(no.value, str))
    return diretos, constantes


def campos(texto):
    """Os campos {nome} e os %s/%d (na ordem) de um modelo."""
    try:
        chaves = sorted({c for _, c, _, _ in string.Formatter().parse(texto) if c})
    except ValueError:                       # chaves soltas num texto que não é modelo
        chaves = []
    return chaves, re.findall(r"%(?:\\([a-z_]+\\))?[-+0#]?\\d*(?:\\.\\d+)?[sdfr]", texto)


class Catalogo(unittest.TestCase):
    def test_nada_sem_traducao(self):
        diretos, _ = textos_do_codigo()
        faltam = ["%s %r" % (onde, t[:80]) for t, onde in diretos.items() if t not in EN]
        self.assertEqual(faltam, [])

    def test_nada_sobrando(self):
        _, constantes = textos_do_codigo()
        self.assertEqual([t[:80] for t in EN if t not in constantes], [])

    def test_campos_iguais(self):
        for pt, en in EN.items():
            with self.subTest(pt[:60]):
                self.assertEqual(campos(pt), campos(en))


if __name__ == "__main__":
    unittest.main()
