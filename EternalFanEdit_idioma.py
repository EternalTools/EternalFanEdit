# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalFanEdit_idioma.py - idioma da interface: português (o original) ou inglês.

Todo texto que alguém lê (janela, registro, avisos, relatórios) passa por _t(modelo, **valores). O modelo é o
texto em português, com os valores entre chaves ({nome}) ou com %s/%d para quem formata com "%". Em inglês, ele
é trocado pelo modelo correspondente de EternalFanEdit_en.EN, com os mesmos campos. Um texto que ainda não tem tradução
aparece em português: nada quebra.

O idioma é um só para as ferramentas EternalTools: fica em %USERPROFILE%\\.eternaltools\\idioma.json, então trocar
numa ferramenta vale para as outras na próxima vez que abrirem. Ordem de escolha: a variável ETERNALTOOLS_IDIOMA
(testes), esse arquivo e, se ninguém escolheu ainda, o idioma do computador (português se for português; inglês
nos outros). Ele é decidido uma vez, ao abrir: trocar na janela reabre o programa.

O que é DADO (chaves dos projetos, nomes de pastas, opções do FFmpeg, o que o programa compara) não passa por aqui.
"""
import json
import locale
import os
import sys
from pathlib import Path

IDIOMAS = (("pt", "Português"), ("en", "English"))
CODIGOS = tuple(codigo for codigo, _ in IDIOMAS)
VARIAVEL = "ETERNALTOOLS_IDIOMA"
ARQUIVO = Path.home() / ".eternaltools" / "idioma.json"

_atual = None


def do_computador():
    """'pt' se o Windows (ou o sistema) estiver em português; 'en' em qualquer outro idioma."""
    if sys.platform == "win32":
        try:
            import ctypes
            # os 10 bits de baixo são o idioma sem o país: 0x16 = português (Brasil ou Portugal)
            return "pt" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x16 else "en"
        except (AttributeError, OSError):
            pass
    nome = ""
    for variavel in ("LC_ALL", "LC_MESSAGES", "LANG"):
        nome = nome or os.environ.get(variavel, "")
    try:
        nome = nome or locale.getlocale()[0] or ""
    except ValueError:
        pass
    return "pt" if nome.lower().startswith(("pt", "portug")) else "en"


def escolhido():
    """O idioma guardado pela pessoa ('' se nunca foi escolhido)."""
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    codigo = dados.get("idioma") if isinstance(dados, dict) else ""
    return codigo if codigo in CODIGOS else ""


def salvar(codigo):
    """Guarda a escolha para todas as ferramentas (vale na próxima vez que cada uma abrir)."""
    if codigo not in CODIGOS:
        raise ValueError("idioma desconhecido: %r" % (codigo,))
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    provisorio = ARQUIVO.with_suffix(".tmp")
    provisorio.write_text(json.dumps({"idioma": codigo}), encoding="utf-8")
    os.replace(provisorio, ARQUIVO)


def atual():
    """O idioma deste processo: 'pt' ou 'en'."""
    global _atual
    if _atual is None:
        codigo = os.environ.get(VARIAVEL, "") or escolhido() or do_computador()
        _atual = codigo if codigo in CODIGOS else "pt"
    return _atual


# o catálogo é lido já aqui (e não na primeira frase): outro programa da família pode importar estes módulos e
# mexer nas pastas de busca do Python depois
if atual() == "en":
    from EternalFanEdit_en import EN as _catalogo
else:
    _catalogo = {}

# o separador das casas decimais nos números mostrados: 1,5 em português; 1.5 em inglês
VIRGULA = "," if atual() == "pt" else "."


def _t(modelo, **valores):
    """O texto no idioma da interface (modelo: o texto em português)."""
    modelo = _catalogo.get(modelo, modelo)
    return modelo.format(**valores) if valores else modelo


# ----------------------------------------------------------------------------- a escolha na janela (PySide6)
def seletor_de_idioma(janela, antes=None, argumentos=None):
    """
    Caixa "Português / English" para o cabeçalho ou para as Opções.
    antes: função chamada primeiro (numa janela de Opções, a que confirma e fecha essa janela).
    argumentos: função que devolve os argumentos para reabrir com o mesmo arquivo (ex.: o projeto aberto).
    """
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QComboBox
    caixa = QComboBox()
    for codigo, nome in IDIOMAS:
        caixa.addItem(nome, codigo)
    caixa.setCurrentIndex(CODIGOS.index(atual()))
    caixa.setToolTip("Idioma / Language")
    caixa.setAccessibleName("Idioma / Language")

    def mudou(indice):
        codigo = caixa.itemData(indice)
        if codigo == (escolhido() or atual()):
            return
        if antes is not None:
            antes()
        # depois do clique terminar: a janela de Opções já fechou quando a pergunta aparece
        QTimer.singleShot(0, lambda: trocar(janela, codigo, argumentos))
    caixa.activated.connect(mudou)
    return caixa


def trocar(janela, codigo, argumentos=None, fechar=None):
    """
    Guarda o idioma e oferece reabrir. A janela fecha pelo caminho normal: se ela perguntar algo (projeto não salvo,
    tarefa em andamento) e a pessoa cancelar, nada é reaberto e o idioma vale na próxima vez que o programa abrir.
    """
    from PySide6.QtWidgets import QMessageBox
    try:
        salvar(codigo)
    except OSError as erro:
        QMessageBox.warning(janela, "EternalFanEdit", _t("Não consegui guardar o idioma: %s") % erro)
        return False
    if codigo == atual():
        return False                             # voltou ao idioma que já está na tela
    pergunta = {"en": "The new language takes effect when EternalFanEdit opens again. Reopen now?",
                "pt": "O novo idioma vale quando o EternalFanEdit abrir de novo. Reabrir agora?"}[codigo]
    sim = QMessageBox.StandardButton.Yes
    if QMessageBox.question(janela, "EternalFanEdit", pergunta, sim | QMessageBox.StandardButton.No, sim) != sim:
        return False
    args = [str(a) for a in (argumentos() if argumentos is not None else ()) if a]
    if fechar is not None:                       # o programa que fica perto do relógio sai do jeito dele
        fechar()
        return True
    if not janela.close():
        return False
    return reabrir(args)


def reabrir(argumentos=()):
    """Abre outra vez este mesmo programa (o .exe ou o .py)."""
    from PySide6.QtCore import QProcess, QProcessEnvironment
    processo = QProcess()
    ambiente = QProcessEnvironment.systemEnvironment()
    ambiente.remove(VARIAVEL)                    # senão ela venceria a escolha
    processo.setProcessEnvironment(ambiente)
    processo.setProgram(sys.executable)
    roteiro = [] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])]
    processo.setArguments(roteiro + list(argumentos))
    processo.setWorkingDirectory(os.getcwd())
    resposta = processo.startDetached()
    return bool(resposta[0] if isinstance(resposta, tuple) else resposta)
