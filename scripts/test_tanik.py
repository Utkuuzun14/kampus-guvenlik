"""
Ağ Tanıklığı testleri (firmware 1.5.0, docs/SOZLESMELER.md §3.2, §4.4):
  T27 rf mesajı: imza + sayaç, doğrulama, /api/tanik ve WS "tanik"
  T28 PIR uyuşmazlığı (PIR 1, RF sessiz, kalite yeterli): tek → bilgi, 10 dk'da 3 → hayalet_hareket
  T29 RF uyuşmazlığı (RF sürekli hareket, PIR 0): tek → bilgi, 10 dk'da 3 → sensor_korleme
  T30 tanık zayıf / kanıt yok / doğrulandı (zayıf tanıkta "hareket yok" denmez)
  T31 eski firmware uyumluluğu (rf yayınlamayan düğümde kurallar sessiz)
  T32 karar modeli: tırmanma ve kritik "fiziksel sızma şüphesi" (uyuşmazlık + yeni cihaz + mesai dışı)
  T33 imzalı tanık kalitesi: gecerli_ornek / beklenen_ornek / rssi_medyan / kalibrasyon_id (HMAC)
Her testin birim kısmı saf fonksiyonları sahte saatle, canlı kısmı test_dugum hesabıyla yerel
broker üzerinden backend'i dener. scripts/test_senaryolari.py içinden çalışır; tek başına da:
    python scripts/test_tanik.py
Gerçek kartın adına (dugum1) yayın yapılmaz.
"""
import json
import os
import random
import secrets
import sys
import time
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
from app import attack, butunluk, config, imza, kurallar, tanik  # noqa: E402
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402
from test_butunluk import Kontrol  # noqa: E402

DUGUM = ts.DUGUM
RF_KONU = f"kampus/guvenlik/{DUGUM}/rf"
A = {"pencere": 3.0, "tur": 3.0, "gecikme": 1.5, "zaman_asimi": 5.0, "kapsama": 0.6,
     "isinma": 10.0, "ornek_oran": 0.6, "rssi_en_az": -85, "korleme_sure": 5, "korleme_pay": 0.3, "tekrar_pencere": 600.0,
     "tekrar_esik": 3}


def rf_veri(skor, hareket, kal="tamam", esik=0.3, **kalite):
    v = {"dugum": DUGUM, "skor": skor, "esik": esik if kal == "tamam" else 0.0,
         "hareket": hareket if kal == "tamam" else 0, "kalibrasyon": kal,
         "kalibrasyon_id": "7e57-1", "yontem": "csi", "paket": 50, "gecerli_ornek": 49,
         "beklenen_ornek": 50, "rssi_medyan": -55, "zaman": int(time.time())}
    v.update(kalite)
    return v


def rf_yayinla(client, skor, hareket, kal="tamam", **kalite):
    client.publish(RF_KONU, ortak.imzali(DUGUM, RF_KONU, rf_veri(skor, hareket, kal, **kalite)),
                   qos=1)


def k_rf(skor, hareket, kal="tamam", esik=0.3, **kalite):
    return tanik.ayikla(rf_veri(skor, hareket, kal, esik, **kalite), A)


def sessiz(d, bas, bit, kal="tamam"):
    """[bas, bit) her saniye sessiz RF örneği."""
    for t in range(int(bas), int(bit)):
        tanik.rf_ekle(d, k_rf(0.12, 0, kal), float(t), A)


def kararlar_(liste):
    return [k["karar"] for k in liste]


def tur(client, pir, skor, hareket, kal="tamam"):
    """Bir PIR turu (3 sn): ölçüm + 1 sn arayla 3 RF örneği (firmware ile aynı tempo)."""
    ts.yayinla(client, "hareket", pir)
    for _ in range(3):
        rf_yayinla(client, skor + random.uniform(-0.03, 0.03), hareket, kal)
        time.sleep(1)


def tanik_ozeti():
    _, liste = ts.api_istek("/api/tanik")
    return next((d for d in liste if d["dugum"] == DUGUM), None)


def yeni_olaylar(onceki_id):
    _, olaylar = ts.api_istek("/api/olaylar?limit=200")
    return [o for o in olaylar if o["id"] > onceki_id and o["dugum"] == DUGUM]


def olay_bekle(onceki_id, sensor, sure=8, kosul=None):
    son = time.time() + sure
    while time.time() < son:
        for o in yeni_olaylar(onceki_id):
            if o["sensor"] == sensor and (kosul is None or kosul(o)):
                return o
        time.sleep(0.5)
    return None


