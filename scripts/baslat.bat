@echo off
REM ============================================================
REM IoT Kampus Guvenlik Sistemi - Tek tikla baslatma (Windows)
REM Broker + Backend (panel dahil) + Sahte Uretec
REM Kullanim:  scripts\baslat.bat                  uc sahte dugum
REM            scripts\baslat.bat dugum2,dugum3    gercek kart dugum1 iken
REM ============================================================
cd /d %~dp0..

if not exist guvenlik\sunucu.key (
    echo Sertifikalar yok. Once: python scripts\guvenlik_kur.py  ^(docs\GUVENLIK.md^)
    pause
    exit /b 1
)

echo Panel derleniyor...
call npm --prefix frontend run build >nul || (echo Panel derlenemedi: cd frontend ^&^& npm install & pause & exit /b 1)

REM 1) Mosquitto broker: agdan yalniz TLS 8883, 1883 yalniz bu bilgisayar
start "MQTT Broker" cmd /k ""C:\Program Files\mosquitto\mosquitto.exe" -c backend\mosquitto.conf"
timeout /t 3 /nobreak >nul

REM 2) Backend + panel (HTTPS)
start "Backend ve Panel" cmd /k "cd /d %cd%\backend && venv\Scripts\activate && uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-server-header --ssl-keyfile ..\guvenlik\sunucu.key --ssl-certfile ..\guvenlik\sunucu.crt"
timeout /t 3 /nobreak >nul

REM 3) Ag nobetcisi (pasif ARP/DHCP dinleme): yalnizca scripts\ag_nobetcisi.json varsa.
REM Bilgisayar o dosyadaki alt agda degilse (or. okul agi) nobetci kendini durdurur.
if exist scripts\ag_nobetcisi.json (
    start "Ag Nobetcisi" cmd /k "cd /d %cd%\backend && venv\Scripts\activate && python ..\scripts\ag_nobetcisi.py"
) else (
    echo Ag nobetcisi atlandi: scripts\ag_nobetcisi.json yok ^(README, "Ag nobetcisi"^).
)

REM 4) Sahte veri uretec
set DUGUMLER=%*
if "%DUGUMLER%"=="" set DUGUMLER=dugum1,dugum2,dugum3
REM cmd virgulu ayirici sayar: "dugum2 dugum3" gelirse birlestir
set DUGUMLER=%DUGUMLER: =,%
start "Sahte Veri" cmd /k "cd /d %cd%\backend && venv\Scripts\activate && python ..\scripts\sahte_veri.py --dugumler %DUGUMLER%"

echo.
echo Panel: https://localhost:8000
echo Ag Nobetcisi penceresi "alt agda degil" hatasiyla kapandiysa bilgisayar baska agdadir.
echo (Tarayici sertifika uyarisi veriyorsa: docs\GUVENLIK.md, "Tarayicinin CA'ya guvenmesi")
echo.
pause
