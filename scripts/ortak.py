"""
Betiklerin ortak bağlantı ayarları: API adresi (HTTPS, proje CA'sıyla doğrulanır) ve
düğüm başına MQTT hesabı. Sertifika ve hesapları scripts/guvenlik_kur.py üretir.
"""
import asyncio
import os
import ssl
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
