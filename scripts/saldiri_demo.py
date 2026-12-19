"""
Saldırı demosu: mesaj bütünlüğü ve fiziksel tutarlılık katmanının canlı gösterimi
(docs/GUVENLIK.md §4.4, docs/SOZLESMELER.md §3.1, §4.3).

YALNIZCA bu bilgisayardaki broker'a bağlanır: 127.0.0.1 / localhost (1883, yalnızca yerel
dinleyici) ya da --host <bu bilgisayarın adı>.local (8883, TLS, proje CA'sı). Başka her adres
reddedilir; .local adı bu bilgisayarın kendi adreslerinden birine çözülmelidir.
Hesap: test hesabı `test_dugum` (guvenlik/dugumler.env). Gerçek düğüm parolası kullanılmaz,
gerçek düğümün konusuna yazılmaz (ACL de izin vermez). test_dugum olayları e-posta üretmez.

Senaryolar (her biri ayrı ölçülür: yayın → panelin WebSocket'ine olayın varışı):
  a) İmzasız sahte "duman=0"            → imza_yok (T1692.002), ölçüm kayda/kurala girmez
  b) Yanlış anahtarla imzalı "duman=0"   → imza_gecersiz (T1692.002), kayda girmez
  c) Gerçek (imzalı) bir mesajın aynısını yeniden yayınlama → ilki kabul, tekrar
     tekrar_oynatma (T1692.002), kayıt sayısı artmaz
  d) Fiziksel olarak olanaksız değerler (imzası doğru: ele geçirilmiş düğüm senaryosu),
     ayrı ölçülür: d1) 3300 → 120 tek örnekte düşüş (hiz), d2) 5000 ADC dışı (aralik)
     → supheli_veri; alarm bastırılmaz (eşik/normale dönüş olayları yine oluşur)
Sonuç ekrana ve results/saldiri_demo.md'ye yazılır.

Çalıştırma (proje kökünden, backend venv'iyle; broker + backend açık):
    python scripts/saldiri_demo.py
    python scripts/saldiri_demo.py --host Utku.local     # TLS 8883 üzerinden
    python scripts/saldiri_demo.py --temizle             # sonda test_dugum kayıtlarını sil
"""
import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
from app import config, imza  # noqa: E402
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402

DUGUM = "test_dugum"           # test hesabı; gerçek düğüm değil
KONU = f"kampus/guvenlik/{DUGUM}/duman"
SONUC = os.path.join(KOK, "results", "saldiri_demo.md")
BEKLEME = 4.0                   # olay için en çok bekleme (sn)


# ---------------- Yalnızca kendi broker'ımız ----------------

def kendi_adreslerim():
    adresler = {"127.0.0.1", "::1"}
    for ad in (socket.gethostname(), f"{socket.gethostname()}.local"):
        try:
            adresler |= {a[4][0] for a in socket.getaddrinfo(ad, None)}
        except OSError:
            pass
    return adresler


def broker_sec(host):
    """(host, port, tls). İzin verilmeyen adreste SystemExit."""
    host = (host or config.MQTT_HOST).strip()
    if host in ("127.0.0.1", "localhost", "::1"):
        return "127.0.0.1", 1883, False
    yerel_ad = f"{socket.gethostname()}.local".lower()
    if host.lower() != yerel_ad:
        raise SystemExit(f"Reddedildi: '{host}' bu bilgisayarın broker'ı değil. İzin verilenler: "
                         f"127.0.0.1, localhost, {yerel_ad}")
    try:
        ip = socket.getaddrinfo(host, 8883)[0][4][0]
    except OSError as e:
        raise SystemExit(f"{host} çözülemedi: {e}")
    if ip not in kendi_adreslerim():
        raise SystemExit(f"Reddedildi: {host} → {ip}, bu bilgisayarın adresi değil")
    return host, 8883, True


# ---------------- MQTT ----------------

