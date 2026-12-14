"""
MQTT dinleyici.
Broker'a bağlanır, sensör konularına abone olur, gelen JSON mesajları
kural motoruyla değerlendirir ve veritabanına kaydeder.
paho-mqtt 2.x callback API'si kullanılır.
"""
import json
import time
import threading
import paho.mqtt.client as mqtt

from app import ag, bildirim, butunluk, config, kurallar, saglik, tutarlilik, veritabani

# Yeni bir olay oluştuğunda haber verilecek dış fonksiyon (main.py bağlayacak).
# WebSocket ile React'e canlı iletim için kullanılacak. Şimdilik None.
olay_geri_cagirma = None
# Yeni sağlık özeti geldiğinde çağrılır (main.py → WebSocket "saglik")
saglik_geri_cagirma = None
# Ağ envanteri ya da nöbetçi durumu değişince çağrılır (main.py → WebSocket "ag")
ag_geri_cagirma = None

# Backend'in broker bağlantısı (/api/saglik bunu döndürür)
bagli = False

# Çevrimdışı toleransı: dugum -> bekleyen threading.Timer. LWT "offline"
# gelince olay CEVRIMDISI_TOLERANS_SN sonra yazılır; o sürede "online" gelirse
# zamanlayıcı iptal edilir ve olay üretilmez (kısa yeniden bağlanma).
_cevrimdisi_bekleyen = {}
_cevrimdisi_kilit = threading.Lock()


def _dugum_cikar(topic):
    """kampus/guvenlik/<dugum>/<sensor> -> (dugum, sensor)"""
    parcalar = topic.split("/")
    if len(parcalar) >= 4:
        return parcalar[2], parcalar[3]
    return "bilinmeyen", "bilinmeyen"


def _on_connect(client, userdata, flags, reason_code, properties):
    global bagli
    bagli = reason_code == 0
    if reason_code == 0:
        print("[MQTT] Broker'a bağlanıldı.")
        for konu, qos in config.MQTT_KONULAR:
            client.subscribe(konu, qos)
            print(f"[MQTT] Abone olundu: {konu} (QoS {qos})")
    else:
        print(f"[MQTT] Bağlantı hatası, kod: {reason_code}")


def _on_disconnect(client, userdata, flags, reason_code, properties):
    global bagli
    bagli = False
    print(f"[MQTT] Broker bağlantısı koptu (kod: {reason_code}), yeniden denenecek.")


# Mesaj bütünlüğü reddi -> güvenlik olayı mesaj başlığı
RED_BASLIK = {
    "imza_yok": "İmzasız mesaj reddedildi",
    "imza_gecersiz": "Geçersiz imzalı mesaj reddedildi",
    "tekrar_oynatma": "Tekrar oynatılan mesaj reddedildi",
}


