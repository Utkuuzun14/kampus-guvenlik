/*
 * Ağ Tanıklığı — CSI hareket skoru (firmware 1.5.0)
 *
 * Yöntem (adım 0 denemesinde ölçüldü: ağ geçidine 50 Hz ping → saniyede ~50 CSI paketi):
 *  - Geri çağırma (Wi-Fi görevi) yalnızca erişim noktasının MAC'inden gelen paketin ham
 *    LLTF verisini (128 bayt = 64 alt taşıyıcı × {sanal, gerçek}) halkaya kopyalar. Hesap yok.
 *  - Ana döngü saniyede bir halkayı alır ve pencereyi işler:
 *      1. Her paket için 51 alt taşıyıcının genliği (2..26, 38..63; DC ve koruma bantları hariç),
 *         paketin ortalama genliğine bölünür → otomatik kazanç (AGC) değişimi sönümlenir.
 *      2. Aykırı paket filtresi: paketin pencere ortalamasından ortalama mutlak uzaklığı,
 *         uzaklıkların medyanının RF_AYKIRI_KAT katını aşarsa paket atılır.
 *      3. Kalan paketlerle her alt taşıyıcının zaman içindeki standart sapması; bunların
 *         MEDYANI = ham dalgalanma (tek alt taşıyıcıdaki parazit skoru şişirmez).
 *      4. skor = 1 - exp(-ham / RF_SKOR_OLCEK) (0–1).
 *  - Kalibrasyon: sabit odada RF_KALIBRASYON_SN geçerli pencere; eşik = medyan + RF_ESIK_MAD_KAT
 *    × 1.4826 × MAD (gürbüz "ortalama + k·σ"), en az medyanın RF_ESIK_MEDYAN_KAT katı, skora
 *    çevrilip [RF_ESIK_EN_AZ, RF_ESIK_EN_COK] aralığına kırpılır.
 *  - Hareket sırasında referans güncellenmez: PIR son RF_KAL_PIR_SUSKU_MS içinde HIGH olduysa
 *    pencere kalibrasyona alınmaz (atlanır). Medyan/MAD, PIR'ın görmediği alandaki hareketin
 *    kirlettiği az sayıda pencereye karşı da gürbüzdür. RF_KAL_EN_UZUN_SN içinde yeterli temiz
 *    pencere toplanamazsa kalibrasyon "gecersiz" olur (hareket=0, RF_KAL_TEKRAR_SN sonra yeniden).
 *    Kalibrasyon bitince eşik sabittir; çalışma sırasında uyarlamalı güncelleme yapılmaz.
 *
 * Kalıcı kalibrasyon (1.5.1):
 *  - Kalibrasyon bitince eşik, sabit oda ham medyanı/MAD'ı, ham eşik, kalibrasyon kimliği ve zaman
 *    damgası NVS'nin "rfkal" alanına tek kayıt olarak yazılır (imza sayacının "imza" alanına
 *    dokunulmaz). Açılışta geçerli kayıt varsa kalibrasyon YAPILMAZ, kayıtlı eşik kullanılır
 *    (kaynak "kayitli"); kayıt yoksa ya da bozuksa 1.5.0 gibi 30 sn kalibrasyon yapılıp kaydedilir
 *    (kaynak "yeni"). "0" butonu 3 sn → yeni kalibrasyon, bitince kaydın üzerine yazılır.
 *  - Uyum denetimi (yalnız kayıtlı kalibrasyonda): ilk RF_ISINMA_SN geçerli pencere atlanır, PIR'ın
 *    son RF_KAL_PIR_SUSKU_MS içinde HIGH olduğu pencereler değerlendirilmez (gerçek hareket).
 *      "uygun"   : RF_UYUM_SAKIN (10) ardışık pencere skor < eşik. Kayıtlı eşik bu ortamın sakin
 *                  taban gürültüsünün üstünde demektir.
 *      "uymuyor" : son RF_UYUM_SN (60) PIR'sız pencerenin en az %75'i eşik üstünde. Gerekçe: eşik,
 *                  kalibrasyon ortamında medyan + 4 × gürbüz σ (1,4826·MAD) idi; sakin ve uyan bir
 *                  ortamda tek pencerenin eşiği aşması nadirdir (normal
 *                  dağılımda ~%0,003; CSI'nin kalın kuyruklarıyla da birkaç yüzdeyi geçmemeli).
 *                  60 sn'nin 45'inde aşılması, 60 sn'lik medyanın kayıtlı tabanın 4 σ'dan çok
 *                  üstüne çıktığı, yani taban gürültüsünün değiştiği anlamına gelir (başka oda,
 *                  telefon/kart yeri değişti, metal yüzey). PIR'ın görmediği gerçek hareket bu
 *                  kadar sürekli olamaz; olursa da yanlış uyarı yalnızca "tanık zayıf" demektir.
 *      Arada kalan durum (eşik üstü %75'ten az ama 10 ardışık sakin pencere yok) "denetleniyor"
 *      kalır. "denetleniyor" ve "uymuyor" iken backend örnekleri geçersiz sayar (tanık zayıf):
 *      kayıtlı eşik bu ortamda doğrulanmadan ne "hareket var" ne "hareket yok" kanıtı üretilir,
 *      yani sahte uyuşmazlık çıkmaz. "uymuyor" iken hareket=0 yayınlanır; sonra 10 ardışık sakin
 *      pencere görülürse (ortam sakinleşti) "uygun"a döner. Kalıcı çözüm: "0" 3 sn.
 */
