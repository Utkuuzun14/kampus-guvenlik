"""
Fiziksel tutarlılık eşiklerini gerçek kart verisinden türetir (docs/SOZLESMELER.md §4.3).

Kaynaklar (yalnızca gerçek ESP32-S2 kartı dugum1; sahte üretecin eski dugum1 verisi alınmaz):
  1. 60 dk uzun izleme penceresi: zaman aralığı results/uzun_izleme_ham.csv'den. O dosya
     duman değeri içermez (sağlık/bağlantı örnekleri); aynı pencerenin duman okumaları
     sensor_gecmis'ten okunur → temiz hava gürültüsü, donma süresi.
  2. 23.11.2026 gerçek bütan testi (T16, 17:31–18:10): gerçek gazda bir örnekte ne kadar
     yükselip ne kadar düşebildiği.
  3. 15.12.2026 gece çakmak gazı testi (23:15 – 16.12 00:30): eski eşik (1650) burada
     3098 → 1112 (−1986) düşüşünü "şüpheli veri" saydı; gaz gerçekti (yanlış pozitif).
Okumalar backend/kampus.db ve backend/yedekler/*.db'den birleştirilir (veritabanı
17.12.2026'da sıfırlandı; eski veri yedeklerde). Aynı (zaman, değer) bir kez alınır.
Çıktı: results/tutarlilik_ham.csv (okumalar) ve results/tutarlilik_esikleri.md (türetme).
Veritabanları salt okunur açılır.

Çalıştırma (proje kökünden):
    python scripts/tutarlilik_esik.py
"""
import csv
import glob
import math
import os
import sqlite3
import statistics
from collections import Counter
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(KOK, "backend", "kampus.db")
YEDEKLER = os.path.join(KOK, "backend", "yedekler")
IZLEME_CSV = os.path.join(KOK, "results", "uzun_izleme_ham.csv")
HAM = os.path.join(KOK, "results", "tutarlilik_ham.csv")
OZET = os.path.join(KOK, "results", "tutarlilik_esikleri.md")

# 23.11.2026 17:31:43 (gerçek kartın ilk okuması) – 18:10:00, T13–T16 elle donanım testleri
GAZ_TESTI = (1795444303, 1795446600)
# 15.12.2026 gece, gerçek kartla çakmak gazı testi (yanlış pozitifin bulunduğu deneme)
CAKMAK_TESTI = (int(datetime(2026, 12, 15, 23, 15).timestamp()),
                int(datetime(2026, 12, 16, 0, 30).timestamp()))
ESKI_DUSUS_ESIK = 1650  # 14.12.2026'da yalnızca 1. ve 2. kaynaktan türetilen eşik
ORNEK_SN = 3            # firmware YAYIN_ARALIGI_MS
ARDISIK_EN_COK_SN = 6.5  # bu aralıktan uzun ara "ardışık örnek" sayılmaz
GUVENLIK_PAYI = 1.5     # hız eşiği = gözlenen en büyük düşüş × pay
DONMA_PAYI = 3          # donma eşiği = gözlenen en uzun aynı değer serisi × pay
ADC_EN_COK = 4095       # 12 bit
DEMO_DUSUS = (3300, 120)  # scripts/saldiri_demo.py senaryo d1


def veritabanlari():
    return [p for p in [DB] + sorted(glob.glob(os.path.join(YEDEKLER, "*.db")))
            if os.path.exists(p)]


def okumalar(bas, bit):
    """Pencerenin dugum1 duman okumaları; tüm veritabanlarından, tekrarsız, zamana göre."""
    gorulen = set()
    for yol in veritabanlari():
        conn = sqlite3.connect(f"file:{yol}?mode=ro", uri=True)
        try:
            gorulen.update(conn.execute(
                "SELECT zaman, deger FROM sensor_gecmis WHERE dugum = 'dugum1' "
                "AND sensor = 'duman' AND zaman BETWEEN ? AND ?", (bas, bit)).fetchall())
        finally:
            conn.close()
    return sorted(gorulen)


