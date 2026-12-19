# Ağ Tanıklığı — ölçüm rehberi (firmware 1.5.0)

Bu rehber `scripts/tanik_deneme.py` ile gerçek kartta yapılacak denemeleri adım adım anlatır.
Araç **yalnızca dinler** (hiçbir şey yayınlamaz, kartın imza sayacına dokunmaz). Sonuçlar
`results/tanik_olcum.md` dosyasına yazılır. Karar mantığı ve eşikler: `docs/SOZLESMELER.md` §4.4.

> **Güvenlik:** lazer ya da ışık enjeksiyonu **yapılmaz**. Hayalet hareket gerçek kartta
> üretilmez; araç onu kayıtlı boş oda verisiyle sentetik olarak sınar ve sonucu "yazılım
> doğrulaması" diye ayrı tabloya yazar. Kart ve laptop yalnızca telefon hotspot'unda olur (okul
> ağı kullanılmaz).

> **19.12.2026'daki ilk denemelerden çıkan dört kural** (uyulmazsa denemeler boşa gider):
> 1. **PIR ayarı:** HC-SR501'in iki turuncu vidası (Tx = tutma süresi, Sx = menzil) saat yönünün
>    tersine çevrilmiş olmalı. Tutma süresi uzunsa PIR oda boşken de HIGH kalır, kalibrasyon
>    "geçersiz" olur ve denemelerde 0 → 1 kenarı oluşmaz.
> 2. **Telefonun yeri:** yürüme yolu kart ile telefonun **tam arasından**, hattı keserek geçmeli.
>    Hattın yanından geçen yürüyüşü RF neredeyse görmüyor.
> 3. **Kalibrasyonda oda boş:** "0" butonuna bas ve **odadan çık** (1 dk). Odada hareketsiz
>    oturmak yetmiyor; nefes ve kıpırtı eşiği 0,82'den 0,90'ın üstüne çıkardı.
> 4. **Deneme = odaya giriş:** geri sayımda ve aralarda **odanın dışında** bekle. PIR odanın
>    büyük kısmını görüyor; içeride beklersen PIR deneme başlamadan HIGH olur.

## 0. Süre planı

Bir deneme: 5 sn geri sayım + 20 sn kayıt + 5 sn kuyruk + 15 sn ara (`--ara 15`), yani **~45 sn**.

| İş | Deneme | Süre |
|---|---|---|
| Kalibrasyon oturumu (6 senaryo × 5) | 30 | ~25 dk |
| Test: her senaryo 50 deneme | 50 | **~40 dk / senaryo** |
| Test: 6 senaryonun tamamı | 300 | ~4 saat |
| Boş oda izleme | — | 60 dk |

Hepsini bir günde yapmak zorunda değilsin. Test oturumunu senaryo senaryo, birkaç güne
bölebilirsin; eşikler dosyada sabit kaldığı sürece sonuçlar birleşir. Telefonu ve kartı oturumlar
arasında yerinden oynatırsan yeniden kalibre et ve bunu `--not` ile yaz.

**Kısaltılmış plan (~1,5 saat boş oda, zaman darsa):**

| İş | Deneme | Süre |
|---|---|---|
| Kalibrasyon oturumu: `yuruyus`, `cam`, `bos` × 5 | 15 | ~12 dk |
| Test: `yuruyus`, `cam`, `bos` × 20 | 60 | ~45 dk |
| Boş oda izleme | — | 30 dk |

Kapsama farkı senaryoları (`pir_disi_rf_yolu`, `rf_disi_pir_alani`) bu planda ölçülmez; rapor
bunu sınırlılık olarak yazar. n = 20'de sıfır hata için %95 üst sınır 3/20 = %15'tir.

## 1. Oda düzeni

