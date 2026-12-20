"""
Sahte sensör veri üreteci.
Donanım (ESP32-S2) gelene kadar, kartların yerine broker'a gerçekçi sensör
verisi basar. Böylece backend ve arayüz uçtan uca test edilebilir.
Gerçek kart geldiğinde bu script kapatılır; firmware aynı konulara
aynı formatta yayın yapacağı için sistemin geri kalanı değişmez.

Her düğüm ayrı bir thread'de, kendi MQTT client'ı ve kendi LWT'si ile çalışır.
Varsayılan davranış sakindir; dikkat çekici olaylar scripts/senaryo.py ile
tetiklenir:
  - Her 3 sn'de duman, hareket (0/1) ve alev (0) ölçümü yayınlanır; böylece
    paneldeki "son ölçüm" gerçekten son durumu gösterir.
  - Alev kendiliğinden üretilmez (yalnızca senaryo ile).
  - Duman eşik aşımı düğüm başına ~10-15 dk'da bir, 2-3 ölçümlük kısa bir tepe.
  - Hareket seyrektir: her 3 sn'lik turda dugum2 %10, diğerleri %5 (izinsiz
    giriş demosu senaryo.py hareket ile)
  - Her 30 sn'de bir sağlık mesajı (.../saglik): temsili sinyal, bellek ve IP
  - dugum2 (Spor Kompleksi): en düşük duman seviyesi
  - dugum3 (Yurt Binası): 3-5 dk'da bir bağlantısı kopar (LWT tetiklenir),
    30-60 sn sonra geri bağlanıp "online" yayınlar
  - Ağ Tanıklığı (firmware 1.5.0 gibi): dugum2 ve dugum3 her 1 sn .../rf yayınlar
    (skor, eşik, hareket, kalibrasyon). Açılışta 30 sn "kalibrasyon sürüyor". PIR hareketi
    üretildiğinde RF de o tur ve sonraki ~3 sn hareket gösterir (gerçek hareket: iki tanık
    uyumlu). dugum1 rf üretmez (gerçek kartın adı). Hayalet/körleme yalnızca senaryo.py ile.

Demo kontrolü: her düğüm kampus/demo/<dugum>/senaryo konusunu dinler
(backend bu konuyu dinlemez):
  {"komut": "duraklat", "sure": 120}  → düğüm o süre ölçüm yayınlamaz
  {"komut": "devam"}                 → yayına hemen döner
  {"komut": "kopma", "sure": 30}      → LWT ile düşer, süre sonunda geri bağlanır

Çalıştırma (backend venv aktifken, proje kökünden):
    python scripts/sahte_veri.py                      # üç düğüm
    python scripts/sahte_veri.py --dugumler dugum1,dugum2
"""
import argparse
import json
import time
import random
import sys
import os
import threading

import paho.mqtt.client as mqtt

# backend/app/config.py'deki ayarları kullanmak için yol ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import config  # noqa: E402
import ortak  # noqa: E402

SAGLIK_ARALIGI = 30  # sn (firmware SAGLIK_ARALIGI_MS ile aynı)
YAYIN_ARALIGI = 3  # saniye (kaç saniyede bir okuma yayınlanır)
# Duman eşik aşımı: iki tepe arası (sn) ve tepenin süresi (ölçüm sayısı)
DUMAN_TEPE_ARALIGI = (600, 900)
DUMAN_TEPE_OLCUM = (2, 3)
KONTROL_KONU = "kampus/demo/{dugum}/senaryo"
# Ağ Tanıklığı (rf): hangi düğümler, kalibrasyon süresi, sabit odada skor dağılımı, eşik
RF_DUGUMLER = ("dugum2", "dugum3")
RF_ARALIGI = 1.0
RF_KALIBRASYON_SN = 30
RF_SAKIN = (0.08, 0.20)
RF_HAREKET = (0.45, 0.85)
RF_ESIK = 0.30
def rf_kal_id(dugum):
    """Kalibrasyon kimliği (firmware: açılış öneki + kalibrasyon no). str.format negatif indeksi
    desteklemediği için ("{dugum[-1]}" → TypeError) düz fonksiyon."""
    return f"5a{dugum[-1]}0-1"
