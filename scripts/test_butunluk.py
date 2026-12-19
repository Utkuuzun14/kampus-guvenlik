"""
T24 (imza / tekrar oynatma), T25 (fiziksel tutarlılık), T26 (saldırı demosu uçtan uca).
scripts/test_senaryolari.py içinden çalışır (geçici kullanıcılar, temizlik oradadır);
tek başına da çalışır:
    python scripts/test_butunluk.py
Canlı kısımlar test_dugum hesabıyla, yalnızca yerel broker'a yayın yapar.
"""
import csv
import inspect
import json
import os
import secrets
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
from app import butunluk, config, imza, tutarlilik, veritabani  # noqa: E402
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402

DUGUM = ts.DUGUM
KONU = f"kampus/guvenlik/{DUGUM}/duman"


class Kontrol:
    def __init__(self, no, ad):
        print(f"\n[{no}] {ad}")
        self.sonuclar = []

    def __call__(self, ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        self.sonuclar.append(bool(kosul))

    def bitir(self):
        tamam = all(self.sonuclar) and bool(self.sonuclar)
        print(f"    {sum(self.sonuclar)}/{len(self.sonuclar)} kontrol\n"
              f"    {'✓ BAŞARILI' if tamam else '✗ BAŞARISIZ'}")
        return tamam


def duman(deger, sayac=None, anahtar=None, zaman=None):
    veri = {"dugum": DUGUM, "sensor": "duman", "deger": deger,
            "zaman": int(time.time()) if zaman is None else zaman}
    if anahtar is not None:
        return imza.imzala(anahtar, KONU, veri, imza.sayac() if sayac is None else sayac)
    return ortak.imzali(DUGUM, KONU, veri, sayac)


def yeni_olaylar(onceki_id, sensorler):
    _, olaylar = ts.api_istek("/api/olaylar?limit=100")
    return [o for o in olaylar if o["id"] > onceki_id and o["dugum"] == DUGUM
            and o["sensor"] in sensorler]


def gecmis_degerleri():
    _, satirlar = ts.api_istek(f"/api/gecmis?sensor=duman&dugum={DUGUM}&limit=300")
    return [s["deger"] for s in satirlar]


def sayaclar():
    _, liste = ts.api_istek("/api/butunluk")
    return next((d for d in liste if d["dugum"] == DUGUM), {})


def bekleme_gec(turler):
    """Aynı tür olay 30 sn içinde tekrar yazılmaz: önceki olaydan kalan süreyi bekle
    (olay listesi + backend'in bellekteki sel koruması, bkz. saldiri_demo)."""
    import saldiri_demo
    saldiri_demo.bekleme_suresini_gec(tuple(turler))


# ---------------- T24 ----------------

def _t24_birim(k):
    a = ortak.imza_anahtari(DUGUM)
    d = f"birim_{secrets.token_hex(3)}"  # ayrı düğüm adı: başka durumu bozmaz
    konu = f"kampus/guvenlik/{d}/duman"
    ak = imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), d)

    def y(veri, s, anahtar=ak, konu_=konu):
        return imza.imzala(anahtar, konu_, veri, s)
    try:
        v = {"dugum": d, "sensor": "duman", "deger": 300, "zaman": 0}
        m = y(v, 10)
        govde, h = imza.ayir(m)
        k("biçim: imza son alan, gövde sayaç ve zamanı içerir",
          h and json.loads(govde)["sayac"] == 10 and b'"zaman":0' in govde
          and json.loads(m)["imza"] == h)
        k("doğru imza kabul", butunluk.dogrula(konu, d, m).durum == "imzali")
        k("aynı mesaj tekrar → tekrar_oynatma", butunluk.dogrula(konu, d, m).durum == "tekrar_oynatma")
        k("küçük sayaç → tekrar_oynatma", butunluk.dogrula(konu, d, y(v, 9)).durum == "tekrar_oynatma")
        k("MQTT DUP kopyası sessizce atılır", butunluk.dogrula(konu, d, m, dup=True).durum == "kopya")
        k("değer değiştirilmiş → imza_gecersiz",
          butunluk.dogrula(konu, d, m.replace(b'"deger":300', b'"deger":0')).durum == "imza_gecersiz")
        k("başka konuya taşınmış → imza_gecersiz",
          butunluk.dogrula(konu.replace("duman", "alev"), d, y(v, 11)).durum == "imza_gecersiz")
        k("başka düğümün anahtarı → imza_gecersiz",
          butunluk.dogrula(konu, d, y(v, 12, a)).durum == "imza_gecersiz")
        k("imzasız → imza_yok (zorunlu)",
          butunluk.dogrula(konu, d, json.dumps(v).encode()).durum == "imza_yok")
        govde = json.dumps(v, separators=(",", ":")).encode()  # sayaç yok, imza doğru
        sayacsiz = govde[:-1] + b',"imza":"' + imza.imza_hesapla(ak, konu, govde).encode() + b'"}'
        k("sayaçsız (imzası doğru) gövde → imza_gecersiz",
          butunluk.dogrula(konu, d, sayacsiz).durum == "imza_gecersiz")
        k("±600 sn dışı zaman → tekrar_oynatma",
          butunluk.dogrula(konu, d, y({**v, "zaman": int(time.time()) - 3600}, 20)).durum
          == "tekrar_oynatma")
        dk = f"kampus/guvenlik/{d}/durum"
        lwt = imza.imzala(ak, dk, {"dugum": d, "durum": "offline", "zaman": 0}, 30)
        butunluk.dogrula(dk, d, imza.imzala(ak, dk, {"dugum": d, "durum": "online", "zaman": 0,
                                                     "lwt": 30}, 31))
        butunluk.dogrula(konu, d, y(v, 32))
        k("LWT eski sayacıyla bir kez kabul, ikincisi tekrar_oynatma",
          butunluk.dogrula(dk, d, lwt).durum == "imzali"
          and butunluk.dogrula(dk, d, lwt).durum == "tekrar_oynatma")
        k("karşılaştırma sabit zamanlı (hmac.compare_digest)",
          "compare_digest" in inspect.getsource(imza.imza_dogru))
        os.environ[f"IMZA_ZORUNLU_{d.upper()}"] = "false"
        k("IMZA_ZORUNLU_<DUGUM>=false: imzasız kabul, yanlış imza yine red",
          butunluk.dogrula(konu, d, json.dumps(v).encode()).durum == "imzasiz"
          and butunluk.dogrula(konu, d, y(v, 40, a)).durum == "imza_gecersiz")
        k("düğüm anahtarları birbirinden farklı, ana anahtardan türetilir",
          ak != a and len(ak) == 32)
    finally:
        os.environ.pop(f"IMZA_ZORUNLU_{d.upper()}", None)
        butunluk.sayac_sifirla(d)
        butunluk._istatistik.pop(d, None)


