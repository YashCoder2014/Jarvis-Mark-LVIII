@echo off
title MARK LVIII - J.A.R.V.I.S HUD INITIALIZING...
color 0B

pushd "%~dp0"

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [ERROR] Python not found! Install Python 3.12 and add to PATH.
    pause
    popd
    exit /b 1
)

set "SCRIPT_PATH=%~dp0JARVIS Activate Command.py"

if not exist "%SCRIPT_PATH%" (
    echo  [ERROR] JARVIS Activate Command.py not found in "%~dp0"
    pause
    popd
    exit /b 1
)

:: Silently check for missing libraries before launching the GUI
python -c "import PyQt6, speech_recognition, pyttsx3, psutil" >nul 2>&1
if %errorlevel% neq 0 (
    echo  [SETUP] Installing required HUD ^& Voice libraries...
    python -m pip install PyQt6 SpeechRecognition pyttsx3 pyaudio psutil
)

:: Launch the HUD without a console window and close CMD immediately
start "" pythonw "%SCRIPT_PATH%"

popd
exit /b