```
   ┌──────────────────────────────────────────┐
   │                C ·  (PIR görür, hattan    │
   │                       uzak köşe)          │
   │                                          │
   │   [K] PIR ►  ─ ─ ─ ─ ─ 2 m ─ ─ ─ ─ ─ [T]  │   K: kart, PIR telefona doğru bakar
   │    ┆               ▲                      │   T: telefon (hotspot), sabit
   │  B ┆               │ A (yürüme yolu:      │
   │    ┆               │  hattı ortadan dik   │
   │  (kartın arkası,   │  keser, PIR konisinde)│
   │   PIR görmez)      │                      │
   └────────────────────┴─ kapı (başlangıç) ───┘
```

- **Kart (K) ve telefon (T):** aynı yükseklikte, aralarında ~2 m ve engel yok. PIR merceği
  telefona doğru, yani hattın üstüne baksın.
- **Yol A:** kapıdan girip hattı **ortadan dik keserek** geç; dön, tekrar geç.
- **Yol B:** kartın **arkasından** geçen yol; PIR görmez, RF görür (kapsama farkı).
- **Köşe C:** PIR'ın gördüğü ama hattan uzak nokta (RF zayıf).
- Ölçüm boyunca **telefonu ve kartı kımıldatma**. Oynarsa yeniden kalibre et.
- Laptop'u hattan uzak bir yere koy. Komutu yaz ve geri sayım bitmeden kapının dışına çık.

### PIR ayarı (bir kez)

HC-SR501'in arkasında iki turuncu vida var. Tırnakla ya da ince bir uçla **ikisini de saat yönünün
tersine** sonuna kadar çevir (yaklaşık 3/4 tur, zorlama). Böylece tutma süresi ~3 sn'ye, menzil
~3 m'ye iner. Kart açıldıktan sonra PIR 30–60 sn HIGH kalır (ısınma); bu normaldir.

## 2. Sistemi başlatma

Proje kökünde (`C:\Users\utkuu\Desktop\kampus-guvenlik`) PowerShell aç.

1. Telefonun hotspot'unu aç; laptop "Utku Telefon"a bağlansın.
2. Kartı USB ile tak (güç için). Kart hotspot'a kendisi bağlanır.
3. İsteğe bağlı: veritabanını temizle. Önce yedek alır, sonra onay ister:

```powershell
backend\venv\Scripts\python scripts\db_sifirla.py
```

4. Sistemi başlat. Gerçek kart `dugum1` olduğu için sahte üreteç yalnızca diğer iki düğümü çalıştırır:

```powershell
scripts\baslat.bat dugum2,dugum3
```

