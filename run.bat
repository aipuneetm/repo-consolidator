@echo off
REM Repo Consolidator - start the web app on Windows.
REM First run: creates a private Python environment (.venv) and installs Flask into it.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Creating Python environment in .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo Could not create the environment. Check that "python --version" works in a command prompt.
        pause
        exit /b 1
    )
)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo Could not install the dependencies in requirements.txt. See README.md, section "Troubleshooting".
    pause
    exit /b 1
)
.venv\Scripts\python.exe app.py %*
pause