def farklar(satirlar):
    """Ardışık örnek çiftleri (önceki, sonraki); arası uzun olan çiftler atlanır."""
    return [(a, b) for a, b in zip(satirlar, satirlar[1:])
            if 0 < b[0] - a[0] <= ARDISIK_EN_COK_SN]


def en_uzun_seri(degerler):
    en, seri = 1, 1
    for a, b in zip(degerler, degerler[1:]):
        seri = seri + 1 if a == b else 1
        en = max(en, seri)
    return en


def tarih(t):
    return datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M:%S")


def main():
    with open(IZLEME_CSV, encoding="utf-8") as f:
        zamanlar = [float(s["zaman"]) for s in csv.DictReader(f)]
    izleme = (int(zamanlar[0]), int(zamanlar[-1]))
    kaynaklar = {"uzun_izleme": okumalar(*izleme), "gaz_testi": okumalar(*GAZ_TESTI),
                 "cakmak_testi": okumalar(*CAKMAK_TESTI)}
    for ad, s in kaynaklar.items():
        if len(s) < 100:
            raise SystemExit(f"{ad}: yalnızca {len(s)} okuma bulundu (yedekler eksik mi?)")
    temiz, gaz, cakmak = kaynaklar.values()

    with open(HAM, "w", encoding="utf-8", newline="") as f:
        y = csv.writer(f)
        y.writerow(["kaynak", "zaman", "deger"])
        for ad, s in kaynaklar.items():
            y.writerows((ad, z, d) for z, d in s)

    t_deg = [d for _, d in temiz]
    t_fark = [abs(b[1] - a[1]) for a, b in farklar(temiz)]
    gercek_gaz = farklar(gaz) + farklar(cakmak)
    artis = max(gercek_gaz, key=lambda p: p[1][1] - p[0][1])
    dusus = max(gercek_gaz, key=lambda p: p[0][1] - p[1][1])
    oran = max(gercek_gaz, key=lambda p: (p[0][1] - p[1][1]) / p[0][1])
    en_cok_artis = artis[1][1] - artis[0][1]
    en_cok_dusus = dusus[0][1] - dusus[1][1]
    en_cok_oran = (oran[0][1] - oran[1][1]) / oran[0][1]
    dusus_gaz = max(a[1] - b[1] for a, b in farklar(gaz))
    dusus_cakmak = max(a[1] - b[1] for a, b in farklar(cakmak))
    seriler = {ad: en_uzun_seri([d for _, d in s]) for ad, s in kaynaklar.items()}
    dusus_esik = int(math.ceil(en_cok_dusus * GUVENLIK_PAYI / 50) * 50)
    donma_esik = max(seriler.values()) * DONMA_PAYI
    dagilim = Counter(t_fark)
    eski_yp = [(a, b) for a, b in gercek_gaz if a[1] - b[1] > ESKI_DUSUS_ESIK]
    yeni_yp = [(a, b) for a, b in gercek_gaz if a[1] - b[1] > dusus_esik]
    demo = DEMO_DUSUS[0] - DEMO_DUSUS[1]

    def aralik(s):
        return f"{min(d for _, d in s)} … {max(d for _, d in s)}"

    satirlar = [
        "# Fiziksel tutarlılık eşikleri — gerçek veriden türetme",
        "",
        f"Üreten: `scripts/tutarlilik_esik.py`, {datetime.now():%d.%m.%Y %H:%M}. Ham okumalar: "
        "`results/tutarlilik_ham.csv`. Yalnızca gerçek kart (`dugum1`, MQ-2, 12 bit ADC, "
        "10 örnek ortalaması, 3 sn'de bir). Okumalar `backend/kampus.db` ve "
        "`backend/yedekler/*.db`'den birleştirildi (veritabanı 17.12.2026'da sıfırlandı).",
        "",
        "## Güncelleme (17.12.2026): gerçek denemede bulunan yanlış pozitif",
        "",
        f"15.12.2026 gecesi gerçek kartla çakmak gazı testinde duman {tarih(dusus[0][0])}'da "
        f"tek örnekte **{dusus[0][1]} → {dusus[1][1]} (−{en_cok_dusus})** düştü. O zamanki eşik "
        f"{ESKI_DUSUS_ESIK} (yalnızca 23.11 bütan testindeki −{dusus_gaz}'ten türetilmişti) "
        "bunu \"şüpheli veri\" saydı (olay #22, `tutarlilik_hiz`, orta, T0856); gaz gerçekti. "
        "Yani 23.11 testi gerçek düşüş hızını tam göstermiyordu. Olası neden: çakmaktan çıkan "
        "gaz küçük bir bulut; kaynak çekilince sensörün çevresinden daha hızlı dağılıyor.",
        "",
        f"Eski eşikle bu veri kümelerinde yanlış pozitif: **{len(eski_yp)}**; yeni eşikle: "
        f"**{len(yeni_yp)}**. Yöntem değişmedi (gözlenen en büyük düşüş × {GUVENLIK_PAYI}), "
        "yalnızca yeni gerçek veri eklendi.",
        "",
        "## Veri",
        "",
        "| Kaynak | Aralık | Okuma | Değer aralığı |",
        "|---|---|---|---|",
        f"| 60 dk izleme (temiz hava) | {tarih(temiz[0][0])} – {tarih(temiz[-1][0])} | {len(temiz)} | "
        f"{min(t_deg)} … {max(t_deg)} (ort. {statistics.fmean(t_deg):.1f}, "
        f"std {statistics.pstdev(t_deg):.1f}) |",
        f"| Bütan gazı testi (T16) | {tarih(gaz[0][0])} – {tarih(gaz[-1][0])} | {len(gaz)} | "
        f"{aralik(gaz)} |",
        f"| Çakmak gazı testi | {tarih(cakmak[0][0])} – {tarih(cakmak[-1][0])} | {len(cakmak)} | "
        f"{aralik(cakmak)} |",
        "",
        "`results/uzun_izleme_ham.csv` duman değeri içermez (sağlık ve bağlantı örnekleri); "
        "pencerenin zaman aralığı ondan alındı, aynı aralıktaki duman okumaları "
        "`sensor_gecmis`'ten okundu. Eski `dugum1` kayıtlarının bir kısmı (Ekim 2026) sahte "
        "üreteçten geldiği için kullanılmadı (ör. 15.10.2026'da üç düğüm aynı anda yayın "
        "yapıyor; oradaki −2121 gibi düşüşler üretecin rastgele değerleri).",
        "",
        "## Gözlemler",
        "",
        f"- Temiz havada ardışık iki örnek arasındaki fark: en çok **{max(t_fark)}**, "
        f"%99'u ≤ {sorted(t_fark)[int(0.99 * len(t_fark))]}. Dağılım (|fark|: adet): "
        + ", ".join(f"{k}: {v}" for k, v in sorted(dagilim.items())) + ".",
        f"- Gerçek gazda bir örnekte (3 sn) en büyük **artış +{en_cok_artis}** "
        f"({artis[0][1]} → {artis[1][1]}): sensör tüm ölçeği tek örnekte geçebiliyor.",
        f"- Gerçek gazda bir örnekte en büyük **düşüş −{en_cok_dusus}** "
        f"({dusus[0][1]} → {dusus[1][1]}, çakmak testi). Bütan testinde en büyük düşüş "
        f"−{dusus_gaz}, çakmak testinde −{dusus_cakmak}.",
        f"- Bir örnekte en büyük **oransal düşüş %{100 * en_cok_oran:.0f}** "
        f"({oran[0][1]} → {oran[1][1]}). Aynı oran tavandan ({ADC_EN_COK}) başlasa düşüş "
        f"≈ {en_cok_oran * ADC_EN_COK:.0f} olurdu: yeni eşiğin altında.",
        "- Aynı değerin art arda en uzun tekrarı: "
        + ", ".join(f"{ad} **{n}**" for ad, n in seriler.items())
        + " örnek (10 örnek ortalaması bile ±5'lik gürültü taşıyor).",
        "",
        "## Eşikler",
        "",
        "| Kural | Eşik | Türetme |",
        "|---|---|---|",
        f"| Aralık dışı | `deger` < 0 ya da > {ADC_EN_COK}; hareket/alev 0 ya da 1 değil; sayı değil | "
        "Donanım sınırı (12 bit ADC), veriden değil. Böyle bir değer sensörden gelemez |",
        f"| İmkânsız düşüş | bir örnekte (≤ {ARDISIK_EN_COK_SN} sn) **> {dusus_esik}** düşüş "
        f"(`TUTARLILIK_DUSUS_ESIK`; önceki {ESKI_DUSUS_ESIK}) | gözlenen en büyük gerçek düşüş "
        f"{en_cok_dusus} × {GUVENLIK_PAYI} = {en_cok_dusus * GUVENLIK_PAYI:.0f}, 50'ye "
        "yuvarlandı |",
        f"| İmkânsız artış | **yok** | Gerçek gaz +{en_cok_artis} yaptı (tam ölçeğin "
        f"%{100 * en_cok_artis / ADC_EN_COK:.0f}); herhangi bir sınır gerçek yangını "
        "şüpheli sayardı. Ani artışı alarm kuralı zaten işler |",
        f"| Donmuş sensör | aynı değer art arda **{donma_esik}** örnek (~{donma_esik * ORNEK_SN} sn, "
        f"`TUTARLILIK_DONMA_ORNEK`) | gözlenen en uzun seri {max(seriler.values())} × "
        f"{DONMA_PAYI}. {ADC_EN_COK} (doyma) hariç: gerçek yangında sensör tavanda kalabilir |",
        "",
        f"**Payın yeterliliği:** {dusus_esik}'ten büyük bir düşüş için değerin en az "
        f"{dusus_esik + 1}'den başlaması gerekir; gerçek veride görülen en hızlı oransal düşüşle "
        f"(%{100 * en_cok_oran:.0f}) tavandan bile en çok ≈ {en_cok_oran * ADC_EN_COK:.0f} "
        "düşülür. Gerçek yangında duman kaynağı sürdüğü için sensörün bundan hızlı "
        "temizlenmesi beklenmez. Yeni gerçek veri daha büyük bir düşüş gösterirse betik "
        "yeniden çalıştırılır.",
        "",
        f"**Saldırı demosu (d1):** {DEMO_DUSUS[0]} → {DEMO_DUSUS[1]} = −{demo} "
        f"{'>' if demo > dusus_esik else '≤'} {dusus_esik} → "
        f"{'yine şüpheli veri' if demo > dusus_esik else 'ARTIK ŞÜPHELİ DEĞİL: demo güncellenmeli'}.",
        "",
        "Bu eşiklerle üç gerçek veri kümesinde de hiç şüpheli veri olayı oluşmaz "
        "(yanlış pozitif 0): T25 bunu ham CSV üzerinden doğrular.",
    ]
    with open(OZET, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(satirlar) + "\n")
    print(f"düşüş eşiği {dusus_esik} (en büyük gerçek düşüş {en_cok_dusus}), donma eşiği "
          f"{donma_esik} örnek; eski eşikle yanlış pozitif {len(eski_yp)}, yeni eşikle "
          f"{len(yeni_yp)}; demo −{demo} {'şüpheli' if demo > dusus_esik else 'ŞÜPHELİ DEĞİL'}; "
          + " + ".join(str(len(s)) for s in kaynaklar.values())
          + f" okuma → {os.path.relpath(OZET, KOK)}")


if __name__ == "__main__":
    main()
