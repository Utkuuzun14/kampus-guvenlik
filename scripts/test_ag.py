"""
Ağ nöbetçisi ve fiziksel sızma korelasyonu birim testleri (T22, T23). Broker, backend ya
da ağ GEREKMEZ: paketler ve olaylar simüle edilir, hiç paket gönderilmez, gerçek ARP
zehirleme yapılmaz. Canlı uçtan uca sürüm test_senaryolari.py'deki T22/T23'tür.

Çalıştırma (proje kökünden, backend venv'iyle):
    python scripts/test_ag.py
"""
import os
import sys
import unittest
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "backend"))
sys.path.insert(0, os.path.join(KOK, "scripts"))
from app import ag, attack, config, kurallar  # noqa: E402
from ag_nobetcisi import AgDedektoru, mac_maskele  # noqa: E402

AG = "192.168.43.0/24"
GECIT = "192.168.43.1"
KENDI = "02:aa:aa:aa:aa:01"
ROUTER = "02:00:00:00:00:01"
TELEFON = "02:00:00:00:00:02"
SALDIRGAN = "02:00:00:00:00:66"


def arp(mac, ip, hedef, op=1):
    return {"tur": "arp", "op": op, "mac": mac, "ip": ip, "hedef_ip": hedef}


def dedektor(**k):
    k.setdefault("bilinen", [ROUTER, TELEFON])
    return AgDedektoru(AG, GECIT, KENDI, **k)


def turler(olaylar):
    return [(o["olay"], o.get("neden")) for o in olaylar]


class YeniCihaz(unittest.TestCase):
    def test_bilinmeyen_mac_tek_olay(self):
        d = dedektor()
        o = d.isle({"tur": "dhcp", "mac": SALDIRGAN, "ip": None}, 100)
        self.assertEqual(turler(o), [("yeni_cihaz", None)])
        self.assertEqual(o[0]["mac"], SALDIRGAN)
        # Aynı cihaz tekrar görülünce olay yok
        self.assertEqual(d.isle(arp(SALDIRGAN, "192.168.43.50", GECIT), 101), [])

    def test_bilinen_ve_kendi_mac_olay_uretmez(self):
        d = dedektor()
        self.assertEqual(d.isle(arp(ROUTER, GECIT, "192.168.43.2"), 1), [])
        self.assertEqual(d.isle(arp(KENDI, "192.168.43.10", GECIT), 1), [])

    def test_daha_once_uyarilan_yeniden_baslatinca_tekrarlanmaz(self):
        d = dedektor(bilinmeyen={SALDIRGAN: 50})
        self.assertEqual(d.isle(arp(SALDIRGAN, "192.168.43.50", GECIT), 100), [])

    def test_ogrenme_modu(self):
        d = dedektor(bilinen=[], ogrenme_bitis=60)
        self.assertEqual(d.isle(arp(TELEFON, "192.168.43.2", GECIT), 10), [])
        self.assertIn(TELEFON, d.bilinen)
        o = d.isle(arp(SALDIRGAN, "192.168.43.50", GECIT), 61)  # öğrenme bitti
        self.assertEqual(turler(o), [("yeni_cihaz", None)])

    def test_alt_ag_disi_ve_yayin_yok_sayilir(self):
        d = dedektor()
        self.assertEqual(d.isle(arp(SALDIRGAN, "10.0.0.5", "10.0.0.1"), 1), [])
        self.assertEqual(d.isle(arp("ff:ff:ff:ff:ff:ff", "192.168.43.9", GECIT), 1), [])
        self.assertEqual(d.isle(arp("01:00:5e:00:00:01", "192.168.43.9", GECIT), 1), [])
        self.assertEqual(d.yok_sayilan, 1)
        self.assertNotIn(SALDIRGAN, d.cihazlar)


