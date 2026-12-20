/*
 * Kampüs Güvenlik Sistemi — ESP32-S2 sensör düğümü (Wemos LOLIN S2 Mini)
 *
 * scripts/sahte_veri.py'nin MQTT'ye yayınladığı her şeyi aynı biçimde yayınlar
 * (docs/SOZLESMELER.md §2–§3), böylece backend ve panel değişmeden çalışır:
 *   - Konular: kampus/guvenlik/<dugum>/{duman,hareket,alev,durum}
 *   - Ölçüm:  {"dugum","sensor","deger","zaman"}, QoS 1, retain yok
 *   - Durum:  bağlanınca {"dugum","durum":"online","zaman"}, QoS 1
 *   - LWT:    .../durum ← {"dugum","durum":"offline","zaman":0}, QoS 1, retain yok
 *   - Sağlık: 30 sn'de bir .../saglik (RSSI, uptime, boş bellek, sürüm, IP, yeniden
 *     başlatma nedeni); SSID ve parola yayınlanmaz
 *   - Bağlantı TLS 1.2 (8883): broker, projenin CA'sı ve <MQTT_MDNS>.local adıyla doğrulanır;
 *     düğümün kendi hesabı vardır, ACL yalnızca kendi konularına izin verir
 *   - keepalive 60 sn, her 3 sn'de bir tur: duman, hareket, alev (bu sırayla)
 *   - zaman: NTP'den epoch saniye; saat gelmeden 0 (backend kendi saatini yazar)
 *   - Bütünlük (1.4.0, SOZLESMELER §3.1): her yayın (LWT dahil) "sayac" ve "imza" alanı taşır.
 *     imza = HMAC-SHA256(düğüm anahtarı, konu + "\n" + gövde); gövde sayaç ve zamanı içerir.
 *     Sayaç NVS'de saklanır, yeniden başlatmada geri gitmez (bkz. "Mesaj imzası")
 *   - Ağ Tanıklığı (1.5.0, SOZLESMELER §3.2): Wi-Fi CSI'den hareket skoru (PIR'dan farklı prensipli ikinci tanık),
 *     her 1 sn imzalı .../rf (src/rf_tanik.cpp). "0" butonu 3 sn: yeniden kalibrasyon
 *   - Kalıcı kalibrasyon (1.5.1): kalibrasyon NVS'de ("rfkal") saklanır; açılışta kayıt varsa
 *     kullanılır ve ortama uyumu denetlenir, yoksa 30 sn kalibrasyon yapılıp kaydedilir.
 * Wi-Fi: iki ağ (gizli.h WIFI_*, WIFI2_*); broker adresi mDNS (<MQTT_MDNS>.local),
 * çözülemezse ağın MQTT_HOST/MQTT_HOST2'si. Ağda broker yoksa diğer ağa geçilir.
 * Kapalı sensör (pinler.h) hiç okunmaz ve hiç yayınlanmaz.
 * Döngü millis() ile bloklamasız çalışır.
 */
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <ESPmDNS.h>
#include <MQTT.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <time.h>
#include <Preferences.h>
#include <mbedtls/md.h>

#include "pinler.h"
#include "rf_tanik.h"

#if __has_include("gizli.h")
#include "gizli.h"
#else
#error "include/gizli.h bulunamadi: include/gizli.example.h dosyasini include/gizli.h olarak kopyalayip doldurun (bkz. firmware/README.md)."
#endif

#if __has_include("ca_sertifika.h")
#include "ca_sertifika.h"
#else
#error "include/ca_sertifika.h bulunamadi: python scripts/guvenlik_kur.py calistirin."
#endif

#ifndef DUGUM_ID
#define DUGUM_ID "dugum1"
#endif
// İkinci ağ (ör. telefon erişim noktası) ve mDNS adı isteğe bağlı: eski gizli.h de derlenir.
#ifndef WIFI2_SSID
#define WIFI2_SSID ""
#define WIFI2_PAROLA ""
#endif
#ifndef MQTT_HOST2
#define MQTT_HOST2 ""
#endif
#ifndef MQTT_MDNS
#define MQTT_MDNS ""
#endif
static_assert(sizeof(MQTT_MDNS) > 1, "MQTT_MDNS bos: TLS sertifikasi <MQTT_MDNS>.local adiyla dogrulanir");
#ifndef IMZA_ANAHTAR_HEX
#error "gizli.h'de IMZA_ANAHTAR_HEX yok: python scripts/guvenlik_kur.py calistirin (firmware 1.4.0 mesaj imzasi)."
#endif
static_assert(sizeof(IMZA_ANAHTAR_HEX) == 65, "IMZA_ANAHTAR_HEX 64 hex karakter (32 bayt) olmali");

// Firmware değişince elle artırılır; sağlık mesajında yayınlanır
#define FIRMWARE_SURUM "1.5.1"

// sahte_veri.py'deki "sahte-<dugum>" deseninin gerçek kart karşılığı.
// Önek farklı: sahte üreteç yanlışlıkla aynı düğümle açılırsa iki istemci
// broker'da birbirini sürekli düşürmesin.
#define ISTEMCI_ONEK "esp32-"
#define KONU_ONEK    "kampus/guvenlik/" DUGUM_ID "/"
#define MQTT_KEEPALIVE_SN 60
// CONNACK/PUBACK/PINGRESP için bekleme. Kütüphane süre dolunca bağlantıyı kapatır;
// 2 sn'de birkaç saniyelik Wi-Fi gecikmesi kopmaya yetiyordu (23.11.2026: 30 dk'da
// 27 yeniden bağlanma). Normalde PUBACK birkaç ms'de gelir, döngü beklemez.
#define MQTT_ZAMAN_ASIMI_MS 8000

#define NTP_SUNUCU1 "tr.pool.ntp.org"
#define NTP_SUNUCU2 "pool.ntp.org"
#define TZ_ISTANBUL "<+03>-3"        // Europe/Istanbul (UTC+3, yaz saati yok)
#define GECERLI_EPOCH 1700000000L    // bundan küçükse saat henüz gelmemiştir
// Sertifika tarihi için saat beklenir; bu sürede gelmezse (ağda NTP kapalı olabilir)
// tarih denetimi olmadan bağlanılır, CA ve ad denetimi her zaman yapılır.
#define NTP_BEKLEME_MS 15000UL
#define TLS_ZAMAN_ASIMI_SN 15

