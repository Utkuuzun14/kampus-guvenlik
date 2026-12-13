# Uzun süreli gerçek izleme — 13.12.2026 14:35–15:35

Süre 60.0 dk, 115 örnek (30 sn arayla). Gerçek kart `dugum1`, ağ nöbetçisi, backend ve broker birlikte; sahte üreteç kapalı.

| Ölçüt | Değer |
|---|---|
| Broker bağlı (örnek) | 115/115 |
| Kart çevrimiçi (örnek) | 115/115 |
| Nöbetçi çevrimiçi (örnek) | 115/115 |
| Kart kopması (`durum=offline`) | 0 |
| Kart yeniden başlaması (uptime geri gitti) | 0 |
| Ölçüm turları (duman/hareket/alev) | 1200 / 1200 / 1200 (beklenen ≈ 1200) |
| Sağlık mesajı | 120 (beklenen ≈ 120) |
| RSSI (dBm) | -54 … -30 |
| Kartta boş bellek (B) | 92072 … 92092 |
| Dakikadaki mesaj | 62 … 63 |
| Nöbetçi bellek (MB) ilk → son | 84.8 → 44.7 (en çok 85.1) |
| Backend bellek (MB) ilk → son | 67.3 → 42.8 (en çok 69.7) |
| Ağ: bilinen / bilinmeyen cihaz (son örnek) | 2 / 1 |
| Ağ olayı (yeni cihaz / ARP / tarama) | 0 |

Pencere içindeki olaylar (sensör, seviye → adet):

- hareket / orta: 21

Nöbetçi bellek eğilimi: -53.83 MB/saat (doğrusal uydurma). Not: süreç belleği Windows çalışma kümesidir; işletim sistemi boşta kalan sayfaları kırpabildiği için düşüş sızıntı ya da iyileşme göstergesi değildir, yalnızca büyüme (sürekli artış) anlamlıdır.
Nöbetçi ilk 50 dk 84–85 MB'ta sabit kaldı, son 10 dk'da çalışma kümesi kırpıldı (backend de
aynı anda düştü). Artış görülmedi: bellek sızıntısı belirtisi yok.

Hareket olayları (21, orta, mesai dışı kuralı) PIR'ın gerçek tetiklenmeleridir; ağ tarafında
hiç olay üretilmedi (yanlış alarm 0). Ağdaki ikinci telefon daha önce uyarıldığı için yeniden
olay üretmedi (bilinmeyen 1).