class ArpZehirleme(unittest.TestCase):
    def test_gecit_mac_degisti(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        d.isle(arp(ROUTER, GECIT, "192.168.43.2", op=2), 100)
        # Saldırgan ağ geçidinin IP'sini kendi MAC'iyle duyuruyor (simülasyon, paket yok)
        o = d.isle(arp(SALDIRGAN, GECIT, "192.168.43.2", op=2), 105)
        self.assertEqual(turler(o), [("arp_zehirleme", "gecit_mac_degisti")])
        self.assertEqual(o[0]["eski_mac"], ROUTER)
        self.assertEqual(o[0]["mac"], SALDIRGAN)

    def test_siradan_ip_mac_degisti_ve_bekleme(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        d.isle(arp(TELEFON, "192.168.43.2", GECIT), 100)
        o = d.isle(arp(SALDIRGAN, "192.168.43.2", GECIT, op=2), 110)
        self.assertEqual(turler(o), [("arp_zehirleme", "mac_degisti")])
        # Bağ ileri geri oynasa da olay_bekleme_sn içinde ikinci olay yok
        d.isle(arp(TELEFON, "192.168.43.2", GECIT), 120)
        self.assertEqual(d.isle(arp(SALDIRGAN, "192.168.43.2", GECIT, op=2), 130), [])

    def test_eski_bag_dhcp_yeniden_atamasi_sayilir(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        d.isle(arp(TELEFON, "192.168.43.2", GECIT), 0)
        o = d.isle(arp(SALDIRGAN, "192.168.43.2", GECIT), 0 + 1801)  # bag_omru_sn aşıldı
        self.assertEqual(o, [])

    def test_ayni_mac_coklu_ip(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        d.isle(arp(SALDIRGAN, "192.168.43.50", GECIT, op=2), 0)
        d.isle(arp(SALDIRGAN, "192.168.43.51", GECIT, op=2), 1)
        o = d.isle(arp(SALDIRGAN, "192.168.43.52", GECIT, op=2), 2)
        self.assertEqual(turler(o), [("arp_zehirleme", "coklu_ip")])
        self.assertEqual(o[0]["sayi"], 3)

    def test_gratuitous_sel(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        olaylar = []
        for i in range(10):
            olaylar += d.isle(arp(SALDIRGAN, "192.168.43.50", "192.168.43.50", op=2), i)
        self.assertEqual(turler(olaylar), [("arp_zehirleme", "gratuitous_sel")])

    def test_normal_gratuitous_alarm_degil(self):
        d = dedektor()
        # Telefon ağa katılınca birkaç duyuru yapar: eşiğin altında
        for i in range(3):
            self.assertEqual(d.isle(arp(TELEFON, "192.168.43.2", "192.168.43.2"), i), [])


class Tarama(unittest.TestCase):
    def test_kisa_surede_cok_hedef(self):
        d = dedektor(bilinen=[ROUTER, TELEFON, SALDIRGAN])
        olaylar = []
        for i in range(2, 40):
            olaylar += d.isle(arp(SALDIRGAN, "192.168.43.50", f"192.168.43.{i}"), i * 0.1)
        self.assertEqual(turler(olaylar), [("ag_taramasi", None)])
        self.assertEqual(olaylar[0]["sayi"], 15)

    def test_yavas_istekler_tarama_degil(self):
        d = dedektor()
        olaylar = []
        for i in range(2, 40):
            olaylar += d.isle(arp(TELEFON, "192.168.43.2", f"192.168.43.{i}"), i * 2.0)
        self.assertEqual(olaylar, [])

    def test_ayni_hedefe_tekrar_tarama_degil(self):
        d = dedektor()
        olaylar = []
        for i in range(50):
            olaylar += d.isle(arp(TELEFON, "192.168.43.2", GECIT), i * 0.1)
        self.assertEqual(olaylar, [])


class FizikselSizma(unittest.TestCase):
    P = 120

    def test_hareket_sonra_yeni_cihaz(self):
        durum = {}
        self.assertIsNone(kurallar.sizma_korelasyonu(durum, "hareket", 10, "dugum1", 0, self.P))
        sonuc = kurallar.sizma_korelasyonu(durum, "yeni_cihaz", 11, None, 119, self.P)
        self.assertEqual(sonuc, ("dugum1", [10, 11]))

    def test_yeni_cihaz_sonra_hareket(self):
        durum = {}
        kurallar.sizma_korelasyonu(durum, "yeni_cihaz", 20, None, 0, self.P)
        sonuc = kurallar.sizma_korelasyonu(durum, "hareket", 21, "dugum2", 60, self.P)
        self.assertEqual(sonuc, ("dugum2", [20, 21]))

    def test_pencere_disi(self):
        durum = {}
        kurallar.sizma_korelasyonu(durum, "hareket", 30, "dugum1", 0, self.P)
        self.assertIsNone(kurallar.sizma_korelasyonu(durum, "yeni_cihaz", 31, None, 121, self.P))

    def test_bir_olay_tek_eslesme(self):
        durum = {}
        kurallar.sizma_korelasyonu(durum, "hareket", 40, "dugum1", 0, self.P)
        self.assertIsNotNone(kurallar.sizma_korelasyonu(durum, "yeni_cihaz", 41, None, 5, self.P))
        # Aynı hareket ikinci yeni cihazla yeniden eşleşmez; yeni cihaz beklemeye girer
        self.assertIsNone(kurallar.sizma_korelasyonu(durum, "yeni_cihaz", 42, None, 6, self.P))
        self.assertEqual(kurallar.sizma_korelasyonu(durum, "hareket", 43, "dugum3", 7, self.P),
                         ("dugum3", [42, 43]))

    def test_test_dugumleri_gercek_olaylarla_eslesmez(self):
        eski_saat, eski_durum = kurallar._saat, dict(kurallar._sizma)
        kurallar._saat, kurallar._sizma = (lambda: 1000.0), {}
        try:
            self.assertIsNone(kurallar.sizmaya_bildir("hareket", 1, "test_dugum"))
            # Gerçek nöbetçinin yeni cihazı test hareketiyle eşleşmez
            self.assertIsNone(kurallar.sizmaya_bildir("yeni_cihaz", 2, None, "ag"))
            self.assertEqual(kurallar.sizmaya_bildir("hareket", 3, "dugum1"), ("dugum1", [2, 3]))
            self.assertEqual(kurallar.sizmaya_bildir("yeni_cihaz", 4, None, "test_ag"),
                             ("test_dugum", [1, 4]))
        finally:
            kurallar._saat, kurallar._sizma = eski_saat, eski_durum

    def test_gece_ve_mesai_disi_vurgulanir(self):
        persembe = datetime(2026, 12, 10, 14, 0, tzinfo=config.SAAT_DILIMI)
        gece = datetime(2026, 12, 10, 2, 0, tzinfo=config.SAAT_DILIMI)
        cumartesi = datetime(2026, 12, 12, 14, 0, tzinfo=config.SAAT_DILIMI)
        kural, mesaj = kurallar.sizma_olayi("dugum1", "otomatik", persembe)
        self.assertEqual(kural, "korelasyon")
        self.assertNotIn("MODUNDA", mesaj)
        kural, mesaj = kurallar.sizma_olayi("dugum1", "otomatik", gece)
        self.assertEqual(kural, "korelasyon_mesai_disi")
        self.assertIn("GECE MODUNDA", mesaj)
        kural, mesaj = kurallar.sizma_olayi("dugum1", "otomatik", cumartesi)
        self.assertEqual(kural, "korelasyon_mesai_disi")
        self.assertIn("MESAİ DIŞI MODUNDA", mesaj)  # Türkçe büyük İ (gerçek denemede bulundu)


class KurallarVeAttack(unittest.TestCase):
    def test_seviyeler(self):
        self.assertEqual(kurallar.ag_olayi("yeni_cihaz", TELEFON, "192.168.43.2")[0], "orta")
        self.assertEqual(kurallar.ag_olayi("arp_zehirleme", TELEFON, GECIT,
                                           "gecit_mac_degisti")[0], "kritik")
        self.assertEqual(kurallar.ag_olayi("ag_taramasi", TELEFON, None, sayi=20)[0], "yuksek")
        self.assertIsNone(kurallar.ag_olayi("bilinmeyen", TELEFON, None))

    def test_mesajda_mac_maskeli(self):
        _, _, mesaj = kurallar.ag_olayi("arp_zehirleme", "aa:bb:cc:dd:ee:ff", GECIT,
                                        "gecit_mac_degisti", eski_mac="11:22:33:44:55:66")
        self.assertIn("aa:bb:cc:xx:xx:xx", mesaj)
        self.assertNotIn("dd:ee:ff", mesaj)
        self.assertNotIn("44:55:66", mesaj)
        self.assertEqual(mac_maskele("AA:BB:CC:DD:EE:FF"), kurallar.mac_maskele("aa:bb:cc:dd:ee:ff"))

    def test_attack_eslemeleri(self):
        self.assertEqual(attack.teknik("yeni_cihaz"), "T1200")
        self.assertEqual(attack.teknik("arp_zehirleme"), "T1557.002")
        self.assertEqual(attack.teknik("ag_taramasi"), "T1018")
        self.assertEqual(attack.teknik("fiziksel_sizma"), "T1200")
        self.assertIsNone(attack.teknik("duman"))
        self.assertEqual(attack.adres("T1557.002"), "https://attack.mitre.org/techniques/T1557/002/")

    def test_olay_dogrulama(self):
        self.assertIsNone(ag.olay_coz({"olay": "yeni_cihaz", "mac": "zz"}))
        self.assertIsNone(ag.olay_coz({"olay": "hareket", "mac": TELEFON}))
        self.assertIsNone(ag.olay_coz({"olay": "arp_zehirleme", "mac": TELEFON}))  # neden yok
        self.assertEqual(ag.olay_coz({"olay": "yeni_cihaz", "mac": TELEFON.upper(), "ip": "x"}),
                         ("yeni_cihaz", TELEFON, None, None, None, None))

    def test_envanter_dogrulama(self):
        satir = ag.envanter_coz({"cihazlar": [{"mac": TELEFON, "ip": "192.168.43.2",
                                               "bilinen": True, "ilk": 5, "son": 10 ** 9},
                                              {"mac": "bozuk"}]}, 1000)
        self.assertEqual(len(satir), 1)
        self.assertEqual(satir[0]["son"], 1000)  # gelecekteki zaman kırpılır
        self.assertEqual(satir[0]["bilinen"], 1)


class Eposta(unittest.TestCase):
    def test_sizma_ve_arp_maili(self):
        from app import bildirim
        konu, govde, metin = bildirim.mail_olustur({
            "dugum": "dugum1", "sensor": "fiziksel_sizma", "seviye": "kritik", "deger": 1,
            "mesaj": "FİZİKSEL SIZMA", "zaman": 1, "kural": "korelasyon_mesai_disi",
            "iliskili": [1, 2], "attack": "T1200"})
        self.assertIn("[KRİTİK] FİZİKSEL SIZMA (MESAİ DIŞI)", konu)
        self.assertIn("T1200 Hardware Additions", metin)
        self.assertIn("ATT&amp;CK", govde)
        _, _, mesaj = kurallar.ag_olayi("arp_zehirleme", "aa:bb:cc:dd:ee:ff", GECIT, "coklu_ip")
        konu, _, metin = bildirim.mail_olustur({
            "dugum": "ag", "sensor": "arp_zehirleme", "seviye": "kritik", "deger": 3,
            "mesaj": mesaj, "zaman": 1, "kural": "ag_arp", "attack": "T1557.002"})
        self.assertIn("aa:bb:cc:xx:xx:xx", konu)
        self.assertNotIn("dd:ee:ff", konu + metin)


class EpostaBekleme(unittest.TestCase):
    """Mesai dışı fiziksel sızma 5 dk mail beklemesine takılmaz; mesai içi takılır."""

    def setUp(self):
        from unittest import mock
        from app import bildirim
        self.bildirim = bildirim
        self.giden = []
        self.yamalar = [
            mock.patch.object(config, "BILDIRIM_AKTIF", True),
            mock.patch.object(bildirim, "hemen_gonder",
                              lambda olay, b=0: self.giden.append((olay["kural"], b))),
            mock.patch.object(bildirim, "_bekleme", {}),
            mock.patch.object(bildirim, "_saat", lambda: 1000.0),
        ]
        for y in self.yamalar:
            y.start()

    def tearDown(self):
        for y in self.yamalar:
            y.stop()

    def gonder(self, kural):
        t = self.bildirim.gonder({"dugum": "dugum1", "sensor": "fiziksel_sizma",
                                  "seviye": "kritik", "kural": kural})
        if t:
            t.join()

    def test_mesai_disi_her_seferinde_mail(self):
        for _ in range(3):
            self.gonder("korelasyon_mesai_disi")
        self.assertEqual(len(self.giden), 3)

    def test_mesai_ici_bekleme_suruyor_ve_karismiyor(self):
        self.gonder("korelasyon")
        self.gonder("korelasyon_mesai_disi")  # araya mesai dışı girse de
        self.gonder("korelasyon")              # 5 dk dolmadı: bastırılır
        self.assertEqual([k for k, _ in self.giden], ["korelasyon", "korelasyon_mesai_disi"])


class PaketCozme(unittest.TestCase):
    """scapy ile bellekte paket oluşturulur; hiçbiri gönderilmez."""

    @classmethod
    def setUpClass(cls):
        try:
            import scapy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("scapy yok: pip install -r scripts/requirements-ag.txt")

    def test_arp(self):
        from scapy.layers.l2 import ARP, Ether
        from ag_nobetcisi import paketi_coz
        p = Ether(src=SALDIRGAN) / ARP(op=1, hwsrc=SALDIRGAN, psrc="192.168.43.50",
                                       pdst="192.168.43.7")
        self.assertEqual(paketi_coz(p), {"tur": "arp", "op": 1, "mac": SALDIRGAN,
                                         "ip": "192.168.43.50", "hedef_ip": "192.168.43.7"})

    def test_dhcp(self):
        from scapy.layers.dhcp import BOOTP, DHCP
        from scapy.layers.inet import IP, UDP
        from scapy.layers.l2 import Ether
        from ag_nobetcisi import paketi_coz
        ham = bytes.fromhex(TELEFON.replace(":", ""))
        kesif = (Ether(src=TELEFON, dst="ff:ff:ff:ff:ff:ff") / IP(src="0.0.0.0", dst="255.255.255.255") / UDP(sport=68, dport=67) / BOOTP(chaddr=ham)
                 / DHCP(options=[("message-type", "discover"), "end"]))
        kesif = Ether(bytes(kesif))  # hattan geliyormuş gibi bayttan çöz
        self.assertEqual(paketi_coz(kesif), {"tur": "dhcp", "mac": TELEFON, "ip": "0.0.0.0"})
        istek = (Ether(src=TELEFON, dst="ff:ff:ff:ff:ff:ff") / IP(src="0.0.0.0", dst="255.255.255.255") / UDP(sport=68, dport=67) / BOOTP(chaddr=ham)
                 / DHCP(options=[("message-type", "request"),
                                 ("requested_addr", "192.168.43.9"), "end"]))
        self.assertEqual(paketi_coz(Ether(bytes(istek)))["ip"], "192.168.43.9")
        self.assertEqual(paketi_coz(istek)["ip"], "192.168.43.9")  # serileştirilmemiş hali


if __name__ == "__main__":
    unittest.main(verbosity=2)