// ============================================================
// Ortak durum
// ============================================================
// MQTT kütüphanesi IP ya da adla bağlanır; sertifika her durumda broker'ın mDNS adına
// göre doğrulanır (adres IP olsa da). Arduino çekirdeği mbedTLS'i tarih denetimi
// olmadan derlediği için geçerlilik tarihi burada ayrıca kontrol edilir.
class TlsIstemci : public WiFiClientSecure {
 public:
  unsigned long elSikismaMs = 0;
  bool tarihDenetlendi = false;

  int connect(IPAddress ip, uint16_t port) override {
    unsigned long bas = millis();
    if (!WiFiClientSecure::connect(ip, port, MQTT_MDNS ".local", CA_SERTIFIKA, nullptr, nullptr)) {
      return 0;
    }
    elSikismaMs = millis() - bas;
    if (!tarihGecerli()) {
      Serial.println("[TLS] Sertifikanın tarihi geçersiz, bağlantı kapatıldı.");
      stop();
      return 0;
    }
    return 1;
  }
  int connect(const char *host, uint16_t port) override {
    IPAddress ip;
    return ip.fromString(host) || WiFi.hostByName(host, ip) ? connect(ip, port) : 0;
  }

  const mbedtls_ssl_context *oturum() { return &sslclient->ssl_ctx; }

 private:
  static int karsilastir(const mbedtls_x509_time &s, const struct tm &t) {
    const int a[] = {s.year, s.mon, s.day, s.hour, s.min, s.sec};
    const int b[] = {t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec};
    for (int i = 0; i < 6; i++) {
      if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    }
    return 0;
  }
  bool tarihGecerli() {
    time_t simdi = time(nullptr);
    tarihDenetlendi = simdi >= GECERLI_EPOCH;
    if (!tarihDenetlendi) return true;
    const mbedtls_x509_crt *s = getPeerCertificate();
    struct tm utc;
    gmtime_r(&simdi, &utc);
    return s && karsilastir(s->valid_from, utc) <= 0 && karsilastir(s->valid_to, utc) >= 0;
  }
};

static TlsIstemci agIstemci;
static MQTTClient mqtt(768);   // 1.5.1: .../rf kalibrasyon alanlarıyla ~470 bayt

static const char *KONU_DURUM = KONU_ONEK "durum";
static const char *KONU_SAGLIK = KONU_ONEK "saglik";
static char lwtYuku[192];
static uint64_t lwtSayac = 0;      // bu bağlantının LWT'sinin sayacı; "online" mesajı bildirir
static char istemciId[48];

static bool ntpBasladi = false;
static bool saatGeldi = false;

// ============================================================
// LED: bağlanırken yavaş, bağlıyken sabit, olayda kısa hızlı yanıp söner
// ============================================================
static unsigned long ledFlasBitis = 0;

static void ledFlas() { ledFlasBitis = millis() + 600; }

static void ledGuncelle(bool bagli) {
  unsigned long simdi = millis();
  bool yan;
  if ((long)(ledFlasBitis - simdi) > 0) {
    yan = (simdi / 60) % 2;          // ~8 Hz, 600 ms
  } else if (bagli) {
    yan = true;
  } else {
    yan = (simdi / 500) % 2;         // 1 Hz
  }
  digitalWrite(PIN_LED, yan ? HIGH : LOW);
}

// ============================================================
// Mesaj imzası: HMAC-SHA256 + NVS'de monoton sayaç (docs/GUVENLIK.md §4.4)
// ============================================================
// Sayaç her yayında bir artar ve hiç geri gitmez; backend son gördüğünden büyük olmayanı
// "tekrar oynatma" sayıp reddeder. Her yayında flash'a yazmak NVS sayfalarını yıpratır
// (dakikada ~62 yayın; 1.5.0'da RF ile ~122), bu yüzden NVS'de sayacın kendisi değil bir ÜST SINIR tutulur:
// sayaç sınıra ulaşınca sınır SAYAC_BLOK ileri yazılır (1.5.0'da ~8 dk'da bir yazma). Açılışta sayaç
// saklanan sınırdan başlar: önceki çalışmada kullanılmış her değer o sınırın altındadır, yani
// elektrik aniden kesilse bile sayaç geri gitmez; en çok SAYAC_BLOK değer atlanır.
#define SAYAC_BLOK 1000ULL
static Preferences nvs;
static uint64_t sayac = 0;         // sıradaki kullanılacak değer
static uint64_t sayacSinir = 0;    // NVS'deki üst sınır (bu değer ve üstü kullanılmadı)
static uint32_t nvsYazma = 0;
static uint32_t nvsHata = 0;
static mbedtls_md_context_t hmacCtx;
static bool imzaHazir = false;
// Ölçüm: imza hesaplama süresi (mikrosaniye), sağlık mesajında ve seri çıktıda
static uint32_t imzaSayisi = 0, imzaToplamUs = 0, imzaEnCokUs = 0;

static bool sinirYaz(uint64_t yeni) {
  unsigned long bas = micros();
  bool ok = nvs.putULong64("sinir", yeni) == sizeof(uint64_t);
  if (ok) {
    sayacSinir = yeni;
    nvsYazma++;
    Serial.printf("[IMZA] NVS sayaç sınırı %llu yazıldı (%lu us)\n", yeni, micros() - bas);
  } else {
    nvsHata++;
    Serial.println("[IMZA] !! NVS'ye yazılamadı: yeniden başlatmada sayaç tekrar edebilir");
  }
  return ok;
}

