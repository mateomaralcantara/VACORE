@echo off
setlocal
cd /d "%~dp0"
rem Lista los IDs de modelo que cada proveedor ofrece con TU clave. Copia el ID exacto al .env.
if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  py -3 --version >nul 2>nul
  if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
)
echo Usando: %PY%
echo.
%PY% start.py --models
echo.
echo Copia los IDs que quieras a VACORE_<PROVEEDOR>_MODELS en tu .env (separados por comas, sin espacios).
pause
