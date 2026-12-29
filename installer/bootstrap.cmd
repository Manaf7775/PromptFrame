@echo off
rem First-run bootstrap: gets uv (pinned, SHA-256 verified) and a private Python with tools built into Windows 10/11.
rem Usage: bootstrap.cmd "<workspace folder>"
setlocal EnableExtensions DisableDelayedExpansion
set "WS=%~1"
set "SYS=%SystemRoot%\System32"
set "UV_VERSION=0.14.0"
set "UV_SHA=4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
set "UV_URL=https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip"
set "PY_VERSION=3.12.16"
set "UVDIR=%WS%\tools\uv"
set "ZIP=%WS%\downloads\uv-%UV_VERSION%.zip"

if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto :bad_arch
if not exist "%SYS%\curl.exe" goto :no_curl

rem The workspace must be new, empty or already ours. A state.json alone proves nothing: many programs use that name.
if not exist "%WS%\.ai-studio-workspace" goto :no_marker
"%SYS%\findstr.exe" /l /c:"Folder made by AI Studio." "%WS%\.ai-studio-workspace" >nul && goto :ws_ok
:no_marker
if not exist "%WS%\state.json" goto :must_be_empty
if not exist "%WS%\tools\uv\uv.exe" goto :must_be_empty
"%SYS%\findstr.exe" /l /c:"\"components\"" "%WS%\state.json" >nul && goto :ws_ok
:must_be_empty
rem Empty folders are fine: the unit tests leave some when they run before setup.
for /f "delims=" %%A in ('dir /b /s /a-d "%WS%" 2^>nul') do goto :not_empty
:ws_ok
echo.
echo   First run: getting a private Python %PY_VERSION% (about 40 MB) into
echo   "%WS%"
echo.
for %%D in ("%WS%\tools\uv" "%WS%\downloads" "%WS%\cache\uv" "%WS%\envs") do if not exist "%%~D\" mkdir "%%~D" || goto :no_write
if not exist "%WS%\.ai-studio-workspace" echo Folder made by AI Studio. Setup and uninstall use this file to recognise it.>"%WS%\.ai-studio-workspace"

if exist "%UVDIR%\uv.exe" goto :python
call :verify
if not errorlevel 1 goto :unpack
"%SYS%\curl.exe" --fail --location --retry 5 --retry-all-errors --connect-timeout 30 -C - --progress-bar -o "%ZIP%" "%UV_URL%"
if errorlevel 1 goto :no_net
call :verify
if errorlevel 1 goto :bad_hash
:unpack
"%SYS%\tar.exe" -xf "%ZIP%" -C "%UVDIR%"
if errorlevel 1 goto :bad_unpack

:python
set "UV_CACHE_DIR=%WS%\cache\uv"
set "UV_PYTHON_INSTALL_DIR=%WS%\tools\python"
set "UV_PYTHON_BIN_DIR=%WS%\tools\python-bin"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_PYTHON_INSTALL_REGISTRY=0"
set "UV_NO_CONFIG=1"
set "UV_LINK_MODE=copy"
"%UVDIR%\uv.exe" venv --quiet --no-project --clear --python %PY_VERSION% "%WS%\envs\base"
if errorlevel 1 goto :no_python
exit /b 0

:verify
if not exist "%ZIP%" exit /b 1
"%SYS%\certutil.exe" -hashfile "%ZIP%" SHA256 | "%SYS%\findstr.exe" /i /c:"%UV_SHA%" >nul
exit /b %ERRORLEVEL%

:bad_hash
del /q "%ZIP%" 2>nul
echo ERROR: the downloaded file failed its SHA-256 check and was removed. Run the same command again.
exit /b 1
:no_net
echo ERROR: could not download uv from github.com. Check the internet connection or proxy, then run the same command
echo        again; the download continues where it stopped.
exit /b 1
:bad_unpack
echo ERROR: could not unpack "%ZIP%". Delete that file and run the command again.
exit /b 1
:no_python
echo ERROR: could not install the private Python. Run the same command again; finished downloads are kept.
exit /b 1
:not_empty
echo ERROR: "%WS%" already contains other files. Nothing was changed.
echo        Choose a new or empty folder, for example a subfolder:  --workspace "%WS%\PromptFrame Workspace"
exit /b 2
:no_write
echo ERROR: cannot create folders in "%WS%". Choose a writable place with --workspace "D:\PromptFrame Workspace".
exit /b 1
:no_curl
echo ERROR: curl.exe is missing from Windows. PromptFrame needs Windows 10 version 1803 or newer.
exit /b 1
:bad_arch
echo ERROR: PromptFrame supports 64-bit x86 Windows only. This PC reports %PROCESSOR_ARCHITECTURE%.
exit /b 1