static int hexDeger(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static void imzaHazirla() {
  uint8_t anahtar[32];
  bool sifir = true;
  for (int i = 0; i < 32; i++) {
    int y = hexDeger(IMZA_ANAHTAR_HEX[2 * i]), d = hexDeger(IMZA_ANAHTAR_HEX[2 * i + 1]);
    if (y < 0 || d < 0) {
      Serial.println("[IMZA] !! IMZA_ANAHTAR_HEX geçersiz: mesajlar imzalanmayacak");
      return;
    }
    anahtar[i] = (uint8_t)(y << 4 | d);
    sifir &= anahtar[i] == 0;
  }
  if (sifir) Serial.println("[IMZA] !! Anahtar yer tutucu (sıfır): backend imzayı reddeder. "
                            "python scripts/guvenlik_kur.py çalıştırın.");
  mbedtls_md_init(&hmacCtx);
  const mbedtls_md_info_t *bilgi = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  imzaHazir = bilgi && mbedtls_md_setup(&hmacCtx, bilgi, 1) == 0 &&
              mbedtls_md_hmac_starts(&hmacCtx, anahtar, sizeof(anahtar)) == 0;
  memset(anahtar, 0, sizeof(anahtar));   // anahtar yalnızca mbedTLS bağlamında kalır
  if (!imzaHazir) {
    Serial.println("[IMZA] !! mbedTLS HMAC kurulamadı");
    return;
  }

  nvs.begin("imza", false);
  uint64_t saklanan = nvs.getULong64("sinir", 0);
  sayac = saklanan;
  sinirYaz(saklanan + SAYAC_BLOK);
  Serial.printf("[IMZA] HMAC-SHA256 hazır; sayaç %llu'dan başlıyor (NVS sınırı %llu)\n",
                sayac, sayacSinir);
}

static uint64_t sayacAl() {
  if (sayac >= sayacSinir) sinirYaz(sayac + SAYAC_BLOK);
  return sayac++;
}

// doc'a "sayac" ekler, yuk'e imzalı JSON yazar. Başarısızsa false (yayın yapılmaz).
static bool imzaliYuk(const char *konu, JsonDocument &doc, char *yuk, size_t boyut) {
  static const char EK_BAS[] = ",\"imza\":\"";
  static const size_t EK = sizeof(EK_BAS) - 1 + 64 + 2;   // ,"imza":"<64 hex>"}
  if (!imzaHazir) return false;
  doc["sayac"] = sayacAl();
  size_t n = serializeJson(doc, yuk, boyut);
  if (n < 2 || yuk[n - 1] != '}' || n - 1 + EK + 1 > boyut) return false;

  int64_t bas = esp_timer_get_time();
  uint8_t mac[32];
  bool ok = mbedtls_md_hmac_reset(&hmacCtx) == 0 &&
            mbedtls_md_hmac_update(&hmacCtx, (const uint8_t *)konu, strlen(konu)) == 0 &&
            mbedtls_md_hmac_update(&hmacCtx, (const uint8_t *)"\n", 1) == 0 &&
            mbedtls_md_hmac_update(&hmacCtx, (const uint8_t *)yuk, n) == 0 &&
            mbedtls_md_hmac_finish(&hmacCtx, mac) == 0;
  if (!ok) return false;
  char *p = yuk + n - 1;                 // gövdenin son '}' karakterinin yerine
  memcpy(p, EK_BAS, sizeof(EK_BAS) - 1);
  p += sizeof(EK_BAS) - 1;
  static const char HEX_[] = "0123456789abcdef";
  for (int i = 0; i < 32; i++) {
    *p++ = HEX_[mac[i] >> 4];
    *p++ = HEX_[mac[i] & 0x0f];
  }
  *p++ = '"';
  *p++ = '}';
  *p = '\0';
  uint32_t sure = (uint32_t)(esp_timer_get_time() - bas);
  imzaSayisi++;
  imzaToplamUs += sure;
  if (sure > imzaEnCokUs) imzaEnCokUs = sure;
  return true;
}

// ============================================================
// Zaman
// ============================================================
static long long zamanDamgasi() {
  time_t t = time(nullptr);
  if (t < GECERLI_EPOCH) return 0;   // SOZLESMELER §3: saat yoksa 0
  if (!saatGeldi) {
    saatGeldi = true;
    struct tm yerel;
    localtime_r(&t, &yerel);
    char metin[32];
    strftime(metin, sizeof(metin), "%d.%m.%Y %H:%M:%S", &yerel);
    Serial.printf("[NTP] Saat eşitlendi: %s (İstanbul), epoch=%ld\n", metin, (long)t);
  }
  return (long long)t;
}

// ============================================================
// Wi-Fi: birden fazla ağ, tarama ile seçim, artan beklemeyle yeniden bağlanma
// ============================================================
// Sıra = öncelik. Taramada görünen bilinen ağlardan, son
// başarılı ağ önce olmak üzere sıradaki denenir. Ağa bağlanamazsa ya da o ağda
// broker bulunamazsa (bilgisayar başka ağda) ağ bu tur için atlanır ve diğeri
// denenir; hiçbiri kalmazsa artan beklemeyle baştan taranır.
struct Ag { const char *ssid; const char *parola; const char *host; };
static const Ag AGLAR[] = {
  {WIFI_SSID, WIFI_PAROLA, MQTT_HOST},
  {WIFI2_SSID, WIFI2_PAROLA, MQTT_HOST2},
};
static const int AG_SAYISI = sizeof(AGLAR) / sizeof(AGLAR[0]);

static bool agTanimli(int i) { return AGLAR[i].ssid[0] != '\0'; }

enum WifiDurum { WIFI_BOSTA, WIFI_TARIYOR, WIFI_BAGLANIYOR, WIFI_BAGLI, WIFI_BEKLIYOR };
static WifiDurum wifiDurum = WIFI_BOSTA;
static unsigned long wifiZaman = 0;
static unsigned long wifiBekleme = 2000;
static const unsigned long WIFI_DENEME_MS = 15000;
static const unsigned long WIFI_BEKLEME_MAX = 60000;

static int aktifAg = -1;        // bağlanılan/denenen ağ (AGLAR indeksi)
static int sonBasariliAg = 0;   // bir sonraki taramada önce denenir
static uint8_t atlananAglar = 0; // bu turda başarısız olan ağlar (bit maskesi)
static int16_t taramaSonucu = WIFI_SCAN_FAILED;

static const char *wifiDurumMetni(wl_status_t s) {
  switch (s) {
    case WL_IDLE_STATUS:     return "bekliyor";
    case WL_NO_SSID_AVAIL:   return "ağ bulunamadı";
    case WL_CONNECT_FAILED:  return "bağlantı reddedildi (parola?)";
    case WL_CONNECTION_LOST: return "bağlantı kayboldu";
    case WL_DISCONNECTED:    return "bağlı değil";
    case WL_CONNECTED:       return "bağlı";
    default:                 return "bilinmiyor";
  }
}

static void wifiTaramaBaslat() {
  // Radyo kapatılmaz: disconnect(true) sonrası hemen başlatılan tarama başarısız oluyordu
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  WiFi.setHostname("kampus-" DUGUM_ID);
  WiFi.setAutoReconnect(false);      // yeniden bağlanmayı biz yönetiyoruz
  WiFi.setSleep(false);              // MQTT gecikmesi düşük kalsın
  // Bloklayan tarama (~7 sn): yalnızca bağlantı yokken çalışır, o sırada yayın da
  // yok. Async tarama kütüphanenin 6 sn sınırını sık aşıp "başarısız" dönüyordu.
  Serial.println("[WiFi] Ağlar taranıyor...");
  unsigned long bas = millis();
  taramaSonucu = WiFi.scanNetworks();
  Serial.printf("[WiFi] Tarama bitti: %d ağ, %lu ms.\n", taramaSonucu, millis() - bas);
  wifiDurum = WIFI_TARIYOR;
  wifiZaman = millis();
}

static void wifiBeklemeyeGec() {
  Serial.printf("[WiFi] %lu sn sonra tekrar taranacak.\n", wifiBekleme / 1000);
  atlananAglar = 0;
  wifiDurum = WIFI_BEKLIYOR;
  wifiZaman = millis();
}

// Tarama sonucundan denenecek ağı seçer; bilinen ağ görünmüyorsa -1,
// görünenlerin hepsi bu tur atlandıysa -2
static int agSec(int bulunan) {
  bool gorunur[AG_SAYISI] = {false};
  int rssi[AG_SAYISI];
  for (int j = 0; j < bulunan; j++) {
    String ssid = WiFi.SSID(j);
    for (int i = 0; i < AG_SAYISI; i++) {
      if (agTanimli(i) && ssid == AGLAR[i].ssid && (!gorunur[i] || WiFi.RSSI(j) > rssi[i])) {
        gorunur[i] = true;
        rssi[i] = WiFi.RSSI(j);
      }
    }
  }
  for (int i = 0; i < AG_SAYISI; i++) {
    if (gorunur[i]) {
      Serial.printf("[WiFi] Bilinen ağ %d görünüyor: '%s' (%d dBm)%s\n", i + 1, AGLAR[i].ssid,
                    rssi[i], (atlananAglar >> i) & 1 ? " — bu tur atlandı" : "");
    }
  }
  bool gorunenVar = false;
  for (int k = 0; k < AG_SAYISI; k++) {
    int i = (sonBasariliAg + k) % AG_SAYISI;
    gorunenVar |= gorunur[i];
    if (gorunur[i] && !((atlananAglar >> i) & 1)) return i;
  }
  return gorunenVar ? -2 : -1;
}

static void wifiBaglan(int i) {
  aktifAg = i;
  Serial.printf("[WiFi] Ağ %d '%s' ağına bağlanılıyor...\n", i + 1, AGLAR[i].ssid);
  WiFi.begin(AGLAR[i].ssid, AGLAR[i].parola);
#if WIFI_DUSUK_GUC
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
#endif
  wifiDurum = WIFI_BAGLANIYOR;
  wifiZaman = millis();
}

// Aktif ağı bu tur için atlar ve hemen yeniden tarar (MQTT de çağırır)
static void agAtla(const char *neden) {
  Serial.printf("[WiFi] Ağ %d bırakılıyor: %s. Diğer bilinen ağ denenecek.\n", aktifAg + 1, neden);
  if (aktifAg >= 0) atlananAglar |= 1 << aktifAg;
#if RF_AKTIF
  rfDurdur();
#endif
  WiFi.disconnect();
  wifiDurum = WIFI_BOSTA;
}

static void wifiDongu() {
  unsigned long simdi = millis();
  wl_status_t s = WiFi.status();

  switch (wifiDurum) {
    case WIFI_BOSTA:
      wifiTaramaBaslat();
      break;

    case WIFI_TARIYOR: {
      int16_t n = taramaSonucu;
      if (n < 0) {
        Serial.println("[WiFi] Tarama başarısız.");
        WiFi.scanDelete();
        wifiBeklemeyeGec();
        break;
      }
      int i = agSec(n);
      WiFi.scanDelete();
      if (i >= 0) {
        wifiBaglan(i);
      } else if (i == -2) {
        Serial.println("[WiFi] Görünen bilinen ağların hepsi bu tur denendi "
                       "(Mosquitto çalışıyor mu, bilgisayar aynı ağda mı?).");
        wifiBekleme = min(wifiBekleme * 2, WIFI_BEKLEME_MAX);
        wifiBeklemeyeGec();
      } else {
        Serial.printf("[WiFi] Denenecek bilinen ağ yok (%d ağ görüldü).\n", n);
        Serial.println("[WiFi] Hatırlatma: ESP32-S2 yalnızca 2.4 GHz ağlara bağlanır; "
                       "5 GHz, eduroam (kurumsal) ve tarayıcıda giriş isteyen ağlar çalışmaz. "
                       "iPhone'da Kişisel Erişim Noktası ekranı açık kalsın ve "
                       "'Uyumluluğu En Üst Düzeye Çıkar' açık olsun (2.4 GHz).");
        wifiBekleme = min(wifiBekleme * 2, WIFI_BEKLEME_MAX);
        wifiBeklemeyeGec();
      }
      break;
    }

    case WIFI_BAGLANIYOR:
      if (s == WL_CONNECTED) {
        wifiDurum = WIFI_BAGLI;
        wifiZaman = simdi;             // NTP bekleme süresi buradan sayılır
        wifiBekleme = 2000;
        Serial.printf("[WiFi] Bağlandı (ağ %d). IP: %s, sinyal: %d dBm\n", aktifAg + 1,
                      WiFi.localIP().toString().c_str(), WiFi.RSSI());
#if RF_AKTIF
        rfBaslat();
#endif
        if (!ntpBasladi) {
          configTzTime(TZ_ISTANBUL, NTP_SUNUCU1, NTP_SUNUCU2);
          ntpBasladi = true;
          Serial.println("[NTP] Saat isteniyor (tr.pool.ntp.org, pool.ntp.org)...");
        }
      } else if (simdi - wifiZaman >= WIFI_DENEME_MS) {
        Serial.printf("[WiFi] Bağlanamadı (%s).\n", wifiDurumMetni(s));
        agAtla("Wi-Fi bağlantısı kurulamadı");
      }
      break;

    case WIFI_BAGLI:
      if (s != WL_CONNECTED) {
        Serial.printf("[WiFi] Bağlantı koptu (%s). Yeniden taranacak.\n", wifiDurumMetni(s));
#if RF_AKTIF
        rfDurdur();
#endif
        WiFi.disconnect();
        wifiDurum = WIFI_BEKLIYOR;   // ağ atlanmaz: kısa kopmada aynı ağ yine önce denenir
        wifiZaman = simdi;
      }
      break;

    case WIFI_BEKLIYOR:
      if (simdi - wifiZaman >= wifiBekleme) wifiTaramaBaslat();
      break;
  }
}

static bool wifiBagli() { return wifiDurum == WIFI_BAGLI; }

// ============================================================
// MQTT
// ============================================================
static bool mqttBagliydi = false;
static unsigned long mqttSonDeneme = 0;
static unsigned long mqttBekleme = 0;    // ilk deneme hemen
static const unsigned long MQTT_BEKLEME_MAX = 30000;
// Bu kadar ardışık başarısız denemeden sonra broker bu ağda yok sayılır ve
// (ikinci ağ tanımlıysa) diğer ağa geçilir: bilgisayar başka ağda olabilir.
static const int MQTT_AG_DEGISTIR_HATA = 3;
static int mqttHataSayisi = 0;
static bool mdnsBasladi = false;
static char brokerAdres[40];

// Broker adresi: önce mDNS (<MQTT_MDNS>.local, IP ağdan ağa değişse de bulunur),
// çözülemezse bağlı ağın MQTT_HOST'u. Hiçbiri yoksa false.
static bool brokerAdresiBul() {
  if (MQTT_MDNS[0]) {
    if (!mdnsBasladi) mdnsBasladi = MDNS.begin("kampus-" DUGUM_ID);
    IPAddress ip = mdnsBasladi ? MDNS.queryHost(MQTT_MDNS, 2000) : IPAddress();
    if (ip != IPAddress()) {
      snprintf(brokerAdres, sizeof(brokerAdres), "%s", ip.toString().c_str());
      Serial.printf("[MQTT] mDNS: %s.local -> %s\n", MQTT_MDNS, brokerAdres);
      return true;
    }
    Serial.printf("[MQTT] mDNS: %s.local çözülemedi%s\n", MQTT_MDNS,
                  AGLAR[aktifAg].host[0] ? ", ağın MQTT_HOST'u kullanılacak" : "");
  }
  if (!AGLAR[aktifAg].host[0]) return false;
  snprintf(brokerAdres, sizeof(brokerAdres), "%s", AGLAR[aktifAg].host);
  return true;
}

static const char *mqttHataMetni(lwmqtt_err_t hata, lwmqtt_return_code_t kod) {
  switch (kod) {
    case LWMQTT_UNACCEPTABLE_PROTOCOL: return "protokol kabul edilmedi";
    case LWMQTT_IDENTIFIER_REJECTED:   return "istemci kimliği reddedildi";
    case LWMQTT_SERVER_UNAVAILABLE:    return "broker hizmet vermiyor";
    case LWMQTT_BAD_USERNAME_OR_PASSWORD: return "kullanıcı adı/parola hatalı";
    case LWMQTT_NOT_AUTHORIZED:        return "yetkisiz (kullanıcı adı/parola?)";
    default: break;
  }
  switch (hata) {
    case LWMQTT_NETWORK_FAILED_CONNECT:
      return "broker'a ulaşılamadı (IP/port, Mosquitto, güvenlik duvarı 8883) ya da "
             "sertifika doğrulanamadı";
    case LWMQTT_NETWORK_TIMEOUT:       return "zaman aşımı";
    case LWMQTT_PONG_TIMEOUT:          return "ping yanıtı gelmedi";
    case LWMQTT_CONNECTION_DENIED:     return "bağlantı reddedildi";
    default:                           return "bilinmeyen hata";
  }
}

static bool yayinla(const char *konu, JsonDocument &doc) {
  char yuk[320];
  if (!imzaliYuk(konu, doc, yuk, sizeof(yuk))) {
    Serial.printf("[MQTT] !! İMZALANAMADI, yayınlanmadı: %s\n", konu);
    return false;
  }
  bool ok = mqtt.publish(konu, yuk, false, 1);   // retain yok, QoS 1
  Serial.printf("[MQTT] %s %s %s\n", ok ? "->" : "!! YAYINLANAMADI", konu, yuk);
  return ok;
}

static void durumYayinla() {
  JsonDocument doc;
  doc["dugum"] = DUGUM_ID;
  doc["durum"] = "online";
  doc["zaman"] = zamanDamgasi();
  doc["lwt"] = lwtSayac;             // backend bu bağlantının LWT'sini yalnızca bu sayaçla kabul eder
  yayinla(KONU_DURUM, doc);
}

static const char *yenidenBaslatmaNedeni() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:   return "guc";
    case ESP_RST_EXT:       return "harici";
    case ESP_RST_SW:        return "yazilim";
    case ESP_RST_PANIC:     return "panik";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:       return "watchdog";
    case ESP_RST_DEEPSLEEP: return "uyku";
    case ESP_RST_BROWNOUT:  return "gerilim";
    default:                return "bilinmiyor";
  }
}

