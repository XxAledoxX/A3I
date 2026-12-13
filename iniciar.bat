@echo off
rem Arranca A3I y el simulador (iniciar.py) en Windows
rem Uso: iniciar.bat [--sin-simulador]
chcp 65001 >nul
setlocal
set "python=%~dp0.venv\Scripts\python.exe"
if not exist "%python%" (
    echo Falta la instalacion: lanza antes instalar.bat
    exit /b 1
)
"%python%" "%~dp0iniciar.py" %*
