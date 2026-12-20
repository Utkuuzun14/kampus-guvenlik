// Pin atamaları ve derleme zamanı ayarları — Wemos LOLIN S2 Mini.
// Bağlantı şeması: firmware/README.md
#pragma once

// --- Sensör pinleri ---
#define PIN_MQ2   3    // MQ-2 AO (ADC1_CH2)
#define PIN_ALEV  5    // Alev sensörü DO
#define PIN_PIR   7    // HC-SR501 OUT (aktif HIGH)
#define PIN_LED   15   // Dahili LED (aktif HIGH)

// Alev modülü alev görünce DO'yu LOW'a çeker.
#define ALEV_AKTIF_DUSUK true

// --- Sensör açma/kapama (0 = hiç okunmaz, hiç yayınlanmaz) ---
// MQ-2 AO 2x10k bölücüyle (maks 2.5 V), alev DO 10k+20k bölücüyle bağlı.
#define PIR_AKTIF   1
#define MQ2_AKTIF   1
#define ALEV_AKTIF  1

// --- ADC (MQ-2) ---
// S2'nin varsayılanı 13 bit; sözleşme 0–4095 (12 bit) bekler.
#define ADC_COZUNURLUK  12
#define ADC_ORNEK_SAYI  10

// --- Zamanlama ---
#define YAYIN_ARALIGI_MS  3000UL   // sahte_veri.py YAYIN_ARALIGI = 3 sn
#define SAGLIK_ARALIGI_MS 30000UL  // .../saglik mesajı (sahte_veri.py SAGLIK_ARALIGI)
#define ISINMA_MS         60000UL  // PIR ve MQ-2 ilk 60 sn yayınlanmaz

// Yalnızca LED'in "alarm" yanıp sönmesi için (karar backend'de verilir, §4).
#define LED_ESIK_DUMAN  1800

// --- Ağ Tanıklığı (1.5.0): CSI hareket skoru, src/rf_tanik.cpp ---
// 0: CSI/ping kapalı, .../rf yayınlanmaz (1.4.0 davranışı)
#define RF_AKTIF            1
#define PIN_BUTON           0        // kartın "0" (BOOT) butonu, basılıyken LOW
#define BUTON_UZUN_MS       3000UL   // 3 sn basılı tut → yeniden kalibrasyon
#define RF_PING_ARALIGI_MS  20       // ağ geçidine 50 Hz ping: her yanıt bir CSI paketi (adım 0: ~50/sn)
#define RF_YAYIN_ARALIGI_MS 1000UL   // .../rf her 1 sn
#define RF_KALIBRASYON_SN   30       // açılışta sabit oda süresi (geçerli pencere sayısı)
#define RF_SKOR_OLCEK       0.10f    // skor = 1 - exp(-ham/ÖLÇEK); ham = alt taşıyıcı std medyanı
#define RF_AYKIRI_KAT       3.0f     // paket uzaklığı > 3 × medyan → aykırı, atılır
#define RF_ESIK_MAD_KAT     4.0f     // eşik = medyan + 4 × 1.4826 × MAD (sabit odada)
#define RF_ESIK_MEDYAN_KAT  1.5f     // ... ve en az medyanın 1,5 katı
#define RF_ESIK_EN_AZ       0.10f    // skor eşiği alt/üst sınırı
#define RF_ESIK_EN_COK      0.95f
// Kalibrasyon referansı hareket sırasında güncellenmez: son PIR=HIGH'dan bu kadar ms içindeki
// pencereler kalibrasyona alınmaz. Kalibrasyon bitince eşik sabittir (uyarlamalı güncelleme yok).
#define RF_KAL_PIR_SUSKU_MS 4000UL
#define RF_KAL_EN_UZUN_SN   120      // bu sürede 30 temiz pencere toplanamazsa kalibrasyon "gecersiz"
#define RF_KAL_TEKRAR_SN    60       // "gecersiz"den sonra kendiliğinden yeniden deneme
// Kalıcı kalibrasyon (1.5.1): sonuç NVS'de "rfkal" alanına yazılır (imza sayacının "imza" alanından
// ayrı). Açılışta kayıt varsa kalibrasyon yapılmaz; kayıtlı eşiğin bu ortama uyduğu denetlenir.
#define RF_KAYIT_SURUM      1        // pencere/skor algoritması değişirse artır: eski kayıt geçersiz olur
#define RF_ISINMA_SN        10       // açılışta uyum denetimine alınmayan ilk geçerli pencere
#define RF_UYUM_SAKIN       10       // ardışık bu kadar sakin pencere (skor < eşik) → kayıt "uygun"
#define RF_UYUM_SN          60       // son bu kadar PIR'sız geçerli pencerenin ...
#define RF_UYUM_UST_ORAN    0.75f    // ... en az bu kesri eşik üstündeyse → "uymuyor" (gerekçe: rf_tanik.cpp)

// --- Teşhis modu ---
// 1: Wi-Fi/MQTT'ye bağlanmaz; her 500 ms GPIO 1–14 dijital ve GPIO 1–10 analog
// değerlerini tek satırda yazar (kablo/besleme kontrolü için).
#define TESHIS_MODU 0

// Bazı S2 Mini kartları tam güçte Wi-Fi'ye bağlanamıyor; bağlanamazsan 1 yap.
#define WIFI_DUSUK_GUC 0
