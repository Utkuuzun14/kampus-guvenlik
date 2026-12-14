"""
Uzun süreli gerçek izleme: gerçek kart (dugum1) + ağ nöbetçisi + backend birlikte
çalışırken belirli bir süre boyunca kararlılığı ölçer. Hiçbir şeye mesaj ya da paket
göndermez, yalnızca API'den ve veritabanından okur.

30 sn'de bir (results/uzun_izleme_ham.csv):
  broker bağlantısı (/api/saglik), dugum1 çevrimiçi + RSSI + boş bellek + uptime +
  dakikadaki mesaj (/api/cihaz-sagligi), nöbetçi çevrimiçi + cihaz sayıları (/api/ag),
  nöbetçi ve backend süreçlerinin bellek kullanımı (Windows çalışma kümesi)
Sonda (results/uzun_izleme_ozet.md): pencere içindeki olaylar (tür/seviye), kart
kopmaları, yeniden başlama, beklenen/gelen ölçüm sayısı, bellek eğilimi.

MAC adresi yazılmaz (/api/ag zaten maskeli döner; yalnızca sayılar kaydedilir).
Geçici bir operatör kullanılır (test_senaryolari.gecici_kullanicilar); bitince silinir.

Çalıştırma (proje kökünden, backend venv'iyle; broker, backend, kart ve
scripts/ag_nobetcisi.py açıkken):
    python scripts/uzun_izleme.py --dakika 60
    python scripts/uzun_izleme.py --dakika 10 --ad imza_izleme   # ayrı dosyalara
"""
import argparse
import csv
import os
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
import test_senaryolari as ts  # noqa: E402

SONUC = os.path.join(KOK, "results")
ARA_SN = 30
DUGUM = "dugum1"
TUR_SN = 3          # firmware ölçüm turu: her turda duman + hareket + alev
SAGLIK_SN = 30      # firmware sağlık mesajı aralığı


def surec_bellek(desen):
    """Komut satırında `desen` geçen python süreçlerinin çalışma kümesi toplamı (MB)."""
    komut = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object "
             f"CommandLine -like '*{desen}*' | ForEach-Object {{ $_.WorkingSetSize }}")
    try:
        cikti = subprocess.run(["powershell", "-NoProfile", "-Command", komut],
                               capture_output=True, text=True, timeout=20).stdout
        degerler = [int(s) for s in cikti.split() if s.strip().isdigit()]
        return round(sum(degerler) / 2 ** 20, 1) if degerler else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def ornek_al(token):
    s = {"zaman": round(time.time(), 1)}
    kod, saglik = ts.api_istek("/api/saglik", token=None)
    s["broker"] = saglik.get("mqtt") if kod == 200 else f"HTTP {kod}"
    kod, cihazlar = ts.api_istek("/api/cihaz-sagligi", token=token)
    d = next((c for c in cihazlar if c["dugum"] == DUGUM), {}) if kod == 200 else {}
    son = d.get("son") or {}
    s.update(kart_cevrimici=d.get("cevrimici"), rssi=son.get("rssi"),
             bos_bellek=son.get("bos_bellek"), uptime=son.get("uptime"),
             dakikadaki_mesaj=d.get("dakikadaki_mesaj"))
    kod, ag = ts.api_istek("/api/ag", token=token)
    if kod == 200:
        s.update(nobetci_cevrimici=ag["sensor"].get("cevrimici"),
                 ag_bilinen=ag.get("bilinen"), ag_bilinmeyen=ag.get("bilinmeyen"))
    s["nobetci_mb"] = surec_bellek("ag_nobetcisi")
    s["backend_mb"] = surec_bellek("uvicorn")
    return s


def veritabani_ozeti(bas, bit):
    with sqlite3.connect(ts.db_yolu()) as c:
        olaylar = c.execute("SELECT dugum, sensor, seviye, kural FROM olaylar "
                            "WHERE zaman BETWEEN ? AND ?", (bas, bit)).fetchall()
        olcum = dict(c.execute(
            "SELECT sensor, COUNT(*) FROM sensor_gecmis WHERE dugum = ? AND zaman BETWEEN ? "
            "AND ? GROUP BY sensor", (DUGUM, bas, bit)).fetchall())
        kopma = c.execute("SELECT COUNT(*) FROM sensor_gecmis WHERE dugum = ? AND sensor = "
                          "'durum' AND deger = 0 AND zaman BETWEEN ? AND ?",
                          (DUGUM, bas, bit)).fetchone()[0]
        saglik = c.execute("SELECT COUNT(*) FROM saglik_gecmis WHERE dugum = ? AND zaman "
                           "BETWEEN ? AND ?", (DUGUM, bas, bit)).fetchone()[0]
    return olaylar, olcum, kopma, saglik


def aralik(degerler):
    d = [v for v in degerler if v is not None]
    return f"{min(d)} … {max(d)}" if d else "—"


