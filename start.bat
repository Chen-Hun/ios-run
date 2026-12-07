@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem ============================================================
rem  iOSRealRun Modern - Windows launcher
rem
rem  - creates .venv on first run and installs requirements
rem  - repairs a .venv that was copied from another computer
rem    (venvs contain absolute paths and never survive a move)
rem  - finds any Python 3.10+ on this machine: py launcher,
rem    PATH, or the usual per-user / system install folders
rem  - can install Python 3.12 with winget when none is found
rem  - no Administrator rights needed
rem
rem  Usage:  start.bat [--setup-only] [program options]
rem          --setup-only : prepare the environment, do not run
rem
rem  NOTE: keep this file ASCII-only. cmd.exe mis-parses
rem  non-ASCII bytes in .bat files (especially with chcp 65001).
rem ============================================================

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_INPUT=1"
set "VENV=.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "SETUP_ONLY="
set "APP_ARGS=%*"

for %%A in (%*) do (
    if /i "%%~A"=="--setup-only" (
        set "SETUP_ONLY=1"
        set "APP_ARGS=!APP_ARGS:--setup-only=!"
    )
)

if not exist "requirements.txt" goto :no_project

rem ---------- 1. check the virtual environment ----------
rem A venv copied from another PC still has python.exe, but that
rem python.exe is a launcher that looks for the base interpreter
rem recorded in pyvenv.cfg - which does not exist here.
set "VENV_STATE=ok"
if not exist "%VENV%" set "VENV_STATE=missing"
if exist "%VENV%" if not exist "%VPY%" set "VENV_STATE=incomplete"
if "%VENV_STATE%"=="ok" (
    "%VPY%" -c "import sys" >nul 2>&1
    if errorlevel 1 set "VENV_STATE=foreign"
)
if "%VENV_STATE%"=="ok" (
    "%VPY%" -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
    if errorlevel 1 set "VENV_STATE=old"
)
if "%VENV_STATE%"=="ok" goto :venv_ready

if not "%VENV_STATE%"=="missing" (
    echo [1/3] The existing .venv cannot be used on this computer.
    echo       It was copied from another PC or its base Python was removed.
    echo       Rebuilding it now ...
    call :RemoveVenv
    if errorlevel 1 goto :halt_error
)

call :CreateVenv
if errorlevel 1 goto :halt_error

:venv_ready
echo [1/3] Virtual environment ready

rem ---------- 2. dependencies ----------
"%VPY%" -c "import pymobiledevice3, yaml" >nul 2>&1
if not errorlevel 1 goto :deps_ready

echo [2/3] Installing dependencies, this may take a few minutes ...
"%VPY%" -m pip install --progress-bar off --no-input --upgrade pip >nul 2>&1
"%VPY%" -m pip install --progress-bar off --no-input -r requirements.txt
if errorlevel 1 (
    echo.
    echo [2/3] The default package index failed, retrying with a mirror ...
    "%VPY%" -m pip install --progress-bar off --no-input -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    if errorlevel 1 goto :pip_failed
)
"%VPY%" -c "import pymobiledevice3, yaml" >nul 2>&1
if errorlevel 1 goto :pip_failed

:deps_ready

rem ---------- 3. config ----------
if exist "config.yaml" goto :config_ready
copy /y config.example.yaml config.yaml >nul
echo [3/3] Created config.yaml from config.example.yaml, edit it if needed.

:config_ready

if defined SETUP_ONLY (
    echo.
    echo [OK] Environment is ready.
    "%VPY%" -V
    echo      Double-click start.bat to start the program.
    endlocal & exit /b 0
)

rem ---------- run ----------
echo.
"%VPY%" -m iosrealrun %APP_ARGS%
set "RC=!errorlevel!"
echo.
echo [exited with code !RC!]
pause
endlocal & exit /b %RC%

rem ============================================================
rem  helpers
rem ============================================================

:RemoveVenv
if not exist "%VENV%" exit /b 0
rmdir /s /q "%VENV%" >nul 2>&1
if not exist "%VENV%" exit /b 0
attrib -R -S -H "%VENV%\*" /S /D >nul 2>&1
rmdir /s /q "%VENV%" >nul 2>&1
if not exist "%VENV%" exit /b 0
set "BROKEN=%VENV%.broken-%RANDOM%"
move /y "%VENV%" "!BROKEN!" >nul 2>&1
if exist "%VENV%" (
    echo [ERROR] Cannot remove "%VENV%".
    echo         Close any program that uses it ^(editor, terminal^) and retry.
    exit /b 1
)
echo [WARN] Kept the old environment as "!BROKEN!" - delete it when convenient.
exit /b 0

:CreateVenv
call :FindPython
if not defined BASE_PY (
    call :OfferInstall
    if not defined BASE_PY exit /b 1
)
echo [1/3] Creating virtual environment .venv
echo       base Python: "%BASE_PY%"
"%BASE_PY%" -m venv "%VENV%"
if not exist "%VPY%" (
    echo.
    echo [ERROR] python -m venv failed with the Python above.
    echo         Run this command by hand to see the full error:
    echo           "%BASE_PY%" -m venv .venv
    exit /b 1
)
"%VPY%" -c "import sys" >nul 2>&1
if errorlevel 1 (
    echo.
    echo [ERROR] The new .venv cannot run. The Python installation
    echo         above may be incomplete.
    exit /b 1
)
call :EnsurePip
exit /b %errorlevel%

