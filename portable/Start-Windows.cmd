@echo off
setlocal DisableDelayedExpansion
set "controller=%~dp0Phosphor.html"
if not exist "%controller%" goto missing
for %%B in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
  "%LocalAppData%\Microsoft\Edge\Application\msedge.exe"
) do if exist "%%~B" (
  start "" "%%~B" "%controller%"
  exit /b
)
echo Open Phosphor.html in desktop Chrome or Edge.
pause
exit /b 1
:missing
echo Extract the entire ZIP before starting Phosphor.
pause
exit /b 1
