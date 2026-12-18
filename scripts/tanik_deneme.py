"""
Ağ Tanıklığı ölçüm denemesi (firmware 1.5.0, docs/SOZLESMELER.md §4.4).

Gerçek kartın .../rf (Wi-Fi CSI hareket skoru) ve .../hareket (PIR) mesajlarını PASİF olarak
dinler: hiçbir şey yayınlamaz, kartın imza sayacına dokunmaz. Her deneme etiketlenir,
ham kayıt results/tanik_ham.csv'ye eklenir, tüm denemelerin özeti results/tanik_olcum.md'ye
yeniden yazılır. Kararlar backend'in kullandığı saf fonksiyonlarla (app/tanik.py) yeniden
üretilir, yani panelin vereceği kararın aynısıdır.

Etiketler (her biri 20 sn, ardından 5 sn kuyruk: pencere + gecikme kapansın):
  yuruyus  PIR'ın önünden normal hızda yürü (gerçek hareket: PIR 1, RF hareket beklenir)
  yavas    çok yavaş, küçük adımlarla yürü (sınır durum)
  cam      PIR önüne cam/şeffaf plastik kavanoz koy, arkasında yürü (körleme beklenir)
  bos      oda boş, kimse hareket etmiyor (yanlış alarm ölçümü)
  hayalet  ZARARSIZ VEKİL: vücut hareketsiz, PIR'ın önüne kısa süre ılık küçük bir nesne
           (ör. ılık su dolu kupa) yaklaştırıp çek. LAZER KULLANILMAZ.

Çalıştırma (backend venv aktifken, proje kökünden; broker + backend açık, kart 1.5.0):
    python scripts/tanik_deneme.py --etiket bos
    python scripts/tanik_deneme.py --etiket yuruyus --not "kapıdan masaya"
    python scripts/tanik_deneme.py --ozet          # yalnızca özeti yeniden üret

Not: mesaj imzaları burada denetlenmez (backend denetler); bu betik yalnızca gözlemcidir.
"""
import argparse
import csv
import json
import math
import os
import statistics
import sys
import threading
import time
from collections import OrderedDict
from datetime import datetime

import paho.mqtt.client as mqtt

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "backend"))
from app import config, tanik  # noqa: E402

ETIKETLER = ("yuruyus", "yavas", "cam", "bos", "hayalet")
ETIKET_AD = {"yuruyus": "Normal yürüyüş", "yavas": "Yavaş yürüyüş", "cam": "Cam/kavanoz körleme",
             "bos": "Boş oda", "hayalet": "Hayalet vekili (ılık nesne)"}
HAM = os.path.join(KOK, "results", "tanik_ham.csv")
OZET = os.path.join(KOK, "results", "tanik_olcum.md")
KOLONLAR = ["deneme", "etiket", "dugum", "t", "konu", "skor", "esik", "rf_hareket",
            "kalibrasyon", "paket", "pir", "not"]
KUYRUK_SN = 5.0   # pencere (3) + gecikme (1.5) kapansın


# ---------------- Kayıt ----------------

def baglan(dugum, kayitlar, kilit):
    c = mqtt.Client(client_id=f"tanik-deneme-{os.getpid()}", protocol=mqtt.MQTTv5,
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
        konu = msg.topic.rsplit("/", 1)[-1]
        with kilit:
            kayitlar.append((simdi, konu, veri))

    def on_connect(cl, _u, _f, rc, _p):
        if rc == 0:
            cl.subscribe([(f"kampus/guvenlik/{dugum}/rf", 1),
                          (f"kampus/guvenlik/{dugum}/hareket", 1)])

    c.on_message = on_message
    c.on_connect = on_connect
    c.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=30)
    c.loop_start()
    return c


def on_kontrol(kayitlar, kilit, bekle=8.0):
    """Kalibre RF gelene kadar bekler. Dönüş: (durum, son_rf)."""
    bitis = time.time() + bekle
    son = None
    while time.time() < bitis:
        with kilit:
            rf = [v for _, k, v in kayitlar if k == "rf"]
        if rf:
            son = rf[-1]
            if son.get("kalibrasyon") == "tamam":
                return "tamam", son
        time.sleep(0.25)
    return ("yok" if son is None else son.get("kalibrasyon", "?")), son


