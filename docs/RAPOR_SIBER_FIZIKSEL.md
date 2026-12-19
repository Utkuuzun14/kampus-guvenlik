# Rapor Bölümü: Siber-Fiziksel Güvenlik Katmanı

> Rapora aktarılacak metin taslağı (14 Aralık 2026). Bölüm ve tablo numaraları raporun
> genel numaralandırmasına göre değiştirilmelidir. Veriler: `docs/RAPOR_VERILERI.md` §14–§15,
> `docs/TEST_SONUCLARI.md`, `results/`.

## X.1 Amaç ve kapsam

Sistem odaları hem fiziksel hem siber saldırıya açık alanlardır: bir saldırgan odaya girip ağa
izinsiz bir cihaz bağlayabilir ya da ele geçirdiği bir sensör düğümü üzerinden sahte ölçüm
göndererek gerçek bir tehlikeyi gizleyebilir. Fiziksel güvenlik sistemleri ile ağ güvenliği
araçları çoğunlukla ayrı çalıştığından bu iki tür olay birlikte değerlendirilmez.

Bu bölümde, proje kapsamında geliştirilen sensör tabanlı izleme sistemine eklenen
**siber-fiziksel güvenlik katmanı** anlatılmaktadır. Katmanın üç hedefi vardır:

1. Fiziksel olayları (hareket) ağ olaylarıyla (ağa yeni cihaz katılması) ilişkilendirerek
   **fiziksel sızmayı** tek bir yüksek güvenilirlikli alarm olarak tespit etmek.
2. Sensör düğümlerinden gelen mesajların **bütünlüğünü ve tazeliğini** doğrulayarak sahte ya da
   yeniden oynatılmış ölçümlerin karar mekanizmasına girmesini engellemek.
3. İmzası geçerli olsa bile **fiziksel olarak olanaksız** ölçümleri işaretlemek.
4. Hareket sensörünün **gördüğünü** farklı fiziksel prensiple çalışan ikinci bir tanıkla
   (Wi-Fi CSI) karşılaştırarak sensöre yönelik fiziksel saldırılara (sahte hareket enjeksiyonu,
   körleme) işaret eden tekrarlayan uyuşmazlıkları ortaya çıkarmak.

Tüm tespitler MITRE ATT&CK teknik kimlikleriyle etiketlenir: ağ olayları için Enterprise
matrisi, süreç verisine yönelik saldırılar için ATT&CK for ICS.

## X.2 Mimari

```
 ESP32-S2 düğümü (PIR, MQ-2, alev)            Ağ nöbetçisi (laptop, pasif ARP/DHCP)
   firmware 1.4.0: HMAC-SHA256 + sayaç           scapy ile yalnızca dinler
        │ MQTT / TLS 1.2, 8883                        │ MQTT / TLS 1.2, 8883
        └──────────────────► Mosquitto (ACL) ◄────────┘
                                   │ 127.0.0.1
                     FastAPI backend
          ┌──────────────┬─────────┴─────────┬────────────────────┐
     Bütünlük        Fiziksel            Kural motoru        Korelasyon
     denetimi        tutarlılık          (eşik, histerezis,  (yangın teyidi,
     (imza, sayaç)   (şüpheli veri)      güvenlik modu)      fiziksel sızma)
          └──────────────┴─────────┬─────────┴────────────────────┘
                     SQLite (olaylar + ATT&CK kimliği)
                                   │ HTTPS + WebSocket, e-posta
                     React komuta paneli ("Siber-Fiziksel" bölümü)
```

**Şekil X.1** Siber-fiziksel katmanın veri akışı. Bir sensör mesajı önce bütünlük denetiminden,
ardından fiziksel tutarlılık denetiminden geçer; ancak bundan sonra kural motoruna girer.

## X.3 Ağ nöbetçisi ve fiziksel sızma korelasyonu

Ağ nöbetçisi, sistem odasındaki bilgisayarın Wi-Fi arayüzünde ARP ve DHCP trafiğini **pasif**
olarak dinler; ağa hiçbir paket göndermez ve yalnızca yapılandırılan alt ağda çalışır. Üç tür
olay üretir (Tablo X.1). Öğrenme modunda görülen cihazlar "bilinen" listesine alınır; tam MAC
adresleri yalnızca yerel veritabanında tutulur, panelde ve e-postada maskelenir
(`aa:bb:cc:xx:xx:xx`).

**Fiziksel sızma kuralı:** bir sensör düğümünde hareket olayı ile ağda yeni cihaz olayı, sıra
fark etmeksizin 120 saniye içinde oluşursa iki olay bileşik ve **kritik** bir "fiziksel sızma"
olayına dönüştürülür. Gerekçe: iki olay tek başına zararsız olabilir (izinli personel odaya
girer, misafir telefonu ağa bağlanır), ancak birlikte ve özellikle mesai dışında oluşmaları
güçlü bir saldırı belirtisidir. Mesai dışındaki sızmalar ayrıca vurgulanır ve e-posta bekleme
süresinden muaftır.

