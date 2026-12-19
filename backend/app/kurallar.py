"""
Kural motoru.
Gelen bir sensör mesajını değerlendirir, alarm seviyesini ve
insan-okur mesajı belirler. Sözleşmedeki eşik/alarm kurallarını uygular.

Alarm fırtınasını önlemek için duman ve alev histerezisli çalışır: olay
yalnızca durum DEĞİŞİMİNDE üretilir (normal → alarm, alarm → normal).
Durum düğüm bazında bellekte tutulur; backend yeniden başlarsa tüm düğümler
"normal" kabul edilerek sıfırdan başlanır.

Akıllı kurallar:
- Güvenlik modu (otomatik | mesai | mesai_disi | gece): hareket=1'in seviyesini
  belirler. Mod ayarlar tablosunda kalıcıdır; "otomatik"te SUNUCU saatine göre
  seçilir (cihaz saati kayabilir). Saf fonksiyonlar: etkin_mod, hareket_seviyesi.
- Yangın teyidi (korelasyon): aynı düğümde duman alarma girişi ve alev=1,
  sıra fark etmeksizin KORELASYON_PENCERE_SN içinde gelirse bileşik
  "yangin_teyit" olayı. Saf fonksiyon: korelasyon. Durum bellekte tutulur.
- Ağ olayları (ağ nöbetçisi, kampus/guvenlik/ag/olay): yeni cihaz orta, ARP
  zehirleme kritik, ağ taraması yuksek. ATT&CK kimliği app/attack.py'de.
- Fiziksel sızma (korelasyon): bir düğümde hareket olayı + ağda yeni cihaz,
  sıra fark etmeksizin SIZMA_PENCERE_SN içinde → kritik. Saf fonksiyon: sizma_korelasyonu.
- Hareket: olay yalnızca 0 → 1 geçişinde ve aynı düğümün son hareket
  olayından HAREKET_BEKLEME_SN geçmişse. PIR her 3 sn'lik turda 1 yayınlasa
  da tek olay oluşur. Saf fonksiyon: hareket_gecisi. Durum bellekte tutulur.
"""
import threading
import time
from datetime import datetime

from app import config, veritabani

# Alarm seviyeleri (düşükten yükseğe)
SEVIYELER = ["bilgi", "uyari", "orta", "yuksek", "kritik"]

# (dugum, sensor) -> alarmda mı (yalnızca duman ve alev için)
_alarm = {}
_kilit = threading.Lock()


def _gecis(dugum, sensor, alarm_kosulu, normal_kosulu):
    """
    Histerezis: alarm_kosulu sağlanınca alarma girer, normal_kosulu
    sağlanana kadar alarmda kalır. Dönüş: "alarm" | "normal" | None (değişim yok)
    """
    anahtar = (dugum, sensor)
    with _kilit:
        alarmda = _alarm.get(anahtar, False)
        if not alarmda and alarm_kosulu:
            _alarm[anahtar] = True
            return "alarm"
        if alarmda and normal_kosulu:
            _alarm[anahtar] = False
            return "normal"
    return None


def alarmda_mi(dugum, sensor):
    with _kilit:
        return _alarm.get((dugum, sensor), False)


# ---------------- Güvenlik modu ----------------

MODLAR = ("otomatik", "mesai", "mesai_disi", "gece")
MOD_ANAHTAR = "guvenlik_modu"  # ayarlar tablosundaki anahtar
VARSAYILAN_MOD = "otomatik"
MOD_AD = {"otomatik": "Otomatik", "mesai": "Mesai", "mesai_disi": "Mesai dışı", "gece": "Gece"}

# etkin mod -> (hareket seviyesi, kural etiketi, mesaj eki)
HAREKET_KURALI = {
    "mesai": ("bilgi", "mesai", "mesai saati"),
    "mesai_disi": ("orta", "mesai_disi", "mesai dışı"),
    "gece": ("yuksek", "gece_modu", "gece modu"),
}


def _aralikta(saat, baslangic, bitis):
    """[baslangic, bitis) aralığında mı; bitis < baslangic ise gece yarısını aşar."""
    if baslangic <= bitis:
        return baslangic <= saat < bitis
    return saat >= baslangic or saat < bitis