def _on_message(client, userdata, msg):
    """Her gelen mesajda çalışır."""
    dugum, sensor = _dugum_cikar(msg.topic)
    if dugum in kurallar.AG_DUGUMLERI:
        try:
            veri = json.loads(msg.payload.decode("utf-8"))
        except Exception as e:
            print(f"[MQTT] JSON çözülemedi: {msg.payload!r} ({e})")
            return
        _ag_isle(client, dugum, sensor, veri)
        return

    # Bütünlük: imzasız / yanlış imzalı / tekrar oynatılan mesaj kural motoruna girmez
    sonuc = butunluk.dogrula(msg.topic, dugum, msg.payload, dup=bool(getattr(msg, "dup", 0)))
    if not sonuc.kabul:
        if sonuc.durum == "bozuk":
            print(f"[MQTT] JSON çözülemedi: {msg.payload[:120]!r} ({sonuc.neden})")
        elif sonuc.durum in RED_BASLIK:
            _butunluk_olayi(client, dugum, sensor, sonuc)
        return
    veri = sonuc.veri
    if sensor == "saglik":
        saglik.mesaj_geldi(dugum)
        _saglik_isle(client, dugum, veri)
        return
    # durum mesajlarında alan adı 'durum', diğerlerinde 'deger'
    if sensor == "durum":
        durum_metin = veri.get("durum", "online")
        deger = 1 if durum_metin == "online" else 0
    else:
        deger = veri.get("deger", 0)
    zaman = veri.get("zaman") or int(time.time())
    if not (sensor == "durum" and deger == 0):  # offline'ı (LWT) broker yayınlar
        saglik.mesaj_geldi(dugum)

    # Fiziksel tutarlılık: şüpheli ölçüm ayrı olay olur, alarmı bastırmaz
    sayisal = tutarlilik.sayi_mi(deger)
    if sensor in ("duman", "hareket", "alev"):
        for tur, aciklama in tutarlilik.denetle(dugum, sensor, deger):
            _supheli_veri_olayi(client, dugum, sensor, deger if sayisal else 0, tur, aciklama)
        if not sayisal:
            return  # sayı olmayan değer kurala ve geçmişe giremez (karşılaştırılamaz)

    # Ham okumayı geçmişe yaz (trend için)
    try:
        veritabani.gecmis_ekle(dugum, sensor, deger, zaman)
    except Exception as e:
        print(f"[DB] gecmis_ekle hatası: {e}")

    if sensor == "durum":
        _durum_isle(client, dugum, deger, zaman)
        return

    # Kural motoruyla değerlendir
    alarm_var, seviye, mesaj, kural = kurallar.degerlendir(dugum, sensor, deger)

    print(f"[OLAY] {dugum}/{sensor} deger={deger} -> {seviye}: {mesaj}")

    if not alarm_var:
        return
    olay = _olay_isle(client, dugum, sensor, deger, seviye, mesaj, zaman, kural)
    if olay is not None and sensor == "hareket":
        _sizma_kontrol(client, "hareket", olay, dugum, zaman)
    if olay is None or sensor not in ("duman", "alev"):
        return

    # Yangın teyidi: duman alarmı + alev pencere içinde → bileşik kritik olay
    gecis = "normal" if seviye == "bilgi" else "alarm"
    iliskili = kurallar.korelasyona_bildir(dugum, sensor, gecis, olay["id"])
    if iliskili:
        duman = deger if sensor == "duman" else _son_duman(dugum)
        print(f"[KORELASYON] {dugum}: yangın teyitli, ilişkili olaylar {iliskili}")
        _olay_isle(client, dugum, "yangin_teyit", duman, "kritik",
                   kurallar.teyit_mesaji(dugum), zaman, "korelasyon", iliskili)


def _butunluk_olayi(client, dugum, sensor, sonuc):
    """Reddedilen mesaj: yüksek seviyeli güvenlik olayı (aynı tür için bekleme süresiyle)."""
    print(f"[IMZA] {dugum}/{sensor} REDDEDİLDİ: {sonuc.durum} ({sonuc.neden})")
    izin, bastirilan = butunluk.olay_izni(dugum, sonuc.durum)
    if not izin:
        return
    mesaj = f"{RED_BASLIK[sonuc.durum]}: {sensor} · {sonuc.neden}"
    if bastirilan:
        mesaj += f" (+{bastirilan} ret, son olaydan beri)"
    _olay_isle(client, dugum, sonuc.durum, 1 + bastirilan, "yuksek", mesaj,
               int(time.time()), "butunluk")


def _supheli_veri_olayi(client, dugum, sensor, deger, tur, aciklama):
    """Fiziksel olarak tutarsız ölçüm: orta seviye 'supheli_veri' olayı (alarmdan ayrı)."""
    print(f"[TUTARLILIK] {dugum}/{sensor} şüpheli ({tur}): {aciklama.replace('→', '->')}")
    izin, bastirilan = butunluk.olay_izni(dugum, f"supheli_veri:{tur}")
    if not izin:
        return
    mesaj = f"Şüpheli veri (olası sahte ölçüm ya da arıza): {aciklama}"
    if bastirilan:
        mesaj += f" (+{bastirilan} benzer, son olaydan beri)"
    deger = int(max(-2 ** 31, min(2 ** 31 - 1, deger)))  # olaylar.deger INTEGER
    _olay_isle(client, dugum, "supheli_veri", deger, "orta", mesaj, int(time.time()),
               f"tutarlilik_{tur}")


