# Sunum günü kontrol listesi

README "Sunum senaryosu" (0–9. adımlar) için sabah hazırlığı. Komutlar proje kökünden, backend
venv aktifken (`backend\venv\Scripts\activate`) çalıştırılır. Okul ağı **kullanılmaz**.

## Bir gün önce

- [ ] Kartta **firmware 1.5.1** var ve **kalibrasyon evde yapıldı** (sunum salonunda kalibrasyon
      yapılmaz). Kurulum: PIR breadboard kenarına bantlı, telefona doğru hafif aşağı bakıyor;
      telefon karttan 45 cm, sabit. Kartı çıkar-tak: Tanıklar kartında
      "Kalibrasyon: **kayıtlı** · <ev tarihi>" ve ~20 sn sonra "ortama uygun" görünmeli.
      Breadboard ve telefonun yerini (45 cm) bantla ya da ölçüyle işaretle.
- [ ] Ağ Tanıklığı ölçümü yapıldıysa rapor Tablo X.9 dolu (`results/tanik_olcum.md`); değilse
      sunumda "ölçüm sürüyor, karar mantığı T27–T33 ile doğrulandı" denir.
- [ ] Tam test paketi yeşil: `python scripts/test_senaryolari.py` (üreteç ve nöbetçi kapalıyken).
- [ ] Laptop şarjlı, kartın USB kablosu, breadboard (PIR bantlı), 45 cm ölçü (cetvel/ip),
      ikinci telefon ("yabancı cihaz" için), cam bardak/kavanoz (körleme) çantada.

## Sunum sabahı (~20 dk)

1. [ ] Telefonda **Kişisel Erişim Noktası** açık, "Uyumluluğu En Üst Düzeye Çıkar" açık (2,4 GHz).
       Laptop "Utku Telefon"a bağlı (yurt/okul ağına değil).
2. [ ] Veritabanını sıfırla (yedek alır, onay ister): `python scripts/db_sifirla.py`
3. [ ] Ağ nöbetçisine bilinen cihazları öğret: ikinci telefonun Wi-Fi'ı **kapalıyken**
       `python scripts/ag_nobetcisi.py --ogren 240`. Deneme yaptıysan:
       `python scripts/ag_nobetcisi.py --uyarilanlari-sifirla`.
4. [ ] Sistemi başlat (gerçek kart dugum1 olduğu için **mutlaka** `dugum2,dugum3`):
       `scripts\baslat.bat dugum2,dugum3`
5. [ ] **Breadboard'u koy, telefonu 45 cm'e koy, kartı tak.** Salonda kalibrasyon adımı **yok**:
       kart evdeki kayıtlı kalibrasyonla başlar. ~20 sn hattan ve PIR'ın önünden uzak dur, sonra
       Tanıklar kartına bak: rozet **İzleniyor**, kalibrasyon kaynağı **kayıtlı** (ev tarihi),
       "ortama uygun", kalite **iyi**. Sonra kartı ve telefonu kımıldatma.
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
| Rozet "Tanık zayıf", "kayıtlı kalibrasyon denetleniyor" | Normal (açılışta ~20 sn). Hattın ve PIR'ın önünden çekil, bekle |
| "Kalibrasyon ortama uymuyor olabilir" | Telefon 45 cm'de mi, breadboard evdeki gibi mi, yakında metal/laptop var mı: düzelt, kartı çıkar-tak. Sürerse son çare "0" 3 sn (30 sn hat ve PIR alanı boş) |
| Kalibrasyon kaynağı "yeni" (kayıtlı değil) | Kartın kaydı yok/silinmiş: 30 sn kalibrasyon kendiliğinden yapılır, hattan uzak dur; sonraki açılışta "kayıtlı" olur |
| Rozet "Tanık zayıf" (başka neden) | Telefonu biraz yaklaştır; nedeni kalite satırında yazar |
| Oda boşken PIR hep HIGH | PIR'ı ısı kaynağından (kalorifer, pencere) çevir; 30–60 sn açılış ısınmasını bekle |
| Kartın uygulaması bozuldu | `firmware/README.md` "Geri dönüş": `firmware-1.5.0.bin` yedeğini yaz |
| Panel sertifika uyarısı | `docs/GUVENLIK.md`, "Tarayıcının CA'ya güvenmesi" |
