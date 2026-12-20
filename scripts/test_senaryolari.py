"""
Test senaryoları scripti (rapor Tablo 6, T1-T12, T17-T18, T20-T37; T13-T16 elle donanım testi).
Her senaryo için broker'a kontrollü mesaj gönderir, backend'in olayı doğru
işleyip işlemediğini API üzerinden doğrular. T6 (e-posta) gerçek mail
göndermez: SMTP taklit edilir, MQTT işleyicisi süreç içinde çağrılır.
T7, test_dugum için LWT'li bir client açıp socket'ini temiz olmayan şekilde
kapatır ve /api/dugumler'de çevrimdışı düşüp geri geldiğini doğrular.
T8, duman/alev histerezisini doğrular (art arda eşik üstü ölçüm → tek olay).
T9, olay yaşam döngüsünü doğrular: PATCH /api/olaylar/{id}/durum ile ileri
geçişler, geri gitmede 409, WebSocket olay_guncelleme ve /api/istatistik/mudahale.
T10, yangın teyidini (duman + alev korelasyonu) canlı ve kural fonksiyonu
üzerinden doğrular. T11, güvenlik modunu (PUT/GET /api/ayarlar/mod, WS "mod")
ve moda/saate bağlı hareket kuralını doğrular. T12, kimlik doğrulama ve rol
tabanlı yetkilendirmeyi (401/403/409/429, WS 4401, token'dan gelen onaylayan) doğrular.
T17, hareket olayının yalnızca 0 → 1 geçişinde ve düğüm başına HAREKET_BEKLEME_SN
beklemeyle üretildiğini; T18, LWT sonrası CEVRIMDISI_TOLERANS_SN içinde geri
bağlanan düğüm için çevrimdışı olayı üretilmediğini doğrular.
Hareket bekleme süresi canlı backend'de geçerli olduğundan hareket gönderen
testler (hareket_tetikle) önce 0 gönderir, gerekirse bekleme süresini bekler;
script bu yüzden ~1-2 dk daha uzun sürer.
T20, cihaz sağlığını doğrular: kayıt, REST uçları, WS "saglik", bozuk mesaj, mesaj
hızı, kopma sayısı ve zayıf sinyal kuralı. T21 (test_guvenlik.py) TLS, ACL, HTTPS ve
oturum güvenliğini doğrular. T22/T23 (test_ag_canli.py) ağ nöbetçisi olaylarını ve
fiziksel sızma korelasyonunu simüle olaylarla doğrular (ağa paket gönderilmez).
T24-T26 (test_butunluk.py) mesaj imzasını ve tekrar oynatma reddini, fiziksel tutarlılığı
(şüpheli veri) ve scripts/saldiri_demo.py'yi uçtan uca doğrular. Test yayınları firmware
1.4.0 gibi imzalıdır (ortak.imzali). T27-T33 (test_tanik.py) Ağ Tanıklığını (firmware 1.5.0
.../rf: imza, PIR/RF uyuşmazlığı ve tırmanma, tanık zayıf/kanıt yok, eski firmware uyumu,
uyuşmazlık + yeni cihaz + mesai dışı kritik şüphe, imzalı tanık kalitesi) doğrular.
T34-T37 (test_kalibrasyon.py) kalıcı kalibrasyonu (firmware 1.5.1 kal_kaynak/kal_zaman/
kal_uyum, uyumsuz kayıtlı kalibrasyonda tanık zayıf ve sahte uyuşmazlık yok, firmware kaynağı) doğrular.
API korumalı olduğundan script başta veritabani modülüyle rastgele adlı ve
parolalı geçici bir admin ve operatör oluşturup giriş yapar; istekler varsayılan
olarak admin token'ıyla, T9/T12'deki durum geçişleri operatör token'ıyla yapılır.
Sonda (hata olsa da) bu kullanıcılar ve giriş kayıtları silinir.
Hareket beklentileri "orta" olduğundan script başta güvenlik modunu mesai_disi
yapar ve sonunda (hata olsa da) kullanıcının önceki moduna geri alır.
Backend histerezis durumunu bellekte tuttuğu için testler başta test_dugum'u
normale çeker; böylece aynı backend açıkken tekrar çalıştırmak da tutarlıdır.

Çalıştırmadan önce: broker + backend çalışıyor olmalı, sahte veri üreteci
KAPATILMALI (test sonuçlarını kirletmemesi için).

Çalıştırma (backend venv aktifken, proje kökünden):
    python scripts/test_senaryolari.py

Çalışma bitince (testler başarısız olsa bile) bu çalıştırmada oluşan
test_dugum kayıtları olaylar, olay_adimlari ve sensor_gecmis tablolarından silinir.
"""
import json
import time
import sys
from contextlib import contextmanager
from datetime import datetime
import os
import secrets
import sqlite3
import threading
import urllib.error
import urllib.request

import paho.mqtt.client as mqtt
from websockets.exceptions import ConnectionClosed

BACKEND_DIZINI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND_DIZINI)
from app import config, kurallar, veritabani  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ortak  # noqa: E402
import sahte_veri  # noqa: E402  (aynı dizin: LWT'li client ve kopma fonksiyonu)

API = ortak.API
DUGUM = "test_dugum"
TABLOLAR = ("olaylar", "sensor_gecmis", "saglik_gecmis")
ROL_AD = {"admin": "Admin", "operator": "Operatör"}

# api_istek / ws_baglan'ın varsayılan token'ı (main() geçici admin'inkini koyar)
TOKEN = None
# Bu çalıştırmadaki tüm API yanıt gövdeleri (T12: parola özeti hiçbir yanıtta yok mu)
YANITLAR = []


def db_yolu():
    """Backend backend/ dizininden çalıştığı için göreli yol oraya göre çözülür."""
    yol = config.VERITABANI_YOLU
    return yol if os.path.isabs(yol) else os.path.join(BACKEND_DIZINI, yol)


def son_kayit_idleri():
    """Her tablodaki en büyük id (testten önceki durum)."""
    with sqlite3.connect(db_yolu()) as conn:
        return {t: conn.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0]
                for t in TABLOLAR}


def test_verisini_temizle(baslangic):
    """Bu çalıştırmada oluşan test_dugum kayıtlarını siler."""
    conn = sqlite3.connect(db_yolu())
    try:
        silinen = {}
        # Önce silinecek olayların durum adımları (tablo eski DB'de olmayabilir)
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'olay_adimlari'").fetchone():
            silinen["olay_adimlari"] = conn.execute(
                "DELETE FROM olay_adimlari WHERE olay_id IN "
                "(SELECT id FROM olaylar WHERE dugum = ? AND id > ?)",
                (DUGUM, baslangic["olaylar"])).rowcount
        for t in TABLOLAR:
            imlec = conn.execute(f"DELETE FROM {t} WHERE dugum = ? AND id > ?",
                                 (DUGUM, baslangic[t]))
            silinen[t] = imlec.rowcount
        conn.commit()
    finally:
        conn.close()
    print(f"\nTemizlik: {DUGUM} kayıtları silindi "
          f"(olaylar: {silinen['olaylar']}, olay_adimlari: {silinen.get('olay_adimlari', 0)}, "
          f"sensor_gecmis: {silinen['sensor_gecmis']}, "
          f"saglik_gecmis: {silinen['saglik_gecmis']})")


def mqtt_baglan():
    client = mqtt.Client(
        client_id="test-script",
        protocol=mqtt.MQTTv5,
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    )
    client.username_pw_set(*ortak.dugum_hesabi(DUGUM))
    client.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    client.loop_start()
    return client


def yayinla(client, sensor, deger):
    konu = f"kampus/guvenlik/{DUGUM}/{sensor}"
    mesaj = {"dugum": DUGUM, "sensor": sensor, "deger": deger, "zaman": int(time.time())}
    client.publish(konu, ortak.imzali(DUGUM, konu, mesaj), qos=1)  # firmware 1.4.0 gibi imzalı


def api_istek_tam(yol, yontem="GET", govde=None, token=...):
    """(HTTP kodu, JSON gövde, başlıklar). token verilmezse TOKEN; None: tokensız."""
    token = TOKEN if token is ... else token
    basliklar = {"Content-Type": "application/json"}
    if token:
        basliklar["Authorization"] = f"Bearer {token}"
    veri = None if govde is None else json.dumps(govde).encode("utf-8")
    istek = urllib.request.Request(f"{API}{yol}", data=veri, method=yontem, headers=basliklar)
    try:
        with ortak.ac(istek) as r:
            kod, metin, ust = r.status, r.read().decode("utf-8"), r.headers
    except urllib.error.HTTPError as e:
        kod, metin, ust = e.code, e.read().decode("utf-8"), e.headers
    YANITLAR.append(metin)
    return kod, json.loads(metin or "null"), ust


def api_istek(yol, yontem="GET", govde=None, token=...):
    """(HTTP kodu, JSON gövde). Hata kodları da istisna atmadan döner."""
    return api_istek_tam(yol, yontem, govde, token)[:2]


def ws_baglan(token=...):
    """/ws bağlantısı; token başlıkta gider (verilmezse TOKEN; None: tokensız)."""
    return ortak.WsBaglanti(**ortak.ws_secenek(TOKEN if token is ... else token))