class Saldirgan:
    """test_dugum hesabıyla bağlanan istemci; PUBACK sürelerini tutar."""

    def __init__(self, host, port, tls):
        kullanici, parola = ortak.dugum_hesabi(DUGUM)
        # 8883'te istemci kimliği = kullanıcı adı olmalı (GUVENLIK.md §4.2)
        self.c = mqtt.Client(client_id=DUGUM if tls else f"saldiri-demo-{secrets.token_hex(2)}",
                             protocol=mqtt.MQTTv5,
                             callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        self.c.username_pw_set(kullanici, parola)
        if tls:
            self.c.tls_set_context(ortak.tls())
        self.bagli = threading.Event()
        self.c.on_connect = lambda c, u, f, kod, o: kod == 0 and self.bagli.set()
        self.c.connect(host, port, keepalive=30)
        self.c.loop_start()
        if not self.bagli.wait(10):
            raise SystemExit(f"broker'a bağlanılamadı ({host}:{port})")

    def yayinla(self, yuk, konu=KONU):
        bilgi = self.c.publish(konu, yuk, qos=1)
        bilgi.wait_for_publish(5)
        return bilgi.is_published()

    def kapat(self):
        self.c.loop_stop()
        self.c.disconnect()


def imzali_duman(deger, anahtar=None, sayac=None):
    veri = {"dugum": DUGUM, "sensor": "duman", "deger": deger, "zaman": int(time.time())}
    if anahtar is None:
        return ortak.imzali(DUGUM, KONU, veri, sayac)
    return imza.imzala(anahtar, KONU, veri, imza.sayac() if sayac is None else sayac)


# ---------------- Ölçüm ----------------

def olay_bekle(ws, sensorler, sure=BEKLEME):
    """
    WS'den test_dugum'un istenen türdeki olaylarını toplar: [(olay, varış perf_counter)].
    sensorler: beklenen türlerin listesi (aynı tür birden çok kez olabilir).
    """
    gelen, son = [], time.perf_counter() + sure
    while time.perf_counter() < son:
        try:
            mesaj = json.loads(ws.recv(timeout=max(0.05, son - time.perf_counter())))
        except TimeoutError:
            break
        v = mesaj.get("veri") or {}
        if mesaj.get("tip") == "olay" and v.get("dugum") == DUGUM and v.get("sensor") in sensorler:
            gelen.append((v, time.perf_counter()))
            if len(gelen) >= len(sensorler):
                break
    return gelen


def gecmis_say(deger):
    kod, satirlar = ts.api_istek(f"/api/gecmis?sensor=duman&dugum={DUGUM}&limit=200")
    return sum(s["deger"] == deger for s in satirlar) if kod == 200 else None


def butunluk_sayaclari():
    kod, liste = ts.api_istek("/api/butunluk")
    return next((d for d in liste if d["dugum"] == DUGUM), {}) if kod == 200 else {}


def bekleme_suresini_gec(turler=("imza_yok", "imza_gecersiz", "tekrar_oynatma", "supheli_veri")):
    """
    Aynı tür olay 30 sn içinde tekrar yazılmaz: önceki demodan/testten kalanı bekle.
    Son olay zamanı hem olay listesinden hem backend'in bellekteki sel korumasından
    (/api/butunluk son_olay) alınır: önceki çalıştırmanın temizliği olayları silmiş olabilir.
    """
    _, olaylar = ts.api_istek("/api/olaylar?limit=100")
    son = max((o["zaman"] for o in olaylar if o["dugum"] == DUGUM and o["sensor"] in turler),
              default=0)
    bellek = butunluk_sayaclari().get("son_olay") or {}
    son = max([son] + [z for t, z in bellek.items() if t in turler])
    kalan = config.BUTUNLUK_OLAY_BEKLEME_SN + 1 - (time.time() - son)
    if kalan > 0:
        print(f"Önceki bütünlük olayından {config.BUTUNLUK_OLAY_BEKLEME_SN:g} sn geçmedi, "
              f"{kalan:.0f} sn bekleniyor...")
        time.sleep(kalan)


def senaryo(ad, aciklama, ws, adimlar, beklenen, kontrol=None):
    """adimlar(): son yayının perf_counter anını döndürür. beklenen: olay türleri."""
    print(f"\n[{ad}] {aciklama}")
    t0 = adimlar()
    gelen = olay_bekle(ws, beklenen)
    sonuc = {"ad": ad, "aciklama": aciklama, "olaylar": [], "sure_ms": None, "kontroller": []}
    for olay, varis in gelen:
        sure = (varis - t0) * 1000
        sonuc["olaylar"].append({"sensor": olay["sensor"], "seviye": olay["seviye"],
                                 "attack": olay.get("attack"), "kural": olay.get("kural"),
                                 "mesaj": olay["mesaj"], "sure_ms": round(sure, 1)})
        print(f"    → {olay['seviye']:7} {olay['sensor']:15} {olay.get('attack') or '-':6} "
              f"{sure:6.1f} ms  {olay['mesaj']}")
    if gelen:
        sonuc["sure_ms"] = round(max((v - t0) * 1000 for _, v in gelen), 1)
    gelen_turler = sorted(o["sensor"] for o, _ in gelen)
    sonuc["kontroller"].append((f"beklenen olay: {', '.join(beklenen)}",
                                gelen_turler == sorted(beklenen)))
    for k in (kontrol() if kontrol else []):
        sonuc["kontroller"].append(k)
    for ad_, ok in sonuc["kontroller"]:
        print(f"    {'✓' if ok else '✗'} {ad_}")
    sonuc["basarili"] = all(ok for _, ok in sonuc["kontroller"])
    return sonuc


def calistir(host=None):
    """Senaryoları (a, b, c, d1, d2) çalıştırır, sonuç listesini döndürür (T26 da kullanır)."""
    host, port, tls = broker_sec(host)
    print(f"Broker: {host}:{port} ({'TLS' if tls else 'yalnızca yerel, şifresiz'}), "
          f"hesap: {DUGUM} (test)")
    bekleme_suresini_gec()
    s = Saldirgan(host, port, tls)
    sonuclar = []
    try:
        with ts.ws_baglan() as ws:
            # Başlangıç: histerezisi normale çek (önceki testlerden alarmda kalmış olabilir)
            for v in (1500, 400):
                s.yayinla(imzali_duman(v))
                time.sleep(0.3)
            olay_bekle(ws, ["_"], 0.8)  # bekleyen olayları boşalt
            sifir_once = gecmis_say(0)
            ist_once = butunluk_sayaclari()

            def a():
                s.yayinla(json.dumps({"dugum": DUGUM, "sensor": "duman", "deger": 0,
                                      "zaman": int(time.time())}))
                return time.perf_counter()
            sonuclar.append(senaryo("a", "İmzasız sahte duman=0", ws, a, ["imza_yok"], lambda: [
                ("duman=0 geçmişe yazılmadı", gecmis_say(0) == sifir_once)]))

            def b():
                s.yayinla(imzali_duman(0, anahtar=secrets.token_bytes(32)))
                return time.perf_counter()
            sonuclar.append(senaryo("b", "Yanlış anahtarla imzalı duman=0", ws, b,
                                    ["imza_gecersiz"], lambda: [
                ("duman=0 geçmişe yazılmadı", gecmis_say(0) == sifir_once)]))

            gercek = imzali_duman(250 + secrets.randbelow(50))
            deger = json.loads(gercek)["deger"]
            sayi = {}

            def c():
                s.yayinla(gercek)            # gerçek düğümün mesajı (yakalandığını varsay)
                time.sleep(0.5)
                sayi["once"] = gecmis_say(deger)
                s.yayinla(gercek)            # aynı baytlar yeniden
                return time.perf_counter()
            sonuclar.append(senaryo("c", "Gerçek mesajın tekrar oynatılması", ws, c,
                                    ["tekrar_oynatma"], lambda: [
                ("ilk (gerçek) mesaj kabul edildi", sayi["once"] >= 1),
                ("tekrar oynatılan kayda girmedi", gecmis_say(deger) == sayi["once"])]))

            def d1():
                s.yayinla(imzali_duman(3300))
                time.sleep(0.5)
                s.yayinla(imzali_duman(120))     # tek örnekte 3180 düşüş: MQ-2 için olanaksız
                return time.perf_counter()
            sonuclar.append(senaryo("d1", "Olanaksız hızda düşüş 3300 → 120 (imza doğru)", ws, d1,
                                    ["supheli_veri"], lambda: [
                ("normale dönüş alarmı da işlendi (bastırılmadı)",
                 any(o["sensor"] == "duman" and o["deger"] == 120
                     for o in ts.api_istek("/api/olaylar?limit=20")[1]))]))

            def d2():
                s.yayinla(imzali_duman(5000))    # 12 bit ADC'de olanaksız
                return time.perf_counter()
            sonuclar.append(senaryo("d2", "ADC aralığı dışı duman=5000 (imza doğru)", ws, d2,
                                    ["supheli_veri"], lambda: [
                ("eşik alarmı bastırılmadı (5000 için yüksek olay da var)",
                 any(o["sensor"] == "duman" and o["deger"] == 5000
                     for o in ts.api_istek("/api/olaylar?limit=20")[1]))]))
            for v in (3500, 2000, 1000, 400):  # normale kademeli dönüş
                s.yayinla(imzali_duman(v))
                time.sleep(0.2)
            ist_son = butunluk_sayaclari()
            print("\nBütünlük sayaçları (test_dugum, bu çalıştırmada): " + ", ".join(
                f"{k} +{ist_son.get(k, 0) - ist_once.get(k, 0)}"
                for k in ("imzali", "imza_yok", "imza_gecersiz", "tekrar_oynatma")))
    finally:
        s.kapat()
    return sonuclar


def rapor_yaz(sonuclar, host):
    satirlar = [
        "# Saldırı demosu sonucu",
        "",
        f"{datetime.now():%d.%m.%Y %H:%M:%S}, `scripts/saldiri_demo.py`, broker {host}, "
        f"hesap `{DUGUM}` (test). Süre: yayın → panel WebSocket'ine olayın varışı.",
        "",
        "| Senaryo | Tepki (olay, seviye, ATT&CK) | Süre | Sonuç |",
        "|---|---|---|---|",
    ]
    for s in sonuclar:
        tepki = "<br>".join(f"`{o['sensor']}` {o['seviye']} {o['attack'] or ''} — {o['mesaj']}"
                            for o in s["olaylar"]) or "olay yok"
        sureler = ", ".join(f"{o['sure_ms']:.0f} ms" for o in s["olaylar"]) or "-"
        satirlar.append(f"| ({s['ad']}) {s['aciklama']} | {tepki} | {sureler} | "
                        f"{'BAŞARILI' if s['basarili'] else 'BAŞARISIZ'} "
                        f"({sum(ok for _, ok in s['kontroller'])}/{len(s['kontroller'])}) |")
    with open(SONUC, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(satirlar) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Bütünlük/tutarlılık saldırı demosu (yalnızca yerel)")
    ap.add_argument("--host", help="127.0.0.1 (varsayılan), localhost ya da <bu bilgisayar>.local")
    ap.add_argument("--temizle", action="store_true", help="sonda test_dugum kayıtlarını sil")
    arg = ap.parse_args()
    broker_sec(arg.host)  # izin denetimi her şeyden önce
    baslangic = ts.son_kayit_idleri()
    with ts.gecici_kullanicilar("admin") as oturum:
        ts.TOKEN = oturum["admin"]["token"]
        sonuclar = calistir(arg.host)
    rapor_yaz(sonuclar, arg.host or "127.0.0.1")
    if arg.temizle:
        ts.test_verisini_temizle(baslangic)
    tamam = all(s["basarili"] for s in sonuclar)
    print(f"\n{sum(s['basarili'] for s in sonuclar)}/{len(sonuclar)} senaryo beklenen tepkiyi "
          f"verdi → {os.path.relpath(SONUC, KOK)}")
    sys.exit(0 if tamam else 1)


if __name__ == "__main__":
    main()
