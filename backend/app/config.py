"""
Yapılandırma modülü.
Tüm ayarlar tek yerde toplanır. Gizli değerler (.env) ortam değişkeninden,
sabit değerler doğrudan buradan okunur.
"""
import ipaddress
import os
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

# .env dosyasını yükle (backend/.env). Yol açıkça verilir: yolsuz load_dotenv()
# `python -c`, REPL ve bazı debugger'larda .env'yi çalışma dizininde arar ve
# proje kökünden çalışınca bulamaz.
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

# ---------------- MQTT ayarları ----------------
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_KULLANICI = os.getenv("MQTT_KULLANICI", "backend")
MQTT_PAROLA = os.getenv("MQTT_PAROLA", "")
# Broker başka bilgisayardaysa TLS zorunlu: CA dosyası (port 8883)
MQTT_CA = os.getenv("MQTT_CA", "").strip()


def _yerel_mi(adres):
    try:
        return ipaddress.ip_address(adres).is_loopback
    except ValueError:
        return adres.lower() == "localhost"


if not MQTT_CA and not _yerel_mi(MQTT_HOST):
    raise ValueError("MQTT_HOST bu bilgisayar değil ama MQTT_CA tanımsız: parola ağda şifresiz "
                     "giderdi. MQTT_CA'yı ve 8883 portunu ayarlayın.")

# Backend'in abone olacağı konular (sözleşmedeki + jokerli yapı)
MQTT_KONULAR = [
    ("kampus/guvenlik/+/hareket", 1),
    ("kampus/guvenlik/+/duman", 1),
    ("kampus/guvenlik/+/alev", 1),
    ("kampus/guvenlik/+/durum", 1),
    ("kampus/guvenlik/+/saglik", 1),
    ("kampus/guvenlik/+/rf", 1),       # Ağ Tanıklığı (firmware 1.5.0)
    # Ağ nöbetçisi (scripts/ag_nobetcisi.py); ag/durum yukarıdaki +/durum ile gelir
    ("kampus/guvenlik/ag/olay", 1),
    ("kampus/guvenlik/ag/envanter", 1),
    # Canlı testlerin ağ nöbetçisi hesabı (mail üretmez, gerçek nöbetçinin oturumunu düşürmez)
    ("kampus/guvenlik/test_ag/olay", 1),
    ("kampus/guvenlik/test_ag/envanter", 1),
]
# Alarm yayınlama kök konusu (backend -> ... /alarm)
MQTT_ALARM_KONU_SABLON = "kampus/guvenlik/{dugum}/alarm"

# ---------------- Mesaj bütünlüğü (docs/GUVENLIK.md §4.4) ----------------
def _bayrak(ad, varsayilan):
    return os.getenv(ad, varsayilan).strip().lower() in ("1", "true", "evet")


# Ana anahtar (64 hex); düğüm anahtarları buradan türetilir (app/imza.py). Yalnızca .env'de.
# scripts/guvenlik_kur.py üretir. Bir düğüme ayrı anahtar: IMZA_ANAHTAR_<DUGUM>=<64 hex>.
IMZA_ANA_ANAHTAR = os.getenv("IMZA_ANA_ANAHTAR", "").strip().lower()
# İmza zorunluluğu: varsayılan açık. Geçiş dönemi için düğüm bazında kapatılabilir:
# IMZA_ZORUNLU_DUGUM2=false. Zorunlu değilken imzasız mesaj kabul edilir (sayılır), ama
# imzası olup yanlış olan ya da tekrar oynatılan mesaj yine reddedilir.
IMZA_ZORUNLU = _bayrak("IMZA_ZORUNLU", "true")


def imza_zorunlu(dugum):
    return _bayrak(f"IMZA_ZORUNLU_{dugum.upper()}", "true" if IMZA_ZORUNLU else "false")