def test_imza(client, oturum=None):
    """T24: imza ve tekrar oynatma (birim + canlı)."""
    k = Kontrol("T24", "Mesaj imzası ve tekrar oynatma")
    try:
        _t24_birim(k)
        bekleme_gec({"imza_yok", "imza_gecersiz", "tekrar_oynatma"})
        onceki = ts.son_olay_id()
        ist0 = sayaclar()
        d0 = set(gecmis_degerleri())

        ts.yayinla(client, "duman", 401)
        time.sleep(0.6)
        k("canlı: imzalı ölçüm kabul ve geçmişte", 401 in gecmis_degerleri())

        isaret = 3000 + secrets.randbelow(500)  # geçmişte olmayan ayırt edici değer
        while isaret in d0:
            isaret += 1
        client.publish(KONU, json.dumps({"dugum": DUGUM, "sensor": "duman", "deger": isaret,
                                         "zaman": int(time.time())}), qos=1)
        time.sleep(0.6)
        o = yeni_olaylar(onceki, {"imza_yok"})
        k("canlı: imzasız → imza_yok, yüksek, T1692.002, kural butunluk",
          len(o) == 1 and o[0]["seviye"] == "yuksek" and o[0]["attack"] == "T1692.002"
          and o[0]["kural"] == "butunluk")
        k("canlı: imzasız değer kurala ve geçmişe girmedi (eşik alarmı yok)",
          isaret not in gecmis_degerleri()
          and not any(x["sensor"] == "duman" and x["deger"] == isaret
                      for x in ts.api_istek("/api/olaylar?limit=20")[1]))

        client.publish(KONU, duman(isaret, anahtar=secrets.token_bytes(32)), qos=1)
        time.sleep(0.6)
        o = yeni_olaylar(onceki, {"imza_gecersiz"})
        k("canlı: yanlış anahtar → imza_gecersiz (T1692.002)",
          len(o) == 1 and o[0]["attack"] == "T1692.002")

        m = duman(402)
        client.publish(KONU, m, qos=1)
        time.sleep(0.4)
        n = gecmis_degerleri().count(402)
        client.publish(KONU, m, qos=1)
        time.sleep(0.6)
        o = yeni_olaylar(onceki, {"tekrar_oynatma"})
        k("canlı: tekrar oynatma → tekrar_oynatma (T1692.002), kayıt artmadı",
          len(o) == 1 and o[0]["attack"] == "T1692.002" and gecmis_degerleri().count(402) == n)

        for _ in range(3):  # bekleme süresi içinde selin olay üretmemesi
            client.publish(KONU, json.dumps({"deger": 0}), qos=1)
        time.sleep(0.8)
        ist1 = sayaclar()
        k("sel: 30 sn içinde yeni olay yok, retler sayılıyor (/api/butunluk)",
          len(yeni_olaylar(onceki, {"imza_yok"})) == 1
          and ist1.get("imza_yok", 0) - ist0.get("imza_yok", 0) == 4)
        k("/api/butunluk anahtar ya da sayaç değeri döndürmüyor",
          not any(x in json.dumps(ist1) for x in ("anahtar\":\"", "son_sayac"))
          and ist1.get("anahtar_var") is True)

        time.sleep(butunluk.KALICI_YAZ_SN + 0.5)
        kalici = veritabani.imza_sayaclari().get(DUGUM, (0, None))[0]
        k("son sayaç veritabanında kalıcı (backend yeniden başlasa da)",
          kalici >= json.loads(m)["sayac"])

        if oturum:
            op = oturum["operator"]["token"]
            kod_op = ts.api_istek(f"/api/butunluk/{DUGUM}/sayac", "DELETE", token=op)[0]
            kod_ad = ts.api_istek(f"/api/butunluk/{DUGUM}/sayac", "DELETE")[0]
            client.publish(KONU, duman(403, sayac=5), qos=1)  # NVS silinmiş kart gibi küçük sayaç
            time.sleep(0.6)
            k(f"sayaç sıfırlama yalnızca admin ({kod_op}/{kod_ad}); sonra küçük sayaç kabul",
              kod_op == 403 and kod_ad == 200 and 403 in gecmis_degerleri())
            ts.yayinla(client, "duman", 404)  # sayacı yeniden saat tabanına taşı
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T25 ----------------

