# Test Sonuçları (Rapor Tablo 6)

Test tarihi: 12 Ekim 2026, 15:39 (otomatik test scripti ile, T1-T8 tek çalıştırma)
Son çalıştırma: 23 Kasım 2026, 18:22 (T1-T12 + T17-T18 tek çalıştırma, hepsi başarılı;
hareket kenarı/bekleme ve çevrimdışı toleransı eklendikten sonra). Önceki: 15 Ekim
2026, 14:49 (T1-T12; 14:37 ve 14:49'da aynı backend açıkken art arda iki kez)
Yöntem: scripts/test_senaryolari.py — her senaryo broker'a kontrollü mesaj
gönderir, backend API'sinden (T9'da ayrıca PATCH ve WebSocket, T11'de mod uçları
ve WebSocket, T12'de giriş/yetki uçları) sonuç doğrulanır. Script başta güvenlik
modunu mesai_disi yapar (hareket = orta) ve sonunda kullanıcının önceki moduna (ve
"değiştiren" kaydına) geri alır. API korumalı olduğundan başta rastgele adlı ve
parolalı geçici bir admin ve operatör oluşturulur; istekler admin token'ıyla, durum
geçişleri operatör token'ıyla yapılır; sonda bu kullanıcılar ve giriş kayıtları silinir.
Ortam: Mosquitto broker + FastAPI backend + SQLite (sahte üreteç kapalı,
e-posta bildirimi açık). Veritabanı 15:38'de scripts/db_sifirla.py ile sıfırlandı
(yedek: backend/yedekler/kampus_20261012_1538.db); olay id'leri bu yüzden küçüktür.
Gerçek donanım testleri (T13-T16): 23 Kasım 2026, 17:31-18:03, elle. Düğüm `dugum1`
= Wemos LOLIN S2 Mini (firmware/), sahte üreteç kapalı, mod otomatik (mesai saati).
Sonuçlar panelden ve veritabanındaki olay kayıtlarından doğrulandı.

| Test | Senaryo | Gönderilen | Beklenen | Sonuç | Durum |
|------|---------|-----------|----------|-------|-------|
| T1 | Hareket algılama (PIR) | hareket=1 (mod: mesai_disi) | orta seviye olay | orta - "Hareket algılandı · mesai dışı" | BAŞARILI |
| T2 | Duman/gaz eşik aşımı (MQ-2) | normal → duman=2500 | yüksek seviye uyarı | yuksek - eşik aşıldı | BAŞARILI |
| T2b | Duman normal (MQ-2) | duman=400 | alarm oluşmamalı | yeni olay yok | BAŞARILI |
| T3 | Alev algılama (KY-026) | alev 0 → 1 | kritik olay | kritik - "ALEV ALGILANDI" (T2'den 1,5 sn sonra geldiği için ek olarak yangin_teyit oluştu) | BAŞARILI |
| T4 | MQTT mesaj iletimi | - | mesaj broker→backend | T1-T3 kanıtlıyor | BAŞARILI |
| T5 | Web arayüzü / API | - | API yanıt veriyor, backend broker'a bağlı | /api/saglik OK, mqtt=bagli | BAŞARILI |
| T6 | Bildirim (e-posta) | alev=1, hareket=1, duman=2500, alev 0→1 (iki kez) | kritik/yüksekte mail, orta/bilgide yok, bekleme süresinde tekrar yok | 8/8 kontrol geçti (SMTP taklit) | BAŞARILI |
| T7 | LWT ile çevrimdışı ve geri gelme | online → socket kapatma (DISCONNECT yok) → yeniden bağlanma | /api/dugumler'de çevrimdışı, sonra çevrimiçi | LWT 0,1 sn'de yansıdı, geri bağlanınca anında çevrimiçi | BAŞARILI |
| T8 | Histerezis (alarm fırtınası önleme) | duman 2100, 2500, 2900, 2300, 1900 → 1700 → 1500; alev 1, 1 → 0 | tek yüksek olay, ölü bantta olay yok, 1600 altında tek bilgi; alev sürerken olay yok, sönünce tek bilgi | 5/5 adım beklenen olay sayısıyla | BAŞARILI |
| T9 | Olay yaşam döngüsü (alarm onaylama) — 15 Ekim 2026, kimlik doğrulamayla uyarlandı | hareket=1 → operatör token'ıyla PATCH goruldu (gövdede sahte onaylayan) → PATCH cozuldu → geri/aynı geçiş, hatalı gövdeler | durum=yeni; ileri geçişler 200; atlanan adım zamanı dolu; kim/onaylayan = token sahibi, gövdedeki onaylayan yok sayılır; geri 409; olmayan id 404; geçersiz durum ve 301 karakter not 422; WS olay_guncelleme; istatistik değer döner | 13/13 kontrol geçti | BAŞARILI |
| T10 | Yangın teyidi (korelasyon) — 15 Ekim 2026 | duman 2500 → 2 sn → alev=1; yangın sürerken duman 2900, alev 1→0→1; normale dönüş → yeniden yangın; ters sıra (alev → 2 sn → duman); kural fonksiyonu birim testi | tek yangin_teyit (kritik), iliskili = [duman, alev]; sürerken yeni teyit yok; normalden sonra yeni teyit; ters sırada teyit; pencere dışında (11 sn) teyit yok; mail konusu "YANGIN TEYİTLİ" | 12/12 kontrol geçti | BAŞARILI |
| T11 | Güvenlik modu ve zamana bağlı hareket kuralı — 15 Ekim 2026 | PUT mesai / mesai_disi / gece + her birinde hareket=1; PUT "tatil" ve boş gövde; hareket_seviyesi("otomatik", t) birim testi | mesai → bilgi (otomatik çözülmüş), mesai_disi → orta, gece → yuksek; WS "mod" mesajı; geçersiz → 422; hafta içi 10:00 bilgi, 20:00 orta, 02:00 yüksek, cumartesi 11:00 orta | 10/10 kontrol geçti (saat eşlemesi 9/9 vaka) | BAŞARILI |
| T12 | Kimlik doğrulama ve yetkilendirme — 15 Ekim 2026 | token'sız / sahte imzalı / süresi dolmuş istek; yanlış parola, olmayan kullanıcı, pasif kullanıcı; 6 hatalı giriş; operatör ve admin ile PUT mod, /api/kullanicilar; admin kendini pasif yapma; operatör PATCH durum; WS token'sız / bozuk / geçerli | 401 (genel mesaj); 429 + Retry-After; operatör 403, admin 200 + degistiren; 409; kim = operatörün adı; WS 4401; /api/saglik 200; hiçbir yanıtta parola özeti yok | 18/18 kontrol geçti | BAŞARILI |
| T13 | Güç ve bağlantı (gerçek donanım) — 23 Kasım 2026 | sensörler VBUS 5 V'tan; MQ-2 AO 2x10k, alev DO 10k+20k gerilim bölücüyle ESP32-S2'ye | Wi-Fi + MQTT bağlantısı, 3 sn yayın aralığı | Wi-Fi ve MQTT bağlandı (192.168.1.9:1883, LWT + online), duman → hareket → alev 3 sn'de bir | BAŞARILI |
| T14 | Hareket algılama (PIR, gerçek donanım) — 23 Kasım 2026 | sensörün önü kapatıldı, sonra önünde el sallandı | kapalıyken olay yok, el sallanınca hareket olayı | kapalıyken 60 sn+ olay yok (17:44:49 → 17:46:18 arası hareket olayı yok); el sallanınca "Hareket algılandı" | BAŞARILI |
| T15 | Alev algılama (KY-026, gerçek donanım) — 23 Kasım 2026 | çakmak, 20-30 cm mesafe | kritik olay | #2382 kritik - "ALEV ALGILANDI" (17:48:56); çakmak çekilince #2393 bilgi - "Alev söndü" | BAŞARILI |
| T16 | Duman/gaz eşik aşımı (MQ-2, gerçek donanım) — 23 Kasım 2026 | ısınma sonrası temiz hava → bütan gazı | temizde alarm yok, gazda 1800 eşiği aşılınca yüksek uyarı | temizde ham ~300; gazda 2831 → #2425 yüksek - "Duman/gaz eşiği aşıldı" (17:51:04); 1292'ye inince #2432 bilgi - "normale döndü" | BAŞARILI |
| T17 | Hareket olay kenarı ve bekleme — 23 Kasım 2026 | hareket 0 → 1; 5 kez 1 → 1; 5 sn sonra 0 → 1; 30 sn sonra 0 → 1; `hareket_gecisi` birim testi | yalnızca 0 → 1'de olay, sürerken olay yok, düğüm başına 30 sn içinde yeni olay yok, seviye moda göre | 6/6 kontrol geçti (orta, tek olay; bekleme içinde 0, sonra 1 olay; birim testi 10/10 adım) | BAŞARILI |
| T18 | Çevrimdışı toleransı — 23 Kasım 2026 | LWT → ~1 sn sonra online; LWT → geri gelmez | 10 sn içinde geri gelirse olay yok; gelmezse süre dolunca tek uyari | 4/4 kontrol geçti (kısa kopmada 12 sn olay yok; gerçek kopmada 10,3 sn'de tek olay) | BAŞARILI |
| T19 | Ölçeklenebilirlik (yük testi) — 2 Aralık 2026 | 10/50/100/200 sanal düğüm (3 sn), 50 düğümde alarmlı ve yayın aralığı 3 → 0,5 sn stres; 31 çalıştırma, her biri 120 sn ölçüm | gecikme, kayıp ve kaynak kullanımı ölçülür; zorlanma noktası bulunur | 50 düğüm: medyan 25 ms, p95 480 ms, kayıp 0 (3/3). 100 düğüm: 3 tekrarın 1'inde doygunluk (%19 kayıp). 200 düğüm: %45–48 kayıp. Kayıpsız ve p95 < 1 sn kalan en yüksek yük ~70 mesaj/sn | ÖLÇÜLDÜ (sınır bulundu) |
| T20 | Cihaz sağlığı — 2 Aralık 2026 | .../saglik mesajı (geçerli, bozuk, sözleşme dışı alanlı), 10 ölçüm, LWT kopması, zayıf sinyal dizileri | kayıt + REST + WS "saglik"; ssid/parola saklanmaz; kopma sayısı +1; 180 sn zayıf sinyalde tek uyari, 1 saat içinde tekrar yok | 17/17 kontrol geçti | BAŞARILI |
| T21 | Güvenlik — 12 Aralık 2026 | TLS (doğru/yanlış CA ve ad, şifresiz istemci), ağdan 1883, anonim / yanlış parola / eski hesap, dugum1 hesabıyla başka konuya yayın, abonelik, LWT ve istemci kimliği; HTTPS, başlıklar, CORS/Origin, çerez, çıkış; 8883 trafik kaydı | yalnızca doğrulanmış TLS; ACL dışı yayın PUBACK 135; trafikte parola ve konu yok; token JavaScript'e görünmez; yabancı kaynak 403/4401 | 32/32 kontrol geçti | BAŞARILI |
| T22 | Ağ nöbetçisi olayları — 13 Aralık 2026 (simüle) | `test_ag` hesabıyla TLS 8883 üzerinden yeni cihaz, ARP zehirleme (ağ geçidinin MAC'i değişti), ağ taraması (40 hedef); geçersiz yükler; nöbetçinin uydurduğu `hareket` konusu; ACL dışı yayınlar; envanter | orta/kritik/yüksek + kural + ATT&CK T1200/T1557.002/T1018; MAC'ler maskeli; geçersiz yük olay üretmez; ACL PUBACK 135; `/api/ag` maskeli, oturumsuz 401 | 11/11 kontrol geçti | BAŞARILI |
| T23 | Fiziksel sızma korelasyonu — 13 Aralık 2026 (simüle) | `test_dugum` hareketi + `test_ag` yeni cihaz, iki sırada (2 sn arayla); sonra ikinci yeni cihaz | her sırada tek kritik `fiziksel_sizma`, ATT&CK T1200, `iliskili` = iki olay; mesai dışı modda `korelasyon_mesai_disi` vurgusu; eşleşmiş hareket ikinci kez kullanılmaz | 7/7 kontrol geçti; uçtan uca (MQTT yayını → korelasyon → WebSocket) 72 ve 56 ms | BAŞARILI |
| T24 | Mesaj imzası ve tekrar oynatma — 17 Aralık 2026 (ilk: 14 Aralık) | birim: doğru/değiştirilmiş/başka konu/başka anahtar/imzasız/sayaçsız/eski zaman/LWT/DUP/zorunlu değil; canlı (`test_dugum`): imzalı ölçüm, imzasız ve yanlış anahtarlı değer, aynı mesajın tekrarı, 3 imzasız mesaj seli, kalıcı sayaç, operatör/admin sayaç sıfırlama | imzalı kabul; imzasız → `imza_yok`, yanlış → `imza_gecersiz` (yüksek, T1692.002; 19.12'ye kadar T0856), tekrar → `tekrar_oynatma` (yüksek, T1692.002; 19.12'ye kadar T0830); reddedilen değer kurala ve geçmişe girmez; selde 30 sn'de tek olay, retler sayılır; sıfırlama yalnızca admin | 24/24 kontrol geçti (19.12 15:17 tam çalıştırmada da 24/24) | BAŞARILI |
| T25 | Fiziksel tutarlılık (şüpheli veri) — 17 Aralık 2026, düşüş eşiği 3000 (ilk: 14 Aralık, 1650) | gerçek veri (60 dk temiz hava 1192 + bütan testi 752 + 15.12 çakmak testi 525 + 17.12 çakmak testi 184 okuma); 5000, −1, "abc", NaN, hareket=2; 3300 → 120 (−3180) düşüş; **gerçek 3098 → 1112 (−1986, 15.12'de eski eşikte yanlış pozitif)** ve **3716 → 1380 (−2336, 17.12, en büyük gerçek düşüş)**; gerçek 3087 → 1500; sınır −3000 / −3001; 242 → 3087 artış, 20 sn aralı düşüş; 21 örnek donma, 4095 doyma | gerçek veride şüpheli 0; 3098 → 1112 ve 3716 → 1380 şüpheli DEĞİL; −3000 tutarlı, −3001 şüpheli; aralık dışı/olanaksız düşüş/donma → `supheli_veri` (orta, T1692.002; 19.12'ye kadar T0856); alarm bastırılmaz (eşik ve normale dönüş olayları da oluşur) | 20/20 kontrol geçti (17.12 20:27; önce 18/18) | BAŞARILI |
| T26 | Saldırı demosu uçtan uca — 17 Aralık 2026 (ilk: 14 Aralık) | `scripts/saldiri_demo.py`: dış adresler (8.8.8.8, test.mosquitto.org, 192.168.1.1); (a) imzasız duman=0, (b) yanlış anahtar, (c) tekrar oynatma, (d1) 3300 → 120, (d2) 5000 | dış adres reddedilir; her senaryoda beklenen olay < 1 sn | 8/8 kontrol; panele (WS) tepki: a 12, b 8, c 9, d1 22, d2 6 ms (14 Aralık: 22, 10, 12, 18, 36 ms) | BAŞARILI |
| T27 | Ağ Tanıklığı: rf mesajı — 19 Aralık 2026 | birim: rf imzası (kabul, tekrar, değiştirilmiş skor, imzasız), `ayikla` (aralık dışı / NaN skor, bool hareket, bilinmeyen kalibrasyon, kalibrasyon sürerken hareket=1 → 0), abonelik ve ACL; canlı: `test_dugum` imzalı ve imzasız `.../rf` | imzalı rf kabul, `/api/tanik` ve WS "tanik" güncel; tekrar/değiştirilmiş/imzasız reddedilir | 11/11 kontrol | BAŞARILI |
| T28 | PIR uyuşmazlığı + tırmanma — 19 Aralık 2026 (simüle) | RF kaliteli ve sessizken PIR 0 → 1; tek ve 10 dk içinde 3 kez | tek → bilgi kaydı `pir_uyusmazligi`, hareket olayı `tanik=uyusmazlik`; 3. → `hayalet_hareket` (orta, T0832); alarm bastırılmaz | 12/12 kontrol | BAŞARILI |
| T29 | RF uyuşmazlığı + tırmanma — 19 Aralık 2026 (simüle) | RF ≥ 5 sn belirgin hareket, PIR hep 0; tek ve 3 koşu; PIR'ın gördüğü koşu | tek → bilgi `rf_uyusmazligi`; 3. → `sensor_korleme` (orta, T0815); PIR görünce uyuşmazlık yok; yüksek eşikte (0,82) belirgin sınırı < 1 | 9/9 kontrol (19.12 17:40; önce 8/8) | BAŞARILI |
| T30 | Tanık zayıf / kanıt yok / doğrulandı — 19 Aralık 2026 (simüle) | RF kesik, kalibrasyon sürüyor/geçersiz, örnek az, bağlantı yeni, seyrek RF, RF hareketli PIR kenarı | zayıf tanıkta karar `tanik_zayif` (asla "hareket yok" / uyuşmazlık denmez), RF yokken `kanit_yok`, RF hareketinde `tanik=dogrulandi` | 16/16 kontrol | BAŞARILI |
| T31 | Eski firmware uyumluluğu — 19 Aralık 2026 | rf yayınlamayan düğümde PIR 0 → 1 | tanık kuralı sessiz, olayda `tanik` NULL, uyuşmazlık olayı yok | 7/7 kontrol | BAŞARILI |
| T32 | Fiziksel sızma şüphesi — 19 Aralık 2026 (birim + canlı, `test_ag` TLS) | uyuşmazlık + yeni cihaz, iki sıra (119 sn eşleşir, pencere dışı eşleşmez); gece ve mesai saati; canlı: mod mesai_disi, RF uyuşmazlığı + `test_ag` yeni cihaz | gece/mesai dışı `sizma_supheli` (kritik, `korelasyon_tanik`, T1200, "kesin teşhis değil", 2 ilişkili olay); mesai saatinde üretilmez | 7/7 kontrol | BAŞARILI |
| T33 | İmzalı tanık kalitesi — 19 Aralık 2026 | `gecerli_ornek`/`beklenen_ornek`/`rssi_medyan`/`kalibrasyon_id`/`yontem`; değiştirilmiş kalite alanı, eksik alan, az örnek, zayıf sinyal, bilinmeyen yöntem | kalite alanı değişirse imza reddi; geçersiz örnek nedeniyle işaretlenir ve karar `tanik_zayif`; `/api/tanik` kalite özeti; sahte üreteç kimliği ve körleme demo aralığı | 18/18 kontrol (19.12 23:40; önce 16/16) | BAŞARILI |

## Notlar
- **19 Aralık 2026, 23:30 — demo provasında bulunan iki kusur:** (1) `sahte_veri.py` kalibrasyon
  kimliğini `"5a{dugum[-1]}0-1".format(...)` ile üretiyordu; `str.format` negatif indeksi
  desteklemediği için her RF yayını `TypeError` veriyordu (sahte düğümlerin RF iş parçacığı ve
  `senaryo.py hayalet/korleme`). Testler RF mesajını kendi yardımcı fonksiyonuyla ürettiği için
  yakalanmamıştı. (2) Belirgin RF kuralı değişince (`eşik + 0,3 × (1 − eşik)`, eşik 0,30 → 0,51)
  körleme demosunun 0,45–0,85 rastgele skoru bazen sınırın altında kalıyor, uyarıya tırmanmıyordu;
  demo artık sınırın üstünde skor üretir. Prova: `hayalet dugum2` → 3 bilgi + `hayalet_hareket`
  (orta, T0832); `korleme dugum3` → `sensor_korleme` (orta, T0815). İkisi için T33'e regresyon
  kontrolü eklendi; T27–T33 7/7.
- **19 Aralık 2026, 17:24–18:30 — kurulum gözlemleri (ölçüm değil):** ikinci 5 yürüyüş denemesinin
  hepsi "kanıt yok" çıktı. Nedenler kurulumdaydı, yazılımda değil: (1) HC-SR501'in tutma süresi
  uzundu, PIR denemeler arasında ve oda boşken de HIGH kalıyordu; kalibrasyon 9 "geçersiz" oldu
  (120 sn'de 12 temiz pencere, 109'u PIR yüzünden atlandı). Kart burada doğru davrandı. Tx ve Sx
  vidaları saat yönünün tersine çevrildikten sonra PIR açılıştaki ~30 sn'lik ısınmanın ardından
  LOW'a düştü ve boş odada 85 sn tetiklenmedi. (2) Yürüme yolu kart–telefon hattını kesmiyordu
  (deneme medyanı 0,65, ön kayıt 0,64). Telefon yol hattı dik kesecek biçimde konunca geçişlerde
  skor 0,79–0,88'e, boşta ~0,59'a indi. (3) Odada oturarak yapılan kalibrasyonlarda eşik 0,90–0,93,
  odadan çıkılarak yapılanda 0,82 çıktı. Bu kurallar `docs/TANIK_OLCUM_REHBERI.md` başına eklendi;
  denemeler `results/tanik_arsiv/20261219-1727_kurulum/` altında.
- **19 Aralık 2026, 17:10–17:40 — ilk gerçek kart denemelerinde bulunan iki kusur:** (1) RF
  uyuşmazlığının "belirgin" koşulu `skor ≥ 1,3 × eşik`, skor 0–1 aralığında olduğu için eşik > 0,77
  iken hiç sağlanamıyordu (kalibrasyon eşiği 0,82 → sınır 1,07; körleme tespit edilemezdi).
  Yeni kural `skor ≥ eşik + KORLEME_SKOR_PAY (0,3) × (1 − eşik)` (0,82 → 0,874). (2) Ölçüm aracı
  BAŞLA öncesi bağlamı kaydetmediğinden yeniden oynatma sahte "tanık zayıf" üretiyordu; 8 sn ön
  kayıt eklendi, hatalı 5 deneme `results/tanik_arsiv/` altına alındı. T27–T33: 11, 12, 9, 16, 7,
  7, 16 kontrol, hepsi BAŞARILI.
- **19 Aralık 2026, 15:34–15:43 — firmware 1.5.0 gerçek karta yüklendi (COM8):** ilk yüklemede
  sensör mesajları ve imzalar çalıştı ama RF tanığı hiç başlamadı (seri çıktı "CSI yok", 0 rf
  mesajı). Neden: `rfBaslat()` `csiAcik = true` yaptıktan sonra eski ping oturumunu kapatmak için
  `rfDurdur()` çağırıyor, o da `csiAcik`'i false yapıyordu. Sıra düzeltildi ve yeniden yüklendi:
  "CSI açık (ESP_OK)", 20 ms ping, kalibrasyon 30 sn'de bitti (eşik 0,563, PIR yüzünden atlanan
  pencere 0), örnek ~52/50, RSSI −32…−35 dBm; backend rf imzalarını kabul ediyor, kalite "iyi";
  duman/hareket/alev/sağlık mesajları bozulmadı. Ayrıca backend dugum1'in tüm mesajlarını
  `tekrar_oynatma` ile reddediyordu: 18.12 17:31'de bir betik dugum1 adına saat tabanlı sayaçla
  yayın yapmıştı. Yönetici sayaç sıfırlamasıyla (`DELETE /api/butunluk/dugum1/sayac`) giderildi;
  sıfırlamadan önce kaydedilmiş LWT'nin tek reddi beklenen yan etkidir.
- **20 Aralık 2026, 15:40–15:44 — firmware 1.5.1 kartta (dugum1, 45 cm kurulum):** yükleme
  (yalnız uygulama bölümü, `esptool --before no_reset`; ilk deneme USB kopmasıyla %76'da kesildi,
  MQ-2 beslemesi çıkarılıp yinelendi, hash doğrulandı). İlk açılış: NVS'de kayıt yok → 30 sn
  kalibrasyon `d4111179`, ham medyan 0,0742, MAD 0,0050 → skor eşiği 0,671 (PIR yüzünden 14
  pencere atlandı), NVS'ye kaydedildi; imza sayacı korundu (46000'dan devam). RST sonrası:
  kalibrasyon yapılmadı, "kayıtlı d4111179" yüklendi, 10 sn ısınma + 10 ardışık sakin pencereyle
  30 sn'de "ortama uygun"; `/api/tanik` kaynak `kayitli`, uyum `uygun`, kalite iyi. Sakin hatta skor
  0,50–0,57 (eşiğe pay ~0,1).
- **20 Aralık 2026, ~15:10–15:35 — tam çalıştırma (T1–T37, dal `kalici-kalibrasyon`, firmware
  1.5.1 kalıcı kalibrasyon):** 33/33 BAŞARILI (T27–T33: 11, 12, 9, 16, 7, 7, 18; yeni T34–T37: 12,
  10, 5, 8 kontrol). Sahte üreteç kapalı; gerçek kart (henüz 1.5.0) bağlıydı, testler yalnızca
  `test_dugum` ve `test_ag` adına yayın yaptı. Firmware 1.5.1 derlendi (uyarısız), karta yüklenmedi.
- **20 Aralık 2026, 00:00–00:12 — tam çalıştırma (T1–T33, dal `ag-tanikligi`, sahte üreteç
  RF ve körleme demosu düzeltmeleri sonrası):** 29/29 BAŞARILI (T21 32/32, T24 24/24, T25 20/20,
  T26 8/8, T27–T33: 11, 12, 9, 16, 7, 7, 18 kontrol). Sahte üreteç kapalı; gerçek kart (1.5.0)
  bağlıydı, testler yalnızca `test_dugum` ve `test_ag` adına yayın yaptı.
- **19 Aralık 2026, 15:17–15:27 — tam çalıştırma (T1–T33, dal `ag-tanikligi`, karar modeli +
  imzalı kalite + ATT&CK v19 sonrası):** 29/29 BAŞARILI (T21 32/32, T24 24/24, T25 20/20, T26 8/8,
  T27–T33: 11, 12, 8, 16, 7, 7, 16 kontrol). Sahte üreteç kapalı, gerçek kart deneme
  firmware'indeydi (dugum1 adına yayın yapılmadı).
- **19 Aralık 2026, 01:02 — tam çalıştırma (T1–T31, Ağ Tanıklığı dalı `ag-tanikligi`):** tümü
  BAŞARILI. İlk çalıştırmada T6 başarısız oldu: testin sahte `olay_ekle`'si yeni `tanik`
  argümanını tanımıyordu; backend tanık değerini yalnızca dolu olduğunda geçirecek biçimde
  düzeltildi (eski çağrılar aynen çalışır). Panel testleri (`scripts/test_arayuz.py`) A1–A10
  13/13 (A8 açık kritik alarm olmadığı için atlandı). Gerçek kartta Ağ Tanıklığı ölçümleri:
  `results/tanik_olcum.md` (kullanıcı denemeleri bekleniyor).
- **17 Aralık 2026, 20:16–20:26 — gerçek kartla çakmak gazı denemesi (eşik 3000) ve T24–T26
  (20:27):** `dugum1` (firmware 1.4.0, TLS, telefon erişim noktası), üç deneme, 184 okuma, tepe
  3794. En büyük tek örnek düşüşü **3716 → 1380 (−2336)**: 15.12'deki −1986'yı geçen yeni gerçek
  rekor; en hızlı oransal düşüş %68 (2552 → 805). **Şüpheli veri olayı 0**; eski 1650 eşiği 3
  yanlış pozitif verirdi. Kart deneme boyunca kopmadı, imza reddi yok. "En büyük düşüş × 1,5"
  kuralı artık 3550 verirdi (demo d1 −3180 şüpheli sayılmazdı); eşik **3000'de tutuldu**:
  gerekçe oransal üst sınır (%68 × 4095 ≈ 2800 < 3000), pay 1,28. Ayrıntı:
  `results/tutarlilik_esikleri.md`. T25'e 17.12 verisi ve 3716 → 1380 "şüpheli değil" vakası
  eklendi: T24 24/24, **T25 20/20**, T26 8/8 (tepki 15–28 ms; canlı sistemde, kart bağlıyken;
  test yayınları `test_dugum` ile, kartın sayacı etkilenmedi).
- **17 Aralık 2026, 20:02 — T24–T26 (`python scripts/test_butunluk.py`), düşüş eşiği
  1650 → 3000 sonrası:** 3/3 başarılı (24/24, 18/18, 8/8). Neden: 15.12.2026 gecesi gerçek
  kartla çakmak gazı testinde duman tek örnekte 3098 → 1112 (−1986) düştü ve eski eşik bunu
  "şüpheli veri" saydı (yanlış pozitif; gaz gerçekti). Eşik aynı yöntemle (en büyük gerçek
  düşüş × 1,5) yeniden türetildi: `results/tutarlilik_esikleri.md`. T25'e bu düşüş "şüpheli
  DEĞİL" vakası, üçüncü gerçek veri kümesi ve eşik sınırı vakası eklendi; demo d1 (−3180)
  yine şüpheli. Ortam: yerel broker + backend (sahte üreteç ve nöbetçi kapalı, gerçek kart
  bağlı değil). Bu oturumda bulunan test hatası: betik 30 sn içinde art arda iki kez
  çalıştırılınca ikincide T25'in iki canlı kontrolü düşüyordu (16/18). Backend aynı tür
  güvenlik olayını 30 sn'de bir yazar (sel koruması, bellekte tutulur); test ve demo bekleme
  süresini yalnızca veritabanındaki olaylardan hesaplıyordu, önceki çalıştırmanın temizliği de
  o olayları sildiği için beklemiyordu. **Düzeltme (20:08):** `/api/butunluk` yanıtına düğüm
  başına `son_olay` (tür → bellekteki son olay zamanı) eklendi; `saldiri_demo.py` ve
  `test_butunluk.py` bekleme süresini bundan da hesaplıyor. Doğrulama: hiç beklemeden art arda
  iki çalıştırma, ikisi de 3/3 (ikincisi başta kalan 28 sn'yi kendisi bekledi).
- **14 Aralık 2026, tam çalıştırma (T1–T12, T17–T18, T20–T26):** 22/22 başarılı. Birim:
  `python scripts/test_ag.py` 30/30. Test yayınları artık firmware 1.4.0 gibi imzalı
  (`ortak.imzali`). İlk çalıştırmada **T6 düştü**: test, MQTT işleyicisini süreç içinde
  imzasız mesajla çağırıyordu; yeni katman bunu doğru biçimde reddetti (ve yüksek seviyeli
  bütünlük olayı e-posta yolunu tetikledi). Test imzalı mesaja geçirildi; tekrarında 22/22.
  Veritabanı yedeği: `backend/yedekler/kampus_20261214_once_imza.db`. T19 (yük testi) bu
  oturumda yeniden çalıştırılmadı; `yuk_testi.py` artık çalıştırmaya özel anahtarla imzalı yayınlar.
- **13 Aralık 2026, tam çalıştırma (T1-T23):** hepsi başarılı. Birim testleri:
  `python scripts/test_ag.py` 28/28 (tespit mantığı, korelasyon, ATT&CK, maskeleme, e-posta,
  scapy ile bellekte oluşturulan ARP/DHCP paketlerinin çözümü; hiç paket gönderilmez).
  T21'in "CA'yı tanımayan istemci" kontrolü ilk çalıştırmada düştü: proje CA'sı tarayıcı için
  Windows güven deposuna eklendiğinden `ssl.create_default_context()` onu tanıyordu (test
  kusuru, güvenlik açığı değil). Kontrol güven deposu boş bir bağlamla yapılacak şekilde
  düzeltildi; tekrarında 32/32.
- T22/T23 gerçek ARP zehirleme ya da tarama yapmaz; olaylar nöbetçinin yayınlayacağı
  biçimde MQTT'ye simüle edilir. `test_ag` mail üretmez ve korelasyonu yalnızca `test_dugum`
  ile eşleşir. Backend bekleyen olayları 120 sn tuttuğundan T23, önceki test olaylarının
  penceresini bekler (art arda çalıştırmada ~2 dk).
- Gerçek ağ denemesi: aşağıda "Ağ nöbetçisi — gerçek deneme".
- Testler test_dugum düğümü ile yapıldı; çalışma sonunda bu düğümün kayıtları
  silindi (olaylar: 8, sensor_gecmis: 20). Gerçek veri kirlenmedi.
- Olay id'leri artarak oluştu (#6 → #8): gerçekten yeni olay üretildiği doğrulandı.
- Histerezis durumu backend belleğinde tutulduğu için script başta test_dugum'u
  normale çeker (duman=400, alev=0). Aynı backend açıkken art arda iki kez
  çalıştırıldığında da T1-T8 başarılı oldu (14:31 ve 14:33 çalıştırmaları).
- Çalışma sırası T1, T2, T3, T8, T2b, T4-T7'dir: T8, T2/T3'ün açtığı alarmları
  kapatır; T2b (duman=400) normal durumda alarm üretmediğini doğrular.
- T2b: normal değerde yeni olay oluşmadığı doğrulandı (yanlış alarm üretilmiyor).
- T3 sırasında test_dugum için e-posta gönderilmedi (test_dugum bildirimden hariç).
- T6: gerçek mail gönderilmedi; SMTP gönderim fonksiyonu taklit edildi (mock),
  MQTT mesaj işleyicisi süreç içinde sahte DB ile çağrıldı. Doğrulananlar:
  - kritik (alev) olayında mail gönderiliyor, konu "[KRİTİK] Alev algılandı — ..."
  - SMTP 500 ms sürse de MQTT işleyicisi beklemiyor (~1 ms, gönderim ayrı thread'de)
  - orta (hareket) olayında mail gönderilmiyor
  - yüksek (duman eşik aşımı) olayında mail gönderiliyor
  - BILDIRIM_BEKLEME_SN (300 sn) içinde aynı düğüm/sensör/seviye için ikinci mail engelleniyor
  - süre dolunca yeni mail gidiyor ve bastırılan olay "+1 benzer olay" olarak yazılıyor
  - "alev söndü" (bilgi) olayında mail gönderilmiyor
  - Histerezis nedeniyle her yeni alev olayı için önce alev=0 gönderilir.
  - T6 broker/backend gerektirmez.
- T7: sahte üretecin kopma fonksiyonu kullanıldı (scripts/sahte_veri.py:
  istemci_olustur + baglantiyi_kopar). test_dugum için LWT'li client bağlandı →
  socket DISCONNECT gönderilmeden kapatıldı → broker LWT'yi yayınladı →
  /api/dugumler 0,1 sn içinde cevrimici=false, son_durum=offline gösterdi →
  yeni client "online" yayınlayınca tekrar cevrimici=true. Rastgele 3-5 dk'lık
  kopmayı beklememek için kopma hemen tetiklendi.
- T8 ek doğrulama: `python scripts/senaryo.py yangin test_dugum` (90 sn, 80 ölçüm)
  tam 4 olay üretti: yüksek (duman 1875), kritik (alev), bilgi (duman normale
  döndü, 1500), bilgi (alev söndü). Histerezisten önce aynı senaryo 1 kritik +
  24 yüksek olay üretiyordu. Ölçümlerin hepsi sensor_gecmis'e yazıldı.
- Gerçek SMTP gönderimi scripts/eposta_test.py ile ayrıca doğrulandı (12 Ekim 2026,
  Gmail SMTP SSL 465).
- T9 (15 Ekim 2026, 12:51): test_dugum'a hareket=1 gönderildi, #394 orta olay
  `durum=yeni`, `onaylayan=null` geldi. Doğrulananlar:
  - PATCH goruldu (operatör + not) → 200, `goruldu_zaman` dolu, `mudahale_zaman` boş
  - açık bir WebSocket istemcisine `{"tip": "olay_guncelleme"}` mesajı geldi (durum=goruldu)
  - PATCH cozuldu → 200; atlanan `mudahale_zaman` = `cozuldu_zaman`
  - olay_adimlari: [goruldu (T9 Operatör, "Kamera kontrol ediliyor"), cozuldu (T9 Operatör)]
  - cozuldu → goruldu: 409 (`mevcut=cozuldu`); cozuldu → cozuldu: 409
  - olmayan id: 404; durum=xyz, durum=yeni, boş onaylayan, 41 karakter onaylayan,
    301 karakter not: hepsi 422
  - `?durum=acik` listesinde çözülen olay ve çözülmüş kayıt yok
  - T8'in ürettiği 3 bilgi olayı oluşurken `cozuldu` / `onaylayan=sistem`
  - /api/istatistik/mudahale → `{acik_sayisi: 4, ort_gorulme_sn: 2.1, ort_cozum_sn: 2.1,
    cozulen_sayisi: 1}` (açık 4: T1, T2, T3 ve T8'in çözülmemiş alarmları)
  - Temizlik: olaylar 9, olay_adimlari 2, sensor_gecmis 21 kayıt silindi.
- T10 (15 Ekim 2026, 13:55): korelasyon penceresi 10 sn (varsayılan).
  - duman 2500 (#500, yuksek) → 2 sn → alev=1 (#501, kritik) → #502 yangin_teyit,
    kritik, `kural=korelasyon`, `durum=yeni`, `iliskili=[500, 501]`;
    `GET /api/olaylar/502` iliskili alanını liste olarak döndürdü. Orijinal duman ve
    alev olayları `kural=histerezis` ile korundu.
  - Yangın sürerken (duman alarmda) duman 2900, alev 1 → 0 → 1: yalnızca alev bilgi +
    alev kritik oluştu, yeni teyit yok (düğüm kilitli).
  - normale dönüş (duman 400, alev 0) → duman 2500 → 1 sn → alev=1: yeni teyit.
  - Ters sıra: alev=1 (#512) → 2 sn → duman 2500 (#513) → teyit, `iliskili=[512, 513]`.
  - Pencere dışı durum, canlı testte pencereyi düşürmek yerine saf `korelasyon()`
    fonksiyonuyla denendi: 11 sn fark → teyit yok; tam 10 sn → teyit; kilitliyken
    alevin söndüp yanması → teyit yok; ikisi de normale dönünce → yeni teyit.
  - `bildirim.mail_olustur` teyit olayı için konu
    "[KRİTİK] YANGIN TEYİTLİ — dugum1 (Ana Bina · A Kanadı)" ve "İlişkili: #412, #413"
    satırını üretti (gerçek mail gönderilmedi; test_dugum bildirimden hariç).
  - T6 yalnızca tekil olay bildirimini ölçtüğü için süreç içinde korelasyonu kapatır
    ve modu mesai_disi'ye sabitler; teyit maili burada doğrulanır.
- T11 (15 Ekim 2026, 13:55): açık bir WebSocket istemcisi varken PUT mesai → 200 ve
  `{"tip": "mod", "veri": {"mod": "mesai", ...}}` mesajı geldi. Her modda hareket=1:
  - mesai → bilgi, `durum=cozuldu`, `onaylayan=sistem`, `kural=mesai`, "Hareket algılandı · mesai saati"
  - mesai_disi → orta, `durum=yeni`, `kural=mesai_disi`
  - gece → yuksek, `kural=gece_modu`, "Hareket algılandı · gece modu"
  - GET → `{mod: gece, etkin_mod: gece}`; PUT "tatil" ve boş gövde → 422, mod değişmedi.
  - Otomatik mod, `hareket_seviyesi("otomatik", t)` ile (varsayılan saatler sabitlenerek)
    9 an için doğrulandı: hafta içi 10:00 mesai/bilgi, 20:00 mesai dışı/orta,
    02:00 gece/yüksek, cumartesi 11:00 mesai dışı/orta, cumartesi 02:00 gece,
    sınırlar 08:00 mesai, 18:00 mesai dışı, 23:00 gece, 06:00 mesai dışı.
  - Elle seçilen mod saatten bağımsız (mesai/mesai_disi/gece → bilgi/orta/yuksek).
  - Çalışma sonunda mod kullanıcının önceki değerine (otomatik) geri alındı.
  - Temizlik: olaylar 30, olay_adimlari 2, sensor_gecmis 42 kayıt silindi.
- T9 uyarlaması (15 Ekim 2026, kimlik doğrulama): `onaylayan` artık token'dan geldiği
  için "boş onaylayan" ve "41 karakter onaylayan → 422" kontrolleri, "gövdedeki
  onaylayan yok sayılıyor" kontrolüne dönüştü: gövdede "Sahte Kişi" gönderildi,
  `olay_adimlari.kim` ve `onaylayan` = geçici operatörün adı ("Test Operatör …").
  durum=xyz, durum=yeni ve 301 karakter not yine 422.
- T12 (15 Ekim 2026, 14:49): geçici kullanıcılar `t_admin_<6 hex>` / `t_op_<6 hex>`,
  parolalar `secrets.token_urlsafe` ile rastgele. Doğrulananlar:
  - `/api/saglik` token'sız 200; `/api/olaylar` token'sız 401 ("Giriş yapılmamış")
  - başka bir anahtarla imzalanmış ve rolü "admin" yazılmış token → 401
  - yanlış parola ve olmayan kullanıcı → ikisi de 401 ve aynı mesaj
    ("Kullanıcı adı veya parola hatalı")
  - ayrı, rastgele bir kullanıcı adıyla 5 hatalı deneme 401, 6. deneme 429,
    `Retry-After: 60` (test operatörü kilitlenmesin diye ayrı ad)
  - pasif yapılan kullanıcı doğru parolayla 401
  - operatör PUT mod → 403 ve mod değişmedi; admin PUT mod → 200,
    `degistiren` = admin adı; operatörün açık WS bağlantısına gelen `mod` mesajı
    da `degistiren` taşıdı
  - `/api/kullanicilar` operatör 403, admin 200; admin kendini pasif yapamaz 409;
    7 karakterlik parolayla kullanıcı ekleme 422
  - son aktif admin kuralı (operatöre düşürme ve pasif yapma → `son_admin`) geçici
    bir veritabanında birim testle (canlı DB'de başka admin olabileceği için)
  - operatör PATCH cozuldu (gövdede sahte onaylayan) → `olay_adimlari.kim` =
    operatörün adı
  - süresi dolmuş token **canlı backend'e karşı**: `.env`'deki `JWT_GIZLI_ANAHTAR`
    ile süreç içinde imzalanan geçerli token 200 aldı (anahtarın backend'le aynı
    olduğu kanıtı), aynı kullanıcı için `exp` 60 sn önce olan token 401
  - WS token'sız ve bozuk token → kapanış kodu 4401; geçerli token → bağlantı açık
  - testteki 87 API yanıt gövdesinin hiçbirinde `"parola_hash"`, `"tuz"` ya da
    geçici parolalar yok
  - Temizlik: olaylar 31, olay_adimlari 3, sensor_gecmis 43 kayıt; 2 geçici
    kullanıcı ve 3 giriş kaydı silindi; mod ve "değiştiren" kaydı eski haline döndü.
- Not (15 Ekim 2026, 14:35): ilk T1-T12 çalıştırmasında T8 ve T10 başarısız oldu.
  Neden kod değil ortamdı: backend yeniden başlatılırken eski `--reload`
  sürecinin yetim worker'ı açık kalmış, iki backend aynı MQTT client_id
  ("kampus-backend") ile broker'da birbirini düşürüyordu; bellekteki histerezis
  ve korelasyon durumu iki süreç arasında bölündü. Yetim süreç kapatılınca T1-T12
  iki ardışık çalıştırmada da başarılı oldu.
- Göç (15 Ekim 2026, kimlik doğrulama): backend açılışta `kullanicilar` ve
  `giris_kayitlari` tablolarını oluşturdu; mevcut olaylar değişmedi.
- Göç (15 Ekim 2026, akıllı kurallar): backend yeniden yüklenince olaylar tablosuna `kural` ve
  `iliskili` kolonları eklendi (ALTER TABLE, mevcut kayıtlar NULL), `ayarlar` tablosu
  oluşturuldu; mevcut olaylar değişmedi.
- Göç (15 Ekim 2026, 12:50): ilk açılışta olaylar tablosuna 6 kolon eklendi; mevcut
  4 orta (hareket) kayıt `cozuldu` / `sistem (göç)`, 3 uyari kayıt `cozuldu` /
  `sistem` oldu. Göç öncesi yedek: backend/yedekler/kampus_20261015_1238_goconcesi.db.
- T13-T16 (23 Kasım 2026, gerçek donanım): bağlantı şeması ve bölücü hesapları
  firmware/README.md ve RAPOR_VERILERI.md §10'da. Ölçümler (sensor_gecmis, dugum1):
  - MQ-2 temiz hava, ısınma sonrası: 17:40-17:48 arası 156 ölçümde 285-352,
    ortalama 312. Gaz verilince 3 sn'lik turlarda 276 → 383 → 438 → 397 → 319 →
    2831 → 3367 (tepe) → 2779 → 1854 → 2807 → 1722 → 1292. Histerezis sayesinde
    tek yüksek (2831) ve tek bilgi (1292 < 1600) olayı oluştu, aradaki
    dalgalanma yeni alarm üretmedi.
  - Alev: alev yokken DO sürekli HIGH (alev=0); çakmakla kritik olay (17:48:56),
    17:49:27'de "Alev söndü" (bilgi).
  - PIR: mesai saatinde hareket = bilgi seviyesi, otomatik çözülmüş olay
    (kural=mesai). Test süresince sensör çoğu 3 sn'lik turda
    hareket bildirdi (dakikada ~15-20 olay). Çözüm (23.11.2026, 18:17): hareket olayı
    artık yalnızca 0 → 1 geçişinde ve düğüm başına 30 sn beklemeyle (T17); sonraki
    5,5 dk'da kart 65 kez hareket=1 yayınladı, 2 hareket olayı oluştu.
  - Bağlantı: test süresince broker'da 27 kez "Cihaz çevrimdışı" (LWT) olayı
    görüldü; kart her seferinde 1-2 sn içinde yeniden bağlanıp `online` yayınladı
    (broker kaydı: "session taken over" / "connection closed by client"; kart yayın
    zaman aşımında bağlantıyı kendisi yeniliyor). Kopma anındaki yayınlar
    "YAYINLANAMADI" ile düşebiliyor.
    Çözüm (23.11.2026, 18:14): neden firmware'deki 2 sn'lik MQTT komut zaman aşımıydı
    (256dpi/MQTT, PUBACK bu sürede gelmezse bağlantıyı kapatır). 8 sn'ye çıkarıldı
    (QoS 1 aynı, Wi-Fi modem uykusu zaten kapalı: `WiFi.setSleep(false)`).
    Yeni firmware 18:14:21'de bağlandı; 18:14-18:21 arası ~7 dk'da 0 yeniden
    bağlanma, 387 yayının hiçbiri başarısız değil (seri kayıt + broker kaydı).
    `WIFI_DUSUK_GUC` gerekmedi. Ayrıca backend'e 10 sn çevrimdışı toleransı
    eklendi (T18): kısa kopmalar artık "Cihaz çevrimdışı" olayı üretmez.
- T17 (23 Kasım 2026, 18:22): mod mesai_disi. test_dugum'a 0 → 1 → tek orta olay;
  ardından 5 kez hareket=1 (hareket sürüyor) → olay yok; 5 sn sonra 0 → 1 (bekleme
  içinde) → olay yok; bekleme dolunca 0 → 1 → yeni olay. `hareket_gecisi` saf
  fonksiyonu 10 adımlık diziyle (sürme, bekleme içinde/sonunda geçiş, bekleme dolduktan
  sonra süren 1 → olay yok) ve başka düğümün beklemeden etkilenmediğiyle doğrulandı.
  Bekleme canlı backend'de geçerli olduğundan hareket gönderen tüm testler
  (T1, T9, T11, T12, T17) önce 0 gönderir, gerekirse 30 sn bekler (script ~1 dk uzadı).
  T6 süreç içi hareket durumunu da temiz başlatır.
- T18 (23 Kasım 2026, 18:22): tolerans 10 sn. a) LWT'li client socket'i DISCONNECT
  göndermeden kapattı → broker LWT yayınladı (panel çevrimdışı) → ~1 sn sonra yeniden
  bağlanıp online → 12 sn boyunca çevrimdışı olayı yok, panel çevrimiçi. b) aynı kopma,
  geri bağlanmadan: 5 sn'de olay yok, 10,3 sn'de tek "uyari - Cihaz çevrimdışı".
  T7 (LWT'nin panele 0,0 sn'de yansıması) değişmedi.
- T21 (12 Aralık 2026): ayrıntı ve sonuçlar docs/GUVENLIK.md §5. Aynı çalıştırmada T1-T12, T17,
  T18 ve T20 de yeni yapıda (TLS'li broker yapılandırması, düğüm hesapları, HTTPS) başarılı:
  17/17. Veritabanı kopyası kullanıldı, e-posta kapalı. Düzeltilen test kusuru: T21'in ilk
  sürümünde "reddedilen yayın ulaşmadı" kontrolü API 401 dönerken de geçiyordu; artık yanıt 200
  olmalı ve izinli yayının ulaştığı da aranıyor. `websockets.sync` istemcisi TLS'te ara sıra el
  sıkışmada kilitlendi (25 denemede 7); sunucu asyncio ve Node istemcileriyle 60/60 yanıt
  verdiği için sorun istemcideydi, testler asyncio istemcisine geçti.
- T19 (2 Aralık 2026, kod `dba79c1`): `scripts/yuk_testi.py`, yalıtılmış broker, backend ve
  veritabanı kopyasıyla, e-posta kapalı. Ham veriler ve grafikler `results/`, tablolar ve yorum
  RAPOR_VERILERI.md §12. Gerçek veritabanında yuk_ kaydı yok, dosyanın SHA-256 özeti değişmedi.
  İlk tam tur **geçersiz sayıldı**: test ortasında Windows'un arka plan kısması (EcoQoS) backend'in
  CPU süresini iki katına çıkardı (aynı yükte %19 → %37) ve bir bölümde bilgisayar başka işle
  meşguldü. Test süreçleri kısmadan muaf tutularak 31 çalıştırmanın tümü baştan ölçüldü.
- T20 (2 Aralık 2026): T1-T12, T17, T18 ve T20 tek çalıştırmada başarılı (16/16). Çalıştırma
  yalıtılmış ortamda yapıldı: geçici broker, geçici backend (port 8000) ve kampus.db'nin
  kopyası, e-posta kapalı; gerçek veritabanının özeti (SHA-256) önce ve sonra aynı.
  T13-T16 elle yapılan donanım testleridir, tekrarlanmadı. Zayıf sinyal süresi (180 sn) canlı
  beklenmedi: saf kural fonksiyonu ve saati taklit edilen süreç içi çağrıyla doğrulandı.
  Panel tarayıcıda sahte dugum2 ve dugum3 ile kontrol edildi (masaüstü ve 375 px, WebSocket
  güncellemesi, konsol hatası yok). Bu tarihte firmware 1.2.0 yalnızca derlenmişti (kart
  bağlı değildi). Güncel durum (12 Aralık 2026): kartta sağlık mesajlarını ve TLS'yi içeren
  firmware **1.3.0 yüklü ve doğrulandı**: 5 dk izlemede 310/310 yayın, 10 sağlık mesajı, kopma 0;
  sensörler takılıyken ikinci bir 5 dk izleme de yapıldı (GUVENLIK.md §5).

## Ağ nöbetçisi — gerçek deneme (13 Aralık 2026)

Gerçek deneme (13.12.2026, 14:00–14:12): laptop ve dugum1 (firmware 1.3.0) telefonun erişim
noktasında (`/28`), nöbetçi Npcap ile, yönetici yetkisi olmadan. 4 dk öğrenme: ağ geçidi ve
kart bilinen sayıldı (kart zaten bağlıydı; öğrenme süresinde ARP yayınlamadığı için Windows
komşu önbelleğinin o an erişilebilir kayıtları da alındı). Sonra PIR tetiklendi ve ikinci
telefon erişim noktasına bağlandı:

| An | Olay | Fark |
|---|---|---|
| 14:11:30.204 | PIR hareketi panelde (`dugum1/hareket`, mod elle "Mesai" → bilgi) | — |
| 14:11:43.962 | nöbetçi ikinci telefonun ilk paketini (DHCP, henüz IP yok) gördü → `yeni_cihaz` | +13,8 sn |
| 14:11:43.984 | yeni cihaz olayı panelde (orta, T1200) | +22 ms |
| 14:11:44.000 | **FİZİKSEL SIZMA** panelde (kritik, T1200, ilişkili [hareket, yeni cihaz]) | +38 ms |

Tespit süresi ilk paketten panele 22 ms (yeni cihaz) ve 38 ms (fiziksel sızma); telefonun
Wi-Fi'a katılması ile ilk DHCP paketi arasındaki süre telefona bağlıdır, ölçülmedi. Mod elle
"Mesai"de olduğu için bu denemede mesai dışı vurgusu yoktu (vurgu T23'te doğrulandı). Kritik
fiziksel sızma için "[KRİTİK] FİZİKSEL SIZMA — dugum1 (...)" e-postası alındı (kullanıcı teyidi).

**İkinci deneme: mesai dışı vurgusu** (14:14, mod "Otomatik" → pazar günü etkin mod `mesai_disi`).
İkinci telefonun uyarılmış kaydı silindi (bilinenlere dokunulmadı), telefonun Wi-Fi'ı kapatılıp açıldı:

| An | Olay | Fark |
|---|---|---|
| 14:14:12.266 | PIR hareketi panelde (orta, kural `mesai_disi`) | — |
| 14:14:38.537 | nöbetçi telefonu gördü → `yeni_cihaz` (IP ile) | +26,3 sn |
| 14:14:38.569 | yeni cihaz olayı panelde (T1200) | +32 ms |
| 14:14:38.585 | **FİZİKSEL SIZMA · MESAİ DIŞI** panelde: kritik, `kural=korelasyon_mesai_disi`, ilişkili [hareket, yeni cihaz] | +48 ms |

Bu denemede bulunan hata: mesaj eki "MESAI DIŞI" yazıldı (Python `str.upper()` Türkçe "i"yi
"I" yapar). `kurallar.buyuk_harf` ile düzeltildi ("MESAİ DIŞI"), birim testine eklendi; o anki
kayıt (#2994) olduğu gibi bırakıldı.

**Üçüncü deneme: mesai dışı sızmada mail beklemesi yok** (14:20–14:24). İkinci denemedeki
alarmın maili 14:11'deki ilk mail yüzünden 5 dk beklemesine takılmıştı; mesai dışı fiziksel
sızma bu beklemeden muaf tutuldu (SOZLESMELER §8). İki sızma 5 dk içinde üretildi:

| An | Olay | Mail |
|---|---|---|
| 14:20:05 | #2999 FİZİKSEL SIZMA · MESAİ DIŞI (hareket → yeni cihaz) | gönderildi |
| 14:23:36 | #3003 FİZİKSEL SIZMA · MESAİ DIŞI (yeni cihaz → hareket), ilkinden 3 dk 31 sn sonra | **gönderildi** (eski kuralla bastırılırdı) |

Backend logunda iki "[BILDIRIM] Gönderildi … [KRİTİK] FİZİKSEL SIZMA (MESAİ DIŞI)" satırı var;
mesajlar artık "MESAİ" yazımıyla. Bu turda iki sıra da gerçek donanımla görüldü. Not: PIR bir
süre kesintisiz 1 kaldı (sensör sürekli yeniden tetiklendi); yeni hareket olayı için sensörün
0'a düşmesi gerekti (üstü kapatılarak sağlandı). Yanlış
alarm: deneme süresince başka ağ olayı yok.

## Uzun süreli gerçek izleme (13 Aralık 2026, 14:35–15:35)

`python scripts/uzun_izleme.py --dakika 60`: gerçek kart (`dugum1`, firmware 1.3.0), ağ
nöbetçisi, backend ve broker birlikte, telefon erişim noktasında; sahte üreteç kapalı. Betik
yalnızca okur (API + veritabanı), 30 sn'de bir örnek alır. Ham veri `results/uzun_izleme_ham.csv`,
özet `results/uzun_izleme_ozet.md`.

| Ölçüt | Sonuç |
|---|---|
| Broker bağlı / kart çevrimiçi / nöbetçi çevrimiçi | 115/115 örnekte üçü de |
| Kart kopması / yeniden başlama | 0 / 0 |
| Ölçüm turu (duman, hareket, alev) | 1200 / 1200 / 1200 (beklenen 1200: **kayıp yok**) |
| Sağlık mesajı | 120 / 120 |
| RSSI | −54 … −30 dBm |
| Kartta boş bellek | 92 072 … 92 092 B (sabit, sızıntı yok) |
| Mesaj hızı | 62–63 / dk |
| Ağ olayı (yanlış alarm) | **0** |
| Nöbetçi süreci bellek | 50 dk boyunca 84–85 MB sabit; artış yok (son 10 dk Windows çalışma kümesini kırptı) |

Pencerede yalnızca 21 hareket olayı (orta, mesai dışı) var; bunlar PIR'ın gerçek tetiklenmeleri.

## Firmware 1.4.0 — gerçek kart doğrulaması (14 Aralık 2026, 15:19–15:34)

Kart `dugum1` (ESP32-S2, sensörler takılı), bilgisayarla aynı telefon erişim noktasında (okul ağı
değil), broker bu bilgisayarda, TLS 8883. Yükleme: `pio run -t upload` (898 048 B, hash doğrulandı).

| Kontrol | Sonuç |
|---|---|
| Yüklemeden önce takılı 1.3.0 (imzasız) | Mesajları `imza_yok` ile **reddedildi**; taşkın koruması: ~36 sn'de 2 olay (`+6 ret`), 1 gerçek e-posta (5 dk mail beklemesi ikincisini engelledi) |
| 1.4.0 imzalı mesajlar | Backend hepsini kabul etti, 1.4.0'dan hiç ret yok. Seri çıktıdaki **777 yayının 777'si** Python'da bağımsız hesaplanan imzayla bayt bayt eşleşti |
| 10 dk izleme (`scripts/uzun_izleme.py --dakika 10 --ad imza_izleme`) | Kart 20/20 örnekte çevrimiçi, **kopma 0**, yeniden başlama 0, ölçüm turu 200/200/200, sağlık 20/20, RSSI −62…−50 dBm, şüpheli veri 0 (`results/imza_izleme_ozet.md`) |
| Yeniden başlatma (donanım reseti) | Sayaç ~660'tan sonra açılışta **1000'den** devam etti (NVS sınırı), backend ret yok; NVS yazma çalışma başına 1, hata 0 |
| İmzalı LWT, gerçek kopma | `offline` kabul edildi, kart 10 sn içinde döndüğü için çevrimdışı olayı üretilmedi |

**Maliyet:**

| | 1.3.0 | 1.4.0 | Fark |
|---|---|---|---|
| Flash | 891 878 B | 897 686 B | +5,8 KB |
| RAM (statik) | 55 220 B | 55 428 B | +208 B |
| Boş bellek (çalışırken) | 92 032–92 112 B | 91 068–91 416 B | ≈ −0,7 KB |
| İmza süresi (kartta, mesaj başına) | — | ort. 370–389 µs, en çok 2,7 ms (ilk imzalar) | 3 sn'lik turda ihmal edilebilir |
| Mesaj boyu | ort. 68 B | ort. 154 B | +86 B (sayaç + 64 hex imza) |
| Backend doğrulama | — | 5,7 µs/mesaj (Python, 20 000 mesaj) | T19 sınırının (~70 mesaj/sn) çok altında |

Not: ilk yeniden başlatma denemesinde (esptool ile) kart istemeden ROM indirme moduna geçti
(port COM8 → COM7); bootloader'dan donanım resetiyle normale döndü. Bu bir firmware sorunu değil,
reset yöntemiyle ilgili.