def imza_anahtari_hex(dugum):
    """Düğüme özel anahtar (.env'de ayrıca verilmişse); yoksa None → ana anahtardan türetilir."""
    deger = os.getenv(f"IMZA_ANAHTAR_{dugum.upper()}", "").strip().lower()
    return deger or None


# İmzalı mesajın zaman damgası (0 değilse) sunucu saatinden bu kadar farklıysa reddedilir
IMZA_ZAMAN_TOLERANS_SN = float(os.getenv("IMZA_ZAMAN_TOLERANS_SN", "600"))
# Aynı düğüm + aynı tür (imza_yok, imza_gecersiz, tekrar_oynatma, supheli_veri) için iki
# güvenlik olayı arasındaki en kısa süre. Arada reddedilenler sayılır, olay üretmez:
# imzasız mesaj seliyle veritabanı ve e-posta doldurulamaz.
BUTUNLUK_OLAY_BEKLEME_SN = float(os.getenv("BUTUNLUK_OLAY_BEKLEME_SN", "30"))

# Fiziksel tutarlılık (app/tutarlilik.py). Varsayılanlar gerçek kart verisinden türetildi:
# results/tutarlilik_esikleri.md (scripts/tutarlilik_esik.py).
# Duman bir örnekte bundan fazla düşerse şüpheli. 15.12.2026 çakmak testinde eski 1650 eşiği
# yanlış pozitif verdi (−1986); 1986 × 1,5 → 3000. 17.12.2026'da gerçek düşüş −2336 görüldü;
# eşik 3000'de tutuldu: en hızlı gerçek oransal düşüş %68, tavandan (4095) bile ≈ 2800.
TUTARLILIK_DUSUS_ESIK = int(os.getenv("TUTARLILIK_DUSUS_ESIK", "3000"))
# Duman bu kadar örnek art arda aynı değerdeyse donmuş (gerçekte en uzun seri 7 × 3)
TUTARLILIK_DONMA_ORNEK = int(os.getenv("TUTARLILIK_DONMA_ORNEK", "21"))

# ---------------- Eşik / kural ayarları ----------------
# MQ-2 duman/gaz analog eşiği (0-4095). Bu değeri aşınca "yuksek" alarm.
ESIK_DUMAN = int(os.getenv("ESIK_DUMAN", "1800"))
# Histerezis: alarmdaki düğüm bu değerin altına inince "normale döndü" sayılır.
ESIK_DUMAN_NORMAL = int(os.getenv("ESIK_DUMAN_NORMAL", "1600"))
# Bir düğümden kaç saniye haber gelmezse "çevrimdışı" sayılsın.
CEVRIMDISI_SANIYE = int(os.getenv("CEVRIMDISI_SANIYE", "30"))
# LWT "offline" geldikten sonra düğüm bu süre içinde "online" olursa "Cihaz
# çevrimdışı" olayı üretilmez (kısa yeniden bağlanma). 0 = hemen olay.
CEVRIMDISI_TOLERANS_SN = float(os.getenv("CEVRIMDISI_TOLERANS_SN", "10"))
# Hareket olayı yalnızca 0 → 1 geçişinde; aynı düğümde bir hareket olayından
# sonra bu süre dolmadan yeni hareket olayı üretilmez.
HAREKET_BEKLEME_SN = float(os.getenv("HAREKET_BEKLEME_SN", "30"))

# ---------------- Cihaz sağlığı ----------------
# Sinyal SINYAL_SURE_SN boyunca kesintisiz SINYAL_ZAYIF_DBM'nin altındaysa tek "uyari"
# olayı; SINYAL_NORMAL_DBM'ye çıkana kadar ve SINYAL_BEKLEME_SN dolmadan yenisi üretilmez.
SINYAL_ZAYIF_DBM = int(os.getenv("SINYAL_ZAYIF_DBM", "-80"))
SINYAL_NORMAL_DBM = int(os.getenv("SINYAL_NORMAL_DBM", "-75"))
SINYAL_SURE_SN = float(os.getenv("SINYAL_SURE_SN", "180"))
SINYAL_BEKLEME_SN = float(os.getenv("SINYAL_BEKLEME_SN", "3600"))
# Sağlık mesajları 30 sn'de bir gelir; arası bunu aşarsa düğüm kopmuş sayılır.
SAGLIK_ARA_SN = float(os.getenv("SAGLIK_ARA_SN", "90"))
# Sağlık geçmişi bu kadar gün saklanır.
SAGLIK_GECMIS_GUN = int(os.getenv("SAGLIK_GECMIS_GUN", "7"))

