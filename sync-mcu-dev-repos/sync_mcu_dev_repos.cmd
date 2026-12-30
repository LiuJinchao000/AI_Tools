@echo off
setlocal
set PYTHON=C:\Users\jinchao.liu\AppData\Local\Programs\Python\Python310\python.exe
set BUILD_ARG=
set TASK_NAME=SyncMcuSdkGit
if /I "%~1"=="build" (
  set BUILD_ARG=-Build
  set TASK_NAME=SyncMcuSdkGitEvening
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "E:\AI_Tools\sync-mcu-dev-repos\sync_mcu_dev_repos.ps1" %BUILD_ARG%
set SYNC_RC=%ERRORLEVEL%
call "E:\AI_Tools\gen-compile-commands\run_gcl.cmd"
set GCL_RC=%ERRORLEVEL%
set FINAL_RC=0
if not "%SYNC_RC%"=="0" set FINAL_RC=%SYNC_RC%
if "%FINAL_RC%"=="0" if not "%GCL_RC%"=="0" set FINAL_RC=%GCL_RC%
if not "%FINAL_RC%"=="0" (
  "%PYTHON%" "E:\AI_Tools\notify_task_failure.py" --task %TASK_NAME% --code %FINAL_RC% --log "E:\AI_Tools\sync-mcu-dev-repos\sync.log" --log "E:\AI_Tools\gen-compile-commands\gcl.log"
)
exit /b %FINAL_RC%
