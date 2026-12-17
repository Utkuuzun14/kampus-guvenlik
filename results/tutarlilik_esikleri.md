# Fiziksel tutarlılık eşikleri — gerçek veriden türetme

Üreten: `scripts/tutarlilik_esik.py`, 17.12.2026 19:56. Ham okumalar: `results/tutarlilik_ham.csv`. Yalnızca gerçek kart (`dugum1`, MQ-2, 12 bit ADC, 10 örnek ortalaması, 3 sn'de bir). Okumalar `backend/kampus.db` ve `backend/yedekler/*.db`'den birleştirildi (veritabanı 17.12.2026'da sıfırlandı).

## Güncelleme (17.12.2026): gerçek denemede bulunan yanlış pozitif

15.12.2026 gecesi gerçek kartla çakmak gazı testinde duman 15.12.2026 23:37:26'da tek örnekte **3098 → 1112 (−1986)** düştü. O zamanki eşik 1650 (yalnızca 23.11 bütan testindeki −1085'ten türetilmişti) bunu "şüpheli veri" saydı (olay #22, `tutarlilik_hiz`, orta, T0856); gaz gerçekti. Yani 23.11 testi gerçek düşüş hızını tam göstermiyordu. Olası neden: çakmaktan çıkan gaz küçük bir bulut; kaynak çekilince sensörün çevresinden daha hızlı dağılıyor.

Eski eşikle bu veri kümelerinde yanlış pozitif: **1**; yeni eşikle: **0**. Yöntem değişmedi (gözlenen en büyük düşüş × 1.5), yalnızca yeni gerçek veri eklendi.

## Veri

| Kaynak | Aralık | Okuma | Değer aralığı |
|---|---|---|---|
| 60 dk izleme (temiz hava) | 13.12.2026 14:35:50 – 13.12.2026 15:35:24 | 1192 | 165 … 209 (ort. 181.1, std 5.5) |
| Bütan gazı testi (T16) | 23.11.2026 17:31:43 – 23.11.2026 18:10:00 | 752 | 242 … 3367 |
| Çakmak gazı testi | 15.12.2026 23:19:29 – 15.12.2026 23:51:38 | 525 | 183 … 3307 |

`results/uzun_izleme_ham.csv` duman değeri içermez (sağlık ve bağlantı örnekleri); pencerenin zaman aralığı ondan alındı, aynı aralıktaki duman okumaları `sensor_gecmis`'ten okundu. Eski `dugum1` kayıtlarının bir kısmı (Ekim 2026) sahte üreteçten geldiği için kullanılmadı (ör. 15.10.2026'da üç düğüm aynı anda yayın yapıyor; oradaki −2121 gibi düşüşler üretecin rastgele değerleri).

## Gözlemler

- Temiz havada ardışık iki örnek arasındaki fark: en çok **12**, %99'u ≤ 7. Dağılım (|fark|: adet): 0: 289, 1: 469, 2: 227, 3: 112, 4: 47, 5: 20, 6: 13, 7: 6, 8: 3, 9: 2, 10: 1, 12: 2.
- Gerçek gazda bir örnekte (3 sn) en büyük **artış +2845** (242 → 3087): sensör tüm ölçeği tek örnekte geçebiliyor.
- Gerçek gazda bir örnekte en büyük **düşüş −1986** (3098 → 1112, çakmak testi). Bütan testinde en büyük düşüş −1085, çakmak testinde −1986.
- Bir örnekte en büyük **oransal düşüş %64** (3098 → 1112). Aynı oran tavandan (4095) başlasa düşüş ≈ 2625 olurdu: yeni eşiğin altında.
- Aynı değerin art arda en uzun tekrarı: uzun_izleme **7**, gaz_testi **5**, cakmak_testi **6** örnek (10 örnek ortalaması bile ±5'lik gürültü taşıyor).

## Eşikler

| Kural | Eşik | Türetme |
|---|---|---|
| Aralık dışı | `deger` < 0 ya da > 4095; hareket/alev 0 ya da 1 değil; sayı değil | Donanım sınırı (12 bit ADC), veriden değil. Böyle bir değer sensörden gelemez |
| İmkânsız düşüş | bir örnekte (≤ 6.5 sn) **> 3000** düşüş (`TUTARLILIK_DUSUS_ESIK`; önceki 1650) | gözlenen en büyük gerçek düşüş 1986 × 1.5 = 2979, 50'ye yuvarlandı |
| İmkânsız artış | **yok** | Gerçek gaz +2845 yaptı (tam ölçeğin %69); herhangi bir sınır gerçek yangını şüpheli sayardı. Ani artışı alarm kuralı zaten işler |
| Donmuş sensör | aynı değer art arda **21** örnek (~63 sn, `TUTARLILIK_DONMA_ORNEK`) | gözlenen en uzun seri 7 × 3. 4095 (doyma) hariç: gerçek yangında sensör tavanda kalabilir |

**Payın yeterliliği:** 3000'ten büyük bir düşüş için değerin en az 3001'den başlaması gerekir; gerçek veride görülen en hızlı oransal düşüşle (%64) tavandan bile en çok ≈ 2625 düşülür. Gerçek yangında duman kaynağı sürdüğü için sensörün bundan hızlı temizlenmesi beklenmez. Yeni gerçek veri daha büyük bir düşüş gösterirse betik yeniden çalıştırılır.

**Saldırı demosu (d1):** 3300 → 120 = −3180 > 3000 → yine şüpheli veri.

Bu eşiklerle üç gerçek veri kümesinde de hiç şüpheli veri olayı oluşmaz (yanlış pozitif 0): T25 bunu ham CSV üzerinden doğrular.