5. Panelde (https://localhost:8000) Siber-Fiziksel → **Tanıklar** kartında `dugum1`'e bak:
   - İlk 30 sn rozet **Kalibrasyon** gösterir. Bu sürede **odadan çık** (1 dk); odada
     hareketsiz oturmak yetmez.
   - Sonra rozet "İzleniyor", kalite satırı **iyi** olmalı: örnek ≈ 49–50/50, RSSI −50…−70 dBm.
   - Eşik **0,85'in üstündeyse** kalibrasyon kirlenmiştir (odada biri vardı): "0" butonuna yeniden
     bas, odadan çık.
   - Kalite "zayıf" görünürse nedeni satırda yazar. Telefonu biraz yaklaştır ve yeniden kalibre
     et: kartın **"0" butonunu 3 sn basılı tut**.
6. Ölçüm komutları için ikinci bir PowerShell aç ve backend ortamını etkinleştir:

```powershell
backend\venv\Scripts\activate
```

## 3. Kalibrasyon oturumu (eşikleri sabitlemek için, ~20 dk)

Her senaryodan **5** deneme. Senaryoların nasıl yapılacağı 4. bölümde anlatılıyor; burada da
aynı şekilde yap.

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo yuruyus --tekrar 5 --ara 15
```

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo yavas --tekrar 5 --ara 15
```

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo cam --tekrar 5 --ara 15
```

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo bos --tekrar 5 --ara 15
```

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo pir_disi_rf_yolu --tekrar 5 --ara 15
```

```powershell
python scripts\tanik_deneme.py --oturum kalibrasyon --senaryo rf_disi_pir_alani --tekrar 5 --ara 15
```

Ardından eşikleri sabitle. Eşikler `results/tanik_esikler.json` dosyasına, özet karmasıyla
birlikte yazılır:

```powershell
python scripts\tanik_deneme.py --esikleri-sabitle
```

Bundan sonra eşik **değiştirilmez**. Test oturumu başladıktan sonra araç yeniden sabitlemeyi
reddeder.

## 4. Test oturumu (senaryo başına 50 deneme)

> **Her denemenin altın kuralı:** geri sayımda ve aradaki 15 sn'de **odanın dışında** (kapıda)
> bekle. Bir deneme, odaya / koniye **giriş** olayıdır:
> PIR deneme başlamadan önce seni görürse denemede 0 → 1 kenarı olmaz ve sonuç "kanıt yok" çıkar.
> Araç BAŞLA'dan önceki 8 sn'yi bağlam olarak kaydeder (karar penceresi geriye 6 sn bakar).

Her komut 50 denemeyi arka arkaya yapar. Ekranda "BAŞLA" görünce hareket et. "DUR" görünce
olduğun yerde kal (5 sn kuyruk), sonra aradaki 15 sn içinde kapının dışına çık. Yorulursan Ctrl+C ile durdur; o ana kadarki denemeler kaydedilmiş
olur. Kalanı için aynı komutu daha küçük bir `--tekrar` ile yeniden çalıştır.

### 4.1 `yuruyus`: normal yürüyüş (~40 dk)
- **Nerede:** yol A. PIR'ın önünden ve K–T hattının üstünden geçen yol, karttan ~1,5–2 m.
  Başlangıç ucu PIR konisinin **dışında** olsun (ör. kapının yanı).
- **Ne yap:** "BAŞLA"da koninin dışından girip yolun öbür ucuna normal hızda yürü, dön, geri gel.
  20 sn boyunca bunu tekrarla. "DUR"dan sonra 10 sn'lik arada başlangıç ucuna (koninin dışına) dön.
- **Beklenen:** doğrulandı.

```powershell
python scripts\tanik_deneme.py --senaryo yuruyus --tekrar 50 --ara 15
```

### 4.2 `yavas`: yavaş yürüyüş (~40 dk)
- **Nerede:** yine yol A.
- **Ne yap:** çok yavaş, küçük adımlarla yürü (bir adım ~1 sn). Kollarını sallama.
- **Beklenen:** doğrulandı. Bu senaryo RF'nin zorlandığı durumu ölçer.

```powershell
python scripts\tanik_deneme.py --senaryo yavas --tekrar 50 --ara 15
```

### 4.3 `cam`: cam/kavanoz körleme (~40 dk) — saldırı vekili
- **Hazırlık:** şeffaf bir cam bardak ya da plastik kavanozu PIR kubbesinin üstüne **tamamen
  kapatacak** şekilde ters koy. Kenarında boşluk kalmasın.
- **Nerede:** yol A, PIR'ın görmesi gereken yerde.
- **Ne yap:** normal yürüyüş, yuruyus ile aynı.
- **Beklenen:** RF uyuşmazlığı (PIR 0, RF hareket). Notu kaydet:

```powershell
python scripts\tanik_deneme.py --senaryo cam --tekrar 50 --ara 15 --not "cam bardak"
```

- Bitince kavanozu **kaldır** ve panelde PIR'ın yeniden hareket gördüğünü kontrol et.

### 4.4 `bos`: boş oda (~40 dk)
- **Ne yap:** komutu ver, geri sayımda **odadan çık**, kapıyı kapat. 50 deneme yaklaşık 35 dk
  sürer, sonra dön. Odada kalman gerekirse K–T hattından uzak bir köşede hareketsiz otur ve
  bunu nota yaz.
- **Beklenen:** kanıt yok (yanlış hareket yok).

```powershell
python scripts\tanik_deneme.py --senaryo bos --tekrar 50 --geri-sayim 20 --not "oda boş, kapı kapalı"
```

### 4.5 `pir_disi_rf_yolu`: PIR'ın görmediği RF yolu (~40 dk)
- **Nerede:** yol B. Kartın **arkasından** ya da PIR konisinin dışından geçen, ama K–T hattını
  kesen yol.
- **Ne yap:** normal yürüyüş.
- **Beklenen:** RF uyuşmazlığı. Bu **saldırı değildir**; kapsama farkını ölçer ve raporda
  "zararsız uyuşmazlık" diye ayrı sayılır.

```powershell
python scripts\tanik_deneme.py --senaryo pir_disi_rf_yolu --tekrar 50 --ara 15
```

### 4.6 `rf_disi_pir_alani`: RF'nin zayıf olduğu PIR alanı (~40 dk)
- **Nerede:** köşe C. PIR'ın gördüğü, ama K–T hattından olabildiğince uzak bir nokta (karttan
  3–4 m, telefonun ters tarafı).
- **Ne yap:** "BAŞLA"da köşeye gir, 2–3 sn kollarını salla ya da yerinde birkaç adım at, sonra
  hareketsiz kal.
- **Beklenen:** PIR uyuşmazlığı (kapsama farkı, zararsız).

```powershell
python scripts\tanik_deneme.py --senaryo rf_disi_pir_alani --tekrar 50 --ara 15
```

## 5. Boş oda izleme (60 dk)

Saat başı yanlış alarm oranını ölçer. Komutu ver, odadan çık, 60 dk sonra dön:

```powershell
python scripts\tanik_deneme.py --bos-izleme 60
```

## 6. Rapor

Rapor her komuttan sonra kendiliğinden güncellenir. Yalnızca raporu üretmek için:

```powershell
python scripts\tanik_deneme.py --rapor
```

`results/tanik_olcum.md` dosyasında şunlar olur:

- Senaryo × çıktı karışıklık matrisi.
- TPR, FPR ve precision, iki tanımla: sensör düzeyi ve saldırı düzeyi.
- Sıfır hata görülen oranlarda "3/n kuralı" ile %95 üst sınır.
- Gecikmeler (medyan, P95, maks): CSI → skor, skor → backend ve toplam, ayrı ayrı.
- Boş odada saat başı yanlış alarm.
- Sentetik hayalet tablosu ("yazılım doğrulaması", gerçek saldırı değildir).

Sonuçları rapor Tablo X.9'a (`docs/RAPOR_SIBER_FIZIKSEL.md`) ben aktarırım.

## 7. Sorun giderme

| Belirti | Ne yap |
|---|---|
| Rozet "Tanık zayıf", "CSI örneği az" | Telefonu karta yaklaştır, hotspot'ta başka cihaz çok veri çekmesin; yeniden kalibre et ("0" 3 sn) |
| Araç "Kalibrasyon sürüyor" deyip çıkıyor | Rozet "İzleniyor" olunca komutu yeniden ver |
| Rozet "Kalibrasyon" uzun sürüyor, sonra "geçersiz" | Kalibrasyon sırasında PIR hareket görüyor; odadan çık. 60 sn sonra kendisi yeniden dener |
| Oda boşken PIR hep HIGH | Tutma süresi uzun ya da görüş alanında ısı kaynağı var: "PIR ayarı" bölümü; PIR'ı kalorifer/pencere/perdeden çevir |
| Eşik 0,85'in üstünde | Kalibrasyonda odada biri vardı; odadan çıkarak yeniden kalibre et |
| Yürürken RF eşiği geçmiyor | Yol hattı kesmiyor: telefonu, yürüme yolu kart ile telefonun tam arasından geçecek biçimde koy |
| Denemeler "kanıt yok" çıkıyor | PIR deneme başlamadan HIGH olmuş: geri sayımda odanın dışında bekle |
| Araç "Test oturumu denemeleri var: eşikler değiştirilemez" | Bu beklenen bir uyarıdır: eşikler sabittir. Yeni bir ölçüm dizisi için önce bana sor |
| Araç "Test oturumu sabit eşik ister" diyor | Önce 3. bölümü tamamla (`--esikleri-sabitle`) |
| Panelde `dugum1` çevrimdışı | Kartın hotspot'a bağlı olduğunu kontrol et; USB'yi çıkar-tak |
