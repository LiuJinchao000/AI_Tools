@echo off
setlocal
set PYTHON=C:\Users\jinchao.liu\AppData\Local\Programs\Python\Python310\python.exe
"%PYTHON%" "E:\AI_Tools\sync-mcu-release\sync_mcu_release.py" >> "E:\AI_Tools\sync-mcu-release\sync.log" 2>&1
set SYNC_RC=%ERRORLEVEL%
if not "%SYNC_RC%"=="0" (
  "%PYTHON%" "E:\AI_Tools\notify_task_failure.py" --task SyncMcuRelease --code %SYNC_RC% --log "E:\AI_Tools\sync-mcu-release\sync.log"
)
exit /b %SYNC_RC%
