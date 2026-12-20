# IoT Tabanlı Kampüs Güvenlik Sistemi

Samsun Üniversitesi — Yazılım Mühendisliği Bitirme Projesi
Öğrenci: Utku Uzun

Kampüs ortamında hareket, duman/gaz ve alev olaylarını algılayıp merkezi olarak
izleyen, düşük maliyetli ve açık kaynaklı bir IoT güvenlik sistemi. Proje yönü:
**Sistem Odaları için Siber-Fiziksel Güvenlik Nöbetçisi** — fiziksel sensör olayları ağ
olaylarıyla ilişkilendirilir, tespitler MITRE ATT&CK teknik kimlikleriyle eşlenir.

## Teknoloji yığını
- **Donanım:** ESP32-S2 (Wemos S2 Mini) + PIR, MQ-2, KY-026 sensörleri
- **Haberleşme:** MQTT (Mosquitto broker), JSON mesaj, QoS 1, LWT
- **Backend:** Python + FastAPI (MQTT abone, kural motoru, REST + WebSocket)
- **Veritabanı:** SQLite
- **Arayüz:** React (canlı dashboard), kullanıcı girişi ve rol tabanlı yetki (admin / operatör)
- **Bildirim:** E-posta (SMTP), kritik olaylarda
- **Ağ nöbetçisi:** Python + scapy, ARP/DHCP'yi pasif dinler (yeni cihaz, ARP zehirleme,
  ağ taraması); "fiziksel sızma" korelasyonu: hareket + ağda yeni cihaz

## Klasör yapısı
```
kampus-guvenlik/
├── README.md              → bu dosya
├── docs/
│   └── SOZLESMELER.md      → MQTT konuları, JSON şeması, kurallar, DB şeması (ÖNCE OKU)
├── backend/               → FastAPI + MQTT + SQLite
│   └── app/
├── frontend/              → React dashboard
├── firmware/              → ESP32-S2 kodu (PlatformIO)
├── scripts/               → yardımcı araçlar (sahte veri üreteci, ağ nöbetçisi, testler)
└── ...
```

## Kurulum sırası (geliştirme planı)
1. Ortak sözleşmeler — `docs/SOZLESMELER.md`
2. Mosquitto broker kurulumu (Windows)
3. FastAPI backend
4. React dashboard
5. Sahte veri üreteci (donanım gelene kadar test)
6. ESP32-S2 firmware (donanım gelince)
7. E-posta bildirim + uçtan uca test

## İlk kurulum: `.env` ve ilk admin
> Önce sertifikalar ve MQTT hesapları: [docs/GUVENLIK.md](docs/GUVENLIK.md) §6
> (`python scripts/guvenlik_kur.py`). Betik `backend/.env`'deki MQTT satırlarını kendisi doldurur.

1. `backend/.env.example` dosyasını `backend/.env` olarak kopyalayıp doldur. Kimlik
   doğrulama için:
   - `JWT_GIZLI_ANAHTAR` — uzun rastgele bir değer:
     `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
     Boş bırakılırsa backend her açılışta rastgele üretir ve yeniden başlayınca
     (`--reload` ile her kod değişikliğinde de) tüm oturumlar düşer.
   - `TOKEN_SURE_SAAT` — oturum süresi (varsayılan 8 saat)
   - `CORS_KAYNAKLAR` — panel başka bir adresten açılacaksa (varsayılan
     `https://localhost:8000`)
   - `SENARYO_KULLANICI` / `SENARYO_PAROLA` — yalnızca `senaryo.py --mod` için,
     admin rolünde bir kullanıcı
2. İlk admini oluştur (backend venv aktifken, proje kökünden):
   `python scripts/kullanici_ekle.py` → kullanıcı adı, ad soyad, rol ve iki kez
   parola sorar (en az 8 karakter; parola ekranda görünmez). İlk kullanıcı
   varsayılan olarak admin olur. Kullanıcı yoksa backend açılışta
   "Henüz kullanıcı yok" uyarısı basar.
3. Diğer kullanıcılar panelden eklenir: admin olarak giriş → sol menüde
   **Kullanıcılar** (dişli simgesi) → ekle, rol değiştir, pasif yap, parola sıfırla.
   Operatör alarmları ilerletir; güvenlik modunu ve kullanıcıları yalnızca admin değiştirir.

