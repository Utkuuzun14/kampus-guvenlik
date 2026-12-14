"""
Yük testi (T19, ölçeklenebilirlik). N sanal düğüm, gerçek kartın sözleşmesiyle
(konular, boşluksuz JSON, MQTT 3.1.1, QoS 1, LWT, 3 sn'de duman → hareket → alev)
yayın yapar; uçtan uca gecikme, mesaj kaybı ve CPU/RAM ölçülür.

YALITIM: test gerçek sisteme dokunmaz. Her çalıştırma için geçici klasörde ayrı bir
broker (port 18883, rastgele parola), ayrı bir backend (port 8010) ve backend/kampus.db'nin
KOPYASI kullanılır; bitince klasör silinir. Mosquitto ayarları backend/mosquitto.conf ile
aynıdır (kuyruk sınırları varsayılan). E-posta kapalıdır: BILDIRIM_AKTIF=false ve SMTP
bilgileri boş verilir, ayrıca çalıştırmadan önce config'in bunu gördüğü doğrulanır.
Sanal düğümler yuk_001..., gecikme sondaları yuk_s001... adını alır; sonda gerçek
veritabanında yuk_ kaydı olmadığı denetlenir (varsa silinir).

Gecikme yöntemi scripts/olcum.py (23,1 ms) ile aynıdır: hareket=1 yayın anı → olayın
WebSocket'ten alınması, perf_counter, tek süreç. WebSocket yalnızca olayları ilettiği ve
hareket olayı 0 → 1 geçişinde, düğüm başına 30 sn beklemeyle üretildiği için yayınlar
90 sonda kimliği arasında döndürülür (saniyede 2 örnek, kimlik başına 45 sn). olcum.py
yayınları tek tek, öncekinin yanıtını bekleyerek yapar; burada sabit hızla yapılır (yük
altında kuyruklanma da ölçülsün diye).

Çalıştırma (backend venv aktifken, proje kökünden; pip install -r scripts/requirements-olcum.txt):
    python scripts/yuk_testi.py                  # tam plan (~2 saat)
    python scripts/yuk_testi.py --plan olcek     # yalnızca 10/50/100/200 düğüm
    python scripts/yuk_testi.py --plan stres --sure 20 --tekrar 1 --cikti <klasör>   # deneme
    python scripts/yuk_testi.py --grafik         # kayıtlı CSV'lerden grafikleri yeniden çiz
"""
import argparse
import csv
import heapq
import json
import math
import multiprocessing as mp
import os
import random
import secrets
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIZINI = os.path.join(KOK, "backend")
if BACKEND_DIZINI not in sys.path:
    sys.path.insert(0, BACKEND_DIZINI)  # app.imza (alt süreçler de main() çalıştırmadan import eder)
MOSQUITTO_DIZINI = r"C:\Program Files\mosquitto"
CIKTI = os.path.join(KOK, "results")

HOST, MQTT_PORT, API_PORT = "127.0.0.1", 18883, 8010
KULLANICI = "yuk"
SONDA_HIZI = 2.0         # örnek/sn
SONDA_SAYISI = 90        # kimlik başına 45 sn > HAREKET_BEKLEME_SN (30)
ISINMA_SN = 15           # bu sürede yayınlanan sondalar gecikmeye girmez
BOSALMA_SN = 90          # yayın bitince kuyruğun boşalması için en uzun bekleme
DUGUM_BASINA_SUREC = 50
SENSORLER = ("duman", "hareket", "alev")
# Stres: 50 düğüm, yayın aralığı (sn) düşürülür
STRES_DUGUM = 50
STRES_ARALIK = (3.0, 2.5, 2.25, 2.0, 1.75, 1.5, 1.0, 0.5)
STRES_TEKRAR = 2
ALARM_DUGUM = 50
ALARM_ORANI = 0.02
# "Zorlanma" ölçütü (ölçümden önce belirlendi)
ZORLANMA_P95_MS = 1000


def konu(dugum, sensor):
    return f"kampus/guvenlik/{dugum}/{sensor}"


# Mesaj imzası (firmware 1.4.0): bu çalıştırmaya özel ana anahtar, yalnızca geçici backend'e
# verilir. Ortam değişkeninde tutulur ki alt süreçler (Windows'ta spawn) aynı anahtarı görsün.
IMZA_ANA = os.environ.setdefault("YUK_TESTI_IMZA_ANA", secrets.token_hex(32))
_anahtarlar = {}


def _imzali(dugum, sensor, veri, sayac=None):
    from app import imza
    k = _anahtarlar.get(dugum)
    if k is None:
        k = _anahtarlar[dugum] = imza.dugum_anahtari(bytes.fromhex(IMZA_ANA), dugum)
    return imza.imzala(k, konu(dugum, sensor), veri, imza.sayac() if sayac is None else sayac)