RF_KAL_ZAMAN = int(time.time()) + RF_KALIBRASYON_SN   # sahte kalibrasyonun bittiği an (yaklaşık)
RF_HAREKET_SURE = 6.0   # PIR hareketinden sonra RF'nin hareket göstermeye devam ettiği süre

# Düğüm profilleri. p_hareket: her 3 sn'lik turda hareket=1 olasılığı.
# rssi: ortalama sinyal (dBm); ip: belge amaçlı adres (RFC 5737).
PROFILLER = {
    "dugum1": {"duman_normal": (200, 800), "duman_alarm": (1900, 3000),
               "p_hareket": 0.05, "kopma": None, "rssi": -60, "ip": "192.0.2.11"},
    "dugum2": {"duman_normal": (150, 500), "duman_alarm": (1850, 2400),
               "p_hareket": 0.10, "kopma": None, "rssi": -55, "ip": "192.0.2.12"},
    # kopma: (bağlı kalma sn aralığı, kopuk kalma sn aralığı)
    "dugum3": {"duman_normal": (200, 700), "duman_alarm": (1900, 2800),
               "p_hareket": 0.05, "kopma": ((180, 300), (30, 60)),
               "rssi": -71, "ip": "192.0.2.13"},
}

_yazdir_kilit = threading.Lock()


def log(dugum, metin):
    with _yazdir_kilit:
        print(f"[{dugum}] {metin}", flush=True)


def _konu(dugum, sensor):
    return f"kampus/guvenlik/{dugum}/{sensor}"


def istemci_olustur(dugum, client_id=None, kontrol=None):
    """
    LWT'si kurulmuş, bağlı ve döngüsü çalışan bir client döndürür.
    LWT yükü bağlanırken sabitlendiği için zaman=0 gönderilir; backend
    mesaj geldiği anın zamanını yazar (docs/SOZLESMELER.md §3).
    kontrol verilirse demo kontrol konusu dinlenir: kontrol(komut_dict).
    """
    client = mqtt.Client(
        client_id=client_id or f"sahte-{dugum}",
        protocol=mqtt.MQTTv5,
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    )
    client.username_pw_set(*ortak.dugum_hesabi(dugum))
    # LWT firmware 1.4.0 gibi imzalı; sayacı "online" mesajında bildirilir (SOZLESMELER §3.1)
    lwt_yuk, client.kampus_lwt = ortak.imzali_lwt(dugum, _konu(dugum, "durum"))
    client.will_set(_konu(dugum, "durum"), lwt_yuk, qos=1)
    if kontrol:
        konu = KONTROL_KONU.format(dugum=dugum)

        def on_connect(c, userdata, flags, reason_code, properties):
            if reason_code == 0:
                c.subscribe(konu, 1)

        def on_message(c, userdata, msg):
            try:
                kontrol(json.loads(msg.payload.decode("utf-8")))
            except Exception as e:
                log(dugum, f"kontrol mesajı işlenemedi: {e}")

        client.on_connect = on_connect
        client.on_message = on_message
    client.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    client.loop_start()
    return client


def baglantiyi_kopar(client):
    """
    Temiz olmayan kopma: DISCONNECT paketi göndermeden socket'i kapatır.
    Broker bunu beklenmedik kopma sayar ve düğümün LWT'sini yayınlar.
    """
    client.loop_stop()
    sock = client.socket()
    if sock is not None:
        sock.close()


_yayin_kilit = threading.Lock()