def etkin_mod(mod, simdi):
    """
    O an geçerli mod. otomatik dışındakiler olduğu gibi döner. otomatik:
    gece aralığı (her gün) → gece; hafta içi mesai saatleri → mesai; kalanı mesai_disi.
    simdi: sunucu saat dilimindeki datetime.
    """
    if mod != "otomatik":
        return mod
    saat = simdi.time()
    if _aralikta(saat, config.GECE_BASLANGIC, config.GECE_BITIS):
        return "gece"
    if simdi.weekday() < 5 and _aralikta(saat, config.MESAI_BASLANGIC, config.MESAI_BITIS):
        return "mesai"
    return "mesai_disi"


def hareket_seviyesi(mod, simdi):
    """hareket=1 için (seviye, kural, mesaj). Saf: saat parametreyle verilir."""
    seviye, kural, ek = HAREKET_KURALI[etkin_mod(mod, simdi)]
    if mod == "otomatik":
        ek += " (otomatik)"
    return seviye, kural, f"Hareket algılandı · {ek}"


def mod_aciklama(mod, simdi):
    """Panel ve API için kısa açıklama."""
    etkin = etkin_mod(mod, simdi)
    seviye = HAREKET_KURALI[etkin][0]
    if mod != "otomatik":
        return f"{MOD_AD[mod]} modu (elle seçildi) · hareket = {seviye}"
    if etkin == "gece":
        aralik = f" ({config.GECE_BASLANGIC:%H:%M}–{config.GECE_BITIS:%H:%M})"
    elif etkin == "mesai":
        aralik = f" (hafta içi {config.MESAI_BASLANGIC:%H:%M}–{config.MESAI_BITIS:%H:%M})"
    else:
        aralik = ""
    return f"Otomatik · şu an {MOD_AD[etkin].lower()}{aralik} · hareket = {seviye}"


def simdi_yerel():
    """Sunucu saati, Europe/Istanbul."""
    return datetime.now(config.SAAT_DILIMI)


def mod_getir():
    """Kalıcı mod (ayarlar tablosu); boş/geçersizse varsayılan."""
    mod = veritabani.ayar_getir(MOD_ANAHTAR, VARSAYILAN_MOD)
    return mod if mod in MODLAR else VARSAYILAN_MOD


def mod_bilgisi(mod=None, simdi=None):
    """GET /api/ayarlar/mod yanıtı ve WS "mod" mesajının verisi."""
    mod = mod or mod_getir()
    simdi = simdi or simdi_yerel()
    return {"mod": mod, "etkin_mod": etkin_mod(mod, simdi),
            "aciklama": mod_aciklama(mod, simdi)}


# ---------------- Yangın teyidi (korelasyon) ----------------

# dugum -> {"duman": (zaman, olay_id) | None, "alev": ..., "duman_alarm": bool,
#           "alev_alarm": bool, "kilitli": bool}
_korelasyon = {}
# Mesajın sunucuya varış zamanı. Testlerde değiştirilebilir.
_saat = time.time


def korelasyon(durum, sensor, gecis, olay_id, simdi, pencere):
    """
    Saf korelasyon adımı; düğümün `durum` sözlüğünü yerinde günceller.
    sensor: "duman" | "alev"; gecis: "alarm" (alarma giriş) | "normal".
    Teyit oluştuysa tetikleyen olay id'leri [önceki, bu] döner, yoksa None.
    Teyitten sonra düğüm kilitlenir; duman ve alev ikisi de normale dönünce açılır.
    """
    diger = "alev" if sensor == "duman" else "duman"
    if gecis == "normal":
        durum[f"{sensor}_alarm"] = False
        durum[sensor] = None
        if not durum.get("duman_alarm") and not durum.get("alev_alarm"):
            durum["kilitli"] = False
        return None

    durum[f"{sensor}_alarm"] = True
    durum[sensor] = (simdi, olay_id)
    if durum.get("kilitli"):
        return None
    onceki = durum.get(diger)
    if onceki and durum.get(f"{diger}_alarm") and abs(simdi - onceki[0]) <= pencere:
        durum["kilitli"] = True
        return [onceki[1], olay_id]
    return None


def korelasyona_bildir(dugum, sensor, gecis, olay_id):
    """Dinleyiciden çağrılır: düğümün korelasyon durumunu ilerletir."""
    with _kilit:
        durum = _korelasyon.setdefault(dugum, {})
        return korelasyon(durum, sensor, gecis, olay_id, _saat(), config.KORELASYON_PENCERE_SN)


