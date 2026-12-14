"""
Ağ nöbetçisi canlı testleri (T22, T23): broker + backend çalışırken, nöbetçinin
yayınlayacağı olaylar test_ag hesabıyla SİMÜLE edilir. Ağa hiç paket gönderilmez, gerçek
ARP zehirleme yapılmaz. test_ag ve test_dugum mail üretmez; test_ag korelasyonu yalnızca
test_dugum ile eşleşir, gerçek düğümlerle karışmaz.

  T22  ağ olayları: yeni cihaz / ARP zehirleme / tarama → seviye, kural, ATT&CK kimliği,
       maskeli MAC; ACL (başka hesap ag konusuna, nöbetçi düğüm konusuna yazamaz);
       nöbetçinin uydurduğu sensör konusu yok sayılır; envanter → /api/ag maskeli
  T23  fiziksel sızma: hareket + yeni cihaz (iki sırada) → kritik bileşik olay, ilişkili
       olaylar, mesai dışı vurgusu; WebSocket'te uçtan uca tespit süresi

test_senaryolari.py içinden çağrılır; tek başına da çalışır:
    python scripts/test_ag_canli.py
"""
import json
import os
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402
from test_guvenlik import REDDEDILDI, TLS_PORT, Istemci  # noqa: E402

AG_TEST = "test_ag"
# Yerel yönetilen (02) ve "7e:57" önekli sahte MAC'ler: gerçek bir cihaza ait olamaz
TEST_ONEK = "02:7e:57"
YENI = f"{TEST_ONEK}:00:00:01"
SALDIRGAN = f"{TEST_ONEK}:00:00:66"
TARAYICI = f"{TEST_ONEK}:00:00:77"
GECIT = f"{TEST_ONEK}:00:00:fe"
MASKE = f"{TEST_ONEK}:xx:xx:xx"
# Son test olayının (yeni cihaz ya da hareket) zamanı: backend bunları SIZMA_PENCERE_SN
# boyunca eşleşmek üzere bellekte tutar. Art arda çalıştırmada T23 bu pencereyi bekler.
SON_OLAY_DOSYA = os.path.join(tempfile.gettempdir(), "kampus_test_ag_son_olay")


def son_olay_kaydet():
    try:
        with open(SON_OLAY_DOSYA, "w") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def son_olay_oku():
    try:
        with open(SON_OLAY_DOSYA) as f:
            return float(f.read())
    except (OSError, ValueError):
        return None


def yuk(olay, mac, **alan):
    return json.dumps({"dugum": AG_TEST, "olay": olay, "mac": mac, **alan,
                       "zaman": int(time.time())})


def ag_olaylari(onceki_id):
    veri = ts.api_istek("/api/olaylar?limit=100")[1]
    return sorted((o for o in veri if o["id"] > onceki_id and o["dugum"] in (AG_TEST, ts.DUGUM)),
                  key=lambda o: o["id"])


def kontrol_yaz(sonuclar, ad, kosul):
    print(f"    {'✓' if kosul else '✗'} {ad}")
    sonuclar.append(bool(kosul))


def baglam(token, son_hareket):
    """test_senaryolari __main__ olarak çalışınca buradaki ts ayrı bir kopyadır."""
    ts.TOKEN = token
    ts.SON_HAREKET = son_hareket