def bekleme_gec(tur_):
    """Aynı uyarı olayı düğüm başına TANIK_OLAY_BEKLEME_SN içinde tekrar yazılmaz."""
    _, liste = ts.api_istek("/api/butunluk")
    son = (next((d for d in liste if d["dugum"] == DUGUM), {}).get("son_olay") or {}).get(tur_, 0)
    kalan = config.TANIK_OLAY_BEKLEME_SN + 1 - (time.time() - son)
    if kalan > 0:
        print(f"    ({tur_} bekleme süresi: {kalan:.0f} sn bekleniyor)")
        time.sleep(kalan)


def hareket_bekleme_gec():
    if ts.SON_HAREKET[0] is not None:
        kalan = config.HAREKET_BEKLEME_SN + 0.5 - (time.monotonic() - ts.SON_HAREKET[0])
        if kalan > 0:
            print(f"    (hareket bekleme süresi: {kalan:.0f} sn bekleniyor)")
            time.sleep(kalan)


def isin(client, turlar=6):
    """Canlı: RF bağlantısı ısınsın (TANIK_ISINMA_SN) ve pencere kapsaması dolsun."""
    ts.yayinla(client, "hareket", 0)
    for _ in range(turlar):
        tur(client, 0, 0.12, 0)


def uyusmazlik_sayisi(tur_):
    oz = tanik_ozeti() or {}
    return (oz.get("uyusmazlik_10dk") or {}).get(tur_, 0)


# ---------------- T27 ----------------

def test_rf(client):
    k = Kontrol("T27", "Ağ Tanıklığı: rf mesajı (imza, sayaç, doğrulama, API)")
    try:
        d = f"birim_{secrets.token_hex(3)}"
        konu = f"kampus/guvenlik/{d}/rf"
        ak = imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), d)
        v = {**rf_veri(0.41, 1), "dugum": d}
        m = imza.imzala(ak, konu, v, 100)
        try:
            k("imzalı rf kabul", butunluk.dogrula(konu, d, m).durum == "imzali")
            k("aynı rf tekrar → tekrar_oynatma",
              butunluk.dogrula(konu, d, m).durum == "tekrar_oynatma")
            k("skoru değiştirilmiş rf → imza_gecersiz",
              butunluk.dogrula(konu, d, imza.imzala(ak, konu, v, 101).replace(
                  b'"skor":0.41', b'"skor":0.01')).durum == "imza_gecersiz")
            k("imzasız rf → imza_yok", butunluk.dogrula(konu, d, json.dumps(v).encode()).durum
              == "imza_yok")
        finally:
            butunluk.sayac_sifirla(d)
            butunluk._istatistik.pop(d, None)
        k("geçerli kayıt ayrıştırılır", k_rf(0.41, 1) is not None)
        k("aralık dışı skor / bool hareket / bilinmeyen kalibrasyon yok sayılır",
          tanik.ayikla({**rf_veri(1.7, 1)}) is None
          and tanik.ayikla({**rf_veri(0.4, 1), "hareket": True}) is None
          and tanik.ayikla({**rf_veri(0.4, 1), "kalibrasyon": "x"}) is None
          and tanik.ayikla({**rf_veri(float("nan"), 1)}) is None)
        k("kalibrasyon sürerken / geçersizken hareket=1 gelse de 0 ve örnek geçersiz",
          tanik.ayikla({**rf_veri(0.9, 1), "kalibrasyon": "suruyor"})["hareket"] == 0
          and tanik.ayikla({**rf_veri(0.9, 1), "kalibrasyon": "gecersiz"})["gecerli"] is False)
        k("config aboneliği ve ACL +/rf içeriyor",
          ("kampus/guvenlik/+/rf", 1) in config.MQTT_KONULAR
          and "topic read kampus/guvenlik/+/rf" in open(
              os.path.join(KOK, "backend", "mosquitto.acl"), encoding="utf-8").read())

        # Canlı: imzalı rf → /api/tanik ve WS
        with ts.ws_baglan() as ws:
            rf_yayinla(client, 0.123, 0)
            gelen = None
            son = time.time() + 5
            while time.time() < son and gelen is None:
                try:
                    msg = json.loads(ws.recv(timeout=1))
                except Exception:
                    continue
                if msg.get("tip") == "tanik" and msg["veri"]["dugum"] == DUGUM:
                    gelen = msg["veri"]
        k("WS 'tanik' mesajı geldi (skor 0.123, kalite alanı var)",
          gelen is not None and abs(gelen["son"]["skor"] - 0.123) < 1e-6 and "kalite" in gelen)
        oz = tanik_ozeti()
        k("/api/tanik: test_dugum rf_var, seri döner (yeni bağlantı: ısınmada 'zayif')",
          oz is not None and oz["tanik"] in ("var", "zayif") and oz["rf_var"]
          and len(oz["rf_seri"]) >= 1)
        client.publish(RF_KONU, json.dumps(rf_veri(0.5, 1)), qos=1)   # imzasız
        time.sleep(1.5)
        k("imzasız canlı rf reddedildi (tanığa girmedi)", tanik_ozeti()["son"]["skor"] != 0.5)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T28 ----------------