def teyit_mesaji(dugum):
    konum = config.DUGUM_KONUMLARI.get(dugum) or dugum
    return f"Yangın teyitli: duman + alev ({konum})"


# ---------------- Hareket: kenar algılama + bekleme ----------------

# dugum -> {"son": son hareket değeri (0/1), "olay_zaman": son olayın zamanı | None}
_hareket = {}


def hareket_gecisi(durum, deger, simdi, bekleme):
    """
    Saf hareket adımı; düğümün `durum` sözlüğünü yerinde günceller.
    Dönüş: "olay" (0 → 1 ve bekleme dolmuş), "bekleme" (0 → 1 ama son olaydan
    `bekleme` sn geçmemiş), "suruyor" (1 → 1) ya da None (hareket yok).
    Backend yeniden başlarsa önceki değer 0 sayılır: ilk 1 olay üretir.
    """
    onceki = durum.get("son", 0)
    durum["son"] = 1 if deger == 1 else 0
    if deger != 1:
        return None
    if onceki == 1:
        return "suruyor"
    son_olay = durum.get("olay_zaman")
    if son_olay is not None and simdi - son_olay < bekleme:
        return "bekleme"
    durum["olay_zaman"] = simdi
    return "olay"


def hareket_bildir(dugum, deger):
    """Dinleyiciden çağrılır: düğümün hareket durumunu ilerletir."""
    with _kilit:
        durum = _hareket.setdefault(dugum, {})
        return hareket_gecisi(durum, deger, _saat(), config.HAREKET_BEKLEME_SN)


# ---------------- Ağ olayları (ağ nöbetçisi) ----------------

# Ağ nöbetçisinin MQTT kullanıcısı ve konu kökündeki adı (kampus/guvenlik/ag/...).
# Bu ad bir sensör düğümü değildir: ag/hareket gibi sensör konuları yok sayılır.
# test_ag: canlı testlerin nöbetçi hesabı (test_senaryolari.py T22/T23).
AG_DUGUM = "ag"
AG_DUGUMLERI = {AG_DUGUM, "test_ag"}

# olay türü -> (seviye, kural etiketi, mesaj başlığı)
AG_KURALLARI = {
    "yeni_cihaz": ("orta", "ag_yeni_cihaz", "Ağda yeni cihaz"),
    "arp_zehirleme": ("kritik", "ag_arp", "ARP zehirleme şüphesi"),
    "ag_taramasi": ("yuksek", "ag_tarama", "Ağ taraması"),
}

# arp_zehirleme alt türleri (nöbetçinin "neden" alanı) -> açıklama
ARP_NEDENLER = {
    "mac_degisti": "IP'nin MAC adresi değişti",
    "gecit_mac_degisti": "AĞ GEÇİDİNİN MAC adresi değişti",
    "coklu_ip": "aynı MAC birden çok IP iddia ediyor",
    "gratuitous_sel": "aşırı gratuitous ARP",
}


def mac_maskele(mac):
    """aa:bb:cc:dd:ee:ff -> aa:bb:cc:xx:xx:xx (üretici öneki kalır, cihaz kısmı gizlenir)."""
    parca = (mac or "").lower().split(":")
    if len(parca) != 6:
        return "??:??:??:xx:xx:xx"
    return ":".join(parca[:3] + ["xx"] * 3)


def ag_olayi(tur, mac, ip, neden=None, sayi=None, eski_mac=None):
    """
    Ağ olayının (seviye, kural, mesaj). Bilinmeyen tür -> None. Mesajda MAC maskelidir
    (mesaj panelde ve e-postada görünür).
    """
    if tur not in AG_KURALLARI:
        return None
    seviye, kural, baslik = AG_KURALLARI[tur]
    ayrinti = [f"MAC {mac_maskele(mac)}"]
    if ip:
        ayrinti.append(f"IP {ip}")
    if tur == "arp_zehirleme" and neden in ARP_NEDENLER:
        baslik = f"{baslik}: {ARP_NEDENLER[neden]}"
        if eski_mac:
            ayrinti.append(f"önceki MAC {mac_maskele(eski_mac)}")
    if tur == "ag_taramasi" and sayi:
        ayrinti.append(f"{sayi} hedef")
    return seviye, kural, f"{baslik} ({', '.join(ayrinti)})"