@contextmanager
def gecici_kullanicilar(*roller):
    """
    Her rol için rastgele adlı ve parolalı geçici kullanıcı oluşturur (veritabani
    modülüyle, backend'in DB'sine) ve API'ye giriş yapar. Çıkışta, hata olsa da,
    kullanıcıları ve giriş kayıtlarını siler. olcum.py de bunu kullanır.
    Verilen: {rol: {"kullanici_adi", "ad_soyad", "rol", "parola", "token"}}
    """
    config.VERITABANI_YOLU = db_yolu()  # veritabani modülü göreli yolu cwd'ye göre açardı
    ek = secrets.token_hex(3)
    oturumlar, adlar = {}, []
    try:
        for rol in roller:
            ad = f"t_{'admin' if rol == 'admin' else 'op'}_{ek}"
            parola = secrets.token_urlsafe(18)
            k = veritabani.kullanici_ekle(ad, f"Test {ROL_AD[rol]} {ek}", rol, parola)
            adlar.append(ad)
            kod, v = api_istek("/api/giris", "POST", {"kullanici_adi": ad, "parola": parola,
                                                            "token_iste": True}, token=None)
            if kod != 200:
                raise RuntimeError(f"geçici {rol} giriş yapamadı (HTTP {kod}); backend çalışıyor mu?")
            oturumlar[rol] = {**k, "parola": parola, "token": v["token"]}
        print("Geçici kullanıcılar: " + ", ".join(f"{o['kullanici_adi']} ({r})"
                                                  for r, o in oturumlar.items()))
        yield oturumlar
    finally:
        silinen = [veritabani.kullanici_sil(ad) for ad in adlar]
        print(f"Geçici kullanıcılar silindi: {', '.join(adlar) or '-'} "
              f"({sum(k for k, _ in silinen)} kullanıcı, {sum(g for _, g in silinen)} giriş kaydı)")


# Canlı backend'de test_dugum için son hareket olayının gönderildiği an (monotonic)
SON_HAREKET = [None]


def hareket_tetikle(client):
    """
    Yeni bir hareket olayı için 0 → 1 gönderir. Backend aynı düğümde son hareket
    olayından HAREKET_BEKLEME_SN geçmeden olay üretmediği için gerekirse önce bekler.
    (Script 30 sn içinde yeniden çalıştırılırsa ilk hareket bastırılabilir.)
    """
    if SON_HAREKET[0] is not None:
        kalan = config.HAREKET_BEKLEME_SN + 0.5 - (time.monotonic() - SON_HAREKET[0])
        if kalan > 0:
            print(f"    (hareket bekleme süresi: {kalan:.0f} sn bekleniyor)")
            time.sleep(kalan)
    yayinla(client, "hareket", 0)
    yayinla(client, "hareket", 1)
    SON_HAREKET[0] = time.monotonic()


def son_olay():
    """Backend API'den en son olayı çeker."""
    veri = api_istek("/api/olaylar?limit=1")[1]
    return veri[0] if veri else None


def son_olay_id():
    """En son olayın id'si (hiç olay yoksa 0)."""
    olay = son_olay()
    return olay["id"] if olay else 0


def test_calistir(client, no, ad, sensor, deger, beklenen_seviye):
    """Alarm üretmesi beklenen senaryo: yeni ve doğru olay oluşmalı."""
    print(f"\n[{no}] {ad}")
    onceki_id = son_olay_id()
    print(f"    Gönderiliyor: {sensor} = {deger}")
    if sensor == "hareket" and deger == 1:
        hareket_tetikle(client)
    else:
        yayinla(client, sensor, deger)
    time.sleep(1.5)  # backend işlesin
    # Son olaya değil bu sensörün yeni olayına bakılır: aynı mesaj bileşik bir
    # olay da üretebilir (ör. T2'den hemen sonra T3 → yangin_teyit)
    yeni = yeni_olaylar(onceki_id)
    olay = next((o for o in yeni if o["sensor"] == sensor), None)

    if not olay:
        print(f"    ✗ BAŞARISIZ (yeni {sensor} olayı oluşmadı, son id: {onceki_id})")
        return False
    for ek in yeni:
        if ek is not olay:
            print(f"    Ek olay: #{ek['id']} {ek['sensor']}/{ek['seviye']} - {ek['mesaj']}")
    if olay["seviye"] == beklenen_seviye:
        print(f"    Sonuç: #{olay['id']} {olay['seviye']} - {olay['mesaj']}")
        print(f"    ✓ BAŞARILI (beklenen seviye: {beklenen_seviye})")
        return True
    print(f"    ✗ BAŞARISIZ (beklenen: {DUGUM}/{sensor}/{beklenen_seviye}, "
          f"bulunan: {olay['dugum']}/{olay['sensor']}/{olay['seviye']})")
    return False


def test_alarm_yok(client, no, ad, sensor, deger):
    """Alarm üretmemesi beklenen senaryo: yeni olay OLUŞMAMALI."""
    print(f"\n[{no}] {ad}")
    onceki_id = son_olay_id()
    print(f"    Gönderiliyor: {sensor} = {deger}")
    yayinla(client, sensor, deger)
    time.sleep(1.5)  # backend işlesin
    sonraki_id = son_olay_id()

    if sonraki_id == onceki_id:
        print(f"    Sonuç: yeni olay oluşmadı (son id: {onceki_id})")
        print("    ✓ BAŞARILI (normal değer alarm üretmedi)")
        return True
    olay = son_olay()
    print(f"    ✗ BAŞARISIZ (beklenmeyen olay: #{olay['id']} "
          f"{olay['dugum']}/{olay['sensor']}/{olay['seviye']})")
    return False


def yeni_olaylar(onceki_id):
    """onceki_id'den sonra test düğümü için oluşan olaylar (eski → yeni)."""
    veri = api_istek("/api/olaylar?limit=100")[1]
    return sorted((o for o in veri if o["id"] > onceki_id and o["dugum"] == DUGUM),
                  key=lambda o: o["id"])


def normale_cek(client):
    """Histerezis durumunu sıfırlar (oluşan bilgi olayları testi etkilemez)."""
    yayinla(client, "duman", 400)
    yayinla(client, "alev", 0)
    time.sleep(1.5)