def _ag_isle(client, ag_dugum, konu, veri):
    """
    kampus/guvenlik/ag/<konu>: ağ nöbetçisi. Yalnızca olay, envanter ve durum işlenir;
    "ag" bir sensör düğümü olmadığı için ag/hareket gibi konular yok sayılır.
    """
    if konu == "olay":
        ag.mesaj_geldi(ag_dugum)
        cozum = ag.olay_coz(veri)
        if cozum is None:
            print("[AG] geçersiz olay mesajı yok sayıldı")
            return
        tur, mac, ip, neden, sayi, eski_mac = cozum
        seviye, kural, mesaj = kurallar.ag_olayi(tur, mac, ip, neden, sayi, eski_mac)
        zaman = int(time.time())  # olay zamanı sunucu saati (laptop saati ile aynı makine)
        print(f"[AG] {tur} -> {seviye}: {mesaj}")
        olay = _olay_isle(client, ag_dugum, tur, sayi or 1, seviye, mesaj, zaman, kural)
        if olay is not None and tur == "yeni_cihaz":
            _sizma_kontrol(client, "yeni_cihaz", olay, None, zaman, ag_dugum)
    elif konu == "envanter":
        sayi = ag.envanter_isle(veri, ag_dugum)
        print(f"[AG] {ag_dugum} envanter: {sayi} cihaz")
    elif konu == "durum":
        ag.durum_isle(veri, ag_dugum)
        print(f"[AG] {ag_dugum} {veri.get('durum') if isinstance(veri, dict) else '?'}")
    else:
        print(f"[AG] beklenmeyen konu yok sayıldı: ag/{konu}")
        return
    if ag_geri_cagirma:
        try:
            ag_geri_cagirma(ag.ozet())
        except Exception as e:
            print(f"[AG] geri çağırma hatası: {e}")


def _sizma_kontrol(client, tur, olay, dugum, zaman, kaynak=None):
    """Hareket ya da yeni cihaz olayı: fiziksel sızma korelasyonu."""
    sonuc = kurallar.sizmaya_bildir(tur, olay["id"], dugum, kaynak)
    if not sonuc:
        return
    hareket_dugumu, iliskili = sonuc
    kural, mesaj = kurallar.sizma_olayi(hareket_dugumu)
    print(f"[KORELASYON] {hareket_dugumu}: fiziksel sızma, ilişkili olaylar {iliskili}")
    _olay_isle(client, hareket_dugumu, "fiziksel_sizma", 1, "kritik", mesaj, zaman,
               kural, iliskili)


def _saglik_isle(client, dugum, veri):
    """Sağlık mesajı: kaydet, zayıf sinyal kuralı, canlı ilet."""
    try:
        kayit = saglik.isle(dugum, veri)
    except Exception as e:
        print(f"[DB] sağlık kaydı hatası: {e}")
        return
    if kayit is None:
        print(f"[SAGLIK] {dugum}: geçersiz mesaj yok sayıldı")
        return
    print(f"[SAGLIK] {dugum} rssi={kayit['rssi']} uptime={kayit['uptime']} "
          f"bellek={kayit['bos_bellek']}")
    try:
        karar = None
        if kayit["rssi"] is not None:
            karar = saglik.sinyal_degerlendir(dugum, kayit["rssi"])
        if karar:
            seviye, mesaj = karar
            _olay_isle(client, dugum, "sinyal", kayit["rssi"], seviye, mesaj,
                       kayit["zaman"], "sinyal")
        if saglik_geri_cagirma:
            saglik_geri_cagirma(saglik.ozet(dugum, kayit))
    except Exception as e:
        print(f"[SAGLIK] {dugum}: işleme hatası: {e}")


def _durum_isle(client, dugum, deger, zaman):
    """online/offline: offline olayı tolerans süresi kadar ertelenir."""
    tolerans = config.CEVRIMDISI_TOLERANS_SN
    with _cevrimdisi_kilit:
        bekleyen = _cevrimdisi_bekleyen.pop(dugum, None)
        if bekleyen:
            bekleyen.cancel()
        if deger == 1:
            if bekleyen:
                print(f"[OLAY] {dugum}/durum online -> {tolerans:g} sn içinde geri bağlandı, "
                      "çevrimdışı olayı üretilmedi")
            else:
                print(f"[OLAY] {dugum}/durum online")
            return
        if tolerans > 0:
            zamanlayici = threading.Timer(tolerans, _cevrimdisi_kesinlestir,
                                          (client, dugum, zaman))
            zamanlayici.daemon = True
            _cevrimdisi_bekleyen[dugum] = zamanlayici
            zamanlayici.start()
            print(f"[OLAY] {dugum}/durum offline -> {tolerans:g} sn içinde geri gelmezse olay")
            return
    _cevrimdisi_kesinlestir(client, dugum, zaman, beklemeden=True)


