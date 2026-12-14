// Gizli bilgiler ŞABLONU — repoya bu dosya girer.
// Kullanım: bu dosyayı aynı klasöre gizli.h adıyla kopyala ve değerleri doldur.
//   copy include\gizli.example.h include\gizli.h
// gizli.h .gitignore'dadır; asla commit edilmez.
#pragma once

// Wi-Fi (ESP32-S2 yalnızca 2.4 GHz ağlara bağlanabilir). Kart açılışta tarar,
// görünen ağlardan sıradakine bağlanır; o ağda broker'ı bulamazsa diğerine geçer.
// Ağ 1 (ör. ev)
#define WIFI_SSID      "ag-adi"
#define WIFI_PAROLA    "ag-parolasi"
// Ağ 2 (ör. iPhone Kişisel Erişim Noktası; SSID = Ayarlar > Genel > Hakkında > Ad).
// Kullanılmayacaksa "" bırakın.
#define WIFI2_SSID     ""
#define WIFI2_PAROLA   ""

// MQTT broker = Mosquitto'nun çalıştığı bilgisayar.
// MQTT_MDNS: bilgisayarın adı (PowerShell: hostname), ".local" olmadan. Kart her
// bağlanışta <ad>.local'ı mDNS ile çözer; IP ağdan ağa değişse de yeniden yükleme
// gerekmez. "" = mDNS kapalı.
#define MQTT_MDNS      "bilgisayar-adi"
// Yedek: mDNS çözülemezse bağlı ağın sabit IP'si (ipconfig). "" = yedek yok.
#define MQTT_HOST      "192.168.1.100"   // ağ 1
#define MQTT_HOST2     ""                // ağ 2
// TLS: sertifikadaki ad <MQTT_MDNS>.local olmalı (scripts/guvenlik_kur.py), yani
// MQTT_MDNS boş bırakılamaz; sabit IP'ye bağlanırken de sertifika bu ada göre doğrulanır.
// Port ve hesabı da o betik yazar.
#define MQTT_PORT      8883
#define MQTT_KULLANICI "dugum1"
#define MQTT_PAROLA    "mqtt-parolasi"

// Düğüm kimliği: topic'lerde ve JSON'da kullanılır (kampus/guvenlik/<DUGUM_ID>/...)
#define DUGUM_ID       "dugum1"

// Mesaj imzası (firmware 1.4.0, docs/GUVENLIK.md §4.4): bu düğüme özel 32 baytlık
// HMAC-SHA256 anahtarı, 64 hex karakter. Elle yazılmaz: scripts/guvenlik_kur.py sunucudaki
// ana anahtardan (backend/.env IMZA_ANA_ANAHTAR) türetip buraya yazar. Başka düğümün
// anahtarı bu değerden hesaplanamaz.
#define IMZA_ANAHTAR_HEX "0000000000000000000000000000000000000000000000000000000000000000"
