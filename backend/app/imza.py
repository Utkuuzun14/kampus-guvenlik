"""
Mesaj bütünlüğü: HMAC-SHA256 imza + monoton sayaç (docs/SOZLESMELER.md §3.1).

Biçim (firmware 1.4.0 ile aynı, bayt bayt):
    gövde  = {"dugum":..,"sensor":..,"deger":..,"zaman":..,"sayac":N}   (JSON, boşluksuz)
    imza   = HMAC-SHA256(anahtar, konu + "\\n" + gövde)                   (64 küçük hex)
    yük    = gövde'nin son "}" karakteri yerine  ,"imza":"<imza>"}
İmzalanan baytlar konuyu, yükü, sayacı ve zamanı (ikisi de gövdenin içinde) kapsar.
Alıcı yükün sonundaki imza alanını keser, kalan gövdeyi olduğu gibi doğrular: JSON yeniden
üretilmez, alan sırası ya da boşluk farkı imzayı bozmaz.

Anahtarlar düğüme özeldir: anahtar = HMAC-SHA256(ana_anahtar, "kampus-imza-v1|" + dugum).
Ana anahtar yalnızca sunucuda (backend/.env, IMZA_ANA_ANAHTAR) durur; karta yalnızca kendi
anahtarı yazılır (firmware/include/gizli.h). Bir kartın flash'ı okunsa bile başka düğüm
adına imza atılamaz.

Bu modül config'e bağlı değildir: scripts/guvenlik_kur.py de kullanır.
"""
import hashlib
import hmac
import json
import re
import threading
import time

SURUM = b"kampus-imza-v1"
IMZA_UZUNLUK = 64  # hex
_SON_EK = re.compile(rb',"imza":"([0-9a-f]{64})"\}\s*$')


def dugum_anahtari(ana_anahtar, dugum):
    """Ana anahtardan düğüme özel 32 baytlık anahtar."""
    return hmac.new(ana_anahtar, SURUM + b"|" + dugum.encode("utf-8"), hashlib.sha256).digest()


def imza_hesapla(anahtar, konu, govde):
    """HMAC-SHA256(anahtar, konu + "\\n" + gövde), küçük hex."""
    return hmac.new(anahtar, konu.encode("utf-8") + b"\n" + govde, hashlib.sha256).hexdigest()


def imzala(anahtar, konu, veri, sayac):
    """veri (dict, sayac/imza içermez) -> imzalı yük (bytes)."""
    govde = json.dumps({**veri, "sayac": sayac}, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")
    imza = imza_hesapla(anahtar, konu, govde)
    return govde[:-1] + b',"imza":"' + imza.encode() + b'"}'


def ayir(yuk):
    """İmzalı yük -> (gövde, imza_hex); imza alanı yoksa (yuk, None)."""
    m = _SON_EK.search(yuk)
    if not m:
        return yuk, None
    return yuk[:m.start()] + b"}", m[1].decode()


def imza_dogru(anahtar, konu, govde, imza_hex):
    """Sabit zamanlı karşılaştırma (hmac.compare_digest)."""
    return hmac.compare_digest(imza_hesapla(anahtar, konu, govde), imza_hex)


class Sayac:
    """
    Betikler için monoton sayaç: mikrosaniye cinsinden saat, aynı süreçte hiç geri gitmez.
    Saat tabanlı olduğu için aynı düğüm adına art arda çalışan betikler (sahte üreteç,
    testler) birbirinin sayacının altına düşmez. Firmware ise NVS'de tutulan sayacı kullanır.
    """

    def __init__(self):
        self._son = 0
        self._kilit = threading.Lock()

    def __call__(self):
        with self._kilit:
            self._son = max(self._son + 1, time.time_ns() // 1000)
            return self._son


sayac = Sayac()
