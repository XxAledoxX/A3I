@echo off
rem Instala A3I (instalar.py) en Windows. Busca Python 3.14 y, si falta, lo instala preguntando
rem Uso: instalar.bat [--en-seco] [--nuevo] [--mostrar-claves]
rem Sin etiquetas ni goto: el repositorio guarda los archivos con finales LF
chcp 65001 >nul
setlocal
net session >nul 2>&1
if errorlevel 1 (
    echo Hacen falta permisos de administrador: se vuelve a abrir pidiendolos.
    powershell -NoProfile -Command "Start-Process -FilePath cmd -ArgumentList '/k \"\"%~f0\" %*\"' -Verb RunAs"
    exit /b 0
)
py -3.14 --version >nul 2>&1
if errorlevel 1 (
    choice /c SN /m "Falta Python 3.14. Lo instalo con winget"
    if errorlevel 2 (
        echo Sin Python 3.14 no se puede instalar.
        exit /b 1
    )
    winget install -e --id Python.Python.3.14
)
py -3.14 "%~dp0instalar.py" %*
