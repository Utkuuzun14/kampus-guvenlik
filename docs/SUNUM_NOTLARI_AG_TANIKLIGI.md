# Sunum notları — Ağ Tanıklığı (3–4 dk)

Komisyon sunumunda README "Sunum senaryosu" 7. adımın konuşma akışı. Ekranda: panel →
Siber-Fiziksel → **Tanıklar** kartı (örnek görüntü: `docs/ekran/taniklar_karti_20261219.png`).

## Hazırlık (sunumdan önce, ~5 dk)

- Kurulum evdekiyle aynı: PIR breadboard kenarına bantlı, telefona doğru hafif aşağı bakıyor;
  telefon (erişim noktası) karttan **45 cm**, sabit. Kâğıt tüp maske isteğe bağlı.
- PIR'ın iki turuncu vidası saat yönünün tersine çevrili olmalı (19.12'de yapıldı; kart aynı
  modülse dokunma).
- **Salonda kalibrasyon yapılmaz:** kalibrasyon evde bir kez yapıldı, kartın hafızasında
  (firmware 1.5.1). Kartı tak, ~20 sn hattan ve PIR'ın önünden uzak dur → rozet "İzleniyor",
  "Kalibrasyon: kayıtlı · <ev tarihi> · ortama uygun". Sonra kartı ve telefonu kımıldatma.
- Hayalet ve körleme simülasyonları için sahte üreteç açık olsun
  (`scripts\baslat.bat dugum2,dugum3`).

## Konuşma akışı

**1. Problem (30 sn).** "Önceki adımda mesajları imzaladık: sahte mesaj artık kural motoruna
giremiyor. Ama imza yalnızca mesajın *kaynağını* korur. Sensörün gördüğü şeyi korumaz.
PIR'ın önüne şeffaf bir kavanoz koyarsam kart doğru imzayla 'hareket yok' der ve bu mesaj
geçerlidir. Sensörün kendisine yapılan saldırıyı imza yakalayamaz."

**2. Fikir (40 sn).** "Bu yüzden ikinci bir tanık ekledik. Kartın zaten kullandığı Wi-Fi
bağlantısından, kanal durum bilgisi (CSI) ile bir hareket skoru üretiyoruz. PIR ısıyı görür;
Wi-Fi tanığı insan vücudunun radyo sinyalini bozmasını görür. Farklı fiziksel prensipler:
cam ve ışık radyo yayılımını değiştirmez, insan vücudu değiştirir. Ek donanım yok, aynı kart."
→ Tanıklar kartını göster: mavi eğri RF skoru, kesikli çizgi kalibrasyonla bulunan eşik,
altında ölçüm kalitesi (örnek sayısı, sinyal gücü, kalibrasyon kimliği). "Kalite bilgisi de
imzalı; kalite düşükse sistem 'hareket yok' demiyor, 'tanık zayıf' diyor."

**3. Canlı: normal hareket (30 sn).** Kart–telefon hattından geç. RF eğrisi eşiği aşar, PIR
bloğu yanar, rozet **Doğrulandı**; olay akışındaki hareket olayında "Tanık: doğrulandı".

**4. Canlı: körleme (45 sn).** PIR'ın önüne cam/kavanoz koy, hattın içinde ~10 sn yürü. PIR 0,
RF hareket → rozet **RF uyuşmazlığı**, olay akışında *bilgi* kaydı. "Tek uyuşmazlık teşhis
değil. PIR ile Wi-Fi aynı alanı kapsamıyor; kapsama farkı da uyuşmazlık üretir. Bu yüzden
alarm vermiyoruz, sayıyoruz: 10 dakikada üç kez olursa *olası PIR körleme* uyarısı
(ATT&CK T0815). Yanında ağa yeni bir cihaz bağlanır ve mesai dışıysa kritik *fiziksel sızma
şüphesi* olur." Zaman darsa tırmanmayı simülasyonla göster:
`python scripts/senaryo.py korleme dugum3` → 3. kayıtta **sensor_korleme** (orta, T0815).

**5. Simülasyon: hayalet hareket (30 sn).** "Tersini de yapabilir: PIR'a dışarıdan sahte hareket
gösterilebilir. Bunu gerçek kartta lazerle denemedik, simüle ediyoruz." Ekranda betiğin
"SİMÜLASYON" yazısını göster: `python scripts/senaryo.py hayalet dugum2` → 3 bilgi kaydı,
sonra **hayalet_hareket** (orta, T0832).

**6. Dürüst kapanış (30 sn).**
- "Bu bir teşhis değil, güven etiketi. Tanık alarmı bastırmaz, yalnızca 'ikinci kaynak da
  gördü mü' bilgisini ekler."
- "802.11bf standardını uygulamadık; aynı fikrin tek kartlık, ek donanımsız bir uygulaması."
- "RF tanığı kuruluma duyarlı: erişim noktasının yeri ve kalibrasyonda hattın boş olması
  sonucu değiştiriyor. Bunu ilk denemelerde ölçerek gördük. Kalibrasyonu evde yapıp kartın
  hafızasına kaydediyoruz; kart açılışta kayıtlı eşiğin bu ortama uyup uymadığını kendisi
  denetliyor, uymuyorsa tanık 'zayıf' olur ve sahte uyuşmazlık üretmez."
- "Wi-Fi tanığı da hedef alınabilir; sızma şüphesi bu yüzden üç bağımsız işareti birlikte
  arar." Ölçüm sonuçları hazırsa Tablo X.9'u göster; değilse "gerçek kart ölçümleri sürüyor,
  karar mantığı 11 otomatik testle (T27–T37) doğrulandı" de.

## Olası sorular

| Soru | Kısa cevap |
|---|---|
| Neden kamera değil? | Mahremiyet ve maliyet; Wi-Fi tanığı ek donanım istemez, görüntü kaydetmez. |
| Saldırgan Wi-Fi'yi de bozarsa? | O zaman kalite düşer ve "tanık zayıf" olur; sistem bunu "hareket yok" saymaz. Kalan risk raporda (X.9). |
| Eşik nasıl belirleniyor? | Evde bir kez 30 sn, hat ve PIR alanı boşken: medyan + 4 × 1,4826 × MAD (aykırı değerlere dayanıklı yayılım). PIR'ın hareket gördüğü pencereler kalibrasyona alınmaz. Sonuç kartın hafızasına kaydedilir. |
| Burada kalibrasyon yapmadınız, eşik bu salona uyuyor mu? | Kart açılışta denetliyor: 10 ardışık sakin saniyede skor eşiğin altındaysa "ortama uygun"; 60 sn'nin %75'inde eşik üstündeyse "uymuyor" der ve tanık karar vermez (panelde uyarı). |
| Yanlış alarm oranı? | Ölçüm hazırsa Tablo X.9. Değilse: ölçüm yöntemi ve rehber hazır, deneme birimli, eşikler kalibrasyon oturumunda sabitleniyor. |
| Gecikme? | Kart her mesaja pencere süresi, hesap süresi ve zaman damgası yazıyor; araç CSI → skor → sunucu gecikmesini ayrı ayrı ölçüyor. |
