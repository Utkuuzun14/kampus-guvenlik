#Requires -RunAsAdministrator
# Bir kez, YÖNETİCİ PowerShell'de (docs/GUVENLIK.md):
#   powershell -ExecutionPolicy Bypass -File scripts\yonetici_guvenlik.ps1
#
# 1. Güvenlik duvarı: şifresiz 1883 izni ve mosquitto.exe'ye her portu açan kurallar
#    silinir; yalnızca TLS portu 8883, yalnızca yerel alt ağdan açılır.
# 2. Eski "mosquitto" Windows servisi kapatılır: Program Files'taki eski yapılandırmayla
#    (0.0.0.0:1883, ortak parola) açılışta kendiliğinden başlayabiliyordu.
# 3. O yapılandırmanın parola dosyası (açığa çıkmış ortak hesap) silinir.
$ErrorActionPreference = 'Stop'
$klasor = 'C:\Program Files\mosquitto'

Get-NetFirewallRule -DisplayName 'Mosquitto 1883', 'mosquitto', 'Mosquitto 8883 (TLS)' -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'Mosquitto 8883 (TLS)' -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort 8883 -RemoteAddress LocalSubnet -Profile Any `
    -Program "$klasor\mosquitto.exe" | Out-Null

if (Get-Service mosquitto -ErrorAction SilentlyContinue) {
    Stop-Service mosquitto -Force
    Set-Service mosquitto -StartupType Disabled
}
Remove-Item "$klasor\passwd" -ErrorAction SilentlyContinue

Get-NetFirewallRule -DisplayName 'Mosquitto*' | Select-Object DisplayName, Enabled, Profile, Action
Get-Service mosquitto -ErrorAction SilentlyContinue | Select-Object Name, Status, StartType