## Ağ nöbetçisi (siber-fiziksel katman)

> ⚠️ **Yalnızca kendi ağınızda (ya da yazılı izniniz olan ağda) kullanın.** Başkasına ait
> bir ağın trafiğini dinlemek yasal ve etik sorun doğurur. Nöbetçi hiç paket göndermez
> (yalnızca dinler) ve yalnızca yapılandırılan arayüz ile alt ağda çalışır.

`scripts/ag_nobetcisi.py`, laptopun Wi-Fi arayüzünde ARP ve DHCP trafiğini **pasif**
dinler ve şunları MQTT (TLS 8883, yalnızca `kampus/guvenlik/ag/#`'a yazabilen `ag` hesabı)
ile backend'e bildirir: **yeni cihaz** (orta, T1200), **ARP zehirleme** (kritik, T1557.002),
**ağ taraması** (yüksek, T1018). Backend, bir düğümdeki hareketle ağdaki yeni cihazı
120 sn içinde (sıra fark etmeksizin) görürse **FİZİKSEL SIZMA** (kritik) üretir; gece/mesai
dışında ayrıca vurgulanır. Panelde olaylar ATT&CK kimliğiyle, cihazlar "Ağ" kartında
(MAC'in son yarısı maskeli) görünür. Ayrıntı: [docs/SOZLESMELER.md](docs/SOZLESMELER.md) §4.1.

Kurulum (Windows):
1. **Npcap** kurun: https://npcap.com → "Npcap installer". Kurulumda
   *"Restrict Npcap driver's access to Administrators only"* **işaretsiz** kalsın (işaretlenirse
   nöbetçi yönetici olarak çalıştırılmalıdır); *"WinPcap API-compatible Mode"* gerekmez.
   Kurulum yönetici onayı ister.
2. `pip install -r scripts/requirements-ag.txt` (backend venv'inde)
3. MQTT hesabı: `python scripts/guvenlik_kur.py` (`ag` hesabını ekler; broker'ı yeniden başlatın)
4. `copy scripts\ag_nobetcisi.example.json scripts\ag_nobetcisi.json` → `arayuz` (ör. `Wi-Fi`)
   ve `alt_ag` (ör. telefonun erişim noktası `192.168.43.0/24`) yazın. Bu dosya ve bilinen
   cihaz listesi (`guvenlik/ag_bilinen.json`) gitignore'dadır; MAC adresleri repoya girmez.
5. İlk çalıştırmada öğrenme modu: `python scripts/ag_nobetcisi.py --ogren 300` (5 dk boyunca
   görülen cihazlar "bilinen" olur), sonra nöbet: `python scripts/ag_nobetcisi.py`.
   `scripts\baslat.bat` de `scripts\ag_nobetcisi.json` varsa nöbetçiyi kendi penceresinde
   başlatır (yoksa atlar). Bilgisayar o dosyadaki alt ağda değilse (ör. okul ağı) nöbetçi
   "alt ağda değil" hatasıyla kendini durdurur; başka ağı dinlemez.
   `--listele` cihazları maskeli gösterir, `--onayla <MAC>` bir cihazı bilinenlere ekler.

Testler: `python scripts/test_ag.py` (simüle, broker gerekmez) ve `test_senaryolari.py`
içindeki T22/T23 (simüle olaylarla canlı; gerçek ARP zehirleme yapılmaz). Canlı testler
`test_ag` hesabını kullanır, çalışan gerçek nöbetçiyi etkilemez.

## Sunum senaryosu
Sabah hazırlığı için tek sayfalık liste: `docs/SUNUM_GUNU_KONTROL.md`.
Ön koşul: `backend/.env` dolu (e-posta için `SMTP_KULLANICI` / `SMTP_PAROLA`).
Komutlar proje kökünden, backend venv aktifken çalıştırılır.

0. **Veritabanını sıfırla:** `python scripts/db_sifirla.py`
   → önce `backend/yedekler/kampus_YYYYMMDD_HHMM.db` yedeği alınır, kayıt sayıları
   gösterilir ve "EVET" onayı istenir (sorusuz: `--evet`). olaylar, olay_adimlari,
   sensor_gecmis ve giris_kayitlari boşaltılır, tablo yapısı korunur; kullanıcılar
   ve güvenlik modu **silinmez**. Backend açıkken de çalışır; ardından backend'i
   yeniden başlatmak bellekteki alarm durumunu da sıfırlar.
1. **Sistemi başlat:** `scripts\baslat.bat` → panel derlenir; Broker, Backend (panel dahil),
   Ağ Nöbetçisi (`scripts\ag_nobetcisi.json` varsa) ve Sahte Veri (üç düğüm) ayrı pencerelerde açılır. Gerçek kart takılıyken:
   `scripts\baslat.bat dugum2,dugum3`. Panel: https://localhost:8000 →
   giriş ekranı. İki sekme hazırla: birinde **admin**, diğerinde (gizli pencerede ya
   da başka tarayıcıda) **operatör** ile giriş yap. Üst barda ad + rol rozeti görünür.
2. **Sakin durum (~1 dk):** panelde "Aktif düğüm 3/3", haritada üç düğüm yeşil çizgiyle
   Mosquitto'ya bağlı. Üreteç varsayılan olarak sakindir: alev üretmez, duman eşiği
   düğüm başına ~10-15 dk'da bir kısa süre aşılır.
3. **Güvenlik modu + izinsiz giriş:** **admin** sekmesinde üst bardaki **Güvenlik modu**
   seçicisinden **Gece**'yi seç (kutu turuncu vurgulanır, altında "değiştiren: <ad>, <saat>").
   Operatör sekmesi de anında Gece olur; orada seçici kilitlidir (kilit simgesi, ipucu:
   "Mod yalnızca admin tarafından değiştirilebilir"). Sonra
   `python scripts/senaryo.py hareket dugum2`
   → Spor Kompleksi'nde ~25 sn art arda hareket. Gece kuralı gereği her hareket
   **yüksek** alarmdır: alarm bandı açılır, olaylarda "Gece kuralı" rozeti ve
   "Hareket algılandı · gece modu" mesajı, e-posta gider. Aynı senaryoyu modu
   **Mesai**'ye alıp tekrarla: hareketler bilgi seviyesinde, otomatik çözülmüş
   düşer (karşılaştırma için). Seçiciye dokunmadan da çalıştırılabilir:
   `python scripts/senaryo.py hareket dugum2 --mod gece` (sonunda eski moda döner;
   `backend/.env`'de `SENARYO_KULLANICI` / `SENARYO_PAROLA` admin hesabı gerekir).
   Sunumdan sonra modu **Otomatik**'e geri al (saat 23:00–06:00 gece, hafta içi
   08:00–18:00 mesai, kalanı mesai dışı; "şu an: …" etiketi o anki modu gösterir).
4. **Yangın:** Komuta Merkezi'ndeki dijital ikizde dugum2'ye tıkla (Bölge Detayı dugum2 ile
   açılır; "Şu an" kartı ve MQ-2 grafiği bu düğümü gösterir), sonra
   `python scripts/senaryo.py yangin dugum2`
   (Gerçek kart takılı değilse dugum1 de olur. Kart takılıyken senaryo dugum1'i **reddeder**:
   betik kart adına imzalı yayın yapsa backend'in imza sayacı ileri atılır ve kartın sonraki
   mesajları "tekrar oynatma" olur. Sahte üreteç de çevrimiçi gerçek kartın düğümünü atlar.)
   → duman 30 sn'de kademeli yükselip eşiği (1800) aşar, 3 sn sonra alev = kritik.
   Duman ve alev 10 sn içinde geldiği için korelasyon kuralı **YANGIN TEYİTLİ**
   bileşik olayını üretir: alarm bandında "● YANGIN TEYİTLİ", tehdit seviyesi
   KRİTİK, kırmızı harita halesi ve konusu "[KRİTİK] YANGIN TEYİTLİ" olan e-posta.
   Bandın başlığına tıkla: detayda "İlişkili olaylar" altında duman ve alev
   olayları var; tıklayınca o olayın detayı açılır.
   Histerezis sayesinde olay akışında yalnızca 5 olay görünür: duman eşiği aşıldı
   (yüksek), alev (kritik), yangın teyitli (kritik, "Korelasyon" rozeti), duman
   normale döndü ve alev söndü (bilgi).
   60 sn sonra duman düşer, alev "Yok" olur.
   **Alarmı panelden çözme (operatör):** **operatör** sekmesinde alarm bandında
   "Görüldü"ye bas, isteğe bağlı notu yazıp onayla (operatör adı sorulmaz, oturumdan
   gelir): rozet "Görüldü" olur, tehdit seviyesi İZLENİYOR'a döner. Ardından
   "Müdahale" ve "Çöz" (ya da doğrudan "Çöz"): teyit bandı kaybolur, sıradaki açık
   kritik (alev) ve ardından yüksek alarm (duman) banda gelir; onları da çöz. "Açık alarm" kartı ve ortalama
   görülme/çözüm süresi güncellenir, ikinci sekme de sayfa yenilemeden aynı anda
   değişir. Olay başlığına tıklayınca zaman çizelgesi (oluştu → görüldü → müdahale
   → çözüldü, her adımda saat + giriş yapan operatörün adı + not) açılır.
5. **Siber-fiziksel sızma (gerçek kart + ağ nöbetçisi):** sistem odasına biri girip ağa
   yabancı bir cihaz bağlıyor.
   - **Hazırlık (sunumdan önce, bir kez):** laptop ve kart telefonun erişim noktasında;
     `scripts\ag_nobetcisi.json`'daki `alt_ag` bu ağa uygun (ör. iPhone: `172.20.10.0/28`).
     "Yabancı" olacak ikinci telefonun Wi-Fi'ı kapalıyken `python scripts/ag_nobetcisi.py --ogren 240`
     (laptop, telefon ve kart "bilinen" olur). Deneme yaptıysan sunumdan önce
     `python scripts/ag_nobetcisi.py --uyarilanlari-sifirla` (yoksa aynı telefon tekrar alarm
     üretmez).
   - **Adımda:** nöbetçi 1. adımda `baslat.bat` ile açıldı ("Ag Nobetcisi" penceresi; açılmadıysa
     elle `python scripts/ag_nobetcisi.py`) → panelde **Ağ** kartı
     "Dinliyor", bilinen cihazlar maskeli MAC'le (`aa:bb:cc:xx:xx:xx`) listelenir. Sahte üreteç
     penceresini **kapat** (Ctrl+C): üretecin rastgele hareketleri gerçek kartın hareketiyle
     yarışmasın. Güvenlik modu **Gece** (3. adımdan) ya da **Otomatik** + mesai dışı olsun.
   - **Göster:** kartın PIR'ının önünden geç → `dugum1` hareket olayı. Ardından (2 dk içinde)
     ikinci telefonun Wi-Fi'ını aç ve erişim noktasına bağla → saniyeler içinde:
     **Ağda yeni cihaz** (orta, rozet **ATT&CK T1200**) ve hemen ardından alarm bandında
     **"● FİZİKSEL SIZMA · MESAİ DIŞI"** (kritik). Bandın başlığına tıkla: detayda "MITRE
     ATT&CK: T1200 · Hardware Additions" ve **İlişkili olaylar** altında hareket + yeni cihaz;
     rozete tıklayınca attack.mitre.org'daki teknik sayfası açılır. Konusu
     "[KRİTİK] FİZİKSEL SIZMA (MESAİ DIŞI)" olan e-posta gelir. Sıra ters de olabilir
     (önce telefon, sonra PIR). Gerçek denemede alarm, telefonun ilk paketinden ~40 ms sonra
     panelde (docs/TEST_SONUCLARI.md).
   - **Anlatılacak nokta:** iki olay tek başına orta seviyedir (izinli bir çalışan da girer,
     misafir telefonu da bağlanır); **birlikte** ve mesai dışında olmaları kritik bir
     siber-fiziksel saldırı belirtisidir. Mesai dışı sızma 5 dk mail beklemesine takılmaz,
     her biri ayrı mail üretir. Nöbetçi ağa hiç paket göndermez, yalnızca dinler.
   - **İpucu:** PIR görüş alanında biri varken sürekli 1'de kalır ve yeni hareket algılanmaz;
     sensörü oturduğun yeri görmeyecek şekilde koy ya da üstünü birkaç saniye kapatıp aç.
   - **Sonra:** nöbetçiyi Ctrl+C ile kapat, üreteci yeniden başlat
     (`python scripts/sahte_veri.py --dugumler dugum2,dugum3`).
6. **Sahte veri saldırısı (mesaj bütünlüğü):** düğümün parolasını ele geçiren bir saldırgan
   yangın sırasında "duman yok" yolluyor ya da yakaladığı gerçek bir mesajı yeniden gönderiyor.
   - **Hazırlık:** panelde sol menüden kalkan simgeli **Siber-Fiziksel** bölümüne git.
   - **Adımda:** `python scripts/saldiri_demo.py` (TLS üzerinden göstermek için
     `--host <bilgisayar-adı>.local`). Betik yalnızca bu bilgisayarın broker'ına bağlanır ve
     `test_dugum` test hesabını kullanır; gerçek düğüme dokunmaz, e-posta üretmez.
   - **Göster:** zaman çizelgesine ~1 sn içinde beş olay düşer, ekranda her birinin süresi (ms)
     yazar:
     - imzasız "duman=0" → **İmzasız mesaj reddedildi** (yüksek, **ATT&CK T1692.002**),
     - yanlış anahtarla imzalı mesaj → **Geçersiz imza reddedildi** (yüksek, T1692.002),
     - gerçek mesajın aynısı tekrar → **Tekrar oynatma reddedildi** (yüksek, T1692.002),
     - imzası doğru ama 3300 → 120 tek örnekte düşüş ve duman=5000 → **Şüpheli veri** (orta, T1692.002).

     Üstteki **Mesaj bütünlüğü** tablosunda `test_dugum`'un "İmza reddi" ve "Tekrar" sayıları
     artar; **ATT&CK** kartında T1692.002 (Unauthorized Message: Reporting Message) görünür.
   - **Anlatılacak nokta:** TLS kanalı korur, kaynağı korumaz. Her mesaj düğüme özel anahtarla
     imzalı (HMAC-SHA256) ve yeniden başlatmada bile geri gitmeyen bir sayaç taşır; sahte ya da
     tekrar oynatılmış değer **kural motoruna hiç girmez**. Şüpheli veri ise alarmı bastırmaz:
     5000 için eşik alarmı da oluşur. Eşikler gerçek MQ-2 verisinden türetildi (gerçek gaz tek
     örnekte +2845 yükseldi, en çok 2336 düştü; düşüş eşiği 3000). 15.12'deki gerçek çakmak
     testinde eski 1650 eşiği gerçek bir düşüşü (3098 → 1112) şüpheli saymıştı; eşik bu yeni
     gerçek veriyle yükseltildi ve 17.12'deki denemede (3716 → 1380) yanlış pozitif vermedi.
     Demodaki 3180'lik düşüş yine eşiğin üstünde: gerçek veride en hızlı düşüş %68, tavandan
     (4095) bile ~2800 eder.
   - **Not:** aynı tür olay 30 sn'de bir yazılır (sel koruması); demoyu 30 sn içinde tekrarlarsan
     betik kalan süreyi kendisi bekler. Demodan sonra kayıtları silmek için: `--temizle`.
7. **Ağ Tanıklığı (gerçek kart, firmware 1.5.1):** kart Wi-Fi'sinin kanal bilgisinden (CSI)
   PIR'dan farklı fiziksel prensiple çalışan ikinci bir hareket tanığı üretir. Uyuşmazlık teşhis
   değildir: tek uyuşmazlık bilgi kaydı, 10 dk'da ≥ 3 tekrar uyarı, + yeni cihaz + mesai dışı/gece
   kritik "fiziksel sızma şüphesi" (ayrıntı: docs/SOZLESMELER.md §4.4, docs/GUVENLIK.md §4.5).
   - **Kurulum ve kalibrasyon:** PIR breadboard kenarına bantlı, telefona doğru hafif aşağı
     bakar; telefon (erişim noktası) karttan 45 cm, sabit. Kalibrasyon **evde bir kez** yapılır,
     kartın hafızasına kaydedilir (1.5.1); salonda kalibrasyon adımı yoktur. Kartı tak, ~20 sn
     hattan ve PIR'ın önünden uzak dur: Siber-Fiziksel → **Tanıklar** kartında `dugum1` rozeti
     **İzleniyor**, "Kalibrasyon: kayıtlı · <ev tarihi> · ortama uygun". Kesikli çizgi eşiktir.
     Uyarı "kalibrasyon ortama uymuyor olabilir" çıkarsa kurulumu evdeki gibi yap; son çare "0"
     butonu 3 sn (30 sn yeni kalibrasyon). Ayrıntı: `docs/SUNUM_GUNU_KONTROL.md`; konuşma
     akışı: `docs/SUNUM_NOTLARI_AG_TANIKLIGI.md`.
   - **Normal:** PIR'ın önünden yürü → RF eğrisi eşiğin üstüne çıkar, PIR bloğu yanar, rozet
     **Doğrulandı**; olay akışındaki hareket olayında "Tanık: doğrulandı".
   - **Körleme (cam/kavanoz):** PIR'ın önüne şeffaf cam ya da plastik kavanoz koy, arkasında
     ~10 sn yürü → PIR hep 0, RF hareket görür → rozet **RF uyuşmazlığı**, olay akışında bilgi
     kaydı. Tek uyuşmazlık teşhis değildir; 10 dk içinde 3 kez tekrarlarsan **olası PIR körleme**
     uyarısı (orta, ATT&CK T0815) doğar. Kavanozu kaldır.
   - **Hayalet (SİMÜLASYON):** gerçek kartta lazer **kullanılmaz**.
     `python scripts/senaryo.py hayalet dugum2` → sahte düğümde PIR 3 kez "hareket" der, RF sessiz
     kalır → 3 bilgi kaydı (**PIR uyuşmazlığı**) ve ardından **olası hayalet hareket** uyarısı
     (orta, **ATT&CK T0832**); hareket olayları "Tanık: uyuşmazlık" etiketi alır.
     Ekranda betiğin "SİMÜLASYON" yazdığını göster.
   - **Tanık zayıf:** telefonu (erişim noktası) uzaklaştır → rozet
     **Tanık zayıf**, kalite satırında neden; bu durumda sistem "hareket yok" demez.
   - **Anlatılacak nokta:** imza mesajın kaynağını korur, sensörün gördüğünü korumaz. Işık ve
     cam radyo yayılımını değiştirmez, insan vücudu değiştirir. PIR ve RF aynı alanı kapsamaz
     (sınırlılık); bu yüzden uyuşmazlık teşhis değil, tekrar ve bağlamla tırmanan bir işarettir.
     Tanık alarmı bastırmaz, yalnızca güven etiketi ekler. Kalan risk: RF tanığı da hedef alınabilir (Wi-Fi algılama sahteciliği).
   - Simüle körleme (kartsız): `python scripts/senaryo.py korleme dugum3`.
8. **Bağlantı kopması (LWT):** `python scripts/senaryo.py kopma dugum3`
   → Yurt Binası düğümü DISCONNECT göndermeden düşer, broker LWT yayınlar: "Aktif düğüm
   2/3", dugum3 çizgisi sönük gri. 30 sn sonra geri gelir ve 3/3 olur.
9. **Testler (isteğe bağlı):** üreteci ve ağ nöbetçisini kapatıp
   `python scripts/test_senaryolari.py` (T1-T33, sonuçlar `docs/TEST_SONUCLARI.md`). Script kendi geçici admin ve
   operatörünü oluşturup sonda siler; test süresince modu mesai_disi yapar ve sonunda
   senin seçtiğin moda geri alır. `scripts/olcum.py` de aynı şekilde geçici bir
   operatör kullanır.

Notlar:
- Senaryo süresince üreteç ilgili düğümün ölçümlerini duraklatır, değerler karışmaz.
  Yangın ve hareket senaryoları üreteç kapalıyken de çalışır; kopma senaryosu için
  üretecin o düğümü çalıştırıyor olması gerekir.
- Bekleme kuralı gereği aynı düğüm/sensör/seviye için 5 dk'da en fazla bir e-posta
  gider. Yangın senaryosunu 5 dk içinde tekrarlarsan ikinci mail gelmez. İstisna: mesai
  dışı fiziksel sızma her seferinde mail üretir.
- Sahte üreteç her düğümde arada bir rastgele hareket gönderir. Mod **Gece** iken
  (ya da Otomatik modda 23:00–06:00 arası) bunlar da yüksek alarm üretir ve düğüm
  başına 5 dk'da bir e-posta gidebilir; bu gerçekçi davranıştır. Sunum gündüz
  yapılıyorsa modu senaryo bitince Otomatik'e almak yeterli.
- Üreteç ayrıca dugum3'ü kendiliğinden 3-5 dk'da bir düşürür; sunum sırasında bu da
  olabilir. Yalnızca seçili düğümler için: `python scripts/sahte_veri.py --dugumler dugum1,dugum2`.
