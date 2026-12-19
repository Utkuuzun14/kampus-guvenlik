# Güvenlik

Son güncelleme: 14 Aralık 2026. Otomatik doğrulama: T21 (`scripts/test_guvenlik.py`), T24–T26
(`scripts/test_butunluk.py`).

## 1. Korunan varlıklar ve güven sınırları

| Varlık | Neden önemli |
|---|---|
| Alarm bütünlüğü (hareket, duman, alev) | Sahte "yangın yok" ya da sahte alarm doğrudan can ve iş güvenliğini etkiler |
| Alarm sürekliliği | Sistem susturulursa olay fark edilmez |
| Yönetim yetkisi (mod, kullanıcılar) | Mod değişince gece hareketi alarm üretmez |
| Parolalar, anahtarlar | Diğer hepsinin kapısı |
| Hareket kayıtları | Binanın ne zaman boş olduğunu gösterir |

```
 [kampüs Wi-Fi'si: güvenilmez]          │ [sunucu bilgisayar: güvenilir]
 ESP32 düğüm ──TLS 1.2+, 8883──────────▶│ Mosquitto ──127.0.0.1:1883──▶ Backend ──▶ SQLite
   hesap: dugum1                        │  ACL          hesap: backend     │
                                        │                                  ▼
                                        │              Tarayıcı ◀─HTTPS/WSS─ localhost:8000
```

## 2. Tehdit modeli

| Saldırgan | Hedefi | Yöntem | Önlem |
|---|---|---|---|
| Aynı Wi-Fi'deki dinleyici | Parola, hareket verisi | Paket yakalama | MQTT TLS (§4.1) |
| Aynı Wi-Fi'de araya giren | Sahte broker, veri değiştirme | ARP/mDNS yanıltma | Kart CA'yı ve sunucu adını doğrular (§4.1) |
| Aynı Wi-Fi'de araya giren / tarayan / izinsiz cihaz takan | Ağda konumlanma, keşif | ARP zehirleme, ARP taraması, yeni cihaz | Ağ nöbetçisi pasif tespit eder (T1557.002, T1018, T1200); hareketle birlikteyse "fiziksel sızma" (SOZLESMELER §4.1) |
| Ağ nöbetçisi hesabını (`ag`) ele geçiren | Sahte ağ alarmı, gerçek alarmı bastırma | Laptoptan parola okuma | ACL: yalnızca `kampus/guvenlik/ag/#`; düğüm olayı uyduramaz (backend `ag/hareket` vb. konuları yok sayar), alanlar backend'de doğrulanır |
| Düğümü ele geçiren (fiziksel erişim) | Diğer düğümler adına yayın, backend'i düşürme | Flash'tan parola okuma | Düğüm başına hesap, ACL, sabit istemci kimliği (§4.2); düğüme özel imza anahtarı: başka düğüm adına imza atılamaz (§4.4) |
| Düğümü ele geçiren / düğüm hesabının parolasını öğrenen | Kendi adına sahte ölçüm ("duman=0"), yakalanmış mesajı yeniden gönderme | Flash ya da hesap parolası | İmza + monoton sayaç (§4.4); fiziksel tutarlılık denetimi (SOZLESMELER §4.3) |
| Sensörün önüne/karşısına fiziksel müdahale eden | PIR'a olmayan hareket göstermek ya da gerçek hareketi gizlemek | PIR'a uzaktan ışık/IR enjeksiyonu (ör. PhantomMotion, NDSS 2026), PIR önünü cam/plastikle kapatma (körleme) | Ağ Tanıklığı: kartın kendi Wi-Fi CSI'si, farklı fiziksel prensiple çalışan ikinci tanık; tek uyuşmazlık bilgi kaydı, 10 dk'da ≥ 3 tekrar "olası hayalet hareket" / "olası PIR körleme" uyarısı, + yeni cihaz + mesai dışı/gece "fiziksel sızma şüphesi" (§4.5, SOZLESMELER §4.4; ATT&CK for ICS T0832 / T0815, yakın eşleme) |
| Ağdaki yetkisiz istemci | Sahte alarm, dinleme | Anonim ya da sızmış ortak parola | Anonim kapalı, ortak hesap kaldırıldı (§4.2) |
| Kötü niyetli web sitesi | Operatörün oturumuyla işlem | CSRF, siteler arası WebSocket, DNS rebinding | SameSite=Strict, Origin ve Host denetimi (§4.3) |
| Panele betik enjekte eden | Oturum çalma | XSS | Token JavaScript'e görünmez, sıkı CSP (§4.3) |
| Parola deneyen | Panel girişi | Kaba kuvvet | 5 hatada 60 sn kilit, scrypt (SOZLESMELER §7) |
| Herkese açık depoyu okuyan | Sızmış sırlar | Git geçmişi | Sızan parola iptal edildi, gizli dosyalar izlenmiyor (§3) |