def ozet_yaz(ornekler, bas, bit, dosya):
    olaylar, olcum, kopma, saglik = veritabani_ozeti(bas, bit)
    sure = bit - bas
    tur = Counter((o[1], o[2]) for o in olaylar)
    ag_olaylari = [o for o in olaylar if o[1] in ("yeni_cihaz", "arp_zehirleme", "ag_taramasi")]
    uptime = [o["uptime"] for o in ornekler if o["uptime"] is not None]
    yeniden_baslama = sum(1 for a, b in zip(uptime, uptime[1:]) if b < a)
    bellek = [o["bos_bellek"] for o in ornekler]
    nb = [o["nobetci_mb"] for o in ornekler if o["nobetci_mb"] is not None]
    be = [o["backend_mb"] for o in ornekler if o["backend_mb"] is not None]

    def oran(alan, deger):
        n = sum(1 for o in ornekler if o.get(alan) == deger)
        return f"{n}/{len(ornekler)}"

    beklenen_tur = sure / TUR_SN
    satir = [
        f"# Uzun süreli gerçek izleme — {datetime.fromtimestamp(bas):%d.%m.%Y %H:%M}"
        f"–{datetime.fromtimestamp(bit):%H:%M}",
        "",
        f"Süre {sure / 60:.1f} dk, {len(ornekler)} örnek ({ARA_SN} sn arayla). Gerçek kart "
        f"`{DUGUM}`, ağ nöbetçisi, backend ve broker birlikte; sahte üreteç kapalı.",
        "",
        "| Ölçüt | Değer |",
        "|---|---|",
        f"| Broker bağlı (örnek) | {oran('broker', 'bagli')} |",
        f"| Kart çevrimiçi (örnek) | {oran('kart_cevrimici', True)} |",
        f"| Nöbetçi çevrimiçi (örnek) | {oran('nobetci_cevrimici', True)} |",
        f"| Kart kopması (`durum=offline`) | {kopma} |",
        f"| Kart yeniden başlaması (uptime geri gitti) | {yeniden_baslama} |",
        f"| Ölçüm turları (duman/hareket/alev) | {olcum.get('duman', 0)} / "
        f"{olcum.get('hareket', 0)} / {olcum.get('alev', 0)} (beklenen ≈ {beklenen_tur:.0f}) |",
        f"| Sağlık mesajı | {saglik} (beklenen ≈ {sure / SAGLIK_SN:.0f}) |",
        f"| RSSI (dBm) | {aralik(o['rssi'] for o in ornekler)} |",
        f"| Kartta boş bellek (B) | {aralik(bellek)} |",
        f"| Dakikadaki mesaj | {aralik(o['dakikadaki_mesaj'] for o in ornekler)} |",
        f"| Nöbetçi bellek (MB) ilk → son | {nb[0] if nb else '—'} → {nb[-1] if nb else '—'} "
        f"(en çok {max(nb) if nb else '—'}) |",
        f"| Backend bellek (MB) ilk → son | {be[0] if be else '—'} → {be[-1] if be else '—'} "
        f"(en çok {max(be) if be else '—'}) |",
        f"| Ağ: bilinen / bilinmeyen cihaz (son örnek) | {ornekler[-1].get('ag_bilinen')} / "
        f"{ornekler[-1].get('ag_bilinmeyen')} |",
        f"| Ağ olayı (yeni cihaz / ARP / tarama) | {len(ag_olaylari)} |",
        "",
        "Pencere içindeki olaylar (sensör, seviye → adet):",
        "",
    ]
    satir += [f"- {s} / {v}: {n}" for (s, v), n in sorted(tur.items())] or ["- yok"]
    if nb and len(nb) > 2:
        egim = statistics.linear_regression(range(len(nb)), nb).slope * (3600 / ARA_SN)
        satir += ["", f"Nöbetçi bellek eğilimi: {egim:+.2f} MB/saat (doğrusal uydurma). "
                  "Not: süreç belleği Windows çalışma kümesidir; işletim sistemi boşta kalan "
                  "sayfaları kırpabildiği için düşüş sızıntı ya da iyileşme göstergesi değildir, "
                  "yalnızca sürekli artış anlamlıdır."]
    metin = "\n".join(satir) + "\n"
    with open(dosya, "w", encoding="utf-8", newline="\n") as f:
        f.write(metin)
    return metin


def main():
    ap = argparse.ArgumentParser(description="Uzun süreli gerçek izleme")
    ap.add_argument("--dakika", type=float, default=60)
    ap.add_argument("--ad", default="uzun_izleme",
                    help="çıktı dosyalarının öneki: results/<ad>_ham.csv, <ad>_ozet.md")
    arg = ap.parse_args()
    os.makedirs(SONUC, exist_ok=True)
    ham = os.path.join(SONUC, f"{arg.ad}_ham.csv")
    ozet = os.path.join(SONUC, f"{arg.ad}_ozet.md")
    ornekler = []
    with ts.gecici_kullanicilar("operator") as oturum:
        token = oturum["operator"]["token"]
        bas = int(time.time())
        bitis = bas + arg.dakika * 60
        print(f"İzleme başladı: {datetime.fromtimestamp(bas):%H:%M:%S}, {arg.dakika:g} dk", flush=True)
        try:
            while time.time() < bitis:
                o = ornek_al(token)
                ornekler.append(o)
                print(f"{datetime.fromtimestamp(o['zaman']):%H:%M:%S} broker={o['broker']} "
                      f"kart={o['kart_cevrimici']} rssi={o['rssi']} bellek={o['bos_bellek']} "
                      f"uptime={o['uptime']} msj/dk={o['dakikadaki_mesaj']} "
                      f"nobetci={o.get('nobetci_cevrimici')} nb_mb={o['nobetci_mb']}", flush=True)
                time.sleep(max(0, min(ARA_SN, bitis - time.time())))
        except KeyboardInterrupt:
            print("Erken durduruldu.", flush=True)
        bit = int(time.time())
    if not ornekler:
        return
    with open(ham, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ornekler[0]))
        w.writeheader()
        w.writerows(ornekler)
    print(ozet_yaz(ornekler, bas, bit, ozet), flush=True)


if __name__ == "__main__":
    main()
