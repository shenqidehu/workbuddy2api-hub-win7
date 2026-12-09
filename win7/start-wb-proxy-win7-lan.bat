@echo off
setlocal EnableExtensions
rem LAN mode: listen on 0.0.0.0 instead of 127.0.0.1 so other
rem machines can reach the gateway. Everything else (UTF-8, port
rem probe, silent start) is inherited from start-wb-proxy-win7.bat.
rem
rem A gateway reachable from the LAN without a key is an open proxy
rem for anyone on that network. Set WB_PROXY_KEY before starting,
rem or generate a key in the panel right after the first start.
set "WB_WIN7_LAN=1"

if not "%WB_PROXY_KEY%"=="" goto run
if not "%API_KEY%"=="" goto run
echo.
echo  [WARN] No API key set. The gateway will accept requests from
echo         any host that can reach port %~1 on this machine.
echo         Set WB_PROXY_KEY first, or open the panel and create
echo         one under Settings - API keys.
echo.

:run
call "%~dp0start-wb-proxy-win7.bat" %*
exit /b %errorlevel%