Kapsam dışı: sunucu bilgisayarda yönetici yetkisi olan saldırgan, Wi-Fi sinyalini bozma
(jamming), işletim sistemi açıkları.

## 3. Denetim bulguları (11–12 Aralık 2026)

| Önem | Bulgu | Kaynak | Durum |
|---|---|---|---|
| **Kritik** | Ortak MQTT parolası herkese açık depoda: `docs/MOSQUITTO_KURULUM.md`, commit `6af20a8` | geçmiş taraması | **Düzeltildi:** hesap kaldırıldı, tüm parolalar yenilendi, dosyadan silindi. Git geçmişinde duruyor ama artık hiçbir şeyi açmıyor |
| **Yüksek** | MQTT ağda şifresiz (parola dahil), 1883 tüm arayüzlere açık | yapılandırma | **Düzeltildi:** §4.1 |
| **Yüksek** | Tüm düğümler ve backend aynı hesapta, ACL yok | yapılandırma | **Düzeltildi:** §4.2 |
| **Yüksek** | vite 8.3.x: Windows'ta komut çalıştırma, dosya okuma (GHSA-r825-w8mm-5pxw vd.) | npm audit | **Düzeltildi:** `npm audit fix`; ayrıca günlük kullanımda geliştirme sunucusu artık çalışmıyor |
| **Yüksek** | source-map-js: hizmet engelleme (GHSA-68fv-2mgg-jv7q) | npm audit | **Düzeltildi** |
| Orta | JWT `sessionStorage`/`localStorage`'da ve WebSocket adresinde | inceleme | **Düzeltildi:** §4.3 |
| Orta | Güvenlik başlıkları yok, `/docs` açık | inceleme | **Düzeltildi:** §4.3 |
| Orta (yanlış pozitif) | B608: SQL metin birleştirme (20 yer) | bandit | İncelendi: birleştirilen parçalar koddaki sabit tablo/kolon adları ve `?` yer tutucuları; kullanıcı verisi hep parametre |
| Orta (yanlış pozitif) | B310: `urlopen` | bandit | Adresler sabit; `ortak.ac` yalnızca https kabul eder |
| Düşük | Yerel IP adresleri ve bilgisayar adı dokümanlarda | geçmiş taraması | Kabul edildi |
| Düşük | B311, B603, B404, B607, B105, B110 | bandit | Üreteçteki rastgelelik ve sabit komutlar; güvenlik amaçlı rastgelelik `secrets` ile |

- pip-audit: `requirements.txt`'te bilinen açık yok. Düzeltmeden sonra npm audit: 0.
- bandit: yüksek önemde bulgu yok.
- Geçmiş taraması (53 commit, tüm dallar): gitleaks kurulu olmadığından özel anahtar, JWT,
  bulut anahtarı ve parola kalıpları ile `.env` ve `gizli.h`'deki **gerçek değerler** her
  commit'te arandı (değerler yazdırılmadan). Wi-Fi, SMTP ve JWT sırları geçmişte **yok**.
- Geçmiş yeniden yazılmadı: zorla push gerektirir ve kopyaları geri almaz. Sızan parolanın
  çözümü iptal edilmesidir.

## 4. Ne, neden değişti

### 4.1 MQTT TLS
- **Proje CA'sı** (`scripts/guvenlik_kur.py`): ECDSA P-256, 10 yıl. Sunucu sertifikası 825 gün;
  adlar `<bilgisayar>.local`, `localhost`, `127.0.0.1`. ECDSA seçildi çünkü sertifika küçük ve
  ESP32'de el sıkışma belleği az.