def imzali_yayinla(client, dugum, sensor, mesaj):
    """Düğüm adına imzalı yayın (firmware 1.4.0 ile aynı biçim). Kilit: aynı düğümü iki iş
    parçacığı (ölçüm + rf) yayınlarken sayaç sırası yayın sırasıyla aynı kalsın; yoksa
    küçük sayaç sonra varıp "tekrar oynatma" diye reddedilirdi."""
    konu = _konu(dugum, sensor)
    with _yayin_kilit:
        return client.publish(konu, ortak.imzali(dugum, konu, mesaj), qos=1)


def durum_yayinla(client, dugum, online=True):
    mesaj = {"dugum": dugum, "durum": "online" if online else "offline", "zaman": int(time.time())}
    lwt = getattr(client, "kampus_lwt", None)
    if online and lwt is not None:
        mesaj["lwt"] = lwt
    return imzali_yayinla(client, dugum, "durum", mesaj)


def olcum_yayinla(client, dugum, sensor, deger):
    mesaj = {"dugum": dugum, "sensor": sensor, "deger": deger, "zaman": int(time.time())}
    return imzali_yayinla(client, dugum, sensor, mesaj)


def rf_yayinla(client, dugum, skor, hareket, kalibrasyon="tamam", esik=RF_ESIK, kal_kalan=None):
    """Ağ Tanıklığı mesajı (firmware 1.5.1 .../rf biçimi, docs/SOZLESMELER.md §3.2)."""
    mesaj = {"dugum": dugum, "skor": round(skor, 3),
             "esik": esik if kalibrasyon == "tamam" else 0.0,
             "hareket": 1 if (hareket and kalibrasyon == "tamam") else 0,
             "kalibrasyon": kalibrasyon}
    if kal_kalan is not None:
        mesaj["kal_kalan"] = kal_kalan
    paket = random.randint(47, 52)
    # 1.5.1: sahte düğüm her açılışta kendisi kalibre olur (kaynak "yeni"); kal_zaman = başlangıç
    tamam = kalibrasyon == "tamam"
    mesaj.update({"kal_kaynak": "yeni", "kal_zaman": RF_KAL_ZAMAN if tamam else 0,
                  "kal_uyum": "uygun" if tamam else "yok"})
    mesaj.update({"kalibrasyon_id": rf_kal_id(dugum), "yontem": "csi",
                  "paket": paket, "gecerli_ornek": paket - random.randint(0, 2),
                  "beklenen_ornek": 50, "rssi_medyan": random.randint(-62, -50),
                  "zaman": int(time.time())})
    return imzali_yayinla(client, dugum, "rf", mesaj)


def saglik_yayinla(client, dugum, rssi, uptime, bos_bellek, surum, ip, neden="guc"):
    mesaj = {"dugum": dugum, "rssi": rssi, "uptime": uptime, "bos_bellek": bos_bellek,
             "surum": surum, "ip": ip, "yeniden_baslatma": neden, "zaman": int(time.time())}
    return imzali_yayinla(client, dugum, "saglik", mesaj)


