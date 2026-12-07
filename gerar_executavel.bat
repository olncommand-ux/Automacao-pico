@echo off
rem Gera o AutomacaoPico.exe nesta pasta e confere se ele funciona. Rode com dois cliques.
rem Precisa do Python instalado (so neste computador, para gerar).
cd /d "%~dp0"
set PY=python
where python >NUL 2>NUL
if errorlevel 1 set PY=py

if exist "%~dp0AutomacaoPico.exe" (
  tasklist /FI "IMAGENAME eq AutomacaoPico.exe" | find /I "AutomacaoPico.exe" >NUL
  if not errorlevel 1 (
    echo O AutomacaoPico.exe esta aberto. Feche ele e rode este arquivo de novo.
    pause
    exit /b 1
  )
)

echo.
echo === 1/4 Instalando as ferramentas ===
%PY% -m pip install --upgrade pyinstaller pyserial opencv-python mss numpy
if errorlevel 1 goto erro

if not exist "%~dp0SEQUENCES\funcoes.json" if exist "%~dp0SEQUENCES\funcoes_padrao.json" copy /y "%~dp0SEQUENCES\funcoes_padrao.json" "%~dp0SEQUENCES\funcoes.json" >nul

echo.
echo === 2/4 Gerando o executavel (leva alguns minutos) ===
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name AutomacaoPico ^
  --paths "%~dp0PC" ^
  --hidden-import cv2 --hidden-import numpy ^
  --hidden-import mss --hidden-import mss.windows ^
  --hidden-import serial.tools.list_ports --hidden-import serial.tools.list_ports_windows ^
  --hidden-import winsound ^
  --add-data "%~dp0SEQUENCES\funcoes.json;SEQUENCES" ^
  --add-data "%~dp0PC\icone.ico;." --add-data "%~dp0PC\icone_256.png;." ^
  --icon "%~dp0PC\icone.ico" ^
  --distpath "%~dp0." --workpath "%~dp0build_tmp" --specpath "%~dp0build_tmp" ^
  "%~dp0PC\main.py"
if errorlevel 1 goto erro

echo.
echo === 3/4 Limpando arquivos temporarios ===
rmdir /s /q "%~dp0build_tmp"

echo.
echo === 4/4 Testando o executavel ===
if exist "%~dp0LOGS\teste_executavel.txt" del "%~dp0LOGS\teste_executavel.txt"
start "" /wait "%~dp0AutomacaoPico.exe" --teste
if not exist "%~dp0LOGS\teste_executavel.txt" (
  echo O executavel nao conseguiu nem rodar o teste. Veja LOGS\automation.log
  pause
  exit /b 1
)
type "%~dp0LOGS\teste_executavel.txt"
echo.
find "TUDO OK" "%~dp0LOGS\teste_executavel.txt" >NUL
if errorlevel 1 (
  echo O executavel foi criado, mas o teste acima mostrou FALHA.
  echo Envie o texto acima para analise.
  pause
  exit /b 1
)
echo PRONTO: AutomacaoPico.exe foi criado nesta pasta e passou no teste.
echo Abra com dois cliques. Ele usa as pastas SEQUENCES, IMAGENS e LOGS que estao ao lado dele.
echo Se ele nao abrir, veja LOGS\automation.log e envie para analise.
pause
exit /b 0

:erro
echo.
echo ERRO ao gerar o executavel. Copie o texto acima e envie para analise.
pause
exit /b 1