- **Ad kısıtı:** CA yalnızca bu adlar için geçerli sertifika imzalayabilir. CA anahtarı çalınsa
  bile tarayıcı, örneğin bir banka adına imzalanmış sertifikayı reddeder.
- **Mosquitto:** ağdan yalnızca 8883, en az TLS 1.2. 1883 yalnızca `127.0.0.1`'de: backend ve
  yerel betikler aynı bilgisayarda olduğu için trafik ağa çıkmaz. Backend, broker başka
  bilgisayardaysa TLS ayarı (`MQTT_CA`) olmadan başlamaz.
- **Kart (firmware 1.3.0):** `WiFiClientSecure`, gömülü CA. Broker'a yedek IP ile bağlansa da
  sertifika `<MQTT_MDNS>.local` adına göre doğrulanır. Arduino çekirdeği mbedTLS'i tarih
  denetimi **olmadan** derlediği için (`MBEDTLS_HAVE_TIME_DATE` kapalı) geçerlilik tarihi
  firmware'de ayrıca kontrol edilir; bunun için en çok 15 sn NTP beklenir.
- `max_packet_size 4096`, `max_connections 200`: bellek tüketme saldırısını sınırlar.

### 4.2 Cihaz başına kimlik ve ACL
- Hesaplar: `backend`, `dugum1`, `dugum2`, `dugum3`, `test_dugum`; her biri 192 bit rastgele parola.
  Eski ortak `kampus` hesabı yok.
- **ACL** (`backend/mosquitto.acl`): düğüm yalnızca `kampus/guvenlik/<kendi adı>/#`'a yazar; başka
  düğümü okuyamaz. Backend beş ölçüm konusunu okur, yalnızca `.../alarm`'a yazar.
- **İstemci kimliği = kullanıcı adı** (8883'te): MQTT'de aynı kimlikle bağlanan ikinci istemci
  ilkini düşürür. Bu ayar olmadan ele geçirilmiş bir düğüm, ACL'ye rağmen
  `kampus-backend` kimliğiyle bağlanıp sistemi susturabilirdi.

### 4.3 Panel ve API
- **HTTPS**, aynı CA ile. Paneli artık backend sunar (`https://localhost:8000`); panel ve API
  aynı kaynakta olduğundan CORS'a ihtiyaç kalmadı, izin listesi yalnızca panel adresi.
- **Oturum çerezi:** JWT tarayıcı deposundaydı; sayfaya enjekte edilen bir betik onu okuyup
  gönderebilirdi. Şimdi `__Host-` önekli, `HttpOnly`, `Secure`, `SameSite=Strict` çerezde ve giriş
  yanıtının gövdesinde dönmüyor. Betikler `token_iste` ile Bearer kullanır. WebSocket'in
  `?token=` parametresi kaldırıldı (adresler günlüklere düşer).
- **CSRF:** çerezle gelen yazma isteklerinde ve WebSocket'te `Origin` panel adresi olmalı.
- **Başlıklar:** CSP (`script-src 'self'`, satır içi yok), `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP; API
  yanıtlarında `no-store`. `Host` denetimi. `/docs` ve `/openapi.json` kapalı.
- **HSTS varsayılan kapalı:** HSTS tüm portları kapsar; `localhost` için açılsa bu bilgisayardaki
  diğer `http://localhost` projeleri açılmaz olurdu. Gerçek alan adında `HSTS_AKTIF=true`.

### 4.4 Mesaj bütünlüğü ve sahte veri tespiti (14.12.2026)

TLS kanalı korur ama **mesajın kaynağını** korumaz: düğüm hesabının parolası (flash'tan ya da
başka yoldan) ele geçince saldırgan o düğüm adına istediğini yayınlayabiliyordu; broker ve
backend bunu gerçek ölçümden ayıramıyordu. Bu katman iki savunma ekler:

- **İmza + sayaç** (firmware 1.4.0, `backend/app/butunluk.py`, ayrıntı SOZLESMELER §3.1): her
  mesaj `HMAC-SHA256(düğüm anahtarı, konu + "
" + gövde)` ile imzalanır; gövde sayaç ve
  zamanı içerir. Backend imzayı sabit zamanlı karşılaştırır, sayacı son kabul edilenden büyük
  değilse tekrar oynatma sayar. İmzasız, yanlış imzalı ya da tekrar oynatılan mesaj kural
  motoruna ve geçmişe **girmez**; yerine yüksek seviyeli güvenlik olayı yazılır
  (ATT&CK for ICS T1692.002; 19.12.2026 öncesi T0856 / T0830, SOZLESMELER §4.2). Olay seli: aynı düğüm + tür için 30 sn'de bir olay, aradaki
  retler sayılır.
- **Anahtarlar:** ana anahtar yalnızca `backend/.env`'de (`IMZA_ANA_ANAHTAR`); karta yalnızca
  kendi türetilmiş anahtarı yazılır (`gizli.h`, gitignore). `scripts/guvenlik_kur.py` üretir,
  hiçbir anahtarı ekrana yazmaz. `--imza-yenile` ana anahtarı değiştirir (tüm kartlar yeniden
  yüklenir). MQTT parolasından bağımsızdır: hesap parolası sızsa da imza atılamaz.
- **Sayaç kalıcılığı:** kartta NVS'de üst sınır (1000 yayında bir yazma, ~16 dk; ani güç
  kesilmesinde de geri gitmez); backend'de `imza_sayaclari` tablosu (≤ 1 sn gecikme).
  Kartın NVS'i silinirse kart "tekrar oynatma" ile reddedilir: panelde Siber-Fiziksel >
  **Sayacı sıfırla** (yalnızca admin, `DELETE /api/butunluk/{dugum}/sayac`).