:EnsurePip
"%VPY%" -m pip --version >nul 2>&1
if not errorlevel 1 exit /b 0
echo       pip is missing in .venv - bootstrapping it ...
"%VPY%" -m ensurepip --upgrade >nul 2>&1
"%VPY%" -m pip --version >nul 2>&1
if not errorlevel 1 exit /b 0
echo       ensurepip failed - downloading get-pip.py ...
if not defined TEMP set "TEMP=%LOCALAPPDATA%\Temp"
set "GETPIP=%TEMP%\iosrealrun-get-pip.py"
del /q "%GETPIP%" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%GETPIP%'" >nul 2>&1
if not exist "%GETPIP%" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%GETPIP%'"
)
if exist "%GETPIP%" "%VPY%" "%GETPIP%"
"%VPY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip could not be installed into .venv.
    exit /b 1
)
exit /b 0

:FindPython
set "BASE_PY="
rem 1) py launcher, known-good versions first
for %%V in (3.12 3.13 3.11 3.10 3.14 3.15) do (
    if not defined BASE_PY call :TryPyLauncher -%%V
)
if not defined BASE_PY call :TryPyLauncher -3
rem 2) the usual install folders (python.org installer, even without PATH)
call :ScanRoot "%LOCALAPPDATA%\Programs\Python"
call :ScanRoot "%ProgramFiles%\Python"
if not defined BASE_PY call :ScanRoot "%ProgramFiles(x86)%\Python"
if not defined BASE_PY call :ScanRoot "C:\"
rem 3) python on PATH
if not defined BASE_PY call :TryPathPython
exit /b 0

:TryPyLauncher
where py >nul 2>&1
if errorlevel 1 exit /b 0
set "PYVER=%~1"
py %PYVER% -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 exit /b 0
for /f "delims=" %%P in ('py %PYVER% -c "import sys;print(sys.executable)"') do set "BASE_PY=%%P"
exit /b 0

:ScanRoot
set "ROOT=%~1"
if not defined ROOT exit /b 0
if not exist "%ROOT%" exit /b 0
for %%V in (312 313 311 310 314 315) do (
    if not defined BASE_PY if exist "%ROOT%\Python%%V\python.exe" call :TryPythonExe "%ROOT%\Python%%V\python.exe"
)
if defined BASE_PY exit /b 0
for /d %%D in ("%ROOT%\Python3*") do (
    if not defined BASE_PY call :TryPythonExe "%%~fD\python.exe"
)
exit /b 0

:TryPythonExe
if not exist "%~1" exit /b 1
"%~1" -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 exit /b 1
set "BASE_PY=%~1"
exit /b 0

:TryPathPython
set "CAND="
for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined CAND (
        echo %%P | findstr /i /c:"\WindowsApps\" >nul
        if errorlevel 1 set "CAND=%%P"
    )
)
if defined CAND call :TryPythonExe "%CAND%"
if defined BASE_PY exit /b 0
set "CAND="
for /f "delims=" %%P in ('where python3 2^>nul') do (
    if not defined CAND (
        echo %%P | findstr /i /c:"\WindowsApps\" >nul
        if errorlevel 1 set "CAND=%%P"
    )
)
if defined CAND call :TryPythonExe "%CAND%"
exit /b 0

:OfferInstall
echo.
echo [ERROR] No usable Python 3.10+ was found on this computer.
echo.
echo   Install Python from:
echo     https://www.python.org/downloads/windows/
echo   Keep "Add python.exe to PATH" checked during setup,
echo   then run start.bat again.
echo.
where winget >nul 2>&1
if errorlevel 1 exit /b 0
echo   winget is available. It can install Python 3.12 for the
echo   current user only - no administrator rights needed.
echo.
choice /c YN /n /m "  Install Python 3.12 now? [Y/N] "
if errorlevel 2 exit /b 0
echo [1/3] Installing Python 3.12 ... this may take a few minutes.
winget install --id Python.Python.3.12 -e --scope user --silent --accept-package-agreements --accept-source-agreements
call :FindPython
if defined BASE_PY (
    echo [1/3] Python installed: "%BASE_PY%"
) else (
    echo.
    echo [ERROR] Automatic installation did not complete.
    echo         Install it manually from the link above and retry.
)
exit /b 0

:no_project
echo [ERROR] requirements.txt was not found.
echo         Put start.bat next to requirements.txt and run it again.
echo.
pause
exit /b 1

:pip_failed
echo.
echo [ERROR] Dependency installation failed.
echo.
echo   Retry by hand with one of these commands:
echo     "%VPY%" -m pip install -r requirements.txt
echo     "%VPY%" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
echo.
pause
exit /b 1

:halt_error
echo.
pause
exit /b 1