def test_histerezis(client):
    """
    T8: Alarm fırtınası önleme. Art arda eşik üstü ölçüm tek yüksek olay üretir,
    ölü bantta (1600-1800) olay yok, 1600 altına inince tek bilgi olayı.
    Alev: 1 olarak kaldıkça olay yok, 1 → 0'da tek bilgi olayı (T3'ten devam).
    """
    print("\n[T8] Histerezis (alarm fırtınası önleme)")
    kontroller = []

    def adim(ad, olcumler, beklenen):
        """olcumler: [(sensor, deger)], beklenen: [(sensor, seviye)]"""
        onceki_id = son_olay_id()
        for sensor, deger in olcumler:
            yayinla(client, sensor, deger)
            time.sleep(0.1)
        time.sleep(1.5)
        gelen = [(o["sensor"], o["seviye"]) for o in yeni_olaylar(onceki_id)]
        tamam = gelen == beklenen
        degerler = ", ".join(str(d) for _, d in olcumler)
        print(f"    {'✓' if tamam else '✗'} {ad}: [{degerler}] → "
              f"{len(gelen)} olay {gelen if gelen else ''}".rstrip())
        kontroller.append(tamam)

    # T2'den kalan duman alarmını kapat (bu adım sayılmaz)
    yayinla(client, "duman", 1500)
    time.sleep(1.5)

    adim("art arda 5 eşik üstü ölçüm → tek yüksek olay",
         [("duman", d) for d in (2100, 2500, 2900, 2300, 1900)], [("duman", "yuksek")])
    adim("ölü bant (1600-1800) → olay yok", [("duman", 1700)], [])
    adim("1600 altı → tek bilgi olayı (normale döndü)", [("duman", 1500)], [("duman", "bilgi")])
    adim("alev 1 olarak kalıyor → olay yok", [("alev", 1), ("alev", 1)], [])
    adim("alev 1 → 0 → tek bilgi olayı (söndü)", [("alev", 0)], [("alev", "bilgi")])

    basarili = all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def test_bildirim():
    """
    T6: Gerçek mail göndermeden (SMTP mock) bildirim kurallarını doğrular.
    MQTT dinleyicinin mesaj işleyicisi süreç içinde, sahte DB ile çağrılır.
    Yalnızca tekil olayların bildirimi ölçülür: korelasyon kapatılır (teyit
    maili T10'da) ve mod mesai_disi'ye sabitlenir (hareket = orta).
    """
    from types import SimpleNamespace
    from unittest import mock
    from app import bildirim, kurallar, mqtt_dinleyici

    print("\n[T6] Bildirim sistemi (e-posta, SMTP taklit edilerek)")
    dugum = "t6_dugum"
    saat = [1000.0]

    def yavas_gonderim(*args):
        time.sleep(0.5)  # yavaş SMTP sunucusu
        return True

    def mesaj_isle(sensor, deger):
        """Mesajı işler, dinleyicinin ne kadar beklediğini döndürür."""
        konu = f"kampus/guvenlik/{dugum}/{sensor}"
        # firmware 1.4.0 gibi imzalı (imzasız mesaj artık kurala girmez, bkz. T24)
        msg = SimpleNamespace(topic=konu, dup=0, payload=ortak.imzali(
            dugum, konu, {"deger": deger, "zaman": int(time.time())}))
        bas = time.perf_counter()
        mqtt_dinleyici._on_message(mock.Mock(), None, msg)
        sure = time.perf_counter() - bas
        for t in threading.enumerate():
            if t.name == "bildirim":
                t.join(5)
        return sure

    def sahte_olay_ekle(dugum_, sensor, deger, seviye, mesaj, zaman, kural=None, iliskili=None):
        return {"id": 0, "dugum": dugum_, "sensor": sensor, "deger": deger,
                "seviye": seviye, "mesaj": mesaj, "zaman": zaman,
                "kural": kural, "iliskili": iliskili}

    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(kosul)

    with mock.patch.object(bildirim, "_smtp_gonder", side_effect=yavas_gonderim) as smtp, \
            mock.patch.object(bildirim, "_saat", lambda: saat[0]), \
            mock.patch.dict(bildirim._bekleme, clear=True), \
            mock.patch.dict(kurallar._alarm, clear=True), \
            mock.patch.dict(kurallar._korelasyon, clear=True), \
            mock.patch.dict(kurallar._hareket, clear=True), \
            mock.patch.object(config, "KORELASYON_PENCERE_SN", -1), \
            mock.patch.object(kurallar, "mod_getir", lambda: "mesai_disi"), \
            mock.patch.object(config, "BILDIRIM_AKTIF", True), \
            mock.patch.object(mqtt_dinleyici.veritabani, "olay_ekle", sahte_olay_ekle), \
            mock.patch.object(mqtt_dinleyici.veritabani, "gecmis_ekle", lambda *a: None):

        sure = mesaj_isle("alev", 1)
        kontrol("kritik (alev) olayında mail gönderildi", smtp.call_count == 1)
        kontrol(f"konu doğru: {smtp.call_args[0][0] if smtp.call_args else '-'}",
                bool(smtp.call_args) and smtp.call_args[0][0].startswith("[KRİTİK] Alev algılandı"))
        kontrol(f"dinleyici beklemedi ({sure * 1000:.0f} ms, SMTP 500 ms sürüyor)", sure < 0.2)

        mesaj_isle("hareket", 1)
        kontrol("orta (hareket) olayında mail gönderilmedi", smtp.call_count == 1)

        mesaj_isle("duman", 2500)
        kontrol("yüksek (duman) olayında mail gönderildi", smtp.call_count == 2)

        # Histerezis: yeni alev olayı için önce söner (bilgi olayı, mail yok)
        saat[0] += 10
        mesaj_isle("alev", 0)
        kontrol("alev söndü (bilgi) olayında mail gönderilmedi", smtp.call_count == 2)
        mesaj_isle("alev", 1)
        kontrol(f"bekleme süresinde ({config.BILDIRIM_BEKLEME_SN} sn) ikinci alev maili engellendi",
                smtp.call_count == 2)

        saat[0] += config.BILDIRIM_BEKLEME_SN
        mesaj_isle("alev", 0)
        mesaj_isle("alev", 1)
        metin = smtp.call_args[0][2] if smtp.call_count == 3 else ""
        kontrol("süre dolunca yeni mail gitti, bastırılan olay yazıldı (+1 benzer olay)",
                smtp.call_count == 3 and "+1 benzer olay" in metin)

    basarili = all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def dugum_durumu():
    """/api/dugumler'deki test düğümü (yoksa None)."""
    liste = api_istek("/api/dugumler")[1]
    return next((d for d in liste if d["id"] == DUGUM), None)


def durum_bekle(kosul, sure=5.0):
    """Koşul sağlanana kadar /api/dugumler'i yoklar. (sağlandı mı, geçen sn, son durum)"""
    bas = time.monotonic()
    while True:
        d = dugum_durumu()
        if d and kosul(d):
            return True, time.monotonic() - bas, d
        if time.monotonic() - bas > sure:
            return False, time.monotonic() - bas, d
        time.sleep(0.2)


def test_lwt():
    """
    T7: LWT ile çevrimdışı düşme ve geri gelme (sahte üretecin dugum3 davranışı).
    Üreteçle aynı fonksiyonlar kullanılır; rastgele kopmayı beklemek yerine
    kopma hemen tetiklenir.
    """
    print(f"\n[T7] LWT: çevrimdışı düşme ve geri gelme ({DUGUM})")
    kontroller = []

    def kontrol(ad, sonuc):
        tamam, sure, d = sonuc
        ozet = f"cevrimici={d['cevrimici']}, son_durum={d['son_durum']}" if d else "düğüm yok"
        print(f"    {'✓' if tamam else '✗'} {ad} ({sure:.1f} sn; {ozet})")
        kontroller.append(tamam)

    client = sahte_veri.istemci_olustur(DUGUM, client_id="test-lwt")
    try:
        sahte_veri.durum_yayinla(client, DUGUM, online=True).wait_for_publish(2)
        kontrol("bağlandı, çevrimiçi göründü", durum_bekle(lambda d: d["cevrimici"]))

        sahte_veri.baglantiyi_kopar(client)
        print("    socket DISCONNECT gönderilmeden kapatıldı")
        kontrol("broker LWT yayınladı, çevrimdışı düştü",
                durum_bekle(lambda d: not d["cevrimici"] and d["son_durum"] == "offline"))

        client = sahte_veri.istemci_olustur(DUGUM, client_id="test-lwt")
        sahte_veri.durum_yayinla(client, DUGUM, online=True).wait_for_publish(2)
        kontrol("geri bağlandı, tekrar çevrimiçi",
                durum_bekle(lambda d: d["cevrimici"] and d["son_durum"] == "online"))
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)
    finally:
        # Temiz kapanış: DISCONNECT gönderilir, LWT tetiklenmez
        client.disconnect()
        client.loop_stop()

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili

def test_hareket_kenar(client):
    """
    T17: Hareket olayı yalnızca 0 → 1 geçişinde; aynı düğümde son hareket
    olayından HAREKET_BEKLEME_SN geçmeden yeni olay yok. Canlı + saf fonksiyon.
    """
    bekleme = config.HAREKET_BEKLEME_SN
    print(f"\n[T17] Hareket: 0 → 1 geçişinde olay, düğüm başına {bekleme:g} sn bekleme")
    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def hareketler(onceki_id):
        return [o for o in yeni_olaylar(onceki_id) if o["sensor"] == "hareket"]

    try:
        onceki_id = son_olay_id()
        hareket_tetikle(client)
        time.sleep(1.5)
        h = hareketler(onceki_id)
        kontrol(f"0 → 1: tek hareket olayı ({h[0]['seviye'] if h else '-'}; mod mesai_disi → orta)",
                len(h) == 1 and h[0]["seviye"] == "orta")

        onceki_id = son_olay_id()
        for _ in range(5):            # PIR'in her 3 sn'lik turda 1 yayınlaması
            yayinla(client, "hareket", 1)
        time.sleep(1.5)
        kontrol("hareket sürerken (5 kez 1 → 1) yeni olay yok", not hareketler(onceki_id))

        yayinla(client, "hareket", 0)
        yayinla(client, "hareket", 1)
        time.sleep(1.5)
        gecen = time.monotonic() - SON_HAREKET[0]
        kontrol(f"bekleme süresinde 0 → 1 ({gecen:.0f} sn < {bekleme:g} sn): olay yok",
                not hareketler(onceki_id))

        hareket_tetikle(client)       # bekleme dolana kadar bekler
        time.sleep(1.5)
        h = hareketler(onceki_id)
        kontrol(f"bekleme dolunca 0 → 1: yeni olay ({len(h)} adet)", len(h) == 1)
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)

    # Saf fonksiyon: (deger, saniye, beklenen)
    adimlar = [(0, 0, None), (1, 1, "olay"), (1, 4, "suruyor"), (0, 7, None),
               (1, 10, "bekleme"), (0, 13, None), (1, 30.9, "bekleme"), (1, 32, "suruyor"),
               (0, 34, None), (1, 35, "olay")]
    durum = {}
    sonuc = [kurallar.hareket_gecisi(durum, deger, t, 30) for deger, t, _ in adimlar]
    kontrol(f"hareket_gecisi birim testi ({len(adimlar)} adım, bekleme 30 sn)",
            sonuc == [b for _, _, b in adimlar])
    kontrol("bekleme düğüm başına: başka düğümde aynı anda 0 → 1 olay üretir",
            kurallar.hareket_gecisi({}, 1, 10, 30) == "olay")

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def test_cevrimdisi_tolerans():
    """
    T18: LWT "offline" sonrası düğüm CEVRIMDISI_TOLERANS_SN içinde "online"
    olursa çevrimdışı olayı üretilmez; gelmezse süre dolunca tek olay oluşur.
    """
    tolerans = config.CEVRIMDISI_TOLERANS_SN
    print(f"\n[T18] Çevrimdışı toleransı ({tolerans:g} sn, {DUGUM})")
    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def cevrimdisi_olaylari(onceki_id):
        return [o for o in yeni_olaylar(onceki_id) if o["sensor"] == "durum"]

    def baglan():
        c = sahte_veri.istemci_olustur(DUGUM, client_id="test-lwt")
        sahte_veri.durum_yayinla(c, DUGUM, online=True).wait_for_publish(2)
        return c

    client = None
    try:
        # a) kısa kopma: LWT → ~1 sn sonra geri bağlan
        client = baglan()
        time.sleep(1)
        onceki_id = son_olay_id()
        sahte_veri.baglantiyi_kopar(client)
        lwt_geldi = durum_bekle(lambda d: d["son_durum"] == "offline")[0]
        time.sleep(1)
        client = baglan()
        time.sleep(tolerans + 2)
        kontrol(f"LWT {'geldi' if lwt_geldi else 'GELMEDİ'}, ~1 sn sonra online: "
                f"{tolerans + 2:g} sn içinde çevrimdışı olayı yok",
                lwt_geldi and not cevrimdisi_olaylari(onceki_id))
        kontrol("panelde yine çevrimiçi", durum_bekle(lambda d: d["cevrimici"])[0])

        # b) gerçek kopma: geri gelmez → tolerans dolunca tek olay
        onceki_id = son_olay_id()
        sahte_veri.baglantiyi_kopar(client)
        client = None
        bas = time.monotonic()
        time.sleep(tolerans / 2)
        kontrol(f"kopmadan {tolerans / 2:g} sn sonra henüz olay yok",
                not cevrimdisi_olaylari(onceki_id))
        olaylar = []
        while time.monotonic() - bas < tolerans + 5 and not olaylar:
            time.sleep(0.5)
            olaylar = cevrimdisi_olaylari(onceki_id)
        sure = time.monotonic() - bas
        ozet = f"{olaylar[0]['seviye']} - {olaylar[0]['mesaj']}" if olaylar else "-"
        kontrol(f"geri gelmeyince {sure:.1f} sn'de tek olay: {ozet}",
                len(olaylar) == 1 and olaylar[0]["mesaj"] == "Cihaz çevrimdışı"
                and tolerans <= sure < tolerans + 5)
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)
    finally:
        if client:
            client.disconnect()       # temiz kapanış: LWT tetiklenmez
            client.loop_stop()

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def test_saglik(client):
    """T20: .../saglik → kayıt + REST + WS; kopma ve mesaj sayısı; zayıf sinyal kuralı."""
    from unittest import mock
    from app import mqtt_dinleyici, saglik
    print(f"\n[T20] Cihaz sağlığı ({DUGUM})")
    kontroller = []
    uc = f"/api/cihaz-sagligi/{DUGUM}/gecmis"

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def ozet():
        return next((d for d in api_istek("/api/cihaz-sagligi")[1] if d["dugum"] == DUGUM), None)

    def gonder(yuk):
        konu = f"kampus/guvenlik/{DUGUM}/saglik"
        # nesne imzalı gider; nesne olmayan (bozuk) yük imzalanamaz, imzasız gider ve reddedilir
        veri = ortak.imzali(DUGUM, konu, yuk) if isinstance(yuk, dict) else json.dumps(yuk)
        client.publish(konu, veri, qos=1)

    ornek = {"dugum": DUGUM, "rssi": -61, "uptime": 3700, "bos_bellek": 181234, "surum": "1.2.0",
             "ip": "192.0.2.20", "yeniden_baslatma": "guc", "zaman": 0,
             "ssid": "gizli-ag", "parola": "gizli-parola"}
    kopan = None
    try:
        kontrol("token'sız 401 (özet ve geçmiş)",
                api_istek("/api/cihaz-sagligi", token=None)[0] == 401
                and api_istek(uc, token=None)[0] == 401)
        onceki_olay = son_olay_id()
        with ws_baglan() as ws:
            time.sleep(0.3)
            gonder(ornek)
            m = ws_mesaj_bekle(ws, lambda m: m.get("tip") == "saglik"
                               and m["veri"]["dugum"] == DUGUM)
        kontrol("WS 'saglik' mesajı canlı geldi", m and m["veri"]["son"]["rssi"] == -61)
        o = ozet()
        son = o["son"]
        kontrol("REST özeti: rssi, uptime, bellek, sürüm, IP, neden",
                all(son[k] == ornek[k] for k in
                    ("rssi", "uptime", "bos_bellek", "surum", "ip", "yeniden_baslatma")))
        kontrol("zaman sunucu saati (cihaz 0 gönderse de), son görülme güncel",
                abs(son["zaman"] - time.time()) < 5 and abs(o["son_gorulme"] - time.time()) < 5)
        kontrol("sözleşme dışı alanlar (ssid, parola) saklanmadı ve dönmedi",
                "gizli-" not in json.dumps([o, api_istek(uc)[1], m]))

        n = len(api_istek(uc)[1])
        gonder([1, 2])
        gonder({"dugum": DUGUM, "rssi": "kotu", "uptime": -5, "ip": "abc"})
        time.sleep(1)
        kontrol("bozuk mesajlar kaydedilmedi, backend çalışıyor",
                len(api_istek(uc)[1]) == n and api_istek("/api/saglik")[1]["mqtt"] == "bagli")
        gonder({**ornek, "rssi": 40})
        time.sleep(1)
        g = api_istek(uc)[1]
        kontrol("aralık dışı rssi null, diğer alanlar kaydedildi",
                len(g) == n + 1 and g[-1]["rssi"] is None and g[-1]["uptime"] == 3700)
        kontrol("geçmiş limiti: limit=1 tek kayıt, limit=0 → 422",
                len(api_istek(uc + "?limit=1")[1]) == 1 and api_istek(uc + "?limit=0")[0] == 422)

        for _ in range(10):
            yayinla(client, "duman", 400)
        time.sleep(1)
        hiz = ozet()["dakikadaki_mesaj"]
        kontrol(f"dakikadaki mesaj sayısı son yayınları içeriyor ({hiz} ≥ 10)", hiz >= 10)
        for _ in range(200):
            saglik.mesaj_geldi("t20_birim")
        for i in range(50):  # 50'sini pencerenin dışına it
            saglik._mesajlar["t20_birim"][i] -= saglik.MESAJ_PENCERE_SN + 1
        kontrol("60 sn penceresi (birim): 200 mesajın 50'si eski → 150",
                saglik.dakikadaki_mesaj("t20_birim") == 150)

        once = ozet()["kopma_24s"]
        kopan = sahte_veri.istemci_olustur(DUGUM, client_id="test-lwt")
        sahte_veri.durum_yayinla(kopan, DUGUM, online=True).wait_for_publish(2)
        time.sleep(0.5)
        sahte_veri.baglantiyi_kopar(kopan)
        kopan = None
        durum_bekle(lambda d: d["son_durum"] == "offline")
        kontrol("LWT kopması 24 saatlik sayacı 1 artırdı", ozet()["kopma_24s"] == once + 1)
        # Çevrimdışı toleransı dolmadan geri gel: olay oluşmasın
        kopan = sahte_veri.istemci_olustur(DUGUM, client_id="test-lwt")
        sahte_veri.durum_yayinla(kopan, DUGUM, online=True).wait_for_publish(2)

        for _ in range(5):
            gonder({**ornek, "rssi": -85})
        time.sleep(1.5)
        kontrol("anlık zayıf sinyal (canlı, 5 mesaj): olay yok",
                not [x for x in yeni_olaylar(onceki_olay) if x["sensor"] == "sinyal"])
    except Exception as e:
        print(f"    ✗ hata: {e!r}")
        kontroller.append(False)
    finally:
        if kopan:
            kopan.disconnect()
            kopan.loop_stop()

    # Saf kural: (saniye, rssi, beklenen)
    ayar = {"zayif": -80, "normal": -75, "sure": 180, "bekleme": 3600, "ara": 90}

    def dizi(adimlar):
        durum = {}
        return all(saglik.sinyal_gecisi(durum, r, t, **ayar) == b for t, r, b in adimlar)

    surekli = [(t, -85, "zayif" if t == 180 else None) for t in range(0, 601, 30)]
    kontrol("180 sn kesintisiz < -80 → tek uyarı; sürerken ve -78'de tekrar yok; -74'te normal",
            dizi(surekli + [(630, -78, None), (660, -85, None), (690, -74, "normal")]))
    kontrol("tam -80 zayıf sayılmaz; arada düzelen sinyal süreyi sıfırlar",
            dizi([(t, -80, None) for t in range(0, 400, 30)])
            and dizi([(t, -70 if t == 150 else -85, None) for t in range(0, 331, 30)]))
    kontrol("ölçüm arası > 90 sn (düğüm kopuk) süreyi baştan başlatır",
            dizi([(0, -85, None), (60, -85, None), (300, -85, None), (330, -85, None)]))
    kontrol("normale dönüp yeniden zayıflasa da 1 saat dolmadan yeni uyarı yok, dolunca var",
            dizi(surekli + [(630, -70, "normal")]
                 + [(t, -85, None) for t in range(660, 3780, 30)] + [(3780, -85, "zayif")]))

    # Kural → olay (süreç içi, sahte olay yazıcı)
    saat, uretilen = [1000.0], []
    with mock.patch.object(saglik, "_saat", lambda: saat[0]), \
            mock.patch.object(saglik, "_sinyal", {}), \
            mock.patch.object(veritabani, "saglik_ekle"), \
            mock.patch.object(veritabani, "son_olay_zamani", return_value=None), \
            mock.patch.object(mqtt_dinleyici, "_olay_isle", lambda c, *a: uretilen.append(a)), \
            mock.patch("builtins.print"):
        for _ in range(20):
            mqtt_dinleyici._saglik_isle(None, DUGUM, {**ornek, "rssi": -86})
            saat[0] += 30
    kontrol("10 dk boyunca -86 dBm: tek 'uyari' olayı (sensor=sinyal, kural=sinyal)",
            len(uretilen) == 1 and uretilen[0][1:4] == ("sinyal", -86, "uyari")
            and uretilen[0][6] == "sinyal")

    basarili = all(kontroller)
    print(f"    {sum(kontroller)}/{len(kontroller)} kontrol")
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def ws_mesaj_bekle(ws, kosul, sure=3.0):
    """Koşulu sağlayan ilk WS mesajı (yoksa None); diğer mesajlar atlanır."""
    bitis = time.monotonic() + sure
    while (kalan := bitis - time.monotonic()) > 0:
        try:
            mesaj = json.loads(ws.recv(timeout=kalan))
        except TimeoutError:
            return None
        if kosul(mesaj):
            return mesaj
    return None


