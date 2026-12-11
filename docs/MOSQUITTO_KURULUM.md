# Mosquitto Broker Kurulum ve Test Rehberi (Windows)

Broker proje klasöründeki yapılandırmayla, yönetici yetkisi olmadan çalışır. Ağdan yalnızca TLS
(8883) ile, düğüm başına hesapla erişilir. Gerekçeler: [GUVENLIK.md](GUVENLIK.md).

## 1. Kurulum
1. https://mosquitto.org/download → Windows 64-bit kurulum dosyası (varsayılan yol:
   `C:\Program Files\mosquitto`). "Service" seçeneğine gerek yok.
2. Sertifika ve hesaplar: `python scripts/guvenlik_kur.py` (GUVENLIK.md §6).
3. Güvenlik duvarı ve eski servis: GUVENLIK.md §6, adım 2.

## 2. Başlatma
`scripts\baslat.bat` ya da yalnızca broker, proje kökünden:
```
"C:\Program Files\mosquitto\mosquitto.exe" -c backend\mosquitto.conf
```
`Opening ipv4 listen socket on port 8883` ve `... 1883` satırları görünmeli. Günlük:
`guvenlik\mosquitto.log`.

## 3. Test
Hesap, TLS ve ACL kontrolleri otomatiktir (broker ve backend açıkken):
```
python scripts/test_guvenlik.py
```

## 4. Sık karşılaşılan hatalar
- `Unable to open ... guvenlik/...`: betik çalıştırılmamış ya da broker proje kökünden
  başlatılmamış (yollar köke göredir).
- `not authorised`: hesap yok ya da parola değişmiş → `guvenlik_kur.py`, ardından broker'ı yeniden
  başlat. Yeni düğüm: `python scripts/guvenlik_kur.py --dugum dugum4`.
- `Address already in use`: başka bir Mosquitto açık (eski Windows servisi olabilir).
- Yayın kabul edilmiyor (PUBACK 135): ACL; düğüm yalnızca kendi konularına yazabilir.