def test_tutarlilik(client):
    """T25: fiziksel tutarlılık (gerçek veride yanlış pozitif yok + canlı)."""
    k = Kontrol("T25", "Fiziksel tutarlılık (şüpheli veri)")
    try:
        E, D = config.TUTARLILIK_DUSUS_ESIK, config.TUTARLILIK_DONMA_ORNEK
        k(f"eşikler gerçek veriden türetilen değerler ({E}, {D})", (E, D) == (3000, 21))
        with open(os.path.join(KOK, "results", "tutarlilik_ham.csv"), encoding="utf-8") as f:
            satirlar = list(csv.DictReader(f))
        for kaynak, en_az in (("uzun_izleme", 500), ("gaz_testi", 500), ("cakmak_testi", 500),
                              ("cakmak_testi_2", 150)):
            durum, bulgu = {}, []
            veri = [s for s in satirlar if s["kaynak"] == kaynak]
            for s in veri:
                bulgu += tutarlilik.degerlendir(durum, "duman", int(s["deger"]), float(s["zaman"]), E, D)
            k(f"gerçek veri '{kaynak}' ({len(veri)} okuma): şüpheli 0", not bulgu and len(veri) > en_az)

        def tek(sensor, deger, durum=None, t=0):
            return [b[0] for b in tutarlilik.degerlendir({} if durum is None else durum, sensor,
                                                         deger, t, E, D)]
        k("aralık: 5000, -1, 'abc', NaN, hareket=2, alev=True",
          all(tek(*a) == ["aralik"] for a in (("duman", 5000), ("duman", -1), ("duman", "abc"),
                                             ("duman", float("nan")), ("hareket", 2), ("alev", True))))
        k("aralık içi sınırlar 0, 4095, hareket 0/1 tutarlı",
          not tek("duman", 0) and not tek("duman", 4095) and not tek("hareket", 1))
        d = {}
        tek("duman", 3300, d, 0)
        k("hız: 3300 → 120 (−3180, demo d1) şüpheli", tek("duman", 120, d, 3) == ["hiz"])
        d = {}
        tek("duman", 3098, d, 0)
        k("hız: 15.12 gerçek çakmak testi 3098 → 1112 (−1986) şüpheli DEĞİL",
          tek("duman", 1112, d, 3) == [])
        d = {}
        tek("duman", 3716, d, 0)
        k("hız: 17.12 gerçek çakmak testi 3716 → 1380 (−2336, en büyük gerçek düşüş) şüpheli DEĞİL",
          tek("duman", 1380, d, 3) == [])
        d = {}
        tek("duman", 3087, d, 0)
        k("hız: gerçek düşüş 3087 → 1500 (−1587) tutarlı", tek("duman", 1500, d, 3) == [])
        d1, d2 = {}, {}
        tek("duman", 4000, d1, 0)
        tek("duman", 4000, d2, 0)
        k(f"hız: sınır −{E} tutarlı, −{E + 1} şüpheli",
          tek("duman", 4000 - E, d1, 3) == [] and tek("duman", 4000 - E - 1, d2, 3) == ["hiz"])
        d = {}
        tek("duman", 242, d, 0)
        k("hız: ani artış 242 → 3087 tutarlı (artış sınırı yok)", tek("duman", 3087, d, 3) == [])
        d = {}
        tek("duman", 3300, d, 0)
        k("hız: 20 sn aradan sonra büyük düşüş tutarlı", tek("duman", 100, d, 20) == [])
        d = {}
        r = [tek("duman", 300, d, i * 3) for i in range(D + 5)]
        k(f"donma: {D}. aynı örnekte bir kez", [i for i, x in enumerate(r) if x] == [D - 1]
          and r[D - 1] == ["donma"])
        d = {}
        k("donma: 4095 (doyma) hariç", not any(tek("duman", 4095, d, i * 3) for i in range(D + 3)))

        bekleme_gec({"supheli_veri"})
        onceki = ts.son_olay_id()
        for v in (1500, 400, 3300):
            ts.yayinla(client, "duman", v)
            time.sleep(0.4)
        ts.yayinla(client, "duman", 120)
        time.sleep(0.8)
        o = yeni_olaylar(onceki, {"supheli_veri", "duman"})
        sup = [x for x in o if x["sensor"] == "supheli_veri"]
        k("canlı: 3300 → 120 şüpheli (orta, T1692.002, tutarlilik_hiz)",
          len(sup) == 1 and sup[0]["seviye"] == "orta" and sup[0]["attack"] == "T1692.002"
          and sup[0]["kural"] == "tutarlilik_hiz")
        k("canlı: alarm bastırılmadı (3300 yüksek + 120 normale dönüş olayları var)",
          {(x["seviye"], x["deger"]) for x in o if x["sensor"] == "duman"} >= {("yuksek", 3300),
                                                                              ("bilgi", 120)})
        ts.yayinla(client, "duman", 5000)
        time.sleep(0.8)
        o = yeni_olaylar(onceki, {"supheli_veri", "duman"})
        k("canlı: 5000 şüpheli (aralik) ve eşik alarmı da oluştu",
          any(x["kural"] == "tutarlilik_aralik" for x in o)
          and any(x["sensor"] == "duman" and x["deger"] == 5000 for x in o))
        konu = f"kampus/guvenlik/{DUGUM}/duman"
        client.publish(konu, ortak.imzali(DUGUM, konu, {"dugum": DUGUM, "sensor": "duman",
                                                        "deger": "abc", "zaman": 0}), qos=1)
        time.sleep(0.6)
        k("canlı: sayı olmayan değer geçmişe girmedi, backend çalışıyor",
          "abc" not in gecmis_degerleri() and ts.api_istek("/api/saglik")[1]["mqtt"] == "bagli")
        for v in (3500, 2000, 1000, 400):  # kademeli normale dönüş
            ts.yayinla(client, "duman", v)
            time.sleep(0.3)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T26 ----------------

