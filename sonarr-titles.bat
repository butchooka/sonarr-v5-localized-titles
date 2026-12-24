@echo off
setlocal EnableExtensions
title Sonarr titles
cd /d "%~dp0"
set "PYTHONUTF8=1"

call :find_python
if defined PY goto run

echo Python 3.9 or newer is required, but was not found.
echo.
where winget >nul 2>nul
if errorlevel 1 goto manual

if defined SONARR_TITLES_YES goto install
choice /c YN /m "Install Python 3.13 now with winget"
if errorlevel 2 goto manual

:install
winget install --exact --id Python.Python.3.13 --scope user --source winget
call :find_python
if defined PY goto run
echo.
echo Python was not found after the installation. Close this window and start the file again.
goto failed

:manual
echo Install Python from https://www.python.org/downloads/ and start this file again.
goto failed

:run
%PY% "%~dp0scripts\sonarr_titles.py" %*
set "RESULT=%ERRORLEVEL%"
rem Keep the window open after a double click, but not when it is used with a command.
if "%~1"=="" pause
exit /b %RESULT%

:failed
if "%~1"=="" pause
exit /b 1

:find_python
set "PY="
call :try py -3
call :try python
rem A new installation is not in the PATH of this window yet.
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do call :try "%%~D\python.exe"
exit /b 0

:try
if defined PY exit /b 0
%* -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 set PY=%*
exit /b 0