#include "rf_tanik.h"

#include <WiFi.h>
#include <esp_wifi.h>
#include <ping/ping_sock.h>
#include <math.h>
#include <esp_timer.h>
#include <Preferences.h>
#include <time.h>

#include "pinler.h"

#define HALKA 64              // 50 Hz'de ~1,3 sn: 1 sn'lik pencereye yeter
#define CSI_BAYT 128          // LLTF
#define ALT_TASIYICI 51
#define EN_AZ_PAKET 10        // daha azsa pencere geçersiz (skor güncellenmez)
#define NVS_ALAN "rfkal"      // imza sayacının "imza" alanından ayrı
#define NVS_ANAHTAR "kal"
#define SAAT_GECERLI 1700000000UL

// NVS kaydı (1.5.1). Alan sırası/boyutu değişirse RF_KAYIT_SURUM artırılmalı.
struct RfKayit {
  uint32_t surum;
  float olcek;          // RF_SKOR_OLCEK: farklıysa skorlar karşılaştırılamaz, kayıt geçersiz
  float esik;           // skor eşiği (0–1)
  float esikHam;
  float medyan;         // sabit oda ham medyanı
  float mad;
  uint32_t zaman;       // epoch sn, saat yoksa 0
  uint16_t pencere;     // kalibrasyondaki geçerli pencere
  uint16_t atlanan;     // PIR yüzünden atlanan pencere
  char kimlik[12];      // kalibrasyon_id
};

static portMUX_TYPE halkaKilit = portMUX_INITIALIZER_UNLOCKED;
static int8_t halka[HALKA][CSI_BAYT];
static int8_t halkaRssi[HALKA];
static uint32_t halkaMs[HALKA];        // paketin alındığı an (esp_timer, ms)
static uint16_t halkaYaz = 0;          // toplam yazılan (taşma serbest)
static uint16_t halkaOku = 0;          // ana döngünün en son aldığı
static uint8_t apMac[6];
static volatile bool csiAcik = false;
static volatile uint32_t digerKaynak = 0;

static esp_ping_handle_t ping = nullptr;
static bool csiKuruldu = false;

static RfDurum durum = {};
static float kalHam[RF_KALIBRASYON_SN];
static uint16_t kalSay = 0;
static unsigned long sonPencere = 0;
static unsigned long kalBasMs = 0;       // kalibrasyon başlangıcı
static unsigned long gecersizMs = 0;     // "gecersiz" olduğu an
static unsigned long sonPirMs = 0;       // son PIR=HIGH
static bool pirGoruldu = false;

// Pencere çalışma alanı (statik: yığına binmesin)
static int8_t kopya[HALKA][CSI_BAYT];
static int8_t kopyaRssi[HALKA];
static uint32_t enEskiMs = 0;
static char kalKimlik[12] = "";
static bool zamanBekliyor = false;     // kalibrasyon saat gelmeden bitti: zaman sonra yazılacak
static uint16_t isinmaKalan = 0;       // uyum denetimine alınmayacak geçerli pencere
static bool uyumUstHalka[RF_UYUM_SN];  // son RF_UYUM_SN PIR'sız pencere: eşik üstü mü
static float uyumHamHalka[RF_UYUM_SN];
static uint16_t uyumYaz = 0;
static float norm[HALKA][ALT_TASIYICI];
static float uzak[HALKA];
static float gecici[HALKA > ALT_TASIYICI ? HALKA : ALT_TASIYICI];