def yuk(dugum, sensor, deger):
    """Firmware'deki gibi boşluksuz, imzalı JSON."""
    return _imzali(dugum, sensor, {"dugum": dugum, "sensor": sensor, "deger": deger,
                                   "zaman": int(time.time())})


def durum_yuku(dugum, durum, zaman, lwt=None):
    veri = {"dugum": dugum, "durum": durum, "zaman": zaman}
    if lwt is not None:
        veri["lwt"] = lwt
    return _imzali(dugum, "durum", veri)


def istemci(dugum, parola, lwt=True):
    import paho.mqtt.client as mqtt
    from app import imza
    c = mqtt.Client(client_id=f"esp32-{dugum}", protocol=mqtt.MQTTv311,
                    callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    c.username_pw_set(KULLANICI, parola)
    c.kampus_lwt = None
    if lwt:
        c.kampus_lwt = imza.sayac()
        c.will_set(konu(dugum, "durum"), _imzali(dugum, "durum", {
            "dugum": dugum, "durum": "offline", "zaman": 0}, c.kampus_lwt), qos=1)
    c.connect(HOST, MQTT_PORT, keepalive=60)
    c.loop_start()
    return c


# ---------------- Sanal düğümler (ayrı süreçler) ----------------

def uretici(adlar, aralik, alarm_orani, parola, tohum, hazir, basla, dur, kapat, kuyruk):
    """Bir süreçte birden çok düğüm; her düğümün kendi MQTT bağlantısı ve LWT'si var."""
    kismadan_muaf(os.getpid())
    rnd = random.Random(tohum)
    sayac = {"puback": 0, "kopma": 0}
    kilit = threading.Lock()
    istemciler = {}

    def onaylandi(c, u, mid, rc, ozellik):
        with kilit:
            sayac["puback"] += 1

    def koptu(c, u, bayrak, rc, ozellik):
        if rc != 0:
            sayac["kopma"] += 1

    for ad in adlar:
        c = istemci(ad, parola)
        c.on_publish, c.on_disconnect = onaylandi, koptu
        c.publish(konu(ad, "durum"), durum_yuku(ad, "online", int(time.time()), c.kampus_lwt),
                  qos=1)
        istemciler[ad] = c
        time.sleep(0.02)
    time.sleep(1)
    with kilit:
        sayac["puback"] = 0  # online PUBACK'leri sayılmaz
    hazir.release()
    basla.wait()

    # Kartlar birbirinden bağımsız: her düğüm aralık içinde rastgele bir anda başlar
    t0 = time.perf_counter()
    sira = [(t0 + rnd.uniform(0, aralik), ad) for ad in adlar]
    heapq.heapify(sira)
    tur, gonderilen, gecikme_en_cok = dict.fromkeys(adlar, 0), 0, 0.0
    while not dur.is_set():
        hedef, ad = sira[0]
        bekle = hedef - time.perf_counter()
        if bekle > 0:
            dur.wait(min(bekle, 0.2))
            if bekle > 0.2:
                continue
        gecikme_en_cok = max(gecikme_en_cok, time.perf_counter() - hedef)
        tur[ad] += 1
        # duman 300-1299 arası sıra numarasıdır (eşiğin altında): yinelenen kayıt ayırt edilir
        duman, hareket, alev = 300 + tur[ad] % 1000, 0, 0
        if alarm_orani and rnd.random() < alarm_orani:
            duman = rnd.randint(1900, 3000)
        if alarm_orani and rnd.random() < alarm_orani:
            hareket = 1
        if alarm_orani and rnd.random() < alarm_orani / 4:
            alev = 1
        c = istemciler[ad]
        for sensor, deger in (("duman", duman), ("hareket", hareket), ("alev", alev)):
            c.publish(konu(ad, sensor), yuk(ad, sensor, deger), qos=1)
        gonderilen += 3
        heapq.heapreplace(sira, (hedef + aralik, ad))
    sure = time.perf_counter() - t0
    bitis = time.perf_counter() + 20
    while time.perf_counter() < bitis and sayac["puback"] < gonderilen:
        time.sleep(0.05)
    kuyruk.put({"gonderilen": gonderilen, "puback": sayac["puback"], "kopma": sayac["kopma"],
                "sure": sure, "uretici_gecikme_ms": gecikme_en_cok * 1000})
    kapat.wait()
    for ad, c in istemciler.items():
        c.disconnect()
        c.loop_stop()


# ---------------- Gecikme sondaları (ayrı süreç) ----------------

def sonda(parola, token, hazir, basla, dur, kapat, kuyruk):
    """hareket=1 yayını → WebSocket olayı. Yayın ve alma aynı süreçte, perf_counter ile."""
    from websockets.sync.client import connect
    kismadan_muaf(os.getpid())
    adlar = [f"yuk_s{i:03d}" for i in range(1, SONDA_SAYISI + 1)]
    c = istemci("yuk_sonda", parola, lwt=False)
    sayac = {"puback": 0}

    def onaylandi(*_):
        sayac["puback"] += 1

    c.on_publish = onaylandi
    bekleyen, sonuc, ws_olay, kilit = {}, [], [0], threading.Lock()
    ws = connect(f"ws://{HOST}:{API_PORT}/ws", max_queue=None,
                 additional_headers={"Authorization": f"Bearer {token}"})

    def al():
        try:
            for ham in ws:
                t = time.perf_counter()
                v = json.loads(ham).get("veri", {})
                ws_olay[0] += 1
                if v.get("sensor") == "hareket":
                    with kilit:
                        t0 = bekleyen.pop((v.get("dugum"), v.get("zaman")), None)
                    if t0 is not None:
                        sonuc.append((t0, (t - t0) * 1000))
        except Exception:
            pass  # bağlantı kapatıldı

    threading.Thread(target=al, daemon=True).start()
    hazir.release()
    basla.wait()
    bas = time.perf_counter()
    i = gonderilen = 0
    while not dur.is_set():
        hedef = bas + i / SONDA_HIZI
        bekle = hedef - time.perf_counter()
        if bekle > 0 and dur.wait(bekle):
            break
        ad = adlar[i % SONDA_SAYISI]
        # Yarım tur önceki sondayı 0'a çek: sonraki turda yeniden 0 → 1 olsun
        if i >= SONDA_SAYISI // 2:
            onceki = adlar[(i - SONDA_SAYISI // 2) % SONDA_SAYISI]
            c.publish(konu(onceki, "hareket"), yuk(onceki, "hareket", 0), qos=1)
            gonderilen += 1
            time.sleep(0.1)  # iki yayın birbirinin kuyruğuna girmesin
        mesaj = yuk(ad, "hareket", 1)
        anahtar = (ad, json.loads(mesaj)["zaman"])
        t0 = time.perf_counter()
        with kilit:
            bekleyen[anahtar] = t0
        c.publish(konu(ad, "hareket"), mesaj, qos=1)
        gonderilen += 1
        i += 1
    bitis = time.perf_counter() + 20
    while time.perf_counter() < bitis and sayac["puback"] < gonderilen:
        time.sleep(0.05)
    kuyruk.put({"sonda_gonderilen": gonderilen, "sonda_puback": sayac["puback"]})
    kapat.wait()
    with kilit:
        kayip = [t0 - bas for t0 in bekleyen.values()]
    kuyruk.put({"ornekler": [(t0 - bas, ms) for t0, ms in sonuc], "yanitsiz": kayip,
                "ws_olay": ws_olay[0]})
    c.disconnect()
    c.loop_stop()
    ws.close()


# ---------------- Kaynak ölçümü ----------------

class KaynakIzleyici(threading.Thread):
    """Süreç ağacının CPU (%, 100 = bir mantıksal çekirdek) ve RAM (MB) değerleri, 1 sn'de bir."""

    def __init__(self, surecler):
        super().__init__(daemon=True)
        import psutil
        self.dur_, self.ornek = threading.Event(), []
        self.agac = {}
        for ad, pid in surecler.items():  # Windows venv python.exe asıl süreci çocuk açar
            p = psutil.Process(pid)
            self.agac[ad] = [p, *p.children(recursive=True)]
            for s in self.agac[ad]:
                s.cpu_percent(None)
        psutil.cpu_percent(None)
        self.ps = psutil

    def run(self):
        bas = time.perf_counter()
        while not self.dur_.wait(1.0):
            satir = {"t": time.perf_counter() - bas, "sistem_cpu": self.ps.cpu_percent(None)}
            for ad, agac in self.agac.items():
                satir[f"{ad}_cpu"] = sum(s.cpu_percent(None) for s in agac)
                satir[f"{ad}_ram"] = sum(s.memory_info().rss for s in agac) / 1024 ** 2
            self.ornek.append(satir)

    def bitir(self):
        self.dur_.set()
        self.join()
        return self.ornek


# ---------------- Yalıtılmış ortam ----------------

def kismadan_muaf(pid):
    """
    Windows'un arka plan güç kısmasını (EcoQoS) yalnızca bu süreç için kapatır. Ekran
    kapanınca/pencere arkada kalınca aynı yükte CPU süresi iki katına çıkabiliyor.
    """
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes as w

    class Durum(ctypes.Structure):
        _fields_ = [("surum", w.ULONG), ("maske", w.ULONG), ("deger", w.ULONG)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = w.HANDLE
    k.SetProcessInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    h = k.OpenProcess(0x0200, False, pid)  # PROCESS_SET_INFORMATION
    durum = Durum(1, 1, 0)  # EXECUTION_SPEED denetlenir, kısma kapalı
    tamam = k.SetProcessInformation(h, 4, ctypes.byref(durum), ctypes.sizeof(durum))
    k.CloseHandle(w.HANDLE(h))
    if not tamam:
        raise RuntimeError(f"güç kısması kapatılamadı (hata {ctypes.get_last_error()})")


def port_bekle(port, sure=20):
    bitis = time.time() + sure
    while time.time() < bitis:
        try:
            socket.create_connection((HOST, port), 1).close()
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"port {port} açılmadı")


def gercek_db():
    from app import config
    yol = config.VERITABANI_YOLU
    return yol if os.path.isabs(yol) else os.path.join(BACKEND_DIZINI, yol)


class Ortam:
    """Geçici broker + backend + veritabanı kopyası (bağlam yöneticisi)."""

    def __enter__(self):
        for port in (MQTT_PORT, API_PORT):
            with socket.socket() as s:
                if s.connect_ex((HOST, port)) == 0:
                    raise RuntimeError(f"port {port} kullanımda")
        self.dizin = tempfile.mkdtemp(prefix="yuk_testi_")
        self.surecler, self.dosyalar = [], []
        try:
            self._ac()
        except BaseException:
            self.__exit__()
            raise
        return self

    def _ac(self):
        d = self.dizin
        self.parola = secrets.token_urlsafe(16)
        subprocess.run([os.path.join(MOSQUITTO_DIZINI, "mosquitto_passwd.exe"), "-b", "-c",
                        os.path.join(d, "passwd"), KULLANICI, self.parola],
                       check=True, capture_output=True)
        with open(os.path.join(d, "mosquitto.conf"), "w", encoding="utf-8") as f:
            f.write(f"listener {MQTT_PORT} {HOST}\nallow_anonymous false\n"
                    f"password_file {os.path.join(d, 'passwd')}\npersistence true\n"
                    f"persistence_location {d}{os.sep}\n"
                    f"log_dest file {os.path.join(d, 'mosquitto.log')}\n"
                    "log_type error\nlog_type warning\nlog_type notice\nlog_type information\n")
        self.db = os.path.join(d, "kopya.db")
        kaynak = sqlite3.connect(f"file:{gercek_db()}?mode=ro", uri=True)
        hedef = sqlite3.connect(self.db)
        kaynak.backup(hedef)
        hedef.execute("INSERT OR REPLACE INTO ayarlar VALUES ('guvenlik_modu', 'mesai_disi')")
        hedef.commit()
        hedef.close()
        kaynak.close()

        # load_dotenv var olan ortam değişkenini ezmez: bunlar .env'den önceliklidir
        self.ortam = {**os.environ, "MQTT_HOST": HOST, "MQTT_PORT": str(MQTT_PORT),
                      "MQTT_KULLANICI": KULLANICI, "MQTT_PAROLA": self.parola, "MQTT_CA": "",
                      "VERITABANI_YOLU": self.db, "BILDIRIM_AKTIF": "false",
                      "SMTP_KULLANICI": "", "SMTP_PAROLA": "", "PYTHONIOENCODING": "utf-8",
                      "JWT_GIZLI_ANAHTAR": secrets.token_urlsafe(48),
                      "IMZA_ANA_ANAHTAR": IMZA_ANA, "IMZA_ZORUNLU": "true"}
        denetim = subprocess.run(
            [sys.executable, "-c", "from app import config as c; import sys; "
             "sys.exit(0 if not c.BILDIRIM_AKTIF and not c.SMTP_PAROLA else 3)"],
            cwd=BACKEND_DIZINI, env=self.ortam, capture_output=True)
        if denetim.returncode != 0:
            raise RuntimeError("e-posta bildirimi kapatılamadı, test başlatılmadı")

        self.mosquitto = self._baslat("mosquitto.txt", [
            os.path.join(MOSQUITTO_DIZINI, "mosquitto.exe"), "-c",
            os.path.join(d, "mosquitto.conf")], d)
        port_bekle(MQTT_PORT)
        self.backend = self._baslat("backend.txt", [
            sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST,
            "--port", str(API_PORT)], BACKEND_DIZINI)
        port_bekle(API_PORT)
        bitis = time.time() + 15
        while True:
            with urllib.request.urlopen(f"http://{HOST}:{API_PORT}/api/saglik", timeout=5) as r:
                if json.load(r)["mqtt"] == "bagli":
                    break
            if time.time() > bitis:
                raise RuntimeError("backend broker'a bağlanamadı")
            time.sleep(0.3)
        self.token = self._giris()
        import psutil
        for p in self.surecler:
            for s in (psutil.Process(p.pid), *psutil.Process(p.pid).children(recursive=True)):
                kismadan_muaf(s.pid)

    def _baslat(self, log, komut, cwd):
        f = open(os.path.join(self.dizin, log), "w", encoding="utf-8")
        self.dosyalar.append(f)
        p = subprocess.Popen(komut, cwd=cwd, env=self.ortam, stdout=f, stderr=subprocess.STDOUT)
        self.surecler.append(p)
        return p

    def _giris(self):
        from app import config, veritabani
        parola, onceki = secrets.token_urlsafe(18), config.VERITABANI_YOLU
        config.VERITABANI_YOLU = self.db  # kullanıcı yalnızca kopyaya eklenir
        try:
            veritabani.kullanici_ekle("yuk_operator", "Yük Testi", "operator", parola)
        finally:
            config.VERITABANI_YOLU = onceki
        istek = urllib.request.Request(
            f"http://{HOST}:{API_PORT}/api/giris", method="POST",
            data=json.dumps({"kullanici_adi": "yuk_operator", "parola": parola,
                             "token_iste": True}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=10) as r:
            return json.load(r)["token"]

    def log_say(self, metin):
        with open(os.path.join(self.dizin, "backend.txt"), encoding="utf-8", errors="replace") as f:
            return sum(metin in s for s in f)

    def __exit__(self, *_):
        import psutil
        for p in reversed(self.surecler):
            try:
                agac = [*psutil.Process(p.pid).children(recursive=True), psutil.Process(p.pid)]
                for s in agac:
                    s.kill()
                psutil.wait_procs(agac, timeout=10)
            except psutil.NoSuchProcess:
                pass
        for f in self.dosyalar:
            f.close()
        shutil.rmtree(self.dizin, ignore_errors=True)
        if os.path.exists(self.dizin):
            print(f"UYARI: geçici klasör silinemedi: {self.dizin}")


# ---------------- Senaryo ----------------

def yuzdelik(degerler, p):
    """En yakın sıra yöntemi (olcum.py ile aynı)."""
    s = sorted(degerler)
    return s[max(0, math.ceil(p * len(s) / 100) - 1)] if s else None


def db_say(yol):
    conn = sqlite3.connect(f"file:{yol}?mode=ro", uri=True, timeout=10)
    try:
        return conn.execute("SELECT COUNT(*) FROM sensor_gecmis WHERE dugum LIKE 'yuk\\_%' "
                            "ESCAPE '\\' AND sensor != 'durum'").fetchone()[0]
    finally:
        conn.close()


def dusen_dinle(parola):
    """Mosquitto'nun $SYS düşen mesaj sayacı (istemci kuyruğu dolunca artar)."""
    c = istemci("yuk_sys", parola, lwt=False)
    son = {"dusen": None}

    def geldi(_, __, m):
        son["dusen"] = int(m.payload)

    c.on_message = geldi
    c.subscribe("$SYS/broker/publish/messages/dropped", 0)
    return c, son


def calistir(grup, n, aralik, sure, tekrar, alarm_orani=0.0):
    with Ortam() as o:
        hazir, basla = mp.Semaphore(0), mp.Event()
        dur, kapat, kuyruk, kuyruk_s = mp.Event(), mp.Event(), mp.Queue(), mp.Queue()
        adlar = [f"yuk_{i:03d}" for i in range(1, n + 1)]
        parcalar = [adlar[i:i + DUGUM_BASINA_SUREC] for i in range(0, n, DUGUM_BASINA_SUREC)]
        isler = [mp.Process(target=uretici, daemon=True, args=(
            p, aralik, alarm_orani, o.parola, f"{grup}-{n}-{aralik}-{tekrar}-{i}", hazir, basla, dur, kapat,
            kuyruk)) for i, p in enumerate(parcalar)]
        isler.append(mp.Process(target=sonda, daemon=True, args=(
            o.parola, o.token, hazir, basla, dur, kapat, kuyruk_s)))
        sys_c, dusen = dusen_dinle(o.parola)
        try:
            for p in isler:
                p.start()
            for _ in isler:
                if not hazir.acquire(timeout=60):
                    raise RuntimeError("üretici süreçler başlamadı")
            time.sleep(3)  # online mesajları işlensin
            izleyici = KaynakIzleyici({"backend": o.backend.pid, "mosquitto": o.mosquitto.pid})
            basla.set()
            izleyici.start()
            time.sleep(ISINMA_SN + sure)
            dur.set()
            kaynak = izleyici.bitir()
            t_dur = time.perf_counter()
            birikmis_db = db_say(o.db)
            ur = [kuyruk.get(timeout=60) for _ in parcalar]
            so = kuyruk_s.get(timeout=60)
            gonderilen = sum(u["gonderilen"] for u in ur) + so["sonda_gonderilen"]
            # Kuyruk boşalana kadar bekle (sayı gönderilene ulaşsın ya da 10 sn değişmesin)
            alinan, degisim = db_say(o.db), time.perf_counter()
            while alinan < gonderilen and time.perf_counter() - t_dur < BOSALMA_SN:
                time.sleep(0.25)
                yeni = db_say(o.db)
                if yeni != alinan:
                    alinan, degisim = yeni, time.perf_counter()
                elif time.perf_counter() - degisim > 10:
                    break
            bosalma = degisim - t_dur
            time.sleep(11)  # $SYS sayacı 10 sn'de bir yayınlanır
            kapat.set()
            so.update(kuyruk_s.get(timeout=60))
        finally:
            kapat.set()
            for p in isler:
                p.join(15)
                if p.is_alive():
                    p.kill()
            sys_c.disconnect()
            sys_c.loop_stop()
        # yinelenen (QoS 1 tekrar teslim): aynı düğümün aynı sıra numaralı duman kaydı
        conn = sqlite3.connect(o.db)
        yinelenen = 0 if max(u["sure"] for u in ur) / aralik > 999 else conn.execute(
            "SELECT COALESCE(SUM(k - 1), 0) FROM (SELECT COUNT(*) k FROM sensor_gecmis "
            "WHERE dugum LIKE 'yuk\\_%' ESCAPE '\\' AND sensor = 'duman' AND deger < 1300 "
            "GROUP BY dugum, deger)").fetchone()[0]
        olay = conn.execute("SELECT COUNT(*) FROM olaylar WHERE dugum LIKE 'yuk\\_%' "
                            "ESCAPE '\\' AND sensor != 'durum'").fetchone()[0]
        conn.close()
        db_hata = o.log_say("[DB]")

    gec = [ms for t, ms in so["ornekler"] if t >= ISINMA_SN]
    yanitsiz = sum(t >= ISINMA_SN for t in so["yanitsiz"])
    kay = [k for k in kaynak if k["t"] >= ISINMA_SN]
    toplam_sure = ISINMA_SN + sure
    r = {
        "grup": grup, "dugum": n, "aralik_sn": aralik, "alarm_orani": alarm_orani, "tekrar": tekrar,
        "olcum_sn": sure,
        "hedef_msj_sn": round(n * 3 / aralik, 1),
        "gerceklesen_msj_sn": round(gonderilen / toplam_sure, 1),
        "gecikme_n": len(gec), "yanitsiz_sonda": yanitsiz,
        "ortalama_ms": statistics.fmean(gec) if gec else None,
        "medyan_ms": statistics.median(gec) if gec else None,
        "p95_ms": yuzdelik(gec, 95), "p99_ms": yuzdelik(gec, 99), "max_ms": max(gec, default=None),
        "gonderilen": gonderilen,
        "puback": sum(u["puback"] for u in ur) + so["sonda_puback"],
        "alinan": alinan, "kayip": gonderilen - alinan,
        "kayip_yuzde": 100 * (gonderilen - alinan) / gonderilen,
        "yinelenen_duman": yinelenen, "broker_dusen": dusen["dusen"],
        "bitiste_bekleyen": gonderilen - birikmis_db, "bosalma_sn": bosalma,
        "olay": olay, "ws_olay": so["ws_olay"], "db_hata": db_hata,
        "dugum_kopma": sum(u["kopma"] for u in ur),
        "uretici_gecikme_max_ms": max(u["uretici_gecikme_ms"] for u in ur),
        "islenen_msj_sn": birikmis_db / toplam_sure,
    }
    for ad in ("backend_cpu", "mosquitto_cpu", "sistem_cpu", "backend_ram", "mosquitto_ram"):
        r[f"{ad}_ort"] = statistics.fmean(k[ad] for k in kay)
        r[f"{ad}_max"] = max(k[ad] for k in kay)
    r = {k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()}
    print(f"{grup:6} N={n:3} aralık={aralik:<4} #{tekrar}: {r['gerceklesen_msj_sn']} msj/sn | "
          f"medyan {r['medyan_ms']} p95 {r['p95_ms']} p99 {r['p99_ms']} ms (n={len(gec)}, yanıtsız {yanitsiz}) | "
          f"{alinan}/{gonderilen} kayıp %{r['kayip_yuzde']} bekleyen {r['bitiste_bekleyen']} "
          f"boşalma {r['bosalma_sn']} sn düşen {r['broker_dusen']} | backend CPU {r['backend_cpu_ort']} RAM "
          f"{r['backend_ram_ort']} | mosq CPU {r['mosquitto_cpu_ort']} RAM {r['mosquitto_ram_ort']} | "
          f"olay {olay} db_hata {db_hata}", flush=True)
    kimlik = {k: r[k] for k in ("grup", "dugum", "aralik_sn", "tekrar")}
    return (r, [{**kimlik, "t_sn": round(t, 3), "gecikme_ms": round(ms, 3),
                 "isinma": int(t < ISINMA_SN)} for t, ms in so["ornekler"]],
            [{**kimlik, **{k: round(v, 2) for k, v in s.items()}} for s in kaynak])


def csv_yaz(yol, satirlar):
    if not satirlar:
        return
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0]))
        w.writeheader()
        w.writerows(satirlar)


def csv_oku(yol):
    def cevir(v):
        try:
            return float(v)
        except ValueError:
            return v or None
    with open(yol, encoding="utf-8-sig") as f:
        return [{k: cevir(v) for k, v in s.items()} for s in csv.DictReader(f)]


# ---------------- Grafikler ----------------

def grupla(satirlar, anahtar, alan):
    """{anahtar: (tekrarların medyanı, en küçük, en büyük)}"""
    d = {}
    for s in satirlar:
        if s[alan] is not None:
            d.setdefault(s[anahtar], []).append(s[alan])
    return {k: (statistics.median(v), min(v), max(v)) for k, v in sorted(d.items())}


def grafikler(cikti):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, NullLocator

    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": 0.3, "figure.dpi": 100,
                         "savefig.dpi": 300, "savefig.bbox": "tight"})
    MAVI, TURUNCU, GRI = "#2a78d6", "#eb6834", "#52514e"
    tum = csv_oku(os.path.join(cikti, "yuk_ozet.csv"))
    olcek = [s for s in tum if s["grup"] == "olcek"]
    stres = [s for s in tum if s["grup"] == "stres"]
    tr = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))

    def ciz(ax, veri, anahtar, alan, renk, bicim, etiket):
        g = grupla(veri, anahtar, alan)
        x, y = list(g), [v[0] for v in g.values()]
        hata = [[v[0] - v[1] for v in g.values()], [v[2] - v[0] for v in g.values()]]
        ax.errorbar(x, y, yerr=hata, fmt=bicim, color=renk, label=etiket, capsize=4, lw=2, ms=7)

    def x_dugum(ax):
        ax.set_xticks(sorted({s["dugum"] for s in olcek}))
        ax.set_xlabel("Düğüm sayısı (3 sn'de bir yayın)")
        ax.xaxis.set_major_formatter(tr)

    if olcek:
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        ciz(ax, olcek, "dugum", "medyan_ms", MAVI, "o-", "Medyan")
        ciz(ax, olcek, "dugum", "p95_ms", TURUNCU, "s--", "p95")
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(tr)
        x_dugum(ax)
        ax.set_ylabel("Uçtan uca gecikme (ms, logaritmik)")
        ax.set_title("Düğüm sayısına göre uçtan uca gecikme\n"
                     "(3 tekrarın medyanı; çubuklar en düşük–en yüksek)", fontsize=12)
        ax.legend(frameon=False)
        fig.savefig(os.path.join(cikti, "yuk_gecikme.png"))
        plt.close(fig)

        fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.4))
        for ax, tur, eksen in ((a, "cpu", "CPU kullanımı (%, 100 = bir çekirdek)"),
                               (b, "ram", "Bellek (MB)")):
            ciz(ax, olcek, "dugum", f"backend_{tur}_ort", MAVI, "o-", "Backend (FastAPI)")
            ciz(ax, olcek, "dugum", f"mosquitto_{tur}_ort", TURUNCU, "s--", "Mosquitto")
            x_dugum(ax)
            ax.set_ylabel(eksen)
            ax.set_ylim(bottom=0)
            ax.yaxis.set_major_formatter(tr)
            ax.legend(frameon=False)
        fig.suptitle("Düğüm sayısına göre kaynak kullanımı (3 tekrarın medyanı; "
                     "çubuklar en düşük–en yüksek)")
        fig.tight_layout()
        fig.savefig(os.path.join(cikti, "yuk_kaynak.png"))
        plt.close(fig)

    if stres:
        fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.4))
        ciz(a, stres, "hedef_msj_sn", "medyan_ms", MAVI, "o-", "Medyan")
        ciz(a, stres, "hedef_msj_sn", "p95_ms", TURUNCU, "s--", "p95")
        a.axhline(ZORLANMA_P95_MS, color=GRI, ls=":", label="Zorlanma ölçütü (p95 = 1 sn)")
        a.set_yscale("log")
        a.set_ylabel("Uçtan uca gecikme (ms, logaritmik)")
        ciz(b, stres, "hedef_msj_sn", "islenen_msj_sn", MAVI, "o-", "Backend'in işlediği")
        ciz(b, stres, "hedef_msj_sn", "gerceklesen_msj_sn", TURUNCU, "s--", "Gönderilen")
        b.set_ylim(bottom=0)
        b.set_ylabel("Mesaj hızı (mesaj/sn)")
        for ax in (a, b):
            ax.set_xscale("log")
            ax.set_xticks(sorted({s["hedef_msj_sn"] for s in stres}))
            ax.xaxis.set_minor_locator(NullLocator())
            ax.xaxis.set_major_formatter(tr)
            ax.yaxis.set_major_formatter(tr)
            ax.set_xlabel(f"Yük (mesaj/sn, {STRES_DUGUM} düğüm)")
            ax.tick_params(axis="x", labelrotation=45)
            ax.legend(frameon=False)
        fig.suptitle("Stres: yayın aralığı düşürülürken gecikme ve işleme hızı "
                     "(2 tekrar; çubuklar en düşük–en yüksek)")
        fig.tight_layout()
        fig.savefig(os.path.join(cikti, "yuk_stres.png"))
        plt.close(fig)
    print(f"Grafikler: {cikti}")