- **Geçiş dönemi:** `IMZA_ZORUNLU_<DUGUM>=false` ile o düğümün imzasız mesajı kabul edilir
  (sayılır, panelde "isteğe bağlı"); varsayılan her düğümde zorunlu.
- **Fiziksel tutarlılık** (SOZLESMELER §4.3): imzası doğru ama fiziksel olarak olanaksız ölçüm
  (ADC dışı, MQ-2'nin yapamayacağı hızda düşüş, donmuş değer) ayrı "şüpheli veri" olayı üretir,
  alarmı bastırmaz. Eşikler gerçek kart verisinden türetildi (`results/tutarlilik_esikleri.md`).
- **Gerçek denemede bulunan yanlış pozitif ve eşik güncellemesi (17.12.2026):** 15.12.2026
  gecesi gerçek kartla (`dugum1`) çakmak gazı testinde duman tek örnekte 3098 → 1112 (−1986)
  düştü; o zamanki düşüş eşiği 1650 (yalnızca 23.11 bütan testindeki −1085 × 1,5) bunu
  "şüpheli veri" saydı. Gaz gerçekti: kural gerçek bir ölçümü şüpheli işaretledi (alarm
  bastırılmadı, yalnızca fazladan bir orta seviye olay oluştu). Eşik aynı yöntemle bu yeni
  gerçek veri eklenerek yeniden türetildi: 1986 × 1,5 → **3000** (`TUTARLILIK_DUSUS_ESIK`).
  Gerçek veride en hızlı oransal düşüş %64; tavandan (4095) başlasa bile ≈ 2625 eder. Saldırı
  demosundaki 3300 → 120 (−3180) yine şüpheli. Ders: eşik tek bir deneyden türetilince o
  deneyin koşullarına bağlı kalıyor; yeni gerçek veri geldikçe `scripts/tutarlilik_esik.py`
  yeniden çalıştırılmalı. Bu kural bir saldırganı ancak kaba sahte değerlerde yakalar; eşik
  yükseldikçe "makul" sahte düşüşlerin payı artar (bkz. §7, kalan riskler).
  **Doğrulama (17.12.2026 akşam):** eşik 3000 ile gerçek kartla üç çakmak denemesinde yeni bir
  gerçek rekor ölçüldü: 3716 → 1380 (−2336), en hızlı oransal düşüş %68. Şüpheli veri olayı
  oluşmadı (eski 1650 eşiği 3 yanlış pozitif verirdi). × 1,5 kuralı artık 3550 verirdi; eşik
  bilinçli olarak 3000'de tutuldu, gerekçe oransal üst sınır: %68 × 4095 ≈ 2800 < 3000. Pay
  daralmıştır (1,28); daha hızlı bir gerçek düşüş görülürse oransal kurala geçmek gerekir.

### 4.5 Ağ Tanıklığı: PIR'a karşı fiziksel saldırılar (19.12.2026)

İmza ve sayaç mesajın **kaynağını** korur, ama sensörün **gördüğünü** korumaz: imzalı ve
geçerli bir PIR mesajı yine de sahte bir uyarandan doğmuş olabilir. İki fiziksel saldırı:

- **Hareket enjeksiyonu:** PIR'ın piroelektrik algılayıcısına uzaktan modüle ışık/ısı vererek
  olmayan hareket gösterilir (PhantomMotion, NDSS 2026). Sonuç: sahte alarm; alarm yorgunluğu
  ya da dikkat dağıtma.
- **Körleme:** PIR uzak kızılötesini geçirmeyen bir şeyle (cam, şeffaf plastik kavanoz)
  kapatılır; görünür ışıkta fark edilmez, PIR hep 0 der. Sonuç: gerçek girişte alarm yok.

**Savunma** (firmware 1.5.0, `firmware/src/rf_tanik.cpp`, `backend/app/tanik.py`): standartlaşan
WLAN sensing yaklaşımını (IEEE 802.11bf) düşük maliyetli siber-fiziksel güvenlikte araştırıyoruz;
802.11bf protokolleri uygulanmamıştır. Kart kendi Wi-Fi bağlantısının kanal durum bilgisinden (CSI,
ağ geçidine 50 Hz ping, ~50 paket/sn) bir hareket skoru üretir: PIR'dan **farklı fiziksel prensiple
çalışan ikinci tanık** (insan vücudu radyo yayılımını değiştirir, ışık ve cam değiştirmez). Skor ve
ölçüm kalitesi (geçerli/beklenen örnek, RSSI, kalibrasyon kimliği, yöntem) imzalı `.../rf`
konusuyla 1 sn'de bir gelir (§4.4'teki imza + sayaç aynen geçerli).