static inline int altTasiyiciIndeks(int j) { return j < 25 ? 2 + j : 38 + (j - 25); }

static void IRAM_ATTR csiGeri(void *, wifi_csi_info_t *d) {
  if (!csiAcik || !d || !d->buf || d->len < CSI_BAYT) return;
  if (memcmp(d->mac, apMac, 6) != 0) { digerKaynak++; return; }
  portENTER_CRITICAL(&halkaKilit);
  memcpy(halka[halkaYaz % HALKA], d->buf, CSI_BAYT);
  halkaRssi[halkaYaz % HALKA] = d->rx_ctrl.rssi;
  halkaMs[halkaYaz % HALKA] = (uint32_t)(esp_timer_get_time() / 1000);
  halkaYaz++;
  portEXIT_CRITICAL(&halkaKilit);
}

static void pingYok(esp_ping_handle_t, void *) {}

const char *rfKalMetni(RfKalibrasyon k) {
  switch (k) {
    case RF_KAL_SURUYOR: return "suruyor";
    case RF_KAL_TAMAM:   return "tamam";
    case RF_KAL_GECERSIZ: return "gecersiz";
    default:             return "yok";
  }
}

const RfDurum &rfDurum() { return durum; }

const char *rfKalKimligi() { return kalKimlik; }

const char *rfKaynakMetni(RfKaynak k) {
  switch (k) {
    case RF_KAYNAK_KAYITLI: return "kayitli";
    case RF_KAYNAK_YENI:    return "yeni";
    default:                return "yok";
  }
}

const char *rfUyumMetni(RfUyum u) {
  switch (u) {
    case RF_UYUM_DENETLENIYOR: return "denetleniyor";
    case RF_UYUM_UYGUN:        return "uygun";
    case RF_UYUM_UYMUYOR:      return "uymuyor";
    default:                   return "yok";
  }
}

static uint32_t saatSn() {
  time_t t = time(nullptr);
  return t >= (time_t)SAAT_GECERLI ? (uint32_t)t : 0;
}

static bool kayitYaz() {
  RfKayit k = {};
  k.surum = RF_KAYIT_SURUM;
  k.olcek = RF_SKOR_OLCEK;
  k.esik = durum.esik;
  k.esikHam = durum.esikHam;
  k.medyan = durum.refMedyan;
  k.mad = durum.refMad;
  k.zaman = durum.kalZaman;
  k.pencere = kalSay;
  k.atlanan = durum.kalAtlanan;
  strncpy(k.kimlik, kalKimlik, sizeof(k.kimlik) - 1);
  Preferences p;
  if (!p.begin(NVS_ALAN, false)) {
    Serial.println("[RF] !! NVS (rfkal) açılamadı: kalibrasyon kaydedilmedi");
    return false;
  }
  bool ok = p.putBytes(NVS_ANAHTAR, &k, sizeof(k)) == sizeof(k);
  p.end();
  Serial.printf("[RF] Kalibrasyon %s NVS'ye %s (zaman %lu)\n", kalKimlik,
                ok ? "kaydedildi" : "KAYDEDİLEMEDİ", (unsigned long)k.zaman);
  return ok;
}

static void uyumSifirla() {
  durum.uyumPencere = durum.uyumUst = durum.uyumArdisik = 0;
  uyumYaz = 0;
}

