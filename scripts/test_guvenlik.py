"""
T21: güvenlik kontrolleri (docs/GUVENLIK.md). test_senaryolari.py çağırır; tek başına da
çalışır (broker + backend açıkken): python scripts/test_guvenlik.py

TLS ve sertifika, ağa kapalı 1883, cihaz başına hesap ve ACL, trafiğin şifreli oluşu
(araya giren vekil ham baytları kaydeder), HTTPS, başlıklar, CORS/Origin, oturum çerezi.
Parolalar yazdırılmaz. Reddedilmesi gereken yayınlar zararsız değer taşır.
"""
import http.client
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time

import paho.mqtt.client as mqtt
from websockets.exceptions import ConnectionClosed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ortak  # noqa: E402
import test_senaryolari as ts  # noqa: E402
from app import config  # noqa: E402

TLS_PORT, YEREL_PORT = 8883, 1883
BROKER_ADI = f"{socket.gethostname()}.local"
REDDEDILDI = 135  # MQTT 5 "Not authorized"


def ag_adresleri():
    """Bu bilgisayarın loopback dışındaki IPv4 adresleri."""
    return sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                   if not a[4][0].startswith("127.")})


def port_acik(adres, port):
    try:
        socket.create_connection((adres, port), 2).close()
        return True
    except OSError:
        return False


def el_sikis(ad=BROKER_ADI, baglam=None, port=TLS_PORT):
    """TLS sürümü ya da hata sınıfının adı."""
    try:
        with socket.create_connection(("127.0.0.1", port), 5) as s, \
                (baglam or ortak.tls()).wrap_socket(s, server_hostname=ad) as t:
            return t.version()
    except (ssl.SSLError, OSError) as e:
        return type(e).__name__


