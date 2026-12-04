@echo off
rem Instala as bibliotecas do ALLtoMD para rodar pelo Python (ALLtoMD\ALLtoMD.pyw).
rem Quem usa o ALLtoMD.exe nao precisa disto.
cd /d "%~dp0"
py -m pip install -r requirements.txt || python -m pip install -r requirements.txt
pause
