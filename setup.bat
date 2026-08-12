@echo off
cd /d "%~dp0"
echo IntelliBank setup...
echo.

if exist .venv (
  echo Using existing .venv
) else (
  echo Creating virtual environment...
  python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo INSTALL FAILED - close all Python terminals and run setup.bat again.
  pause
  exit /b 1
)

echo Training ML models...
python ml\training\train_category_model.py
python ml\training\train_anomaly_model.py
python ml\training\train_forecasting_model.py

echo.
echo SETUP COMPLETE. Run: python app.py
echo Open: http://127.0.0.1:5000
echo Login: user123@gmail.com / demo1234
pause