bool rfKayitliYukle() {
  RfKayit k = {};
  Preferences p;
  if (!p.begin(NVS_ALAN, true)) {          // alan hiç yoksa salt okunur açılış başarısız: kayıt yok
    Serial.println("[RF] NVS'de kayıtlı kalibrasyon yok: açılışta kalibrasyon yapılacak.");
    return false;
  }
  size_t n = p.getBytesLength(NVS_ANAHTAR) == sizeof(k) ? p.getBytes(NVS_ANAHTAR, &k, sizeof(k)) : 0;
  p.end();
  k.kimlik[sizeof(k.kimlik) - 1] = '\0';
  bool gecerli = n == sizeof(k) && k.surum == RF_KAYIT_SURUM && k.olcek == RF_SKOR_OLCEK &&
                 isfinite(k.esik) && k.esik >= RF_ESIK_EN_AZ && k.esik <= RF_ESIK_EN_COK &&
                 isfinite(k.esikHam) && k.esikHam > 0 && isfinite(k.medyan) && k.medyan >= 0 &&
                 isfinite(k.mad) && k.mad >= 0 && k.kimlik[0] != '\0';
  if (!gecerli) {
    Serial.printf("[RF] NVS kalibrasyon kaydı geçersiz/eski (boyut %u, sürüm %lu): yeniden "
                  "kalibrasyon yapılacak.\n", (unsigned)n, (unsigned long)k.surum);
    return false;
  }
  durum.esik = k.esik;
  durum.esikHam = k.esikHam;
  durum.refMedyan = k.medyan;
  durum.refMad = k.mad;
  durum.kalZaman = k.zaman;
  strncpy(kalKimlik, k.kimlik, sizeof(kalKimlik) - 1);
  durum.kal = RF_KAL_TAMAM;
  durum.kalKalanSn = 0;
  durum.kaynak = RF_KAYNAK_KAYITLI;
  durum.uyum = RF_UYUM_DENETLENIYOR;
  zamanBekliyor = k.zaman == 0;
  isinmaKalan = RF_ISINMA_SN;
  uyumSifirla();
  Serial.printf("[RF] Kayıtlı kalibrasyon %s kullanılıyor (zaman %lu): eşik %.3f, ham medyan %.4f, "
                "MAD %.4f. Kalibrasyon yapılmadı; ilk %d sn ısınma, sonra ortama uyum denetimi.\n",
                kalKimlik, (unsigned long)k.zaman, k.esik, k.medyan, k.mad, RF_ISINMA_SN);
  return true;
}

void rfKalibrasyonBaslat() {
  kalSay = 0;
  kalBasMs = millis();
  durum.kalAtlanan = 0;
  durum.kal = RF_KAL_SURUYOR;
  durum.kalKalanSn = RF_KALIBRASYON_SN;
  durum.hareket = false;
  durum.kalNo++;
  durum.kaynak = RF_KAYNAK_YENI;
  durum.uyum = RF_UYUM_YOK;
  durum.kalZaman = 0;
  zamanBekliyor = false;
  uyumSifirla();
  snprintf(kalKimlik, sizeof(kalKimlik), "%08lx", (unsigned long)esp_random());
  Serial.printf("[RF] Kalibrasyon %lu (%s) başladı: %d sn kart-telefon hattında hareket olmasın.\n",
                (unsigned long)durum.kalNo, kalKimlik, RF_KALIBRASYON_SN);
}

void rfBaslat() {
  memcpy(apMac, WiFi.BSSID(), 6);
  if (!csiKuruldu) {
    wifi_csi_config_t cfg = {};
    cfg.lltf_en = true;            // yalnızca LLTF: her OFDM pakette var, 128 bayt
    cfg.htltf_en = false;
    cfg.stbc_htltf2_en = false;
    cfg.ltf_merge_en = false;
    cfg.channel_filter_en = false; // komşu alt taşıyıcılar bağımsız kalsın
    cfg.manu_scale = false;
    cfg.shift = 0;
    esp_err_t e1 = esp_wifi_set_csi_config(&cfg);
    esp_err_t e2 = esp_wifi_set_csi_rx_cb(csiGeri, nullptr);
    esp_err_t e3 = esp_wifi_set_csi(true);
    csiKuruldu = e1 == ESP_OK && e2 == ESP_OK && e3 == ESP_OK;
    Serial.printf("[RF] CSI %s (config=%s, cb=%s, ac=%s)\n", csiKuruldu ? "açık" : "AÇILAMADI",
                  esp_err_to_name(e1), esp_err_to_name(e2), esp_err_to_name(e3));
    if (!csiKuruldu) return;
  }
  // Önce önceki bağlantının ping oturumunu kapat: rfDurdur csiAcik'i false yapar, bu yüzden
  // csiAcik = true ondan SONRA gelmeli (1.5.0 ilk yüklemede bu sıra tersti → CSI hiç açılmadı).
  rfDurdur();
  portENTER_CRITICAL(&halkaKilit);
  halkaOku = halkaYaz;
  portEXIT_CRITICAL(&halkaKilit);
  csiAcik = true;

  esp_ping_config_t pc = ESP_PING_DEFAULT_CONFIG();
  pc.count = ESP_PING_COUNT_INFINITE;
  pc.interval_ms = RF_PING_ARALIGI_MS;
  pc.timeout_ms = 1000;
  pc.data_size = 1;
  pc.target_addr.type = IPADDR_TYPE_V4;
  pc.target_addr.u_addr.ip4.addr = (uint32_t)WiFi.gatewayIP();
  esp_ping_callbacks_t cb = {};
  cb.on_ping_success = pingYok;
  cb.on_ping_timeout = pingYok;
  esp_err_t e = esp_ping_new_session(&pc, &cb, &ping);
  if (e == ESP_OK) e = esp_ping_start(ping);
  Serial.printf("[RF] Ağ geçidine %d ms aralıkla ping: %s\n", RF_PING_ARALIGI_MS, esp_err_to_name(e));
  if (durum.kal == RF_KAL_YOK) rfKalibrasyonBaslat();  // açılış kalibrasyonu (yeniden bağlanınca eşik korunur)
}

