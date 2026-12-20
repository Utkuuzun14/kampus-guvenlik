# Saldırı demosu sonucu

20.12.2026 15:27:18, `scripts/saldiri_demo.py`, broker 127.0.0.1, hesap `test_dugum` (test). Süre: yayın → panel WebSocket'ine olayın varışı.

| Senaryo | Tepki (olay, seviye, ATT&CK) | Süre | Sonuç |
|---|---|---|---|
| (a) İmzasız sahte duman=0 | `imza_yok` yuksek T1692.002 — İmzasız mesaj reddedildi: duman · mesajda imza yok (+3 ret, son olaydan beri) | 13 ms | BAŞARILI (2/2) |
| (b) Yanlış anahtarla imzalı duman=0 | `imza_gecersiz` yuksek T1692.002 — Geçersiz imzalı mesaj reddedildi: duman · imza tutmuyor (yanlış anahtar ya da değiştirilmiş mesaj) | 11 ms | BAŞARILI (2/2) |
| (c) Gerçek mesajın tekrar oynatılması | `tekrar_oynatma` yuksek T1692.002 — Tekrar oynatılan mesaj reddedildi: duman · sayaç 1797769635519884 ≤ son kabul edilen 1797769635519884 | 14 ms | BAŞARILI (3/3) |
| (d1) Olanaksız hızda düşüş 3300 → 120 (imza doğru) | `supheli_veri` orta T1692.002 — Şüpheli veri (olası sahte ölçüm ya da arıza): duman bir örnekte 3300 → 120 (-3180); MQ-2 en çok ~3000 düşebilir | 15 ms | BAŞARILI (2/2) |
| (d2) ADC aralığı dışı duman=5000 (imza doğru) | `supheli_veri` orta T1692.002 — Şüpheli veri (olası sahte ölçüm ya da arıza): duman=5000: 12 bit ADC aralığı (0–4095) dışında (+1 benzer, son olaydan beri) | 29 ms | BAŞARILI (2/2) |