def test_ag_olaylari():
    print("\n[T22] Ağ nöbetçisi olayları (simüle) + ACL")
    sonuclar = []
    k = lambda ad, kosul: kontrol_yaz(sonuclar, ad, kosul)  # noqa: E731
    ag_k, ag_p = ortak.dugum_hesabi(AG_TEST)
    test_k, test_p = ortak.dugum_hesabi(ts.DUGUM)
    try:
        with Istemci(ag_k, ag_p, port=TLS_PORT, tls=True) as ag, Istemci(test_k, test_p) as dugum:
            k("nöbetçi hesabı 8883'e TLS ile bağlanıyor", ag.kod == 0)
            onceki = ts.son_olay_id()
            beklenen = [
                ("yeni_cihaz", yuk("yeni_cihaz", YENI, ip="192.168.43.77"), "orta",
                 "ag_yeni_cihaz", "T1200"),
                ("arp_zehirleme", yuk("arp_zehirleme", SALDIRGAN, ip="192.168.43.1",
                                      neden="gecit_mac_degisti", eski_mac=GECIT),
                 "kritik", "ag_arp", "T1557.002"),
                ("ag_taramasi", yuk("ag_taramasi", TARAYICI, ip="192.168.43.50", sayi=40),
                 "yuksek", "ag_tarama", "T1018"),
            ]
            kodlar = [ag.yayinla(f"kampus/guvenlik/{AG_TEST}/olay", y) for _, y, *_ in beklenen]
            k(f"nöbetçi kendi olay konusuna yazabiliyor (PUBACK {kodlar})",
              all(c in (0, 16) for c in kodlar))
            time.sleep(1.5)
            yeni = ag_olaylari(onceki)
            for tur, _, seviye, kural, teknik in beklenen:
                o = next((x for x in yeni if x["sensor"] == tur), None)
                k(f"{tur}: {seviye}, kural {kural}, ATT&CK {teknik}"
                  + (f" (#{o['id']})" if o else " — olay yok"),
                  o and o["seviye"] == seviye and o["kural"] == kural and o["attack"] == teknik
                  and o["attack_ad"])
            arp = next((x for x in yeni if x["sensor"] == "arp_zehirleme"), None)
            k("ARP olayı ağ geçidini ve önceki MAC'i söylüyor, MAC'ler maskeli",
              arp and "AĞ GEÇİDİ" in arp["mesaj"] and arp["mesaj"].count(MASKE) == 2
              and "00:00:66" not in arp["mesaj"] and "00:00:fe" not in arp["mesaj"])
            k("kritik/yüksek ağ olayı operatör akışına giriyor (durum yeni)",
              arp and arp["durum"] == "yeni")

            # Geçersiz yük: olay üretmez
            onceki = ts.son_olay_id()
            ag.yayinla(f"kampus/guvenlik/{AG_TEST}/olay",
                       json.dumps({"olay": "arp_zehirleme", "mac": SALDIRGAN}))  # neden yok
            ag.yayinla(f"kampus/guvenlik/{AG_TEST}/olay", json.dumps({"olay": "x", "mac": YENI}))
            # ACL izin verir (kendi kökü) ama backend nöbetçinin sensör konusunu yok sayar
            ag.yayinla(f"kampus/guvenlik/{AG_TEST}/hareket",
                       json.dumps({"dugum": AG_TEST, "sensor": "hareket", "deger": 1, "zaman": 0}))
            time.sleep(1)
            k("geçersiz olay yükü ve nöbetçinin uydurduğu hareket konusu olay üretmiyor",
              not ag_olaylari(onceki))

            # ACL
            red = [ag.yayinla(f"kampus/guvenlik/{ts.DUGUM}/hareket", ts_yuk_hareket()),
                   ag.yayinla("kampus/guvenlik/dugum1/alarm", "{}"),
                   dugum.yayinla(f"kampus/guvenlik/{AG_TEST}/olay", yuk("yeni_cihaz", YENI)),
                   dugum.yayinla("kampus/guvenlik/ag/olay", yuk("yeni_cihaz", YENI))]
            k(f"ACL: nöbetçi düğüm konusuna, düğüm nöbetçi konusuna yazamıyor (PUBACK {red})",
              red == [REDDEDILDI] * 4)

            # Envanter → /api/ag (maskeli)
            simdi = int(time.time())
            ag.yayinla(f"kampus/guvenlik/{AG_TEST}/envanter", json.dumps({
                "dugum": AG_TEST, "arayuz": "Wi-Fi", "alt_ag": "192.168.43.0/24", "ogrenme": False,
                "toplam": 2, "zaman": simdi, "cihazlar": [
                    {"mac": YENI, "ip": "192.168.43.77", "bilinen": False, "ilk": simdi, "son": simdi},
                    {"mac": GECIT, "ip": "192.168.43.1", "bilinen": True, "ilk": simdi, "son": simdi}]}))
            time.sleep(1)
            kod, veri = ts.api_istek("/api/ag")
            metin = json.dumps(veri)
            test_cihazlari = [c for c in veri.get("cihazlar", []) if c["mac"] == MASKE]
            k(f"/api/ag envanteri maskeli döndürüyor ({len(test_cihazlari)} test cihazı, "
              "bilinen + bilinmeyen)",
              kod == 200 and len(test_cihazlari) == 2 and "00:00:01" not in metin
              and {c["bilinen"] for c in test_cihazlari} == {True, False})
            kod_op = ts.api_istek("/api/ag", token=None)[0]
            k(f"/api/ag oturumsuz 401 ({kod_op})", kod_op == 401)
    except Exception as e:
        k(f"hata: {e!r}", False)
    son_olay_kaydet()
    basarili = all(sonuclar)
    print(f"    {sum(sonuclar)}/{len(sonuclar)} kontrol\n    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def ts_yuk_hareket():
    """test_dugum'un imzalı hareket mesajı (ag hesabı bu konuya yazamamalı: ACL)."""
    konu = f"kampus/guvenlik/{ts.DUGUM}/hareket"
    return ortak.imzali(ts.DUGUM, konu, {"dugum": ts.DUGUM, "sensor": "hareket", "deger": 1,
                                         "zaman": 0})


def _sizma_bekle(ws, sure=5.0):
    """WS'den fiziksel_sizma olayını bekler: (olay, varış anı) ya da (None, None)."""
    son = time.monotonic() + sure
    while time.monotonic() < son:
        try:
            mesaj = json.loads(ws.recv(timeout=max(0.1, son - time.monotonic())))
        except TimeoutError:
            break
        if mesaj.get("tip") == "olay" and mesaj["veri"].get("sensor") == "fiziksel_sizma" \
                and mesaj["veri"].get("dugum") == ts.DUGUM:
            return mesaj["veri"], time.perf_counter()
    return None, None


def test_fiziksel_sizma(client):
    from app import config
    pencere = config.SIZMA_PENCERE_SN
    print(f"\n[T23] Fiziksel sızma: hareket + yeni cihaz, {pencere:g} sn içinde (simüle)")
    sonuclar = []
    k = lambda ad, kosul: kontrol_yaz(sonuclar, ad, kosul)  # noqa: E731
    sureler = []
    ag_k, ag_p = ortak.dugum_hesabi(AG_TEST)
    # Önceki testlerin (bu ya da önceki çalıştırma) bekleyen test olayları eşleşmesin
    kalanlar = [0]
    if ts.SON_HAREKET[0] is not None:
        kalanlar.append(pencere + 1 - (time.monotonic() - ts.SON_HAREKET[0]))
    if son_olay_oku():
        kalanlar.append(pencere + 1 - (time.time() - son_olay_oku()))
    kalan = min(max(kalanlar), pencere + 1)
    if kalan > 0:
        print(f"    (önceki test olaylarının {pencere:g} sn penceresi: {kalan:.0f} sn bekleniyor)")
        time.sleep(kalan)
    mod = ts.api_istek("/api/ayarlar/mod")[1]
    vurgu_bekleniyor = mod["etkin_mod"] in ("gece", "mesai_disi")
    try:
        with Istemci(ag_k, ag_p, port=TLS_PORT, tls=True) as ag, ts.ws_baglan() as ws:
            for sira, adim in (("yeni cihaz → hareket", ("ag", "pir")),
                               ("hareket → yeni cihaz", ("pir", "ag"))):
                onceki = ts.son_olay_id()
                mac = f"{TEST_ONEK}:00:01:{len(sureler) + 1:02x}"
                for i, kaynak in enumerate(adim):
                    if i == 1:
                        time.sleep(2)  # iki olay arasında gerçekçi bir boşluk
                    if kaynak == "ag":
                        t0 = time.perf_counter()
                        ag.yayinla(f"kampus/guvenlik/{AG_TEST}/olay",
                                   yuk("yeni_cihaz", mac, ip="192.168.43.88"))
                    else:
                        ts.hareket_tetikle(client)  # gerekirse 30 sn hareket beklemesi
                        t0 = time.perf_counter()     # yayın kuyruğa az önce girdi
                olay, varis = _sizma_bekle(ws)
                if varis:
                    sureler.append((varis - t0) * 1000)
                yeni = ag_olaylari(onceki)
                hareket = next((o for o in yeni if o["sensor"] == "hareket"), None)
                cihaz = next((o for o in yeni if o["sensor"] == "yeni_cihaz"), None)
                beklenen_iliskili = None
                if hareket and cihaz:
                    beklenen_iliskili = sorted([hareket["id"], cihaz["id"]])
                k(f"{sira}: kritik fiziksel_sizma, ATT&CK T1200, ilişkili {beklenen_iliskili}"
                  + (f", {sureler[-1]:.0f} ms" if varis else " — olay yok"),
                  olay and olay["seviye"] == "kritik" and olay["attack"] == "T1200"
                  and sorted(olay["iliskili"] or []) == beklenen_iliskili)
                k(f"{sira}: etkin mod {mod['etkin_mod']} → "
                  + ("MESAİ DIŞI vurgusu" if vurgu_bekleniyor else "vurgusuz korelasyon"),
                  olay and (olay["kural"] == "korelasyon_mesai_disi" and "MODUNDA" in olay["mesaj"]
                            if vurgu_bekleniyor else olay["kural"] == "korelasyon"))
                if not (olay and sorted(olay["iliskili"] or []) == beklenen_iliskili):
                    print(f"      olay iliskili={olay and olay['iliskili']}; yeni: "
                          + ", ".join(f"#{o['id']} {o['dugum']}/{o['sensor']}" for o in yeni))
                tekrar = [o for o in ag_olaylari(onceki) if o["sensor"] == "fiziksel_sizma"]
                k(f"{sira}: tek bileşik olay ({len(tekrar)})", len(tekrar) == 1)
            # Eşleşmiş hareket ikinci kez kullanılmaz
            onceki = ts.son_olay_id()
            ag.yayinla(f"kampus/guvenlik/{AG_TEST}/olay", yuk("yeni_cihaz", f"{TEST_ONEK}:00:01:99"))
            olay, _ = _sizma_bekle(ws, 2.0)
            k("eşleşmiş hareket ikinci yeni cihazla yeniden alarm üretmiyor", olay is None)
    except Exception as e:
        k(f"hata: {e!r}", False)
    son_olay_kaydet()
    if sureler:
        print(f"    Uçtan uca (MQTT yayını → backend korelasyonu → WS): "
              f"{', '.join(f'{s:.0f}' for s in sureler)} ms")
    basarili = all(sonuclar)
    print(f"    {sum(sonuclar)}/{len(sonuclar)} kontrol\n    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def temizle(baslangic):
    """test_ag olayları (test_dugum'unkileri test_verisini_temizle siler) ve test MAC'leri."""
    conn = sqlite3.connect(ts.db_yolu())
    try:
        conn.execute("DELETE FROM olay_adimlari WHERE olay_id IN "
                     "(SELECT id FROM olaylar WHERE dugum = ? AND id > ?)",
                     (AG_TEST, baslangic["olaylar"]))
        n = conn.execute("DELETE FROM olaylar WHERE dugum = ? AND id > ?",
                         (AG_TEST, baslangic["olaylar"])).rowcount
        m = conn.execute("DELETE FROM ag_cihazlar WHERE mac LIKE ?", (f"{TEST_ONEK}:%",)).rowcount
        conn.commit()
    finally:
        conn.close()
    print(f"Temizlik: {AG_TEST} olayları ({n}) ve test MAC'leri ({m}) silindi")


if __name__ == "__main__":
    baslangic = ts.son_kayit_idleri()
    tamam = False
    try:
        with ts.gecici_kullanicilar("admin", "operator") as oturum:
            ts.TOKEN = oturum["admin"]["token"]
            client = ts.mqtt_baglan()
            try:
                # T23 önce: T22'nin yeni cihaz olayı 120 sn eşleşme bekler
                tamam = all([test_fiziksel_sizma(client), test_ag_olaylari()])
            finally:
                client.loop_stop()
                client.disconnect()
    finally:
        temizle(baslangic)
        ts.test_verisini_temizle(baslangic)
    sys.exit(0 if tamam else 1)