# ---------------- Fiziksel sızma (korelasyon) ----------------
# Bir düğümde hareket olayı ile ağda yeni cihaz olayı, sıra fark etmeksizin
# SIZMA_PENCERE_SN içinde → kritik "fiziksel_sizma". Her olay en çok bir kez eşleşir.

# kapsam ("canli" | "test") -> {"hareket": [(zaman, olay_id, dugum)], "yeni_cihaz": [...]}
_sizma = {}


def sizma_korelasyonu(durum, tur, olay_id, dugum, simdi, pencere,
                      turler=("hareket", "yeni_cihaz")):
    """
    Saf korelasyon adımı; `durum` sözlüğünü yerinde günceller.
    tur: turler'den biri (varsayılan "hareket" | "yeni_cihaz"). Eşleşme varsa
    (düğüm_olayının_düğümü, [önceki_id, bu_id]) döner; yoksa None. Eşleşen iki olay listeden
    çıkar (bir olay iki alarm üretmez). Penceresi dolan bekleyenler atılır. Eşleşme pencere
    içindeki EN YENİ karşı olaydır.
    """
    diger = turler[1] if tur == turler[0] else turler[0]
    for anahtar in turler:
        durum[anahtar] = [k for k in durum.get(anahtar, []) if simdi - k[0] <= pencere]
    adaylar = durum[diger]
    if adaylar:
        eslesen = adaylar.pop()  # en yeni
        hareket_dugumu = dugum if tur == turler[0] else eslesen[2]
        return hareket_dugumu, [eslesen[1], olay_id]
    durum[tur].append((simdi, olay_id, dugum))
    return None


def sizmaya_bildir(tur, olay_id, dugum=None, kaynak=None):
    """
    Dinleyiciden çağrılır: hareket ya da yeni_cihaz olayı oluştu. kaynak: olayı üreten
    düğüm/nöbetçi; test düğümleri yalnızca birbiriyle eşleşir (config.TEST_DUGUMLERI).
    """
    kapsam = "test" if (kaynak or dugum) in config.TEST_DUGUMLERI else "canli"
    with _kilit:
        durum = _sizma.setdefault(kapsam, {})
        return sizma_korelasyonu(durum, tur, olay_id, dugum, _saat(), config.SIZMA_PENCERE_SN)


# Fiziksel sızma şüphesi (Ağ Tanıklığı tırmanması, SOZLESMELER §4.4): bir düğümde PIR–RF
# uyuşmazlığı + ağda yeni cihaz, SIZMA_PENCERE_SN içinde, sıra fark etmez. Kritik olay yalnızca
# mesai dışı / gece (suphe_olayi); mesaide eşleşme yalnızca kaydedilir.
_suphe = {}
SUPHE_TURLERI = ("uyusmazlik", "yeni_cihaz")


def suphe_bildir(tur, olay_id, dugum=None, kaynak=None):
    """tur: "uyusmazlik" (dugum = uyuşmazlığın düğümü) | "yeni_cihaz" (kaynak = nöbetçi)."""
    kapsam = "test" if (kaynak or dugum) in config.TEST_DUGUMLERI else "canli"
    with _kilit:
        durum = _suphe.setdefault(kapsam, {})
        return sizma_korelasyonu(durum, tur, olay_id, dugum, _saat(), config.SIZMA_PENCERE_SN,
                                 SUPHE_TURLERI)


def suphe_olayi(dugum, uyusmazlik_turu, mod=None, simdi=None):
    """
    (kritik mi, kural, mesaj). Mesai dışı / gece → kritik "sizma_supheli"; mesaide None.
    """
    etkin = etkin_mod(mod or mod_getir(), simdi or simdi_yerel())
    if etkin not in ("gece", "mesai_disi"):
        return False, None, None
    konum = config.DUGUM_KONUMLARI.get(dugum) or dugum
    neden = ("PIR hareket bildirdi, Ağ Tanığı görmedi" if uyusmazlik_turu == "pir_uyusmazligi"
             else "Ağ Tanığı hareket gördü, PIR görmedi")
    return True, "korelasyon_tanik", (
        f"FİZİKSEL SIZMA ŞÜPHESİ: PIR–RF uyuşmazlığı ({neden}) + ağda yeni cihaz ({konum}) · "
        f"{buyuk_harf(MOD_AD[etkin])} MODUNDA · kesin teşhis değil, yerinde kontrol edin")