static unsigned long sonSaglik = 0;

static void saglikYayinla() {
  sonSaglik = millis();
  JsonDocument doc;
  doc["dugum"] = DUGUM_ID;
  doc["rssi"] = WiFi.RSSI();
  doc["uptime"] = (long long)(esp_timer_get_time() / 1000000LL);  // millis() 49 günde taşar
  doc["bos_bellek"] = ESP.getFreeHeap();
  doc["surum"] = FIRMWARE_SURUM;
  doc["ip"] = WiFi.localIP().toString();
  doc["yeniden_baslatma"] = yenidenBaslatmaNedeni();
  doc["imza_us"] = imzaSayisi ? imzaToplamUs / imzaSayisi : 0;   // ortalama imza süresi
  doc["zaman"] = zamanDamgasi();
  yayinla(KONU_SAGLIK, doc);
  Serial.printf("[IMZA] %lu imza, ort. %lu us, en çok %lu us; sayaç %llu, NVS yazma %lu, hata %lu; "
                "boş bellek %u B\n", imzaSayisi, imzaSayisi ? imzaToplamUs / imzaSayisi : 0,
                imzaEnCokUs, sayac, nvsYazma, nvsHata, ESP.getFreeHeap());
}

static void saglikDongu() {
  if (mqtt.connected() && millis() - sonSaglik >= SAGLIK_ARALIGI_MS) saglikYayinla();
}

