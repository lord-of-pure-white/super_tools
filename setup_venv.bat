@echo off
cd /d "%~dp0"

echo ========================================
echo   SuperTools - Virtual Env Setup
echo ========================================
echo.

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

echo [1/4] Creating virtual environment...
if not exist "venv" (
    python -m venv venv
    echo       Virtual environment created.
) else (
    echo       Virtual environment already exists, skipping.
)

echo [2/4] Activating virtual environment...
call venv\Scripts\activate.bat

echo [3/4] Upgrading pip...
python -m pip install --upgrade pip --quiet

echo [4/4] Installing dependencies...
echo       Installing PySide6 (GUI framework)...
pip install PySide6>=6.5.0 --quiet
echo       Installing PaddleOCR (CPU version, may take a while)...
pip install paddlepaddle --quiet
pip install paddleocr --quiet
echo       Installing other dependencies...
pip install opencv-python-headless Pillow keyboard Cython pytest pytest-qt loguru --quiet

echo.
echo ========================================
echo   Setup complete! Run run.bat to start.
echo ========================================
pause