def kaydet(dugum, etiket, sure, geri_sayim, not_, ham):
    kayitlar, kilit = [], threading.Lock()
    c = baglan(dugum, kayitlar, kilit)
    try:
        durum, son = on_kontrol(kayitlar, kilit)
        if durum == "yok":
            raise SystemExit(f"{dugum} için .../rf mesajı gelmedi. Kart 1.5.0 mı, Wi-Fi'ye bağlı mı?"
                             " (Panelde düğüm çevrimiçi ve Tanıklar kartında skor görünmeli.)")
        if durum != "tamam":
            kalan = son.get("kal_kalan", "?")
            raise SystemExit(f"Kalibrasyon sürüyor (kalan {kalan} sn). Bitince tekrar çalıştırın;"
                             " kalibrasyonda oda boş ve telefon yerinde olmalı.")
        print(f"RF hazır: skor {son.get('skor')}  eşik {son.get('esik')}  paket {son.get('paket')}")
        print(f"Deneme: {ETIKET_AD[etiket]}  ({sure:.0f} sn + {KUYRUK_SN:.0f} sn kuyruk)")
        for i in range(geri_sayim, 0, -1):
            print(f"  başlıyor {i}...", flush=True)
            time.sleep(1)
        with kilit:
            kayitlar.clear()
        t0 = time.time()
        print("  BAŞLA", flush=True)
        while time.time() - t0 < sure:
            time.sleep(1)
            kalan = sure - (time.time() - t0)
            if kalan > 0.5 and int(round(kalan)) % 5 == 0:
                print(f"  {int(round(kalan))} sn", flush=True)
        print(f"  DUR — olduğun yerde kal ({KUYRUK_SN:.0f} sn kuyruk)", flush=True)
        time.sleep(KUYRUK_SN)
        with kilit:
            alinan = list(kayitlar)
    finally:
        c.loop_stop()
        c.disconnect()

    deneme = datetime.now().strftime("%Y%m%d-%H%M%S")
    satirlar = []
    for t, konu, v in alinan:
        satir = {"deneme": deneme, "etiket": etiket, "dugum": dugum, "t": f"{t - t0:.3f}",
                 "konu": konu, "skor": "", "esik": "", "rf_hareket": "", "kalibrasyon": "",
                 "paket": "", "pir": "", "not": not_ or ""}
        if konu == "rf":
            satir.update(skor=v.get("skor", ""), esik=v.get("esik", ""),
                         rf_hareket=v.get("hareket", ""), kalibrasyon=v.get("kalibrasyon", ""),
                         paket=v.get("paket", ""))
        else:
            satir["pir"] = v.get("deger", "")
        satirlar.append(satir)
    yeni = not os.path.exists(ham)
    os.makedirs(os.path.dirname(ham), exist_ok=True)
    with open(ham, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=KOLONLAR)
        if yeni:
            w.writeheader()
        w.writerows(satirlar)
    n_rf = sum(1 for s in satirlar if s["konu"] == "rf")
    n_pir = sum(1 for s in satirlar if s["konu"] == "hareket")
    print(f"Kaydedildi: {deneme}  ({n_rf} RF, {n_pir} PIR mesajı) → {os.path.relpath(ham, KOK)}")
    if n_rf < 0.8 * (sure + KUYRUK_SN):
        print("  UYARI: beklenenden az RF mesajı; bağlantı zayıf olabilir.")
    return deneme


# ---------------- Analiz (backend'in saf fonksiyonlarıyla yeniden oynatma) ----------------

def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def denemeleri_oku(ham):
    denemeler = OrderedDict()
    if not os.path.exists(ham):
        return denemeler
    with open(ham, newline="", encoding="utf-8") as f:
        for s in csv.DictReader(f):
            d = denemeler.setdefault(s["deneme"], {"etiket": s["etiket"], "dugum": s["dugum"],
                                                   "not": s.get("not", ""), "olaylar": []})
            d["olaylar"].append(s)
    return denemeler