static void olcumYayinla(const char *sensor, int deger) {
  char konu[64];
  snprintf(konu, sizeof(konu), KONU_ONEK "%s", sensor);
  JsonDocument doc;
  doc["dugum"] = DUGUM_ID;
  doc["sensor"] = sensor;
  doc["deger"] = deger;
  doc["zaman"] = zamanDamgasi();
  yayinla(konu, doc);
}

// LWT her bağlantı denemesinde yeni sayaçla imzalanır. Broker onu kart koptuğunda,
// sonraki yayınlardan sonra iletir; sayacı onlardan küçük kalacağı için backend LWT'yi
// yalnızca "online" mesajının "lwt" alanında bildirilen sayaçla, bir kez kabul eder.
static bool lwtHazirla() {
  JsonDocument lwt;
  lwt["dugum"] = DUGUM_ID;
  lwt["durum"] = "offline";
  lwt["zaman"] = 0;                  // yük bağlanırken sabitlenir (SOZLESMELER §3)
  if (!imzaliYuk(KONU_DURUM, lwt, lwtYuku, sizeof(lwtYuku))) return false;
  lwtSayac = lwt["sayac"].as<uint64_t>();
  mqtt.setWill(KONU_DURUM, lwtYuku, false, 1);
  return true;
}

static void mqttHazirla() {
  agIstemci.setHandshakeTimeout(TLS_ZAMAN_ASIMI_SN);
  snprintf(istemciId, sizeof(istemciId), ISTEMCI_ONEK "%s", DUGUM_ID);
  mqtt.begin(agIstemci);             // adres her denemede brokerAdresiBul() ile
  mqtt.setKeepAlive(MQTT_KEEPALIVE_SN);
  mqtt.setCleanSession(true);
  mqtt.setTimeout(MQTT_ZAMAN_ASIMI_MS);
}

