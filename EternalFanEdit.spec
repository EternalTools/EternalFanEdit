# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# EternalFanEdit.spec - receita do PyInstaller para gerar o EternalFanEdit como programa (sem precisar de Python).
#
#   Uma pasta com o EternalFanEdit.exe (padrao: abre mais rapido) ... pyinstaller EternalFanEdit.spec --noconfirm --clean
#   Um unico EternalFanEdit.exe ...................................... set ETERNALFANEDIT_UM_ARQUIVO=1  e o mesmo comando
#
# No Windows basta dar dois cliques em Gerar_EXE.bat. O FFmpeg NAO vai junto: o programa o procura ao lado do
# EternalFanEdit.exe (ffmpeg.exe e ffprobe.exe), no PATH e nas pastas onde o winget o instala (como o EternalDub).
import os
import sys

UM_ARQUIVO = os.environ.get("ETERNALFANEDIT_UM_ARQUIVO", "0") == "1"
ICONE = "EternalFanEdit.ico" if sys.platform == "win32" else None

# Partes do Qt que o EternalFanEdit nao usa (deixam o programa muito maior sem servir para nada)
QT_QUE_NAO_USA = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtWebSockets", "PySide6.QtWebView", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtLocation", "PySide6.QtPositioning", "PySide6.QtRemoteObjects",
    "PySide6.QtScxml", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech", "PySide6.QtVirtualKeyboard",
    "PySide6.QtHttpServer", "PySide6.QtStateMachine", "PySide6.QtUiTools", "PySide6.QtXml",
]

a = Analysis(
    ["EternalFanEdit_gui.py"],
    pathex=["."],
    binaries=[],
    datas=[("icone.png", "."), ("LICENSE", "."), ("README.md", "."), ("README.pt-BR.md", "."),
           ("CHANGELOG.md", "."), ("CREDITS.md", ".")],
    # EternalFanEdit_qualidade (1.4) carrega o motor do EternalQuality da pasta dele, ja com o programa rodando:
    # o que esse motor usa e o EternalFanEdit nao usa tem de ir junto (Pillow e alguns modulos do Python)
    hiddenimports=["EternalFanEdit_idioma", "EternalFanEdit_en", "EternalFanEdit_core", "EternalFanEdit_sinc", "EternalFanEdit_imagem", "EternalFanEdit_aspecto", "EternalFanEdit_linha",
                   "EternalFanEdit_render", "EternalFanEdit_qualidade", "EternalFanEdit_visual", "EternalFanEdit_cores", "EternalFanEdit_ordem", "PIL", "PIL.Image", "unicodedata", "base64",
                   "ctypes", "io"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest"] + QT_QUE_NAO_USA,
    noarchive=False,
)
pyz = PYZ(a.pure)

if UM_ARQUIVO:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="EternalFanEdit", debug=False, strip=False, upx=False,
              runtime_tmpdir=None, console=False, icon=ICONE)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EternalFanEdit", debug=False, strip=False, upx=False,
              console=False, icon=ICONE)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="EternalFanEdit")