def test_saldiri_demo():
    """T26: scripts/saldiri_demo.py uçtan uca (yerel broker, test hesabı)."""
    import saldiri_demo
    k = Kontrol("T26", "Saldırı demosu uçtan uca")
    try:
        reddedilen = []
        for h in ("8.8.8.8", "test.mosquitto.org", "192.168.1.1"):
            try:
                saldiri_demo.broker_sec(h)
            except SystemExit:
                reddedilen.append(h)
        k("yalnızca yerel broker: dış adresler reddedildi", len(reddedilen) == 3)
        k("test hesabı kullanılıyor (gerçek düğüm değil)", saldiri_demo.DUGUM == "test_dugum")
        sonuclar = saldiri_demo.calistir()
        saldiri_demo.rapor_yaz(sonuclar, "127.0.0.1")
        for s in sonuclar:
            sure = ", ".join(f"{o['sure_ms']:.0f} ms" for o in s["olaylar"])
            k(f"({s['ad']}) {s['aciklama']} → {sure}", s["basarili"])
        k("tüm senaryolarda tepki < 1 sn",
          all(s["sure_ms"] is not None and s["sure_ms"] < 1000 for s in sonuclar))
        test_saldiri_demo.sonuclar = sonuclar
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


if __name__ == "__main__":
    baslangic = ts.son_kayit_idleri()
    with ts.gecici_kullanicilar("admin", "operator") as oturum:
        ts.TOKEN = oturum["admin"]["token"]
        c = ts.mqtt_baglan()
        try:
            sonuc = [test_imza(c, oturum), test_tutarlilik(c), test_saldiri_demo()]
        finally:
            c.loop_stop()
            c.disconnect()
            ts.test_verisini_temizle(baslangic)
    print(f"\nT24–T26: {sum(sonuc)}/3")
    sys.exit(0 if all(sonuc) else 1)
