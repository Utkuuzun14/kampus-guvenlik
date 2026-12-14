# Fiziksel tutarlılık eşikleri — gerçek veriden türetme

Üreten: `scripts/tutarlilik_esik.py`, 14.12.2026 14:23. Ham okumalar: `results/tutarlilik_ham.csv`. Yalnızca gerçek kart (`dugum1`, MQ-2, 12 bit ADC, 10 örnek ortalaması, 3 sn'de bir).

## Veri

| Kaynak | Aralık | Okuma | Değer aralığı |
|---|---|---|---|
| 60 dk izleme (temiz hava) | 13.12.2026 14:35:49 – 13.12.2026 15:35:24 | 1192 | 165 … 209 (ort. 181.1, std 5.5) |
| Bütan gazı testi (T16) | 23.11.2026 17:31:43 – 23.11.2026 18:10:00 | 752 | 242 … 3367 |

`results/uzun_izleme_ham.csv` duman değeri içermez (sağlık ve bağlantı örnekleri); pencerenin zaman aralığı ondan alındı, aynı aralıktaki duman okumaları `sensor_gecmis`'ten okundu. Eski `dugum1` kayıtlarının bir kısmı (Ekim 2026) sahte üreteçten geldiği için kullanılmadı.

## Gözlemler

- Temiz havada ardışık iki örnek arasındaki fark: en çok **12**, %99'u ≤ 7. Dağılım (|fark|: adet): 0: 289, 1: 469, 2: 227, 3: 112, 4: 47, 5: 20, 6: 13, 7: 6, 8: 3, 9: 2, 10: 1, 12: 2.
- Gerçek gazda bir örnekte (3 sn) en büyük **artış +2845** (ör. 242 → 3087): sensör tüm ölçeği tek örnekte geçebiliyor.
- Gerçek gazda bir örnekte en büyük **düşüş −1085**. MQ-2'nin ısıtıcılı SnO2 katmanından gazın ayrılması yavaştır: 3087'den 600'ün altına ~50 sn'de indi.
- Aynı değerin art arda en uzun tekrarı: temiz havada **7** örnek, gaz testinde 5 örnek (10 örnek ortalaması bile ±5'lik gürültü taşıyor).

## Eşikler

| Kural | Eşik | Türetme |
|---|---|---|
| Aralık dışı | `deger` < 0 ya da > 4095; hareket/alev 0 ya da 1 değil; sayı değil | Donanım sınırı (12 bit ADC), veriden değil. Böyle bir değer sensörden gelemez |
| İmkânsız düşüş | bir örnekte (≤ 6.5 sn) **> 1650** düşüş (`TUTARLILIK_DUSUS_ESIK`) | gözlenen en büyük gerçek düşüş 1085 × 1.5 = 1628, 50'ye yuvarlandı |
| İmkânsız artış | **yok** | Gerçek gaz +2845 yaptı (tam ölçeğin %69); herhangi bir sınır gerçek yangını şüpheli sayardı. Ani artışı alarm kuralı zaten işler |
| Donmuş sensör | aynı değer art arda **21** örnek (~63 sn, `TUTARLILIK_DONMA_ORNEK`) | gözlenen en uzun seri 7 × 3. 4095 (doyma) hariç: gerçek yangında sensör tavanda kalabilir |

Bu eşiklerle iki gerçek veri kümesinde de hiç şüpheli veri olayı oluşmaz (yanlış pozitif 0): T25 bunu ham CSV üzerinden doğrular.