# ---------------- Ana akış ----------------

def gercek_db_denetle():
    """Gerçek veritabanında yuk_ kaydı kalmadığını denetler; varsa siler."""
    with sqlite3.connect(gercek_db()) as conn:
        n = 0
        for t in ("olaylar", "sensor_gecmis"):
            say = conn.execute(f"SELECT COUNT(*) FROM {t} WHERE dugum LIKE 'yuk\\_%' "
                               "ESCAPE '\\'").fetchone()[0]
            if say:
                if t == "olaylar":
                    conn.execute("DELETE FROM olay_adimlari WHERE olay_id IN (SELECT id FROM olaylar "
                                 "WHERE dugum LIKE 'yuk\\_%' ESCAPE '\\')")
                conn.execute(f"DELETE FROM {t} WHERE dugum LIKE 'yuk\\_%' ESCAPE '\\'")
            n += say
    print(f"Gerçek veritabanında bulunan yuk_ kaydı: {n}" + (" (silindi)" if n else ""))


def plan(secim, tekrar):
    for t in range(1, tekrar + 1):
        if secim in ("tam", "olcek"):
            for n in (10, 50, 100, 200):
                yield ("olcek", n, 3.0, t, 0.0)
        if secim in ("tam", "alarm"):
            yield ("alarm", ALARM_DUGUM, 3.0, t, ALARM_ORANI)
        # Stres turları araya serpilir: makinenin durumu kayarsa tek gruba yüklenmesin
        if secim in ("tam", "stres") and t <= STRES_TEKRAR:
            for a in STRES_ARALIK:
                yield ("stres", STRES_DUGUM, a, t, 0.0)