static void mqttDongu() {
  if (!wifiBagli()) {
    if (mqttBagliydi) {
      Serial.println("[MQTT] Wi-Fi gittiği için MQTT bağlantısı düştü.");
      mqttBagliydi = false;
    }
    mqttBekleme = 0;                 // yeni ağda ilk deneme hemen
    mqttHataSayisi = 0;
    return;
  }

  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }

  if (mqttBagliydi) {
    Serial.printf("[MQTT] Broker bağlantısı koptu (%s). Yeniden bağlanılacak.\n",
                  mqttHataMetni(mqtt.lastError(), mqtt.returnCode()));
    mqttBagliydi = false;
    mqttBekleme = 0;
    mqttSonDeneme = millis();
  }

  if (millis() - mqttSonDeneme < mqttBekleme) return;
  if (time(nullptr) < GECERLI_EPOCH && millis() - wifiZaman < NTP_BEKLEME_MS) return;
  mqttSonDeneme = millis();

  // Tek deneme en fazla ~MQTT_ZAMAN_ASIMI_MS sürer (TCP + CONNACK); döngü
  // bunun dışında hiç beklemez, denemeler arası bekleme millis() ile.
  bool baglandi = false;
  bool adresVar = brokerAdresiBul();
  bool lwtVar = adresVar && lwtHazirla();
  if (adresVar && !lwtVar) {
    Serial.println("[MQTT] LWT imzalanamadı, bağlanılmıyor.");
  } else if (adresVar) {
    mqtt.setHost(brokerAdres, MQTT_PORT);
    Serial.printf("[MQTT] %s:%d adresine bağlanılıyor (istemci: %s)...\n",
                  brokerAdres, MQTT_PORT, istemciId);
    baglandi = mqtt.connect(istemciId, MQTT_KULLANICI, MQTT_PAROLA);
  } else {
    Serial.printf("[MQTT] Ağ %d için broker adresi yok (mDNS çözülemedi, MQTT_HOST%s boş).\n",
                  aktifAg + 1, aktifAg == 0 ? "" : "2");
  }
  if (baglandi) {
    mqttBagliydi = true;
    mqttBekleme = 0;
    mqttHataSayisi = 0;
    sonBasariliAg = aktifAg;         // sonraki taramada bu ağ önce denenir
    atlananAglar = 0;
    Serial.printf("[TLS] %s, %s; TCP + el sıkışma %lu ms, boş bellek %u B (en düşük %u B)\n",
                  mbedtls_ssl_get_version(agIstemci.oturum()),
                  agIstemci.tarihDenetlendi ? "sertifika tarihi geçerli" : "saat yok, tarih denetlenmedi",
                  agIstemci.elSikismaMs, ESP.getFreeHeap(), ESP.getMinFreeHeap());
    Serial.println("[MQTT] Bağlandı (LWT kuruldu: offline, QoS 1).");
    durumYayinla();
    saglikYayinla();                 // bağlanınca hemen, sonra 30 sn'de bir
    return;
  }
  mqttHataSayisi++;
  bool ikinciAgVar = agTanimli(0) && agTanimli(1);
  if (ikinciAgVar && mqttHataSayisi >= MQTT_AG_DEGISTIR_HATA) {
    Serial.printf("[MQTT] Ağ %d'de broker'a %d denemede ulaşılamadı (bilgisayar başka ağda olabilir).\n",
                  aktifAg + 1, mqttHataSayisi);
    agAtla("broker bulunamadı");
    return;
  }
  mqttBekleme = mqttBekleme == 0 ? 2000 : min(mqttBekleme * 2, MQTT_BEKLEME_MAX);
  Serial.printf("[MQTT] Bağlanamadı: %s. %lu sn sonra tekrar.\n",
                !adresVar ? "adres yok" : !lwtVar ? "imza hazır değil"
                          : mqttHataMetni(mqtt.lastError(), mqtt.returnCode()),
                mqttBekleme / 1000);
}

