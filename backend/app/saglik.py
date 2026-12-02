"""
Cihaz sağlığı: .../saglik mesajlarını doğrular ve kaydeder, düğüm başına özet üretir
(docs/SOZLESMELER.md §6.3). Zayıf sinyal kuralı burada değerlendirilir.

Dakikadaki mesaj sayısı bellekte, mesajların sunucuya varış anıyla (son 60 sn) sayılır;
backend yeniden başlarsa sayaç sıfırlanır. Kopma sayısı sensor_gecmis'teki "offline"
kayıtlarından (LWT ya da temiz kapanış) gelir.
"""
import ipaddress
import threading
import time
from collections import deque

from app import config, veritabani

MESAJ_PENCERE_SN = 60
KOPMA_PENCERE_SN = 86400
GECMIS_LIMIT = 120  # kartın küçük grafiği: 30 sn aralıkla ~1 saat

_kilit = threading.Lock()
_mesajlar = {}   # dugum -> son 60 sn'deki mesajların varış anları (monotonic)
_sinyal = {}     # dugum -> sinyal_gecisi durumu
_saat = time.time  # sunucu saati; testlerde değiştirilebilir


# ---------------- Mesaj hızı ----------------

def mesaj_geldi(dugum):
    """Düğümün kendi yayınladığı her mesajda çağrılır (broker'ın LWT'si sayılmaz)."""
    simdi = time.monotonic()
    with _kilit:
        kuyruk = _mesajlar.setdefault(dugum, deque())
        kuyruk.append(simdi)
        while simdi - kuyruk[0] > MESAJ_PENCERE_SN:
            kuyruk.popleft()


def dakikadaki_mesaj(dugum):
    simdi = time.monotonic()
    with _kilit:
        return sum(simdi - t <= MESAJ_PENCERE_SN for t in _mesajlar.get(dugum, ()))


# ---------------- Doğrulama ----------------

def _tamsayi(deger, en_az, en_cok):
    if isinstance(deger, bool) or not isinstance(deger, int):
        return None
    return deger if en_az <= deger <= en_cok else None


def _metin(deger, en_cok):
    if not isinstance(deger, str):
        return None
    return deger.strip()[:en_cok] or None


def _ip(deger):
    try:
        return str(ipaddress.ip_address(deger)) if isinstance(deger, str) else None
    except ValueError:
        return None


def ayikla(veri):
    """
    Mesajdan yalnızca bilinen alanları alır (başka hiçbir alan saklanmaz);
    türü ya da aralığı bozuk alan None olur. Hiç geçerli alan yoksa None döner.
    """
    if not isinstance(veri, dict):
        return None
    kayit = {
        "rssi": _tamsayi(veri.get("rssi"), -127, -1),
        "uptime": _tamsayi(veri.get("uptime"), 0, 2 ** 40),
        "bos_bellek": _tamsayi(veri.get("bos_bellek"), 0, 2 ** 40),
        "surum": _metin(veri.get("surum"), 32),
        "ip": _ip(veri.get("ip")),
        "yeniden_baslatma": _metin(veri.get("yeniden_baslatma"), 32),
    }
    return kayit if any(v is not None for v in kayit.values()) else None


# ---------------- Zayıf sinyal kuralı ----------------

def sinyal_gecisi(durum, rssi, simdi, *, zayif, normal, sure, bekleme, ara):
    """
    Saf sinyal adımı; düğümün `durum` sözlüğünü yerinde günceller.
    Dönüş: "zayif" (sinyal `sure` sn kesintisiz `zayif` altında), "normal" (uyarı
    verilmişken `normal` ve üstüne çıktı) ya da None.
      - Uyarı bir kez verilir; sinyal `normal`e dönmeden tekrar edilmez (histerezis).
      - Eşik çevresinde gidip gelmede de son uyarıdan `bekleme` sn geçmeden yenisi yok.
      - İki ölçüm arası `ara` sn'yi aşarsa (düğüm kopuktu) süre baştan sayılır.
    """
    kopuk = durum.get("son") is not None and simdi - durum["son"] > ara
    durum["son"] = simdi
    if durum.get("uyarida"):
        if rssi >= normal:
            durum.update(uyarida=False, zayif_bas=None)
            return "normal"
        return None
    if rssi >= zayif:
        durum["zayif_bas"] = None
        return None
    if durum.get("zayif_bas") is None or kopuk:
        durum["zayif_bas"] = simdi
    if simdi - durum["zayif_bas"] < sure:
        return None
    son_uyari = durum.get("uyari_zaman")
    if son_uyari is not None and simdi - son_uyari < bekleme:
        return None
    durum.update(uyarida=True, uyari_zaman=simdi)
    return "zayif"


def sinyal_degerlendir(dugum, rssi):
    """Olay gerekiyorsa (seviye, mesaj), değilse None."""
    simdi = _saat()
    with _kilit:
        if dugum not in _sinyal:
            # Backend yeniden başlasa da bekleme süresi sürsün
            _sinyal[dugum] = {"uyari_zaman": veritabani.son_olay_zamani(dugum, "sinyal", "uyari")}
        gecis = sinyal_gecisi(_sinyal[dugum], rssi, simdi, zayif=config.SINYAL_ZAYIF_DBM,
                              normal=config.SINYAL_NORMAL_DBM, sure=config.SINYAL_SURE_SN,
                              bekleme=config.SINYAL_BEKLEME_SN, ara=config.SAGLIK_ARA_SN)
    if gecis == "zayif":
        return "uyari", f"Wi-Fi sinyali uzun süredir zayıf ({rssi} dBm)"
    if gecis == "normal":
        return "bilgi", f"Wi-Fi sinyali normale döndü ({rssi} dBm)"
    return None


# ---------------- Kayıt ve özet ----------------

def isle(dugum, veri):
    """Mesajı kaydeder. Dönüş: kayıt (dict) ya da None (geçersiz mesaj)."""
    kayit = ayikla(veri)
    if kayit is None:
        return None
    kayit["zaman"] = int(_saat())  # cihaz saati kayabilir: daima varış anı
    veritabani.saglik_ekle(dugum, kayit)
    return kayit


def ozet(dugum, son=None):
    """Bir düğümün sağlık özeti (REST ve WebSocket aynı nesneyi kullanır)."""
    return {
        "dugum": dugum,
        "son": son if son is not None else veritabani.saglik_son(dugum),
        "son_gorulme": veritabani.son_gorulme(dugum),
        "kopma_24s": veritabani.kopma_sayisi(dugum, int(_saat()) - KOPMA_PENCERE_SN),
        "dakikadaki_mesaj": dakikadaki_mesaj(dugum),
    }