**Tablo X.1** Ağ olayları ve ATT&CK (Enterprise) eşlemesi

| Olay | Koşul | Seviye | ATT&CK |
|---|---|---|---|
| Yeni cihaz | Bilinen listesinde olmayan MAC | orta | T1200 Hardware Additions |
| ARP zehirleme | IP'nin MAC'i değişti / ağ geçidinin MAC'i değişti / bir MAC çok IP / gratuitous ARP seli | kritik | T1557.002 ARP Cache Poisoning |
| Ağ taraması | Bir MAC'ten 10 sn'de ≥ 15 hedefe ARP isteği | yüksek | T1018 Remote System Discovery |
| Fiziksel sızma | Hareket + yeni cihaz, 120 sn | kritik | T1200 |

**Gerçek deneme** (13.12.2026, telefon erişim noktası, gerçek kart): PIR hareketinden sonra
ikinci bir telefon ağa bağlandığında yeni cihaz olayı ilk DHCP paketinden **22–32 ms**, fiziksel
sızma alarmı **38–48 ms** sonra panelde görüldü; e-posta bildirimi alındı. 60 dakikalık sürekli
izlemede kopma, mesaj kaybı ve ağ tarafında yanlış alarm görülmedi (1200/1200 ölçüm turu).

## X.4 Mesaj bütünlüğü: imza ve tekrar oynatma koruması

### X.4.1 Problem

Düğümler broker'a TLS ile bağlanır ve her düğümün yalnızca kendi konusuna yazabildiği bir
erişim listesi (ACL) vardır. Ancak TLS yalnızca **kanalı** korur, mesajın **kaynağını** korumaz:
bir düğümün MQTT parolası ele geçirildiğinde saldırgan o düğüm adına geçerli bir bağlantı kurup
örneğin "duman = 0" yayınlayabilir ya da daha önce yakaladığı gerçek bir mesajı yeniden
gönderebilir. Broker ve backend bu mesajları gerçek ölçümden ayıramaz.

### X.4.2 Yöntem

Her mesaj, düğüme özel bir anahtarla **HMAC-SHA256** kullanılarak imzalanır. İmzalanan veri,
mesajın konusunu ve yükünü kapsar; yükün içinde **monoton artan bir sayaç** ve zaman damgası
bulunur:

```
gövde = {"dugum":"dugum1","sensor":"duman","deger":181,"zaman":1797250820,"sayac":40213}
imza  = HMAC-SHA256(K_dugum1, konu || "\n" || gövde)
yük   = {..., "sayac":40213, "imza":"3f9c…"}        (imza her zaman son alandır)
```

Alıcı imzayı yükün sonundan ayırır ve kalan gövdeyi **bayt bayt** doğrular; JSON yeniden
üretilmediği için alan sırası ya da boşluk farkı doğrulamayı etkilemez.

**Anahtar yönetimi.** Sunucuda tek bir ana anahtar bulunur; her düğümün anahtarı bundan
türetilir: `K_dugum = HMAC-SHA256(K_ana, "kampus-imza-v1|" + dugum)`. Karta yalnızca kendi
anahtarı yazılır. Böylece bir kartın belleği okunsa bile başka bir düğüm adına imza atılamaz.
Anahtarlar kurulum betiğiyle üretilir, ekrana yazdırılmaz ve sürüm kontrolüne girmez.

**Sayaç.** Backend, her düğümden kabul ettiği son sayacı saklar; sayacı bundan büyük olmayan
mesajı **tekrar oynatma** olarak reddeder. Sayacın kart yeniden başladığında sıfırlanmaması
gerekir, ancak her mesajda flash belleğe yazmak (dakikada ~62 mesaj) bellek hücrelerini
yıpratır. Çözüm olarak NVS'de sayacın kendisi değil bir **üst sınır** tutulur: sayaç bu sınıra
ulaştığında sınır 1000 ileri yazılır (~16 dakikada bir yazma). Kart açıldığında sayaç saklanan
sınırdan başlar. Önceki çalışmada kullanılmış her değer bu sınırın altında olduğundan, ani
elektrik kesintisinde bile sayaç geri gitmez; bedeli en fazla 1000 değerin atlanmasıdır.

**LWT istisnası.** MQTT'nin "son vasiyet" (LWT) mesajı bağlantı kurulurken broker'a bırakılır ve
kart koptuğunda yayınlanır; dolayısıyla sayacı sonraki mesajlardan küçüktür. Kart bağlandığında
gönderdiği "çevrimiçi" mesajında LWT'nin sayacını bildirir; backend LWT'yi yalnızca bu sayaçla ve
bir kez kabul eder.

**Karar.** Doğrulama kural motorundan **önce** yapılır (Tablo X.2). Reddedilen mesaj kural
motoruna ve ölçüm geçmişine girmez; bunun yerine yüksek seviyeli bir güvenlik olayı üretilir.
Saldırganın sahte mesaj seliyle veritabanını ya da e-posta kutusunu doldurmasını önlemek için
aynı düğüm ve aynı tür için 30 saniyede en fazla bir olay yazılır, aradaki retler sayılır.
Kurulu sistemlerin kademeli geçişi için imza zorunluluğu düğüm bazında kapatılabilir; varsayılan
açıktır.