def test_pir_uyusmazligi(client):
    k = Kontrol("T28", "PIR uyuşmazlığı (PIR 1, RF sessiz) ve tırmanma")
    try:
        d = tanik.yeni_durum()
        sessiz(d, 0, 21)                        # t = 0..20: kalibre, sessiz RF (ısınma bitti)
        bekle = tanik.pir_ekle(d, 1, 20.5, 41, A)
        k("PIR 0 → 1 kenarı karar bekler (pencere + gecikme)", bekle == 4.5)
        k("pencere kapanmadan karar yok", tanik.rf_ekle(d, k_rf(0.1, 0), 21.0, A)[0] == [])
        tum = []
        for t in (22.0, 23.0, 24.0, 25.0):
            tum += tanik.rf_ekle(d, k_rf(0.1, 0), t, A)[0]
        k("RF sessiz, kalite yeterli → pir_uyusmazligi (teşhis değil, uyuşmazlık)",
          kararlar_(tum) == ["pir_uyusmazligi"] and tum[0]["olay_id"] == 41
          and tum[0]["neden"] is None)
        k("PIR 1 → 1 yeni kenar değil", tanik.pir_ekle(d, 1, 26.0, None, A) is None)
        k("tırmanma: 1. ve 2. uyuşmazlık bilgi, 3. uyarı",
          [tanik.tirmanma(d, "pir_uyusmazligi", t, A)[0] for t in (30.0, 200.0, 400.0)]
          == ["bilgi", "bilgi", "uyari"])
        k("10 dk'dan eski uyuşmazlık sayılmaz",
          tanik.tirmanma(d, "pir_uyusmazligi", 900.0, A) == ("bilgi", 2))
        k("ATT&CK: tek uyuşmazlık eşlenmez, tekrarı (hayalet_hareket) T0832",
          attack.teknik("pir_uyusmazligi") is None and attack.teknik("hayalet_hareket") == "T0832")

        # Canlı: 3 kenar → bilgi kayıtları + hayalet_hareket (orta)
        bekleme_gec("hayalet_hareket")
        hareket_bekleme_gec()
        n0 = uyusmazlik_sayisi("pir_uyusmazligi")
        isin(client)
        onceki = ts.son_olay_id()
        for i in range(config.TANIK_TEKRAR_ESIK):
            ts.yayinla(client, "hareket", 1)
            if i == 0:
                ts.SON_HAREKET[0] = time.monotonic()
            for _ in range(3):
                rf_yayinla(client, 0.12, 0)
                time.sleep(1)
            for _ in range(3):
                tur(client, 0, 0.12, 0)
        bilgi = [o for o in yeni_olaylar(onceki) if o["sensor"] == "pir_uyusmazligi"]
        k(f"her uyuşmazlık bilgi kaydı (tanik_pir_uyusmazligi), {len(bilgi)} kayıt",
          len(bilgi) >= config.TANIK_TEKRAR_ESIK
          and all(o["seviye"] == "bilgi" and o["kural"] == "tanik_pir_uyusmazligi"
                  and o["attack"] is None for o in bilgi))
        if n0 == 0:
            ilk = min(bilgi, key=lambda o: o["id"]) if bilgi else None
            k("ilk uyuşmazlıktan uyarı olayı oluşmadı (tek uyuşmazlık = bilgi)",
              ilk is not None and not any(o["sensor"] == "hayalet_hareket" and o["id"] < ilk["id"]
                                          for o in yeni_olaylar(onceki)))
        hayalet = olay_bekle(onceki, "hayalet_hareket", 5)
        k("tekrar → hayalet_hareket (orta, tanik_hayalet, T0832), mesaj 'olası' der",
          hayalet is not None and hayalet["seviye"] == "orta"
          and hayalet["kural"] == "tanik_hayalet" and hayalet["attack"] == "T0832"
          and "olası" in hayalet["mesaj"])
        hareket = olay_bekle(onceki, "hareket", 2, lambda o: o.get("tanik"))
        k("hareket olayı alarm olarak kaldı, tanık: uyusmazlik",
          hareket is not None and hareket["tanik"] == "uyusmazlik")
        k("panel kararı: pir_uyusmazligi", tanik_ozeti()["karar"] == "pir_uyusmazligi")
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T29 ----------------

