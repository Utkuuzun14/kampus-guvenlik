# Uzun süreli gerçek izleme — 14.12.2026 15:20–15:30

Süre 10.0 dk, 20 örnek (30 sn arayla). Gerçek kart `dugum1`, ağ nöbetçisi, backend ve broker birlikte; sahte üreteç kapalı.

| Ölçüt | Değer |
|---|---|
| Broker bağlı (örnek) | 20/20 |
| Kart çevrimiçi (örnek) | 20/20 |
| Nöbetçi çevrimiçi (örnek) | 0/20 |
| Kart kopması (`durum=offline`) | 0 |
| Kart yeniden başlaması (uptime geri gitti) | 0 |
| Ölçüm turları (duman/hareket/alev) | 200 / 200 / 200 (beklenen ≈ 200) |
| Sağlık mesajı | 20 (beklenen ≈ 20) |
| RSSI (dBm) | -62 … -50 |
| Kartta boş bellek (B) | 91376 … 91416 |
| Dakikadaki mesaj | 48 … 63 |
| Nöbetçi bellek (MB) ilk → son | — → — (en çok —) |
| Backend bellek (MB) ilk → son | 70.2 → 70.7 (en çok 71.5) |
| Ağ: bilinen / bilinmeyen cihaz (son örnek) | 2 / 1 |
| Ağ olayı (yeni cihaz / ARP / tarama) | 0 |

Pencere içindeki olaylar (sensör, seviye → adet):

- hareket / bilgi: 4
