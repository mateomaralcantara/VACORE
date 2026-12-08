@echo off
setlocal
cd /d "%~dp0"
rem Usa "py -3" solo si realmente funciona; si no, usa "python".
py -3 --version >nul 2>nul
if %errorlevel% equ 0 (
  py -3 start.py
) else (
  python start.py
)
if errorlevel 1 pause