class Istemci:
    """MQTT 5 istemcisi: bağlantı sonucu, PUBACK kodları ve gelen mesajlar."""

    def __init__(self, kullanici, parola, port=YEREL_PORT, kimlik=None, tls=False, lwt=None):
        self.kod, self.puback, self.gelen = None, {}, []
        self._bagli = threading.Event()
        c = self.c = mqtt.Client(client_id=kimlik or f"t21-{secrets.token_hex(3)}",
                                 protocol=mqtt.MQTTv5,
                                 callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        if kullanici:
            c.username_pw_set(kullanici, parola)
        if tls:
            c.tls_set_context(ortak.tls())
        if lwt:
            c.will_set(lwt, "{}", qos=1)
        c.on_connect = self._baglandi
        c.on_publish = lambda _c, _u, mid, kod, _o: self.puback.__setitem__(mid, kod.value)
        c.on_message = lambda _c, _u, m: self.gelen.append(m.topic)
        c.reconnect_delay_set(30, 60)
        try:
            c.connect("localhost" if tls else "127.0.0.1", port)
            c.loop_start()
            self._bagli.wait(5)
        except OSError as e:
            self.kod = type(e).__name__

    def _baglandi(self, _c, _u, _b, kod, _o):
        self.kod = kod.value
        self._bagli.set()

    def yayinla(self, konu, yuk):
        b = self.c.publish(konu, yuk, qos=1)
        bitis = time.time() + 5
        while b.mid not in self.puback and time.time() < bitis:
            time.sleep(0.02)
        return self.puback.get(b.mid)

    def kapat(self):
        self.c.disconnect()
        self.c.loop_stop()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.kapat()


def kaydeden_vekil(hedef_port):
    """Araya giren dinleyici: istemci ↔ broker baytlarını aynen iletir ve kaydeder."""
    kayit = bytearray()
    dinleyici = socket.create_server(("127.0.0.1", 0))

    def aktar(a, b):
        try:
            while veri := a.recv(4096):
                kayit.extend(veri)
                b.sendall(veri)
        except OSError:
            pass
        for s in (a, b):
            try:
                s.close()
            except OSError:
                pass

    def calis():
        try:
            istemci, _ = dinleyici.accept()
        except OSError:
            return
        sunucu = socket.create_connection(("127.0.0.1", hedef_port))
        threading.Thread(target=aktar, args=(sunucu, istemci), daemon=True).start()
        aktar(istemci, sunucu)

    threading.Thread(target=calis, daemon=True).start()
    return dinleyici, kayit


def trafik(hedef_port, tls, kullanici, parola):
    """Vekil üzerinden bağlanıp ölçüm yayınlar; kaydedilen ham baytları döndürür."""
    dinleyici, kayit = kaydeden_vekil(hedef_port)
    with Istemci(kullanici, parola, port=dinleyici.getsockname()[1], tls=tls) as i:
        kod = i.yayinla(f"kampus/guvenlik/{kullanici}/duman", ts_yuk(kullanici, "duman", 400))
    time.sleep(0.3)
    dinleyici.close()
    return bytes(kayit), kod


def ts_yuk(dugum, sensor, deger):
    """Düğümün imzalı ölçümü (firmware 1.4.0 biçimi); ACL denetimleri yükten bağımsızdır."""
    konu = f"kampus/guvenlik/{dugum}/{sensor}"
    return ortak.imzali(dugum, konu, {"dugum": dugum, "sensor": sensor, "deger": deger,
                                      "zaman": int(time.time())})


def http_istek(yol, yontem="GET", govde=None, **basliklar):
    """(kod, başlıklar, metin); panelin adresi gibi localhost'a."""
    b = {k.replace("_", "-"): v for k, v in basliklar.items()}
    if govde is not None:
        b["Content-Type"] = "application/json"
    c = http.client.HTTPSConnection("localhost", 8000, timeout=5, context=ortak.tls())
    try:
        c.request(yontem, yol, json.dumps(govde) if govde is not None else None, b)
        y = c.getresponse()
        return y.status, y.headers, y.read().decode("utf-8")
    finally:
        c.close()


def ws_dene(adres=ortak.WS_URL, **basliklar):
    """"acik" (2 sn kapanmadı) ya da sunucunun kapanış kodu. El sıkışma hatası fırlatılır."""
    with ortak.WsBaglanti(adres, ssl=ortak.tls(), additional_headers=basliklar) as ws:
        try:
            ws.recv(timeout=2)
        except TimeoutError:
            return "acik"
        except ConnectionClosed as e:
            return e.rcvd.code if e.rcvd else None
    return "acik"


def gecmis(sensor, dugum, limit=1000):
    """Backend'in kaydettiği ölçümler; yanıt 200 değilse kontrol boşuna geçmesin diye hata."""
    kod, veri = ts.api_istek(f"/api/gecmis?sensor={sensor}&dugum={dugum}&limit={limit}")
    if kod != 200:
        raise RuntimeError(f"/api/gecmis HTTP {kod}")
    return veri


def kontroller(oturum):
    dugum1, p1 = ortak.dugum_hesabi("dugum1")
    test, pt = ortak.dugum_hesabi(ts.DUGUM)

    # ---- TLS ----
    surum = el_sikis()
    yield f"8883: {BROKER_ADI} sertifikası proje CA'sıyla doğrulanıyor ({surum})", \
        surum in ("TLSv1.2", "TLSv1.3")
    yield "8883: localhost adı da geçerli", el_sikis("localhost").startswith("TLS")
    # Güven deposu boş bağlam: create_default_context() Windows deposunu da yükler; proje CA'sı
    # tarayıcı için oraya eklendiyse "tanımayan istemci" onu tanırdı
    yield "CA'yı tanımayan istemci bağlanmıyor", \
        el_sikis(baglam=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)) == "SSLCertVerificationError"
    yield "sertifikada olmayan ad reddediliyor", \
        el_sikis("baska-bilgisayar.local") == "SSLCertVerificationError"
    with Istemci(test, pt, port=TLS_PORT) as i:
        yield "8883'e şifresiz MQTT bağlantısı kurulamıyor", i.kod != 0
    adresler = ag_adresleri()
    yield f"1883 ağ adreslerinde kapalı, 8883 açık ({len(adresler)} adres)", \
        bool(adresler) and not any(port_acik(a, YEREL_PORT) for a in adresler) \
        and any(port_acik(a, TLS_PORT) for a in adresler)

    # ---- Trafik ----
    acik, kod1 = trafik(YEREL_PORT, False, test, pt)
    sifreli, kod2 = trafik(TLS_PORT, True, test, pt)
    aranan = (pt.encode(), test.encode(), b"kampus/guvenlik", b'"deger"')
    yield f"denetim: şifresiz 1883 kaydında parola ve konu görünüyor ({len(acik)} bayt)", \
        kod1 == 0 and all(a in acik for a in aranan)
    yield f"8883 kaydında parola, kullanıcı, konu ve ölçüm görünmüyor ({len(sifreli)} bayt, " \
          f"ilk baytlar {sifreli[:3].hex(' ')} = TLS el sıkışması)", \
        kod2 == 0 and sifreli[:2] == b"\x16\x03" and not any(a in sifreli for a in aranan)

    # ---- Hesaplar ----
    for ad, k, p in (("anonim", None, None), ("yanlış parola", dugum1, "yanlis-parola"),
                     ("eski ortak hesap (kampus)", "kampus", "herhangi")):
        with Istemci(k, p) as i:
            yield f"{ad} bağlantısı reddediliyor (kod {i.kod})", i.kod not in (0, None)
    yield "backend kendi hesabını kullanıyor", config.MQTT_KULLANICI == "backend"

    # ---- ACL (dugum1'in hesabı; yerel dinleyicide, gerçek kartın oturumunu düşürmez) ----
    with Istemci(dugum1, p1) as d, Istemci(test, pt) as t:
        yield "dugum1 kendi demo konusuna yazabiliyor", \
            d.yayinla("kampus/demo/dugum1/senaryo", '{"komut": "devam"}') in (0, 16)
        onceki = sum(o["deger"] == 401 for o in gecmis("duman", "dugum2"))
        kodlar = [d.yayinla(k, ts_yuk("dugum2", "duman", 401)) for k in (
            "kampus/guvenlik/dugum2/duman", "kampus/guvenlik/dugum2/durum",
            "kampus/guvenlik/backend/alarm", "baska/konu")]
        yield f"dugum1 başka düğümün konusuna yazamıyor (PUBACK {kodlar})", \
            kodlar == [REDDEDILDI] * 4
        time.sleep(0.5)
        yield "reddedilen yayın backend'e ulaşmadı (izinli yayın ulaşıyor)", \
            any(o["deger"] == 400 for o in gecmis("duman", test)) and \
            sum(o["deger"] == 401 for o in gecmis("duman", "dugum2")) == onceki
        d.c.subscribe([("#", 1), ("kampus/guvenlik/+/duman", 1)])
        time.sleep(0.5)
        t_kod = t.yayinla(f"kampus/guvenlik/{test}/duman", ts_yuk(test, "duman", 402))
        time.sleep(1)
        yield "dugum1 '#' ile dinlese de başka düğümün ölçümünü alamıyor", \
            t_kod == 0 and not any(test in k for k in d.gelen)
    with Istemci(dugum1, p1, lwt="kampus/guvenlik/dugum2/durum") as d:
        d.c.loop_stop()
        sock = d.c.socket()
        if sock:
            sock.close()
        time.sleep(1)
        v = gecmis("durum", "dugum2", 1)
        yield "dugum1 LWT'siyle dugum2'yi çevrimdışı gösteremiyor", \
            not v or time.time() - v[-1]["zaman"] > 10 or v[-1]["deger"] == 1
    with Istemci(test, pt, port=TLS_PORT, tls=True, kimlik="kampus-backend") as i:
        time.sleep(1)
        yield "düğüm, backend'in istemci kimliğiyle bağlanıp onu düşüremiyor", \
            i.kod == 0 and ts.api_istek("/api/saglik")[1]["mqtt"] == "bagli"

    # ---- HTTPS ve başlıklar ----
    s = socket.create_connection(("127.0.0.1", 8000), 5)
    s.settimeout(3)
    s.sendall(b"GET /api/saglik HTTP/1.1\r\nHost: localhost\r\n\r\n")
    try:
        yanit = s.recv(100)
    except OSError:
        yanit = b""
    s.close()
    yield "8000'e şifresiz HTTP yanıt almıyor", not yanit.startswith(b"HTTP/1.1 200")
    kod, h, _ = http_istek("/")
    csp = h.get("Content-Security-Policy", "")
    yield "CSP: satır içi ve dış betik yok, çerçeveleme yok", \
        kod == 200 and "script-src 'self';" in csp and "unsafe" not in csp \
        and "frame-ancestors 'none'" in csp
    yield "X-Frame-Options, X-Content-Type-Options, Referrer-Policy", \
        (h.get("X-Frame-Options"), h.get("X-Content-Type-Options"), h.get("Referrer-Policy")) \
        == ("DENY", "nosniff", "no-referrer")
    yield "API dokümanı kapalı (/docs, /openapi.json)", \
        [http_istek(y)[0] for y in ("/docs", "/openapi.json")] == [404, 404]
    yield "tanınmayan Host → 400", http_istek("/api/saglik", Host="kotu.example")[0] == 400

    # ---- CORS ve oturum çerezi ----
    _, h, _ = http_istek("/api/saglik", Origin="https://kotu.example")
    yield "yabancı kaynağa CORS izni verilmiyor", "Access-Control-Allow-Origin" not in h
    op = oturum["operator"]
    giris = {"kullanici_adi": op["kullanici_adi"], "parola": op["parola"]}
    kod, h, metin = http_istek("/api/giris", "POST", giris, Origin=ortak.PANEL)
    ham = h.get("Set-Cookie", "")
    yield "giriş: çerez HttpOnly, Secure, SameSite=Strict, __Host-", \
        kod == 200 and ham.startswith("__Host-") and all(
            o in ham.lower() for o in ("httponly", "secure", "samesite=strict", "path=/"))
    yield "giriş yanıtının gövdesinde token yok", "token" not in metin and "eyJ" not in metin
    cerez = ham.split(";")[0]
    yield "çerezle okuma 200, çerezsiz 401", \
        [http_istek("/api/ben", Cookie=cerez)[0], http_istek("/api/ben")[0]] == [200, 401]
    yol, g = "/api/olaylar/999999999/durum", {"durum": "goruldu"}
    kodlar = [http_istek(yol, "PATCH", g, Cookie=cerez, Origin=ortak.PANEL)[0],
              http_istek(yol, "PATCH", g, Cookie=cerez, Origin="https://kotu.example")[0],
              http_istek(yol, "PATCH", g, Cookie=cerez)[0]]
    yield f"çerezle yazma: panel kaynağı geçer, yabancı / kaynaksız → 403 ({kodlar})", \
        kodlar == [404, 403, 403]
    sonuc = [ws_dene(Cookie=cerez, Origin=ortak.PANEL),
             ws_dene(Cookie=cerez, Origin="https://kotu.example")]
    yield f"WebSocket: panel kaynağı açık, yabancı kaynak 4401 ({sonuc})", sonuc == ["acik", 4401]
    yield "adresteki ?token= artık kabul edilmiyor (4401)",         ws_dene(f"{ortak.WS_URL}?token={op['token']}") == 4401
    kod, h, _ = http_istek("/api/cikis", "POST", Cookie=cerez, Origin=ortak.PANEL)
    yield "çıkış çerezi siliyor", kod == 204 and re.search(r"Max-Age=0", h.get("Set-Cookie", ""), re.I)

    # ---- Depo ----
    import subprocess
    izlenen = subprocess.run(["git", "ls-files"], cwd=ortak.KOK, capture_output=True,
                             text=True).stdout.splitlines()
    yield "gizli dosya ve sertifika git'te izlenmiyor", not [
        d for d in izlenen if d.startswith("guvenlik/") or re.search(
            r"(^|/)(gizli\.h|ca_sertifika\.h|\.env|ag_nobetcisi\.json|ag_bilinen[^/]*\.json)$"
            r"|\.(key|crt|pem|db)$", d)]


def test_guvenlik(oturum):
    print("\n[T21] Güvenlik: TLS, hesaplar, ACL, HTTPS, başlıklar, oturum")
    # test_senaryolari __main__ olarak çalışınca buradaki ts ayrı bir kopyadır
    ts.TOKEN = oturum["admin"]["token"]
    sonuclar = []
    try:
        for ad, kosul in kontroller(oturum):
            print(f"    {'✓' if kosul else '✗'} {ad}")
            sonuclar.append(bool(kosul))
    except Exception as e:
        print(f"    ✗ hata: {e!r}")
        sonuclar.append(False)
    basarili = all(sonuclar)
    print(f"    {sum(sonuclar)}/{len(sonuclar)} kontrol")
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


if __name__ == "__main__":
    baslangic = ts.son_kayit_idleri()
    try:
        with ts.gecici_kullanicilar("admin", "operator") as _oturum:
            _tamam = test_guvenlik(_oturum)
    finally:
        ts.test_verisini_temizle(baslangic)
    sys.exit(0 if _tamam else 1)
