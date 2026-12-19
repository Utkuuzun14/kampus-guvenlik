# Proje İlerleme Notu

Son güncelleme: 19 Aralık 2026

Proje yönü (danışman onayı, Aralık 2026): **Sistem Odaları için Siber-Fiziksel Güvenlik
Nöbetçisi.** Fiziksel sensör olayları (hareket, duman, alev) ağ olaylarıyla ilişkilendirilir;
tespitler MITRE ATT&CK teknik kimlikleriyle eşlenir.

## Şu anki durum

Sistem gerçek donanımla uçtan uca çalışıyor ve test edildi:

```
ESP32-S2 (dugum1: PIR, MQ-2, alev)      Ağ nöbetçisi (laptop, pasif ARP/DHCP)
        │ MQTT + TLS 8883                        │ MQTT + TLS 8883
        └──────────────► Mosquitto ◄─────────────┘
                             │
                  FastAPI (kural motoru, SQLite)
                             │ HTTPS + WebSocket          + e-posta (kritik/yüksek)
                      React komuta paneli
```

Testler: T1–T23 otomatik (hepsi başarılı), T13–T16 elle donanım testleri, 30 birim testi
(`scripts/test_ag.py`), T19 yük testi, 60 dk gerçek izleme. Ayrıntı: `docs/TEST_SONUCLARI.md`.

## Tamamlananlar (tarih sırasıyla)