class SahteDugum(threading.Thread):
    def __init__(self, dugum, profil, dur):
        super().__init__(name=dugum, daemon=True)
        self.dugum = dugum
        self.p = profil
        self.dur = dur  # threading.Event: Ctrl+C
        self.client = None
        # Demo kontrolü (MQTT thread'inden yazılır, düğüm thread'inden okunur)
        self.duraklat_bitis = 0.0
        self.kopma_istegi = None
        # Duman tepesi planı
        self.tepe_zamani = time.monotonic() + random.uniform(*DUMAN_TEPE_ARALIGI)
        self.tepe_kalan = 0
        self.son_duman = None
        # Sağlık: başlangıç anı (uptime), yavaş gezinen sinyal, sonraki yayın
        self.baslangic = time.monotonic()
        self.rssi = float(profil["rssi"])
        self.saglik_zamani = 0.0
        # Ağ Tanıklığı: ayrı iş parçacığı her 1 sn rf yayınlar (yalnızca RF_DUGUMLER)
        self.rf_hareket_bitis = 0.0
        self.rf_kal_bas = time.monotonic()

    def kontrol(self, komut):
        tur = komut.get("komut")
        if tur == "duraklat":
            sure = float(komut.get("sure", 60))
            self.duraklat_bitis = time.monotonic() + sure
            log(self.dugum, f"senaryo: {sure:.0f} sn duraklatıldı")
        elif tur == "devam":
            self.duraklat_bitis = 0.0
            log(self.dugum, "senaryo: yayına dönüldü")
        elif tur == "kopma":
            self.kopma_istegi = float(komut.get("sure", 30))
            log(self.dugum, f"senaryo: kopma istendi ({self.kopma_istegi:.0f} sn)")

    def baglan(self):
        self.client = istemci_olustur(self.dugum, kontrol=self.kontrol)
        durum_yayinla(self.client, self.dugum, online=True)
        log(self.dugum, "bağlandı, online yayınlandı")

    def duman_uret(self):
        if self.tepe_kalan == 0 and time.monotonic() >= self.tepe_zamani:
            self.tepe_kalan = random.randint(*DUMAN_TEPE_OLCUM)
            self.tepe_zamani = time.monotonic() + random.uniform(*DUMAN_TEPE_ARALIGI)
        if self.tepe_kalan:
            self.tepe_kalan -= 1
            deger = random.randint(*self.p["duman_alarm"])
        else:
            deger = random.randint(*self.p["duman_normal"])
            # Gerçek MQ-2 gibi tepeden yavaş iner (gaz katmandan yavaş ayrılır): fazlalık her
            # örnekte ~%40 azalır. Tek örnekte normale inmek fiziksel tutarlılık denetiminde
            # "şüpheli veri" olurdu (results/tutarlilik_esikleri.md).
            ust = self.p["duman_normal"][1]
            if self.son_duman is not None and self.son_duman > ust:
                deger = max(deger, int(ust + (self.son_duman - ust) * 0.6))
        self.son_duman = deger
        return deger

    def tur(self):
        duman = self.duman_uret()
        hareket = 1 if random.random() < self.p["p_hareket"] else 0
        if hareket:
            self.rf_hareket_bitis = time.monotonic() + RF_HAREKET_SURE
        for sensor, deger in (("duman", duman), ("hareket", hareket), ("alev", 0)):
            olcum_yayinla(self.client, self.dugum, sensor, deger)
        isaret = " (eşik üstü)" if duman > config.ESIK_DUMAN else ""
        log(self.dugum, f"-> duman={duman}{isaret} hareket={hareket} alev=0")

    def saglik(self):
        if time.monotonic() < self.saglik_zamani:
            return
        self.saglik_zamani = time.monotonic() + SAGLIK_ARALIGI
        # Ortalamaya çeken rastgele yürüyüş
        self.rssi += 0.3 * (self.p["rssi"] - self.rssi) + random.gauss(0, 1.5)
        saglik_yayinla(self.client, self.dugum, round(self.rssi),
                       int(time.monotonic() - self.baslangic),
                       random.randint(176000, 184000), "sahte-1.2.0", self.p["ip"])

    def rf_dongu(self):
        """Her 1 sn rf; duraklatılmışken (senaryo) ve kopukken yayınlamaz."""
        while not self.dur.wait(RF_ARALIGI):
            c = self.client
            if c is None or not c.is_connected() or time.monotonic() < self.duraklat_bitis:
                continue
            kal_gecen = time.monotonic() - self.rf_kal_bas
            hareket = time.monotonic() < self.rf_hareket_bitis
            skor = random.uniform(*(RF_HAREKET if hareket else RF_SAKIN))
            try:
                if kal_gecen < RF_KALIBRASYON_SN:
                    rf_yayinla(c, self.dugum, skor, 0, "suruyor",
                               kal_kalan=int(RF_KALIBRASYON_SN - kal_gecen))
                else:
                    rf_yayinla(c, self.dugum, skor, hareket)
            except Exception as e:  # kopma anında yayın hatası: sonraki saniye yeniden
                log(self.dugum, f"rf yayınlanamadı: {e}")

    def kopma(self, bekle):
        baglantiyi_kopar(self.client)
        log(self.dugum, f"bağlantı koptu (LWT bekleniyor), {bekle:.0f} sn sonra geri bağlanacak")
        if self.dur.wait(bekle):
            return False  # kopukken durduruldu; LWT zaten offline bildirdi
        self.baglan()
        return True

    def run(self):
        self.baglan()
        if self.dugum in RF_DUGUMLER:
            threading.Thread(target=self.rf_dongu, name=f"{self.dugum}-rf", daemon=True).start()
        kopma_zamani = None
        if self.p["kopma"]:
            kopma_zamani = time.monotonic() + random.uniform(*self.p["kopma"][0])

        while not self.dur.is_set():
            istek, self.kopma_istegi = self.kopma_istegi, None
            if istek is not None or (kopma_zamani and time.monotonic() >= kopma_zamani):
                bekle = istek if istek is not None else random.uniform(*self.p["kopma"][1])
                if not self.kopma(bekle):
                    return
                self.saglik_zamani = 0.0  # kart gibi: yeniden bağlanınca hemen sağlık
                if kopma_zamani:
                    kopma_zamani = time.monotonic() + random.uniform(*self.p["kopma"][0])
            elif time.monotonic() >= self.duraklat_bitis:
                self.tur()
            self.saglik()
            self.dur.wait(YAYIN_ARALIGI)

        # Temiz kapanış: offline bildir, DISCONNECT gönder (LWT tetiklenmez)
        durum_yayinla(self.client, self.dugum, online=False).wait_for_publish(2)
        self.client.disconnect()
        self.client.loop_stop()
        log(self.dugum, "offline bildirildi, kapatıldı")


