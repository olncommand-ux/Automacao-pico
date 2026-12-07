@echo off
rem  Aplica o PC_atualizacao*.zip mais novo desta pasta (com backup automatico).
cd /d "%~dp0"
where python >NUL 2>NUL
if errorlevel 1 (
  py "%~dp0PC\atualizar.py"
) else (
  python "%~dp0PC\atualizar.py"
)
