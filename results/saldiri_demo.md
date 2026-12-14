# Saldırı demosu sonucu

14.12.2026 14:31:44, `scripts/saldiri_demo.py`, broker Utku.local, hesap `test_dugum` (test). Süre: yayın → panel WebSocket'ine olayın varışı.

| Senaryo | Tepki (olay, seviye, ATT&CK) | Süre | Sonuç |
|---|---|---|---|
| (a) İmzasız sahte duman=0 | `imza_yok` yuksek T0856 — İmzasız mesaj reddedildi: duman · mesajda imza yok | 21 ms | BAŞARILI (2/2) |
| (b) Yanlış anahtarla imzalı duman=0 | `imza_gecersiz` yuksek T0856 — Geçersiz imzalı mesaj reddedildi: duman · imza tutmuyor (yanlış anahtar ya da değiştirilmiş mesaj) | 12 ms | BAŞARILI (2/2) |
| (c) Gerçek mesajın tekrar oynatılması | `tekrar_oynatma` yuksek T0830 — Tekrar oynatılan mesaj reddedildi: duman · sayaç 1797247901605491 ≤ son kabul edilen 1797247901605491 | 12 ms | BAŞARILI (3/3) |
| (d1) Olanaksız hızda düşüş 3300 → 120 (imza doğru) | `supheli_veri` orta T0856 — Şüpheli veri (olası sahte ölçüm ya da arıza): duman bir örnekte 3300 → 120 (-3180); MQ-2 en çok ~1650 düşebilir | 21 ms | BAŞARILI (2/2) |
| (d2) ADC aralığı dışı duman=5000 (imza doğru) | `supheli_veri` orta T0856 — Şüpheli veri (olası sahte ölçüm ya da arıza): duman=5000: 12 bit ADC aralığı (0–4095) dışında | 11 ms | BAŞARILI (2/2) |
