# Arşiv: 19.12.2026 17:06–17:09, kalibrasyon oturumu, 5 × yuruyus (GEÇERSİZ)

Ölçüm aracının iki kusuru yüzünden rapordan çıkarıldı (veri silinmedi):

1. Kayıt BAŞLA anında başlıyordu; karar penceresi PIR kenarından 6 sn geriye baktığından yeniden
   oynatma sahte "geçerli örnek az" (tanik_zayif) üretti (2 deneme).
2. Kullanıcı aralarda PIR'ın görüş alanında beklediği için PIR deneme başlamadan HIGH oldu;
   denemede 0 → 1 kenarı yok → kanit_yok (2 deneme).

Düzeltme: `scripts/tanik_deneme.py` artık BAŞLA'dan önce 8 sn ön kayıt tutar (yalnızca bağlam,
çıktıya t ≥ 0 olaylar girer); rehber, ara ve geri sayımda PIR'ın görmediği yerde beklemeyi söyler.
Aynı gün bulunan ayrı kusur: RF uyuşmazlığı "belirgin" kuralı `1,3 × eşik` eşik 0,82'de
sağlanamıyordu → `eşik + 0,3 × (1 − eşik)`.