Backend PIR 0 → 1 kenarını ±3 sn RF penceresiyle karşılaştırır: doğrulandı, PIR uyuşmazlığı, RF
uyuşmazlığı (RF ≥ 5 sn belirgin, PIR hep 0), **tanık zayıf** (örnek az, sinyal zayıf, kalibrasyon
yok/geçersiz ya da bağlantı yeni; bu durumda asla "hareket yok" denmez) ya da kanıt yok.
Uyuşmazlık **teşhis değildir**: tek uyuşmazlık bilgi kaydı, aynı türden 10 dk'da ≥ 3 uyuşmazlık
uyarı (orta: "olası hayalet hareket" / "olası PIR körleme"), uyuşmazlık + 120 sn içinde ağda yeni
cihaz + mesai dışı/gece modu kritik "fiziksel sızma şüphesi". Tanık **alarmı bastırmaz**: hareket
ve fiziksel sızma olayları yine oluşur, yalnızca güven etiketi alır. Hareket sırasında (PIR son
4 sn) kalibrasyon referansı güncellenmez. Eski firmware RF yayınlamaz: kurallar kapalı, panel
"Tanık yok" gösterir.

**Sınırlılık — kapsama farkı:** PIR merceğinin konisini, RF kart–erişim noktası yayılım yollarını
görür; ikisi aynı alanı kapsamaz ve saldırı olmayan uyuşmazlıklar doğar. Tırmanma eşiği bunun
için vardır. Ayrıntı ve eşik gerekçeleri: SOZLESMELER §4.4; ölçümler: `results/tanik_olcum.md`.

**Neden yeni donanım yok:** CSI ESP32-S2'nin hazır Arduino kütüphanelerinde açık
(`CONFIG_ESP32_WIFI_CSI_ENABLED`); platform değişmedi. Adım 0 denemesi: `results/tanik_csi_deneme.txt`.