def test_rf_uyusmazligi(client):
    k = Kontrol("T29", "RF uyuşmazlığı (RF hareket, PIR 0) ve tırmanma")
    try:
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        sonuc = []
        for i in range(1, 8):
            if i % 3 == 0:
                tanik.pir_ekle(d, 0, float(i), None, A)
            sonuc.append(tanik.rf_ekle(d, k_rf(0.6, 1), float(i), A)[1])
        k("5 ardışık belirgin geçerli RF saniyesi + PIR 0 → rf_uyusmazligi (bir kez)",
          sonuc[:4] == [None] * 4 and sonuc[4] is not None and sonuc[5:] == [None, None]
          and d["son_karar"][0] == "rf_uyusmazligi")
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        for i in range(1, 8):
            if i == 3:
                tanik.pir_ekle(d, 1, 3.0, None, A)
            r = tanik.rf_ekle(d, k_rf(0.6, 1), float(i), A)[1]
        k("koşu sırasında PIR 1 → uyuşmazlık yok (gerçek hareket)", r is None)
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        r = [tanik.rf_ekle(d, k_rf(0.33, 1), float(i), A)[1] for i in range(1, 9)]
        k("eşiğe yakın (skor < eşik + 0,3 × (1 − eşik)) RF → uyuşmazlık yok", not any(r))
        k("yüksek eşikte de belirgin hareket tanınır (eşik 0,82 → sınır 0,874; eski 1,3 × eşik = 1,07 olanaksızdı)",
          abs(tanik.belirgin_esik(0.82, A) - 0.874) < 1e-9 and tanik.belirgin_esik(0.82, A) < 1.0)
        d = tanik.yeni_durum()
        r = [tanik.rf_ekle(d, k_rf(0.6, 1), float(i), A)[1] for i in range(1, 9)]
        k("PIR verisi yoksa karar verilmez", not any(r))
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        r = []
        for i in range(1, 12):
            if i % 3 == 0:
                tanik.pir_ekle(d, 0, float(i), None, A)
            skor, h = (0.1, 0) if i in (4, 5, 6) else (0.6, 1)
            r.append(tanik.rf_ekle(d, k_rf(skor, h), float(i), A)[1])
        k("3 sn sessizlik koşuyu böler (3 + 5 → yalnızca ikinci koşuda)",
          sum(x is not None for x in r) == 1 and r[10] is not None)
        k("ATT&CK: tek uyuşmazlık eşlenmez, tekrarı (sensor_korleme) T0815",
          attack.teknik("rf_uyusmazligi") is None and attack.teknik("sensor_korleme") == "T0815")

        bekleme_gec("sensor_korleme")
        onceki = ts.son_olay_id()
        tur(client, 0, 0.12, 0)
        for _ in range(config.TANIK_TEKRAR_ESIK):
            tur(client, 0, 0.65, 1)
            tur(client, 0, 0.65, 1)
            tur(client, 0, 0.12, 0)
        bilgi = [o for o in yeni_olaylar(onceki) if o["sensor"] == "rf_uyusmazligi"]
        k(f"her RF uyuşmazlığı bilgi kaydı, {len(bilgi)} kayıt",
          len(bilgi) >= config.TANIK_TEKRAR_ESIK
          and all(o["seviye"] == "bilgi" and o["kural"] == "tanik_rf_uyusmazligi" for o in bilgi))
        olay = olay_bekle(onceki, "sensor_korleme", 3)
        k("tekrar → sensor_korleme (orta, tanik_korleme, T0815)",
          olay is not None and olay["seviye"] == "orta" and olay["kural"] == "tanik_korleme"
          and olay["attack"] == "T0815")
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T30 ----------------