# ---------------- Akıllı kurallar ----------------
# Yangın teyidi: aynı düğümde duman alarmı ve alev bu kadar saniye içinde
# (sıra fark etmeksizin) gelirse bileşik "yangin_teyit" olayı üretilir.
KORELASYON_PENCERE_SN = int(os.getenv("KORELASYON_PENCERE_SN", "10"))
# Fiziksel sızma: bir düğümde hareket olayı ve ağda yeni cihaz olayı bu kadar saniye
# içinde (sıra fark etmeksizin) gelirse bileşik kritik "fiziksel_sizma" olayı.
SIZMA_PENCERE_SN = float(os.getenv("SIZMA_PENCERE_SN", "120"))
# ---------------- Ağ Tanıklığı (firmware 1.5.0, docs/SOZLESMELER.md §4.4) ----------------
# Ön değerler: gerekçe SOZLESMELER §4.4; ölçümle güncellenecek (results/tanik_olcum.md).
# PIR 0 → 1 mesajının çevresinde RF hareketi aranan pencere: [t - TUR - PENCERE, t + PENCERE].
# PIR mesajı 3 sn'lik turun herhangi bir anındaki hareketi bildirir (firmware YAYIN_ARALIGI_MS).
TANIK_PENCERE_SN = float(os.getenv("TANIK_PENCERE_SN", "3"))
TANIK_TUR_SN = float(os.getenv("TANIK_TUR_SN", "3"))
# Pencere kapandıktan sonra son RF mesajı için beklenen ek pay (MQTT gecikmesi)
TANIK_GECIKME_SN = float(os.getenv("TANIK_GECIKME_SN", "1.5"))
# Bu süre RF mesajı gelmezse düğümde "tanık yok" (RF her 1 sn gelir)
TANIK_RF_ZAMAN_ASIMI_SN = float(os.getenv("TANIK_RF_ZAMAN_ASIMI_SN", "5"))
# PIR uyuşmazlığı demek için penceredeki saniyelerin en az bu oranında GEÇERLİ RF örneği olmalı;
# azsa karar "tanik_zayif" (hareket yok denmez)
TANIK_KAPSAMA_ORAN = float(os.getenv("TANIK_KAPSAMA_ORAN", "0.6"))
# İmzalı tanık kalitesi (rf mesajındaki gecerli_ornek / beklenen_ornek, rssi_medyan): bir RF örneği
# ancak pencerede beklenen CSI paketlerinin en az bu oranı geçerliyse ve sinyal bu dBm'den güçlüyse
# "geçerli" sayılır. Adım 0 denemesi: sabit odada 49–51/50 paket, RSSI −52…−64 dBm.
TANIK_ORNEK_ORAN = float(os.getenv("TANIK_ORNEK_ORAN", "0.6"))
TANIK_RSSI_EN_AZ = int(os.getenv("TANIK_RSSI_EN_AZ", "-85"))
# RF bağlantısı (ilk örnek ya da kesintiden sonra) bu kadar sn yeni sayılır: o pencerede "tanik_zayif"
TANIK_ISINMA_SN = float(os.getenv("TANIK_ISINMA_SN", "10"))
# Tırmanma: aynı türden uyuşmazlık bu pencerede en az ESIK kez → uyarı (hayalet / körleme olayı)
TANIK_TEKRAR_PENCERE_SN = float(os.getenv("TANIK_TEKRAR_PENCERE_SN", "600"))
TANIK_TEKRAR_ESIK = int(os.getenv("TANIK_TEKRAR_ESIK", "3"))
# RF uyuşmazlığı (körleme şüphesi): RF en az bu kadar ardışık saniye belirgin hareket, PIR hep 0.
# Belirgin: skor >= eşik + PAY × (1 − eşik). Skor 0–1 aralığında olduğundan pay, eşiğin üstünde kalan
# aralığın kesridir (eski "KAT × eşik" kuralı eşik > 0,77'de hiç sağlanamıyordu).
KORLEME_SURE_SN = int(os.getenv("KORLEME_SURE_SN", "5"))
KORLEME_SKOR_PAY = float(os.getenv("KORLEME_SKOR_PAY", "0.3"))
# Uyarı seviyesindeki hayalet / körleme olayı düğüm başına bu kadar sn'de bir (aradakiler sayılır)
TANIK_OLAY_BEKLEME_SN = float(os.getenv("TANIK_OLAY_BEKLEME_SN", "60"))