def _cevrimdisi_kesinlestir(client, dugum, zaman, beklemeden=False):
    """Tolerans doldu (ya da tolerans 0): 'Cihaz çevrimdışı' olayını yazar."""
    with _cevrimdisi_kilit:
        if not beklemeden:
            zamanlayici = _cevrimdisi_bekleyen.get(dugum)
            if zamanlayici is None or zamanlayici is not threading.current_thread():
                return  # bu arada online geldi ya da yeni bir offline bekliyor
            del _cevrimdisi_bekleyen[dugum]
    alarm_var, seviye, mesaj, kural = kurallar.degerlendir(dugum, "durum", 0)
    print(f"[OLAY] {dugum}/durum offline -> {seviye}: {mesaj}")
    if alarm_var:
        _olay_isle(client, dugum, "durum", 0, seviye, mesaj, zaman, kural)


def _son_duman(dugum):
    """Teyit olayının değeri: düğümün son duman okuması."""
    try:
        son = veritabani.sensor_gecmis_getir("duman", dugum, 1)
        return son[-1]["deger"] if son else None
    except Exception:
        return None


def _olay_isle(client, dugum, sensor, deger, seviye, mesaj, zaman, kural, iliskili=None):
    """Olayı yazar, /alarm konusuna yayınlar, WS'ye iletir, gerekirse mail atar."""
    try:
        olay = veritabani.olay_ekle(dugum, sensor, deger, seviye, mesaj, zaman,
                                    kural=kural, iliskili=iliskili)
    except Exception as e:
        print(f"[DB] olay_ekle hatası: {e}")
        return None

    # Alarm konusuna yayınla (backend -> .../alarm)
    try:
        alarm_konu = config.MQTT_ALARM_KONU_SABLON.format(dugum=dugum)
        client.publish(alarm_konu, json.dumps({
            "seviye": seviye, "mesaj": mesaj, "zaman": zaman
        }), qos=1)
    except Exception as e:
        print(f"[MQTT] alarm yayın hatası: {e}")

    # main.py bağladıysa canlı iletim (WebSocket)
    if olay_geri_cagirma:
        try:
            olay_geri_cagirma(olay)
        except Exception as e:
            print(f"[WS] geri çağırma hatası: {e}")

    # E-posta: gönderim ayrı thread'de, dinleyici beklemez
    if kurallar.bildirim_gerekli_mi(seviye):
        try:
            bildirim.gonder(olay)
        except Exception as e:
            print(f"[BILDIRIM] gonder hatası: {e}")
    return olay


def istemci_olustur():
    """Yapılandırılmış bir MQTT istemcisi döndürür (bağlanmadan)."""
    client = mqtt.Client(
        client_id="kampus-backend",
        protocol=mqtt.MQTTv5,
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    )
    client.username_pw_set(config.MQTT_KULLANICI, config.MQTT_PAROLA)
    if config.MQTT_CA:
        client.tls_set(ca_certs=config.MQTT_CA)
    client.on_connect = _on_connect
    client.on_message = _on_message
    client.on_disconnect = _on_disconnect
    return client


def baslat_arka_planda():
    """
    MQTT döngüsünü ayrı bir thread'de başlatır ki FastAPI ana thread'i
    bloke olmasın. İstemciyi döndürür.
    """
    client = istemci_olustur()
    client.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    t = threading.Thread(target=client.loop_forever, daemon=True)
    t.start()
    return client


# Doğrudan çalıştırılırsa (test amaçlı) sadece dinle
if __name__ == "__main__":
    veritabani.kur()
    client = istemci_olustur()
    client.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    print("[MQTT] Dinleniyor... (Ctrl+C ile çık)")
    client.loop_forever()
