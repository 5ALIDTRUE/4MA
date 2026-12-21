@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
if exist venv\Scripts\uvicorn.exe goto run
if not exist venv py -m venv venv
call venv\Scripts\activate
pip install -r requirements.txt
if errorlevel 1 goto fail
:run
call venv\Scripts\activate
if not exist .env goto env
uvicorn main:app --host 127.0.0.1 --port 8000
pause
exit /b
:env
copy .env.example .env >nul
echo افتح backend\.env واكتب ADMIN_PASSWORD و ADMIN_TOKEN_SECRET ثم شغّل الملف مرة أخرى.
notepad .env
pause
exit /b
:fail
echo فشل تنزيل المكتبات. اتأكد من الإنترنت ومن تثبيت Python ثم شغّل الملف مرة أخرى.
pause
exit /b 1
