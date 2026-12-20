"""
Ağ Tanıklığı ölçüm aracı (firmware 1.5.0, docs/SOZLESMELER.md §4.4).

Gerçek kartın .../rf (Wi-Fi CSI hareket skoru) ve .../hareket (PIR) mesajlarını PASİF olarak
dinler: hiçbir şey yayınlamaz, kartın imza sayacına dokunmaz. Kararlar backend'in saf
fonksiyonlarıyla (app/tanik.py) yeniden üretilir, yani panelin vereceği kararın aynısıdır.

DENEY BİRİMİ = BİR DENEME (paket ya da saniye değil). Her deneme tek bir senaryonun bir kez
yapılmasıdır (varsayılan 20 sn + 5 sn kuyruk) ve tek bir çıktı alır:
  rf_uyusmazligi > pir_uyusmazligi > dogrulandi > tanik_zayif > kanit_yok (öncelik sırası)

Senaryolar (her biri için hedef 50 deneme, test oturumunda):
  yuruyus            PIR'ın ve kart–telefon hattının önünden normal yürüyüş   → beklenen: dogrulandi
  yavas              aynı yolda çok yavaş, küçük adımlarla                     → beklenen: dogrulandi
  cam                PIR önünde cam/şeffaf kavanoz, arkasında yürüyüş (körleme) → beklenen: rf_uyusmazligi (SALDIRI)
  bos                oda boş, kimse hareket etmiyor                            → beklenen: kanit_yok
  pir_disi_rf_yolu   PIR'ın görmediği ama kart–telefon hattını kesen yol       → beklenen: rf_uyusmazligi (zararsız: kapsama farkı)
  rf_disi_pir_alani  PIR'ın gördüğü ama hattan uzak köşe, kısa hareket         → beklenen: pir_uyusmazligi (zararsız: kapsama farkı)
  simule_hayalet     YAZILIM DOĞRULAMASI (sentetik, kayıt yok): kaydedilmiş boş oda RF'sine
                     yapay PIR kenarı eklenir → beklenen pir_uyusmazligi. Gerçek saldırı değildir,
                     raporda ayrı tabloda verilir.

Oturumlar ve sabit eşikler:
  1) Kalibrasyon oturumu: `--oturum kalibrasyon` ile her senaryodan birkaç deneme.
  2) `--esikleri-sabitle`: kalibrasyon denemelerinden eşikler hesaplanıp results/tanik_esikler.json'a
     yazılır (özet karması ile). Test oturumu başladıktan sonra yeniden sabitleme reddedilir.
  3) Test oturumu: `--oturum test` (varsayılan). Kararlar YALNIZCA dosyadaki sabit eşiklerle üretilir;
     her deneme eşik karmasını kaydeder, rapor tümünün aynı olduğunu denetler.

Çalıştırma (backend venv'i, proje kökünden; broker + backend açık, kart 1.5.0+, kalibrasyon bitti
ve 1.5.1'de kayıtlı kalibrasyon "uygun"):
    python scripts/tanik_deneme.py --oturum kalibrasyon --senaryo yuruyus
    python scripts/tanik_deneme.py --esikleri-sabitle
    python scripts/tanik_deneme.py --senaryo cam --not "kavanoz, 1 m"
    python scripts/tanik_deneme.py --senaryo yuruyus --tekrar 10        # 10 deneme arka arkaya
    python scripts/tanik_deneme.py --bos-izleme 60                     # 60 dk boş oda
    python scripts/tanik_deneme.py --rapor                             # yalnızca raporu üret
Rapor: results/tanik_olcum.md · ham: results/tanik_ham.csv, results/tanik_denemeler.csv,
results/tanik_bos_izleme.csv · eşikler: results/tanik_esikler.json

Not: mesaj imzaları burada denetlenmez (backend denetler); bu betik yalnızca gözlemcidir.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import statistics
import sys
import threading
import time
from collections import OrderedDict
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "backend"))
from app import config, tanik  # noqa: E402

SENARYOLAR = ("yuruyus", "yavas", "cam", "bos", "pir_disi_rf_yolu", "rf_disi_pir_alani")
SENARYO_AD = {
    "yuruyus": "Normal yürüyüş", "yavas": "Yavaş yürüyüş", "cam": "Cam/kavanoz körleme",
    "bos": "Boş oda", "pir_disi_rf_yolu": "PIR dışı RF yolu", "rf_disi_pir_alani": "RF dışı PIR alanı",
}
BEKLENEN = {"yuruyus": "dogrulandi", "yavas": "dogrulandi", "cam": "rf_uyusmazligi",
            "bos": "kanit_yok", "pir_disi_rf_yolu": "rf_uyusmazligi",
            "rf_disi_pir_alani": "pir_uyusmazligi"}
SALDIRI = {"cam"}                                   # fiziksel saldırı vekili (körleme)
UYUSMAZLIK = ("rf_uyusmazligi", "pir_uyusmazligi")
CIKTILAR = ("rf_uyusmazligi", "pir_uyusmazligi", "dogrulandi", "tanik_zayif", "kanit_yok")
HEDEF = 50
KUYRUK_SN = 5.0    # pencere (3) + gecikme (1.5) kapansın
ON_KAYIT_SN = 8.0  # BAŞLA'dan önceki bağlam (t < 0): karar penceresi kenardan tur + pencere (6 sn)
                   # geriye bakar; bu veri olmazsa yeniden oynatma sahte "örnek az" üretir.
                   # Ön kayıt yalnızca durumu besler; çıktıya yalnızca t ≥ 0 kararları girer.

SONUC = os.path.join(KOK, "results")
HAM = os.path.join(SONUC, "tanik_ham.csv")
DENEMELER = os.path.join(SONUC, "tanik_denemeler.csv")
BOS_IZLEME = os.path.join(SONUC, "tanik_bos_izleme.csv")
ESIKLER = os.path.join(SONUC, "tanik_esikler.json")
RAPOR = os.path.join(SONUC, "tanik_olcum.md")
HAM_KOLON = ["deneme", "t", "varis_ms", "konu", "skor", "esik", "rf_hareket", "kalibrasyon",
             "kalibrasyon_id", "yontem", "paket", "gecerli_ornek", "beklenen_ornek", "rssi_medyan",
             "pencere_ms", "hesap_us", "zaman_ms", "pir"]
DENEME_KOLON = ["deneme", "oturum", "senaryo", "dugum", "baslangic", "sure", "esik_karma", "not"]


# ---------------- Eşik dosyası ----------------

def karma(ayar):
    return hashlib.sha256(json.dumps(ayar, sort_keys=True).encode()).hexdigest()[:12]


def esikleri_oku():
    if not os.path.exists(ESIKLER):
        return None
    with open(ESIKLER, encoding="utf-8") as f:
        return json.load(f)


# ---------------- Kayıt ----------------

def baglan(dugum, kayitlar, kilit):
    import paho.mqtt.client as mqtt
    c = mqtt.Client(client_id=f"tanik-olcum-{os.getpid()}", protocol=mqtt.MQTTv5,
                    callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    c.username_pw_set(config.MQTT_KULLANICI, config.MQTT_PAROLA)
    if config.MQTT_CA:
        c.tls_set(ca_certs=config.MQTT_CA)

    def on_message(_c, _u, msg):
        simdi = time.time()
        try:
            veri = json.loads(msg.payload)
        except ValueError:
            return
        with kilit:
            kayitlar.append((simdi, msg.topic.rsplit("/", 1)[-1], veri))

    def on_connect(cl, _u, _f, rc, _p):
        if rc == 0:
            cl.subscribe([(f"kampus/guvenlik/{dugum}/rf", 1),
                          (f"kampus/guvenlik/{dugum}/hareket", 1)])

    c.on_message = on_message
    c.on_connect = on_connect
    c.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=30)
    c.loop_start()
    return c


def rf_hazir(kayitlar, kilit, bekle=8.0):
    """Kalibre ve kaliteli RF gelene kadar bekler. Dönüş: (durum, son_rf)."""
    bitis = time.time() + bekle
    son = None
    while time.time() < bitis:
        with kilit:
            rf = [v for _, k, v in kayitlar if k == "rf"]
        if rf:
            son = rf[-1]
            # 1.5.1: kayıtlı (NVS) kalibrasyon bu ortamda "uygun" bulunana kadar örnekler geçersiz
            dogrulanmadi = son.get("kal_kaynak") == "kayitli" and son.get("kal_uyum") != "uygun"
            if son.get("kalibrasyon") == "tamam" and not dogrulanmadi:
                return "tamam", son
        time.sleep(0.25)
    if son is not None and son.get("kalibrasyon") == "tamam":
        return f"kayıtlı, uyum {son.get('kal_uyum') or '?'}", son
    return ("yok" if son is None else son.get("kalibrasyon", "?")), son


def satir(deneme, t0, t, konu, v):
    s = {k: "" for k in HAM_KOLON}
    s.update(deneme=deneme, t=f"{t - t0:.3f}", varis_ms=f"{t * 1000:.0f}", konu=konu)
    if konu == "rf":
        for k in ("skor", "esik", "kalibrasyon", "kalibrasyon_id", "yontem", "paket",
                  "gecerli_ornek", "beklenen_ornek", "rssi_medyan", "pencere_ms", "hesap_us",
                  "zaman_ms"):
            s[k] = v.get(k, "")
        s["rf_hareket"] = v.get("hareket", "")
    else:
        s["pir"] = v.get("deger", "")
    return s


def csv_ekle(yol, kolonlar, satirlar):
    yeni = not os.path.exists(yol)
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=kolonlar)
        if yeni:
            w.writeheader()
        w.writerows(satirlar)


def kaydet(dugum, oturum, senaryo, sure, geri_sayim, not_, tekrar, ara):
    esik = esikleri_oku()
    if oturum == "test":
        if esik is None:
            raise SystemExit("Test oturumu sabit eşik ister: önce kalibrasyon oturumu yapıp "
                             "`--esikleri-sabitle` çalıştırın (results/tanik_esikler.json).")
        farkli = {k: (v, tanik.ayar()[k]) for k, v in esik["ayar"].items()
                  if k in tanik.ayar() and tanik.ayar()[k] != v}
        if farkli:
            print("UYARI: backend .env eşikleri sabit eşiklerden farklı; panel farklı karar "
                  "verebilir (rapor sabit eşikleri kullanır). backend/.env'ye ekleyin:")
            for satir_ in env_satirlari(esik["ayar"]):
                print("   ", satir_)
    esik_karma = karma(esik["ayar"]) if (esik and oturum == "test") else "kalibrasyon"
    kayitlar, kilit = [], threading.Lock()
    c = baglan(dugum, kayitlar, kilit)
    try:
        durum, son = rf_hazir(kayitlar, kilit)
        if durum == "yok":
            raise SystemExit(f"{dugum} için .../rf mesajı gelmedi. Kart 1.5.0+ mı, Wi-Fi'ye bağlı mı?"
                             " (Panelde düğüm çevrimiçi ve Tanıklar kartında skor görünmeli.)")
        if durum != "tamam":
            if durum.startswith("kayıtlı"):
                raise SystemExit(f"Kalibrasyon {durum}: kayıtlı kalibrasyon bu ortamda henüz doğrulanmadı."
                                 " Kart-telefon hattında ve PIR alanında ~10 sn hareket olmasın, sonra "
                                 "tekrar çalıştırın. 'uymuyor' ise \"0\" butonuyla yeniden kalibre edin.")
            raise SystemExit(f"Kalibrasyon {durum} (kalan {son.get('kal_kalan', '?')} sn). Bitince "
                             "tekrar çalıştırın; kalibrasyonda kart-telefon hattında ve PIR alanında "
                             "hareket olmamalı, telefon yerinde olmalı.")
        baglanti_t = time.time()
        print(f"RF hazır: skor {son.get('skor')} eşik {son.get('esik')} örnek "
              f"{son.get('gecerli_ornek')}/{son.get('beklenen_ornek')} RSSI {son.get('rssi_medyan')} "
              f"kal {son.get('kalibrasyon_id')} ({son.get('kal_kaynak') or '1.5.0'})")
        for i in range(tekrar):
            print(f"\n[{i + 1}/{tekrar}] {SENARYO_AD[senaryo]} ({oturum}) — {sure:.0f} sn + "
                  f"{KUYRUK_SN:.0f} sn kuyruk")
            for j in range(geri_sayim, 0, -1):
                print(f"  başlıyor {j}...", flush=True)
                time.sleep(1)
            # Ön kayıt: en az ON_KAYIT_SN bağlam olsun (ilk denemede gerekirse bekle)
            time.sleep(max(0.0, baglanti_t + ON_KAYIT_SN - time.time()))
            t0 = time.time()
            with kilit:
                kayitlar[:] = [x for x in kayitlar if x[0] >= t0 - ON_KAYIT_SN]
            print("  BAŞLA", flush=True)
            while time.time() - t0 < sure:
                time.sleep(1)
                kalan = sure - (time.time() - t0)
                if kalan > 0.5 and int(round(kalan)) % 5 == 0:
                    print(f"  {int(round(kalan))} sn", flush=True)
            print(f"  DUR — olduğun yerde kal ({KUYRUK_SN:.0f} sn)", flush=True)
            time.sleep(KUYRUK_SN)
            with kilit:
                alinan = list(kayitlar)
            deneme = datetime.now().strftime("%Y%m%d-%H%M%S")
            csv_ekle(HAM, HAM_KOLON, [satir(deneme, t0, t, k, v) for t, k, v in alinan])
            csv_ekle(DENEMELER, DENEME_KOLON, [{
                "deneme": deneme, "oturum": oturum, "senaryo": senaryo, "dugum": dugum,
                "baslangic": f"{t0:.3f}", "sure": sure, "esik_karma": esik_karma, "not": not_}])
            n_rf = sum(1 for _, k, _ in alinan if k == "rf")
            cikti = deneme_ciktisi(deneme_oku(deneme), esik["ayar"] if esik else tanik.ayar())
            print(f"  Kaydedildi {deneme}: {n_rf} RF, "
                  f"{sum(1 for _, k, _ in alinan if k == 'hareket')} PIR → çıktı {cikti['cikti']} "
                  f"(beklenen {BEKLENEN[senaryo]})")
            if n_rf < 0.8 * (sure + KUYRUK_SN):
                print("  UYARI: beklenenden az RF mesajı; bağlantı zayıf olabilir.")
            if i + 1 < tekrar:
                print(f"  {ara} sn ara (başlangıç konumuna dön; PIR'ın görmediği yerde bekle)", flush=True)
                time.sleep(ara)
    finally:
        c.loop_stop()
        c.disconnect()


def bos_izleme(dugum, dakika):
    """Uzun boş oda kaydı: saatlik yanlış alarm. Ham satırlar results/tanik_bos_izleme.csv."""
    kayitlar, kilit = [], threading.Lock()
    c = baglan(dugum, kayitlar, kilit)
    try:
        durum, _ = rf_hazir(kayitlar, kilit)
        if durum != "tamam":
            raise SystemExit(f"RF hazır değil ({durum}).")
        izleme = "bos-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        print(f"Boş oda izlemesi {dakika} dk ({izleme}). Odayı boşaltın, telefon yerinde kalsın.")
        t0 = time.time()
        yazilan = 0
        while time.time() - t0 < dakika * 60:
            time.sleep(30)
            with kilit:
                alinan, kayitlar[:] = list(kayitlar), []
            csv_ekle(BOS_IZLEME, HAM_KOLON, [satir(izleme, t0, t, k, v) for t, k, v in alinan])
            yazilan += len(alinan)
            print(f"  {(time.time() - t0) / 60:5.1f} dk · {yazilan} mesaj", flush=True)
    finally:
        c.loop_stop()
        c.disconnect()


# ---------------- Yeniden oynatma (backend'in saf fonksiyonları) ----------------

def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _i(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def rf_kaydi(s, a):
    v = {"skor": _f(s["skor"]), "esik": _f(s["esik"]), "hareket": _i(s["rf_hareket"]),
         "kalibrasyon": s["kalibrasyon"], "kalibrasyon_id": s.get("kalibrasyon_id") or None,
         "yontem": s.get("yontem") or None, "paket": _i(s.get("paket")),
         "gecerli_ornek": _i(s.get("gecerli_ornek")), "beklenen_ornek": _i(s.get("beklenen_ornek")),
         "rssi_medyan": _i(s.get("rssi_medyan"))}
    return tanik.ayikla(v, a)


def oynat(satirlar, a):
    """Satırları (t sırasıyla) saf fonksiyonlardan geçirir: kararlar, RF uyuşmazlıkları, örnekler."""
    durum = tanik.yeni_durum()
    kararlar, rf_uyusma, rf = [], [], []
    KAY = 10000.0   # SAKLA_SN budamasına takılmasın diye pozitif kaydır
    son_t = KAY
    for s in sorted(satirlar, key=lambda s: float(s["t"])):
        t = float(s["t"]) + KAY
        son_t = t
        if s["konu"] == "rf":
            kayit = rf_kaydi(s, a)
            if kayit is None:
                continue
            ilk = not durum["rf"]
            rf.append((t - KAY, kayit, s))
            k, kor = tanik.rf_ekle(durum, kayit, t, a)
            if ilk:
                # Kayıt bağlantının ortasında başlar (deneme öncesi RF zaten akıyordu): ilk örnek
                # "bağlantı yeni kuruldu" ısınması sayılmaz. Deneme içindeki gerçek kesinti sayılır.
                durum["baglanti_bas"] = None
            kararlar += k
            if kor:
                rf_uyusma.append(t - KAY)
        elif s["konu"] == "hareket":
            tanik.pir_ekle(durum, _i(s["pir"]) or 0, t, None, a)
    kararlar += tanik.kararlari_coz(durum, son_t + 100.0, a)   # kuyrukta kalanlar
    for k in kararlar:
        k["t"] -= KAY
    # Ön kayıt (t < 0) yalnızca bağlamdır: denemenin çıktısı BAŞLA'dan sonraki olaylardır.
    return {"kararlar": [k for k in kararlar if k["t"] >= 0],
            "rf_uyusma": [t for t in rf_uyusma if t >= 0],
            "rf": [x for x in rf if x[0] >= 0]}


def deneme_ciktisi(satirlar, a):
    o = oynat(satirlar, a)
    kr = [k["karar"] for k in o["kararlar"]]
    if o["rf_uyusma"]:
        cikti = "rf_uyusmazligi"
    else:
        cikti = next((c for c in ("pir_uyusmazligi", "dogrulandi", "tanik_zayif") if c in kr),
                     "kanit_yok")
    o["cikti"] = cikti
    return o


def deneme_oku(deneme, yol=HAM):
    if not os.path.exists(yol):
        return []
    with open(yol, newline="", encoding="utf-8") as f:
        return [s for s in csv.DictReader(f) if s["deneme"] == deneme]


def tum_ham(yol=HAM):
    gruplar = OrderedDict()
    if os.path.exists(yol):
        with open(yol, newline="", encoding="utf-8") as f:
            for s in csv.DictReader(f):
                gruplar.setdefault(s["deneme"], []).append(s)
    return gruplar


def denemeler_oku():
    if not os.path.exists(DENEMELER):
        return []
    with open(DENEMELER, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------- Eşikleri sabitleme (kalibrasyon oturumu) ----------------

def env_satirlari(ayar):
    ad = {"pencere": "TANIK_PENCERE_SN", "kapsama": "TANIK_KAPSAMA_ORAN",
          "korleme_sure": "KORLEME_SURE_SN", "korleme_pay": "KORLEME_SKOR_PAY",
          "tekrar_esik": "TANIK_TEKRAR_ESIK"}
    return [f"{ad[k]}={ayar[k]}" for k in ad if k in ayar]


def esikleri_sabitle(zorla=False):
    meta = denemeler_oku()
    if any(m["oturum"] == "test" for m in meta) and not zorla:
        raise SystemExit("Test oturumu denemeleri var: eşikler test sırasında değiştirilemez. "
                         "(Yeni ölçüm dizisi için ham dosyaları arşivleyin; ya da --zorla.)")
    kal = [m for m in meta if m["oturum"] == "kalibrasyon"]
    if not kal:
        raise SystemExit("Kalibrasyon oturumu denemesi yok (--oturum kalibrasyon).")
    ham = tum_ham()
    a = tanik.ayar()
    gerekce = []
    # 1) Pencere: gerçek yürüyüşte PIR kenarı ile en yakın RF hareketi arasındaki gecikme
    gecikmeler = []
    for m in kal:
        if m["senaryo"] not in ("yuruyus", "yavas"):
            continue
        o = oynat(ham.get(m["deneme"], []), a)
        hareket_t = [t for t, k, _ in o["rf"] if k["hareket"]]
        for k in o["kararlar"]:
            if hareket_t:
                gecikmeler.append(min(hareket_t, key=lambda x: abs(x - k["t"])) - k["t"])
    if gecikmeler:
        ileri = max((x for x in gecikmeler if x > 0), default=0.0)
        geri = max((-x for x in gecikmeler if x < 0), default=0.0)
        gerek = max(ileri, geri - a["tur"])
        if gerek > a["pencere"]:
            a["pencere"] = float(math.ceil(gerek))
        gerekce.append(f"pencere {a['pencere']} sn: yürüyüşte RF en geç {ileri:.1f} sn sonra, en "
                       f"erken {geri:.1f} sn önce (n={len(gecikmeler)})")
    # 2) RF uyuşmazlığı süresi: boş odada en uzun geçerli RF hareket koşusu + 2 sn
    en_uzun = 0
    for m in kal:
        if m["senaryo"] != "bos":
            continue
        kosu = 0
        for _t, k, _ in oynat(ham.get(m["deneme"], []), a)["rf"]:
            kosu = kosu + 1 if (k["gecerli"] and k["hareket"]) else 0
            en_uzun = max(en_uzun, kosu)
    if en_uzun + 2 > a["korleme_sure"]:
        a["korleme_sure"] = en_uzun + 2
    gerekce.append(f"korleme_sure {a['korleme_sure']} sn: boş odada en uzun RF hareket koşusu "
                   f"{en_uzun} sn")
    # 3) Belirginlik payı: cam denemelerinde (skor − eşik) / (1 − eşik) medyanı
    oranlar = []
    for m in kal:
        if m["senaryo"] != "cam":
            continue
        r = [(k["skor"] - k["esik"]) / (1.0 - k["esik"])
             for _t, k, _ in oynat(ham.get(m["deneme"], []), a)["rf"]
             if k["gecerli"] and k["hareket"] and 0 < k["esik"] < 1]
        if r:
            oranlar.append(statistics.median(r))
    if oranlar and min(oranlar) < a["korleme_pay"]:
        a["korleme_pay"] = max(0.0, round(min(oranlar) * 0.9, 2))
    gerekce.append(f"korleme_pay {a['korleme_pay']}: cam denemelerinde (skor−eşik)/(1−eşik) medyanı en düşük "
                   + (f"{min(oranlar):.2f}" if oranlar else "– (cam denemesi yok)"))
    veri = {"olusturma": datetime.now().isoformat(timespec="seconds"),
            "kaynak_denemeler": [m["deneme"] for m in kal], "ayar": a, "karma": karma(a),
            "gerekce": gerekce}
    with open(ESIKLER, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    print(f"Eşikler sabitlendi → {os.path.relpath(ESIKLER, KOK)} (karma {veri['karma']})")
    for g in gerekce:
        print("  -", g)
    print("Panelin aynı kararı vermesi için backend/.env'ye ekleyip backend'i yeniden başlatın:")
    for s in env_satirlari(a):
        print("   ", s)


# ---------------- İstatistik ----------------

def yuzdelik(v, p):
    v = sorted(v)
    if not v:
        return None
    i = (len(v) - 1) * p
    a, b = math.floor(i), math.ceil(i)
    return v[a] + (v[b] - v[a]) * (i - a)


def oran(pay, payda):
    return None if not payda else pay / payda


def yz(x, b=1):
    return "–" if x is None else f"%{100 * x:.{b}f}"


def sy(x, b=2):
    return "–" if x is None else f"{x:.{b}f}"


def ikili(sonuclar, pozitif):
    """sonuclar: [(senaryo, çıktı)]; pozitif(senaryo) gerçek etiket. Çıktı pozitif = uyuşmazlık."""
    tp = sum(1 for s, c in sonuclar if pozitif(s) and c in UYUSMAZLIK)
    fn = sum(1 for s, c in sonuclar if pozitif(s) and c not in UYUSMAZLIK)
    fp = sum(1 for s, c in sonuclar if not pozitif(s) and c in UYUSMAZLIK)
    tn = sum(1 for s, c in sonuclar if not pozitif(s) and c not in UYUSMAZLIK)
    zayif = sum(1 for _s, c in sonuclar if c == "tanik_zayif")
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "zayif": zayif,
            "tpr": oran(tp, tp + fn), "fpr": oran(fp, fp + tn), "precision": oran(tp, tp + fp),
            "fpr_ust": (3 / (fp + tn)) if (fp == 0 and fp + tn) else None,
            "kacirma_ust": (3 / (tp + fn)) if (fn == 0 and tp + fn) else None}


def gecikme_satiri(ad, v, aciklama):
    if not v:
        return f"| {ad} | – | – | – | 0 | {aciklama} |"
    return (f"| {ad} | {statistics.median(v):.0f} | {yuzdelik(v, 0.95):.0f} | {max(v):.0f} | "
            f"{len(v)} | {aciklama} |")


# ---------------- Sentetik hayalet (yazılım doğrulaması) ----------------

def simule_hayalet(n, a, bos_rf, tohum=19122026):
    """
    Kaydedilmiş boş oda RF dizilerine (yoksa sentetik gürültüye) yapay PIR 0 → 1 kenarı eklenir.
    Gerçek saldırı değildir: karar mantığının uçtan uca doğru çalıştığını gösterir.
    Ayrıca aynı diziler kalitesi düşürülerek (gecerli_ornek 8/50) oynatılır: tanik_zayif beklenir.
    """
    rnd = random.Random(tohum)
    sonuc = {"normal": [], "zayif": [], "kaynak": "kayıtlı boş oda RF'si" if bos_rf else
             "sentetik gürültü (boş oda kaydı yok)"}
    for i in range(n):
        if bos_rf:
            dizi = [s for s in bos_rf[i % len(bos_rf)] if s["konu"] == "rf"]
        else:
            dizi = [{"konu": "rf", "t": f"{t + rnd.uniform(-0.05, 0.05):.3f}",
                     "skor": f"{rnd.uniform(0.08, 0.20):.3f}", "esik": "0.3", "rf_hareket": "0",
                     "kalibrasyon": "tamam", "kalibrasyon_id": "5e17-1", "yontem": "csi",
                     "paket": "50", "gecerli_ornek": "49", "beklenen_ornek": "50",
                     "rssi_medyan": "-55"} for t in range(25)]
        dizi = [s for s in dizi if s["rf_hareket"] in ("0", "")]   # boş odada RF hareketli saniye atılır
        if len(dizi) < 15:
            continue
        kenar = rnd.uniform(11.0, 15.0)
        pir = [{"konu": "hareket", "t": f"{t:.3f}", "pir": "1" if abs(t - kenar) < 0.01 else "0"}
               for t in [x * 3.0 for x in range(9)] + [kenar]]
        sonuc["normal"].append(deneme_ciktisi(dizi + pir, a)["cikti"])
        bozuk = [{**s, "gecerli_ornek": "8"} for s in dizi]
        sonuc["zayif"].append(deneme_ciktisi(bozuk + pir, a)["cikti"])
    return sonuc


# ---------------- Rapor ----------------

def rapor_yaz(sim_n=HEDEF):
    esik = esikleri_oku()
    a_test = esik["ayar"] if esik else tanik.ayar()
    meta = denemeler_oku()
    ham = tum_ham()
    satirlar = []
    for m in meta:
        a = a_test if m["oturum"] == "test" else tanik.ayar()
        o = deneme_ciktisi(ham.get(m["deneme"], []), a)
        satirlar.append({**m, "cikti": o["cikti"], "o": o})
    test = [s for s in satirlar if s["oturum"] == "test"]
    kal = [s for s in satirlar if s["oturum"] == "kalibrasyon"]

    r = ["# Ağ Tanıklığı ölçümleri", "",
         f"Üretildi: {datetime.now():%d.%m.%Y %H:%M} · `python scripts/tanik_deneme.py --rapor` · "
         "ham: `results/tanik_ham.csv`, `results/tanik_denemeler.csv`", "",
         "**Deney birimi bir denemedir** (bir senaryonun bir kez yapılması, 20 sn + 5 sn kuyruk); "
         "her deneme tek çıktı alır (öncelik: RF uyuşmazlığı > PIR uyuşmazlığı > doğrulandı > tanık "
         "zayıf > kanıt yok). Kararlar backend'in `app/tanik.py` saf fonksiyonlarıyla üretildi.", ""]

    # Eşikler
    r += ["## Sabit eşikler", ""]
    if esik:
        r += [f"Kalibrasyon oturumunda sabitlendi: {esik['olusturma']}, karma `{esik['karma']}`, "
              f"{len(esik['kaynak_denemeler'])} kalibrasyon denemesinden "
              "(`results/tanik_esikler.json`). Test oturumu yalnızca bu değerlerle değerlendirildi.", ""]
        karmalar = {s["esik_karma"] for s in test}
        if test:
            r.append("Denetim: tüm test denemeleri aynı eşik karmasıyla kaydedildi — "
                     + ("**evet**." if karmalar == {esik["karma"]} else
                        f"**HAYIR** ({', '.join(sorted(karmalar))}); bu denemeler ayrı değerlendirilmeli."))
            r.append("")
        r += ["| Ayar | Değer |", "|---|---|"] + [f"| {k} | {v} |" for k, v in esik["ayar"].items()]
        r += [""] + [f"- {g}" for g in esik.get("gerekce", [])] + [""]
    else:
        r += ["Henüz sabitlenmedi (`--esikleri-sabitle`). Aşağıdaki değerler backend varsayılanıdır.", "",
              "| Ayar | Değer |", "|---|---|"] + [f"| {k} | {v} |" for k, v in a_test.items()] + [""]

    # İlerleme
    r += ["## İlerleme (test oturumu, hedef senaryo başına 50 deneme)", "",
          "| Senaryo | Beklenen | Test n | Kalibrasyon n |", "|---|---|---|---|"]
    for sen in SENARYOLAR:
        r.append(f"| {SENARYO_AD[sen]} | {BEKLENEN[sen]} | "
                 f"{sum(1 for s in test if s['senaryo'] == sen)}/{HEDEF} | "
                 f"{sum(1 for s in kal if s['senaryo'] == sen)} |")
    r.append("")

    # Karışıklık matrisi
    r += ["## Karışıklık matrisi (test oturumu, deneme sayısı)", "",
          "| Senaryo \\ çıktı | " + " | ".join(CIKTILAR) + " | n |",
          "|---|" + "---|" * (len(CIKTILAR) + 1)]
    for sen in SENARYOLAR:
        g = [s for s in test if s["senaryo"] == sen]
        r.append(f"| {SENARYO_AD[sen]} | " + " | ".join(
            (f"**{sum(1 for s in g if s['cikti'] == c)}**" if c == BEKLENEN[sen] else
             str(sum(1 for s in g if s["cikti"] == c))) for c in CIKTILAR) + f" | {len(g)} |")
    r += ["", "Kalın hücre beklenen çıktıdır.", ""]

    # İkili metrikler
    sonuclar = [(s["senaryo"], s["cikti"]) for s in test]
    r += ["## Tespit metrikleri", "",
          "Çıktı pozitif = uyuşmazlık (PIR ya da RF). `tanik_zayif` çıktısı karar verilemedi demektir: "
          "pozitif denemede kaçırma, negatif denemede alarm yok sayılır ve ayrıca gösterilir. "
          "Sıfır hata gözlenirse oran yerine 95% güvenle **3/n kuralı** üst sınırı verilir.", "",
          "| Tanım | Pozitif senaryolar | TP | FN | FP | TN | Zayıf | TPR | FPR | Precision |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    tanimlar = [
        ("Uyuşmazlık tespiti (sensör düzeyi)", "cam, pir_disi_rf_yolu, rf_disi_pir_alani",
         lambda sen: sen in ("cam", "pir_disi_rf_yolu", "rf_disi_pir_alani")),
        ("Saldırı şüphesi (körleme)", "cam", lambda sen: sen in SALDIRI),
    ]
    notlar = []
    for ad, poz, f in tanimlar:
        m = ikili(sonuclar, f)
        fpr = yz(m["fpr"]) + (f" (≤ %{100 * m['fpr_ust']:.1f}, 3/n)" if m["fpr_ust"] else "")
        tpr = yz(m["tpr"]) + (f" (kaçırma ≤ %{100 * m['kacirma_ust']:.1f}, 3/n)"
                              if m["kacirma_ust"] else "")
        r.append(f"| {ad} | {poz} | {m['tp']} | {m['fn']} | {m['fp']} | {m['tn']} | {m['zayif']} | "
                 f"{tpr} | {fpr} | {yz(m['precision'])} |")
        notlar.append(m)
    r += ["", "Saldırı tanımında `pir_disi_rf_yolu` ve `rf_disi_pir_alani` negatiftir (zararsız "
          "kapsama farkı); bu yüzden precision düşükse sebep kapsama farkıdır ve tek uyuşmazlığın "
          "neden yalnızca **bilgi** kaydı olduğunu (tırmanma, SOZLESMELER §4.4) ölçümle gösterir.", ""]

    # Gecikme
    csi_skor, skor_back, toplam, hesap = [], [], [], []
    for s in test:
        for _t, _k, h in s["o"]["rf"]:
            p, z, v, hu = _f(h.get("pencere_ms")), _f(h.get("zaman_ms")), _f(h.get("varis_ms")), \
                _f(h.get("hesap_us"))
            if p is not None:
                csi_skor.append(p)
            if hu is not None:
                hesap.append(hu / 1000)
            if z and v and z > 0:
                skor_back.append(v - z)
                if p is not None:
                    toplam.append(p + v - z)
    r += ["## Gecikme (test oturumu, RF mesajı başına, ms)", "",
          "| Aşama | Medyan | P95 | Maks | n | Ölçüm |", "|---|---|---|---|---|---|",
          gecikme_satiri("CSI → skor", csi_skor, "kartta: penceredeki en eski CSI paketinden skorun "
                         "hesaplanmasına (`pencere_ms`, 1 sn pencere dahil)"),
          gecikme_satiri("  yalnız hesap", hesap, "kartta pencere işleme süresi (`hesap_us`)"),
          gecikme_satiri("skor → backend", skor_back, "laptop varış − kart NTP zamanı (`zaman_ms`); "
                         "iki saatin NTP farkı kadar belirsiz"),
          gecikme_satiri("Toplam", toplam, "CSI → skor + skor → backend"), ""]

    # Boş oda izleme
    r += ["## Uzun boş oda izlemesi (saat başı yanlış alarm)", ""]
    izlemeler = tum_ham(BOS_IZLEME)
    if not izlemeler:
        r += ["Henüz yok (`--bos-izleme 60`).", ""]
    else:
        r += ["| İzleme | Süre dk | RF yanlış hareket sn/saat | PIR kenarı/saat | Uyuşmazlık/saat "
              "(bilgi) | Uyarı/saat (≥3 / 10 dk) | Tanık zayıf/saat |", "|---|---|---|---|---|---|---|"]
        for ad, ss in izlemeler.items():
            o = oynat(ss, a_test)
            sure_sa = max((float(s["t"]) for s in ss), default=0) / 3600
            rf_yanlis = sum(1 for _t, k, _ in o["rf"] if k["gecerli"] and k["hareket"])
            pir_kenar = len(o["kararlar"])
            uyusma = sorted([k["t"] for k in o["kararlar"] if k["karar"] == "pir_uyusmazligi"]
                            + o["rf_uyusma"])
            d = tanik.yeni_durum()
            uyari = sum(1 for t in uyusma if tanik.tirmanma(d, "pir_uyusmazligi", t, a_test)[0]
                        == "uyari")
            zayif = sum(1 for k in o["kararlar"] if k["karar"] == "tanik_zayif")
            b = sure_sa or 1
            r.append(f"| {ad} | {sure_sa * 60:.0f} | {rf_yanlis / b:.1f} | {pir_kenar / b:.1f} | "
                     f"{len(uyusma) / b:.1f} | {uyari / b:.1f} | {zayif / b:.1f} |")
        r.append("")

    # Sentetik hayalet
    bos_rf = [ham[s["deneme"]] for s in satirlar if s["senaryo"] == "bos" and s["deneme"] in ham]
    sim = simule_hayalet(sim_n, a_test, bos_rf)
    r += ["## Yazılım doğrulaması: sentetik hayalet (gerçek saldırı DEĞİL)", "",
          f"{len(sim['normal'])} sentetik deneme; kaynak: {sim['kaynak']}. Boş oda RF dizisine yapay "
          "PIR 0 → 1 kenarı eklendi. Bu tablo saldırı tespit başarımı değildir; karar mantığının "
          "kaydedilmiş gerçek RF gürültüsüyle beklendiği gibi çalıştığını gösterir.", "",
          "| Varyant | Beklenen | " + " | ".join(CIKTILAR) + " |", "|---|---|" + "---|" * len(CIKTILAR)]
    for ad, anahtar, bek in (("Kaliteli RF", "normal", "pir_uyusmazligi"),
                             ("Kalitesi düşürülmüş RF (8/50 örnek)", "zayif", "tanik_zayif")):
        v = sim[anahtar]
        r.append(f"| {ad} | {bek} | " + " | ".join(str(v.count(c)) for c in CIKTILAR) + " |")
    r.append("")

    # Denemeler
    r += ["## Denemeler", "", "| Deneme | Oturum | Senaryo | Çıktı | Beklenen | RF n | PIR kenarı | Not |",
          "|---|---|---|---|---|---|---|---|"]
    for s in satirlar:
        r.append(f"| {s['deneme']} | {s['oturum']} | {s['senaryo']} | {s['cikti']} | "
                 f"{BEKLENEN[s['senaryo']]} | {len(s['o']['rf'])} | {len(s['o']['kararlar'])} | "
                 f"{s['not'].replace('|', '/')} |")
    r += ["", "Sınırlar: tek oda, tek kart, erişim noktası telefon (denemelerde telefon sabit "
          "durmalı). Cam/kavanoz körlemesi gerçek bir saldırının zararsız vekilidir. Hayalet "
          "hareket yalnızca yazılımla doğrulandı; gerçek kartta lazer/ışık enjeksiyonu YAPILMADI.", ""]
    with open(RAPOR, "w", encoding="utf-8") as f:
        f.write("\n".join(r))
    print(f"Rapor → {os.path.relpath(RAPOR, KOK)} (test {len(test)}, kalibrasyon {len(kal)} deneme)")


def main():
    p = argparse.ArgumentParser(description="Ağ Tanıklığı ölçüm aracı (pasif dinleyici)")
    p.add_argument("--senaryo", choices=SENARYOLAR)
    p.add_argument("--oturum", choices=("kalibrasyon", "test"), default="test")
    p.add_argument("--dugum", default="dugum1")
    p.add_argument("--sure", type=float, default=20.0)
    p.add_argument("--tekrar", type=int, default=1, help="arka arkaya deneme sayısı")
    p.add_argument("--ara", type=int, default=10, help="denemeler arası saniye")
    p.add_argument("--geri-sayim", type=int, default=5)
    p.add_argument("--not", dest="not_", default="")
    p.add_argument("--esikleri-sabitle", action="store_true")
    p.add_argument("--zorla", action="store_true")
    p.add_argument("--bos-izleme", type=float, metavar="DK")
    p.add_argument("--rapor", action="store_true", help="kayıt yapmadan raporu üret")
    p.add_argument("--simule-hayalet", type=int, default=HEDEF, metavar="N")
    ar = p.parse_args()
    if ar.esikleri_sabitle:
        esikleri_sabitle(ar.zorla)
    elif ar.bos_izleme:
        bos_izleme(ar.dugum, ar.bos_izleme)
    elif not ar.rapor:
        if not ar.senaryo:
            p.error("--senaryo gerekli (ya da --rapor / --esikleri-sabitle / --bos-izleme)")
        kaydet(ar.dugum, ar.oturum, ar.senaryo, ar.sure, ar.geri_sayim, ar.not_, ar.tekrar, ar.ara)
    rapor_yaz(ar.simule_hayalet)


if __name__ == "__main__":
    main()