void rfDurdur() {
  csiAcik = false;
  if (ping) {
    esp_ping_stop(ping);
    esp_ping_delete_session(ping);
    ping = nullptr;
  }
  durum.hazir = false;
}

static float medyan(float *v, int n) {
  // küçük n (≤64): eklemeli sıralama
  for (int i = 1; i < n; i++) {
    float x = v[i];
    int j = i - 1;
    while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; }
    v[j + 1] = x;
  }
  return n == 0 ? 0 : (n % 2 ? v[n / 2] : 0.5f * (v[n / 2 - 1] + v[n / 2]));
}

static float skoraCevir(float ham) { return 1.0f - expf(-ham / RF_SKOR_OLCEK); }

// Bir pencerenin ham dalgalanması; geçersizse -1
static float pencereHesapla(int n, uint16_t &atilan) {
  atilan = 0;
  if (n < EN_AZ_PAKET) return -1;
  for (int k = 0; k < n; k++) {
    float top = 0;
    for (int j = 0; j < ALT_TASIYICI; j++) {
      int i = altTasiyiciIndeks(j) * 2;
      float im = kopya[k][i], re = kopya[k][i + 1];
      norm[k][j] = sqrtf(im * im + re * re);
      top += norm[k][j];
    }
    float ort = top / ALT_TASIYICI;
    if (ort < 0.5f) ort = 0.5f;  // boş paket: sıfıra bölme olmasın
    for (int j = 0; j < ALT_TASIYICI; j++) norm[k][j] /= ort;
  }
  // Pencere ortalaması ve paket uzaklıkları
  float m[ALT_TASIYICI] = {0};
  for (int k = 0; k < n; k++)
    for (int j = 0; j < ALT_TASIYICI; j++) m[j] += norm[k][j];
  for (int j = 0; j < ALT_TASIYICI; j++) m[j] /= n;
  for (int k = 0; k < n; k++) {
    float d = 0;
    for (int j = 0; j < ALT_TASIYICI; j++) d += fabsf(norm[k][j] - m[j]);
    uzak[k] = d / ALT_TASIYICI;
    gecici[k] = uzak[k];
  }
  float sinir = RF_AYKIRI_KAT * medyan(gecici, n) + 1e-4f;
  bool tut[HALKA];
  int kalan = 0;
  for (int k = 0; k < n; k++) {
    tut[k] = uzak[k] <= sinir;
    kalan += tut[k];
  }
  atilan = n - kalan;
  if (kalan < EN_AZ_PAKET) return -1;
  // Alt taşıyıcı başına zaman içi std, sonra medyan
  for (int j = 0; j < ALT_TASIYICI; j++) {
    float s = 0, s2 = 0;
    for (int k = 0; k < n; k++) {
      if (!tut[k]) continue;
      s += norm[k][j];
      s2 += norm[k][j] * norm[k][j];
    }
    float ort = s / kalan;
    float var = s2 / kalan - ort * ort;
    gecici[j] = var > 0 ? sqrtf(var * kalan / (kalan - 1)) : 0;
  }
  return medyan(gecici, ALT_TASIYICI);
}

