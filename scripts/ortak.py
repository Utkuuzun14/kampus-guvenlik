"""
Betiklerin ortak bağlantı ayarları: API adresi (HTTPS, proje CA'sıyla doğrulanır) ve
düğüm başına MQTT hesabı. Sertifika ve hesapları scripts/guvenlik_kur.py üretir.
"""
import asyncio
import json
import os
import ssl
import sys
import threading
import urllib.request

import websockets

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUVENLIK = os.path.join(KOK, "guvenlik")
CA = os.path.join(GUVENLIK, "ca.crt")
API = "https://127.0.0.1:8000"
WS_URL = "wss://127.0.0.1:8000/ws"
PANEL = "https://localhost:8000"  # tarayıcının gönderdiği Origin


def tls():
    """Yalnızca proje CA'sına güvenen TLS ayarı."""
    if not os.path.exists(CA):
        raise SystemExit("guvenlik/ca.crt yok: python scripts/guvenlik_kur.py")
    return ssl.create_default_context(cafile=CA)


def ac(istek, sure=5):
    """urlopen, proje CA'sıyla. Yalnızca https adresleri."""
    adres = istek.full_url if isinstance(istek, urllib.request.Request) else istek
    if not adres.startswith("https://"):
        raise ValueError("yalnızca https")
    return urllib.request.urlopen(istek, timeout=sure, context=tls())  # nosec B310


def ws_secenek(token=None):
    """websockets.connect için ortak seçenekler; token başlıkta gider (adreste değil)."""
    basliklar = {"Authorization": f"Bearer {token}"} if token else None
    return {"ssl": tls(), "additional_headers": basliklar}


class WsBaglanti:
    """
    asyncio WebSocket istemcisi, eşzamanlı arayüzle (recv(timeout), with). websockets.sync
    TLS üzerinde ara sıra el sıkışmada kilitleniyor: aynı TLS soketini iki iş parçacığı
    birden okuyup yazıyor.
    """

    def __init__(self, adres=WS_URL, **secenek):
        self._dongu = asyncio.new_event_loop()
        threading.Thread(target=self._dongu.run_forever, daemon=True).start()
        try:
            self._ws = self._bekle(self._baglan(adres, secenek))
        except BaseException:
            self._durdur()
            raise

    @staticmethod
    async def _baglan(adres, secenek):
        return await websockets.connect(adres, open_timeout=10, **secenek)

    def _bekle(self, is_):
        return asyncio.run_coroutine_threadsafe(is_, self._dongu).result()

    def _durdur(self):
        self._dongu.call_soon_threadsafe(self._dongu.stop)

    def recv(self, timeout=None):
        return self._bekle(asyncio.wait_for(self._ws.recv(), timeout))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._bekle(self._ws.close())
        self._durdur()


def dugum_hesabi(dugum):
    """(kullanıcı adı, parola); hesap yoksa anlaşılır hatayla çıkar."""
    try:
        with open(os.path.join(GUVENLIK, "dugumler.env"), encoding="utf-8") as f:
            hesaplar = dict(s.strip().split("=", 1) for s in f if "=" in s)
    except FileNotFoundError:
        hesaplar = {}
    if dugum not in hesaplar:
        raise SystemExit(f"{dugum} için MQTT hesabı yok: "
                         f"python scripts/guvenlik_kur.py --dugum {dugum}")
    return dugum, hesaplar[dugum]


# ---------------- Mesaj imzası (docs/SOZLESMELER.md §3.1) ----------------
# Betikler (sahte üreteç, testler) düğüm adına yayınlarken firmware 1.4.0 ile aynı biçimde
# imzalar. Düğüm anahtarı backend/.env'deki ana anahtardan türetilir; ekrana yazılmaz.

def _imza_modulleri():
    yol = os.path.join(KOK, "backend")
    if yol not in sys.path:
        sys.path.insert(0, yol)
    from app import config, imza  # noqa: E402
    return config, imza


def imza_anahtari(dugum):
    config, imza = _imza_modulleri()
    ozel = config.imza_anahtari_hex(dugum)
    if ozel:
        return bytes.fromhex(ozel)
    if not config.IMZA_ANA_ANAHTAR:
        raise SystemExit("backend/.env'de IMZA_ANA_ANAHTAR yok: python scripts/guvenlik_kur.py")
    return imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), dugum)


def imzali(dugum, konu, veri, sayac=None):
    """veri (dict) -> imzalı yük (bytes). sayac verilmezse sürecin monoton sayacı."""
    _, imza = _imza_modulleri()
    return imza.imzala(imza_anahtari(dugum), konu, veri, imza.sayac() if sayac is None else sayac)


def imzali_lwt(dugum, konu):
    """(LWT yükü, LWT sayacı): 'online' mesajı bu sayacı "lwt" alanında bildirir."""
    _, imza = _imza_modulleri()
    sayac = imza.sayac()
    return imzali(dugum, konu, {"dugum": dugum, "durum": "offline", "zaman": 0}, sayac), sayac


def json_yuk(veri):
    return json.dumps(veri, ensure_ascii=False)


def gercek_kart(dugum, pencere_sn=90):
    """
    Düğüm şu an gerçek bir kart olarak çevrimiçi mi? Son `pencere_sn` içindeki sağlık
    mesajının firmware sürümü (ör. "1.4.0") döner; sahte üreteçse ("sahte-...") ya da kayıt
    yoksa None. Betikler gerçek kart adına yayın yapmamalı: saat tabanlı büyük imza sayacı
    backend'deki sayacı ileri atar ve kartın sonraki tüm mesajları "tekrar oynatma" olur.
    Veritabanı salt okunur açılır.
    """
    import sqlite3
    import time
    config, _ = _imza_modulleri()
    yol = config.VERITABANI_YOLU
    if not os.path.isabs(yol):
        yol = os.path.join(KOK, "backend", yol)
    try:
        conn = sqlite3.connect(f"file:{yol}?mode=ro", uri=True)
        try:
            satir = conn.execute("SELECT surum, zaman FROM saglik_gecmis WHERE dugum = ? "
                                 "ORDER BY id DESC LIMIT 1", (dugum,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    if not satir or not satir[0] or satir[0].startswith("sahte"):
        return None
    return satir[0] if time.time() - (satir[1] or 0) <= pencere_sn else None
