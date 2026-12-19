# Ağ Tanıklığı ölçümleri

Üretildi: 19.12.2026 17:08 · `python scripts/tanik_deneme.py --rapor` · ham: `results/tanik_ham.csv`, `results/tanik_denemeler.csv`

**Deney birimi bir denemedir** (bir senaryonun bir kez yapılması, 20 sn + 5 sn kuyruk); her deneme tek çıktı alır (öncelik: RF uyuşmazlığı > PIR uyuşmazlığı > doğrulandı > tanık zayıf > kanıt yok). Kararlar backend'in `app/tanik.py` saf fonksiyonlarıyla üretildi.

## Sabit eşikler

Henüz sabitlenmedi (`--esikleri-sabitle`). Aşağıdaki değerler backend varsayılanıdır.

| Ayar | Değer |
|---|---|
| pencere | 3.0 |
| tur | 3.0 |
| gecikme | 1.5 |
| zaman_asimi | 5.0 |
| kapsama | 0.6 |
| isinma | 10.0 |
| ornek_oran | 0.6 |
| rssi_en_az | -85 |
| korleme_sure | 5 |
| korleme_kat | 1.3 |
| tekrar_pencere | 600.0 |
| tekrar_esik | 3 |

## İlerleme (test oturumu, hedef senaryo başına 50 deneme)

| Senaryo | Beklenen | Test n | Kalibrasyon n |
|---|---|---|---|
| Normal yürüyüş | dogrulandi | 0/50 | 5 |
| Yavaş yürüyüş | dogrulandi | 0/50 | 0 |
| Cam/kavanoz körleme | rf_uyusmazligi | 0/50 | 0 |
| Boş oda | kanit_yok | 0/50 | 0 |
| PIR dışı RF yolu | rf_uyusmazligi | 0/50 | 0 |
| RF dışı PIR alanı | pir_uyusmazligi | 0/50 | 0 |

## Karışıklık matrisi (test oturumu, deneme sayısı)

| Senaryo \ çıktı | rf_uyusmazligi | pir_uyusmazligi | dogrulandi | tanik_zayif | kanit_yok | n |
|---|---|---|---|---|---|---|
| Normal yürüyüş | 0 | 0 | **0** | 0 | 0 | 0 |
| Yavaş yürüyüş | 0 | 0 | **0** | 0 | 0 | 0 |
| Cam/kavanoz körleme | **0** | 0 | 0 | 0 | 0 | 0 |
| Boş oda | 0 | 0 | 0 | 0 | **0** | 0 |
| PIR dışı RF yolu | **0** | 0 | 0 | 0 | 0 | 0 |
| RF dışı PIR alanı | 0 | **0** | 0 | 0 | 0 | 0 |

Kalın hücre beklenen çıktıdır.

## Tespit metrikleri

Çıktı pozitif = uyuşmazlık (PIR ya da RF). `tanik_zayif` çıktısı karar verilemedi demektir: pozitif denemede kaçırma, negatif denemede alarm yok sayılır ve ayrıca gösterilir. Sıfır hata gözlenirse oran yerine 95% güvenle **3/n kuralı** üst sınırı verilir.

| Tanım | Pozitif senaryolar | TP | FN | FP | TN | Zayıf | TPR | FPR | Precision |
|---|---|---|---|---|---|---|---|---|---|
| Uyuşmazlık tespiti (sensör düzeyi) | cam, pir_disi_rf_yolu, rf_disi_pir_alani | 0 | 0 | 0 | 0 | 0 | – | – | – |
| Saldırı şüphesi (körleme) | cam | 0 | 0 | 0 | 0 | 0 | – | – | – |

Saldırı tanımında `pir_disi_rf_yolu` ve `rf_disi_pir_alani` negatiftir (zararsız kapsama farkı); bu yüzden precision düşükse sebep kapsama farkıdır ve tek uyuşmazlığın neden yalnızca **bilgi** kaydı olduğunu (tırmanma, SOZLESMELER §4.4) ölçümle gösterir.

## Gecikme (test oturumu, RF mesajı başına, ms)

| Aşama | Medyan | P95 | Maks | n | Ölçüm |
|---|---|---|---|---|---|
| CSI → skor | – | – | – | 0 | kartta: penceredeki en eski CSI paketinden skorun hesaplanmasına (`pencere_ms`, 1 sn pencere dahil) |
|   yalnız hesap | – | – | – | 0 | kartta pencere işleme süresi (`hesap_us`) |
| skor → backend | – | – | – | 0 | laptop varış − kart NTP zamanı (`zaman_ms`); iki saatin NTP farkı kadar belirsiz |
| Toplam | – | – | – | 0 | CSI → skor + skor → backend |

## Uzun boş oda izlemesi (saat başı yanlış alarm)

Henüz yok (`--bos-izleme 60`).

## Yazılım doğrulaması: sentetik hayalet (gerçek saldırı DEĞİL)

50 sentetik deneme; kaynak: sentetik gürültü (boş oda kaydı yok). Boş oda RF dizisine yapay PIR 0 → 1 kenarı eklendi. Bu tablo saldırı tespit başarımı değildir; karar mantığının kaydedilmiş gerçek RF gürültüsüyle beklendiği gibi çalıştığını gösterir.

| Varyant | Beklenen | rf_uyusmazligi | pir_uyusmazligi | dogrulandi | tanik_zayif | kanit_yok |
|---|---|---|---|---|---|---|
| Kaliteli RF | pir_uyusmazligi | 0 | 50 | 0 | 0 | 0 |
| Kalitesi düşürülmüş RF (8/50 örnek) | tanik_zayif | 0 | 0 | 0 | 50 | 0 |

## Denemeler

| Deneme | Oturum | Senaryo | Çıktı | Beklenen | RF n | PIR kenarı | Not |
|---|---|---|---|---|---|---|---|
| 20261219-170605 | kalibrasyon | yuruyus | kanit_yok | dogrulandi | 25 | 0 |  |
| 20261219-170645 | kalibrasyon | yuruyus | dogrulandi | dogrulandi | 25 | 1 |  |
| 20261219-170725 | kalibrasyon | yuruyus | tanik_zayif | dogrulandi | 25 | 1 |  |
| 20261219-170805 | kalibrasyon | yuruyus | kanit_yok | dogrulandi | 25 | 0 |  |
| 20261219-170845 | kalibrasyon | yuruyus | tanik_zayif | dogrulandi | 25 | 1 |  |

Sınırlar: tek oda, tek kart, erişim noktası telefon (denemelerde telefon sabit durmalı). Cam/kavanoz körlemesi gerçek bir saldırının zararsız vekilidir. Hayalet hareket yalnızca yazılımla doğrulandı; gerçek kartta lazer/ışık enjeksiyonu YAPILMADI.