**Demo güvenliği:** gerçek kartta hayalet hareket için lazer kullanılmaz; hayalet senaryosu
`scripts/senaryo.py hayalet <dugum>` ile **simüle** edilir (sahte düğümde, PIR ve RF mesajları
betikten; uyarı düzeyine ulaşmak için 3 kez tekrarlanır, çıktı "SİMÜLASYON" etiketlidir). Gerçek kartta ölçüm için zararsız vekil: PIR önüne kısa süre ılık bir nesne.

## 5. Doğrulama

T1–T12, T17, T18, T20 ve T21 bu yapılandırmayla çalıştırıldı: **17/17** (T21: 32/32 kontrol).
14.12.2026, imza katmanıyla: T1–T12, T17–T18, T20–T26 **22/22** (T24 24/24, T25 15/15, T26 8/8;
saldırı demosunda panele tepki 10–36 ms). Ayrıntı: `docs/TEST_SONUCLARI.md`, `results/saldiri_demo.md`.
17.12.2026, düşüş eşiği 3000 ile T24–T26: **3/3** (T24 24/24, T25 18/18, T26 8/8; panele tepki
6–22 ms). T25 artık 15.12 çakmak testinin 525 okumasını ve 3098 → 1112'nin "şüpheli değil"
olduğunu da denetler. 17.12.2026 20:27, gerçek kart denemesinden sonra: T24 24/24, T25 20/20
(3716 → 1380 (−2336) şüpheli değil vakası eklendi), T26 8/8.
Veritabanı kopyası kullanıldı, e-posta kapalıydı.

**Trafik karşılaştırması** (aynı bağlantı ve tek ölçüm, araya giren kayıt vekili):

| | 1883 (şifresiz, yalnızca 127.0.0.1) | 8883 (TLS) |
|---|---|---|
| Kaydedilen | 209 bayt | ~2300 bayt |
| Parola | **düz metin görünüyor** | yok |
| Kullanıcı adı, konu, ölçüm | görünüyor | yok |
| İlk baytlar | MQTT CONNECT | `16 03 01` (TLS el sıkışması) |

Şifresiz kayıt denetim amaçlıdır: aramanın parolayı gerçekten bulabildiğini gösterir. Yöntem
Wireshark değil, TCP akışını olduğu gibi kaydeden bir vekildir (tshark kurulu değil, paket
yakalama yönetici yetkisi ister); bu istemci aynı bilgisayardadır.

**ACL:** `dugum1` hesabıyla `dugum2/duman`, `dugum2/durum`, `backend/alarm` ve ilgisiz bir konuya
yayın → dördü de PUBACK 135 (Not authorized), backend'e ulaşmadı. `#` aboneliğiyle başka düğümün
verisi gelmedi; LWT ile başka düğüm çevrimdışı gösterilemedi.

**Panel** (başsız Chrome): giriş, canlı veri ve çıkış çalışıyor; `document.cookie` ve depolar boş,
enjekte edilen satır içi betiği CSP engelledi.

### Firmware

| | 1.2.0 (şifresiz) | 1.3.0 (TLS) | Fark |
|---|---|---|---|
| Flash | 757 550 B (%57,8) | 891 878 B (%68,0) | +134 KB |
| RAM (statik) | 54 200 B (%16,5) | 55 220 B (%16,9) | +1 KB |

**Firmware 1.4.0 (imza, 14.12.2026, gerçek kart):** flash 897 686 B (+5,8 KB), statik RAM
55 428 B (+208 B), çalışırken boş bellek ≈ −0,7 KB; kartta imza ort. ~380 µs/mesaj, mesaj +86 B.
10 dk'da kopma 0, 777/777 imza bağımsız olarak doğrulandı, yeniden başlatmada sayaç geri gitmedi.
Ayrıntı: `docs/TEST_SONUCLARI.md` "Firmware 1.4.0 — gerçek kart doğrulaması".

**Yönetici adımı** (12.12.2026): `scripts/yonetici_guvenlik.ps1` çalıştırıldı. Güvenlik duvarında
yalnızca `Mosquitto 8883 (TLS)` kaldı (yerel alt ağ), eski servis devre dışı, eski parola dosyası
silindi; broker yeniden başlatılınca kart 5 sn'de TLS ile yeniden bağlandı.