def oynat(olaylar, a):
    """Bir denemeyi tanik saf fonksiyonlarından geçirir."""
    durum = tanik.yeni_durum()
    kararlar, korlemeler, pir_kenar, rf_ornek = [], [], [], []
    son_t = 0.0
    for s in sorted(olaylar, key=lambda s: float(s["t"])):
        t = float(s["t"]) + 1000.0      # SAKLA_SN budamasına takılmasın diye pozitif kaydır
        son_t = t
        if s["konu"] == "rf":
            kayit = tanik.ayikla({"skor": _f(s["skor"]), "esik": _f(s["esik"]),
                                  "hareket": int(_f(s["rf_hareket"]) or 0),
                                  "kalibrasyon": s["kalibrasyon"]})
            if kayit is None:
                continue
            rf_ornek.append((t - 1000.0, kayit))
            k, kor = tanik.rf_ekle(durum, kayit, t, a)
            kararlar += k
            if kor:
                korlemeler.append((t - 1000.0, kor))
        elif s["konu"] == "hareket":
            onceki = durum["pir_son"]
            deger = int(_f(s["pir"]) or 0)
            tanik.pir_ekle(durum, deger, t, None, a)
            if deger == 1 and onceki == 0:
                pir_kenar.append(t - 1000.0)
    kararlar += tanik.kararlari_coz(durum, son_t + 100.0, a)   # kuyrukta kalanlar
    return {"kararlar": [(tp - 1000.0, kr, sk) for tp, _id, kr, sk, _n in kararlar],
            "korleme": korlemeler, "pir_kenar": pir_kenar, "rf": rf_ornek,
            "pir1": [float(s["t"]) for s in olaylar if s["konu"] == "hareket" and s["pir"] == "1"]}


def deneme_ozeti(d, a, sure):
    o = oynat(d["olaylar"], a)
    rf = o["rf"]
    pencere_ici = [k for t, k in rf if 0 <= t <= sure]
    hareket_sn = sum(k["hareket"] for k in pencere_ici)
    ilk_pir = min(o["pir1"], default=None)
    ilk_rf = min((t for t, k in rf if k["hareket"] and t >= 0), default=None)
    gecikme = (ilk_rf - ilk_pir) if (ilk_pir is not None and ilk_rf is not None) else None
    sayac = {"dogrulandi": 0, "hayalet": 0, "yok": 0}
    for _t, kr, _sk in o["kararlar"]:
        sayac[kr] += 1
    skorlar = [k["skor"] for k in pencere_ici]
    esikler = [k["esik"] for k in pencere_ici if k["esik"] > 0]
    oranlar = [k["skor"] / k["esik"] for k in pencere_ici if k["hareket"] and k["esik"] > 0]
    en_uzun = kosu = 0
    for _t, k in rf:
        kosu = kosu + 1 if k["hareket"] else 0
        en_uzun = max(en_uzun, kosu)
    return {"etiket": d["etiket"], "dugum": d["dugum"], "not": d["not"], "rf_n": len(rf),
            "pir_kenar": len(o["pir_kenar"]), "kararlar": sayac, "korleme": len(o["korleme"]),
            "rf_hareket_sn": hareket_sn, "rf_sn": len(pencere_ici), "gecikme": gecikme,
            "skor_med": statistics.median(skorlar) if skorlar else None,
            "skor_max": max(skorlar) if skorlar else None,
            "esik": statistics.median(esikler) if esikler else None,
            "oran_med": statistics.median(oranlar) if oranlar else None,
            "en_uzun_kosu": en_uzun}


def _y(x, b=2):
    return "–" if x is None else f"{x:.{b}f}"


def _yuzde(pay, payda):
    return "–" if not payda else f"%{100 * pay / payda:.0f} ({pay}/{payda})"