// ============================================================
// Ağ Tanıklığı: .../rf yayını ve "0" butonu (1.5.0; kalıcı kalibrasyon 1.5.1)
// ============================================================
#if RF_AKTIF
static const char *KONU_RF = KONU_ONEK "rf";

static void rfYayinla() {
  const RfDurum &r = rfDurum();
  JsonDocument doc;
  doc["dugum"] = DUGUM_ID;
  doc["skor"] = r.pencereGecerli ? lround(r.skor * 1000) / 1000.0 : 0.0;
  doc["esik"] = r.kal == RF_KAL_TAMAM ? lround(r.esik * 1000) / 1000.0 : 0.0;
  doc["hareket"] = r.hareket && r.pencereGecerli ? 1 : 0;
  doc["kalibrasyon"] = rfKalMetni(r.kal);
  if (r.kal == RF_KAL_SURUYOR) doc["kal_kalan"] = r.kalKalanSn;
  // İmzalı tanık kalitesi (SOZLESMELER §3.2): hepsi HMAC kapsamında, backend denetler
  doc["kalibrasyon_id"] = rfKalKimligi();
  // Kalıcı kalibrasyon (1.5.1): kaynak ve kayıtlı kalibrasyonun ortama uyumu (HMAC kapsamında)
  doc["kal_kaynak"] = rfKaynakMetni(r.kaynak);
  doc["kal_zaman"] = r.kalZaman;
  doc["kal_uyum"] = rfUyumMetni(r.uyum);
  doc["yontem"] = "csi";
  doc["paket"] = r.paket;
  doc["gecerli_ornek"] = r.gecerli;
  doc["beklenen_ornek"] = r.beklenen;
  doc["rssi_medyan"] = r.rssiMedyan;
  // Gecikme ölçümü (scripts/tanik_deneme.py): CSI → skor kartta, skor → backend NTP saatiyle
  doc["pencere_ms"] = r.pencereMs;
  doc["hesap_us"] = r.hesapUs;
  doc["zaman"] = zamanDamgasi();
  struct timeval tv;
  gettimeofday(&tv, nullptr);
  doc["zaman_ms"] = tv.tv_sec >= GECERLI_EPOCH ? (long long)tv.tv_sec * 1000 + tv.tv_usec / 1000 : 0LL;
  char yuk[640];
  if (!imzaliYuk(KONU_RF, doc, yuk, sizeof(yuk))) {
    Serial.println("[RF] !! İMZALANAMADI, yayınlanmadı");
    return;
  }
  // Her saniye yayın: seri çıktıyı boğmasın diye satır yazılmaz (3 sn'lik satırda skor görünür)
  if (!mqtt.publish(KONU_RF, yuk, false, 1)) Serial.println("[RF] !! YAYINLANAMADI");
}

static void rfDonguIsle() {
  if (rfDongu() && mqtt.connected()) rfYayinla();
}

static void butonDongu() {
  static unsigned long basildi = 0;
  static bool tetiklendi = false;
  bool basili = digitalRead(PIN_BUTON) == LOW;
  if (!basili) {
    basildi = 0;
    tetiklendi = false;
    return;
  }
  if (basildi == 0) basildi = millis();
  if (!tetiklendi && millis() - basildi >= BUTON_UZUN_MS) {
    tetiklendi = true;
    Serial.println("[RF] \"0\" butonu 3 sn basılı: yeniden kalibrasyon (bitince NVS'ye kaydedilir).");
    rfKalibrasyonBaslat();
    ledFlas();
  }
}
#endif

// ============================================================
// Sensörler
// ============================================================
// Tur içinde görülen hareket/alev bir sonraki yayına kadar tutulur: 3 sn'lik
// pencerede kısa bir darbe kaçmasın (sahte üreteç de turda 0/1 yayınlar).
static bool hareketTur = false;
static bool alevTur = false;
static bool pirOnceki = false;
static bool alevOnceki = false;
static bool dumanOnceki = false;

static bool isinmaBitti() { return millis() >= ISINMA_MS; }

#if MQ2_AKTIF
static int mq2Oku() {
  uint32_t toplam = 0;
  for (int i = 0; i < ADC_ORNEK_SAYI; i++) toplam += analogRead(PIN_MQ2);
  return (int)(toplam / ADC_ORNEK_SAYI);
}
#endif

#if ALEV_AKTIF
static bool alevVar() {
  bool seviye = digitalRead(PIN_ALEV);
  return ALEV_AKTIF_DUSUK ? !seviye : seviye;
}
#endif

static void sensorHazirla() {
#if PIR_AKTIF
  pinMode(PIN_PIR, INPUT_PULLDOWN);
#endif
#if ALEV_AKTIF
  pinMode(PIN_ALEV, INPUT);
#endif
#if MQ2_AKTIF
  analogReadResolution(ADC_COZUNURLUK);
  analogSetPinAttenuation(PIN_MQ2, ADC_11db);   // ~0–2.5 V ölçüm aralığı
#endif
  Serial.printf("[SENSOR] PIR (GPIO %d): %s | MQ-2 (GPIO %d): %s | Alev (GPIO %d): %s\n",
                PIN_PIR, PIR_AKTIF ? "açık" : "KAPALI",
                PIN_MQ2, MQ2_AKTIF ? "açık" : "KAPALI",
                PIN_ALEV, ALEV_AKTIF ? "açık" : "KAPALI");
}

// Her döngüde: anlık olayları yakala (tur bayrağı + LED)
static void sensorTara() {
  if (!isinmaBitti()) return;
#if PIR_AKTIF
  bool pir = digitalRead(PIN_PIR) == HIGH;
  if (pir) hareketTur = true;
  if (pir && !pirOnceki) {
    Serial.println("[SENSOR] Hareket algılandı (PIR HIGH)");
    ledFlas();
  }
  pirOnceki = pir;
#endif
#if ALEV_AKTIF
  bool alev = alevVar();
  if (alev) alevTur = true;
  if (alev && !alevOnceki) {
    Serial.println("[SENSOR] ALEV algılandı");
    ledFlas();
  }
  alevOnceki = alev;
#endif
}