Kart ölçümü (12.12.2026, telefon erişim noktası, broker bu bilgisayarda; ölçüm için geçici bir
sürümle aynı broker'a 10'ar bağlantı):

| | Düz TCP | TCP + TLS el sıkışması |
|---|---|---|
| Bağlantı süresi | 12–24 ms | 1204–1257 ms (≈ +1,2 sn, yalnızca bağlanırken) |
| Boş bellek (bağlantı başına) | — | 129 KB → 92,7 KB (≈ −36,5 KB) |

Broker'da: `dugum1` olarak bağlandı, TLSv1.2, ECDHE-ECDSA-AES256-GCM-SHA384; sertifika tarihi
geçerli bulundu (NTP saati vardı).

**5 dakikalık izleme** (temiz 1.3.0, 00:40:17–00:45:17): 310 yayının 310'u başarılı, Wi-Fi ve MQTT
kopması 0, yeniden başlama 0, broker'da tek bağlantı. 10 sağlık mesajı: RSSI −29…−54 dBm,
boş bellek 92 032–92 052 B ile sabit (sızıntı yok), backend'de dakikada 62 mesaj, 24 saatte
kopma 0. İlk denemede kart ağa katılamadı: gizli.h'deki erişim noktası parolası güncel değildi
(TLS ile ilgisiz).

**Sensörler takılıyken 5 dakikalık izleme** (12.12.2026, 16:19–16:24, gerçek sistem: backend,
gerçek veritabanı, sahte dugum2/dugum3 yanında): 310/310 yayın, Wi-Fi/MQTT kopması 0, panel 30 sn'de
bir yapılan 11 okumanın hepsinde `dugum1` çevrimiçi. Panelde sensör verisi: MQ-2 343 → 244 (ısınan
sensör, temiz hava; eşik 1800), PIR 3 kez tetiklendi ve 4 hareket olayı oluştu (30 sn bekleme),
alev hep 0. Cihaz sağlığı: firmware 1.3.0, dakikada 62 mesaj, 24 saatte 0 kopma, RSSI −25…−45 dBm,
boş bellek 92 112 B'de sabit. Not: güvenlik modu elle "Mesai"de olduğu için hareket olayları
"bilgi" seviyesindeydi.

## 6. Kurulum

```bash
pip install -r scripts/requirements-guvenlik.txt
```
```bash
python scripts/guvenlik_kur.py
```
1. Betik CA'yı, sertifikayı ve hesapları üretir; `backend/.env` ve `firmware/include/gizli.h`'yi
   günceller. Parola yazdırmaz.
2. Yönetici PowerShell'de bir kez (güvenlik duvarı 8883, eski servis ve eski parola dosyası):
   `powershell -ExecutionPolicy Bypass -File scripts\yonetici_guvenlik.ps1`
3. **Tarayıcının CA'ya güvenmesi** (yalnızca bu Windows kullanıcısı; onay penceresi çıkar):
   `certutil -user -addstore Root guvenlik\ca.crt`
   Geri almak için: `certutil -user -delstore Root "Kampus Guvenlik Proje CA"`
4. Firmware'i yükle, `scripts\baslat.bat` ile başlat.

**Parola sızarsa:** `python scripts/guvenlik_kur.py --parola-yenile`, broker ve backend'i yeniden
başlat, firmware'i yeniden yükle. **Sertifika** 825 günde biter: `--sertifika-yenile` (CA aynı
kaldığı için kart yeniden yüklenmez).

Git'e girmeyenler: `guvenlik/`, `backend/.env`, `firmware/include/gizli.h`, `ca_sertifika.h`,
`*.key`, `*.crt`, `*.pem`. `guvenlik/` klasörünü yalnızca bu Windows kullanıcısı ve SYSTEM okuyabilir.

## 7. Kalan riskler

