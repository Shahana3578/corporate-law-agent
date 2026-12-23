@echo off
rem Runs the project on Windows 10 or 11 without Docker and without admin rights.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0local\start.ps1"
if errorlevel 1 pause
