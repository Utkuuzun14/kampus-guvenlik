/*
 * Ağ Tanıklığı — adım 0: CSI uygulanabilirlik denemesi (ESP32-S2, Arduino 2.0.17 / IDF 4.4)
 *
 * Yapılan: gizli.h'deki ağa bağlan, CSI'yi aç (yalnızca erişim noktasının MAC'inden gelen
 * paketler), ağ geçidine ~50 Hz ping at. Her 1 sn: CSI paket sayısı, ortalama uzunluk,
 * paket başı RSSI, ortalama genlik, ping yanıtı. Ayrıca son 2 sn'nin genlik dalgalanması
 * (hareket skoru için ham fikir). MQTT yok, NVS'ye yazılmaz. SSID/parola yazdırılmaz.
 */
#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <ping/ping_sock.h>
#include <math.h>

#if __has_include("gizli.h")
#include "gizli.h"
#else
#error "gizli.h yok"
#endif
#ifndef WIFI2_SSID
#define WIFI2_SSID ""
#define WIFI2_PAROLA ""
#endif

static uint8_t apMac[6];
static volatile uint32_t csiSay = 0, csiUzunlukTop = 0, csiAtlanan = 0;
static volatile int32_t rssiTop = 0;
static volatile float genlikTop = 0;
static volatile uint32_t pingOk = 0, pingZa = 0;

// 2 sn'lik kayan pencere: paket başı ortalama genlik
#define PENCERE 128
static volatile float genlikHalka[PENCERE];
static volatile uint16_t halkaYaz = 0;

static void IRAM_ATTR csiGeri(void *ctx, wifi_csi_info_t *d) {
  if (!d || !d->buf || memcmp(d->mac, apMac, 6) != 0) { csiAtlanan++; return; }
  // LLTF: ilk 128 bayt = 64 alt taşıyıcı (sanal, gerçek). Hafif hesap: genlik^2 ortalaması.
  int n = d->len < 128 ? d->len : 128;
  int bas = d->first_word_invalid ? 4 : 0;
  uint32_t top = 0; int k = 0;
  for (int i = bas; i + 1 < n; i += 2) {
    int im = d->buf[i], re = d->buf[i + 1];
    top += im * im + re * re; k++;
  }
  float g = k ? sqrtf((float)top / k) : 0;
  csiSay++;
  csiUzunlukTop += d->len;
  rssiTop += d->rx_ctrl.rssi;
  genlikTop += g;
  genlikHalka[halkaYaz % PENCERE] = g;
  halkaYaz++;
}

static void pingBasari(esp_ping_handle_t h, void *a) { pingOk++; }
static void pingZaman(esp_ping_handle_t h, void *a) { pingZa++; }

static bool baglan(const char *ssid, const char *parola) {
  if (!ssid[0]) return false;
  WiFi.begin(ssid, parola);
  unsigned long bas = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - bas < 15000) delay(200);
  return WiFi.status() == WL_CONNECTED;
}

void setup() {
  Serial.begin(115200);
  unsigned long b = millis();
  while (!Serial && millis() - b < 3000) delay(10);
  Serial.println("\n[DENEME] CSI uygulanabilirlik denemesi");
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  bool ok = baglan(WIFI2_SSID, WIFI2_PAROLA) || baglan(WIFI_SSID, WIFI_PAROLA);
  if (!ok) { Serial.println("[DENEME] Wi-Fi'ye baglanilamadi"); return; }
  memcpy(apMac, WiFi.BSSID(), 6);
  Serial.printf("[DENEME] Bagli. IP %s, ag gecidi %s, kanal %d, RSSI %d\n",
                WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str(),
                WiFi.channel(), WiFi.RSSI());

  wifi_csi_config_t cfg = {};
  cfg.lltf_en = true;
  cfg.htltf_en = false;
  cfg.stbc_htltf2_en = false;
  cfg.ltf_merge_en = false;
  cfg.channel_filter_en = false;
  cfg.manu_scale = false;
  cfg.shift = 0;
  esp_err_t e1 = esp_wifi_set_csi_config(&cfg);
  esp_err_t e2 = esp_wifi_set_csi_rx_cb(csiGeri, nullptr);
  esp_err_t e3 = esp_wifi_set_csi(true);
  Serial.printf("[DENEME] CSI: config=%s rx_cb=%s enable=%s\n", esp_err_to_name(e1),
                esp_err_to_name(e2), esp_err_to_name(e3));

  esp_ping_config_t pc = ESP_PING_DEFAULT_CONFIG();
  pc.count = ESP_PING_COUNT_INFINITE;
  pc.interval_ms = 20;
  pc.timeout_ms = 1000;
  pc.data_size = 1;
  IPAddress gw = WiFi.gatewayIP();
  pc.target_addr.type = IPADDR_TYPE_V4;
  pc.target_addr.u_addr.ip4.addr = (uint32_t)gw;
  esp_ping_callbacks_t cb = {};
  cb.on_ping_success = pingBasari;
  cb.on_ping_timeout = pingZaman;
  esp_ping_handle_t h;
  esp_err_t e4 = esp_ping_new_session(&pc, &cb, &h);
  if (e4 == ESP_OK) esp_ping_start(h);
  Serial.printf("[DENEME] Ping 50 Hz: %s\n", esp_err_to_name(e4));
}

void loop() {
  static unsigned long son = 0;
  static uint32_t oncekiSay = 0;
  if (millis() - son < 1000) return;
  son = millis();
  noInterrupts();
  uint32_t n = csiSay, ut = csiUzunlukTop, atl = csiAtlanan, po = pingOk, pz = pingZa;
  int32_t rt = rssiTop; float gt = genlikTop;
  csiSay = csiUzunlukTop = csiAtlanan = 0; rssiTop = 0; genlikTop = 0; pingOk = pingZa = 0;
  uint16_t hy = halkaYaz;
  interrupts();
  // Son 2 sn (en çok PENCERE paket) genlik dalgalanması: std / ortalama
  int m = hy < PENCERE ? hy : PENCERE;
  float ort = 0, var = 0;
  for (int i = 0; i < m; i++) ort += genlikHalka[i];
  if (m) ort /= m;
  for (int i = 0; i < m; i++) { float d = genlikHalka[i] - ort; var += d * d; }
  float cv = (m > 1 && ort > 0) ? sqrtf(var / (m - 1)) / ort : 0;
  Serial.printf("[CSI] %lu paket/sn (diger kaynak %lu), ort.uzunluk %lu, rssi %ld, genlik %.1f, "
                "dalgalanma(cv) %.3f | ping ok %lu zaman asimi %lu | bos bellek %u\n",
                n, atl, n ? ut / n : 0, n ? rt / (long)n : 0, n ? gt / n : 0.0f, cv, po, pz,
                ESP.getFreeHeap());
  (void)oncekiSay;
}