static unsigned long sonTur = 0;
static unsigned long sonGeriSayim = 0;

static void turDongu() {
  unsigned long simdi = millis();

  // Isınma geri sayımı (alev ısınma beklemez)
  if (!isinmaBitti()) {
    if ((PIR_AKTIF || MQ2_AKTIF) && simdi - sonGeriSayim >= 5000) {
      sonGeriSayim = simdi;
      Serial.printf("[ISINMA] PIR/MQ-2 ısınıyor: %lu sn kaldı (bu sürede yayınlanmaz)\n",
                    (ISINMA_MS - simdi + 999) / 1000);
    }
  }

  if (simdi - sonTur < YAYIN_ARALIGI_MS) return;
  sonTur = simdi;

  bool yayin = mqtt.connected();
  bool isindi = isinmaBitti();

  // sahte_veri.py ile aynı sıra: duman, hareket, alev
#if MQ2_AKTIF
  if (isindi) {
    int duman = mq2Oku();
    Serial.printf("[SENSOR] MQ-2 ham=%d (%d örnek ort.)%s\n", duman, ADC_ORNEK_SAYI,
                  duman > LED_ESIK_DUMAN ? " (eşik üstü)" : "");
    bool dumanAlarm = duman > LED_ESIK_DUMAN;
    if (dumanAlarm && !dumanOnceki) ledFlas();
    dumanOnceki = dumanAlarm;
    if (yayin) olcumYayinla("duman", duman);
  }
#endif
#if PIR_AKTIF
  if (isindi) {
    int hareket = (hareketTur || digitalRead(PIN_PIR) == HIGH) ? 1 : 0;
    hareketTur = false;
#if RF_AKTIF
    const RfDurum &r = rfDurum();
    Serial.printf("[SENSOR] PIR pin=%s -> hareket=%d | RF skor=%.3f eşik=%.3f hareket=%d "
                  "kalibrasyon=%s(%s, %s, uyum=%s)%s örnek=%u/%u rssi=%d\n",
                  digitalRead(PIN_PIR) ? "HIGH" : "LOW", hareket, r.skor, r.esik, r.hareket ? 1 : 0,
                  rfKalMetni(r.kal), rfKalKimligi(), rfKaynakMetni(r.kaynak), rfUyumMetni(r.uyum),
                  r.hazir ? "" : " (CSI yok)", r.gecerli, r.beklenen, r.rssiMedyan);
#else
    Serial.printf("[SENSOR] PIR pin=%s -> hareket=%d\n",
                  digitalRead(PIN_PIR) ? "HIGH" : "LOW", hareket);
#endif
    if (yayin) olcumYayinla("hareket", hareket);
  }
#endif
#if ALEV_AKTIF
  {
    int alev = (alevTur || alevVar()) ? 1 : 0;
    alevTur = false;
    Serial.printf("[SENSOR] Alev DO=%s -> alev=%d\n",
                  digitalRead(PIN_ALEV) ? "HIGH" : "LOW", alev);
    if (yayin) olcumYayinla("alev", alev);
  }
#endif
  if (!yayin && (isindi || ALEV_AKTIF)) {
    Serial.println("[MQTT] Bağlı değil, bu tur yayınlanmadı.");
  }
}

// ============================================================
// Teşhis modu: ağsız, ham pin seviyeleri
// ============================================================
#if TESHIS_MODU
static void teshisDongu() {
  static unsigned long son = 0;
  if (millis() - son < 500) return;
  son = millis();

  char satir[256];
  int n = snprintf(satir, sizeof(satir), "[TESHIS] D:");
  for (int p = 1; p <= 14; p++) {
    pinMode(p, p == PIN_PIR ? INPUT_PULLDOWN : INPUT);
    n += snprintf(satir + n, sizeof(satir) - n, " %d=%d", p, digitalRead(p));
  }
  n += snprintf(satir + n, sizeof(satir) - n, " | A:");
  for (int p = 1; p <= 10; p++) {
    n += snprintf(satir + n, sizeof(satir) - n, " %d=%d", p, analogRead(p));
  }
  Serial.println(satir);
  digitalWrite(PIN_LED, (millis() / 500) % 2);
}
#endif

// ============================================================
void setup() {
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);          // seri monitör açık değilse yazma beklemesin
  // USB CDC'nin bilgisayarda açılması için en fazla 2 sn (yalnızca açılışta)
  unsigned long bas = millis();
  while (!Serial && millis() - bas < 2000) delay(10);

  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  Serial.println();
  Serial.println("==============================================");
  Serial.println(" Kampüs Güvenlik — ESP32-S2 düğümü: " DUGUM_ID);
  Serial.println("==============================================");

#if TESHIS_MODU
  analogReadResolution(ADC_COZUNURLUK);
  analogSetAttenuation(ADC_11db);
  Serial.println("[TESHIS] Teşhis modu: Wi-Fi/MQTT kapalı. Her 500 ms GPIO 1-14 dijital, 1-10 analog.");
#else
  sensorHazirla();
#if RF_AKTIF
  pinMode(PIN_BUTON, INPUT_PULLUP);
  rfKayitliYukle();                  // kayıt yoksa Wi-Fi bağlanınca 30 sn kalibrasyon (rfBaslat)
#endif
  imzaHazirla();
  mqttHazirla();
  if (PIR_AKTIF || MQ2_AKTIF) {
    Serial.printf("[ISINMA] PIR/MQ-2 ilk %lu sn yayınlanmayacak.\n", ISINMA_MS / 1000);
  }
#endif
}

void loop() {
#if TESHIS_MODU
  teshisDongu();
#else
  wifiDongu();
  mqttDongu();
  sensorTara();
  turDongu();
#if RF_AKTIF
  rfDonguIsle();
  butonDongu();
#endif
  saglikDongu();
  ledGuncelle(wifiBagli() && mqtt.connected());
#endif
}