def buyuk_harf(metin):
    """Türkçe büyük harf: str.upper() "i"yi "I" yapar ("MESAI"); doğrusu "İ"."""
    return metin.replace("i", "İ").upper()


def sizma_olayi(dugum, mod=None, simdi=None):
    """
    Fiziksel sızma olayının (kural, mesaj). Gece ya da mesai dışında ayrıca vurgulanır:
    kural "korelasyon_mesai_disi" ve mesaj sonunda "MESAİ DIŞI/GECE".
    """
    etkin = etkin_mod(mod or mod_getir(), simdi or simdi_yerel())
    konum = config.DUGUM_KONUMLARI.get(dugum) or dugum
    mesaj = f"FİZİKSEL SIZMA: hareket + ağda yeni cihaz ({konum})"
    if etkin in ("gece", "mesai_disi"):
        return "korelasyon_mesai_disi", f"{mesaj} · {buyuk_harf(MOD_AD[etkin])} MODUNDA"
    return "korelasyon", mesaj


# ---------------- Değerlendirme ----------------

def degerlendir(dugum, sensor, deger, mod=None, simdi=None):
    """
    Bir sensör okumasını değerlendirir.
    Dönüş: (olay_var_mi, seviye, mesaj, kural)
      - olay_var_mi: True ise olaylar tablosuna yazılır + gerekirse bildirim
      - seviye: SEVIYELER'den biri
      - mesaj: panelde/logda gösterilecek açıklama
      - kural: uygulanan kuralın etiketi (olaylar.kural), olay yoksa None olabilir
    Hareket için mod/simdi verilmezse kalıcı mod ve sunucu saati kullanılır.
    """
    if sensor == "hareket":
        gecis = hareket_bildir(dugum, deger)
        if gecis == "olay":
            seviye, kural, mesaj = hareket_seviyesi(mod or mod_getir(), simdi or simdi_yerel())
            return True, seviye, mesaj, kural
        if gecis == "bekleme":
            return False, "bilgi", (f"Hareket (son olaydan {config.HAREKET_BEKLEME_SN:g} sn "
                                    "geçmedi, olay yok)"), None
        if gecis == "suruyor":
            return False, "bilgi", "Hareket sürüyor", None
        return False, "bilgi", "Hareket yok", None

    if sensor == "duman":
        # > ESIK_DUMAN: alarma gir; < ESIK_DUMAN_NORMAL olana kadar alarmda kal
        gecis = _gecis(dugum, "duman", deger > config.ESIK_DUMAN,
                       deger < config.ESIK_DUMAN_NORMAL)
        if gecis == "alarm":
            return True, "yuksek", f"Duman/gaz eşiği aşıldı (deger={deger})", "histerezis"
        if gecis == "normal":
            return True, "bilgi", f"Duman/gaz normale döndü (deger={deger})", "histerezis"
        if alarmda_mi(dugum, "duman"):
            return False, "yuksek", f"Duman/gaz hâlâ yüksek (deger={deger})", "histerezis"
        return False, "bilgi", f"Duman/gaz normal (deger={deger})", None

    if sensor == "alev":
        gecis = _gecis(dugum, "alev", deger == 1, deger == 0)
        if gecis == "alarm":
            return True, "kritik", "ALEV ALGILANDI", "histerezis"
        if gecis == "normal":
            return True, "bilgi", "Alev söndü", "histerezis"
        if alarmda_mi(dugum, "alev"):
            return False, "kritik", "Alev sürüyor", "histerezis"
        return False, "bilgi", "Alev yok", None

    if sensor == "durum":
        # deger burada 1=online, 0=offline gibi kullanılabilir
        if deger == 0:
            return True, "uyari", "Cihaz çevrimdışı", "baglanti"
        return False, "bilgi", "Cihaz çevrimiçi", None

    # Bilinmeyen sensör tipi
    return False, "bilgi", f"Bilinmeyen sensör: {sensor}", None


def bildirim_gerekli_mi(seviye):
    """E-posta bildirimi BILDIRIM_SEVIYELER'deki seviyeler için gönderilir."""
    return seviye in config.BILDIRIM_SEVIYELER