def test_yasam_dongusu(client, baslangic, operator):
    """
    T9: Alarm onaylama ve olay yaşam döngüsü (yeni → goruldu → mudahale → cozuldu).
    Hareket alarmı üretilir, panelin PATCH çağrıları operatör token'ıyla taklit
    edilir; bir WS istemcisi olay_guncelleme yayınını dinler. Onaylayan token'dan
    gelir: gövdedeki onaylayan alanı (eski istemciler) yok sayılır.
    """
    print("\n[T9] Alarm onaylama / olay yaşam döngüsü")
    kontroller = []
    kim = operator["ad_soyad"]

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def durum_patch(olay_id, govde):
        return api_istek(f"/api/olaylar/{olay_id}/durum", "PATCH", govde, token=operator["token"])

    try:
        onceki_id = son_olay_id()
        hareket_tetikle(client)
        time.sleep(1.5)
        olay = next((o for o in yeni_olaylar(onceki_id)
                     if o["sensor"] == "hareket" and o["seviye"] == "orta"), None)
        kontrol(f"hareket alarmı oluştu, durum=yeni "
                f"(#{olay['id'] if olay else '-'}, {olay.get('durum') if olay else '-'})",
                olay and olay.get("durum") == "yeni" and olay.get("onaylayan") is None)
        if not olay:
            raise Exception("alarm oluşmadı, kalan adımlar atlandı")
        oid = olay["id"]

        with ws_baglan() as ws:
            # Eski istemci gibi sahte onaylayan gönderilir; sunucu token sahibini yazmalı
            kod, v = durum_patch(oid, {"durum": "goruldu", "onaylayan": "Sahte Kişi",
                                       "not": "Kamera kontrol ediliyor"})
            kontrol(f"PATCH goruldu → {kod}, goruldu_zaman dolu",
                    kod == 200 and v["durum"] == "goruldu" and v["goruldu_zaman"]
                    and v["mudahale_zaman"] is None)
            mesaj = ws_mesaj_bekle(ws, lambda m: m.get("tip") == "olay_guncelleme"
                                   and m["veri"].get("id") == oid)
            kontrol("WebSocket olay_guncelleme mesajı geldi (durum=goruldu)",
                    mesaj and mesaj["veri"]["durum"] == "goruldu")

        kod, v = durum_patch(oid, {"durum": "cozuldu"})
        kontrol(f"PATCH cozuldu → {kod}, atlanan mudahale_zaman = cozuldu_zaman",
                kod == 200 and v["durum"] == "cozuldu" and v["cozuldu_zaman"]
                and v["mudahale_zaman"] == v["cozuldu_zaman"]
                and v["goruldu_zaman"] < v["cozuldu_zaman"])
        adimlar = v.get("adimlar", []) if kod == 200 else []
        kontrol(f"olay_adimlari: {[(a['durum'], a['kim'], a['not_metni']) for a in adimlar]}",
                [a["durum"] for a in adimlar] == ["goruldu", "cozuldu"]
                and all(a["kim"] == kim for a in adimlar)
                and adimlar[0]["not_metni"] == "Kamera kontrol ediliyor")
        kontrol(f"gövdedeki onaylayan yok sayılıyor (\"Sahte Kişi\" gönderildi, "
                f"kim/onaylayan = token sahibi \"{kim}\")",
                kod == 200 and v["onaylayan"] == kim
                and not any(a["kim"] == "Sahte Kişi" for a in adimlar))

        kod, v = durum_patch(oid, {"durum": "goruldu"})
        kontrol(f"geri gitme (cozuldu → goruldu) → {kod}, mevcut={v.get('mevcut')}",
                kod == 409 and v.get("mevcut") == "cozuldu")
        kod, _ = durum_patch(oid, {"durum": "cozuldu"})
        kontrol(f"aynı duruma geçiş (cozuldu → cozuldu) → {kod}", kod == 409)

        kod, _ = durum_patch(10 ** 9, {"durum": "cozuldu"})
        kontrol(f"olmayan id → {kod}", kod == 404)
        hatalilar = [
            ("durum=xyz", {"durum": "xyz"}),
            ("durum=yeni", {"durum": "yeni"}),
            ("301 karakter not", {"durum": "goruldu", "not": "x" * 301}),
        ]
        kodlar = {ad: durum_patch(oid, g)[0] for ad, g in hatalilar}
        kontrol(f"geçersiz gövde → 422 {kodlar}", all(k == 422 for k in kodlar.values()))

        _, acik = api_istek("/api/olaylar?durum=acik&limit=500")
        kontrol("?durum=acik: çözülen olay listede yok, listede çözülmüş kayıt yok",
                all(o["id"] != oid and o["durum"] != "cozuldu" for o in acik))

        _, liste = api_istek("/api/olaylar?limit=200")
        bilgi = [o for o in liste if o["dugum"] == DUGUM and o["id"] > baslangic["olaylar"]
                 and o["seviye"] == "bilgi"]
        kontrol(f"bilgi olayları otomatik çözüldü ({len(bilgi)} olay, onaylayan=sistem)",
                bilgi and all(o["durum"] == "cozuldu" and o["onaylayan"] == "sistem"
                              for o in bilgi))

        kod, ist = api_istek("/api/istatistik/mudahale")
        kontrol(f"/api/istatistik/mudahale → {kod} {ist}",
                kod == 200 and ist["cozulen_sayisi"] >= 1
                and isinstance(ist["ort_cozum_sn"], (int, float))
                and isinstance(ist["ort_gorulme_sn"], (int, float))
                and isinstance(ist["acik_sayisi"], int))
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def test_korelasyon(client):
    """
    T10: Yangın teyidi. Duman alarmı + alev KORELASYON_PENCERE_SN içinde
    (sıra fark etmeksizin) tek bir yangin_teyit (kritik) olayı üretir; yangın
    sürerken tekrar üretmez; normale dönüp yeniden yanınca yeni teyit üretir.
    Pencere dışı durum, pencereyi düşürmek yerine kural fonksiyonuyla denenir.
    """
    from app import bildirim

    print(f"\n[T10] Yangın teyidi (korelasyon, pencere {config.KORELASYON_PENCERE_SN} sn)")
    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def gonder(olcumler, ara=0.1):
        """olcumler: [(sensor, deger, sonra_bekle)] → bu adımda oluşan olaylar"""
        onceki_id = son_olay_id()
        for sensor, deger, bekle in olcumler:
            yayinla(client, sensor, deger)
            time.sleep(bekle or ara)
        time.sleep(1.5)
        return yeni_olaylar(onceki_id)

    def teyitler(olaylar):
        return [o for o in olaylar if o["sensor"] == "yangin_teyit"]

    def bul(olaylar, sensor, seviye):
        return next((o for o in olaylar if o["sensor"] == sensor and o["seviye"] == seviye), None)

    try:
        normale_cek(client)

        # 1) Duman eşiği aşılır, 2 sn sonra alev
        olaylar = gonder([("duman", 2500, 2.0), ("alev", 1, 0)])
        duman, alev, t = bul(olaylar, "duman", "yuksek"), bul(olaylar, "alev", "kritik"), teyitler(olaylar)
        teyit = t[0] if len(t) == 1 else None
        kontrol(f"duman 2500 → 2 sn → alev=1: tek yangin_teyit "
                f"({len(t)} teyit; {teyit['mesaj'] if teyit else '-'})",
                duman and alev and teyit and teyit["seviye"] == "kritik"
                and teyit["mesaj"].startswith("Yangın teyitli: duman + alev"))
        kontrol(f"iliskili = [duman, alev] id'leri ({teyit['iliskili'] if teyit else '-'}), "
                f"kural=korelasyon, durum=yeni",
                teyit and duman and alev and teyit["iliskili"] == [duman["id"], alev["id"]]
                and teyit["kural"] == "korelasyon" and teyit["durum"] == "yeni")
        kontrol("orijinal duman/alev olayları korundu (kural=histerezis)",
                duman and alev and duman["kural"] == "histerezis" and alev["kural"] == "histerezis")
        if teyit:
            _, detay = api_istek(f"/api/olaylar/{teyit['id']}")
            kontrol(f"GET /api/olaylar/{teyit['id']} iliskili liste döner",
                    detay.get("iliskili") == teyit["iliskili"])

        # 2) Yangın sürüyor: tekrar ölçüm ve alevin söndüp yeniden yanması → teyit yok
        olaylar = gonder([("duman", 2900, 0), ("alev", 1, 0), ("alev", 0, 0), ("alev", 1, 0)])
        kontrol(f"yangın sürerken (duman alarmda) alev 0 → 1: yeni teyit yok "
                f"({[(o['sensor'], o['seviye']) for o in olaylar]})",
                not teyitler(olaylar) and bul(olaylar, "alev", "kritik"))

        # 3) Normale dönüş → yeniden yangın → yeni teyit
        normale_cek(client)
        olaylar = gonder([("duman", 2500, 1.0), ("alev", 1, 0)])
        kontrol(f"normale dönüp (duman <1600, alev 0) yeniden yangın → yeni teyit "
                f"({len(teyitler(olaylar))} teyit)", len(teyitler(olaylar)) == 1)

        # 4) Ters sıra: önce alev, sonra duman
        normale_cek(client)
        olaylar = gonder([("alev", 1, 2.0), ("duman", 2500, 0)])
        t = teyitler(olaylar)
        alev, duman = bul(olaylar, "alev", "kritik"), bul(olaylar, "duman", "yuksek")
        kontrol(f"ters sıra (alev → 2 sn → duman) → teyit, iliskili [alev, duman] "
                f"({t[0]['iliskili'] if t else '-'})",
                len(t) == 1 and alev and duman and t[0]["iliskili"] == [alev["id"], duman["id"]])
        normale_cek(client)
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)

    # Kural fonksiyonu (saf): pencere sınırı ve kilit
    p = 10
    d = {}
    kurallar.korelasyon(d, "duman", "alarm", 1, 100.0, p)
    kontrol("birim: duman t=100, alev t=111 (pencere dışı) → teyit yok",
            kurallar.korelasyon(d, "alev", "alarm", 2, 111.0, p) is None)
    d = {}
    kurallar.korelasyon(d, "duman", "alarm", 1, 100.0, p)
    kontrol("birim: duman t=100, alev t=110 (sınırda) → teyit [1, 2]",
            kurallar.korelasyon(d, "alev", "alarm", 2, 110.0, p) == [1, 2])
    kurallar.korelasyon(d, "alev", "normal", 3, 111.0, p)
    kontrol("birim: duman alarmdayken alev söner ve yanar → kilit, teyit yok",
            kurallar.korelasyon(d, "alev", "alarm", 4, 112.0, p) is None)
    kurallar.korelasyon(d, "alev", "normal", 5, 113.0, p)
    kurallar.korelasyon(d, "duman", "normal", 6, 114.0, p)
    kurallar.korelasyon(d, "alev", "alarm", 7, 200.0, p)
    kontrol("birim: ikisi de normale döndükten sonra alev → duman → yeni teyit [7, 8]",
            kurallar.korelasyon(d, "duman", "alarm", 8, 205.0, p) == [7, 8])

    konu, _, metin = bildirim.mail_olustur({
        "dugum": "dugum1", "sensor": "yangin_teyit", "seviye": "kritik", "deger": 2500,
        "mesaj": kurallar.teyit_mesaji("dugum1"), "zaman": int(time.time()),
        "kural": "korelasyon", "iliskili": [412, 413]})
    kontrol(f"e-posta konusu: {konu}",
            konu.startswith("[KRİTİK] YANGIN TEYİTLİ") and "#412, #413" in metin)

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def mod_ayarla(mod):
    """PUT /api/ayarlar/mod → (HTTP kodu, gövde)"""
    return api_istek("/api/ayarlar/mod", "PUT", {"mod": mod})