# Ağ nöbetçisinden bu süre haber gelmezse panelde "çevrimdışı" (envanter 30 sn'de bir gelir)
AG_CEVRIMDISI_SN = float(os.getenv("AG_CEVRIMDISI_SN", "90"))


def _saat_oku(ad, varsayilan):
    """"HH:MM" -> datetime.time; hatalı biçim açılışta hata verir."""
    metin = os.getenv(ad, varsayilan).strip()
    try:
        return datetime.strptime(metin, "%H:%M").time()
    except ValueError:
        raise ValueError(f"{ad} 'HH:MM' biçiminde olmalı, gelen: {metin!r}") from None


# Güvenlik modu "otomatik"ken hareket kuralı sunucu saatine göre seçilir:
# hafta içi mesai saatleri "mesai", gece aralığı (her gün) "gece", kalanı "mesai_disi".
MESAI_BASLANGIC = _saat_oku("MESAI_BASLANGIC", "08:00")
MESAI_BITIS = _saat_oku("MESAI_BITIS", "18:00")
GECE_BASLANGIC = _saat_oku("GECE_BASLANGIC", "23:00")
GECE_BITIS = _saat_oku("GECE_BITIS", "06:00")

# Sunucu saat dilimi. Windows'ta IANA veritabanı (tzdata) yoksa sabit UTC+3
# kullanılır: Türkiye 2016'dan beri yaz saati uygulamıyor, sonuç aynıdır.
try:
    SAAT_DILIMI = ZoneInfo("Europe/Istanbul")
except ZoneInfoNotFoundError:
    SAAT_DILIMI = timezone(timedelta(hours=3), "Europe/Istanbul")
    print("[CONFIG] tzdata yok, Europe/Istanbul için sabit UTC+03:00 kullanılıyor.")

# ---------------- Veritabanı ----------------
# SQLite dosyasının yolu (backend klasöründe kampus.db)
VERITABANI_YOLU = os.getenv("VERITABANI_YOLU", "kampus.db")

