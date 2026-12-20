# Ortak Sözleşmeler — IoT Tabanlı Kampüs Güvenlik Sistemi

Bu doküman, sistemin tüm parçalarının (ESP32-S2 firmware, FastAPI backend,
React arayüz) uyacağı ortak kuralları tanımlar. Herhangi bir parçayı yazmadan
önce buraya bakılır. Buradaki bir şey değişirse, tüm parçalar birlikte güncellenir.

> **Firmware:** `firmware/` (ESP32-S2, PlatformIO) bu sözleşmeyi uygular; MQTT davranışı
> `scripts/sahte_veri.py` ile aynıdır. Pinler ve bağlantı şeması `firmware/README.md`'de.

---

## 1. Mimari zinciri

```
ESP32-S2 (sensör düğümü)          Ağ nöbetçisi (scripts/ag_nobetcisi.py, laptop)
   │  Wi-Fi + MQTT publish             │  ARP/DHCP'yi PASİF dinler, olayları yayınlar
   │  (JSON, QoS 1, LWT)               │  (TLS 8883, hesap "ag")
   ▼                                   ▼
Mosquitto broker  (TLS 8883, düğüm başına hesap + ACL)
   │  MQTT subscribe
   ▼
FastAPI backend  (kural motoru + SQLite + REST/WebSocket)
   │  REST (geçmiş veri)  +  WebSocket (canlı olay)
   ▼
React dashboard
   +  kritik/yüksek olayda → e-posta (SMTP, bkz. §8)
```

---

## 2. MQTT konu (topic) yapısı

Kök önek: `kampus/guvenlik`. Her sensör düğümünün bir `dugum_id`'si vardır
(örn. `dugum1`), böylece ileride birden fazla düğüm eklenebilir.

