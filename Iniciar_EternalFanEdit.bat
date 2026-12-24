@echo off
setlocal
chcp 65001 >nul
title EternalFanEdit
cd /d "%~dp0"

rem  Dois cliques abre o programa. Arrastar o BDRemux (ou um projeto .efe) para cima deste arquivo abre ja com ele.
rem  Double-click opens the program. Drop the BDRemux (or a .efe project) onto this file to open it right away.

for %%F in (EternalFanEdit_gui.py EternalFanEdit_core.py EternalFanEdit_sinc.py EternalFanEdit_imagem.py EternalFanEdit_aspecto.py EternalFanEdit_linha.py EternalFanEdit_render.py EternalFanEdit_qualidade.py) do if not exist "%%F" (
  echo.
  echo  Falta o arquivo / Missing file: %%F
  echo  %~dp0
  echo  Coloque todos os arquivos do EternalFanEdit na mesma pasta.
  echo  Put all EternalFanEdit files in the same folder.
  echo.
  pause
  exit /b 1
)

call :procurar
if defined PY goto :run

echo.
echo  Instalando componentes (numpy, PySide6) - so na primeira vez...
echo  Installing components (numpy, PySide6) - first run only...
echo.
python -m pip install numpy "PySide6==6.12.0"
if errorlevel 1 py -3 -m pip install numpy "PySide6==6.12.0"
call :procurar
if defined PY goto :run

echo.
echo  Nao consegui instalar. Confira se o Python 3 esta instalado (python.org,
echo  marcando "Add python.exe to PATH") e rode este arquivo de novo.
echo  Could not install. Make sure Python 3 is installed (python.org, with
echo  "Add python.exe to PATH" checked) and run this file again.
echo.
pause
exit /b 1

:run
rem  Pillow: so a comparacao da imagem com o EternalQuality precisa dele, desde a 1.4. Sem ele o resto funciona.
%PY% -c "import PIL" >nul 2>&1
if errorlevel 1 (
  echo.
  echo  Instalando o Pillow, para comparar a imagem com o EternalQuality...
  echo  Installing Pillow, to compare picture quality with EternalQuality...
  %PY% -m pip install Pillow
)
echo.
echo  Abrindo o EternalFanEdit... / Starting EternalFanEdit...
echo  (nao feche esta janela / do not close this window)
%PY% EternalFanEdit_gui.py %*
if errorlevel 1 pause
exit /b

:procurar
set "PY="
python -c "import numpy, PySide6" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY exit /b 0
py -3 -c "import numpy, PySide6" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
exit /b 0
