// Ağ Tanıklığı (firmware 1.5.0): kartın kendi Wi-Fi bağlantısının CSI'sinden hareket skoru.
// PIR'dan farklı fiziksel prensiple (radyo yayılımı) çalışan ikinci hareket tanığı. Ayrıntı: docs/SOZLESMELER.md §3.2, docs/GUVENLIK.md.
#pragma once
#include <Arduino.h>

enum RfKalibrasyon : uint8_t { RF_KAL_YOK = 0, RF_KAL_SURUYOR, RF_KAL_TAMAM, RF_KAL_GECERSIZ };

struct RfDurum {
  bool hazir;            // CSI açık ve en az bir pencere hesaplandı
  float skor;            // 0–1, son 1 sn penceresi
  float ham;             // ölçekten önceki dalgalanma (seri çıktı/ölçüm için)
  float esik;            // 0–1, kalibrasyondan
  bool hareket;          // skor >= esik (kalibrasyon bitmişse)
  RfKalibrasyon kal;
  uint16_t kalKalanSn;   // kalibrasyonun bitmesine kalan geçerli saniye
  bool pencereGecerli;   // son pencerede en az EN_AZ_PAKET temiz paket vardı (skor güncel)
  uint16_t paket;        // son pencerede işlenen CSI paketi
  uint16_t gecerli;      // aykırı filtreden geçen paket (yetersiz pencerede 0)
  uint16_t beklenen;     // pencerede beklenen paket (yayın aralığı / ping aralığı)
  int8_t rssiMedyan;     // pencere paketlerinin RSSI medyanı (dBm), paket yoksa 0
  uint32_t pencereMs;    // ölçüm: penceredeki en eski CSI paketinden skorun hazır olmasına (ms)
  uint32_t hesapUs;      // ölçüm: pencere işleme süresi (µs)
  uint16_t atilan;       // aykırı değer filtresinin attığı paket
  uint32_t kalNo;        // kaçıncı kalibrasyon (açılış = 1)
  uint16_t kalAtlanan;   // kalibrasyonda PIR hareketi yüzünden alınmayan pencere
};

void rfBaslat();                 // Wi-Fi bağlanınca: CSI + ağ geçidine ping
void rfDurdur();                 // Wi-Fi kopunca: ping durur (CSI kendiliğinden susar)
void rfKalibrasyonBaslat();      // "0" butonu 3 sn ya da açılış
bool rfDongu();                  // ana döngüden; yeni pencere hesaplandıysa true
const RfDurum &rfDurum();
const char *rfKalMetni(RfKalibrasyon k);
const char *rfKalKimligi();      // "<açılış rastgele 4 hex>-<kalibrasyon no>", ör. "3fa1-2"
