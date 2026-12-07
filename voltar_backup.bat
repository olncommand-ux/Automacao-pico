@echo off
rem  Volta a pasta PC de um backup (BACKUPS) feito pelo atualizar.bat.
cd /d "%~dp0"
where python >NUL 2>NUL
if errorlevel 1 (
  py "%~dp0PC\atualizar.py" --voltar
) else (
  python "%~dp0PC\atualizar.py" --voltar
)