| Risk | Etki | Olası önlem |
|---|---|---|
| Karta fiziksel erişimle flash'tan Wi-Fi ve `dugum1` parolası okunabilir | ACL sayesinde etki tek düğümle sınırlı; Wi-Fi parolası açığa çıkar | Flash şifreleme + Secure Boot |
| Ele geçirilen düğüm kendi adına sahte ölçüm yollayabilir | O bölgede yanlış/eksik alarm | **Kısmen azaltıldı (14.12.2026, §4.4):** yalnızca MQTT parolasını bilen saldırgan artık imzasız/yanlış imzalı veri ya da yakalanmış mesajın tekrarını gönderemez (red + T0856/T0830 olayı); fiziksel olarak olanaksız değerler "şüpheli veri" olur. **Kalan:** kartı fiziksel olarak ele geçirip flash'tan imza anahtarını da okuyan saldırgan, fiziksel olarak *makul* sahte değerler (ör. sürekli temiz hava ≈ 180) imzalayıp gönderebilir; bu tespit edilemez. Önlem: flash şifreleme + Secure Boot (anahtar okunamaz), aynı odada farklı fiziksel prensiple çalışan ikinci sensörle (ayrı kartta) çapraz kontrol |
| **Ağ Tanığının kendisi hedef alınabilir** (19.12.2026, §4.5) | Wi-Fi algılamayı yanıltma (CSI'ye sahte desen enjekte eden verici, yansıtıcı yüzeyle kanal oynatma), erişim noktasını hareket ettirme ya da kanalı karıştırma; tanık sahte "hareket" ya da sahte "sessizlik" üretebilir | İki tanığı aynı anda kandırmak tek sensörden zordur ama olanaksız değil; iki tanık aynı kartta olduğundan kartı ele geçiren ikisini birden etkiler. Kanal karıştırılırsa RF kesilir ya da örnek sayısı düşer → karar "kanıt yok" / "tanık zayıf" ("hareket yok" ya da uyuşmazlık denmez). Önlem: birden çok bağlantı/erişim noktası, sabit erişim noktası, uzun vadede üçüncü, yine farklı prensipli tanık (kamera, mmWave) |
| Ağ Tanığı tek oda, tek kart, telefon erişim noktasıyla ölçüldü | Erişim noktası (telefon) hareket ederse RF de değişir: yanlış "doğrulandı" ya da körleme; farklı odada eşik değişebilir | Sabit erişim noktası; her kurulumda 30 sn kalibrasyon ("0" butonu 3 sn); eşikler `scripts/tanik_deneme.py` ölçümleriyle güncellenir |
| Ağ nöbetçisi (`ag`) mesajları imzasız | `ag` parolası çalınırsa sahte ağ olayı | Nöbetçiye de imza; ACL ve alan doğrulaması şimdilik tek önlem |
| Backend sayaç tablosu ≤ 1 sn gecikmeyle yazılır | Backend çökerse son ≤ 1 sn'lik mesajlar bir kez tekrar oynatılabilir (zaman damgası ±600 sn ile sınırlı) | Her mesajda yazmak (yazma yükü 2 katı) |
| NTP yoksa kart sertifika tarihini denetlemeden bağlanır (CA ve ad yine denetlenir) | Süresi dolmuş sunucu anahtarı kullanılabilir | Saat olmadan bağlanmamak (NTP'siz ağda sistem durur) |
| JWT sunucuda iptal edilemez: çıkış çerezi siler ama kopyalanmış token 8 saate kadar geçerli; parola değişimi eski token'ı düşürmez | Çalınmış oturum | Kullanıcı başına oturum sürümü. Hesabı pasif yapmak hemen etkilidir |
| Aynı bilgisayardaki 1883 ve SQLite şifresiz | Yalnızca o bilgisayara girmiş saldırgan | Disk şifreleme (BitLocker) |
| CA anahtarı sunucuda duruyor | Çalınırsa sahte broker kurulabilir | İmzadan sonra çevrimdışı saklamak |
| Hizmet engelleme: düğüm yayın hızı sınırsız, backend ~70 mesaj/sn'de zorlanır (T19) | Alarm gecikmesi/kaybı | Hız sınırı, toplu yazma |
| ~~Yazı tipleri Google'dan yüklenir~~ **Kapatıldı (17.12.2026, arayüz v2):** yazı tipleri `@fontsource` ile panelle birlikte yerel sunulur; CSP `style-src 'self'`, `font-src 'self'` (Google adresleri CSP'den çıkarıldı) | — | — |
