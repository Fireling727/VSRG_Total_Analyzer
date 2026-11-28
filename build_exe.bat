@echo off
setlocal

if not exist ".venv\Scripts\python.exe" (
    echo Create the project environment first:
    echo   python -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements-build.txt
    exit /b 1
)

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onefile --copy-metadata osrparse --name VSRG_Total_Analyzer gui.py
if errorlevel 1 exit /b %errorlevel%

echo.
echo Executable created at: dist\VSRG_Total_Analyzer.exe
