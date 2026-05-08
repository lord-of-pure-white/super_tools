@echo off
cd /d "%~dp0"

if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not initialized.
    echo Please run setup_venv.bat first.
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
python -m src.main
pause
