@echo off
curl -s -X POST -H "X-Orrery: 1" http://localhost:4747/api/quit >nul 2>nul && echo Orrery durduruldu. || echo Orrery zaten calismiyor.
timeout /t 2 >nul
