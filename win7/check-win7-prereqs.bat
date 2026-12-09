@echo off
setlocal EnableExtensions
rem ===========================================================
rem  Windows 7 prerequisite check.
rem
rem  Answers three questions in order, because they fail with
rem  three different messages and the fixes are different:
rem    1. can python38.dll load at all (missing UCRT -> KB2999226)
rem    2. do the modules the gateway imports exist (ssl / sqlite3)
rem    3. does the app import chain work and is the port free
rem
rem  ASCII only: .bat is parsed with the console code page.
rem  No %VAR% inside if( ... ) blocks - goto only.
rem ===========================================================

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8788"
set "HERE=%~dp0"
set "PYE=%HERE%python\python.exe"
set "SCRIPT=%HERE%wb_proxy.py"

echo ===========================================================
echo   Windows 7 prerequisite check
echo ===========================================================
echo.
echo [os]
ver
echo.

if not exist "%PYE%" goto no_python

echo [1/4] interpreter
"%PYE%" -c "import sys;print('  python', sys.version.split()[0])"
if errorlevel 1 goto bad_ucrt

echo [2/4] modules the gateway imports
"%PYE%" -c "import ssl, sqlite3, hashlib, ctypes, http.server, urllib.request, zipfile, gzip;print('  imports ok')"
if errorlevel 1 goto bad_module
"%PYE%" -c "import ssl;print('  openssl', ssl.OPENSSL_VERSION)"
"%PYE%" -c "import sqlite3;print('  sqlite', sqlite3.sqlite_version)"
"%PYE%" -c "import hashlib;print('  pbkdf2 bytes', len(hashlib.pbkdf2_hmac('sha256', b'a', b'b', 1000)))"

echo [3/4] package shape
if exist "%HERE%python\python38._pth" echo   _pth present
if not exist "%HERE%python\python38._pth" echo   [WARN] python\python38._pth missing: import wb_* will fail
if exist "%HERE%release-manifest.json" echo   [WARN] release-manifest.json present - the updater could replace python\ with 3.12
if not exist "%HERE%release-manifest.json" echo   no manifest: self-update disabled, as intended
if exist "%HERE%cacert.pem" echo   cacert.pem present - WB_CA_BUNDLE will use it
if not exist "%HERE%cacert.pem" echo   no cacert.pem - trusting the Windows root store only

echo [4/4] import chain and port %PORT%
"%PYE%" "%SCRIPT%" --port %PORT% --probe-only
if errorlevel 3 goto port_free
echo.
echo   [FAIL] probe-only returned %errorlevel%
echo   exit 3 means "port free". Below that the port is taken or
echo   the import chain failed - the lines above say which.
echo.
pause
exit /b 1

:port_free
echo   ok: import chain works and port %PORT% is free
echo.
echo All checks passed. Start with start-wb-proxy-win7.bat
pause
exit /b 0

:no_python
echo [FAIL] python\python.exe not found under %HERE%
echo        This package ships CPython 3.8.10 in python\ .
pause
exit /b 1

:bad_ucrt
echo.
echo [FAIL] python38.dll could not start.
echo        Windows 7 SP1 x64 needs the Universal C Runtime:
echo          KB2999226  (or vc_redist.x64 2015-2019)
echo        and, for the official 3.8 installer layout, KB2533623.
pause
exit /b 1

:bad_module
echo.
echo [FAIL] one of ssl / sqlite3 / hashlib / ctypes failed to import.
echo        Usually the same missing UCRT as above; if the message
echo        names a .dll, install KB2999226 then retry.
pause
exit /b 1