**Tablo X.2** Bütünlük kararları ve ATT&CK for ICS eşlemesi

| Durum | Koşul | Sonuç | ATT&CK for ICS |
|---|---|---|---|
| Kabul | İmza doğru, sayaç > son, zaman ±600 sn içinde | Kural motoruna girer | — |
| `imza_yok` | İmza alanı yok (zorunlu düğümde) | Red + yüksek olay | T1692.002 Unauthorized Message: Reporting Message |
| `imza_gecersiz` | İmza tutmuyor / anahtar yok / sayaç yok | Red + yüksek olay | T1692.002 |
| `tekrar_oynatma` | Sayaç ≤ son kabul edilen ya da zaman damgası eski | Red + yüksek olay | T1692.002 |
| Kopya | Broker'ın yeniden iletimi (MQTT DUP) | Sessizce atılır | — |

Sensör verileri bir süreç ölçümü olduğundan bu olaylar ATT&CK for ICS matrisine eşlenmiştir:
sahte, değiştirilmiş ya da yeniden oynatılmış ölçüm, operatöre ve kontrol mantığına yetkisiz bir
durum raporu göndermektir: T1692.002 Unauthorized Message: Reporting Message (ICS; taktikler Evasion
ve Impair Process Control). ATT&CK v19.0 (Nisan 2026) T0856 Spoof Reporting Message'ı kaldırıp
yerine bu tekniği koymuştur; değişiklik kaydı ve T0856 sayfasının T1692.002'ye yönlendirmesi
19.12.2026'da doğrulandı. Tekrar oynatma için daha önce kullanılan T0830 Adversary-in-the-Middle
hâlâ geçerli bir tekniktir, ancak saldırganın konumunu (araya girme) anlatır; sistemimiz bu konumu
değil, gelen mesajın kendisini gözlemlediği için gözlemlenen davranışa en yakın teknik
T1692.002'dir. T0830 olası bir ön koşul olarak metinde anılır, olaya yazılmaz.

## X.5 Fiziksel tutarlılık: şüpheli veri tespiti

İmza, mesajın **kimden** geldiğini kanıtlar ama **doğru** olduğunu kanıtlamaz: kartı ele geçirip
anahtarı da okuyan bir saldırgan geçerli imzalı sahte değer gönderebilir. Bu nedenle ikinci bir
savunma katmanı olarak, sensörün fiziksel özelliklerine aykırı ölçümler "şüpheli veri" olarak
işaretlenir. Bu denetim **alarmı bastırmaz**: ölçüm kural motoruna yine girer ve şüphe ayrı bir
olay olarak kaydedilir. Böylece arızalı bir sensör ya da saldırı nedeniyle gerçek bir yangın
alarmının yutulması önlenir.

Eşikler tahminle değil, gerçek kart verisinden türetilmiştir (Tablo X.3): 60 dakikalık temiz
hava kaydı (1192 okuma), bütan gazıyla yapılan donanım testi (752 okuma) ve çakmak gazıyla
yapılan iki gerçek test (525 ve 184 okuma; bkz. X.5.1).

**Tablo X.3** Gerçek MQ-2 verisinden gözlemler

