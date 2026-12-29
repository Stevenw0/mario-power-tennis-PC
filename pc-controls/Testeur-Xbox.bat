@echo off
setlocal
cd /d "%~dp0"
set "pcPython=%USERPROFILE%\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe"
if exist "%pcPython%" (
  start "" "%pcPython%" "%~dp0tester-xbox.pyw"
  exit /b
)
where pyw.exe >nul 2>nul
if not errorlevel 1 (
  start "" pyw.exe -3 "%~dp0tester-xbox.pyw"
  exit /b
)
echo Python 3 avec Tkinter est necessaire pour ouvrir le testeur.
pause
exit /b 1
