@echo off
chcp 65001 >nul
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
> "%STARTUP%\Orrery.vbs" echo CreateObject("WScript.Shell").Run "wscript.exe ""%~dp0orrery_arka_plan.vbs""", 0, False
echo Orrery artik bilgisayar acilinca arka planda baslayacak.
echo Haritayi acmak icin tarayicida: http://localhost:4747
wscript.exe "%~dp0orrery_arka_plan.vbs"
pause
