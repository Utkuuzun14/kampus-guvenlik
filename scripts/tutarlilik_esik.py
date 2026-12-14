"""
Fiziksel tutarlılık eşiklerini gerçek kart verisinden türetir (docs/SOZLESMELER.md §4.3).

Kaynaklar (yalnızca gerçek ESP32-S2 kartı dugum1; sahte üretecin eski dugum1 verisi alınmaz):
  1. 60 dk uzun izleme penceresi: zaman aralığı results/uzun_izleme_ham.csv'den. O dosya
     duman değeri içermez (sağlık/bağlantı örnekleri); aynı pencerenin duman okumaları
     backend/kampus.db sensor_gecmis'ten okunur → temiz hava gürültüsü, donma süresi.
  2. 23.11.2026 gerçek bütan testi (T16, 17:31–18:10): gerçek gazda bir örnekte ne kadar
     yükselip ne kadar düşebildiği.
Çıktı: results/tutarlilik_ham.csv (okumalar) ve results/tutarlilik_esikleri.md (türetme).
Veritabanı salt okunur açılır.

Çalıştırma (proje kökünden):
    python scripts/tutarlilik_esik.py
"""
import csv
import math
import os
import sqlite3
import statistics
from collections import Counter
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(KOK, "backend", "kampus.db")
IZLEME_CSV = os.path.join(KOK, "results", "uzun_izleme_ham.csv")
HAM = os.path.join(KOK, "results", "tutarlilik_ham.csv")
OZET = os.path.join(KOK, "results", "tutarlilik_esikleri.md")

# 23.11.2026 17:31:43 (gerçek kartın ilk okuması) – 18:10:00, T13–T16 elle donanım testleri
GAZ_TESTI = (1795444303, 1795446600)
ORNEK_SN = 3            # firmware YAYIN_ARALIGI_MS
ARDISIK_EN_COK_SN = 6.5  # bu aralıktan uzun ara "ardışık örnek" sayılmaz
GUVENLIK_PAYI = 1.5     # hız eşiği = gözlenen en büyük düşüş × pay
DONMA_PAYI = 3          # donma eşiği = gözlenen en uzun aynı değer serisi × pay
ADC_EN_COK = 4095       # 12 bit


def okumalar(conn, bas, bit):
    return conn.execute(
        "SELECT zaman, deger FROM sensor_gecmis WHERE dugum = 'dugum1' AND sensor = 'duman' "
        "AND zaman BETWEEN ? AND ? ORDER BY id", (bas, bit)).fetchall()


def farklar(satirlar):
    """Ardışık örnek çiftlerinin (fark, süre); arası uzun olan çiftler atlanır."""
    return [(b[1] - a[1], b[0] - a[0]) for a, b in zip(satirlar, satirlar[1:])
            if 0 < b[0] - a[0] <= ARDISIK_EN_COK_SN]


def en_uzun_seri(degerler):
    en, seri = 1, 1
    for a, b in zip(degerler, degerler[1:]):
        seri = seri + 1 if a == b else 1
        en = max(en, seri)
    return en


