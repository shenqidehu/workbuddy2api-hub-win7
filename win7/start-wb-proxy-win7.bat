@echo off
setlocal EnableExtensions
rem ===========================================================
rem  WorkBuddy2API-Hub - Windows 7 launcher
rem
rem  Differences from start-wb-proxy.bat (which is unchanged and
rem  still works on Windows 10/11):
rem    * pins the console and the interpreter to UTF-8. The gateway
rem      logs a few characters outside the ANSI code page; on a
rem      Chinese Windows 7 the console is cp936 and an unencodable
rem      log line would kill the process with UnicodeEncodeError.
rem    * points WB_CA_BUNDLE at cacert.pem when the operator drops
rem      one next to this script. Windows 7's root store stopped
rem      being updated in 2020, so a freshly issued upstream
rem      certificate can fail verification there.
rem    * keeps the probe-only contract of the upstream launcher:
rem      exit code 3 means "port free, safe to start".
rem
rem  ASCII only on purpose: .bat files are parsed with the console
rem  code page, so non-ASCII text breaks the parser.
rem  No %VAR% inside an if( ... ) block: a path containing ( or )
rem  would break the cmd.exe parser. Every check uses goto.
rem ===========================================================

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8788"
set "HERE=%~dp0"
set "SCRIPT=%HERE%wb_proxy.py"
set "PYE=%HERE%python\python.exe"
set "PYW=%HERE%python\pythonw.exe"

if exist "%HERE%cacert.pem" set "WB_CA_BUNDLE=%HERE%cacert.pem"

set "LANARG="
if /i "%WB_WIN7_LAN%"=="1" set "LANARG=--lan"

if not exist "%SCRIPT%" goto no_script
if not exist "%PYE%" goto no_python

rem The console code page is still the OS default here on purpose: a
rem path with Chinese characters has to be compared in the code page
rem the OS gave us, and chcp 65001 before that comparison breaks
rem if-exist on some Windows 7 builds. UTF-8 is switched on below,
rem right before the interpreter starts.
rem
rem Ask first, in this window, with the same check the service runs.
rem 3 = free, anything below 3 = refused (port taken or import error).
"%PYE%" "%SCRIPT%" --port %PORT% %LANARG% --probe-only
if errorlevel 3 goto start

echo.
echo  Nothing was started: port %PORT% is already in use, or the
echo  gateway failed to import. Read the lines above.
echo  To restart the running copy use restart-wb-proxy.bat.
echo.
pause
exit /b 0

:start
rem From here on the child process owns the console, so switch it to
rem UTF-8: the gateway logs a few characters outside the ANSI code
rem page and an unencodable line would kill it with
rem UnicodeEncodeError on a Chinese Windows 7.
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if /i "%WB_LAUNCH_MODE%"=="console" goto foreground

rem Silent mode: pythonw has no console window and nothing in the
rem taskbar. A separate log viewer opens on top; closing the viewer
rem only closes the viewer.
start "" "%PYW%" "%SCRIPT%" --port %PORT% %LANARG%
if not exist "%HERE%console_tail.py" exit /b 0
start "" "%PYE%" "%HERE%console_tail.py" --port %PORT%
exit /b 0

:foreground
echo ===========================================================
echo   WorkBuddy2API-Hub  (Windows 7 build)
echo.
echo   API      : http://127.0.0.1:%PORT%/v1
echo   Dashboard: http://127.0.0.1:%PORT%/
echo.
echo   Python   : %PYE%
echo.
echo   Keep this window open. Closing it stops the server.
echo   Press Ctrl+C to stop.
echo ===========================================================
echo.
"%PYE%" "%SCRIPT%" --port %PORT% %LANARG%
echo.
echo [server exited]
pause
exit /b 0

:no_script
echo [ERROR] wb_proxy.py not found next to this script.
echo         expected: %SCRIPT%
pause
exit /b 1

:no_python
echo [ERROR] python\python.exe not found.
echo.
echo This is the Windows 7 package: it ships CPython 3.8.10 under
echo python\ . If you copied the launcher into another folder,
echo either copy python\ as well or edit PYEXE below.
echo.
echo Windows 7 SP1 x64 also needs KB2999226 (Universal C Runtime)
echo before python38.dll can load. Run check-win7-prereqs.bat.
pause
exit /b 1
