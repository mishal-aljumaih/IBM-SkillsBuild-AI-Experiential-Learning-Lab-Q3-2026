@echo off
setlocal
cd /d "%~dp0"

echo Stopping Eye ^& Body Care Agent background sensor...
powershell -NoProfile -NonInteractive -Command ^
  "$procs = Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'pythonw.exe' -or $_.Name -eq 'python.exe') -and $_.CommandLine -like '*activity_sensor.py*' }; if ($procs) { $procs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Write-Output ('Stopped ' + $procs.Count + ' background sensor process(es).') } else { Write-Output 'No background sensor process is currently running.' }"
