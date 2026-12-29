@echo off
rem PromptFrame command layer for cmd and PowerShell. No admin rights, no PATH change, no execution-policy change.
setlocal EnableExtensions DisableDelayedExpansion
set "STUDIO_HOME=%~dp0"
set "LOCALCFG=%STUDIO_HOME%.studio-local"
set "WS="
set "FIRST=%~1"

rem --workspace DIR is read here because Python itself is installed inside the workspace.
if /i not "%~1"=="setup" goto :have_args
:scan
if "%~1"=="" goto :have_args
if /i "%~1"=="--workspace" goto :take_ws
shift /1
goto :scan
:take_ws
if "%~2"=="" goto :bad_ws
set "WS=%~f2"
goto :have_ws
:have_args
if defined AI_STUDIO_WORKSPACE set "WS=%AI_STUDIO_WORKSPACE%"
if defined WS goto :have_ws
if exist "%LOCALCFG%\workspace.txt" set /p WS=<"%LOCALCFG%\workspace.txt"
if not defined WS set "WS=%STUDIO_HOME%workspace"
:have_ws
set "AI_STUDIO_WORKSPACE=%WS%"
set "PY=%WS%\envs\base\Scripts\python.exe"
if exist "%PY%" goto :run

if /i "%FIRST%"=="setup" goto :bootstrap
echo PromptFrame is not installed yet. Run this first:
echo.
echo     studio setup --minimal
echo.
exit /b 3

:bootstrap
call "%STUDIO_HOME%installer\bootstrap.cmd" "%WS%"
if errorlevel 1 exit /b 1
if not exist "%PY%" exit /b 1

:run
set "PYTHONPATH="
set "PYTHONHOME="
"%PY%" -X utf8 -s "%STUDIO_HOME%core\main.py" %*
exit /b %ERRORLEVEL%

:bad_ws
echo ERROR: --workspace needs a folder, for example:  studio setup --minimal --workspace "D:\My Videos\PromptFrame"
exit /b 2