| Gözlem | Değer |
|---|---|
| Temiz havada değer aralığı | 165–209 (standart sapma 5,5) |
| Temiz havada ardışık iki örnek arasındaki en büyük fark | 12 |
| Aynı değerin art arda en uzun tekrarı | 7 örnek (21 sn) |
| Gerçek gazda bir örnekte (3 sn) en büyük artış | +2845 (242 → 3087) |
| Gerçek gazda bir örnekte en büyük düşüş | −2336 (3716 → 1380, 17.12 çakmak testi; 15.12'de −1986, bütan testinde −1085) |
| Gerçek gazda bir örnekte en büyük oransal düşüş | %68 (2552 → 805) |

**Tablo X.4** Fiziksel tutarlılık kuralları

| Kural | Eşik | Türetme |
|---|---|---|
| Aralık dışı | Duman 0–4095 dışında ya da sayı değil; hareket/alev 0 ya da 1 değil | 12 bit ADC sınırı (donanım) |
| Olanaksız düşüş | Bir örnekte > 3000 | En hızlı gerçek oransal düşüş %68 ile tavandan (4095) bile ≈ 2800 düşülür; 1986 × 1,5 ile kuruldu (ilk sürümde 1085 × 1,5 ≈ 1650; bkz. X.5.1) |
| Olanaksız artış | Sınır yok | Gerçek gaz tam ölçeğin %69'unu tek örnekte geçti; sınır konsaydı gerçek yangın şüpheli sayılırdı |
| Donmuş sensör | 21 örnek aynı değer (doyma değeri 4095 hariç) | Gözlenen en uzun seri 7 × 3 |

Asimetrik kural, sensörün fiziğinden kaynaklanır: MQ-2'nin ısıtıcılı yarı iletken katmanı gaza
saniyeler içinde tepki verir, ancak gazın katmandan ayrılması genellikle daha yavaştır (bütan
testinde 3087'den 600'ün altına ~50 saniyede inmiştir). Bu nedenle ani bir yükseliş gerçek bir
olay olabilirken, yangın sürerken değerin tek örnekte normale "düşmesi" sahte ölçümün tipik
işaretidir. Ancak düşüşün ne kadar hızlı olabileceği deney koşuluna bağlıdır (X.5.1). Güncel
eşikle dört gerçek veri kümesinde de **hiç yanlış pozitif** oluşmamaktadır.

### X.5.1 Gerçek denemede bulunan yanlış pozitif ve eşik güncellemesi

İlk eşik (1650) yalnızca bütan testindeki en büyük düşüşten (−1085) türetilmişti. 15 Aralık
2026 gecesi gerçek kartla yapılan çakmak gazı testinde duman tek örnekte 3098'den 1112'ye
(−1986) düştü ve sistem bu gerçek ölçümü "şüpheli veri" olarak işaretledi. Kural alarmı
bastırmadığı için güvenlik açısından zarar oluşmadı, ancak operatöre yanlış bir "olası sahte
ölçüm" uyarısı gitti. Olası neden, çakmaktan çıkan gazın küçük bir bulut olması ve kaynak
çekilince sensör çevresinden daha hızlı dağılmasıdır.

Eşik aynı yöntemle, yeni gerçek veri eklenerek yeniden türetilmiştir: 1986 × 1,5 ≈ **3000**.
Gerçek veride görülen en hızlı oransal düşüş %64'tür; aynı oranla ölçeğin tavanından (4095)
bile en çok ≈ 2625 düşülür, bu da yeni eşiğin altındadır. Saldırı senaryosundaki 3300 → 120
(−3180) düşüş yeni eşikle de şüpheli sayılmaktadır. Bu bulgu iki sonuç doğurur: (1) veriden
türetilen eşikler, türetildikleri deneylerin koşullarıyla sınırlıdır ve yeni gerçek veriyle
yeniden doğrulanmalıdır; (2) eşik yükseldikçe kural yalnızca kaba sahte değerleri yakalar,
"makul" görünen sahte düşüşler tespit dışında kalır. Tutarlılık denetimi bu yüzden imzanın
yerine değil, yanında ikinci bir katman olarak konumlandırılmıştır.

Yeni eşik, 17 Aralık 2026 akşamı gerçek kartla yapılan üç çakmak gazı denemesiyle sınanmıştır
(184 okuma, tepe 3794). Bu denemede tek örnekte **3716 → 1380 (−2336)** düşüş ölçülmüştür: 15
Aralık'taki düşüşü geçen yeni gerçek rekor. Şüpheli veri olayı oluşmamış, eski eşik ise bu
denemede üç yanlış pozitif üretecekti. "En büyük düşüş × 1,5" kuralı artık 3550 verirdi; bu
değerde saldırı senaryosundaki −3180'lik düşüş tespit edilemezdi. Eşik 3000'de tutulmuş,
gerekçesi oransal bir üst sınıra dayandırılmıştır: gerçek veride bir örnekteki en hızlı düşüş
değerin %68'idir; ölçeğin tavanından başlayan bir düşüş bile bu oranla ≈ 2800'de kalır. Güvenlik
payı 1,5'ten 1,28'e inmiştir. Daha hızlı bir gerçek düşüş görülürse mutlak eşik yerine oransal
bir kurala (bir örnekte değerin belirli bir yüzdesinden fazla düşüş) geçilmesi gerekir.

## X.6 Ağ Tanıklığı: hareket sensörünün ikinci bir tanıkla karşılaştırılması

### X.6.1 Problem

İmza katmanı (X.4) mesajın kaynağını, tutarlılık denetimi (X.5) ölçümün fiziksel olarak mümkün
olup olmadığını denetler. İkisi de sensörün **gördüğü şeyin gerçek olup olmadığını** bilemez:
pasif kızılötesi (PIR) hareket sensörü uzaktan modüle ışık/ısıyla olmayan bir hareketi
"görmeye" zorlanabilir (PhantomMotion, NDSS 2026) ya da önü uzak kızılötesini geçirmeyen bir
cam veya şeffaf plastikle kapatılarak körleştirilebilir. Her iki durumda da kart doğru imzalı,
fiziksel olarak makul bir mesaj gönderir.

### X.6.2 Yöntem

Bu bölümde IEEE 802.11bf çalışmasıyla standartlaşan WLAN sensing (Wi-Fi algılama) yaklaşımını
düşük maliyetli siber-fiziksel güvenlikte araştırıyoruz. 802.11bf'nin tanımladığı algılama
oturumu ve ölçüm raporlama protokolleri bu çalışmada **uygulanmamıştır**; kart yalnızca sıradan
bir Wi-Fi bağlantısında üreticinin verdiği CSI'yi kullanır. Ek donanım kullanılmadan kartın kendi
Wi-Fi alıcısı, PIR'dan farklı fiziksel prensiple (kızılötesi yerine radyo yayılımı) çalışan ikinci
bir hareket tanığına dönüştürülmüştür. İki tanık aynı kartta, aynı güç ve aynı yazılımla çalışır;
bu nedenle birbirinden tümüyle bağımsız değildir (kartı ele geçiren ikisini birden etkiler).
ESP32-S2 her alınan pakette kanal durum bilgisini (CSI) verir: 64 alt taşıyıcının karmaşık
kazancı. İnsan vücudu odadaki radyo yayılımını değiştirdiğinden alt taşıyıcı genlikleri
dalgalanır; ışık ve cam ise radyo yayılımını belirgin biçimde değiştirmez. Kart ağ geçidine
50 Hz ping göndererek saniyede ~50 CSI örneği toplar (Adım 0 denemesi: 50 paket/sn, 0 kayıp).

Her 1 saniyelik pencerede genlikler paket ortalamasına bölünerek normalize edilir, ortanca
uzaklığın 3 katından uzak paketler atılır, her alt taşıyıcının standart sapması hesaplanır ve
51 alt taşıyıcının ortancası `skor = 1 − e^(−ham/0,10)` ile 0–1 aralığına taşınır. Açılışta (ya da
butonla) 30 saniyelik boş oda kalibrasyonu eşiği belirler: ortanca + 4 × 1,4826 × MAD (sağlam
istatistik; tek bir sıçrama eşiği bozmaz). PIR'ın son 4 sn içinde hareket gördüğü pencereler
kalibrasyona alınmaz; 120 sn içinde tamamlanamayan kalibrasyon "geçersiz" sayılıp 60 sn sonra
yeniden denenir. Skor, eşik ve ölçüm kalitesi (geçerli/beklenen örnek, RSSI medyanı, kalibrasyon
kimliği, yöntem) imzalı bir mesajla saniyede bir sunucuya gönderilir; kalite alanları da imza
kapsamındadır.

Sunucu iki tanığı şöyle karşılaştırır (Tablo X.8). Bir uyuşmazlık **teşhis değildir**: iki
tanığın kapsama alanı aynı değildir (aşağıda), sensörler arızalanabilir. Bu yüzden karar, tek
olayda kayıt düzeyinde kalır; şüphe ancak tekrar ve bağlamla yükselir (Tablo X.8b).

**Tablo X.8** Ağ Tanıklığı kararları

| Durum | Koşul | Tepki |
|---|---|---|
| Doğrulandı | PIR 0 → 1 ve ±3 sn (PIR'ın 3 sn turu dahil) içinde geçerli bir RF hareket örneği | Hareket olayı "tanık: doğrulandı" |
| PIR uyuşmazlığı | PIR 0 → 1, RF ölçüm kalitesi yeterli ve geçerli örneklerin hepsi sessiz | Bilgi kaydı; hareket olayı "tanık: uyuşmazlık" |
| RF uyuşmazlığı | RF ≥ 5 sn ardışık belirgin hareket, PIR o sürede hep 0 | Bilgi kaydı |
| Tanık zayıf | Pencerede geçerli CSI örneği beklenenin %60'ının altında, RSSI < −85 dBm, kalibrasyon yok/geçersiz ya da bağlantı/kalibrasyon yeni (ilk 10 sn) | Karar verilmez; **"hareket yok" denmez**, neden panelde gösterilir |
| Kanıt yok | Pencerede hiç RF örneği yok ya da kart eski sürüm | Karar verilmez |

**Tablo X.8b** Tırmanma

| Düzey | Koşul | Olay |
|---|---|---|
| Bilgi | Tek uyuşmazlık | `pir_uyusmazligi` / `rf_uyusmazligi` kaydı |
| Uyarı (orta) | Aynı türden 10 dk içinde ≥ 3 uyuşmazlık | `hayalet_hareket` / `sensor_korleme` (ATT&CK for ICS T0832 / T0815) |
| Kritik | Uyuşmazlık + 120 sn içinde ağda yeni cihaz + mesai dışı ya da gece modu | "Fiziksel sızma şüphesi" (T1200), "kesin teşhis değil, yerinde kontrol edin" |

Eşiklerin gerekçesi: kapsama farkından gelen yanlış uyuşmazlıklar seyrek ve rastgele olmalıdır;
10 dakikada üç tekrar bir saldırganın ya da kalıcı bir arızanın sürekliliğini ayırır. Kritik düzey
üç ayrı işaretin (iki tanığın çelişmesi, ağa yeni donanım, kimsenin olmaması gereken saat)
çakışmasını ister. Eşikler ön değerdir; ölçümle güncellenecektir (SOZLESMELER §4.4).

ATT&CK for ICS eşlemesi etki düzeyindedir: T0832 (Manipulation of View) ve T0815 (Denial of
View) operatörün süreç görüntüsünü hedefler; teknik sayfalarında fiziksel sensör geçmez. Tanık
bilinçli olarak **alarmı bastırmaz**: yanlış bir uyuşmazlık kararı gerçek bir girişi
susturmamalıdır.

**Kapsama farkı.** PIR yalnızca merceğinin gördüğü koniyi kapsar; RF tanığı kart ile erişim
noktası arasındaki yayılım yollarını ve çevresini görür (duvar arkası dahil olabilir, hattan uzak
köşeler zayıf). PIR'ın görmediği bir yolda yürümek RF uyuşmazlığı, RF'nin zayıf olduğu bir köşede
PIR'ın önünden geçmek PIR uyuşmazlığı üretebilir. Bu bir sınırlılıktır ve ölçümde ayrı
senaryolarla sayılır.

### X.6.3 Değerlendirme

Otomatik testler (T27–T33) imzalı RF mesajı ve sayaç, uyuşmazlık kararları, tanık zayıf, kanıt
yok, eski firmware, tırmanma (bilgi → uyarı → kritik şüphe) ve imzalı kalite alanlarını kapsar;
tamamı başarılıdır. Gerçek kartta ölçüm `scripts/tanik_deneme.py` ile yapılır. Deney birimi tek
bir **denemedir** (paket değil); senaryolar normal yürüyüş, yavaş yürüyüş, cam/kavanoz körleme,
boş oda, PIR'ın görmediği RF yolu ve RF'nin zayıf olduğu PIR alanıdır, senaryo başına hedef 50
deneme. Eşikler kalibrasyon oturumunda sabitlenip dosyaya kaydedilir; test oturumunda
değiştirilmez. Sıfır hata görülen oranlar için %95 üst sınır "3/n kuralı" ile verilir. Hayalet
hareket gerçek kartta üretilmez (lazer kullanılmaz); kayıtlı boş oda RF verisi üzerine sentetik
PIR kenarları eklenerek karar mantığı sınanır ve bu sonuç **yazılım doğrulaması** olarak ayrı
raporlanır.

**Tablo X.9** Ağ Tanıklığı ölçümleri (`results/tanik_olcum.md`)

| Gösterge | Sonuç |
|---|---|
| Gerçek harekette doğrulama oranı, TPR (yürüyüş / yavaş yürüyüş) | *ölçüm bekleniyor* |
| Gerçek harekette yanlış PIR uyuşmazlığı oranı | *ölçüm bekleniyor* |
| Körlemede RF uyuşmazlığı oranı (cam / kavanoz) | *ölçüm bekleniyor* |
| Kapsama farkı senaryolarında uyuşmazlık oranı | *ölçüm bekleniyor* |
| Boş odada saat başı yanlış alarm (60 dk) | *ölçüm bekleniyor* |
| Gecikme: CSI → skor / skor → sunucu / toplam (medyan, P95, maks) | *ölçüm bekleniyor* |
| Sentetik hayalet (yazılım doğrulaması) | *ölçüm bekleniyor* |

**Kurulum gözlemleri (19.12.2026, ölçüm değildir).** İlk gerçek kart denemeleri RF tanığının
kuruluma duyarlı olduğunu gösterdi. Yürüme yolu kart ile erişim noktası arasındaki hattı
kesmediğinde yürüyüş skoru boş odadan ayırt edilemedi (medyan 0,65'e karşı 0,64); yol hattı dik
kestiğinde geçişlerde skor 0,79–0,88'e çıktı, boşta ~0,59'da kaldı. Odada hareketsiz oturulan
kalibrasyonlarda eşik 0,90–0,93, oda boşken 0,82 oldu: nefes ve küçük kıpırtı CSI'yi
oynatmaktadır. PIR'ın tutma süresi uzunken kalibrasyon kendini "geçersiz" saydı (kalibrasyonu
PIR'ın hareket gördüğü pencerelerden koruyan kural beklendiği gibi çalıştı) ve denemelerde
0 → 1 kenarı oluşmadı. Bu yüzden ölçüm rehberine dört kurulum kuralı eklendi.

Maliyet: firmware 1.5.0 RAM %26,3, flash %69,3 (derleme çıktısı); CSI işleme ana döngüde
saniyede bir yapılır, geri çağırma yalnızca 128 baytlık kopya yapar. Kart saniyede bir ek imzalı
mesaj gönderir; imza sayacının kalıcı belleğe yazılma aralığı bu yüzden ~16 dakikadan ~8 dakikaya
iner.

## X.7 Kullanıcı arayüzü

Komuta paneline "Siber-Fiziksel" bölümü eklenmiştir. Bölümde ağ olayları, fiziksel sızmalar,
imza ve tekrar oynatma retleri ile şüpheli veri olayları tek bir zaman çizelgesinde ve ATT&CK
rozetleriyle gösterilir; rozetler ilgili teknik sayfasına bağlanır. Ayrıca düğüm başına
bütünlük sayaçları (imzalı kabul, imzasız kabul, imza reddi, tekrar oynatma) ve görülen ATT&CK
teknikleri listelenir. Yönetici rolündeki kullanıcı, bellek içeriği silinen bir kartın imza
sayacını panelden sıfırlayabilir. Ağ Tanıklığı için düğüm başına "Tanıklar" kartı PIR ile RF
skorunu son 60 saniyelik mini grafikte eşik çizgisiyle, ölçüm kalitesini (geçerli örnek oranı,
RSSI, kalibrasyon kimliği) ayrı bir satırda gösterir; geçersiz örnekler grafikte ayrı işaretlenir.
Rozet (Doğrulandı / PIR uyuşmazlığı / RF uyuşmazlığı / Tanık zayıf / Kanıt yok) dijital ikizdeki
düğüm etiketlerinde de görünür.

## X.8 Değerlendirme

### X.8.1 Saldırı senaryoları

Katmanın etkinliği, yalnızca yerel broker'a bağlanan ve bir test hesabı kullanan bir saldırı
betiğiyle ölçülmüştür. Süre, saldırgan mesajının yayınlanmasından olayın panele (WebSocket)
ulaşmasına kadar geçen zamandır.

**Tablo X.5** Saldırı senaryoları ve sistemin tepkisi

| Senaryo | Sistemin tepkisi | Süre |
|---|---|---|
| İmzasız sahte "duman = 0" | Reddedildi, `imza_yok` (yüksek, T0856); değer ölçüm geçmişine girmedi | 22 ms |
| Yanlış anahtarla imzalı "duman = 0" | Reddedildi, `imza_gecersiz` (yüksek, T0856) | 10 ms |
| Gerçek bir mesajın tekrar oynatılması | İlk mesaj kabul, tekrar reddedildi, `tekrar_oynatma` (yüksek, T0830) | 12 ms |
| Tek örnekte 3300 → 120 düşüş (imza geçerli) | `supheli_veri` (orta, T0856); normale dönüş olayı da işlendi | 18 ms |
| Duman = 5000 (imza geçerli) | `supheli_veri` (orta, T0856); eşik alarmı da oluştu | 36 ms |

*Not (19.12.2026):* Bu tablodaki teknik kimlikleri ölçümün yapıldığı günkü eşlemedir. ATT&CK v19.0'da T0856 kaldırılıp T1692.002 Unauthorized Message: Reporting Message ile değiştirildiği için aynı olaylar artık T1692.002 olarak kaydedilir (gerekçe `docs/SOZLESMELER.md` §4.2).

Beş senaryonun tamamında beklenen tepki 40 ms'nin altında oluşmuş, reddedilen değerler karar
mekanizmasına girmemiş ve şüpheli veri alarmları bastırmamıştır. Saldırı betiği bu bilgisayar
dışındaki adreslere bağlanmayı reddeder.

### X.8.2 Otomatik testler

**Tablo X.6** Siber-fiziksel katmanın testleri

| Test | Kapsam | Sonuç |
|---|---|---|
| T22 | Ağ olayları ve ATT&CK etiketleri (simüle) | 11/11 |
| T23 | Fiziksel sızma korelasyonu (iki sıra) | 7/7 |
| T24 | İmza ve tekrar oynatma (birim + canlı) | 24/24 |
| T25 | Fiziksel tutarlılık (gerçek veri + canlı; 17.12.2026, eşik 3000, 3098 → 1112 ve 3716 → 1380 şüpheli değil vakaları dahil) | 20/20 (ilk sürüm 15/15) |
| T26 | Saldırı demosu uçtan uca | 8/8 |
| T27–T33 | Ağ Tanıklığı: RF imza/sayaç, uyuşmazlık kararları, tanık zayıf/kanıt yok, eski firmware, tırmanma ve sızma şüphesi, imzalı kalite (birim + canlı) | 7/7 |

Tüm otomatik test seti (T1–T12, T17–T18, T20–T26) yeni katmanla birlikte çalıştırılmış ve
**22/22** başarılı olmuştur. İlk çalıştırmada bir test (T6) başarısız olmuştur: test, iç işleyiciye
imzasız mesaj gönderiyordu ve yeni katman bu mesajı doğru biçimde reddetti. Test, imzalı mesaj
kullanacak biçimde güncellendikten sonra başarılı olmuştur.

### X.8.3 Gerçek donanımda doğrulama ve maliyet

Firmware 1.4.0 gerçek karta yüklenmiş ve 10 dakika boyunca izlenmiştir. Kart her örnekte
çevrimiçi kalmış, hiç kopmamış ve ölçüm turlarının tamamı (200/200) ulaşmıştır. Karttan gelen
777 mesajın imzası, sunucudaki uygulamadan bağımsız bir doğrulamayla bayt bayt eşleşmiştir.
Kart yeniden başlatıldığında sayaç kaldığı yerden geri gitmemiş, saklanan sınırdan (1000) devam
etmiştir. Yükleme öncesinde kartta bulunan imzasız eski sürümün mesajları reddedilmiş ve sel
koruması sayesinde yalnızca iki olay ile bir e-posta üretilmiştir.

**Tablo X.7** İmza katmanının maliyeti

| Ölçüt | Firmware 1.3.0 | Firmware 1.4.0 | Fark |
|---|---|---|---|
| Flash kullanımı | 891 878 B | 897 686 B | +5,8 KB |
| Statik RAM | 55 220 B | 55 428 B | +208 B |
| Çalışırken boş bellek | 92 032–92 112 B | 91 068–91 416 B | ≈ −0,7 KB |
| Kartta imza süresi | — | ort. ~380 µs/mesaj | — |
| Mesaj boyu | ort. 68 B | ort. 154 B | +86 B |
| Sunucuda doğrulama | — | 5,7 µs/mesaj | — |

Her 3 saniyelik turda üç mesaj imzalandığından imza işlemi işlemci zamanının yaklaşık %0,04'ünü kullanır; ihmal edilebilir düzeydedir.
Sunucudaki doğrulama süresi, sistemin daha önce ölçülen kapasite sınırının (~70 mesaj/sn) çok
altındadır.

## X.9 Sınırlılıklar ve gelecek çalışmalar

- **Fiziksel olarak ele geçirilen düğüm.** Kartı ele geçirip flash bellekten imza anahtarını da
  okuyan bir saldırgan, fiziksel olarak *makul* sahte değerler (örneğin sürekli temiz hava)
  imzalayıp gönderebilir; bu durum tespit edilemez. Çözüm olarak ESP32'nin flash şifreleme ve
  Secure Boot özellikleri ile aynı odada farklı fiziksel prensiple çalışan ikinci bir sensörle
  (ayrı kartta) çapraz doğrulama
  önerilmektedir.
- **Ağ nöbetçisinin görünürlüğü.** Nöbetçi yalnızca bulunduğu bilgisayara gelen ve yayın
  paketlerini görür; kablosuz ağda başka iki cihaz arasındaki tek-hedefli ARP zehirlemesi
  görünmez. Telefonlar MAC adresini ağa göre rastgeleleştirebildiğinden aynı cihaz başka bir ağda
  "yeni" sayılabilir.
- **Nöbetçi mesajları imzasızdır;** ayrı bir hesap ve erişim listesiyle korunur. İmza katmanının
  nöbetçiye de uygulanması planlanmaktadır.
- **Sayaç kalıcılığı.** Sunucu, kabul ettiği son sayacı en fazla 1 saniye gecikmeyle diske yazar;
  sunucu tam o anda çökerse son 1 saniyelik mesajlar bir kez tekrar oynatılabilir (zaman
  damgası penceresiyle sınırlı).
- **Ağ Tanığı da hedef alınabilir.** Wi-Fi algılamayı yanıltan çalışmalar (CSI'ye sahte desen
  enjeksiyonu, yansıtıcı yüzeylerle kanal oynatma) RF tanığını da kandırabilir; erişim noktasının
  yeri değişirse skor değişir. Farklı fiziksel prensiple çalışan iki tanığı aynı anda kandırmak
  daha zordur ama olanaksız değildir; iki tanık aynı kartta olduğundan kartı ele geçiren ikisini
  birden etkiler. Ölçümler tek oda, tek kart ve telefon erişim noktasıyla yapılmıştır.
- **RF tanığı kuruluma duyarlıdır.** Erişim noktasının yeri, yürüme yolunun hattı kesip
  kesmediği ve kalibrasyonda odanın boş olması sonucu belirgin biçimde değiştirir. Kart ya da
  erişim noktası yer değiştirince yeniden kalibrasyon gerekir; sabit bir erişim noktası (telefon
  yerine kablolu AP) bu duyarlılığı azaltır.
- **PIR ve RF kapsaması aynı değildir.** Kapsama farkı saldırı olmayan uyuşmazlıklar üretir;
  tırmanma eşiği bunu sınırlar ama ortadan kaldırmaz. Uyuşmazlık tek başına teşhis değildir.
- **802.11bf uygulanmamıştır.** Çalışma, standartlaşan WLAN sensing yaklaşımını sıradan bir
  Wi-Fi bağlantısının CSI'siyle araştırır; standart algılama protokolleri gelecek çalışmadır.
- **Yük testi.** Ölçeklenebilirlik testi (T19) imzalı sürümle yeniden çalıştırılmamıştır;
  ölçülen doğrulama maliyeti nedeniyle sonucun belirgin değişmesi beklenmemektedir.

## X.10 Sonuç

Siber-fiziksel katman, fiziksel sensör olaylarını ağ olaylarıyla ilişkilendirerek tek başına
belirsiz olan iki olaydan kritik bir sızma alarmı üretmekte, sensör mesajlarının kaynağını ve
tazeliğini kriptografik olarak doğrulamakta ve imzası geçerli olsa bile fiziksel olarak olanaksız
ölçümleri işaretlemektedir. Tüm tespitler MITRE ATT&CK kimlikleriyle raporlanmaktadır. Gerçek
donanım üzerindeki doğrulama, katmanın kararlılığı bozmadan (10 dakikada kopma 0) ve düşük
maliyetle (mesaj başına ~380 µs, +5,8 KB flash) çalıştığını göstermiştir. Sahte ölçüm saldırıları
40 ms'nin altında tespit edilmiş ve hiçbiri karar mekanizmasına girememiştir.