def main():
    with open(IZLEME_CSV, encoding="utf-8") as f:
        zamanlar = [float(s["zaman"]) for s in csv.DictReader(f)]
    izleme = (int(zamanlar[0]), int(zamanlar[-1]))
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    temiz = okumalar(conn, *izleme)
    gaz = okumalar(conn, *GAZ_TESTI)
    conn.close()

    with open(HAM, "w", encoding="utf-8", newline="") as f:
        y = csv.writer(f)
        y.writerow(["kaynak", "zaman", "deger"])
        y.writerows(("uzun_izleme", z, d) for z, d in temiz)
        y.writerows(("gaz_testi", z, d) for z, d in gaz)

    t_deg = [d for _, d in temiz]
    t_fark = [abs(f) for f, _ in farklar(temiz)]
    g_fark = farklar(gaz)
    en_cok_artis = max(f for f, _ in g_fark)
    en_cok_dusus = -min(f for f, _ in g_fark)
    seri_temiz = en_uzun_seri(t_deg)
    seri_gaz = en_uzun_seri([d for _, d in gaz])
    dusus_esik = int(math.ceil(en_cok_dusus * GUVENLIK_PAYI / 50) * 50)
    donma_esik = max(seri_temiz, seri_gaz) * DONMA_PAYI
    dagilim = Counter(t_fark)

    def tarih(t):
        return datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M:%S")

    satirlar = [
        "# Fiziksel tutarlılık eşikleri — gerçek veriden türetme",
        "",
        f"Üreten: `scripts/tutarlilik_esik.py`, {datetime.now():%d.%m.%Y %H:%M}. Ham okumalar: "
        "`results/tutarlilik_ham.csv`. Yalnızca gerçek kart (`dugum1`, MQ-2, 12 bit ADC, "
        "10 örnek ortalaması, 3 sn'de bir).",
        "",
        "## Veri",
        "",
        "| Kaynak | Aralık | Okuma | Değer aralığı |",
        "|---|---|---|---|",
        f"| 60 dk izleme (temiz hava) | {tarih(izleme[0])} – {tarih(izleme[1])} | {len(temiz)} | "
        f"{min(t_deg)} … {max(t_deg)} (ort. {statistics.fmean(t_deg):.1f}, "
        f"std {statistics.pstdev(t_deg):.1f}) |",
        f"| Bütan gazı testi (T16) | {tarih(gaz[0][0])} – {tarih(gaz[-1][0])} | {len(gaz)} | "
        f"{min(d for _, d in gaz)} … {max(d for _, d in gaz)} |",
        "",
        "`results/uzun_izleme_ham.csv` duman değeri içermez (sağlık ve bağlantı örnekleri); "
        "pencerenin zaman aralığı ondan alındı, aynı aralıktaki duman okumaları "
        "`sensor_gecmis`'ten okundu. Eski `dugum1` kayıtlarının bir kısmı (Ekim 2026) sahte "
        "üreteçten geldiği için kullanılmadı.",
        "",
        "## Gözlemler",
        "",
        f"- Temiz havada ardışık iki örnek arasındaki fark: en çok **{max(t_fark)}**, "
        f"%99'u ≤ {sorted(t_fark)[int(0.99 * len(t_fark))]}. Dağılım (|fark|: adet): "
        + ", ".join(f"{k}: {v}" for k, v in sorted(dagilim.items())) + ".",
        f"- Gerçek gazda bir örnekte (3 sn) en büyük **artış +{en_cok_artis}** "
        f"(ör. 242 → 3087): sensör tüm ölçeği tek örnekte geçebiliyor.",
        f"- Gerçek gazda bir örnekte en büyük **düşüş −{en_cok_dusus}**. MQ-2'nin ısıtıcılı "
        "SnO2 katmanından gazın ayrılması yavaştır: 3087'den 600'ün altına ~50 sn'de indi.",
        f"- Aynı değerin art arda en uzun tekrarı: temiz havada **{seri_temiz}** örnek, "
        f"gaz testinde {seri_gaz} örnek (10 örnek ortalaması bile ±5'lik gürültü taşıyor).",
        "",
        "## Eşikler",
        "",
        "| Kural | Eşik | Türetme |",
        "|---|---|---|",
        f"| Aralık dışı | `deger` < 0 ya da > {ADC_EN_COK}; hareket/alev 0 ya da 1 değil; sayı değil | "
        "Donanım sınırı (12 bit ADC), veriden değil. Böyle bir değer sensörden gelemez |",
        f"| İmkânsız düşüş | bir örnekte (≤ {ARDISIK_EN_COK_SN} sn) **> {dusus_esik}** düşüş "
        f"(`TUTARLILIK_DUSUS_ESIK`) | gözlenen en büyük gerçek düşüş {en_cok_dusus} × "
        f"{GUVENLIK_PAYI} = {en_cok_dusus * GUVENLIK_PAYI:.0f}, 50'ye yuvarlandı |",
        f"| İmkânsız artış | **yok** | Gerçek gaz +{en_cok_artis} yaptı (tam ölçeğin "
        f"%{100 * en_cok_artis / ADC_EN_COK:.0f}); herhangi bir sınır gerçek yangını "
        "şüpheli sayardı. Ani artışı alarm kuralı zaten işler |",
        f"| Donmuş sensör | aynı değer art arda **{donma_esik}** örnek (~{donma_esik * ORNEK_SN} sn, "
        f"`TUTARLILIK_DONMA_ORNEK`) | gözlenen en uzun seri {max(seri_temiz, seri_gaz)} × "
        f"{DONMA_PAYI}. {ADC_EN_COK} (doyma) hariç: gerçek yangında sensör tavanda kalabilir |",
        "",
        "Bu eşiklerle iki gerçek veri kümesinde de hiç şüpheli veri olayı oluşmaz "
        "(yanlış pozitif 0): T25 bunu ham CSV üzerinden doğrular.",
    ]
    with open(OZET, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(satirlar) + "\n")
    print(f"düşüş eşiği {dusus_esik}, donma eşiği {donma_esik} örnek; "
          f"{len(temiz)} + {len(gaz)} okuma → {os.path.relpath(OZET, KOK)}")


if __name__ == "__main__":
    main()