def test_tanik_zayif(client):
    k = Kontrol("T30", "Tanık zayıf / kanıt yok / doğrulandı")
    try:
        d = tanik.yeni_durum()
        sessiz(d, 0, 20)
        k("RF 5 sn'den eski → tanık 'yok'", tanik.tanik_durumu(d, 25.0, A) == "yok")
        tanik.pir_ekle(d, 1, 30.0, 7, A)
        k("RF kesikken PIR kenarı → 'kanit_yok' (zamanlayıcıyla)",
          kararlar_(tanik.kararlari_coz(d, 35.0, A)) == ["kanit_yok"])

        d = tanik.yeni_durum()
        sessiz(d, 0, 5, "suruyor")
        k("kalibrasyon sürerken durum 'kalibrasyon'",
          tanik.tanik_durumu(d, 4.5, A) == "kalibrasyon")
        d = tanik.yeni_durum()
        sessiz(d, 0, 30, "gecersiz")
        tanik.pir_ekle(d, 1, 30.0, None, A)
        sessiz(d, 30, 35, "gecersiz")
        z = tanik.kararlari_coz(d, 35.0, A)
        k("kalibrasyon geçersiz → 'tanik_zayif' (pir_uyusmazligi DEĞİL), neden yazılı",
          kararlar_(z) == ["tanik_zayif"] and "gecersiz" in (z[0]["neden"] or ""))
        k("kalibrasyon geçersizken düğüm durumu 'zayif'",
          tanik.tanik_durumu(d, 34.5, A) == "zayif")

        d = tanik.yeni_durum()
        sessiz(d, 0, 6)                         # bağlantı t=0'da kuruldu
        tanik.pir_ekle(d, 1, 6.5, None, A)
        sessiz(d, 6, 11)
        k("bağlantı yeni kuruldu (ısınma) → 'tanik_zayif'",
          [(x["karar"], x["neden"]) for x in tanik.kararlari_coz(d, 11.0, A)]
          == [("tanik_zayif", "bağlantı yeni kuruldu")])

        d = tanik.yeni_durum()
        for t in range(0, 30, 3):               # 3 sn'de bir örnek: kapsama %33
            tanik.rf_ekle(d, k_rf(0.1, 0), float(t), A)
        tanik.pir_ekle(d, 1, 30.0, None, A)
        tanik.rf_ekle(d, k_rf(0.1, 0), 30.0, A)
        tanik.rf_ekle(d, k_rf(0.1, 0), 33.0, A)
        z = tanik.kararlari_coz(d, 35.0, A)
        k("geçerli örnek az (seyrek RF) → 'tanik_zayif'",
          kararlar_(z) == ["tanik_zayif"] and "geçerli örnek az" in z[0]["neden"])

        d = tanik.yeni_durum()
        sessiz(d, 0, 20)
        tanik.pir_ekle(d, 0, 0.0, None, A)
        tanik.pir_ekle(d, 1, 20.0, 9, A)
        tanik.rf_ekle(d, k_rf(0.7, 1), 21.0, A)
        tanik.rf_ekle(d, k_rf(0.2, 0), 22.0, A)
        k("RF hareket pencerede (+1 sn) → doğrulandı",
          kararlar_(tanik.kararlari_coz(d, 24.5, A)) == ["dogrulandi"])
        d = tanik.yeni_durum()
        sessiz(d, 0, 15)
        tanik.rf_ekle(d, k_rf(0.7, 1), 15.0, A)
        sessiz(d, 16, 21)
        tanik.pir_ekle(d, 1, 20.5, None, A)
        k("RF hareket PIR turunun başında (−5,5 sn) → doğrulandı",
          kararlar_(tanik.kararlari_coz(d, 25.0, A)) == ["dogrulandi"])
        k("olaylar.tanik eşlemesi: zayif / yok / uyusmazlik / dogrulandi",
          tanik.OLAY_TANIK == {"dogrulandi": "dogrulandi", "pir_uyusmazligi": "uyusmazlik",
                               "tanik_zayif": "zayif", "kanit_yok": "yok"})

        # Canlı 1: kalibrasyon geçersizken PIR → hareket olayı "zayif", uyuşmazlık kaydı yok
        hareket_bekleme_gec()
        ts.yayinla(client, "hareket", 0)
        for _ in range(4):
            tur(client, 0, 0.12, 0, "gecersiz")
        onceki = ts.son_olay_id()
        ts.yayinla(client, "hareket", 1)
        ts.SON_HAREKET[0] = time.monotonic()
        for _ in range(3):
            rf_yayinla(client, 0.12, 0, "gecersiz")
            time.sleep(1)
        tur(client, 0, 0.12, 0, "gecersiz")
        hareket = olay_bekle(onceki, "hareket", 3, lambda o: o.get("tanik"))
        k("canlı: geçersiz kalibrasyonda hareket olayı tanık 'zayif'",
          hareket is not None and hareket["tanik"] == "zayif")
        k("canlı: zayıf tanıkta uyuşmazlık/hayalet olayı yok",
          not any(o["sensor"] in ("pir_uyusmazligi", "hayalet_hareket")
                  for o in yeni_olaylar(onceki)))
        oz = tanik_ozeti()
        k("canlı: panel düğüm durumu 'zayif', kalite 'zayif' ve nedenli",
          oz["tanik"] == "zayif" and oz["kalite"]["durum"] == "zayif" and oz["kalite"]["neden"])

        # Canlı 2: doğrulanmış hareket (PIR 1 + RF hareket)
        hareket_bekleme_gec()
        isin(client)
        onceki = ts.son_olay_id()
        ts.yayinla(client, "hareket", 1)
        ts.SON_HAREKET[0] = time.monotonic()
        for _ in range(3):
            rf_yayinla(client, 0.7, 1)
            time.sleep(1)
        tur(client, 0, 0.6, 1)
        hareket = olay_bekle(onceki, "hareket", 3, lambda o: o.get("tanik"))
        k("canlı: hareket olayı tanık 'dogrulandi'",
          hareket is not None and hareket["tanik"] == "dogrulandi")
        k("canlı: doğrulanmış harekette uyuşmazlık olayı yok",
          not any(o["sensor"] in ("pir_uyusmazligi", "hayalet_hareket")
                  for o in yeni_olaylar(onceki)))
        tur(client, 0, 0.1, 0)
        time.sleep(config.TANIK_RF_ZAMAN_ASIMI_SN + 1)
        k("canlı: RF kesilince /api/tanik 'yok'", tanik_ozeti()["tanik"] == "yok")
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T31 ----------------