# ---------------- E-posta bildirimi (SMTP, SSL 465) ----------------
SMTP_SUNUCU = os.getenv("SMTP_SUNUCU", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_KULLANICI = os.getenv("SMTP_KULLANICI", "").strip()
# Gmail'de normal parola değil, 16 haneli "uygulama şifresi" kullanılır.
# Gmail onu boşluklu gösterir; boşluklar burada atılır.
SMTP_PAROLA = os.getenv("SMTP_PAROLA", "").replace(" ", "")
# Alıcı boşsa mail gönderen adrese (kendine) gider.
BILDIRIM_ALICI = os.getenv("BILDIRIM_ALICI", "").strip() or SMTP_KULLANICI
# Hangi seviyeler mail üretir (virgülle ayrılmış).
BILDIRIM_SEVIYELER = [s.strip() for s in os.getenv("BILDIRIM_SEVIYELER", "kritik,yuksek").split(",")
                      if s.strip()]
# Aynı düğüm + sensör + seviye için iki mail arasındaki en kısa süre (sn).
BILDIRIM_BEKLEME_SN = int(os.getenv("BILDIRIM_BEKLEME_SN", "300"))
# Bu düğümlerin olayları mail üretmez (test_senaryolari.py canlı testleri).
BILDIRIM_HARIC_DUGUMLER = {"test_dugum", "test_ag"}
# Test düğümleri: korelasyonları yalnızca kendi aralarında eşleşir (test hareketi gerçek
# bir yeni cihazla ya da gerçek hareket test cihazıyla "fiziksel sızma" üretmez)
TEST_DUGUMLERI = {"test_dugum", "test_ag"}
# Kullanıcı/parola boşsa bildirim sessizce devre dışı kalır.
BILDIRIM_AKTIF = (os.getenv("BILDIRIM_AKTIF", "true").strip().lower() in ("1", "true", "evet")
                  and bool(SMTP_KULLANICI and SMTP_PAROLA))

# Maildeki panel bağlantısı
PANEL_URL = os.getenv("PANEL_URL", "https://localhost:8000")

# ---------------- Kimlik doğrulama ----------------
# JWT (HS256) imza anahtarı. .env'de yoksa her açılışta rastgele üretilir:
# o durumda backend yeniden başlayınca (--reload dahil) tüm oturumlar düşer.
JWT_GIZLI_ANAHTAR = os.getenv("JWT_GIZLI_ANAHTAR", "").strip()
JWT_ANAHTAR_URETILDI = not JWT_GIZLI_ANAHTAR
if JWT_ANAHTAR_URETILDI:
    JWT_GIZLI_ANAHTAR = secrets.token_urlsafe(48)
    print("[CONFIG] UYARI: JWT_GIZLI_ANAHTAR .env'de yok, rastgele üretildi. Backend yeniden "
          "başlayınca (--reload ile her kod değişikliğinde de) oturumlar düşer.")
TOKEN_SURE_SAAT = float(os.getenv("TOKEN_SURE_SAAT", "8"))
# Kaba kuvvet koruması: aynı kullanıcı adı + IP için bu kadar hatadan sonra kilit
GIRIS_HATA_SINIRI = 5
GIRIS_KILIT_SN = 60
# Panelin açıldığı adresler (virgülle ayrılmış): CORS ve Origin denetimi. "*" kullanılmaz.
PANEL_KAYNAKLAR = [k.strip() for k in (
    os.getenv("CORS_KAYNAKLAR", "").strip() or "https://localhost:8000,https://127.0.0.1:8000"
).split(",") if k.strip()]
# İsteğin Host başlığı bunlardan biri olmalı (DNS rebinding'e karşı)
IZINLI_HOSTLAR = [h.strip() for h in os.getenv("IZINLI_HOSTLAR", "localhost,127.0.0.1").split(",")
                  if h.strip()]
# Panel oturumu çerezi. __Host- öneki: yalnızca HTTPS, alan adı genişletilemez.
CEREZ_ADI = "__Host-kg_oturum"
# HSTS tüm portları kapsar: "localhost"ta açılırsa bilgisayardaki diğer http://localhost
# projelerini bozar. Yalnızca gerçek bir alan adında açın.
HSTS_AKTIF = os.getenv("HSTS_AKTIF", "false").strip().lower() in ("1", "true", "evet")
# Derlenmiş panel (npm run build)
PANEL_DIZINI = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "frontend", "dist")

# Düğüm -> kampüs konum adı. Tek kaynak burası (/api/dugumler); frontend/src/sabitler.js
# yalnızca harita koordinatlarını tutar.
DUGUM_KONUMLARI = {
    "dugum1": "Ana Bina · A Kanadı",
    "dugum2": "Spor Kompleksi",
    "dugum3": "Yurt Binası",
}