static void kalibrasyonBitir() {
  float v[RF_KALIBRASYON_SN];
  memcpy(v, kalHam, sizeof(float) * kalSay);
  float med = medyan(v, kalSay);
  for (int i = 0; i < kalSay; i++) v[i] = fabsf(kalHam[i] - med);
  float mad = medyan(v, kalSay);
  float esikHam = med + RF_ESIK_MAD_KAT * 1.4826f * mad;
  if (esikHam < med * RF_ESIK_MEDYAN_KAT) esikHam = med * RF_ESIK_MEDYAN_KAT;
  float esik = skoraCevir(esikHam);
  if (esik < RF_ESIK_EN_AZ) esik = RF_ESIK_EN_AZ;
  if (esik > RF_ESIK_EN_COK) esik = RF_ESIK_EN_COK;
  durum.esik = esik;
  durum.esikHam = esikHam;
  durum.refMedyan = med;
  durum.refMad = mad;
  durum.kal = RF_KAL_TAMAM;
  durum.kalKalanSn = 0;
  durum.uyum = RF_UYUM_UYGUN;           // bu ortamda ölçüldü
  durum.kalZaman = saatSn();
  zamanBekliyor = durum.kalZaman == 0;
  Serial.printf("[RF] Kalibrasyon %lu bitti: sabit oda ham medyan %.4f, MAD %.4f -> eşik ham %.4f, "
                "skor eşiği %.3f (PIR hareketi yüzünden %u pencere atlandı)\n",
                (unsigned long)durum.kalNo, med, mad, esikHam, esik, durum.kalAtlanan);
  kayitYaz();
}

// Kayıtlı kalibrasyonun ortama uyumu (yalnız kaynak "kayitli"; gerekçe dosya başında).
// Geçerli pencere ve PIR'sız anda çağrılır.
static void uyumDenetle(float ham, bool ust) {
  uyumUstHalka[uyumYaz % RF_UYUM_SN] = ust;
  uyumHamHalka[uyumYaz % RF_UYUM_SN] = ham;
  uyumYaz++;
  durum.uyumPencere = uyumYaz < RF_UYUM_SN ? uyumYaz : RF_UYUM_SN;
  durum.uyumUst = 0;
  for (int i = 0; i < durum.uyumPencere; i++) durum.uyumUst += uyumUstHalka[i];
  durum.uyumArdisik = ust ? 0 : durum.uyumArdisik + 1;

  if (durum.uyumArdisik >= RF_UYUM_SAKIN) {
    if (durum.uyum != RF_UYUM_UYGUN)
      Serial.printf("[RF] Kayıtlı kalibrasyon %s ortama UYGUN: %d ardışık sakin pencere "
                    "(skor < eşik %.3f).\n", kalKimlik, RF_UYUM_SAKIN, durum.esik);
    durum.uyum = RF_UYUM_UYGUN;
    return;
  }
  if (durum.uyum == RF_UYUM_DENETLENIYOR && durum.uyumPencere >= RF_UYUM_SN &&
      durum.uyumUst >= RF_UYUM_UST_ORAN * RF_UYUM_SN) {
    float v[RF_UYUM_SN];
    memcpy(v, uyumHamHalka, sizeof(v));
    float med = medyan(v, RF_UYUM_SN);
    float sigma = 1.4826f * durum.refMad;
    durum.uyum = RF_UYUM_UYMUYOR;
    Serial.printf("[RF] !! Kayıtlı kalibrasyon %s ortama UYMUYOR olabilir: son %d sn'nin %u'inde "
                  "skor eşik üstü; 60 sn ham medyan %.4f, kayıtlı taban %.4f (+%.1f σ), ham eşik "
                  "%.4f. Tanık zayıf sayılır; \"0\" 3 sn ile yeniden kalibre edin.\n",
                  kalKimlik, RF_UYUM_SN, durum.uyumUst, med, durum.refMedyan,
                  sigma > 0 ? (med - durum.refMedyan) / sigma : 0.0f, durum.esikHam);
  }
}