| Tarih | Ne yapıldı |
|---|---|
| 28–30.09.2026 | Mimari ve sözleşmeler, Mosquitto, FastAPI backend, sahte veri üreteci, React paneli (WebSocket, canlı duman grafiği) |
| 04.10.2026 | Düğüm durumu, olay filtreleme, tek tıkla başlatma (`baslat.bat`), ilk test senaryoları |
| 12.10.2026 | Komuta merkezi paneli (kampüs haritası, analitik), e-posta bildirimi, LWT, çoklu düğüm, histerezis, veritabanı sıfırlama, performans ölçümleri |
| 15.10.2026 | Alarm onaylama (olay yaşam döngüsü), akıllı kurallar (yangın teyidi, güvenlik modu), kullanıcı girişi ve rol tabanlı yetki |
| 27.10.2026 | ESP32-S2 firmware (PIR, MQ-2, alev) |
| 23.11.2026 | Gerçek sensörler, donanım testleri (T13–T16), bağlantı kararlılığı (çevrimdışı toleransı, hareket kenarı + bekleme), iki Wi-Fi ağı + mDNS |
| 02.12.2026 | Cihaz sağlığı (RSSI, bellek, uptime; firmware + backend + panel, T20) |
| 11.12.2026 | Ölçeklenebilirlik yük testi (T19) |
| 12.12.2026 | Güvenlik sertleştirmesi: MQTT TLS, düğüm başına hesap + ACL, HTTPS, HttpOnly oturum; firmware 1.3.0 gerçek kartta doğrulandı |
| 14.12.2026 | **Mesaj bütünlüğü ve sahte veri tespiti:** firmware 1.4.0 (HMAC-SHA256 imza + NVS'de monoton sayaç), backend doğrulama ve tekrar oynatma reddi (ATT&CK for ICS T0856/T0830), gerçek veriden türetilen fiziksel tutarlılık kuralları ("şüpheli veri"), `scripts/saldiri_demo.py`, panelde "Siber-Fiziksel" bölümü, T24–T26 |
| 20.12.2026 | **Tek harita, Bölge Detayı = düğüm karnesi:** Panelin tek haritası Komuta Merkezi'ndeki dijital ikiz (dugum3 Yurt eklendi). "Kampüs Haritası" sayfası **Bölge Detayı** oldu ve haritasız bir **düğüm karnesine** dönüştü: düğüm sekmeleri, kimlik şeridi (firmware, sinyal, son veri, imza), PIR / MQ-2 / Alev / Ağ tanığı kartları, duman göstergesi ve grafiği, tanık grafiği, yalnız o düğümün olayları, mesaj bütünlüğü sayaçları ve cihaz sağlığı. Üstte 3 düğümün canlı kartları (durum, PIR/MQ-2/Alev, tanık, son olay, 24 sa yüksek/kritik sayısı); **Son 24 saat** özeti (hareket, alarm, tanık uyuşmazlığı, kopma) ve 5 satırlı zaman şeridi; **Donanım** kartı (sensör modelleri, GPIO pinleri, gerçek kart / benzetim ayrımı). İkizde düğüme tıklamak bu karneyi açar. 2B kuşbakışı/perspektif kroki ve fotoğrafları kaldırıldı (`KampusHaritasi`, `haritaKatmanlari`). `test_arayuz.py` 13/13 |
| 19.12.2026 | **Ağ Tanıklığı (dal `ag-tanikligi`, 19.12'de PR #3 ile main'e birleşti):** CSI uygulanabilirlik denemesi (50 paket/sn); firmware 1.5.0 (Wi-Fi CSI hareket skoru, 30 sn kalibrasyon, "0" butonu ile yeniden kalibrasyon, imzalı `.../rf`); backend PIR ↔ RF karşılaştırma (doğrulandı / hayalet hareket T0832 / PIR körleme T0815 / tanık yok); panelde Tanıklar kartı ve rozetler; T27–T31; `scripts/tanik_deneme.py` |
| 19.12.2026 | **Ağ Tanıklığı karar modeli (dal `ag-tanikligi`):** uyuşmazlık teşhis değil — durumlar doğrulandı / PIR uyuşmazlığı / RF uyuşmazlığı / tanık zayıf / kanıt yok; tırmanma: tek → bilgi, 10 dk'da ≥ 3 → uyarı (orta, T0832/T0815), + yeni cihaz + mesai dışı/gece → kritik "fiziksel sızma şüphesi" (T1200); imzalı tanık kalitesi (geçerli/beklenen örnek, RSSI, kalibrasyon kimliği, yöntem) ve panelde kalite satırı; hareket sırasında kalibrasyon alınmaz; ATT&CK v19: T0856 → T1692.002; ölçüm aracı deneme birimli, eşikler sabit, gecikme alanları; belge dili (802.11bf uygulanmadı, "farklı fiziksel prensiple çalışan ikinci tanık", kapsama farkı sınırlılığı); T27–T33 |
| 13.12.2026 | **Siber-fiziksel katman:** ağ nöbetçisi (yeni cihaz, ARP zehirleme, ağ taraması), fiziksel sızma korelasyonu, MITRE ATT&CK eşlemesi, panelde "Ağ" kartı; gerçek denemeler (fiziksel sızma alarmı 38–48 ms) ve 60 dk kararlılık izlemesi |

## 18 Aralık 2026: Arayüz v2, diğer sayfalar (dal arayuz-sayfalar)

Genel Bakış'taki tasarım dili sol raydaki öbür sayfalara da uygulandı. Davranış, backend ve hook'lar değişmedi.

- **Ortak KPI şeridi:** `KpiKart.jsx` (KpiKart + KpiSeridi). Genel Bakış ve aşağıdaki sayfalar aynı kartları kullanıyor. Hesaplar `SayfaKpi.js`'te, paneldeki mevcut veriden; yeni istek yok.
- **Kampüs:** Düğümler (çevrimiçi), alarmdaki bölge, seçili düğümün dumanı, son 1 saatteki hareket.
- **Siber-Fiziksel:** İmzalı mesaj, reddedilen, fiziksel sızma, bilinmeyen cihaz. Üst bardaki başlığı tekrar eden iç başlık kaldırıldı; zaman çizelgesine başlık ve sağda filtreler eklendi.
- **Olaylar:** Bugün, açık alarm, görülmedi, kritik + yüksek. Tabloya arama kutusu (düğüm, sensör, açıklama), kayan gövde ve sabit başlık, satırın solunda önem rengi çizgisi eklendi.
- **Cihaz Sağlığı:** Çevrimiçi, ortalama sinyal (en zayıf düğüm), 24 saatte kopma, toplam mesaj hızı. Sinyal grafiği yalnızca son 1 saati çiziyor; önceden eski kayıtlar grafiği ezip noktalara çeviriyordu.
- **Analitik:** "Düğüme göre" ve "Sensöre göre" dağılım kartları (son 7 gün).
- **Test:** `test_arayuz.py` A10 artık yakalanmamış sayfa hatalarını (`pageerror`) ve boş kalan sayfayı da yakalıyor. Geliştirme sırasında Kampüs sayfası bir React hatasıyla boş kalmıştı; eski A10 bunu kaçırıyordu, yenisi yakaladı.

**Sonuçlar:**
- `npm run build` ve `npm run lint`: hatasız; lint'teki 8 uyarı önceden vardı.
- `test_arayuz.py`: 14/14.
- Ekran görüntüleri yeniden alındı (`results/arayuz/`, 28 dosya), 12 px altı yazı yok.
- JS 725.16 kB (gzip 213.55).

## 18 Aralık 2026: Arayüz v2 (dal arayuz-v2)

Davranış, backend ve mevcut hook'lar değişmedi; CSP `script-src 'self'` korundu.

- **Tasarım token'ları:** App.css ve bileşenlerdeki sabit renk/px değerleri `styles/tokens.css`'e
  taşındı (yazı ölçeği 12–48, boşluk, köşe, süre). 1920x1080 ve 1366x768'de 12 px altı yazı yok
  (harita etiketleri ekran ölçeğine göre en az 13 px).
- **Genel Bakış:** 5 KPI (aktif alarm, kritik, düğüm sağlığı, ağ durumu, imza bütünlüğü) + trend;
  ortada kampüs dijital ikizi (iki açı, aktif sızmada saldırı izi); sağda canlı olay akışı
  (tür simgesi, önem rengi, ATT&CK rozeti, kayarak giriş); "Siber-Fiziksel Durum" şeridi.
  Eski özet kartları Analitik sayfasında.
- **Alarm bandı:** önem rengine göre (kritik kırmızı + nabız, yüksek turuncu); azaltılmış
  harekette nabız yok; Görüldü/Çöz 56 px.
- **Sunum modu:** üst bar düğmesi + P; yazılar %25 büyük, ikincil paneller gizli; localStorage.
- **Durumlar:** yükleniyor iskeletleri, boş durumlar, WebSocket koptu şeridi, 3 px odak halkası,
  KPI sayı geçişleri.
- **Giriş ekranı:** proje adı, Samsun Üniversitesi, "Siber-Fiziksel Güvenlik Nöbetçisi".
- **Kontrol:** `npm run build` ve `npm run lint` hatasız (lint: 8 eski uyarı, yeni yok).
  `python scripts/test_arayuz.py` 14/14. Ekran görüntüleri `results/arayuz/` (2 boyut × 7 ekran
  × normal/sunum = 28; `python scripts/arayuz_goruntu.py`).
- **Paket boyutu (main → arayuz-v2):** JS 688.85 kB (gzip 202.01) → 717.79 kB (gzip 211.44);
  CSS 34.64 kB (gzip 7.49) → 61.57 kB (gzip 11.76); dist 1.2 MB → 2.0 MB (fark çoğunlukla artık
  yerel sunulan yazı tipleri).

## 14 Aralık 2026 oturumu: sonuçlar

- **İmza:** her mesaj (LWT dahil) `HMAC-SHA256(düğüm anahtarı, konu + "
" + gövde)`; gövde sayaç
  ve zamanı içerir. Anahtar düğüme özel (sunucudaki ana anahtardan türetilir), hiçbir anahtar
  ekrana yazılmaz ve commit edilmez. Sayaç kartta NVS'de (1000 yayında bir yazma), backend'de
  `imza_sayaclari` tablosunda kalıcı.
- **Red:** imzasız / yanlış imzalı → `imza_yok` / `imza_gecersiz` (yüksek, T0856); tekrar →
  `tekrar_oynatma` (yüksek, T0830). Kural motoruna ve geçmişe girmez; 30 sn'de bir olay.
- **Şüpheli veri:** ADC dışı, bir örnekte > 3000 düşüş (17.12'de 1650'den yükseltildi: gerçek çakmak testinde yanlış
  pozitif), 21 örnek donma (gerçek veriden; artış
  sınırı yok çünkü gerçek gaz tek örnekte +2845 yaptı). Alarmı bastırmaz.
- **Saldırı demosu:** 5 senaryo, panele tepki 6–30 ms. Yalnızca yerel broker, test hesabı.
- **Testler:** T24 24/24, T25 20/20 (17.12, eşik 3000, gerçek kart denemesi dahil), T26 8/8; T1–T26 tam çalıştırma `docs/TEST_SONUCLARI.md`.
- **Gerçek kart (1.4.0):** 10 dk kopma 0, 200/200 tur, 777/777 imza bağımsız doğrulandı, yeniden
  başlatmada sayaç 1000'den devam etti; eski 1.3.0'ın imzasız mesajları reddedildi (2 olay, 1 mail).

## 13 Aralık 2026 oturumu: sonuçlar

- **Tespitler ve ATT&CK:** yeni cihaz (orta, T1200), ARP zehirleme (kritik, T1557.002), ağ taraması
  (yüksek, T1018). Kaynak attack.mitre.org v20.1; gerekçe `docs/SOZLESMELER.md` §4.1.
- **Fiziksel sızma:** bir düğümde hareket + ağda yeni cihaz, 120 sn içinde, sıra fark etmez →
  kritik. Gece/mesai dışında "MESAİ DIŞI" vurgusu ve her alarm için ayrı e-posta (5 dk mail
  beklemesinden muaf).
- **Gerçek deneme** (telefon erişim noktası, ikinci telefon + PIR): ilk ağ paketinden panele
  yeni cihaz 22–32 ms, fiziksel sızma 38–48 ms; e-postalar geldi; yanlış alarm yok.
- **60 dk izleme:** kopma 0, mesaj kaybı 0 (1200/1200 tur), ağda yanlış alarm 0, bellek sızıntısı yok.
- **Bulunan ve düzeltilenler:** Türkçe büyük harf ("MESAI" → "MESAİ"), T21'in Windows güven
  deposuna bağlı kontrolü, öğrenme modunun zaten bağlı cihazları kaçırması.

## Sıradaki adımlar

- [x] **Firmware 1.5.0 karta yüklendi** (19.12.2026 15:43): CSI açık, kalibrasyon tamam, rf imzaları
      kabul, sensör mesajları bozulmadı (ilk yüklemedeki `rfBaslat` sıra hatası düzeltildi; yedekler
      `firmware/yedek/firmware-1.4.0.bin` ve `firmware-1.5.0.bin`, yerel).
- [ ] **Ağ Tanıklığı ölçümleri (19.12.2026):** `scripts/tanik_deneme.py` ile denemeler
      (deneme birimli; senaryo başına hedef 50: yuruyus, yavas, cam, bos, pir_disi_rf_yolu,
      rf_disi_pir_alani; önce kalibrasyon oturumu ve `--esikleri-sabitle`, sonra test oturumu;
      60 dk boş oda izleme; boş oda gerekir, zaman darsa rehberdeki kısaltılmış plan ~1,5 saat;
      19.12'de PIR tutma süresi ve telefon yeri düzeltildi) → `results/tanik_olcum.md`; sonuçla rapor Tablo X.9'u güncellemek;
      hoca onayından sonra `ag-tanikligi` dalını main'e birleştirmek. Rehber:
      `docs/TANIK_OLCUM_REHBERI.md`.

- [x] **Firmware 1.4.0 karta yüklendi** (14.12.2026): 10 dk kopma 0, 777/777 imza doğrulandı,
      yeniden başlatmada sayaç geri gitmedi, imza ~380 µs/mesaj.

- [x] **Rapor bölümü taslağı** (14.12.2026): `docs/RAPOR_SIBER_FIZIKSEL.md` (amaç, mimari,
      ağ nöbetçisi + sızma, imza/tekrar, fiziksel tutarlılık, değerlendirme tabloları, sınırlılıklar);
      veriler `docs/RAPOR_VERILERI.md` §14–§15. Kalan: raporun ana dosyasına aktarıp bölüm/tablo
      numaralarını uydurmak.
- [x] **Sunum senaryosuna saldırı demosu** (README 6. adım: `scripts/saldiri_demo.py`, Siber-Fiziksel bölümü).
- [x] **Sunum senaryosu:** README'deki senaryoya siber-fiziksel adım eklendi (5. adım; yabancı telefon +
      hareket → "FİZİKSEL SIZMA · MESAİ DIŞI" + e-posta).
- [x] Ağ nöbetçisi `scripts\baslat.bat`'a eklendi (14.12.2026): `scripts\ag_nobetcisi.json` varsa kendi
      penceresinde açılır, yoksa atlanır.
- [x] PIR'ın süre (Tx) ve menzil (Sx) düğmeleri kısaltıldı (19.12.2026): boş odada PIR
      ısınmadan sonra LOW'a düşüyor; kalibrasyon ve denemeler için gerekliydi.

## Bilinen sınırlar

- Ağ nöbetçisi yalnızca bu bilgisayara gelen ve yayın (broadcast) paketlerini görür: Wi-Fi'de
  başka iki cihaz arasındaki tek-hedefli ARP zehirlemesi görünmez.
- Telefon MAC'ini ağa göre rastgeleleştirebilir; aynı telefon başka bir ağda "yeni cihaz" sayılır.
- Bekleyen korelasyon ve histerezis durumu bellektedir; backend yeniden başlarsa sıfırlanır.
- Ağ Tanığı erişim noktasının yerine duyarlıdır (telefon hareket ederse RF değişir); tanığın
  kendisi de Wi-Fi algılama sahteciliğiyle hedef alınabilir (docs/GUVENLIK.md §7).

## Sistemi başlatma (her oturum başında)

1. `scripts\baslat.bat` → panel derlenir; broker, backend (panel dahil), ağ nöbetçisi ve sahte
   üreteç ayrı pencerelerde açılır. Gerçek kart takılıyken: `scripts\baslat.bat dugum2,dugum3`.
   Panel: https://localhost:8000
2. Ağ nöbetçisi `scripts\ag_nobetcisi.json` varsa otomatik açılır; laptop kendi erişim noktasında
   olmalı ve dosyadaki `alt_ag` o ağa uymalı (değilse nöbetçi kendini durdurur). İlk kez ya da
   yeni ağda önce elle öğrenme: `python scripts\ag_nobetcisi.py --ogren 300`.
3. Kurulum ayrıntıları: `README.md`, güvenlik: `docs/GUVENLIK.md`.
