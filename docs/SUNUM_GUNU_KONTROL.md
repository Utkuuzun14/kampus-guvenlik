# Sunum günü kontrol listesi

README "Sunum senaryosu" (0–9. adımlar) için sabah hazırlığı. Komutlar proje kökünden, backend
venv aktifken (`backend\venv\Scripts\activate`) çalıştırılır. Okul ağı **kullanılmaz**.

## Bir gün önce

- [ ] Ağ Tanıklığı ölçümü yapıldıysa rapor Tablo X.9 dolu (`results/tanik_olcum.md`); değilse
      sunumda "ölçüm sürüyor, karar mantığı T27–T33 ile doğrulandı" denir.
- [ ] Tam test paketi yeşil: `python scripts/test_senaryolari.py` (üreteç ve nöbetçi kapalıyken).
- [ ] Laptop şarjlı, kartın USB kablosu, ikinci telefon ("yabancı cihaz" için), cam bardak/kavanoz
      (körleme) çantada.

## Sunum sabahı (~20 dk)

1. [ ] Telefonda **Kişisel Erişim Noktası** açık, "Uyumluluğu En Üst Düzeye Çıkar" açık (2,4 GHz).
       Laptop "Utku Telefon"a bağlı (yurt/okul ağına değil).
2. [ ] Veritabanını sıfırla (yedek alır, onay ister): `python scripts/db_sifirla.py`
3. [ ] Ağ nöbetçisine bilinen cihazları öğret: ikinci telefonun Wi-Fi'ı **kapalıyken**
       `python scripts/ag_nobetcisi.py --ogren 240`. Deneme yaptıysan:
       `python scripts/ag_nobetcisi.py --uyarilanlari-sifirla`.
4. [ ] Sistemi başlat (gerçek kart dugum1 olduğu için **mutlaka** `dugum2,dugum3`):
       `scripts\baslat.bat dugum2,dugum3`
5. [ ] Kartı tak; telefonu kartla aynı yüksekliğe ~2 m uzağa koy, PIR bu hatta baksın.
       **1 dk uzaklaş** → Tanıklar kartında rozet "İzleniyor", kalite **iyi**, eşik **≤ 0,85**.
       Değilse "0" butonuna 3 sn bas, yeniden uzaklaş. Sonra kartı ve telefonu kımıldatma.
6. [ ] Panel (https://localhost:8000): bir sekmede admin, gizli pencerede operatör girişi.
       "Aktif düğüm 3/3", dugum1 kartı çevrimiçi, Ağ kartı "Dinliyor".
7. [ ] Güvenlik modu **Otomatik**. E-posta bildirimi için `backend/.env` dolu.

## Sunum sırasında dikkat

- Hiçbir betiği **dugum1** adına çalıştırma (imza sayacı ileri atılır, kartın mesajları
  "tekrar oynatma" olur). Senaryolar: `dugum2` / `dugum3`, testler `test_dugum`.
- 5. adımda (fiziksel sızma) sahte üreteci kapat, bitince
  `python scripts/sahte_veri.py --dugumler dugum2,dugum3` ile yeniden aç.
- Ağ Tanıklığı konuşma akışı: `docs/SUNUM_NOTLARI_AG_TANIKLIGI.md`.

## Bir şey ters giderse

| Belirti | Ne yap |
|---|---|
| Kart bağlanmıyor ("bilinen ağ yok") | Hotspot açık mı, 2,4 GHz uyumluluğu açık mı; kartı çıkar-tak |
| dugum1 mesajları "tekrar oynatma" | Bir betik dugum1 adına yayın yaptı: admin panelinden dugum1 imza sayacını sıfırla |
| Rozet "Tanık zayıf" | Telefonu biraz yaklaştır, "0" ile yeniden kalibre et |
| Oda boşken PIR hep HIGH | PIR'ı ısı kaynağından (kalorifer, pencere) çevir; 30–60 sn açılış ısınmasını bekle |
| Kartın uygulaması bozuldu | `firmware/README.md` "Geri dönüş": `firmware-1.5.0.bin` yedeğini yaz |
| Panel sertifika uyarısı | `docs/GUVENLIK.md`, "Tarayıcının CA'ya güvenmesi" |
