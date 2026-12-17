@echo off
cd /d "%~dp0"

if not exist venv (
    echo [1/3] Dang tao moi truong ao Python...
    python -m venv venv
)

echo [2/3] Dang cai thu vien can thiet...
call venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo [3/3] Khoi dong server AI cho robot Xiaozhi...
python server.py

pause