def test_eski_firmware(client):
    k = Kontrol("T31", "Eski firmware (rf yok) uyumluluğu")
    try:
        d = tanik.yeni_durum()
        k("hiç RF yok: PIR kenarı karar beklemez (kural sessiz)",
          tanik.pir_ekle(d, 1, 1.0, 5, A) is None and d["bekleyen"] == [])
        k("hiç RF yok: durum 'yok'", tanik.tanik_durumu(d, 1.0, A) == "yok")
        d = tanik.yeni_durum()
        tanik.rf_ekle(d, k_rf(0.1, 0), 0.0, A)
        tanik.pir_ekle(d, 0, 200.0, None, A)
        k("RF 120 sn'den uzun süredir yok → eski firmware gibi (kural sessiz)",
          tanik.pir_ekle(d, 1, 203.0, 6, A) is None)
        k("RF uyuşmazlığı eski firmware'de oluşamaz (RF yok)",
          tanik.korleme_denetle(tanik.yeni_durum(), 1.0, k_rf(0.1, 0), A) is None)
        b = f"birim_{secrets.token_hex(3)}"
        oz = tanik.ozet(b)
        k("rf yayınlamayan düğümün özeti: tanık yok, rf_var false, seri boş, kalite 'yok'",
          oz["tanik"] == "yok" and oz["rf_var"] is False and oz["rf_seri"] == []
          and oz["kalite"]["durum"] == "yok")
        tanik.sifirla(b)
        _, liste = ts.api_istek("/api/tanik")
        k("/api/tanik bilinen tüm düğümleri döndürür",
          {d_["dugum"] for d_ in liste} >= set(config.DUGUM_KONUMLARI))
        onceki = ts.son_olay_id()
        ts.yayinla(client, "duman", 300)
        time.sleep(1)
        k("1.4.0 biçimli ölçüm kabul edildi (ret olayı yok)",
          not any(o["sensor"] in ("imza_yok", "imza_gecersiz", "tekrar_oynatma")
                  for o in yeni_olaylar(onceki)))
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T32 ----------------

def test_sizma_suphesi(client):
    k = Kontrol("T32", "Karar modeli: uyuşmazlık + yeni cihaz + mesai dışı → kritik şüphe")
    try:
        gece = datetime(2026, 12, 19, 2, 0, tzinfo=config.SAAT_DILIMI)
        mesai = datetime(2026, 12, 18, 10, 0, tzinfo=config.SAAT_DILIMI)   # Cuma
        kritik, kural, mesaj = kurallar.suphe_olayi("dugum1", "rf_uyusmazligi", "otomatik", gece)
        k("gece: kritik, korelasyon_tanik, 'ŞÜPHESİ' ve 'kesin teşhis değil'",
          kritik and kural == "korelasyon_tanik" and "ŞÜPHESİ" in mesaj
          and "kesin teşhis değil" in mesaj)
        k("mesai saatinde kritik şüphe üretilmez",
          kurallar.suphe_olayi("dugum1", "pir_uyusmazligi", "otomatik", mesai)[0] is False)
        dur = {}
        T = kurallar.SUPHE_TURLERI
        k("uyuşmazlık sonra yeni cihaz (119 sn) eşleşir",
          kurallar.sizma_korelasyonu(dur, "uyusmazlik", 1, "dugum1", 0, 120, T) is None
          and kurallar.sizma_korelasyonu(dur, "yeni_cihaz", 2, None, 119, 120, T)
          == ("dugum1", [1, 2]))
        dur = {}
        kurallar.sizma_korelasyonu(dur, "yeni_cihaz", 3, None, 0, 120, T)
        k("yeni cihaz sonra uyuşmazlık eşleşir; pencere dışı eşleşmez",
          kurallar.sizma_korelasyonu(dur, "uyusmazlik", 4, "dugum2", 10, 120, T)
          == ("dugum2", [3, 4])
          and kurallar.sizma_korelasyonu(dur, "yeni_cihaz", 5, None, 20, 120, T) is None
          and kurallar.sizma_korelasyonu(dur, "uyusmazlik", 6, "dugum2", 200, 120, T) is None)
        k("ATT&CK: sizma_supheli → T1200", attack.teknik("sizma_supheli") == "T1200")

        # Canlı: mod mesai_disi, RF uyuşmazlığı + test_ag yeni cihaz → sizma_supheli (kritik)
        import test_ag_canli as tac
        from test_guvenlik import TLS_PORT, Istemci
        onceki_mod = ts.api_istek("/api/ayarlar/mod")[1]["mod"]
        ts.mod_ayarla("mesai_disi")
        try:
            onceki = ts.son_olay_id()
            ag_k, ag_p = ortak.dugum_hesabi(tac.AG_TEST)
            with Istemci(ag_k, ag_p, port=TLS_PORT, tls=True) as ag:
                # Bekleyen test hareketlerini fiziksel_sizma ile tüket: yeni cihaz bir hareketle
                # eşleşirse uyuşmazlıkla eşleşmez (tek olay, tek kritik alarm)
                for i in range(6):
                    o_id = ts.son_olay_id()
                    ag.yayinla(f"kampus/guvenlik/{tac.AG_TEST}/olay",
                               tac.yuk("yeni_cihaz", f"{tac.TEST_ONEK}:00:32:{i:02x}"))
                    time.sleep(1.2)
                    if not any(o["sensor"] == "fiziksel_sizma"
                               for o in tac.ag_olaylari(o_id)):
                        break
                tac.son_olay_kaydet()
                isin(client, 2)
                tur(client, 0, 0.65, 1)
                tur(client, 0, 0.65, 1)
                tur(client, 0, 0.12, 0)
            suphe = olay_bekle(onceki, "sizma_supheli", 4)
            k("canlı: sizma_supheli (kritik, korelasyon_tanik, T1200, iliskili 2 olay)",
              suphe is not None and suphe["seviye"] == "kritik"
              and suphe["kural"] == "korelasyon_tanik" and suphe["attack"] == "T1200"
              and len(suphe["iliskili"] or []) == 2)
            k("canlı: mesaj teşhis koymuyor ('ŞÜPHESİ', 'kesin teşhis değil')",
              suphe is not None and "ŞÜPHESİ" in suphe["mesaj"]
              and "kesin teşhis değil" in suphe["mesaj"])
        finally:
            ts.mod_ayarla(onceki_mod)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T33 ----------------