bool rfDongu() {
  unsigned long simdi = millis();
  if (digitalRead(PIN_PIR) == HIGH) {   // her döngüde: PIR tutma süresi saniyelerce, kaçmaz
    sonPirMs = simdi;
    pirGoruldu = true;
  }
  if (durum.kal == RF_KAL_GECERSIZ && simdi - gecersizMs >= RF_KAL_TEKRAR_SN * 1000UL) {
    Serial.println("[RF] Geçersiz kalibrasyon: kendiliğinden yeniden deneniyor.");
    rfKalibrasyonBaslat();
  }
  if (zamanBekliyor && durum.kal == RF_KAL_TAMAM && saatSn()) {
    zamanBekliyor = false;             // kalibrasyon saat gelmeden bitmişti: zaman damgasını yaz
    if (durum.kaynak == RF_KAYNAK_YENI) {
      durum.kalZaman = saatSn();
      kayitYaz();
    }
  }
  if (simdi - sonPencere < RF_YAYIN_ARALIGI_MS) return false;
  sonPencere = simdi;
  if (!csiAcik) return false;

  portENTER_CRITICAL(&halkaKilit);
  uint16_t yeni = halkaYaz - halkaOku;
  if (yeni > HALKA) yeni = HALKA;      // taşma: en yeni HALKA paket
  for (uint16_t i = 0; i < yeni; i++) {
    uint16_t j = (uint16_t)(halkaYaz - yeni + i) % HALKA;
    memcpy(kopya[i], halka[j], CSI_BAYT);
    kopyaRssi[i] = halkaRssi[j];
    if (i == 0) enEskiMs = halkaMs[j];
  }
  halkaOku = halkaYaz;
  portEXIT_CRITICAL(&halkaKilit);

  uint16_t atilan;
  int64_t hesapBas = esp_timer_get_time();
  float ham = pencereHesapla(yeni, atilan);
  int64_t hesapBit = esp_timer_get_time();
  durum.hesapUs = (uint32_t)(hesapBit - hesapBas);
  durum.pencereMs = yeni ? (uint32_t)(hesapBit / 1000) - enEskiMs : 0;
  durum.paket = yeni;
  durum.atilan = atilan;
  durum.beklenen = RF_YAYIN_ARALIGI_MS / RF_PING_ARALIGI_MS;
  for (uint16_t i = 0; i < yeni; i++) gecici[i] = kopyaRssi[i];
  durum.rssiMedyan = yeni ? (int8_t)lroundf(medyan(gecici, yeni)) : 0;
  if (ham < 0) {
    // Yetersiz pencere de yayınlanır (gecerli_ornek düşük): backend bunu "tanık zayıf" sayar,
    // sessiz kesintiyle ("kanıt yok") karıştırmaz. Skor güncellenmez, hareket 0.
    durum.pencereGecerli = false;
    durum.gecerli = yeni < EN_AZ_PAKET ? 0 : yeni - atilan;
    durum.hareket = false;
    return true;
  }
  durum.pencereGecerli = true;
  durum.gecerli = yeni - atilan;
  durum.hazir = true;
  durum.ham = ham;
  durum.skor = skoraCevir(ham);
  if (durum.kal == RF_KAL_SURUYOR) {
    bool pirYakin = pirGoruldu && simdi - sonPirMs < RF_KAL_PIR_SUSKU_MS;
    if (pirYakin) {
      durum.kalAtlanan++;              // hareket var: referansa alınmaz
    } else if (kalSay < RF_KALIBRASYON_SN) {
      kalHam[kalSay++] = ham;
    }
    durum.kalKalanSn = RF_KALIBRASYON_SN - kalSay;
    if (kalSay >= RF_KALIBRASYON_SN) {
      kalibrasyonBitir();
    } else if (simdi - kalBasMs >= RF_KAL_EN_UZUN_SN * 1000UL) {
      durum.kal = RF_KAL_GECERSIZ;
      gecersizMs = simdi;
      Serial.printf("[RF] !! Kalibrasyon %lu GEÇERSİZ: %d sn'de %u temiz pencere (%u pencere "
                    "PIR hareketi yüzünden atlandı). %d sn sonra yeniden.\n",
                    (unsigned long)durum.kalNo, RF_KAL_EN_UZUN_SN, kalSay, durum.kalAtlanan,
                    RF_KAL_TEKRAR_SN);
    }
  }
  durum.hareket = durum.kal == RF_KAL_TAMAM && durum.skor >= durum.esik;
  if (durum.kal == RF_KAL_TAMAM && durum.kaynak == RF_KAYNAK_KAYITLI &&
      durum.uyum != RF_UYUM_UYGUN) {
    bool pirYakin = pirGoruldu && simdi - sonPirMs < RF_KAL_PIR_SUSKU_MS;
    if (isinmaKalan > 0) isinmaKalan--;          // açılış ısınması: denetime alınmaz
    else if (!pirYakin) uyumDenetle(ham, durum.hareket);
    if (durum.uyum == RF_UYUM_UYMUYOR) durum.hareket = false;
  }
  return true;
}
