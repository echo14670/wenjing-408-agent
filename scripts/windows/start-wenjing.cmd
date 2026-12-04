@echo off
setlocal
cd /d "%~dp0" || goto failed
set "WENJING_PYTHON=.venv\Scripts\python.exe"
if not exist "%WENJING_PYTHON%" (
    call :create_venv
    if errorlevel 1 goto failed
)
if not exist ".venv\wenjing-deps-ready" (
    echo Installing dependencies for Wenjing...
    "%WENJING_PYTHON%" -X utf8 -m pip install --disable-pip-version-check -r "backend\requirements.txt"
    if errorlevel 1 goto failed
    type nul > ".venv\wenjing-deps-ready"
)
"%WENJING_PYTHON%" -X utf8 run-local.py %*
if errorlevel 1 goto failed
exit /b 0

:create_venv
echo Creating the Python environment...
py -3.11 --version >nul 2>&1
if not errorlevel 1 (
    py -3.11 -m venv ".venv"
    exit /b
)
py -3.12 --version >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv ".venv"
    exit /b
)
python -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 11), (3, 12)))" >nul 2>&1
if errorlevel 1 exit /b 1
python -m venv ".venv"
exit /b %errorlevel%

:failed
echo Wenjing could not start. Check the error above and your Python 3.11/3.12 installation.
if "%~1"=="" pause
exit /b 1
