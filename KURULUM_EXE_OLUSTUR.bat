@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DOT Media - Windows Setup Builder
where py >nul 2>nul
if errorlevel 1 (
 echo [HATA] Python Launcher bulunamadi. Python 3.10+ kurun.
 goto fail
)
py -3 -m pip install -r requirements.txt
if errorlevel 1 goto fail
py -3 -m pip install "pyinstaller>=6,<7"
if errorlevel 1 goto fail
if not exist "dot-icon.ico" (
 echo [HATA] dot-icon.ico bulunamadi.
 goto fail
)
py -3 -m PyInstaller --noconfirm --clean --windowed --onedir --name DOT_Media --icon "dot-icon.ico" --add-data "index.html;." --add-data "dot-icon.png;." --collect-all webview --collect-all yt_dlp --collect-all gallery_dl --collect-all instaloader app.py
if errorlevel 1 goto fail
if not exist "dist\DOT_Media\DOT_Media.exe" goto fail
if exist "ffmpeg.exe" copy /Y "ffmpeg.exe" "dist\DOT_Media\_internal\ffmpeg.exe" >nul
if exist "ffprobe.exe" copy /Y "ffprobe.exe" "dist\DOT_Media\_internal\ffprobe.exe" >nul
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
 echo [HATA] Inno Setup 6 bulunamadi. https://jrsoftware.org/isinfo.php adresinden kurun.
 goto fail
)
"%ISCC%" "installer\DOT_BUNO_Setup.iss"
if errorlevel 1 goto fail
echo.
echo [BASARILI] release klasorunde tek Setup.exe hazir.
explorer "release"
pause
exit /b 0
:fail
echo.
echo [HATA] Kurulum paketi olusturulamadi. Yukaridaki hatayi kontrol edin.
pause
exit /b 1