def test_kalite(client):
    k = Kontrol("T33", "İmzalı tanık kalitesi (gecerli_ornek, beklenen_ornek, rssi, kalibrasyon_id)")
    try:
        k("tam kaliteli örnek geçerli", k_rf(0.4, 1)["gecerli"] and k_rf(0.4, 1)["hareket"] == 1)
        az = k_rf(0.7, 1, gecerli_ornek=12)
        k("CSI örneği az (12/50 < 0,6) → geçersiz, hareket 0, neden yazılı",
          not az["gecerli"] and az["hareket"] == 0 and "12/50" in az["neden"])
        k("zayıf sinyal (−90 dBm) → geçersiz", not k_rf(0.4, 0, rssi_medyan=-90)["gecerli"])
        k("bilinmeyen yöntem → geçersiz", "yöntem" in k_rf(0.4, 0, yontem="radar")["neden"])
        import sahte_veri as sv
        import senaryo
        k("sahte üreteç kalibrasyon kimliği (str.format negatif indeks hatası, 19.12)",
          sv.rf_kal_id("dugum2") == "5a20-1")
        k("körleme demosu RF aralığı belirgin sınırın üstünde",
          senaryo.rf_belirgin()[0] > tanik.belirgin_esik(sv.RF_ESIK, A))
        v = rf_veri(0.4, 0)
        for alan in ("gecerli_ornek", "beklenen_ornek", "kalibrasyon_id"):
            eksik = {x: y for x, y in v.items() if x != alan}
            k(f"{alan} yok → geçersiz örnek (biçim kabul, kalite yok)",
              tanik.ayikla(eksik, A) is not None and not tanik.ayikla(eksik, A)["gecerli"])
        k("tutarsız kalite alanı (beklenen 0, bool, metin) → kalite yok",
          not k_rf(0.4, 0, beklenen_ornek=0)["gecerli"]
          and not k_rf(0.4, 0, gecerli_ornek=True)["gecerli"]
          and not k_rf(0.4, 0, rssi_medyan="x")["gecerli"])

        # Kalite alanları HMAC kapsamında
        d = f"birim_{secrets.token_hex(3)}"
        konu = f"kampus/guvenlik/{d}/rf"
        ak = imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), d)
        try:
            m = imza.imzala(ak, konu, {**rf_veri(0.4, 0, gecerli_ornek=12), "dugum": d}, 200)
            for eski, yeni_ in ((b'"gecerli_ornek":12', b'"gecerli_ornek":50'),
                                (b'"rssi_medyan":-55', b'"rssi_medyan":-40'),
                                (b'"kalibrasyon_id":"7e57-1"', b'"kalibrasyon_id":"7e57-9"')):
                k(f"imzalı mesajda {eski.decode().split(':')[0]} değiştirilirse imza_gecersiz",
                  eski in m and butunluk.dogrula(konu, d, m.replace(eski, yeni_)).durum
                  == "imza_gecersiz")
        finally:
            butunluk.sayac_sifirla(d)
            butunluk._istatistik.pop(d, None)

        # Pencere: düşük kaliteli örnekler uyuşmazlık değil "tanik_zayif"
        dd = tanik.yeni_durum()
        for t in range(0, 30):
            tanik.rf_ekle(dd, k_rf(0.1, 0, gecerli_ornek=8), float(t), A)
        tanik.pir_ekle(dd, 1, 30.0, None, A)
        for t in range(30, 35):
            tanik.rf_ekle(dd, k_rf(0.1, 0, gecerli_ornek=8), float(t), A)
        z = tanik.kararlari_coz(dd, 35.0, A)
        k("kalitesiz RF penceresinde PIR → tanik_zayif ('CSI örneği az'), uyuşmazlık değil",
          kararlar_(z) == ["tanik_zayif"] and "CSI örneği az" in z[0]["neden"])
        dd = tanik.yeni_durum()
        tanik.pir_ekle(dd, 0, 0.0, None, A)
        r = []
        for t in range(1, 10):
            if t % 3 == 0:
                tanik.pir_ekle(dd, 0, float(t), None, A)
            r.append(tanik.rf_ekle(dd, k_rf(0.7, 1, gecerli_ornek=8), float(t), A)[1])
        k("kalitesiz RF 'hareket' koşusu RF uyuşmazlığı üretmez", not any(r))
        dd = tanik.yeni_durum()
        for t in range(0, 20):
            tanik.rf_ekle(dd, k_rf(0.1, 0), float(t), A)
        tanik.rf_ekle(dd, k_rf(0.1, 0, kalibrasyon_id="7e57-2"), 20.0, A)
        tanik.pir_ekle(dd, 1, 21.0, None, A)
        for t in range(21, 26):
            tanik.rf_ekle(dd, k_rf(0.1, 0, kalibrasyon_id="7e57-2"), float(t), A)
        z = tanik.kararlari_coz(dd, 26.0, A)
        k("kalibrasyon kimliği değişti → ısınma, 'tanik_zayif (kalibrasyon yenilendi)'",
          [(x["karar"], x["neden"]) for x in z] == [("tanik_zayif", "kalibrasyon yenilendi")])

        # Canlı: kalitesiz rf → /api/tanik kalite zayıf ve alanlar
        for _ in range(3):
            rf_yayinla(client, 0.1, 0, gecerli_ornek=9, rssi_medyan=-71)
            time.sleep(1)
        oz = tanik_ozeti()
        q = oz["kalite"]
        k("canlı: /api/tanik kalite 'zayif', neden 'CSI örneği az', alanlar döner",
          oz["tanik"] == "zayif" and q["durum"] == "zayif" and "CSI örneği az" in q["neden"]
          and q["gecerli_ornek"] == 9 and q["beklenen_ornek"] == 50 and q["rssi"] == -71
          and q["kalibrasyon_id"] == "7e57-1" and q["yontem"] == "csi")
        for _ in range(12):
            rf_yayinla(client, 0.1, 0)
            time.sleep(1)
        q = tanik_ozeti()["kalite"]
        k("canlı: iyi örneklerle kalite 'iyi'", q["durum"] == "iyi" and q["neden"] is None)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