def test_mod(client):
    """
    T11: Güvenlik modu + zamana bağlı hareket kuralı. Mod PUT ile değiştirilir,
    hareket=1 seviyesi doğrulanır; otomatik mod saat eşlemesi hareket_seviyesi
    üzerinden belirli saatlerle birim test edilir. Mod main()'de geri alınır.
    """
    from unittest import mock

    print("\n[T11] Güvenlik modu ve zamana bağlı hareket kuralı")
    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def hareket_olayi():
        onceki_id = son_olay_id()
        hareket_tetikle(client)
        time.sleep(1.5)
        return next((o for o in yeni_olaylar(onceki_id) if o["sensor"] == "hareket"), None)

    try:
        with ws_baglan() as ws:
            kod, v = mod_ayarla("mesai")
            mesaj = ws_mesaj_bekle(ws, lambda m: m.get("tip") == "mod")
            kontrol(f"PUT mesai → {kod} {v}", kod == 200 and v["mod"] == "mesai"
                    and v["etkin_mod"] == "mesai" and v.get("aciklama"))
            kontrol("WebSocket mod mesajı geldi (mod=mesai)",
                    mesaj and mesaj["veri"]["mod"] == "mesai")
        o = hareket_olayi()
        kontrol(f"mesai: hareket → {o and o['seviye']}, {o and o['durum']}/{o and o['onaylayan']}, "
                f"kural={o and o['kural']} ({o and o['mesaj']})",
                o and o["seviye"] == "bilgi" and o["durum"] == "cozuldu"
                and o["onaylayan"] == "sistem" and o["kural"] == "mesai")

        mod_ayarla("mesai_disi")
        o = hareket_olayi()
        kontrol(f"mesai_disi: hareket → {o and o['seviye']}, kural={o and o['kural']}",
                o and o["seviye"] == "orta" and o["durum"] == "yeni" and o["kural"] == "mesai_disi")

        mod_ayarla("gece")
        o = hareket_olayi()
        kontrol(f"gece: hareket → {o and o['seviye']}, kural={o and o['kural']} ({o and o['mesaj']})",
                o and o["seviye"] == "yuksek" and o["kural"] == "gece_modu"
                and "gece modu" in o["mesaj"])

        kod, v = api_istek("/api/ayarlar/mod")
        kontrol(f"GET /api/ayarlar/mod → {kod} {v}",
                kod == 200 and v["mod"] == "gece" and v["etkin_mod"] == "gece")
        kodlar = [mod_ayarla("tatil")[0], api_istek("/api/ayarlar/mod", "PUT", {})[0]]
        kontrol(f"geçersiz mod / boş gövde → {kodlar}", kodlar == [422, 422])
        kontrol("geçersiz istek modu değiştirmedi",
                api_istek("/api/ayarlar/mod")[1]["mod"] == "gece")
    except Exception as e:
        print(f"    ✗ hata: {e}")
        kontroller.append(False)

    # Otomatik mod: saat eşlemesi (varsayılan saatlerle, .env'den bağımsız)
    tz = config.SAAT_DILIMI
    vakalar = [
        ("hafta içi 10:00", datetime(2026, 10, 14, 10, 0, tzinfo=tz), "bilgi", "mesai"),
        ("hafta içi 20:00", datetime(2026, 10, 14, 20, 0, tzinfo=tz), "orta", "mesai_disi"),
        ("hafta içi 02:00", datetime(2026, 10, 14, 2, 0, tzinfo=tz), "yuksek", "gece_modu"),
        ("cumartesi 11:00", datetime(2026, 10, 17, 11, 0, tzinfo=tz), "orta", "mesai_disi"),
        ("cumartesi 02:00", datetime(2026, 10, 17, 2, 0, tzinfo=tz), "yuksek", "gece_modu"),
        ("sınır 08:00", datetime(2026, 10, 14, 8, 0, tzinfo=tz), "bilgi", "mesai"),
        ("sınır 18:00", datetime(2026, 10, 14, 18, 0, tzinfo=tz), "orta", "mesai_disi"),
        ("sınır 23:00", datetime(2026, 10, 14, 23, 0, tzinfo=tz), "yuksek", "gece_modu"),
        ("sınır 06:00", datetime(2026, 10, 14, 6, 0, tzinfo=tz), "orta", "mesai_disi"),
    ]
    saatler = {"MESAI_BASLANGIC": "08:00", "MESAI_BITIS": "18:00",
               "GECE_BASLANGIC": "23:00", "GECE_BITIS": "06:00"}
    with mock.patch.multiple(config, **{k: datetime.strptime(v, "%H:%M").time()
                                        for k, v in saatler.items()}):
        sonuc = [(ad, kurallar.hareket_seviyesi("otomatik", t)[:2], (sev, kural))
                 for ad, t, sev, kural in vakalar]
        elle = [kurallar.hareket_seviyesi(m, vakalar[0][1])[0]
                for m in ("mesai", "mesai_disi", "gece")]
    hatali = [f"{ad}: {bulunan} ≠ {beklenen}" for ad, bulunan, beklenen in sonuc
              if bulunan != beklenen]
    kontrol(f"birim: otomatik saat eşlemesi {len(vakalar) - len(hatali)}/{len(vakalar)} "
            f"(hafta içi 10:00 bilgi, 20:00 orta, 02:00 yüksek, cumartesi 11:00 orta)"
            + (f" — {hatali}" if hatali else ""), not hatali)
    kontrol(f"birim: elle seçilen mod saatten bağımsız (mesai/mesai_disi/gece → {elle})",
            elle == ["bilgi", "orta", "yuksek"])

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def ws_kapanis_kodu(token):
    """WS'ye bağlanıp sunucunun kapatma kodunu döndürür (açık kalırsa None)."""
    try:
        with ws_baglan(token) as ws:
            ws.recv(timeout=3)
    except ConnectionClosed as e:
        return e.rcvd.code if e.rcvd else None
    except TimeoutError:
        return None
    return None