def main():
    ap = argparse.ArgumentParser(description="Sahte sensör düğümleri")
    ap.add_argument("--dugumler", default=",".join(PROFILLER),
                    help=f"virgülle ayrılmış düğümler (varsayılan: {','.join(PROFILLER)})")
    secilen = [d.strip() for d in ap.parse_args().dugumler.split(",") if d.strip()]
    bilinmeyen = [d for d in secilen if d not in PROFILLER]
    if bilinmeyen or not secilen:
        ap.error(f"bilinmeyen düğüm: {', '.join(bilinmeyen) or '(boş)'}; seçenekler: {', '.join(PROFILLER)}")

    for d in list(secilen):
        surum = ortak.gercek_kart(d)
        if surum:
            print(f"[SAHTE] {d} atlandı: şu an gerçek kart olarak çevrimiçi (firmware {surum}); "
                  "sahte üreteç onun adına yayın yapsa kartın mesajları 'tekrar oynatma' diye "
                  "reddedilirdi.", flush=True)
            secilen.remove(d)
    if not secilen:
        print("[SAHTE] Üretilecek düğüm kalmadı.", flush=True)
        return
    if "dugum1" in secilen:
        print("[SAHTE] UYARI: dugum1 gerçek kartın adı. Sahte üreteç saat tabanlı (büyük) imza "
              "sayacı kullanır; sonra gerçek kart takılırsa backend onu 'tekrar oynatma' diye "
              "reddeder. Kart için: panelde Siber-Fiziksel > dugum1 > Sayacı sıfırla.", flush=True)
    dur = threading.Event()
    dugumler = [SahteDugum(d, PROFILLER[d], dur) for d in secilen]
    for d in dugumler:
        d.start()
    print(f"[SAHTE] {', '.join(secilen)} veri üretiyor... (Ctrl+C ile çık)", flush=True)

    try:
        while any(d.is_alive() for d in dugumler):
            time.sleep(0.5)  # Windows'ta Ctrl+C'nin ana thread'e ulaşması için
    except KeyboardInterrupt:
        print("\n[SAHTE] Durduruluyor...", flush=True)
        dur.set()
        for d in dugumler:
            d.join(5)


if __name__ == "__main__":
    main()