def testleri_calistir(client):
    return [("T27", "Ağ Tanıklığı: rf mesajı", test_rf(client)),
            ("T28", "PIR uyuşmazlığı + tırmanma", test_pir_uyusmazligi(client)),
            ("T29", "RF uyuşmazlığı + tırmanma", test_rf_uyusmazligi(client)),
            ("T30", "Tanık zayıf / kanıt yok", test_tanik_zayif(client)),
            ("T31", "Eski firmware uyumluluğu", test_eski_firmware(client)),
            ("T32", "Sızma şüphesi (kritik)", test_sizma_suphesi(client)),
            ("T33", "İmzalı tanık kalitesi", test_kalite(client))]


if __name__ == "__main__":
    baslangic = ts.son_kayit_idleri()
    with ts.gecici_kullanicilar("admin", "operator") as oturum:
        ts.TOKEN = oturum["admin"]["token"]
        c = ts.mqtt_baglan()
        try:
            sonuc = testleri_calistir(c)
        finally:
            c.loop_stop()
            c.disconnect()
            import test_ag_canli
            test_ag_canli.temizle(baslangic)
            ts.test_verisini_temizle(baslangic)
    print(f"\nT27–T33: {sum(s for _, _, s in sonuc)}/{len(sonuc)}")
    sys.exit(0 if all(s for _, _, s in sonuc) else 1)