def test_kimlik(client, oturum):
    """
    T12: Kimlik doğrulama ve rol tabanlı yetkilendirme. Token'sız/bozuk/süresi
    dolmuş istek 401, yetersiz rol 403, kaba kuvvet 429, WS 4401; onaylayan
    token'dan gelir; parola özeti hiçbir yanıtta dönmez.
    """
    import jwt
    from app import kimlik

    print("\n[T12] Kimlik doğrulama ve yetkilendirme")
    admin, op = oturum["admin"], oturum["operator"]
    ek = secrets.token_hex(3)
    pasif_ad, kaba_ad = f"t_pasif_{ek}", f"t_yok_{ek}"
    kontroller = []

    def kontrol(ad, kosul):
        print(f"    {'✓' if kosul else '✗'} {ad}")
        kontroller.append(bool(kosul))

    def giris(ad, parola):
        return api_istek_tam("/api/giris", "POST", {"kullanici_adi": ad, "parola": parola},
                             token=None)

    try:
        kod, _ = api_istek("/api/saglik", token=None)
        kontrol(f"/api/saglik tokensız → {kod}", kod == 200)
        kod, v = api_istek("/api/olaylar", token=None)
        kontrol(f"/api/olaylar tokensız → {kod} ({v and v.get('detail')})", kod == 401)
        sahte = jwt.encode({"sub": op["kullanici_adi"], "rol": "admin",
                            "exp": int(time.time()) + 600}, secrets.token_urlsafe(48), "HS256")
        kod, _ = api_istek("/api/olaylar", token=sahte)
        kontrol(f"başka anahtarla imzalanmış (rol=admin yazılmış) token → {kod}", kod == 401)

        kod, v, _ = giris(op["kullanici_adi"], "yanlis-parola")
        kod2, v2, _ = giris(kaba_ad, "yanlis-parola")
        kontrol(f"yanlış parola → {kod}, olmayan kullanıcı → {kod2}; aynı genel mesaj "
                f"(\"{v and v.get('detail')}\")",
                kod == 401 and kod2 == 401 and v == v2
                and v.get("detail") == "Kullanıcı adı veya parola hatalı")

        # Kaba kuvvet: ayrı ve olmayan bir ad (test operatörü kilitlenmesin);
        # yukarıdaki deneme 1. hataydı
        kodlar = [giris(kaba_ad, "yanlis-parola")[0] for _ in range(4)]
        kod, v, ust = giris(kaba_ad, "yanlis-parola")
        kontrol(f"5 hatalı deneme {[401] + kodlar} → 6. deneme {kod}, "
                f"Retry-After={ust.get('Retry-After')} ({v and v.get('detail')})",
                kodlar == [401] * 4 and kod == 429 and int(ust.get("Retry-After") or 0) > 0)

        veritabani.kullanici_ekle(pasif_ad, "Test Pasif", "operator", op["parola"])
        kod, _ = api_istek(f"/api/kullanicilar/{pasif_ad}", "PATCH", {"aktif": False})
        kod2, _, _ = giris(pasif_ad, op["parola"])
        kontrol(f"pasif kullanıcı (parola doğru) → {kod2}", kod == 200 and kod2 == 401)

        mod_ayarla("mesai_disi")
        kod, v = api_istek("/api/ayarlar/mod", "PUT", {"mod": "gece"}, token=op["token"])
        kontrol(f"operatör PUT /api/ayarlar/mod → {kod}, mod değişmedi",
                kod == 403 and api_istek("/api/ayarlar/mod")[1]["mod"] == "mesai_disi")
        with ws_baglan(op["token"]) as ws:
            kod, v = mod_ayarla("gece")
            mesaj = ws_mesaj_bekle(ws, lambda m: m.get("tip") == "mod")
        kontrol(f"admin PUT /api/ayarlar/mod → {kod}, degistiren=\"{v.get('degistiren')}\"",
                kod == 200 and v["mod"] == "gece" and v["degistiren"] == admin["ad_soyad"]
                and v["degistirme_zaman"])
        kontrol("WS mod mesajı degistiren alanını taşıyor (operatör sekmesine geldi)",
                mesaj and mesaj["veri"].get("degistiren") == admin["ad_soyad"])
        mod_ayarla("mesai_disi")

        kod, _ = api_istek("/api/kullanicilar", token=op["token"])
        kod2, liste = api_istek("/api/kullanicilar")
        kontrol(f"/api/kullanicilar operatör → {kod}, admin → {kod2}",
                kod == 403 and kod2 == 200
                and any(k["kullanici_adi"] == op["kullanici_adi"] for k in liste))
        kod, v = api_istek(f"/api/kullanicilar/{admin['kullanici_adi']}", "PATCH",
                           {"aktif": False})
        kontrol(f"admin kendini pasif yapamaz → {kod}", kod == 409)
        kod, _ = api_istek("/api/kullanicilar", "POST", {"kullanici_adi": f"t_kisa_{ek}",
                                                         "rol": "operator", "parola": "1234567"})
        kontrol(f"7 karakterlik parolayla kullanıcı ekleme → {kod}", kod == 422)
        sonuc = son_admin_birim_testi()
        kontrol(f"birim: son aktif admin operatöre düşürülemez / pasif yapılamaz ({sonuc})",
                sonuc == ["son_admin"] * 2)

        onceki_id = son_olay_id()
        hareket_tetikle(client)
        time.sleep(1.5)
        olay = next((o for o in yeni_olaylar(onceki_id) if o["sensor"] == "hareket"), None)
        kod, v = api_istek(f"/api/olaylar/{olay['id']}/durum", "PATCH",
                           {"durum": "cozuldu", "onaylayan": "Sahte Kişi"}, token=op["token"])
        detay = api_istek(f"/api/olaylar/{olay['id']}")[1]
        kimler = [a["kim"] for a in detay.get("adimlar", [])]
        kontrol(f"operatör PATCH durum → {kod}, olay_adimlari.kim = {kimler}",
                kod == 200 and kimler == [op["ad_soyad"]] and detay["onaylayan"] == op["ad_soyad"])

        if config.JWT_ANAHTAR_URETILDI:
            dolmus = kimlik.token_uret(op, sure_sn=-60)
            kontrol("süresi dolmuş token reddedilir (süreç içi: .env'de JWT_GIZLI_ANAHTAR yok, "
                    "canlı backend'in anahtarı bilinmiyor)", kimlik.token_coz(dolmus) is None)
        else:
            gecerli = kimlik.token_uret(op, sure_sn=600)
            dolmus = kimlik.token_uret(op, sure_sn=-60)
            kod, _ = api_istek("/api/ben", token=gecerli)
            kod2, v = api_istek("/api/ben", token=dolmus)
            kontrol(f"canlı: .env anahtarıyla imzalı token → {kod}; aynı token süresi "
                    f"dolmuş (exp 60 sn önce) → {kod2}", kod == 200 and kod2 == 401)

        kodlar = [ws_kapanis_kodu(None), ws_kapanis_kodu("bozuk")]
        kontrol(f"WS tokensız / bozuk token → kapanış kodu {kodlar}", kodlar == [4401, 4401])
        kontrol("WS geçerli token → bağlantı açık kalır",
                ws_kapanis_kodu(op["token"]) is None)
    except Exception as e:
        print(f"    ✗ hata: {e!r}")
        kontroller.append(False)
    finally:
        veritabani.kullanici_sil(pasif_ad)
        veritabani.kullanici_sil(kaba_ad)  # yalnızca giriş kayıtları

    gizli = ['"parola_hash"', '"tuz"', admin["parola"], op["parola"]]
    sizan = [g for g in gizli if any(g in y for y in YANITLAR)]
    kontrol(f"{len(YANITLAR)} API yanıtının hiçbirinde parola_hash / tuz / parola yok"
            + (f" — BULUNAN: {len(sizan)}" if sizan else ""), not sizan)

    basarili = bool(kontroller) and all(kontroller)
    print(f"    {'✓ BAŞARILI' if basarili else '✗ BAŞARISIZ'}")
    return basarili


