@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Orrery
where py >nul 2>nul && (py -3 server.py & goto :eof)
where python >nul 2>nul && (python server.py & goto :eof)
if exist "%USERPROFILE%\anaconda3\python.exe" ("%USERPROFILE%\anaconda3\python.exe" server.py & goto :eof)
echo Python bulunamadi. https://www.python.org/downloads/ adresinden kurup tekrar dene.
pause
