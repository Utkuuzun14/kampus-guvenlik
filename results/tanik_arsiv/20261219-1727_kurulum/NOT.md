# Arşiv: 19.12.2026 17:24–17:28, kalibrasyon oturumu, 5 × yuruyus (KURULUM HATALI)

Araç doğru çalıştı (8 sn ön kayıt var) ama kurulum ölçüme uygun değildi; hepsi `kanit_yok`:

1. PIR deneme, ara ve geri sayım boyunca hep HIGH: başlangıç noktası PIR'ın görüş alanındaydı
   (PIR odanın neredeyse tamamını görüyor) → denemede 0 → 1 kenarı yok.
2. RF yürüyüşü ayırt etmedi: deneme içi skor medyanı 0,65, ön kayıt 0,64, eşik 0,82 (5 denemede
   3 kez eşik üstü). Yürüme yolu kart–telefon hattını kesmiyordu.

Düzeltme: başlangıç noktası oda dışı, `--ara 15`; telefon yürüme yolu kart ile telefonun tam
arasından geçecek biçimde yerleştirildi ve yeniden kalibre edildi.