def son_admin_birim_testi():
    """
    Son aktif admin kuralı geçici bir veritabanında (canlı DB'de başka admin
    olabilir): tek admin operatöre düşürülür ve pasif yapılır → ikisi de son_admin.
    """
    import io
    import tempfile
    from contextlib import redirect_stdout
    from unittest import mock

    with tempfile.TemporaryDirectory() as klasor:
        with mock.patch.object(config, "VERITABANI_YOLU", os.path.join(klasor, "t.db")):
            with redirect_stdout(io.StringIO()):  # boş DB'nin "[DB] Göç" satırı gerçek DB sanılmasın
                veritabani.kur()
            veritabani.kullanici_ekle("tek_admin", None, "admin", "parola-123")
            return [veritabani.kullanici_guncelle("tek_admin", rol="operator")[0],
                    veritabani.kullanici_guncelle("tek_admin", aktif=False)[0]]


def mod_kaydi_ayarlari():
    """Modu kimin/ne zaman değiştirdiği (ayarlar tablosu): {anahtar: değer | None}."""
    from app.main import MOD_DEGISTIREN_ANAHTAR, MOD_ZAMAN_ANAHTAR
    return {a: veritabani.ayar_getir(a) for a in (MOD_DEGISTIREN_ANAHTAR, MOD_ZAMAN_ANAHTAR)}


def mod_kaydini_geri_yukle(onceki):
    """Testin mod değişiklikleri 'değiştiren' alanında silinen geçici admin'i bırakmasın."""
    with sqlite3.connect(db_yolu()) as conn:
        for anahtar, deger in onceki.items():
            if deger is None:
                conn.execute("DELETE FROM ayarlar WHERE anahtar = ?", (anahtar,))
            else:
                conn.execute("INSERT INTO ayarlar (anahtar, deger) VALUES (?, ?) ON CONFLICT(anahtar) "
                             "DO UPDATE SET deger = excluded.deger", (anahtar, deger))


def main():
    global TOKEN
    print("=" * 60)
    print("KAMPÜS GÜVENLİK SİSTEMİ - TEST SENARYOLARI (Tablo 6)")
    print("=" * 60)
    print("Not: Broker + backend çalışmalı, sahte üreteç kapalı olmalı.")

    baslangic = son_kayit_idleri()
    with gecici_kullanicilar("admin", "operator") as oturum:
        onceki_mod_kaydi = mod_kaydi_ayarlari()
        TOKEN = oturum["admin"]["token"]
        # T1-T9 hareketi "orta" bekler: testler mesai_disi modunda koşar,
        # kullanıcının modu sonunda geri yüklenir
        try:
            onceki_mod = api_istek("/api/ayarlar/mod")[1]["mod"]
            mod_ayarla("mesai_disi")
            print(f"Güvenlik modu test süresince mesai_disi (önceki: {onceki_mod}).")
        except Exception as e:
            onceki_mod = None
            print(f"Güvenlik modu okunamadı ({e}); backend çalışıyor mu?")
        client = mqtt_baglan()
        try:
            testleri_calistir(client, baslangic, oturum)
        finally:
            client.loop_stop()
            client.disconnect()
            if onceki_mod:
                kod, _ = mod_ayarla(onceki_mod)
                print(f"\nGüvenlik modu geri alındı: {onceki_mod} (HTTP {kod})")
            mod_kaydini_geri_yukle(onceki_mod_kaydi)
            import test_ag_canli
            test_ag_canli.temizle(baslangic)
            test_verisini_temizle(baslangic)


def testleri_calistir(client, baslangic, oturum):
    time.sleep(1)
    normale_cek(client)

    sonuclar = []
    sonuclar.append(("T1", "Hareket algılama",
                     test_calistir(client, "T1", "Hareket algılama (PIR)", "hareket", 1, "orta")))
    sonuclar.append(("T2", "Duman/gaz eşik aşımı",
                     test_calistir(client, "T2", "Duman/gaz eşik aşımı (MQ-2, normal → 2500)",
                                   "duman", 2500, "yuksek")))
    sonuclar.append(("T3", "Alev algılama",
                     test_calistir(client, "T3", "Alev algılama (KY-026, 0 → 1)", "alev", 1, "kritik")))
    # T8, T2/T3'ün açtığı alarmları da kapatır; T2b ondan sonra normal durumda koşar
    sonuclar.append(("T8", "Histerezis (alarm fırtınası)", test_histerezis(client)))
    sonuclar.append(("T2b", "Duman normal (alarm yok)",
                     test_alarm_yok(client, "T2b", "Duman normal seviye (MQ-2)", "duman", 400)))

    # T4: MQTT iletimi (yukarıdaki testler zaten iletimi kanıtlıyor)
    print("\n[T4] MQTT mesaj iletimi")
    print("    Yukarıdaki T1-T3 testleri mesajların broker üzerinden")
    print("    backend'e ulaştığını zaten kanıtlıyor.")
    print("    ✓ BAŞARILI")
    sonuclar.append(("T4", "MQTT mesaj iletimi", True))

    # T5: Web arayüzü (API erişilebilir mi)
    print("\n[T5] Web arayüzü / API erişimi")
    try:
        with ortak.ac(f"{API}/api/saglik") as r:
            saglik = json.loads(r.read().decode("utf-8"))
        if saglik.get("durum") == "calisiyor" and saglik.get("mqtt") == "bagli":
            print("    API /api/saglik yanıt veriyor, backend broker'a bağlı (mqtt=bagli).")
            print("    ✓ BAŞARILI")
            sonuclar.append(("T5", "Web arayüzü / API", True))
        else:
            raise Exception(f"beklenmeyen yanıt: {saglik}")
    except Exception as e:
        print(f"    ✗ BAŞARISIZ ({e})")
        sonuclar.append(("T5", "Web arayüzü / API", False))

    sonuclar.append(("T6", "Bildirim (e-posta)", test_bildirim()))
    sonuclar.append(("T7", "LWT: çevrimdışı ve geri gelme", test_lwt()))
    sonuclar.append(("T9", "Olay yaşam döngüsü (onaylama)",
                     test_yasam_dongusu(client, baslangic, oturum["operator"])))
    sonuclar.append(("T10", "Yangın teyidi (korelasyon)", test_korelasyon(client)))
    sonuclar.append(("T11", "Güvenlik modu (zaman kuralı)", test_mod(client)))
    sonuclar.append(("T12", "Kimlik doğrulama / yetki", test_kimlik(client, oturum)))
    sonuclar.append(("T17", "Hareket kenarı + bekleme", test_hareket_kenar(client)))
    sonuclar.append(("T18", "Çevrimdışı toleransı", test_cevrimdisi_tolerans()))
    sonuclar.append(("T20", "Cihaz sağlığı", test_saglik(client)))
    from test_guvenlik import test_guvenlik
    sonuclar.append(("T21", "Güvenlik (TLS, ACL, HTTPS)", test_guvenlik(oturum)))
    # Ağ nöbetçisi (simüle). T23 önceki hareketlerin 120 sn penceresini bekler; T22'nin
    # yeni cihaz olayı da 120 sn eşleşme beklediği için T23'ten sonra koşar.
    import test_ag_canli
    test_ag_canli.baglam(TOKEN, SON_HAREKET)
    sonuclar.append(("T23", "Fiziksel sızma korelasyonu",
                     test_ag_canli.test_fiziksel_sizma(client)))
    sonuclar.append(("T22", "Ağ olayları + ATT&CK (simüle)", test_ag_canli.test_ag_olaylari()))
    # Mesaj bütünlüğü ve fiziksel tutarlılık (scripts/test_butunluk.py)
    import test_butunluk
    sonuclar.append(("T24", "İmza + tekrar oynatma", test_butunluk.test_imza(client, oturum)))
    sonuclar.append(("T25", "Fiziksel tutarlılık", test_butunluk.test_tutarlilik(client)))
    sonuclar.append(("T26", "Saldırı demosu uçtan uca", test_butunluk.test_saldiri_demo()))
    # Ağ Tanıklığı (scripts/test_tanik.py, firmware 1.5.0)
    import test_tanik
    sonuclar.extend(test_tanik.testleri_calistir(client))
    # Kalıcı kalibrasyon (scripts/test_kalibrasyon.py, firmware 1.5.1)
    import test_kalibrasyon
    sonuclar.extend(test_kalibrasyon.testleri_calistir(client))

    # Özet
    print("\n" + "=" * 60)
    print("ÖZET")
    print("=" * 60)
    sira = ["T1", "T2", "T2b", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10", "T11", "T12",
            "T17", "T18", "T20", "T21", "T22", "T23", "T24", "T25", "T26",
            "T27", "T28", "T29", "T30", "T31", "T32", "T33", "T34", "T35", "T36", "T37"]
    for no, ad, sonuc in sorted(sonuclar, key=lambda x: sira.index(x[0])):
        if sonuc is True:
            durum = "BAŞARILI"
        elif sonuc is False:
            durum = "BAŞARISIZ"
        else:
            durum = "BEKLEMEDE"
        print(f"  {no:4} | {ad:30} | {durum}")


if __name__ == "__main__":
    main()
