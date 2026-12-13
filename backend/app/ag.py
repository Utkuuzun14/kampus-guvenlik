"""
Ağ nöbetçisi mesajları (scripts/ag_nobetcisi.py → kampus/guvenlik/ag/...).

  ag/olay      tespit: yeni_cihaz | arp_zehirleme | ag_taramasi  → olaylar tablosu
  ag/envanter  görülen cihazlar (30 sn'de bir)                   → ag_cihazlar tablosu
  ag/durum     online / offline (LWT)                             → bellekte

Doğrulama burada yapılır: ACL yalnızca "ag" hesabının bu konulara yazmasına izin
verir, ama hesabın ele geçirilmesine karşı alanlar yine de denetlenir. Tam MAC
yalnızca yerel veritabanında durur; API ve olay mesajları maskelidir.
"""
import ipaddress
import re
import threading
import time

from app import config, kurallar, veritabani

MAC_DESEN = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
ENVANTER_EN_COK = 64

_kilit = threading.Lock()
# Nöbetçi ("ag"; testte "test_ag") -> son bildirdiği durum (envanter ve durum mesajlarından)
_sensorler = {}


def _sensor(dugum):
    return _sensorler.setdefault(dugum, {"durum": None, "son_gorulme": None, "arayuz": None,
                                         "alt_ag": None, "ogrenme": False, "toplam": None})


def _mac(deger):
    deger = (deger or "").strip().lower() if isinstance(deger, str) else ""
    return deger if MAC_DESEN.match(deger) else None


def _ip(deger):
    try:
        return str(ipaddress.IPv4Address(deger)) if isinstance(deger, str) else None
    except ValueError:
        return None


def _tamsayi(deger, en_az=0, en_cok=10 ** 9):
    return deger if isinstance(deger, int) and en_az <= deger <= en_cok else None


def olay_coz(veri):
    """
    ag/olay yükünü doğrular. Geçerliyse (tur, mac, ip, neden, sayi, eski_mac), değilse None.
    """
    if not isinstance(veri, dict):
        return None
    tur = veri.get("olay")
    mac = _mac(veri.get("mac"))
    if tur not in kurallar.AG_KURALLARI or mac is None:
        return None
    neden = veri.get("neden") if veri.get("neden") in kurallar.ARP_NEDENLER else None
    if tur == "arp_zehirleme" and neden is None:
        return None
    return (tur, mac, _ip(veri.get("ip")), neden, _tamsayi(veri.get("sayi"), 1, 100000),
            _mac(veri.get("eski_mac")))


def envanter_coz(veri, simdi):
    """ag/envanter yükü → ag_cihazlar satırları (geçersiz cihaz atlanır)."""
    satirlar = []
    for c in (veri.get("cihazlar") or [])[:ENVANTER_EN_COK]:
        if not isinstance(c, dict) or _mac(c.get("mac")) is None:
            continue
        ilk = _tamsayi(c.get("ilk")) or simdi
        son = min(_tamsayi(c.get("son")) or simdi, simdi)  # gelecekteki zaman kabul edilmez
        satirlar.append({"mac": _mac(c.get("mac")), "ip": _ip(c.get("ip")),
                         "bilinen": 1 if c.get("bilinen") is True else 0,
                         "ilk": min(ilk, son), "son": son})
    return satirlar


def envanter_isle(veri, dugum=kurallar.AG_DUGUM):
    """Envanteri kaydeder, nöbetçi durumunu günceller. Kaydedilen cihaz sayısı döner."""
    if not isinstance(veri, dict):
        return 0
    simdi = int(time.time())
    satirlar = envanter_coz(veri, simdi)
    if satirlar:
        veritabani.ag_cihaz_yaz(satirlar)
    alt_ag = veri.get("alt_ag")
    try:
        alt_ag = str(ipaddress.IPv4Network(alt_ag)) if isinstance(alt_ag, str) else None
    except ValueError:
        alt_ag = None
    arayuz = veri.get("arayuz") if isinstance(veri.get("arayuz"), str) else None
    with _kilit:
        _sensor(dugum).update(durum="online", son_gorulme=simdi, alt_ag=alt_ag,
                       arayuz=arayuz[:40] if arayuz else None,
                       ogrenme=veri.get("ogrenme") is True,
                       toplam=_tamsayi(veri.get("toplam")))
    return len(satirlar)


def durum_isle(veri, dugum=kurallar.AG_DUGUM):
    durum = veri.get("durum") if isinstance(veri, dict) else None
    if durum not in ("online", "offline"):
        return
    with _kilit:
        s = _sensor(dugum)
        s["durum"] = durum
        if durum == "online":
            s["son_gorulme"] = int(time.time())


def mesaj_geldi(dugum=kurallar.AG_DUGUM):
    with _kilit:
        _sensor(dugum)["son_gorulme"] = int(time.time())


def ozet(simdi=None, dugum=kurallar.AG_DUGUM):
    """GET /api/ag ve WS "ag" mesajı (gerçek nöbetçinin durumu). MAC'ler maskeli."""
    simdi = simdi or time.time()
    with _kilit:
        sensor = dict(_sensor(dugum))
    sensor["cevrimici"] = (sensor["durum"] != "offline" and sensor["son_gorulme"] is not None
                           and simdi - sensor["son_gorulme"] <= config.AG_CEVRIMDISI_SN)
    cihazlar = [{"mac": kurallar.mac_maskele(c["mac"]), "ip": c["ip"],
                 "bilinen": bool(c["bilinen"]), "ilk_gorulme": c["ilk_gorulme"],
                 "son_gorulme": c["son_gorulme"]} for c in veritabani.ag_cihazlari()]
    bilinen = sum(c["bilinen"] for c in cihazlar)
    return {"sensor": sensor, "cihazlar": cihazlar,
            "bilinen": bilinen, "bilinmeyen": len(cihazlar) - bilinen}
