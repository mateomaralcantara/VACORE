@echo off
setlocal
cd /d "%~dp0"
rem Revisa que proveedores de IA estan listos. Prefiere el entorno .venv (ahi esta el SDK de Claude).
if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  py -3 --version >nul 2>nul
  if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
)
echo Usando: %PY%
echo.
%PY% start.py --check --live
echo.
echo Ya puedes cerrar esta ventana. No compartas tu .env con nadie.
pause