def main():
    ap = argparse.ArgumentParser(description="Yük testi (T19, yalıtılmış ortam)")
    ap.add_argument("--plan", choices=("tam", "olcek", "alarm", "stres"), default="tam")
    ap.add_argument("--sure", type=int, default=120, help="ölçüm süresi (sn, ısınma hariç)")
    ap.add_argument("--tekrar", type=int, default=3, help="ölçek/alarm senaryolarının tekrarı")
    ap.add_argument("--cikti", default=CIKTI)
    ap.add_argument("--grafik", action="store_true", help="yalnızca grafikleri çiz")
    arg = ap.parse_args()
    os.makedirs(arg.cikti, exist_ok=True)
    if arg.grafik:
        grafikler(arg.cikti)
        return

    sys.path.insert(0, BACKEND_DIZINI)
    if sys.platform == "win32":  # test sürerken bilgisayar uykuya geçmesin
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    ozet, ham, kaynak = [], [], []
    try:
        for grup, n, aralik, t, alarm in plan(arg.plan, arg.tekrar):
            r, g, k = calistir(grup, n, aralik, arg.sure, t, alarm)
            ozet.append(r)
            ham += g
            kaynak += k
            # Her senaryodan sonra yaz: yarıda kesilirse ölçülenler kaybolmasın
            csv_yaz(os.path.join(arg.cikti, "yuk_ozet.csv"), ozet)
            csv_yaz(os.path.join(arg.cikti, "yuk_gecikme_ham.csv"), ham)
            csv_yaz(os.path.join(arg.cikti, "yuk_kaynak_ham.csv"), kaynak)
    finally:
        gercek_db_denetle()
    try:
        grafikler(arg.cikti)
    except ModuleNotFoundError as e:
        print(f"Grafik çizilemedi ({e}); matplotlib kurulu bir Python ile: "
              "python scripts/yuk_testi.py --grafik")


if __name__ == "__main__":
    main()
