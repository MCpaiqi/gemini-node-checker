@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if %errorlevel% equ 0 (
  start "" pyw -3 run_gui.pyw
) else (
  pythonw run_gui.pyw
)