| Konu | Yön | Yayınlayan | Açıklama |
|------|-----|-----------|----------|
| `kampus/guvenlik/<dugum_id>/hareket` | yukarı | ESP32 | PIR hareket olayı |
| `kampus/guvenlik/<dugum_id>/duman`   | yukarı | ESP32 | MQ-2 duman/gaz seviyesi |
| `kampus/guvenlik/<dugum_id>/alev`    | yukarı | ESP32 | KY-026 alev durumu |
| `kampus/guvenlik/<dugum_id>/durum`   | yukarı | ESP32 | Cihaz çevrimiçi/çevrimdışı (LWT bunu kullanır) |
| `kampus/guvenlik/<dugum_id>/saglik`  | yukarı | ESP32 | Cihaz sağlığı (bağlanınca ve 30 sn'de bir) |
| `kampus/guvenlik/<dugum_id>/rf`      | yukarı | ESP32 (1.5.0+) | Ağ Tanıklığı: Wi-Fi CSI hareket skoru, 1 sn'de bir (§3.2) |
| `kampus/guvenlik/<dugum_id>/alarm`   | aşağı  | backend | Merkezi servisin ürettiği alarm kararı |
| `kampus/guvenlik/ag/olay`     | yukarı | ağ nöbetçisi | Ağ tespiti: yeni cihaz / ARP zehirleme / tarama (§3, §4.1) |
| `kampus/guvenlik/ag/envanter` | yukarı | ağ nöbetçisi | Görülen cihazlar, 30 sn'de bir |
| `kampus/guvenlik/ag/durum`    | yukarı | ağ nöbetçisi | online / offline (LWT) |

`ag` bir sensör düğümü değildir: backend `kampus/guvenlik/ag/` altında yalnızca `olay`,
`envanter` ve `durum`u işler; `ag/hareket` gibi sensör konularını yok sayar (nöbetçi hesabı
düğüm olayı uyduramaz). Canlı testler aynı yapıyı `test_ag` hesabıyla kullanır
(`kampus/guvenlik/test_ag/...`; mail üretmez, korelasyonu yalnızca `test_dugum` ile eşleşir).

Demo kontrol konusu (yalnızca sahte üreteç ve `scripts/senaryo.py`; backend dinlemez,
gerçek firmware kullanmaz): `kampus/demo/<dugum_id>/senaryo` →
`{"komut": "duraklat", "sure": 120}`, `{"komut": "devam"}`, `{"komut": "kopma", "sure": 30}`.

Ölçüm yayını: düğüm her turda (3 sn) duman, hareket (0/1) ve alev (0/1) ölçümünü
yayınlar; yalnızca 1 gönderilseydi paneldeki "son ölçüm" eski bir alarmı göstermeye
devam ederdi. Alarm olayı yalnızca kuralı sağlayan ölçümden doğar (§4).

Backend, gelen tüm sensör verilerini tek abonelikle yakalar:
`kampus/guvenlik/+/hareket`, `kampus/guvenlik/+/duman`, vb. (`+` = tek seviye joker).

---

## 3. JSON mesaj şeması

Her sensör mesajı bir JSON nesnesidir. Ham `0/1` yerine yapılandırılmış veri
kullanılır ki backend tek tip işlesin ve ileride alan eklenebilsin.

### Hareket (PIR) — `.../hareket`
```json
{ "dugum": "dugum1", "sensor": "hareket", "deger": 1, "zaman": 1730000000 }
```
- `deger`: 1 = hareket algılandı, 0 = yok

### Duman/gaz (MQ-2) — `.../duman`
```json
{ "dugum": "dugum1", "sensor": "duman", "deger": 512, "zaman": 1730000000 }
```
- `deger`: 0–4095 arası analog okuma (ESP32-S2 ADC ham değeri)

### Alev (KY-026) — `.../alev`
```json
{ "dugum": "dugum1", "sensor": "alev", "deger": 1, "zaman": 1730000000 }
```
- `deger`: 1 = alev algılandı, 0 = yok

### Cihaz durumu — `.../durum`
```json
{ "dugum": "dugum1", "durum": "online", "zaman": 1730000000 }
```
- `durum`: "online" (kart bağlanınca) / "offline" (LWT ile broker basar)
- LWT: her düğüm kendi client'ı ile bağlanırken `.../<dugum_id>/durum` konusuna
  `{"dugum": "<dugum_id>", "durum": "offline", "zaman": 0}` yükünü bırakır (QoS 1).
  Yük bağlanırken sabitlendiği için `zaman` 0'dır; backend geliş anını yazar.
  Temiz kapanışta düğüm "offline"ı kendisi yayınlar, ardından DISCONNECT gönderir.

### Cihaz sağlığı — `.../saglik`
```json
{ "dugum": "dugum1", "rssi": -61, "uptime": 3700, "bos_bellek": 181234, "surum": "1.2.0",
  "ip": "192.168.1.18", "yeniden_baslatma": "guc", "zaman": 1730000000 }
```
- QoS 1, retain yok. **SSID ve parola yayınlanmaz.** Backend yalnızca bu alanları saklar;
  başka alan gelse de yok sayar.
- `rssi`: dBm (-127…-1) · `uptime`: açılıştan beri saniye · `bos_bellek`: bayt ·
  `surum`: firmware sürümü (`FIRMWARE_SURUM`) · `ip`: bağlı ağdaki adres
- `yeniden_baslatma`: `guc` | `harici` | `yazilim` | `panik` | `watchdog` | `uyku` |
  `gerilim` | `bilinmiyor`
- Türü/aralığı bozuk alan `null` kaydedilir; hiç geçerli alan yoksa mesaj yok sayılır.
- Kayıt zamanı daima sunucuya varış anıdır (cihaz saati kullanılmaz).

### 3.1 Mesaj bütünlüğü: imza ve sayaç (firmware 1.4.0, 14.12.2026)

Sensör düğümlerinin (`hareket`, `duman`, `alev`, `durum`, `saglik`; LWT dahil) her yükü iki
alan daha taşır; yukarıdaki şemalar bunların öncesindeki gövdedir:

```json
{"dugum":"dugum1","sensor":"duman","deger":181,"zaman":1797247205,"sayac":40213,"imza":"3f9c…(64 hex)"}
```

- **Gövde** = `"imza"` alanından önceki JSON, kapanış `}` ile: `{"dugum":…,"zaman":…,"sayac":40213}`.
  **İmza** = `HMAC-SHA256(düğüm anahtarı, konu + "
" + gövde)`, küçük hex. İmza konu, yük,
  sayaç ve zamanı kapsar. Alıcı imzayı yükün sonundan keser ve gövdeyi bayt bayt doğrular
  (JSON yeniden üretilmez); `"imza"` daima son alandır.
- **Anahtar** düğüme özeldir: `HMAC-SHA256(ana anahtar, "kampus-imza-v1|" + dugum)`. Ana anahtar
  yalnızca `backend/.env`'de (`IMZA_ANA_ANAHTAR`), kartta yalnızca kendi anahtarı
  (`gizli.h` `IMZA_ANAHTAR_HEX`). Ortak kod: `backend/app/imza.py`.
- **Sayaç** düğüm başına kesin artan tamsayıdır (64 bit). Kart NVS'de saklanan üst sınırla
  yeniden başlatmada geri gitmez; betikler mikrosaniye cinsinden saati kullanır.
- **Durum mesajı:** `online` ayrıca `"lwt": <L>` taşır: bu bağlantının LWT'sinin sayacı. LWT
  (`offline`, `zaman` 0) bağlanırken `L` ile imzalanır; backend onu yalnızca `L` ile, bir kez kabul eder.
- **Backend kararı** (`backend/app/butunluk.py`), kural motorundan önce:

| Durum | Koşul | Sonuç |
|---|---|---|
| kabul | imza doğru, sayaç > son kabul edilen, zaman 0 ya da sunucudan ±600 sn içinde | kural motoru |
| `imza_yok` | imza alanı yok ve düğümde imza zorunlu (varsayılan) | red + güvenlik olayı |
| `imza_gecersiz` | imza tutmuyor, anahtar yok ya da `sayac` alanı yok | red + güvenlik olayı |
| `tekrar_oynatma` | sayaç ≤ son kabul edilen (LWT istisnası hariç) ya da zaman damgası ±600 sn dışında | red + güvenlik olayı |
| kopya | broker'ın yeniden iletimi (MQTT DUP=1), sayaç ve gövde son kabul edilenle aynı | sessizce atılır |
| imzasız kabul | imza yok, düğümde `IMZA_ZORUNLU_<DUGUM>=false` (geçiş dönemi) | kural motoru, sayılır |

  Güvenlik olayı: `sensor` = durum adı, `seviye="yuksek"`, `kural="butunluk"`, `deger` = bu olayla
  bildirilen ret sayısı; aynı düğüm + tür için `BUTUNLUK_OLAY_BEKLEME_SN` (30) içinde ikinci olay
  yazılmaz, aradaki retler sayılıp sonraki olayın mesajına eklenir. Reddedilen mesaj
  `sensor_gecmis`'e de yazılmaz. Kabul edilen son sayaç `imza_sayaclari` tablosunda saklanır.
- Ağ nöbetçisi (`ag`, `test_ag`) bu denetimin dışındadır (ayrı hesap ve ACL; GUVENLIK.md §7).

### 3.2 Ağ Tanıklığı — `.../rf` (firmware 1.5.0, 19.12.2026; kalıcı kalibrasyon 1.5.1, 20.12.2026)

Kart, kendi Wi-Fi bağlantısının kanal durum bilgisinden (CSI) PIR'dan farklı fiziksel prensiple
çalışan ikinci tanık olarak bir hareket skoru üretir ve her 1 sn yayınlar (QoS 1, retain yok, §3.1 imza + sayaç):

```json
{"dugum":"dugum1","skor":0.412,"esik":0.287,"hareket":1,"kalibrasyon":"tamam","kalibrasyon_id":"3fa1c07e","kal_kaynak":"kayitli","kal_zaman":1797240000,"kal_uyum":"uygun","yontem":"csi","paket":50,"gecerli_ornek":49,"beklenen_ornek":50,"rssi_medyan":-54,"pencere_ms":1012,"hesap_us":1830,"zaman":1797247205,"zaman_ms":1797247205123,"sayac":40213,"imza":"…"}
```

- `skor` (0–1): son 1 sn penceresinde alt taşıyıcı genliklerinin dalgalanması (yöntem:
  `firmware/src/rf_tanik.cpp` başlığı). `esik` (0–1): sabit oda kalibrasyonundan; kalibrasyon
  bitmeden `0`. `hareket`: `skor >= esik` ve kalibrasyon `tamam` ise 1.
- `kalibrasyon`: `suruyor` (kayıt yoksa açılışta 30 sn ya da "0" butonu 3 sn basılınca;
  `kal_kalan` = kalan sn) | `tamam` | `gecersiz` (120 sn'de 30 temiz pencere toplanamadı, §4.4) |
  `yok`. `tamam` dışında `hareket` daima 0'dır.
- **Kalıcı kalibrasyon** (1.5.1, HMAC kapsamında). Kalibrasyon bitince eşik, sabit oda ham
  medyanı/MAD'ı, ham eşik, `kalibrasyon_id` ve zaman damgası kartın NVS'sine (`rfkal` alanı; imza
  sayacının `imza` alanından ayrı) yazılır. Açılışta geçerli kayıt varsa kalibrasyon yapılmaz.
  - `kal_kaynak`: `kayitli` (NVS'den okundu) | `yeni` (bu açılışta ya da "0" ile ölçüldü,
    kaydedildi).
  - `kal_zaman`: kalibrasyonun yapıldığı epoch sn (saat gelmeden bittiyse önce `0`, saat gelince
    kayda yazılır).
  - `kal_uyum`: kayıtlı kalibrasyonun bu ortama uyumu. `denetleniyor` (açılışta ilk 10 geçerli
    pencere ısınma, sonra denetim) | `uygun` (10 ardışık PIR'sız pencerede skor < eşik; yeni
    kalibrasyon her zaman `uygun`) | `uymuyor` (son 60 PIR'sız pencerenin ≥ %75'i eşik üstü; kart
    `hareket` 0 yayınlar, 10 ardışık sakin pencere görürse `uygun`a döner) | `yok` (kalibrasyon
    sürüyor). Gerekçe: §4.4 "Kalıcı kalibrasyon".
  - 1.5.0 bu alanları göndermez; backend o mesajları eskisi gibi işler.
- **İmzalı tanık kalitesi** (1.5.0, hepsi §3.1 HMAC kapsamında; değiştirilirse `imza_gecersiz`):
  - `kalibrasyon_id` (metin ≤ 24): 1.5.1'de kalibrasyon başına rastgele 8 hex (NVS'de saklanır,
    kayıtlı kalibrasyonla açılışta aynı kalır); 1.5.0'da `<açılışta rastgele 4 hex>-<kalibrasyon
    no>`. Eşiğin hangi kalibrasyondan geldiğini söyler. Değişirse backend yeni referans sayar
    (ısınma, §4.4).
  - `yontem`: `csi` (bu sürümde tek yöntem; adım 0 denemesinde CSI çalıştı:
    `results/tanik_csi_deneme.txt`). Bilinmeyen yöntem geçersiz örnektir.
  - `paket`: pencerede alınan CSI paketi; `gecerli_ornek`: aykırı paket filtresinden geçen paket
    (10'dan azsa 0 ve skor güncellenmez); `beklenen_ornek`: yayın aralığı / ping aralığı (50).
    Yetersiz pencere de yayınlanır (`skor` 0, `hareket` 0): backend onu sessiz kesintiden
    ("kanıt yok") ayırıp "tanık zayıf" sayar.
  - `rssi_medyan` (dBm): penceredeki CSI paketlerinin RSSI medyanı.
  - Ölçüm alanları (karar mantığı kullanmaz, `scripts/tanik_deneme.py` gecikme raporu için;
    HMAC kapsamındadır): `pencere_ms` = penceredeki en eski CSI paketinin alınmasından skorun
    hazır olmasına geçen süre (1 sn pencere dahil, kart saati); `hesap_us` = pencere işleme süresi;
    `zaman_ms` = yayın anının NTP epoch milisaniyesi (saat yoksa 0). Skor→backend gecikmesi
    laptop varış zamanı − `zaman_ms` ile hesaplanır; iki saat NTP ile eşitlendiğinden ±onlarca ms
    belirsizlik taşır ve raporda böyle belirtilir.
  - Backend bir örneği yalnızca `kalibrasyon=tamam`, kalibrasyon kayıtlıysa `kal_uyum=uygun`,
    `yontem` biliniyor, alanlar geçerli tamsayı,
    `kalibrasyon_id` var, `gecerli_ornek ≥ TANIK_ORNEK_ORAN (0,6) × beklenen_ornek` ve
    `rssi_medyan ≥ TANIK_RSSI_EN_AZ (−85)` ise **geçerli** sayar. Geçersiz örnek ne hareketi
    doğrular ne de "hareket yok" kanıtıdır; nedeni panelde gösterilir. Kalite alanı olmayan
    mesaj biçim olarak kabul edilir ama örneği geçersizdir. Eşik gerekçesi: adım 0'da sabit
    odada 49–51/50 paket ve −52…−64 dBm görüldü; %60 ve −85 dBm normal çalışmayı geçersiz
    saymayacak, belirgin bozulmayı yakalayacak kadar geniş tutuldu.
- Mesaj `sensor_gecmis`'e yazılmaz (saniyede bir); backend son 120 sn'yi bellekte tutar (§4.4).
- Eski firmware (1.4.0) bu konuyu yayınlamaz; backend o düğümde tanık kurallarını kapatır.

### Ağ olayı — `kampus/guvenlik/ag/olay`
```json
{ "dugum": "ag", "olay": "arp_zehirleme", "mac": "aa:bb:cc:dd:ee:ff", "ip": "192.168.43.1",
  "neden": "gecit_mac_degisti", "eski_mac": "11:22:33:44:55:66", "zaman": 1730000000 }
```
- `olay`: `yeni_cihaz` | `arp_zehirleme` | `ag_taramasi` (başka değer yok sayılır)
- `mac`: tespit edilen cihazın MAC'i (küçük harf, `aa:bb:cc:dd:ee:ff`); zorunlu
- `ip`: ilgili IPv4 adresi ya da yok (DHCP keşfinde henüz adres yoktur)
- `neden` (yalnızca `arp_zehirleme`, zorunlu): `mac_degisti` | `gecit_mac_degisti` |
  `coklu_ip` | `gratuitous_sel`
- `eski_mac` (`mac_degisti`/`gecit_mac_degisti`): IP'nin önceki MAC'i
- `sayi`: tarama için farklı hedef sayısı, `coklu_ip` için IP sayısı, `gratuitous_sel` için
  paket sayısı; olayın `deger` alanına yazılır (yoksa 1)
- Olay zamanı sunucuya varış anıdır. **Tam MAC yalnızca TLS'li MQTT'de ve yerel veritabanında
  (`ag_cihazlar`) bulunur; olay mesajı, panel, API ve e-posta maskeli gösterir**
  (`aa:bb:cc:xx:xx:xx`: üretici öneki kalır, cihaz kısmı gizlenir).

### Ağ envanteri — `kampus/guvenlik/ag/envanter`
```json
{ "dugum": "ag", "arayuz": "Wi-Fi", "alt_ag": "192.168.43.0/24", "ogrenme": false, "toplam": 4,
  "cihazlar": [{ "mac": "aa:bb:cc:dd:ee:ff", "ip": "192.168.43.2", "bilinen": true,
                 "ilk": 1730000000, "son": 1730000300 }], "zaman": 1730000300 }
```
- Son 24 saatte görülen en çok 30 cihaz (broker `max_packet_size` 4096 bayt), son görülen önce.
- `bilinen`: nöbetçinin bilinen listesinde (`guvenlik/ag_bilinen.json`, gitignore) mi.
- Backend en çok 64 cihaz işler; geçersiz MAC'li cihaz atlanır, gelecekteki `son` kırpılır.

### Ağ nöbetçisi durumu — `kampus/guvenlik/ag/durum`
`{"dugum": "ag", "durum": "online" | "offline", "zaman": ...}`; LWT `offline`. Panel 90 sn
(`AG_CEVRIMDISI_SN`) mesaj gelmezse de çevrimdışı gösterir.

Ortak alanlar:
- `dugum` (string): hangi düğüm
- `zaman` (int): Unix zaman damgası (saniye). Kart RTC yoksa 0 gönderir,
  backend kendi zamanını yazar.

---

## 4. Eşik ve alarm kuralları

Backend, gelen mesajları bu kurallara göre değerlendirir. Eşikler test
aşamasında güncellenebilir (yapılandırma dosyasından okunur).

| Olay | Kaynak | Kural | Alarm seviyesi | Sistem tepkisi |
|------|--------|-------|---------------|----------------|
| Hareket | PIR | `0 → 1` geçişi, düğüm başına `HAREKET_BEKLEME_SN` (30) bekleme | moda göre: bilgi / orta / yuksek (aşağıda) | Olay kaydı + panelde göster (yuksek: e-posta) |
| Duman/gaz | MQ-2 | normal → `deger > ESIK_DUMAN` (1800) geçişi | yuksek | Olay kaydı + alarm konusu + e-posta |
| Duman normale döndü | MQ-2 | alarmda → `deger < ESIK_DUMAN_NORMAL` (1600) geçişi | bilgi | Olay kaydı |
| Alev | KY-026 | `0 → 1` geçişi | kritik | Olay kaydı + alarm konusu + e-posta (öncelikli) |
| Alev söndü | KY-026 | `1 → 0` geçişi | bilgi | Olay kaydı |
| Cihaz çevrimdışı | ESP32 | `durum == "offline"` (LWT veya temiz kapanış) ve `CEVRIMDISI_TOLERANS_SN` (10) içinde `online` gelmedi | uyari | Olay kaydı + panelde "çevrimdışı" işareti |
| Zayıf sinyal | ESP32 | `SINYAL_SURE_SN` (180) boyunca kesintisiz `rssi < SINYAL_ZAYIF_DBM` (-80) | uyari | Olay kaydı |
| Sinyal normale döndü | ESP32 | uyarıdayken `rssi >= SINYAL_NORMAL_DBM` (-75) | bilgi | Olay kaydı |
| Yangın teyidi | korelasyon | aynı düğümde duman alarmı + alev, `KORELASYON_PENCERE_SN` içinde | kritik | Ayrı bileşik olay + alarm konusu + e-posta ("YANGIN TEYİTLİ") |
| Ağda yeni cihaz | ağ nöbetçisi | bilinmeyen MAC ilk kez görüldü | orta | Olay kaydı (operatör akışı) |
| ARP zehirleme | ağ nöbetçisi | IP'nin MAC'i değişti (özellikle ağ geçidi), aynı MAC çok IP, gratuitous ARP seli | kritik | Olay kaydı + e-posta |
| Ağ taraması | ağ nöbetçisi | bir cihazdan kısa sürede çok farklı hedefe ARP isteği | yuksek | Olay kaydı + e-posta |
| Fiziksel sızma | korelasyon | bir düğümde hareket olayı + ağda yeni cihaz, `SIZMA_PENCERE_SN` (120) içinde, sıra fark etmez | kritik | Bileşik olay + alarm konusu + e-posta ("FİZİKSEL SIZMA") |
| PIR / RF uyuşmazlığı | Ağ Tanığı | tek uyuşmazlık (§4.4) | bilgi | Kayıt (oluşurken çözülür); hareket olayına `tanik` etiketi, alarm bastırılmaz |
| Tekrarlayan uyuşmazlık | Ağ Tanığı | aynı tür 10 dk'da ≥ 3 (§4.4) | orta | `hayalet_hareket` / `sensor_korleme` olayı (operatör akışı) |
| Fiziksel sızma şüphesi | korelasyon | uyuşmazlık + ağda yeni cihaz, 120 sn, mesai dışı/gece (§4.4) | kritik | Bileşik olay + alarm konusu + e-posta ("FİZİKSEL SIZMA ŞÜPHESİ") |

Alarm seviyeleri: `bilgi < uyari < orta < yuksek < kritik`

### Kural tablosu (akıllı kurallar)
Her olay, onu üreten kuralın etiketini `olaylar.kural` kolonunda taşır; panel
bunu rozet olarak gösterir. Kod: `backend/app/kurallar.py`.

| Sensör | Koşul | Güvenlik modu (etkin) | Seviye | `kural` |
|--------|-------|----------------------|--------|---------|
| hareket | `0 → 1` (+ bekleme) | mesai | bilgi (otomatik çözülür) | `mesai` |
| hareket | `0 → 1` (+ bekleme) | mesai_disi | orta | `mesai_disi` |
| hareket | `0 → 1` (+ bekleme) | gece | yuksek | `gece_modu` |
| duman | normal → `> 1800` / alarmda → `< 1600` | — | yuksek / bilgi | `histerezis` |
| alev | `0 → 1` / `1 → 0` | — | kritik / bilgi | `histerezis` |
| durum | `offline`, 10 sn içinde `online` yok | — | uyari | `baglanti` |
| sinyal | 180 sn `< -80` dBm / uyarıdayken `>= -75` | — | uyari / bilgi | `sinyal` |
| yangin_teyit | duman alarmı + alev, pencere içinde | — | kritik | `korelasyon` |
| yeni_cihaz | bilinmeyen MAC | — | orta | `ag_yeni_cihaz` |
| arp_zehirleme | §4.1 | — | kritik | `ag_arp` |
| ag_taramasi | §4.1 | — | yuksek | `ag_tarama` |
| fiziksel_sizma | hareket + yeni cihaz, 120 sn | mesai | kritik | `korelasyon` |
| fiziksel_sizma | hareket + yeni cihaz, 120 sn | mesai_disi / gece | kritik | `korelasyon_mesai_disi` |
| pir_uyusmazligi | PIR 0 → 1, RF kalitesi yeterli ve sessiz (§4.4) | — | bilgi | `tanik_pir_uyusmazligi` |
| rf_uyusmazligi | RF ≥ 5 sn belirgin hareket, PIR 0 (§4.4) | — | bilgi | `tanik_rf_uyusmazligi` |
| hayalet_hareket | pir_uyusmazligi 10 dk'da ≥ 3 | — | orta | `tanik_hayalet` |
| sensor_korleme | rf_uyusmazligi 10 dk'da ≥ 3 | — | orta | `tanik_korleme` |
| sizma_supheli | uyuşmazlık + yeni cihaz, 120 sn | mesai_disi / gece | kritik | `korelasyon_tanik` |

Eski kayıtlarda `kural` boştur (NULL); panel rozet göstermez.
Hareket mesajı uygulanan kuralı da yazar: `Hareket algılandı · gece modu`,
`· mesai dışı`, `· mesai saati`; otomatik modda sonuna ` (otomatik)` eklenir.

### 4.1 Ağ nöbetçisi ve fiziksel sızma

Kod: `scripts/ag_nobetcisi.py` (tespit, saf sınıf `AgDedektoru`), `backend/app/ag.py`
(doğrulama, envanter), `backend/app/kurallar.py` (seviye, korelasyon), `backend/app/attack.py`.

**Sınırlar:** nöbetçi hiç paket göndermez (yalnızca scapy `sniff`, BPF süzgeci
`arp or (udp and (port 67 or port 68))`, karışık mod kapalı). Yalnızca yapılandırılan arayüzde
(`scripts/ag_nobetcisi.json`, gitignore) çalışır; bilgisayarın o arayüzdeki adresi `alt_ag`
içinde değilse başlamaz, `/20`'den geniş alt ağ kabul edilmez, alt ağ dışı adres taşıyan paket
yok sayılır. **Yalnızca kendi ağınızda kullanın.** Wi-Fi'de başka iki cihaz arasındaki
tek-hedefli ARP yanıtları görünmez; zehirleme bu bilgisayarı ya da yayını hedeflerse yakalanır.

| Tespit | Koşul (varsayılan eşik, `ag_nobetcisi.json`) | Tekrar |
|---|---|---|
| `yeni_cihaz` | MAC bu oturumda ilk kez görüldü, bilinen listesinde ve daha önce uyarılanlarda yok | MAC başına bir kez (yeniden başlatınca da) |
| `arp_zehirleme` / `mac_degisti` | IP'nin MAC'i değişti ve önceki bağ son `bag_omru_sn` (1800) içinde görülmüştü (daha eskiyse DHCP yeniden ataması sayılır) | `olay_bekleme_sn` (300) |
| `arp_zehirleme` / `gecit_mac_degisti` | aynısı, IP ağ geçidi (yapılandırmadan ya da yönlendirme tablosundan) | 300 sn |
| `arp_zehirleme` / `coklu_ip` | aynı MAC `coklu_ip_pencere_sn` (300) içinde ≥ `coklu_ip_esik` (3) IP iddia etti | 300 sn |
| `arp_zehirleme` / `gratuitous_sel` | aynı MAC'ten `gratuitous_pencere_sn` (60) içinde ≥ `gratuitous_esik` (10) gratuitous ARP (gönderen IP = hedef IP) | 300 sn |
| `ag_taramasi` | aynı MAC'ten `tarama_pencere_sn` (10) içinde ≥ `tarama_esik` (15) farklı hedefe ARP isteği | 300 sn |

Yayın/çoklu yayın MAC'leri ve bu bilgisayarın kendi MAC'i olay üretmez. **Öğrenme modu**
(`--ogren SN`): o süre içinde görülen cihazlar bilinen listesine eklenir, yeni cihaz olayı
üretilmez. Zaten bağlı olup o sürede ARP yayınlamayan cihazlar (ağ geçidi, kart) için
işletim sisteminin komşu önbelleği okunur (pasif); yalnızca o an erişilebilir (`Reachable`)
kayıtlar ve ağ geçidi alınır, eski (`Stale`) kayıtlar alınmaz. `--onayla MAC` bir cihazı bilinenlere ekler, `--listele` maskeli gösterir.

**Fiziksel sızma korelasyonu:** bir sensör düğümündeki **hareket olayı** (0 → 1 + bekleme;
mesai modunda `bilgi` olsa da sayılır) ile **yeni cihaz olayı**, sıra fark etmeksizin
`SIZMA_PENCERE_SN` (120, `.env`) içinde oluşursa bileşik olay:
`dugum` = hareketin düğümü, `sensor="fiziksel_sizma"`, `seviye="kritik"`, `deger=1`,
`iliskili=[önceki_olay_id, sonraki_olay_id]`, `mesaj="FİZİKSEL SIZMA: hareket + ağda yeni cihaz
(<konum>)"`. Etkin mod `gece` ya da `mesai_disi` ise `kural="korelasyon_mesai_disi"` ve mesaj
sonuna ` · GECE MODUNDA` / ` · MESAİ DIŞI MODUNDA` eklenir; panel ayrıca "MESAİ DIŞI" etiketi
gösterir. Her olay en çok bir kez eşleşir (eşleşme penceredeki en yeni karşı olayla); pencere
sunucuya varış zamanıyla ölçülür, durum bellektedir. Test düğümleri (`test_dugum`, `test_ag`)
yalnızca birbiriyle eşleşir.

**MITRE ATT&CK eşlemesi** (`olaylar.attack`). Kaynak: attack.mitre.org, ATT&CK v20.1,
13.12.2026'da teknik sayfalarından doğrulandı.

| Olay | Teknik | Taktik | Gerekçe |
|---|---|---|---|
| `yeni_cihaz` | [T1200 Hardware Additions](https://attack.mitre.org/techniques/T1200/) | Initial Access | Ağa izinsiz donanım/erişim noktası eklenmesi; tespit önerisi DHCP ve ağ meta verisini izlemek |
| `arp_zehirleme` | [T1557.002 Adversary-in-the-Middle: ARP Cache Poisoning](https://attack.mitre.org/techniques/T1557/002/) | Credential Access, Collection | Sayfadaki tespitler: tek MAC'e çok IP, tekrarlanan gratuitous ARP |
| `ag_taramasi` | [T1018 Remote System Discovery](https://attack.mitre.org/techniques/T1018/) | Discovery | LAN içinde canlı sistemleri IP ile listeleme (ARP taraması). T1046 port/servis keşfidir, T1595.001 dış (ön-ele geçirme) keşiftir; ikisi de daha zayıf eşleşme |
| `fiziksel_sizma` | [T1200](https://attack.mitre.org/techniques/T1200/) | Initial Access | Sistem odasına fiziksel giriş + ağa yeni donanım |

Duman, alev, tek başına hareket, çevrimdışı ve zayıf sinyal olaylarının Enterprise ATT&CK'te
karşılığı yoktur; `attack` boş kalır (uydurma eşleme yapılmaz). Eski kayıtlarda da boştur.

### 4.2 Mesaj bütünlüğü ve şüpheli veri (ATT&CK for ICS)

Sensör ölçümü bir süreç ölçümü olduğundan bu olaylar ATT&CK for ICS'e eşlenir.

**Güncellik denetimi (19.12.2026, attack.mitre.org, içerik v20.1).** Doğrulanan:
- v18.1 → v19.0 değişiklik kaydı (`docs/changelogs/v18.1-v19.0/changelog.json`, `ics-attack`
  bölümü): **T0856 Spoof Reporting Message** ve T0855 Unauthorized Command Message `revocations`
  altında; **T1692 Unauthorized Message**, T1692.001 Command Message ve **T1692.002 Reporting
  Message** `additions` altında. `/techniques/T0856/` sayfası `/techniques/T1692/002`'ye yönlenir.
- T1692.002 sayfası: ICS, taktikler Evasion ve Impair Process Control, sürüm 1.0, oluşturma
  20.04.2026, son değişiklik 13.10.2026. Tanım: kontrol sistemi ortamında savunmayı atlatmak ve
  süreç kontrolünü bozmak için sahte rapor mesajı gönderme (sayfa kendisi "T0856'nın yerine" demez;
  yer değiştirme değişiklik kaydı ve yönlendirmeyle doğrulandı).
- T0830 Adversary-in-the-Middle: kaldırılmamış (sürüm 2.0, son değişiklik 13.10.2026, taktik
  Collection). Tanımı AiTM konumundaki saldırganın trafiği "block, log, modify, or inject"
  edebileceğini söyler; "replay" kelimesi yalnızca bir azaltım (M0813) metninde geçer.
- T0832 Manipulation of View (v1.0) ve T0815 Denial of View (v1.1): kaldırılmamış, v19.0'da
  değişmemiş (son değişiklik 15.04.2025).

| Olay | Teknik | Gerekçe |
|---|---|---|
| `imza_yok`, `imza_gecersiz` | [T1692.002 Unauthorized Message: Reporting Message](https://attack.mitre.org/techniques/T1692/002/) | Düğüm adına imzasız ya da sahte/değiştirilmiş imzalı ölçüm: operatöre/kurala yetkisiz durum raporu. Önceki eşleme T0856 v19.0'da bu tekniğe taşındı |
| `tekrar_oynatma` | [T1692.002](https://attack.mitre.org/techniques/T1692/002/) | Yeniden gönderilen eski gerçek mesaj, şu an için yetkisiz bir rapor mesajıdır. **T0830 değerlendirmesi:** T0830 hâlâ geçerli ama saldırganın *konumunu* (araya girme) anlatır ve tanımı tekrar oynatmayı açıkça anmaz; sistem bu konumu değil yalnızca mesajı gözlemler (yakalama broker erişimiyle de olabilir). Bu yüzden olaya gözlemlenen davranışın tekniği yazılır; T0830 olası ön koşul olarak raporda anılır |
| `supheli_veri` | [T1692.002](https://attack.mitre.org/techniques/T1692/002/) (olası) | İmzası doğru ama fiziksel olarak tutarsız ölçüm (§4.3): ele geçirilmiş düğümün yetkisiz raporu olabilir; arıza da olabilir, mesajda "olası" denir |

19.12.2026'dan önce yazılmış olaylarda `attack` alanı T0856 / T0830 olarak kalır (geçmiş
değiştirilmez); panel adı backend'den alır, T0856 "v19'da kaldırıldı → T1692.002" diye görünür.

### 4.3 Fiziksel tutarlılık (şüpheli veri)

Kod: `backend/app/tutarlilik.py`. İmzası doğru (ya da imzası zorunlu olmayan) her `duman`,
`hareket`, `alev` ölçümü kural motorundan önce denetlenir. Tutarsızlık **alarmı bastırmaz**:
ölçüm kurala yine girer (ör. `duman=5000` hem eşik alarmı hem şüpheli veri üretir); şüphe ayrı
olaydır: `sensor="supheli_veri"`, `seviye="orta"`, `kural="tutarlilik_<tür>"`, `deger` = ölçüm,
ATT&CK T1692.002 (olası). Aynı düğüm + tür için 30 sn içinde ikinci olay yazılmaz.

| Tür | Koşul | Eşik kaynağı |
|---|---|---|
| `aralik` | duman 0–4095 dışında ya da sonlu sayı değil; hareket/alev 0 ya da 1 değil | 12 bit ADC (donanım). Sayı olmayan değer kurala ve geçmişe girmez |
| `hiz` | duman ardışık iki örnek (sunucuya varış arası ≤ 6,5 sn) arasında **> 3000** düştü (`TUTARLILIK_DUSUS_ESIK`) | 1986 × 1,5 ile kuruldu (15.12.2026 çakmak testi; önceki 1650 eşiği orada yanlış pozitif verdi). 17.12'de gerçek −2336 görüldü; gerekçe: en hızlı gerçek oransal düşüş %68 × 4095 ≈ 2800 < 3000 |
| `donma` | duman art arda **21** örnek aynı değer (`TUTARLILIK_DONMA_ORNEK`, 4095 hariç); seri başına bir kez | 60 dk temiz havada en uzun seri 7 × 3 |

Artış için sınır yoktur: gerçek gaz tek örnekte +2845 yaptı. Türetme ve veri:
`results/tutarlilik_esikleri.md`, `results/tutarlilik_ham.csv` (`scripts/tutarlilik_esik.py`).

### 4.4 Ağ Tanıklığı (PIR ↔ Wi-Fi CSI, firmware 1.5.0; kalıcı kalibrasyon 1.5.1)

Kod: `backend/app/tanik.py` (saf fonksiyonlar + kilitli durum), `backend/app/mqtt_dinleyici.py`
(`_rf_isle`, `_tanik_pir`, `_tanik_kararlari`, `_uyusmazlik_olayi`, `_suphe_kontrol`),
`backend/app/kurallar.py` (`suphe_bildir`, `suphe_olayi`). Kart, PIR'dan **farklı fiziksel prensiple
çalışan ikinci bir tanık** yayınlar (§3.2): PIR kızılötesi ısı değişimini, RF tanığı Wi-Fi kanalının
insan gövdesiyle değişen yayılımını (CSI) ölçer. Amaç: PIR'a dışarıdan sahte girdi (ör. PhantomMotion,
NDSS 2026) ve PIR'ın önünün kapatılması (körleme) gibi durumları **şüphe** olarak öne çıkarmak.

**Karar modeli: tanık kesin teşhis koymaz.** "Hayalet = saldırı" denmez: iki sensörün kapsama alanı
aynı değildir (aşağıda "Kapsama farkı"), PIR ya da RF arızalanabilir. Uyuşmazlık tek başına yalnızca
kayıttır; şüphe tekrar ve bağlamla yükselir. **Tanık hiçbir alarmı bastırmaz**: hareket ve sızma
olayları yine oluşur, yalnızca güven etiketi (`olaylar.tanik`) alır.

| Durum | Koşul | `olaylar.tanik` | Sonuç |
|---|---|---|---|
| `dogrulandi` | PIR `0 → 1` (sunucuya varış `t`) ve `[t − TUR − PENCERE, t + PENCERE]` içinde **geçerli** bir RF örneği `hareket=1` | `dogrulandi` | panel: "Tanık: doğrulandı" |
| `pir_uyusmazligi` | aynı pencerede RF **kalitesi yeterli** (aşağıda) ve geçerli örneklerin hepsi `hareket=0` | `uyusmazlik` | bilgi kaydı `pir_uyusmazligi` (`iliskili=[hareket_id]`, `deger` = en yüksek skor × 1000) → tırmanma |
| `rf_uyusmazligi` | RF en az `KORLEME_SURE_SN` ardışık geçerli saniye **belirgin** hareket (`hareket=1` ve `skor ≥ esik + KORLEME_SKOR_PAY × (1 − esik)`; ≤ 2 sn boşluk sayılır), PIR o koşu boyunca (bir tur önceden itibaren) en az bir ölçüm göndermiş ve hep 0 | — | bilgi kaydı `rf_uyusmazligi` (`deger` = süre sn), koşu başına bir kez → tırmanma |
| `tanik_zayif` | pencerede RF var ama ölçüm kalitesi yetersiz: geçerli örnek `KAPSAMA × pencere` altında, kalibrasyon yok/sürüyor/geçersiz, kayıtlı kalibrasyon `denetleniyor`/`uymuyor` ya da bağlantı yeni kuruldu (`TANIK_ISINMA_SN`) | `zayif` | **hiçbir sonuç çıkarılmaz**; "hareket yok" denmez, uyuşmazlık kaydı üretilmez. Panel: "Tanık zayıf (karar yok)" + neden |
| `kanit_yok` | pencerede hiç RF örneği yok (RF kesildi) | `yok` | sonuç yok; panel "Tanık: kanıt yok" |
| (kural kapalı) | düğüm son 120 sn içinde hiç RF yayınlamadı (eski firmware) | — | `tanik` yazılmaz; panel "Tanık yok" |

**Tırmanma** (düğüm başına, türler ayrı sayılır):

| Basamak | Koşul | Olay | Seviye | Gerekçe |
|---|---|---|---|---|
| 1. Bilgi | her `pir_uyusmazligi` / `rf_uyusmazligi` | `pir_uyusmazligi` / `rf_uyusmazligi`, `kural=tanik_<tür>` | bilgi (oluşurken çözülür, operatör akışına girmez) | Tek uyuşmazlık kapsama farkı ya da anlık ölçüm hatası olabilir; iz bırakılır, operatör meşgul edilmez |
| 2. Uyarı | aynı tür son `TANIK_TEKRAR_PENCERE_SN` (600) içinde ≥ `TANIK_TEKRAR_ESIK` (3) | `hayalet_hareket` (PIR) / `sensor_korleme` (RF), `kural=tanik_hayalet`/`tanik_korleme`, `iliskili` = son bilgi kaydı (+ hareket) | orta | Kapsama farkından gelen yanlış uyuşmazlık rastgele ve seyrek olmalı; 10 dk'da 3 tekrar, bir saldırganın (ya da kalıcı bir arızanın) sürekliliğini ayırır. `uyari` seviyesi sistemde oluşurken çözüldüğü için operatöre ulaşan en düşük seviye olan `orta` kullanılır. Düğüm başına `TANIK_OLAY_BEKLEME_SN` (60) içinde bir kez; aradakiler `(+N benzer)` |
| 3. Kritik | herhangi bir uyuşmazlık kaydı + ağda yeni cihaz (`yeni_cihaz`), sıra fark etmez, `SIZMA_PENCERE_SN` (120) içinde, etkin mod `mesai_disi` ya da `gece` | `sizma_supheli` (`kural=korelasyon_tanik`, `iliskili=[uyuşmazlık_id, yeni_cihaz_id]`, ATT&CK T1200), mesaj "FİZİKSEL SIZMA ŞÜPHESİ … kesin teşhis değil, yerinde kontrol edin" | kritik | Üç bağımsız işaretin (iki tanığın çelişmesi, ağa yeni donanım, kimsenin olmaması gereken saat) çakışması rastlantıyla zor açıklanır. Pencere fiziksel sızmayla aynı (120 sn: odaya girip cihaz takma süresi). Mesai saatinde eşleşme yalnızca loglanır |

Çift alarm olmaz: yeni cihaz önce hareket korelasyonuna (`fiziksel_sizma`) girer; bir sızma olayını
açıkladıysa uyuşmazlıkla ikinci kez eşleşmez. Hareketi zaten bir `fiziksel_sizma`'ya bağlı PIR
uyuşmazlığı da şüphe korelasyonuna girmez; o sızma olayının mesajına
` · Ağ Tanığı bu hareketi görmedi (PIR–RF uyuşmazlığı, kesin teşhis değil)` (zayıfsa
` · Ağ Tanığı ölçümü zayıf (karar verilemedi)`) eklenir.

Karar pencere kapanınca verilir (`t + PENCERE + GECİKME`; RF gelmese de zamanlayıcı kapatır).
Zamanlar sunucuya varıştır; durum bellektedir (backend yeniden başlarsa ilk 120 sn eski firmware
gibi davranır, tırmanma sayaçları sıfırlanır).

**Kalibrasyon referansı hareket sırasında güncellenmez** (firmware): PIR son 4 sn içinde HIGH olduysa
o pencere kalibrasyona alınmaz; 120 sn'de 30 temiz pencere toplanamazsa kalibrasyon `gecersiz` olur
(hareket hep 0, örnekler geçersiz, 60 sn sonra kendiliğinden yeniden). Kalibrasyon bitince eşik
sabittir; çalışma sırasında uyarlamalı güncelleme yoktur (bir saldırgan referansı yavaşça kaydıramaz).

**Kalıcı kalibrasyon (1.5.1).** Kalibrasyon evde bir kez yapılır, NVS'de saklanır (§3.2); sunum
salonunda kart takılınca kayıtlı eşikle çalışır. Kayıtlı eşik başka bir ortamda yanlış olabilir
(taban gürültüsü telefonun/kartın yeri, yakın metal yüzeyler, oda yansımalarıyla değişir). Bu
yüzden kart açılışta eşiği **doğrular**, doğrulanana kadar örnekler geçersizdir:

| Kart durumu | Koşul (firmware, PIR'ın son 4 sn'de HIGH olduğu pencereler hariç) | Backend |
|---|---|---|
| ısınma | açılıştan sonraki ilk 10 geçerli pencere | `kal_uyum=denetleniyor` → örnek geçersiz, `tanik_zayif` ("kayıtlı kalibrasyon denetleniyor") |
| `uygun` | 10 **ardışık** pencerede skor < eşik | örnekler geçerli, kurallar normal |
| `denetleniyor` | henüz ikisi de değil | örnek geçersiz, `tanik_zayif` |
| `uymuyor` | son 60 pencerenin ≥ 45'inde skor ≥ eşik | örnek geçersiz, `tanik_zayif`; panel/API uyarısı "kalibrasyon ortama uymuyor olabilir" (`kalite.uyari`) |

Değerlerin gerekçesi: eşik kalibrasyon ortamında `medyan + 4 × 1,4826 × MAD` idi, yani taban
gürültüsünün 4 gürbüz σ üstü. Uyan ve sakin bir ortamda tek pencerenin eşiği aşma olasılığı düşüktür
(normal dağılımda ~%0,003; CSI'nin kalın kuyruklarıyla bile birkaç yüzde). 60 sn'nin 45'inde
(%75) aşılıyorsa 60 sn'lik medyan kayıtlı tabanın 4 σ'dan **çok** üstündedir. Bu, eşiğin artık
taban gürültüsünün altında kaldığı anlamına gelir ("sürekli eşiğin çok üstünde"). PIR'ın görmediği
gerçek hareket de bu kadar sürekli olamaz; olursa yanlış uyarı yalnızca "tanık zayıf" demektir. 60 sn,
kapsama farkından gelen kısa hareketleri (birkaç saniye) ayıracak ve sunum öncesi beklemeyi
uzatmayacak süredir. "Uygun" için 10 ardışık sakin saniye ister: bu, uyan bir eşikte sakin hatta
neredeyse kesin görülür, uymayan bir eşikte görülmez. Aradaki durumda (ne 10 ardışık sakin ne %75
eşik üstü) tanık `denetleniyor` kalır, yani karar vermez. **Hiçbir durumda sahte uyuşmazlık
üretilmez:** doğrulanmamış eşikle ne `dogrulandi` ne `pir_uyusmazligi` ne `rf_uyusmazligi` çıkar.
Uyumsuz kalibrasyonda çözüm "0" butonu 3 sn (30 sn yeni kalibrasyon, kaydın üzerine yazılır).

Sınırlılık: denetim yalnızca eşiğin **düşük** kaldığı durumu (taban yükselmiş) yakalar. Taban
düşmüşse (eşik gereğinden yüksek) kart `uygun` der; o zaman yavaş hareket kaçabilir ve
`pir_uyusmazligi` bilgi kaydı oluşabilir. Tek kayıt tırmanmaz; sunum kurulumu (telefon karttan
45 cm, sabit) evdekiyle aynı tutulduğu için taban değişimi küçük beklenir.

**Kapsama farkı (sınırlılık):** PIR yalnızca merceğinin gördüğü koniyi (tipik ~110°, birkaç metre)
kapsar; RF tanığı kart ile erişim noktası arasındaki yayılım yollarını ve çevresini görür (duvar
arkası dahil olabilir, kart–erişim noktası hattından uzak köşeler zayıf). Bu yüzden PIR'ın görmediği
bir yolda yürümek `rf_uyusmazligi`, RF'nin zayıf olduğu bir köşede PIR'ın önünden geçmek
`pir_uyusmazligi` üretebilir. Bu uyuşmazlıklar saldırı değildir; tırmanma eşiği bu nedenle vardır ve
ölçüm aracında ayrı senaryolarla (`pir_disi_rf_yolu`, `rf_disi_pir_alani`) sayılır.

**Eşikler (ön değer, `.env` ile değişir; ölçümle güncellenecek: `results/tanik_olcum.md`,
`scripts/tanik_deneme.py`)**

| Ayar | Değer | Gerekçe |
|---|---|---|
| `TANIK_PENCERE_SN` | 3 | İstenen ±3 sn eşleşme. RF 1 Hz yayınlanır; 1 sn'lik pencere + MQTT gecikmesi (ms düzeyi, `docs/RAPOR_VERILERI.md`) bu payın içinde kalır |
| `TANIK_TUR_SN` | 3 | PIR mesajı 3 sn'lik turun herhangi bir anındaki hareketi bildirir (firmware `YAYIN_ARALIGI_MS`); pencere geriye bir tur daha uzanır |
| `TANIK_GECIKME_SN` | 1,5 | Pencerenin son RF mesajının gelmesi için bir RF periyodu + pay |
| `TANIK_RF_ZAMAN_ASIMI_SN` | 5 | Art arda 5 RF mesajı gelmezse tanık "yok" (tek kayıp mesaj tanığı düşürmez) |
| `TANIK_KAPSAMA_ORAN` | 0,6 | 9 sn'lik pencerede en az 6 geçerli örnek; azsa `tanik_zayif` (kesinti uyuşmazlık sanılmasın) |
| `TANIK_ISINMA_SN` | 10 | RF bağlantısı (ilk örnek ya da > 5 sn kesintiden sonra) yeni kurulduysa pencere eksik/kararsız olabilir; ilk 10 sn'yi kapsayan pencere `tanik_zayif` |
| `TANIK_TEKRAR_PENCERE_SN` | 600 | Tırmanma penceresi (10 dk): kısa bir saldırı/deneme dizisini kapsar, gün içindeki seyrek kapsama uyuşmazlıklarını biriktirmez |
| `TANIK_TEKRAR_ESIK` | 3 | 1 ya da 2 uyuşmazlık kapsama farkıyla açıklanabilir; 3 tekrar sürekliliktir. Ölçümde boş/yürüyüş senaryolarındaki saatlik yanlış uyuşmazlık oranıyla doğrulanacak (`results/tanik_olcum.md`) |
| `KORLEME_SURE_SN` | 5 | RF uyuşmazlığı için "≥ 5 sn RF hareket, PIR 0"; geriye bir tur ile en az 2 PIR ölçümü kapsanır |
| `KORLEME_SKOR_PAY` | 0,3 | Eşiğin hemen üstündeki gürültü uyuşmazlık saydırmasın; yalnızca belirgin hareket. Skor 0–1 arasında olduğundan pay, eşiğin üstündeki aralığın kesridir (eşik 0,82 → sınır 0,874). 19.12'de gerçek kartta görülen düzeltme: eski `1,3 × eşik` kuralı eşik > 0,77 iken hiç sağlanamıyordu (kalibrasyon eşiği 0,82 → sınır 1,07) |
| `TANIK_OLAY_BEKLEME_SN` | 60 | Uyarı (orta) olayı: saldırı sürerken olay seli olmasın (imza olaylarıyla aynı yaklaşım); bilgi kayıtları her uyuşmazlıkta yazılır |

Kart tarafı (firmware `pinler.h`): kalibrasyon 30 sn; eşik = medyan + 4 × 1,4826 × MAD (en az
medyan × 1,5), skora çevrilip [0,10; 0,95] aralığına sıkıştırılır. Kalibrasyon sırasında kart-telefon
hattında ve PIR alanında hareket olmamalı (odada başkaları olabilir), erişim noktası (telefon)
yerinde olmalı; erişim noktası hareket ederse RF de değişir. 1.5.1: `RF_ISINMA_SN` 10,
`RF_UYUM_SAKIN` 10, `RF_UYUM_SN` 60, `RF_UYUM_UST_ORAN` 0,75.

**ATT&CK for ICS eşlemesi** (19.12.2026'da teknik sayfalarından okundu: T0832 v1.0, T0815 v1.1; ikisi de v19.0'da değişmedi, §4.2).
İki teknik de operatörün süreç görüntüsünü hedefler; sayfalarda fiziksel sensör geçmez. Eşleme
**etki düzeyindedir** (operatörün gördüğü hareket durumu sahte/eksik), birebir değildir.

| Olay | Teknik | Taktik | Gerekçe |
|---|---|---|---|
| `hayalet_hareket` | [T0832 Manipulation of View](https://attack.mitre.org/techniques/T0832/) | Impact | Tekrarlayan PIR uyuşmazlığı: olası sahte PIR girdisiyle operatöre olmayan hareket gösterilir (olası) |
| `sensor_korleme` | [T0815 Denial of View](https://attack.mitre.org/techniques/T0815/) | Impact | Tekrarlayan RF uyuşmazlığı: PIR körleştirilirse operatör gerçek hareketi göremez (olası, zayıf eşleme) |
| `pir_uyusmazligi`, `rf_uyusmazligi` | — | — | Tek uyuşmazlık gözlemdir, teşhis değil: eşlenmez |
| `sizma_supheli` | [T1200 Hardware Additions](https://attack.mitre.org/techniques/T1200/) | Initial Access | Bileşenlerden biri ağa yeni donanım; `fiziksel_sizma` ile aynı |

**Kalan risk:** RF tanığı da hedef alınabilir (Wi-Fi algılama sahteciliği / CSI enjeksiyonu,
erişim noktasını oynatma, kanalı karıştırma). İki tanığı aynı anda kandırmak tek sensörü
kandırmaktan zordur ama imkânsız değildir (`docs/GUVENLIK.md`).

### Güvenlik modu
- Değerler (ASCII): `otomatik` | `mesai` | `mesai_disi` | `gece`. Varsayılan `otomatik`.
- Mod kalıcıdır: `ayarlar` tablosunda `guvenlik_modu` anahtarı (§5). Backend
  yeniden başlasa da korunur; değiştirmek için `PUT /api/ayarlar/mod` (§6.2) ya
  da paneldeki "Güvenlik modu" seçicisi.
- `otomatik`te etkin mod **sunucu saatine** (Europe/Istanbul) göre seçilir:
  1. `GECE_BASLANGIC`–`GECE_BITIS` (varsayılan 23:00–06:00, her gün) → `gece`
  2. hafta içi `MESAI_BASLANGIC`–`MESAI_BITIS` (varsayılan 08:00–18:00) → `mesai`
  3. geri kalanı ve hafta sonu gündüzü → `mesai_disi`

  Başlangıç saati dahil, bitiş hariç. Gece ve mesai çakışırsa gece kazanır.
  Saatler `.env`'den okunur (`HH:MM`).
- **Neden sunucu saati:** olayın `zaman` alanı cihaz saatidir ve kayabilir
  (NTP yoksa saatler/dakikalar); bir ESP32'nin saati yüzünden gece alarmı mesai
  sayılmasın diye mod kararı daima sunucu saatiyle verilir.
- Windows'ta IANA saat dilimi veritabanı (`tzdata`) yoksa sabit UTC+03:00
  kullanılır; Türkiye 2016'dan beri yaz saati uygulamadığı için sonuç aynıdır.
- Kural fonksiyonu saftır: `hareket_seviyesi(mod, simdi)` saat parametreyle
  verildiği için testte herhangi bir an denenebilir (T11).

### Yangın teyidi (korelasyon)
- **Tanım:** aynı düğümde duman **alarm durumuna geçişi** (histerezisle
  `> 1800`) ve **alev=1 olayı** (`0 → 1`), sıra fark etmeksizin
  `KORELASYON_PENCERE_SN` (varsayılan 10 sn, `.env`) içinde gerçekleşirse
  ayrı bir bileşik olay üretilir:
  `sensor="yangin_teyit"`, `seviye="kritik"`, `kural="korelasyon"`,
  `mesaj="Yangın teyitli: duman + alev (<düğüm konumu>)"`,
  `deger` = tetikleyen duman değeri, `iliskili=[ilk_olay_id, ikinci_olay_id]`.
- Orijinal duman ve alev olayları aynen kalır; teyit onlara ek bir olaydır.
- **Tekrar yok:** teyitten sonra düğüm kilitlenir. Duman normale (`< 1600`)
  dönüp alev 0 olana kadar (ikisi de normal) yeni teyit üretilmez; yangın
  sürerken alevin söndüp yeniden yanması da teyit üretmez.
- Pencere, mesajların **sunucuya varış zamanıyla** ölçülür (cihaz saati değil).
- Korelasyon durumu histerezis gibi backend belleğinde tutulur; backend yeniden
  başlarsa sıfırlanır.
- Teyit olayı normal akışa girer: durum `yeni` (operatör akışı), WS `olay`
  mesajı, `.../alarm` konusu ve kritik e-posta. Bildirim bekleme anahtarı
  `(düğüm, "yangin_teyit", "kritik")` olduğundan alev mailiyle çakışmaz.

### Histerezis (alarm fırtınası önleme)
- Duman ve alev için olay yalnızca **durum değişiminde** üretilir. Duman 1800'ü
  ilk aştığında 1 `yuksek` olay oluşur; değer **1600'ün altına inene kadar** o
  düğüm için yeni duman olayı oluşmaz (1600-1800 arası ölü bant). 1600 altına
  inince 1 `bilgi` olayı ("Duman/gaz normale döndü") oluşur.
- Alev: `0 → 1` geçişinde 1 `kritik` olay; 1 olarak kaldıkça yeni olay yok;
  `1 → 0` geçişinde 1 `bilgi` olayı ("Alev söndü").
- Durum düğüm bazında backend belleğinde tutulur. Backend yeniden başlarsa tüm
  düğümler "normal" kabul edilir (alarm sürüyorsa bir sonraki eşik üstü ölçüm
  yeni bir olay üretir).
- Ölçümler (`sensor_gecmis`) her mesajda kaydedilir; histerezis yalnızca olay
  üretimini etkiler.
- Hareket (23.11.2026): olay yalnızca `0 → 1` geçişinde üretilir; PIR her 3 sn'lik
  turda `1` yayınlasa da hareket sürdükçe yeni olay yok. Aynı düğümde son hareket
  olayından `HAREKET_BEKLEME_SN` (30 sn) geçmeden gelen `0 → 1` de olay üretmez
  (bekleme düğüm başınadır; seviye kuralı moda göre aynen geçerli). Saf fonksiyon:
  `hareket_gecisi`. Backend yeniden başlarsa önceki değer 0 sayılır.
- Çevrimdışı toleransı (23.11.2026): `durum=offline` gelince olay hemen yazılmaz;
  düğüm `CEVRIMDISI_TOLERANS_SN` (10 sn) içinde `online` yayınlarsa (kısa yeniden
  bağlanma) olay üretilmez, gelmezse süre dolunca tek `uyari` olayı yazılır.
  Ölçüm (`sensor_gecmis`) ve panel durumu yine anında güncellenir. 0 = hemen olay.
- Zayıf sinyal: uyarı bir kez üretilir; sinyal -75 dBm'ye dönmeden tekrarlanmaz ve son
  uyarıdan `SINYAL_BEKLEME_SN` (3600) geçmeden yenisi üretilmez (backend yeniden başlasa da;
  son uyarı `olaylar`'dan okunur). Arada tek bir ölçüm -80 ve üstündeyse ya da iki ölçüm arası
  `SAGLIK_ARA_SN`'yi (90) aşarsa süre baştan sayılır. Saf fonksiyon: `saglik.sinyal_gecisi`.
- Eşikler `.env`: `ESIK_DUMAN` (1800), `ESIK_DUMAN_NORMAL` (1600), `HAREKET_BEKLEME_SN` (30),
  `CEVRIMDISI_TOLERANS_SN` (10).
- Sessiz kalan (mesaj göndermeyen) düğüm olay üretmez; panelde `/api/dugumler`
  kuralıyla çevrimdışı görünür (§6).

---

## 5. Veritabanı şeması (SQLite)

### Tablo: `olaylar`
Her anlamlı olay (alarm dahil) buraya bir satır olarak yazılır.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `dugum` | TEXT | hangi düğüm |
| `sensor` | TEXT | hareket / duman / alev / durum / sinyal; bileşik: yangin_teyit / fiziksel_sizma; ağ: yeni_cihaz / arp_zehirleme / ag_taramasi |
| `deger` | INTEGER | okunan değer |
| `seviye` | TEXT | bilgi/uyari/orta/yuksek/kritik |
| `mesaj` | TEXT | insan-okur açıklama ("Alev algılandı") |
| `zaman` | INTEGER | Unix zaman damgası |
| `olusturma` | DATETIME | DB kayıt zamanı (varsayılan now) |
| `durum` | TEXT | `yeni` / `goruldu` / `mudahale` / `cozuldu` (varsayılan `yeni`, §6.1) |
| `onaylayan` | TEXT NULL | son durum adımını yapan operatör (`sistem` = otomatik) |
| `goruldu_zaman` | REAL NULL | sunucu saati (epoch, ondalıklı) |
| `mudahale_zaman` | REAL NULL | sunucu saati |
| `cozuldu_zaman` | REAL NULL | sunucu saati |
| `not_metni` | TEXT NULL | son adımın notu |
| `kural` | TEXT NULL | olayı üreten kural (§4 kural tablosu): `histerezis`, `mesai`, `mesai_disi`, `gece_modu`, `korelasyon`, `baglanti`, `sinyal` |
| `iliskili` | TEXT NULL | bileşik olayı tetikleyen olay id'leri, JSON liste (ör. `"[412, 413]"`); API'de dizi olarak döner |
| `attack` | TEXT NULL | MITRE ATT&CK teknik kimliği (§4.1), ör. `T1557.002`; karşılığı yoksa NULL. API ayrıca `attack_ad` (teknik adı) döndürür |
| `tanik` | TEXT NULL | Ağ Tanıklığı kararı (§4.4): `dogrulandi` / `dogrulanmamis` / `yok`; hareket ve bağlı fiziksel sızma olaylarında. Eski firmware ve diğer olaylarda NULL |

`sensor` alanı bileşik olayda `yangin_teyit` ya da `fiziksel_sizma` olur (§4). Ağ olaylarının
`dugum`'u `ag`'dır. `kural` ayrıca `ag_yeni_cihaz`, `ag_arp`, `ag_tarama`, `korelasyon_mesai_disi`
değerlerini alır. Ağ Tanıklığı: `sensor` = `hayalet_hareket` / `sensor_korleme`, `kural` =
`tanik_hayalet` / `tanik_korleme` (§4.4).

Durum, `kural`, `iliskili`, `attack` ve `tanik` kolonları kayıpsız göçle eklenir: backend açılışta `PRAGMA table_info`
ile eksik kolonları bulur ve yalnızca onları `ALTER TABLE ADD COLUMN` ile ekler
(tablo silinmez, idempotent). Kolonlar ilk kez eklendiğinde mevcut kayıtlar bir
kez kapatılır: `bilgi`/`uyari` → `cozuldu` (`onaylayan='sistem'`), `orta+` →
`cozuldu` (`onaylayan='sistem (göç)'`, `olay_adimlari`'na tek bir `cozuldu` adımı).

### Tablo: `olay_adimlari`
Her durum geçişi bir satır; zaman çizelgesindeki kim + not + saat buradan gelir.
`olaylar`'daki `onaylayan` / `not_metni` yalnızca son adımı tutar.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `olay_id` | INTEGER | `olaylar.id` |
| `durum` | TEXT | geçilen durum (`goruldu` / `mudahale` / `cozuldu`) |
| `kim` | TEXT | adımı yapan kullanıcı: token sahibinin `ad_soyad`'ı, yoksa `kullanici_adi` (§9) |
| `not_metni` | TEXT NULL | adım notu |
| `zaman` | REAL | sunucu saati |

Ara adım atlanırsa (ör. `yeni → cozuldu`) yalnızca hedef adım için satır yazılır;
atlanan adımın `*_zaman` alanı aynı anla dolar, panel onu "atlandı" gösterir.

### Tablo: `ayarlar`
Kalıcı sistem ayarları (anahtar–değer). Tablo yoksa açılışta oluşturulur;
mevcut veriye dokunulmaz. `scripts/db_sifirla.py` bu tabloyu boşaltmaz.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `anahtar` | TEXT PK | ör. `guvenlik_modu` |
| `deger` | TEXT | ör. `otomatik` |

Kullanılan anahtarlar: `guvenlik_modu`, `guvenlik_modu_degistiren` (modu en son
değiştiren adminin görünen adı), `guvenlik_modu_zaman` (epoch, sunucu saati).

### Tablo: `kullanicilar`
Panel kullanıcıları (§9). Tablo yoksa açılışta oluşturulur; `scripts/db_sifirla.py`
bu tabloyu **silmez**.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `kullanici_adi` | TEXT UNIQUE | küçük harf, `^[a-z0-9._-]{3,32}$` |
| `ad_soyad` | TEXT NULL | zaman çizelgesinde ve "değiştiren" alanında görünen ad (≤ 60) |
| `rol` | TEXT | `admin` \| `operator` (CHECK) |
| `parola_hash` | TEXT | scrypt özeti (hex); **API'de asla dönmez** |
| `tuz` | TEXT | kullanıcıya özel 16 baytlık rastgele tuz (hex); **API'de asla dönmez** |
| `aktif` | INTEGER | 1/0; pasif kullanıcı giriş yapamaz, eski token'ı da geçersizdir |
| `olusturma` | REAL | sunucu saati |
| `son_giris` | REAL NULL | son başarılı giriş |

### Tablo: `giris_kayitlari`
Giriş denetim kaydı: başarılı ve başarısız her deneme (kilitliyken gelenler dahil).
`scripts/db_sifirla.py` bu tabloyu boşaltır.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `zaman` | REAL | sunucu saati |
| `kullanici_adi` | TEXT | denemede yazılan ad (küçük harfe çevrilmiş, ≤ 64) |
| `ip` | TEXT | istemci IP'si |
| `basarili` | INTEGER | 1/0 |

### Tablo: `ag_cihazlar`
Ağ nöbetçisinin envanteri (§3). Tam MAC yalnızca bu yerel dosyada (`kampus.db`, gitignore) durur.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `mac` | TEXT PK | küçük harf |
| `ip` | TEXT NULL | son görülen IPv4 |
| `bilinen` | INTEGER | 1/0 (nöbetçinin bilinen listesi) |
| `ilk_gorulme`, `son_gorulme` | INTEGER | sunucu saati (epoch) |

### Tablo: `sensor_gecmis`
Ham sensör okumaları (grafik/trend için). Opsiyonel ama trend analizi için faydalı.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `dugum` | TEXT | düğüm |
| `sensor` | TEXT | sensör tipi |
| `deger` | INTEGER | okuma |
| `zaman` | INTEGER | Unix zaman damgası |

### Tablo: `saglik_gecmis`
Sağlık mesajları. `SAGLIK_GECMIS_GUN` (7) günden eski kayıtlar yeni kayıt yazılırken silinir.

| Sütun | Tip | Açıklama |
|-------|-----|----------|
| `id` | INTEGER PK | otomatik artan |
| `dugum` | TEXT | düğüm |
| `rssi`, `uptime`, `bos_bellek` | INTEGER NULL | §3 |
| `surum`, `ip`, `yeniden_baslatma` | TEXT NULL | §3 |
| `zaman` | INTEGER | sunucuya varış anı |

---

## 6. Backend API sözleşmesi (React'in kullanacağı)

### REST uç noktaları
`/api/saglik`, `/api/giris` ve `/api/cikis` dışındaki **tüm** uçlar oturum (panelde HttpOnly
çerez, betiklerde `Authorization: Bearer <token>`)
ister; yoksa/bozuksa/süresi dolmuşsa 401, rol yetmiyorsa 403 (§9).

- `POST /api/giris`, `GET /api/ben`, `/api/kullanicilar` → kimlik ve kullanıcı yönetimi (§9)
- `GET /api/olaylar?limit=50` → son olaylar (JSON dizi). `&durum=acik` yalnızca
  çözülmemişleri (`durum != cozuldu`) döndürür; başka değer 422.
- `GET /api/olaylar/{id}` → tek olay + `adimlar` dizisi (eski → yeni); yoksa 404
- `PATCH /api/olaylar/{id}/durum` → durum ilerletme (§6.1)
- `GET /api/istatistik/mudahale` → müdahale istatistiği (§6.1)
- `GET /api/ayarlar/mod`, `PUT /api/ayarlar/mod` → güvenlik modu (§6.2)
- `GET /api/durum` → dugum1 durumu ve duman eşiği (`esik_duman`); eski uç, geriye uyumluluk için
- `GET /api/dugumler` → bilinen tüm düğümler (aşağıda)
- `GET /api/gecmis?sensor=duman&dugum=dugum1&limit=50` → bir sensörün son ham okumaları (eski → yeni)
- `GET /api/cihaz-sagligi`, `GET /api/cihaz-sagligi/{dugum}/gecmis` → cihaz sağlığı (§6.3)
- `GET /api/ag` → ağ nöbetçisi ve görülen cihazlar (§6.4)
- `GET /api/tanik` → düğüm başına Ağ Tanıklığı durumu (§4.4): `tanik` (`var` / `zayif` / `kalibrasyon` / `yok`),
  `rf_var` (son 120 sn'de RF geldi mi), `karar` (son 60 sn; `dogrulandi` / `hayalet` / `yok` / `korleme`),
  `son` (son RF örneği), `kalite` (`durum`, `neden`, …, 1.5.1: `uyari` = "kalibrasyon ortama uymuyor
  olabilir" ya da `null`), `kalibrasyon` (1.5.1: `{durum, id, kaynak: "kayitli"|"yeni"|null, zaman,
  uyum, uyumsuz}`; 1.5.0'da `kaynak` `null`), `pir`, son 60 sn'lik `rf_seri` `[[zaman, skor, hareket,
  gecerli], …]` ve `pir_seri`
- `GET /api/saglik` (token istemez) → `{"durum": "calisiyor", "mqtt": "bagli" | "kopuk"}`.
  `mqtt`, backend'in broker bağlantısıdır; paneldeki "Broker" ışığı buna bakar.
  Tek bir düğümün kopması bu değeri etkilemez.

### `GET /api/dugumler`
Düğüm listesi = `config.DUGUM_KONUMLARI` (hiç veri göndermemiş olsa da) +
`sensor_gecmis`'te görülen diğer düğümler. Konum adı için tek kaynak backend'dir.

```json
[{
  "id": "dugum3", "konum": "Yurt Binası",
  "cevrimici": false, "veri_yok": false,
  "son_veri_zamani": 1730000000, "son_durum": "offline",
  "son": { "duman": {"deger": 512, "zaman": 1730000000},
           "hareket": {"deger": 1, "zaman": 1729999990}, "alev": null }
}]
```

- `cevrimici`: en son kayıt `durum=offline` (LWT veya temiz kapanış) **değilse** ve
  son veri `CEVRIMDISI_SANIYE` (30 sn) içindeyse `true`.
- `veri_yok`: düğümden hiç kayıt yok (panelde gri, "veri yok"). Böyle bir düğüm
  için "çevrimdışı" olayı ya da e-posta üretilmez; olay yalnızca gelen
  `durum=offline` mesajından, 10 sn tolerans içinde `online` gelmezse doğar (§4).
- `son_veri_zamani`: düğümün kendisinden gelen son mesaj (LWT sayılmaz).
- `konum`: tanımsız düğümde `null`.

### WebSocket
- `WS /ws` (kimlik: çerez ya da Bearer başlığı; `?token=` 12.12.2026'da kaldırıldı) → backend, yeni bir olay/alarm oluştuğunda bu kanaldan React'e
  anında JSON gönderir. React canlı güncellenir. Token yoksa/geçersizse bağlantı
  kabul edilip hemen **4401** koduyla kapatılır (panel giriş ekranına döner, yeniden
  bağlanmayı denemez). Token yalnızca bağlanırken denetlenir. Uvicorn loglarında
  `token=` değeri `***` ile maskelenir.

WebSocket mesaj formatı:
```json
{ "tip": "olay", "veri": { ...olay nesnesi... } }
```
Olay nesnesine durum alanları (`durum`, `onaylayan`, `*_zaman`, `not_metni`),
kural alanları (`kural`, `iliskili`) ve ATT&CK alanları (`attack`, `attack_ad`) **eklendi**; `tip` ve mevcut alanlar
aynı kaldı, eski istemciler etkilenmez.

Durum değiştiğinde (§6.1) tüm bağlı istemcilere:
```json
{ "tip": "olay_guncelleme", "veri": { ...güncel olay nesnesi, "adimlar": [...] } }
```
Panel, listelerdeki olayı `id` ile bulup yerinde günceller (sayfa yenilemeden,
açık tüm sekmelerde).

Güvenlik modu değiştiğinde (`PUT /api/ayarlar/mod`) ya da otomatik modda etkin
mod saatle değiştiğinde (backend 30 sn'de bir kontrol eder, ör. 23:00'te gece
başlar) tüm bağlı istemcilere:
```json
{ "tip": "mod", "veri": { "mod": "otomatik", "etkin_mod": "gece", "aciklama": "...",
                         "degistiren": "Ayşe K.", "degistirme_zaman": 1792063534.57 } }
```

Her sağlık mesajında (§6.3'teki özet nesnesi, `konum` ve `cevrimici` hariç):
```json
{ "tip": "saglik", "veri": { "dugum": "dugum1", "son": { ... }, ... } }
```

Her RF mesajında (Ağ Tanıklığı, §4.4; `GET /api/tanik` öğesiyle aynı, seriler hariç):
```json
{ "tip": "tanik", "veri": { "dugum": "dugum1", "tanik": "var", "rf_var": true, "karar": "dogrulandi",
                           "son": { "skor": 0.41, "esik": 0.29, "hareket": 1, "kalibrasyon": "tamam", ... }, "pir": 1 } }
```
Tanık kararı bir olayı güncellediğinde `olay_guncelleme` gönderilir (`tanik` alanı dolar).

Ağ envanteri ya da nöbetçi durumu değişince (§6.4 ile aynı nesne):
```json
{ "tip": "ag", "veri": { "sensor": { ... }, "cihazlar": [ ... ], "bilinen": 3, "bilinmeyen": 1 } }
```

### 6.1 Olay yaşam döngüsü (alarm onaylama)

Yalnızca `orta`, `yuksek`, `kritik` olaylar operatör akışına girer ve `yeni`
olarak oluşur. `bilgi` ve `uyari` olaylar oluşurken `cozuldu` yazılır
(`onaylayan='sistem'`), listeyi kirletmez.

```
  ┌──────┐     ┌─────────┐     ┌──────────┐     ┌─────────┐
  │ yeni │────▶│ goruldu │────▶│ mudahale │────▶│ cozuldu │
  └──────┘     └─────────┘     └──────────┘     └─────────┘
     │  │           │                 ▲            ▲   ▲
     │  │           └─────────────────┼────────────┘   │   goruldu → cozuldu
     │  └─────────────────────────────┘                │   yeni → mudahale
     └─────────────────────────────────────────────────┘   yeni → cozuldu

  Yalnızca ileri; ara adım atlanabilir. Geri ya da aynı duruma geçiş → 409.
```

**`PATCH /api/olaylar/{id}/durum`** (operatör ve admin, §9)
```json
{ "durum": "goruldu", "not": "Kamera 3 kontrol ediliyor" }
```
- `durum`: `goruldu` | `mudahale` | `cozuldu` (zorunlu)
- `not`: en fazla 300 karakter (isteğe bağlı)
- `onaylayan`: **token'dan gelir** (`ad_soyad`, yoksa `kullanici_adi`); hem
  `olaylar.onaylayan`'a hem `olay_adimlari.kim`'e yazılır. Eski istemciler için
  gövdede `onaylayan` alanı hâlâ kabul edilir ama **yok sayılır** (doğrulanmaz).

| Kod | Ne zaman | Gövde |
|-----|----------|-------|
| 200 | geçiş yapıldı | güncel olay + `adimlar` |
| 404 | olay yok | `{"detail": "Olay bulunamadı"}` |
| 409 | hedef mevcut durumdan ileri değil | `{"detail": "...", "mevcut": "cozuldu"}` |
| 401 | token yok/geçersiz | `{"detail": "..."}` |
| 422 | geçersiz `durum`, uzun `not` | FastAPI doğrulama hatası |

Geçişte hedef duruma kadar boş kalan tüm `*_zaman` alanları **aynı sunucu
anıyla** doldurulur (ör. `yeni → cozuldu`: üçü de aynı an). `onaylayan` ve
`not_metni` son adımı tutar; adımın kendisi `olay_adimlari`'na yazılır.
UPDATE mevcut duruma koşulludur: iki sekme aynı anda basarsa biri 409 alır.
Başarılı geçişten sonra `olay_guncelleme` WS mesajı yayınlanır.

**`GET /api/istatistik/mudahale`**
```json
{ "acik_sayisi": 3, "ort_gorulme_sn": 42.5, "ort_cozum_sn": 380.1, "cozulen_sayisi": 7 }
```
- `acik_sayisi`: zamandan bağımsız **tüm** çözülmemiş `orta+` olaylar
- `ort_gorulme_sn` / `ort_cozum_sn`: son 24 saatte oluşan `orta+` olaylarda
  `goruldu_zaman − zaman` / `cozuldu_zaman − zaman` ortalaması; veri yoksa `null`
- `cozulen_sayisi`: son 24 saatte oluşup çözülen `orta+` olay sayısı
- Göçte kapatılan kayıtlar (`onaylayan='sistem (göç)'`) ortalamaya katılmaz.

> **Saat kayması notu:** olayın `zaman`'ı cihazın (ESP32) saatidir, `*_zaman`
> alanları sunucu saatidir. Cihaz saati kayarsa süreler sapar. Cihaz saati
> ileri giderse süre negatif çıkar; **negatif süreli kayıt ortalamaya katılmaz**
> (sayılarda yer alır). Sahte üreteç ve test scripti sunucu saatini kullandığı
> için bu durum yalnızca gerçek donanımda görülebilir; firmware'de NTP ile saat
> eşitlemesi önerilir.

### 6.2 Güvenlik modu uçları

**`GET /api/ayarlar/mod`**
```json
{ "mod": "otomatik", "etkin_mod": "gece",
  "aciklama": "Otomatik · şu an gece (23:00–06:00) · hareket = yuksek",
  "degistiren": "Ayşe K.", "degistirme_zaman": 1792063534.57 }
```
- `mod`: kayıtlı mod; `etkin_mod`: o an geçerli olan (otomatikte saate göre,
  diğerlerinde `mod` ile aynı); `aciklama`: panel ipucu için kısa metin.
- `degistiren` / `degistirme_zaman`: modu en son değiştiren adminin görünen adı ve
  sunucu saati; mod hiç değiştirilmediyse `null`.

**`PUT /api/ayarlar/mod`** (yalnızca admin)
```json
{ "mod": "gece" }
```
| Kod | Ne zaman | Gövde |
|-----|----------|-------|
| 200 | kaydedildi | GET ile aynı biçim |
| 401 | token yok/geçersiz | `{"detail": "..."}` |
| 403 | kullanıcı admin değil (mod değişmez) | `{"detail": "Bu işlem için admin yetkisi gerekli"}` |
| 422 | `mod` eksik ya da `otomatik/mesai/mesai_disi/gece` dışında | FastAPI doğrulama hatası |

Değer değiştiyse `degistiren`/`degistirme_zaman` güncellenir ve WS `{"tip": "mod"}`
yayınlanır; aynı değer tekrar gönderilirse ikisi de olmaz.

### 6.3 Cihaz sağlığı uçları

**`GET /api/cihaz-sagligi`** (operatör ve admin) → `/api/dugumler` listesi + sağlık mesajı
göndermiş düğümler. (`/api/saglik` ayrıdır: servisin kendisinin durumu.)
```json
[{ "dugum": "dugum1", "konum": "Ana Bina · A Kanadı", "cevrimici": true,
   "son": { "rssi": -61, "uptime": 3700, "bos_bellek": 181234, "surum": "1.2.0",
            "ip": "192.168.1.18", "yeniden_baslatma": "guc", "zaman": 1730000000 },
   "son_gorulme": 1730000012, "kopma_24s": 2, "dakikadaki_mesaj": 62 }]
```
- `son`: son sağlık kaydı; hiç yoksa `null`.
- `son_gorulme`: düğümün kendisinden gelen son mesaj (ölçüm ya da sağlık; LWT sayılmaz).
- `kopma_24s`: son 24 saatteki `durum=offline` kayıtları (LWT ve temiz kapanış; 10 sn
  toleransla olay üretmeyen kısa kopmalar da sayılır).
- `dakikadaki_mesaj`: düğümün son 60 sn'de yayınladığı mesaj (bellekte; backend yeniden
  başlayınca 60 sn boyunca eksik olur).

**`GET /api/cihaz-sagligi/{dugum}/gecmis?limit=120`** → `son` biçiminde kayıtlar
(eski → yeni); `limit` 1–2880, dışı 422.

### 6.4 Ağ nöbetçisi ucu

**`GET /api/ag`** (operatör ve admin)
```json
{ "sensor": { "durum": "online", "son_gorulme": 1730000300, "arayuz": "Wi-Fi",
              "alt_ag": "192.168.43.0/24", "ogrenme": false, "toplam": 4, "cevrimici": true },
  "cihazlar": [{ "mac": "aa:bb:cc:xx:xx:xx", "ip": "192.168.43.2", "bilinen": true,
                 "ilk_gorulme": 1730000000, "son_gorulme": 1730000300 }],
  "bilinen": 3, "bilinmeyen": 1 }
```
- `mac` **her zaman maskeli**; tam MAC hiçbir yanıtta dönmez.
- `cevrimici`: son `durum` offline değil ve son mesaj `AG_CEVRIMDISI_SN` (90) içinde.
- Hiç mesaj gelmediyse `sensor` alanları `null`, `cihazlar` boş.

---

## 7. Güvenlik kararları

- **Ayrıntı, tehdit modeli ve kalan riskler: [GUVENLIK.md](GUVENLIK.md).**
- MQTT: ağdan yalnızca **TLS** (8883, proje CA'sı); 1883 yalnızca 127.0.0.1. Her düğüm ve
  backend ayrı hesapla bağlanır (kullanıcı adı = `dugum_id`), anonim erişim kapalı. ACL:
  düğüm yalnızca `kampus/guvenlik/<dugum_id>/#`'a yazar; backend okur, `.../alarm`'a yazar.
  Ağ nöbetçisi aynı kuralla yalnızca `kampus/guvenlik/ag/#`'a yazar (hesap `ag`); başka hesap
  `ag/olay`'a yazamaz, nöbetçi düğüm konularına yazamaz (T22'de PUBACK 135).
- QoS 1: kritik mesajların en az bir kez ulaşması garanti.
- LWT: kart ani kopunca broker otomatik "offline" yayınlar.
- **Panel girişi (§9):** parolalar `hashlib.scrypt` (n=2¹⁴, r=8, p=1) ve
  kullanıcıya özel 16 baytlık tuzla saklanır; karşılaştırma `hmac.compare_digest`
  ile sabit zamanlıdır. Parola hiçbir yerde loglanmaz, hiçbir yanıtta dönmez.
- **Oturum:** JWT (HS256, PyJWT), anahtar `JWT_GIZLI_ANAHTAR` (`backend/.env`).
  Rol her istekte veritabanından okunur (RBAC: admin / operatör); token'daki rol
  yalnızca bilgi amaçlıdır.
- **Kaba kuvvet koruması:** aynı kullanıcı adı + IP için 5 hatalı denemeden sonra
  60 sn kilit (429); kullanıcı yokken de aynı süren scrypt hesabı yapılır.
  Her deneme `giris_kayitlari`'na yazılır (denetim kaydı).
- **CORS / Origin:** yalnızca panel adresi (`CORS_KAYNAKLAR`; varsayılan
  `https://localhost:8000`), `*` kullanılmaz. Çerezle gelen yazma isteğinde ve WS'de
  `Origin` bu listede olmalı, yoksa 403 / 4401. `Host` yalnızca `IZINLI_HOSTLAR`.
- **Giriş yanıtı:** `POST /api/giris {kullanici_adi, parola, hatirla?, token_iste?}` →
  `{kullanici}` + `__Host-kg_oturum` çerezi (HttpOnly, Secure, SameSite=Strict). `token_iste:
  true` (betikler) çerez yerine `{token, kullanici}` döndürür. `POST /api/cikis` → 204, çerez silinir.

---

## 8. Bildirim kuralları (e-posta)

Kod: `backend/app/bildirim.py`, ayarlar: `backend/.env` (şablon: `backend/.env.example`).

- **Hangi olaylar:** seviyesi `BILDIRIM_SEVIYELER` içinde olanlar (varsayılan
  `kritik,yuksek`: alev, yangın teyidi, duman eşik aşımı, gece modunda hareket, ARP
  zehirleme, ağ taraması ve fiziksel sızma).
  Olay DB'ye yazıldıktan sonra tetiklenir.
- **Mesai dışı fiziksel sızma (istisna):** `kural="korelasyon_mesai_disi"` olan her olay
  beklemeye takılmadan **hemen** mail üretir ve bekleme sayacına dokunmaz (mesai içi
  sızma ve diğer olaylar aşağıdaki kurala tabidir). Gerekçe: gece/mesai dışında fiziksel +
  siber eşzamanlı sızma en ağır senaryodur; ikinci alarm bastırılmamalı. Fırtına riski yok:
  her olay en çok bir kez eşleşir, yeni cihaz MAC başına bir kez üretilir.
- **Spam önleme:** aynı `(düğüm, sensör, seviye)` için `BILDIRIM_BEKLEME_SN`
  (varsayılan 300 sn) içinde ikinci mail gitmez. Bu sürede bastırılan olay
  sayısı bir sonraki mailde "Son 5 dk'da +N benzer olay" olarak yazılır.
- **Engellememe:** gönderim ayrı bir thread'de yapılır; MQTT dinleyici beklemez.
- **Devre dışı kalma:** `SMTP_KULLANICI` veya `SMTP_PAROLA` boşsa ya da
  `BILDIRIM_AKTIF=false` ise mail gönderilmez; başlangıçta tek uyarı loglanır.
  `BILDIRIM_ALICI` boşsa mail gönderen adrese gider.
- **Hata:** yanlış parola / bağlantı yok durumunda hata loglanır, tekrar
  denenmez; bekleme süresi denemeyle başladığı için her olayda yeniden denenmez.
- **Hariç düğüm:** `test_dugum` ve `test_ag` (canlı test senaryoları) mail üretmez.
- **Gönderim:** SMTP SSL (465), UTF-8, HTML + düz metin. Konu biçimi:
  `[KRİTİK] Alev algılandı — dugum1 (Ana Bina · A Kanadı)`; yangın teyidinde
  `[KRİTİK] YANGIN TEYİTLİ — dugum1 (Ana Bina · A Kanadı)`. Olayda `kural` varsa
  mailde "Kural" satırı, bileşik olayda "İlişkili" satırı (`#412, #413`) yer alır.
  Düğüm konumları `config.DUGUM_KONUMLARI`'ndan gelir (frontend `sabitler.js` ile aynı tutulur).
- **Gizlilik:** parola ve adresler yalnızca `backend/.env`'de durur (git'e girmez).
  Gmail için normal parola değil, 16 haneli **uygulama şifresi** kullanılır.
- **Elle doğrulama:** `python scripts/eposta_test.py` örnek bir kritik mail gönderir.

---

## 9. Kimlik doğrulama ve yetkilendirme

Kod: `backend/app/kimlik.py` (token + FastAPI bağımlılıkları), kullanıcı tabloları §5.
İlk admin: `python scripts/kullanici_ekle.py` (etkileşimli; koda gömülü kullanıcı/parola yok).
Kullanıcı yoksa backend açılışta `Henüz kullanıcı yok: python scripts/kullanici_ekle.py` uyarısı basar.

### Roller ve yetki matrisi

| Uç / işlem | Token'sız | Operatör | Admin |
|---|---|---|---|
| `GET /api/saglik`, `POST /api/giris` | ✓ | ✓ | ✓ |
| `GET /api/ben` | 401 | ✓ | ✓ |
| Tüm okuma uçları (`/api/olaylar*`, `/api/dugumler`, `/api/gecmis`, `/api/durum`, `/api/istatistik/mudahale`, `GET /api/ayarlar/mod`, `/api/cihaz-sagligi*`, `/api/ag`) | 401 | ✓ | ✓ |
| `PATCH /api/olaylar/{id}/durum` (alarm ilerletme) | 401 | ✓ | ✓ |
| `WS /ws` | 4401 | ✓ | ✓ |
| `PUT /api/ayarlar/mod` (güvenlik modu) | 401 | **403** | ✓ |
| `GET/POST /api/kullanicilar`, `PATCH /api/kullanicilar/{ad}` | 401 | **403** | ✓ |

### Token akışı

```
 Panel                         Backend                              SQLite
   │  POST /api/giris            │                                    │
   │  {kullanici_adi, parola} ──▶│ kilit? (ad+IP, 5 hata → 60 sn) ─429│
   │                             │ scrypt(parola, tuz) == parola_hash?│◀── kullanicilar
   │                             │ giris_kayitlari'na yaz ───────────▶│
   │◀── {kullanici} + çerez ─────│ JWT HS256 {sub, rol, ad, iat, exp} │
   │                             │                                    │
   │  GET /api/... (çerez) ─────▶│ imza + exp doğrula → kullanıcıyı   │
   │                             │ DB'den oku (aktif? rol?) ─────────▶│
   │◀── 200 / 401 / 403 ─────────│                                    │
   │  WS /ws (çerez + Origin) ──▶│ aynı doğrulama; geçersizse 4401    │
```

- **İçerik:** `sub` (kullanici_adi), `rol`, `ad` (görünen ad), `iat`, `exp`.
  Süre `TOKEN_SURE_SAAT` (varsayılan 8 saat).
- **Anahtar:** `JWT_GIZLI_ANAHTAR` (`backend/.env`). Yoksa açılışta rastgele üretilir
  ve uyarı basılır: backend her yeniden başladığında (`--reload` dahil) tüm oturumlar düşer.
- **Rol kaynağı:** her istekte veritabanı. Pasif yapılan ya da rolü değişen
  kullanıcının mevcut token'ı bir sonraki istekte buna göre değerlendirilir.
- **Panel:** token `sessionStorage`'da, "Beni hatırla" işaretliyse `localStorage`'da
  (`kg_oturum`). Herhangi bir 401 ya da WS 4401 oturumu temizler ve giriş ekranına döner.

### Uçlar

**`POST /api/giris`**
```json
{ "kullanici_adi": "ayse", "parola": "••••••••" }
```
```json
{ "token": "eyJhbGciOi...", "kullanici": { "kullanici_adi": "ayse", "ad_soyad": "Ayşe K.", "rol": "operator" } }
```
Kullanıcı adı büyük/küçük harf ve baştaki/sondaki boşluklardan bağımsızdır.

**`GET /api/ben`** → `{ "kullanici_adi", "ad_soyad", "rol" }` (rol veritabanından).

**`GET /api/kullanicilar`** (admin) → `[{ id, kullanici_adi, ad_soyad, rol, aktif, olusturma, son_giris }]`
— `parola_hash` ve `tuz` hiçbir yanıtta yer almaz.

**`POST /api/kullanicilar`** (admin) → 201 + kullanıcı
```json
{ "kullanici_adi": "mehmet", "ad_soyad": "Mehmet Y.", "rol": "operator", "parola": "en-az-8-karakter" }
```

**`PATCH /api/kullanicilar/{ad}`** (admin) — verilen alanlar güncellenir:
```json
{ "rol": "admin", "ad_soyad": "Mehmet Y.", "aktif": false, "yeni_parola": "..." }
```

### Hata kodları

| Kod | Ne zaman | Gövde |
|-----|----------|-------|
| 401 | Token yok / bozuk / imzası yanlış / süresi dolmuş / kullanıcı pasif. `POST /api/giris`'te: kullanıcı yok, parola yanlış ya da kullanıcı pasif — **hangisi olduğu söylenmez** | `{"detail": "Kullanıcı adı veya parola hatalı"}` (girişte), `WWW-Authenticate: Bearer` |
| 403 | Geçerli token ama rol yetmiyor (operatör → mod / kullanıcı yönetimi) | `{"detail": "Bu işlem için admin yetkisi gerekli"}` |
| 404 | `PATCH /api/kullanicilar/{ad}`: kullanıcı yok | `{"detail": "Kullanıcı bulunamadı"}` |
| 409 | Kullanıcı adı alınmış; admin kendini pasif yapmaya çalışıyor; son aktif admin pasif yapılmak ya da operatöre düşürülmek isteniyor | `{"detail": "..."}` |
| 422 | Kullanıcı adı `^[a-z0-9._-]{3,32}$`'e uymuyor, parola 8–128 karakter değil, geçersiz rol | `{"detail": "..."}` |
| 429 | Aynı kullanıcı adı + IP'den 5 hatalı denemeden sonra 60 sn (kilit sürerken parola doğru olsa da) | `{"detail": "Çok fazla hatalı deneme. N sn sonra tekrar deneyin.", "kalan_sn": N}`, `Retry-After: N` |
| WS 4401 | `/ws` token'sız ya da geçersiz token'la açıldı | kapanış nedeni `Oturum geçersiz` |

Kaba kuvvet sayacı bellektedir (backend yeniden başlayınca sıfırlanır); başarılı giriş
sayacı sıfırlar. Kilit, kullanıcı adı + IP çiftine özeldir: aynı IP'den başka bir
kullanıcı adıyla giriş etkilenmez.
