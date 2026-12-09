@echo off
setlocal EnableExtensions
rem Foreground console + "closing the window stops the server".
rem Thin wrapper: the real logic (port probe, UTF-8, python lookup)
rem lives in start-wb-proxy-win7.bat so there is one copy of it.
set "WB_LAUNCH_MODE=console"
call "%~dp0start-wb-proxy-win7.bat" %*
exit /b %errorlevel%