def ozet_yaz(ham, md, sure):
    a = tanik.ayar()
    denemeler = denemeleri_oku(ham)
    ozetler = OrderedDict((k, deneme_ozeti(d, a, sure)) for k, d in denemeler.items())
    gruplar = {e: [o for o in ozetler.values() if o["etiket"] == e] for e in ETIKETLER}

    s = ["# Ağ Tanıklığı ölçümleri", "",
         f"Üretildi: {datetime.now():%d.%m.%Y %H:%M} · `python scripts/tanik_deneme.py --ozet` · "
         f"ham: `{os.path.relpath(ham, KOK)}`", "",
         "Kararlar backend'in `app/tanik.py` saf fonksiyonlarıyla, aşağıdaki ayarlarla yeniden "
         "üretildi (mesaj varış zamanları). Her deneme "
         f"{sure:.0f} sn + {KUYRUK_SN:.0f} sn kuyruk.", "",
         "| Ayar | Değer |", "|---|---|"]
    for k, v in a.items():
        s.append(f"| {k} | {v} |")
    s += ["", f"Toplam deneme: {len(ozetler)} · "
          + ", ".join(f"{ETIKET_AD[e]} {len(g)}" for e, g in gruplar.items()), ""]

    # --- Özet göstergeler ---
    s += ["## Özet", "", "| Gösterge | Değer | Açıklama |", "|---|---|---|"]
    for e in ("yuruyus", "yavas"):
        g = gruplar[e]
        kenar = sum(o["pir_kenar"] for o in g)
        dog = sum(o["kararlar"]["dogrulandi"] for o in g)
        hay = sum(o["kararlar"]["hayalet"] for o in g)
        rf_gordu = sum(1 for o in g if o["rf_hareket_sn"] > 0)
        s.append(f"| {ETIKET_AD[e]}: PIR kenarı doğrulandı | {_yuzde(dog, kenar)} | "
                 "gerçek harekette RF'nin PIR'ı doğrulama oranı (tespit oranı) |")
        s.append(f"| {ETIKET_AD[e]}: yanlış hayalet | {_yuzde(hay, kenar)} | "
                 "gerçek hareket hayalet sanıldı (yanlış alarm) |")
        s.append(f"| {ETIKET_AD[e]}: RF hareket gördü | {_yuzde(rf_gordu, len(g))} | deneme bazında |")
    g = gruplar["cam"]
    s.append(f"| Körleme tespit edildi | {_yuzde(sum(1 for o in g if o['korleme']), len(g))} | "
             "cam/kavanoz denemelerinde |")
    s.append(f"| Cam denemesinde PIR kenarı | {sum(o['pir_kenar'] for o in g)} | "
             "0 olmalı; değilse cam PIR'ı tam körlemedi |")
    g = gruplar["hayalet"]
    kenar = sum(o["pir_kenar"] for o in g)
    s.append(f"| Hayalet tespit edildi | {_yuzde(sum(o['kararlar']['hayalet'] for o in g), kenar)} | "
             "ılık nesne vekili, PIR kenarı başına |")
    g = gruplar["bos"]
    rf_sn = sum(o["rf_sn"] for o in g)
    yanlis = sum(o["rf_hareket_sn"] for o in g)
    s.append(f"| Boş oda: RF yanlış hareket | {_yuzde(yanlis, rf_sn)} | RF saniyesi başına |")
    dk = rf_sn / 60 if rf_sn else 0
    s.append(f"| Boş oda: yanlış hareket / dk | {_y(yanlis / dk if dk else None)} | |")
    s.append(f"| Boş oda: yanlış körleme | {sum(o['korleme'] for o in g)} | 0 olmalı |")
    gecikmeler = [o["gecikme"] for e in ("yuruyus", "yavas") for o in gruplar[e]
                  if o["gecikme"] is not None]
    if gecikmeler:
        s.append(f"| RF gecikmesi (ilk PIR=1 → ilk RF hareket) | medyan {_y(statistics.median(gecikmeler))} sn,"
                 f" min {_y(min(gecikmeler))}, maks {_y(max(gecikmeler))} (n={len(gecikmeler)}) | "
                 "eksi: RF PIR'dan önce gördü; PIR 3 sn turla yayınlar |")
    else:
        s.append("| RF gecikmesi | – | yürüyüş denemesi yok |")

    # --- Öneriler ---
    s += ["", "## Eşik önerileri", ""]
    oneriler = []
    if gecikmeler:
        # Pencere geriye TUR + PENCERE, ileriye PENCERE bakar (tanik.pencere_karari)
        ileri = max((x for x in gecikmeler if x > 0), default=0.0)
        geri = max((-x for x in gecikmeler if x < 0), default=0.0)
        gerek = max(ileri, geri - a["tur"])
        oneriler.append(f"- TANIK_PENCERE_SN: RF en geç {ileri:.1f} sn sonra, en erken {geri:.1f} sn "
                        f"önce gördü; pencere {a['pencere']} sn "
                        + ("yeterli." if gerek <= a["pencere"] else
                           f"YETERSİZ, en az {math.ceil(gerek)} sn önerilir.")
                        + " (Gecikme ilk RF hareketine göredir; doğrulama penceredeki herhangi bir"
                          " RF hareketine bakar, oran tablosu belirleyicidir.)")
    bos_kosu = max((o["en_uzun_kosu"] for o in gruplar["bos"]), default=None)
    if bos_kosu is not None:
        oneriler.append(f"- KORLEME_SURE_SN: boş odada en uzun RF hareket koşusu {bos_kosu} sn; "
                        f"ayar {a['korleme_sure']} sn "
                        + ("güvenli." if bos_kosu < a["korleme_sure"] else
                           f"yanlış körleme üretebilir, en az {bos_kosu + 2} sn önerilir."))
    cam_oran = [o["oran_med"] for o in gruplar["cam"] if o["oran_med"] is not None]
    if cam_oran:
        m = min(cam_oran)
        oneriler.append(f"- KORLEME_SKOR_KAT: cam denemelerinde skor/eşik medyanı en düşük {m:.2f}; "
                        f"ayar {a['korleme_kat']} "
                        + ("uygun." if m >= a["korleme_kat"] else
                           f"yüksek, {max(1.0, round(m * 0.9, 2))} civarı önerilir."))
    bos_max = [o["skor_max"] for o in gruplar["bos"] if o["skor_max"] is not None]
    yur_med = [o["skor_med"] for e in ("yuruyus", "yavas") for o in gruplar[e]
               if o["skor_med"] is not None]
    if bos_max and yur_med:
        oneriler.append(f"- Ayrışma: boş oda en yüksek skor {max(bos_max):.2f}, yürüyüş skor medyanı "
                        f"{statistics.median(yur_med):.2f} (kart eşiği kalibrasyonla kendisi belirler).")
    s += oneriler or ["- Yeterli deneme yok (her etiketten en az 3 önerilir)."]

    # --- Deneme tablosu ---
    s += ["", "## Denemeler", "",
          "| Deneme | Etiket | RF n | PIR kenarı | Doğrulandı | Hayalet | Yok | Körleme | "
          "RF hareket sn | Skor med/maks | Eşik | Gecikme sn | Not |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, o in ozetler.items():
        kr = o["kararlar"]
        s.append(f"| {k} | {o['etiket']} | {o['rf_n']} | {o['pir_kenar']} | {kr['dogrulandi']} | "
                 f"{kr['hayalet']} | {kr['yok']} | {o['korleme']} | {o['rf_hareket_sn']}/{o['rf_sn']} | "
                 f"{_y(o['skor_med'])}/{_y(o['skor_max'])} | {_y(o['esik'])} | {_y(o['gecikme'])} | "
                 f"{o['not'].replace('|', '/')} |")
    s += ["", "Sınırlar: tek oda, tek kart, erişim noktası telefon (denemelerde telefon sabit "
          "durmalı; telefon hareket ederse RF de değişir). Hayalet denemesi gerçek lazer saldırısı "
          "değil, zararsız bir ılık nesne vekilidir.", ""]
    with open(md, "w", encoding="utf-8") as f:
        f.write("\n".join(s))
    print(f"Özet yazıldı → {os.path.relpath(md, KOK)} ({len(ozetler)} deneme)")


def main():
    p = argparse.ArgumentParser(description="Ağ Tanıklığı ölçüm denemesi (pasif dinleyici)")
    p.add_argument("--etiket", choices=ETIKETLER)
    p.add_argument("--dugum", default="dugum1")
    p.add_argument("--sure", type=float, default=20.0)
    p.add_argument("--geri-sayim", type=int, default=5)
    p.add_argument("--not", dest="not_", default="")
    p.add_argument("--ozet", action="store_true", help="kayıt yapmadan özeti yeniden üret")
    p.add_argument("--ham", default=HAM)
    p.add_argument("--md", default=OZET)
    ar = p.parse_args()
    if not ar.ozet:
        if not ar.etiket:
            p.error("--etiket gerekli (ya da --ozet)")
        kaydet(ar.dugum, ar.etiket, ar.sure, ar.geri_sayim, ar.not_, ar.ham)
    ozet_yaz(ar.ham, ar.md, ar.sure)


if __name__ == "__main__":
    main()
