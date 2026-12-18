"""
Ağ Tanıklığı testleri (firmware 1.5.0, docs/SOZLESMELER.md §3.2, §4.4):
  T27 rf mesajı: imza + sayaç, doğrulama, /api/tanik ve WS "tanik"
  T28 hayalet hareket (PIR 1, RF sessiz) → hayalet_hareket + hareket olayı "dogrulanmamis"
  T29 körleme (RF sürekli hareket, PIR 0) → sensor_korleme
  T30 tanık yok (RF kesik / kalibrasyon) ve doğrulanmış hareket
  T31 eski firmware uyumluluğu (rf yayınlamayan düğümde kurallar sessiz)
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

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
from app import attack, butunluk, config, imza, tanik  # noqa: E402
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402
from test_butunluk import Kontrol  # noqa: E402

DUGUM = ts.DUGUM
RF_KONU = f"kampus/guvenlik/{DUGUM}/rf"
A = {"pencere": 3.0, "tur": 3.0, "gecikme": 1.5, "zaman_asimi": 5.0, "kapsama": 0.6,
     "korleme_sure": 5, "korleme_kat": 1.3}


def rf_veri(skor, hareket, kal="tamam", esik=0.3):
    return {"dugum": DUGUM, "skor": skor, "esik": esik if kal == "tamam" else 0.0,
            "hareket": hareket if kal == "tamam" else 0, "kalibrasyon": kal, "yontem": "csi",
            "paket": 50, "zaman": int(time.time())}


def rf_yayinla(client, skor, hareket, kal="tamam"):
    client.publish(RF_KONU, ortak.imzali(DUGUM, RF_KONU, rf_veri(skor, hareket, kal)), qos=1)


def k_rf(skor, hareket, kal="tamam", esik=0.3):
    return tanik.ayikla(rf_veri(skor, hareket, kal, esik))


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
    _, olaylar = ts.api_istek("/api/olaylar?limit=100")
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
    """Aynı tanık olayı düğüm başına TANIK_OLAY_BEKLEME_SN içinde tekrar yazılmaz."""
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
        k("kalibrasyon sürerken hareket=1 gelse de 0 sayılır",
          tanik.ayikla({**rf_veri(0.9, 1), "kalibrasyon": "suruyor"})["hareket"] == 0)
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
        k("WS 'tanik' mesajı geldi (skor 0.123)",
          gelen is not None and abs(gelen["son"]["skor"] - 0.123) < 1e-6)
        oz = tanik_ozeti()
        k("/api/tanik: test_dugum tanık var, seri döner",
          oz is not None and oz["tanik"] == "var" and oz["rf_var"] and len(oz["rf_seri"]) >= 1)
        client.publish(RF_KONU, json.dumps(rf_veri(0.5, 1)), qos=1)   # imzasız
        time.sleep(1.5)
        k("imzasız canlı rf reddedildi (tanığa girmedi)", tanik_ozeti()["son"]["skor"] != 0.5)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T28 ----------------

def test_hayalet(client):
    k = Kontrol("T28", "Hayalet hareket (PIR 1, RF sessiz)")
    try:
        d = tanik.yeni_durum()
        for i in range(7):                      # t = 0..6: sessiz, kalibre RF
            tanik.rf_ekle(d, k_rf(0.12, 0), float(i), A)
        bekle = tanik.pir_ekle(d, 1, 6.5, 41, A)
        k("PIR 0 → 1 kenarı karar bekler (pencere + gecikme)", bekle == 4.5)
        k("pencere kapanmadan karar yok", tanik.rf_ekle(d, k_rf(0.1, 0), 7.0, A)[0] == [])
        for t in (8.0, 9.0, 10.0):
            kararlar, _ = tanik.rf_ekle(d, k_rf(0.1, 0), t, A)
        tum = tanik.kararlari_coz(d, 11.5, A) + kararlar
        k("RF sessiz → hayalet", [x[2] for x in tum] == ["hayalet"] and tum[0][1] == 41)
        k("PIR 1 → 1 yeni kenar değil", tanik.pir_ekle(d, 1, 12.0, None, A) is None)
        d2 = tanik.yeni_durum()
        for i in range(2):
            tanik.rf_ekle(d2, k_rf(0.1, 0), float(i), A)
        tanik.pir_ekle(d2, 1, 6.0, None, A)
        k("az RF örneği (kapsama yetersiz) → hayalet değil 'yok'",
          tanik.kararlari_coz(d2, 11.0, A)[0][2] == "yok")
        k("ATT&CK: hayalet_hareket → T0832 Manipulation of View",
          attack.teknik("hayalet_hareket") == "T0832"
          and attack.ad("T0832") == "Manipulation of View")

        # Canlı
        bekleme_gec("hayalet_hareket")
        hareket_bekleme_gec()
        ts.yayinla(client, "hareket", 0)
        for _ in range(3):
            tur(client, 0, 0.12, 0)
        onceki = ts.son_olay_id()
        ts.yayinla(client, "hareket", 1)
        ts.SON_HAREKET[0] = time.monotonic()
        for _ in range(3):
            rf_yayinla(client, 0.12, 0)
            time.sleep(1)
        tur(client, 0, 0.12, 0)
        tur(client, 0, 0.12, 0)
        hayalet = olay_bekle(onceki, "hayalet_hareket", 5)
        k("hayalet_hareket olayı (orta, tanik_hayalet, T0832)",
          hayalet is not None and hayalet["seviye"] == "orta"
          and hayalet["kural"] == "tanik_hayalet" and hayalet["attack"] == "T0832")
        hareket = olay_bekle(onceki, "hareket", 2, lambda o: o.get("tanik"))
        k("hareket olayı alarm olarak kaldı, tanık: dogrulanmamis",
          hareket is not None and hareket["tanik"] == "dogrulanmamis")
        k("hayalet olayı hareket olayına bağlı (iliskili)",
          hayalet is not None and hareket is not None
          and hayalet["iliskili"] == [hareket["id"]])
        k("panel kararı: hayalet", tanik_ozeti()["karar"] == "hayalet")
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T29 ----------------

def test_korleme(client):
    k = Kontrol("T29", "PIR körleme (RF hareket, PIR 0)")
    try:
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        sonuc = []
        for i in range(1, 8):
            if i % 3 == 0:
                tanik.pir_ekle(d, 0, float(i), None, A)
            sonuc.append(tanik.rf_ekle(d, k_rf(0.6, 1), float(i), A)[1])
        k("5 ardışık belirgin RF saniyesi + PIR 0 → körleme (bir kez)",
          sonuc[:4] == [None] * 4 and sonuc[4] is not None and sonuc[5:] == [None, None])
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        for i in range(1, 8):
            if i == 3:
                tanik.pir_ekle(d, 1, 3.0, None, A)
            r = tanik.rf_ekle(d, k_rf(0.6, 1), float(i), A)[1]
        k("koşu sırasında PIR 1 → körleme yok (gerçek hareket)", r is None)
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        r = [tanik.rf_ekle(d, k_rf(0.33, 1), float(i), A)[1] for i in range(1, 9)]
        k("eşiğe yakın (skor < 1.3 × eşik) RF → körleme yok", not any(r))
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
        k("3 sn sessizlik koşuyu böler (3 + 5 → yalnızca ikinci koşuda körleme)",
          sum(x is not None for x in r) == 1 and r[10] is not None)
        k("ATT&CK: sensor_korleme → T0815 Denial of View",
          attack.teknik("sensor_korleme") == "T0815" and attack.ad("T0815") == "Denial of View")

        bekleme_gec("sensor_korleme")
        onceki = ts.son_olay_id()
        tur(client, 0, 0.12, 0)
        for _ in range(3):
            tur(client, 0, 0.65, 1)
        olay = olay_bekle(onceki, "sensor_korleme", 3)
        k("sensor_korleme olayı (orta, tanik_korleme, T0815)",
          olay is not None and olay["seviye"] == "orta" and olay["kural"] == "tanik_korleme"
          and olay["attack"] == "T0815")
        tur(client, 0, 0.12, 0)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T30 ----------------

def test_tanik_yok(client):
    k = Kontrol("T30", "Tanık yok / doğrulanmış hareket")
    try:
        d = tanik.yeni_durum()
        tanik.rf_ekle(d, k_rf(0.1, 0), 0.0, A)
        k("RF 5 sn'den eski → tanık 'yok'", tanik.tanik_durumu(d, 6.0, A) == "yok")
        tanik.pir_ekle(d, 1, 10.0, 7, A)
        k("RF kesikken PIR kenarı → karar 'yok' (zamanlayıcıyla)",
          [x[2] for x in tanik.kararlari_coz(d, 15.0, A)] == ["yok"])
        d = tanik.yeni_durum()
        for i in range(5):
            tanik.rf_ekle(d, k_rf(0.1, 0, "suruyor"), float(i), A)
        k("kalibrasyon sürerken durum 'kalibrasyon'",
          tanik.tanik_durumu(d, 4.5, A) == "kalibrasyon")
        tanik.pir_ekle(d, 1, 4.5, None, A)
        kararlar = []
        for i in range(5, 10):
            kararlar += tanik.rf_ekle(d, k_rf(0.1, 0, "suruyor"), float(i), A)[0]
        kararlar += tanik.kararlari_coz(d, 10.0, A)
        k("kalibrasyon sırasında hayalet üretilmez ('yok')", [x[2] for x in kararlar] == ["yok"])
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        for i in range(1, 4):
            tanik.rf_ekle(d, k_rf(0.1, 0), float(i), A)
        tanik.pir_ekle(d, 1, 4.0, 9, A)
        tanik.rf_ekle(d, k_rf(0.7, 1), 5.0, A)
        tanik.rf_ekle(d, k_rf(0.2, 0), 6.0, A)
        k("RF hareket pencerede (+1 sn) → doğrulandı",
          [x[2] for x in tanik.kararlari_coz(d, 8.5, A)] == ["dogrulandi"])
        d = tanik.yeni_durum()
        tanik.rf_ekle(d, k_rf(0.7, 1), 1.0, A)
        for i in range(2, 7):
            tanik.rf_ekle(d, k_rf(0.1, 0), float(i), A)
        tanik.pir_ekle(d, 1, 6.5, None, A)
        k("RF hareket PIR turunun başında (−5,5 sn) → doğrulandı",
          tanik.kararlari_coz(d, 11.0, A)[0][2] == "dogrulandi")

        # Canlı: doğrulanmış hareket (PIR 1 + RF hareket)
        hareket_bekleme_gec()
        ts.yayinla(client, "hareket", 0)
        tur(client, 0, 0.12, 0)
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
        k("canlı: doğrulanmış harekette hayalet olayı yok",
          not any(o["sensor"] == "hayalet_hareket" for o in yeni_olaylar(onceki)))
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
        k("körleme eski firmware'de oluşamaz (RF yok)",
          tanik.korleme_denetle(tanik.yeni_durum(), 1.0, k_rf(0.1, 0), A) is None)
        b = f"birim_{secrets.token_hex(3)}"
        oz = tanik.ozet(b)
        k("rf yayınlamayan düğümün özeti: tanık yok, rf_var false, seri boş",
          oz["tanik"] == "yok" and oz["rf_var"] is False and oz["rf_seri"] == [])
        tanik.sifirla(b)
        _, liste = ts.api_istek("/api/tanik")
        k("/api/tanik bilinen tüm düğümleri döndürür",
          {d_["dugum"] for d_ in liste} >= set(config.DUGUM_KONUMLARI))
        # Canlı: 1.4.0 mesajları (rf'siz) aynen işleniyor: duman ölçümü olay üretmez, kabul edilir
        onceki = ts.son_olay_id()
        ts.yayinla(client, "duman", 300)
        time.sleep(1)
        k("1.4.0 biçimli ölçüm kabul edildi (ret olayı yok)",
          not any(o["sensor"] in ("imza_yok", "imza_gecersiz", "tekrar_oynatma")
                  for o in yeni_olaylar(onceki)))
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


def testleri_calistir(client):
    return [("T27", "Ağ Tanıklığı: rf mesajı", test_rf(client)),
            ("T28", "Hayalet hareket", test_hayalet(client)),
            ("T29", "PIR körleme", test_korleme(client)),
            ("T30", "Tanık yok / doğrulandı", test_tanik_yok(client)),
            ("T31", "Eski firmware uyumluluğu", test_eski_firmware(client))]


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
            ts.test_verisini_temizle(baslangic)
    print(f"\nT27–T31: {sum(s for _, _, s in sonuc)}/{len(sonuc)}")
    sys.exit(0 if all(s for _, _, s in sonuc) else 1)
