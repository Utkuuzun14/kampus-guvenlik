"""
Kalıcı Ağ Tanıklığı kalibrasyonu testleri (firmware 1.5.1, docs/SOZLESMELER.md §3.2, §4.4):
  T34 rf mesajının kalibrasyon alanları (kal_kaynak / kal_zaman / kal_uyum): ayrıştırma,
      kayıtlı kalibrasyon doğrulanana kadar örnek geçersiz, HMAC kapsamı, 1.5.0 uyumluluğu
  T35 ortama uymayan kayıtlı kalibrasyon asla sahte uyuşmazlık üretmez (saf fonksiyonlar)
  T36 canlı: /api/tanik kalibrasyon kaynağı, tarihi ve "kalibrasyon ortama uymuyor olabilir"
      uyarısı; uyumsuz kalibrasyonla sürekli RF hareketi olay üretmez
  T37 firmware kaynak denetimi: 1.5.1, NVS "rfkal" alanı (imza alanına dokunulmaz), rf yükü
      tampona sığar
Birim kısımları sahte saatle, canlı kısım test_dugum hesabıyla yerel broker üzerinden çalışır.
scripts/test_senaryolari.py içinden çalışır; tek başına da:
    python scripts/test_kalibrasyon.py
Gerçek kartın adına (dugum1) yayın yapılmaz.
"""
import json
import os
import re
import secrets
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KOK, "backend"), os.path.join(KOK, "scripts")]
from app import butunluk, config, imza, tanik  # noqa: E402
import test_senaryolari as ts  # noqa: E402
import test_tanik as tt  # noqa: E402
from test_butunluk import Kontrol  # noqa: E402

A = tt.A
KAL_ZAMAN = 1766180000          # 19.12.2025 civarı; yalnızca biçim
KAYITLI = {"kal_kaynak": "kayitli", "kal_zaman": KAL_ZAMAN}


def k_rf(skor, hareket, **alan):
    return tanik.ayikla(tt.rf_veri(skor, hareket, **alan), A)


def kayitli(skor, hareket, uyum):
    return k_rf(skor, hareket, **KAYITLI, kal_uyum=uyum)


# ---------------- T34 ----------------

def test_alanlar():
    k = Kontrol("T34", "Kalıcı kalibrasyon: rf alanları, doğrulanana kadar tanık zayıf, HMAC")
    try:
        r = kayitli(0.6, 1, "denetleniyor")
        k("kayıtlı + denetleniyor → geçersiz, hareket 0, neden 'kayıtlı kalibrasyon denetleniyor'",
          not r["gecerli"] and r["hareket"] == 0 and r["neden"] == "kayıtlı kalibrasyon denetleniyor")
        r = kayitli(0.6, 1, "uymuyor")
        k("kayıtlı + uymuyor → geçersiz, neden 'kalibrasyon ortama uymuyor olabilir'",
          not r["gecerli"] and r["hareket"] == 0 and r["neden"] == tanik.UYUMSUZ_UYARI)
        r = kayitli(0.6, 1, "uygun")
        k("kayıtlı + uygun → geçerli, hareket 1, kaynak/zaman/uyum kayıtta",
          r["gecerli"] and r["hareket"] == 1 and r["kal_kaynak"] == "kayitli"
          and r["kal_zaman"] == KAL_ZAMAN and r["kal_uyum"] == "uygun")
        r = k_rf(0.6, 1, kal_kaynak="yeni", kal_zaman=KAL_ZAMAN, kal_uyum="uygun")
        k("yeni kalibrasyon (bu açılışta ölçüldü) → geçerli", r["gecerli"] and r["kal_kaynak"] == "yeni")
        r = k_rf(0.6, 1, kal_kaynak="kayitli", kal_zaman=KAL_ZAMAN)
        k("kayıtlı ama uyum alanı yok → geçersiz (uygun olduğu kanıtlanmadı)",
          not r["gecerli"] and r["neden"] == "kayıtlı kalibrasyon denetleniyor")
        r = k_rf(0.6, 1)
        k("1.5.0 mesajı (kalibrasyon alanları yok) eskisi gibi geçerli",
          r["gecerli"] and r["kal_kaynak"] is None and r["kal_uyum"] is None)
        r = k_rf(0.1, 0, kalibrasyon="suruyor", kal_kaynak="yeni", kal_zaman=0, kal_uyum="yok")
        k("yeni kalibrasyon sürerken: kal_zaman 0 → None, uyum 'yok' → None, neden 'kalibrasyon suruyor'",
          r["kal_zaman"] is None and r["kal_uyum"] is None and r["neden"] == "kalibrasyon suruyor")
        r = k_rf(0.6, 1, kal_kaynak="kayitli", kal_zaman=True, kal_uyum="UYGUN")
        k("bozuk değerler (bool zaman, büyük harf uyum) kabul edilmez → doğrulanmamış sayılır",
          r["kal_zaman"] is None and r["kal_uyum"] is None and not r["gecerli"])

        d = f"birim_{secrets.token_hex(3)}"
        konu = f"kampus/guvenlik/{d}/rf"
        ak = imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), d)
        try:
            v = {**tt.rf_veri(0.6, 1, **KAYITLI, kal_uyum="uymuyor"), "dugum": d}
            m = imza.imzala(ak, konu, v, 300)
            k("imzalı 1.5.1 rf kabul", butunluk.dogrula(konu, d, m).durum == "imzali")
            for eski, yeni_ in ((b'"kal_uyum":"uymuyor"', b'"kal_uyum":"uygun"'),
                                (b'"kal_kaynak":"kayitli"', b'"kal_kaynak":"yeni"'),
                                (f'"kal_zaman":{KAL_ZAMAN}'.encode(), b'"kal_zaman":1')):
                k(f"imzalı mesajda {eski.decode().split(':')[0]} değiştirilirse imza_gecersiz",
                  eski in m and butunluk.dogrula(konu, d, m.replace(eski, yeni_)).durum
                  == "imza_gecersiz")
        finally:
            butunluk.sayac_sifirla(d)
            butunluk._istatistik.pop(d, None)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T35 ----------------

def _pir_her_tur(d, t):
    if t % 3 == 0:
        tanik.pir_ekle(d, 0, float(t), None, A)


def test_sahte_uyusmazlik_yok():
    k = Kontrol("T35", "Ortama uymayan kayıtlı kalibrasyon sahte uyuşmazlık üretmez")
    try:
        # Açılış: kayıtlı kalibrasyon denetlenirken skor sürekli eşiğin çok üstünde, PIR 0
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        korleme = []
        for t in range(1, 71):           # 10 sn ısınma + 60 sn denetim (firmware)
            _pir_her_tur(d, t)
            korleme.append(tanik.rf_ekle(d, kayitli(0.8, 1, "denetleniyor"), float(t), A)[1])
        k("denetim süresince (70 sn) sürekli yüksek RF + PIR 0 → RF uyuşmazlığı yok",
          not any(korleme) and d["son_karar"] is None)
        k("denetim sırasında tanık 'zayif'", tanik.tanik_durumu(d, 70.5, A) == "zayif")
        for t in range(71, 131):         # firmware "uymuyor" dedi: hareket 0, skor yüksek
            _pir_her_tur(d, t)
            korleme.append(tanik.rf_ekle(d, kayitli(0.8, 0, "uymuyor"), float(t), A)[1])
        k("'uymuyor' iken 60 sn daha yüksek skor → RF uyuşmazlığı yok", not any(korleme))
        tanik.pir_ekle(d, 1, 131.0, None, A)
        for t in range(131, 136):
            tanik.rf_ekle(d, kayitli(0.8, 0, "uymuyor"), float(t), A)
        z = tanik.kararlari_coz(d, 136.0, A)
        k("'uymuyor' iken PIR hareketi → PIR uyuşmazlığı değil tanik_zayif (neden: ortama uymuyor)",
          [(x["karar"], x["neden"]) for x in z] == [("tanik_zayif", tanik.UYUMSUZ_UYARI)])
        k("'uymuyor' iken tanık 'zayif'", tanik.tanik_durumu(d, 135.5, A) == "zayif")
        k("'uymuyor' iken kalite uyarısı 'kalibrasyon ortama uymuyor olabilir'",
          tanik._kalite(d, 135.5, A)["uyari"] == tanik.UYUMSUZ_UYARI
          and tanik._kalibrasyon(d["rf"][-1])["uyumsuz"])

        # Denetim sakinlikle "uygun" biterse tanık normal çalışır (gerçek uyuşmazlık yine görülür)
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        for t in range(1, 21):
            tanik.rf_ekle(d, kayitli(0.12, 0, "denetleniyor"), float(t), A)
        for t in range(21, 40):
            tanik.rf_ekle(d, kayitli(0.12, 0, "uygun"), float(t), A)
        k("'uygun' olunca tanık 'var', uyarı yok",
          tanik.tanik_durumu(d, 39.5, A) == "var" and tanik._kalite(d, 39.5, A)["uyari"] is None)
        tanik.pir_ekle(d, 1, 40.0, None, A)
        for t in range(40, 45):
            tanik.rf_ekle(d, kayitli(0.12, 0, "uygun"), float(t), A)
        k("'uygun' kalibrasyonla PIR 1 + RF sessiz → pir_uyusmazligi (kural yine çalışıyor)",
          tt.kararlar_(tanik.kararlari_coz(d, 45.0, A)) == ["pir_uyusmazligi"])
        d = tanik.yeni_durum()
        tanik.pir_ekle(d, 0, 0.0, None, A)
        r = []
        for t in range(1, 9):
            _pir_her_tur(d, t)
            r.append(tanik.rf_ekle(d, kayitli(0.7, 1, "uygun"), float(t), A)[1])
        k("'uygun' kalibrasyonla sürekli RF hareketi + PIR 0 → rf_uyusmazligi (kural yine çalışıyor)",
          any(r))
        # Denetim sırasında gerçek hareket: PIR + RF birlikte → doğrulama da yapılmaz (zayıf)
        d = tanik.yeni_durum()
        for t in range(0, 20):
            tanik.rf_ekle(d, kayitli(0.12, 0, "denetleniyor"), float(t), A)
        tanik.pir_ekle(d, 1, 20.0, None, A)
        for t in range(20, 25):
            tanik.rf_ekle(d, kayitli(0.8, 1, "denetleniyor"), float(t), A)
        k("denetim sırasında PIR + RF hareketi → 'dogrulandi' da denmez (tanik_zayif)",
          tt.kararlar_(tanik.kararlari_coz(d, 25.0, A)) == ["tanik_zayif"])
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T36 ----------------

def test_canli(client):
    k = Kontrol("T36", "Canlı: /api/tanik kalibrasyon kaynağı, tarihi ve uyumsuzluk uyarısı")
    try:
        onceki = ts.son_olay_id()
        ts.yayinla(client, "hareket", 0)
        for _ in range(3):
            tt.rf_yayinla(client, 0.15, 1, **KAYITLI, kal_uyum="denetleniyor")
            time.sleep(1)
        oz = tt.tanik_ozeti()
        kal = oz.get("kalibrasyon") or {}
        k("denetleniyor: tanık 'zayif', neden 'kayıtlı kalibrasyon denetleniyor', uyarı yok",
          oz["tanik"] == "zayif" and oz["kalite"]["neden"] == "kayıtlı kalibrasyon denetleniyor"
          and oz["kalite"]["uyari"] is None)
        k("kalibrasyon bloğu: kaynak 'kayitli', tarih, uyum 'denetleniyor', kimlik",
          kal.get("kaynak") == "kayitli" and kal.get("zaman") == KAL_ZAMAN
          and kal.get("uyum") == "denetleniyor" and kal.get("id") == "7e57-1"
          and kal.get("durum") == "tamam")
        # Uymuyor: skor sürekli yüksek, PIR 0 (KORLEME_SURE_SN'den uzun) → olay yok
        for i in range(10):
            if i % 3 == 0:
                ts.yayinla(client, "hareket", 0)
            tt.rf_yayinla(client, 0.85, 0, **KAYITLI, kal_uyum="uymuyor")
            time.sleep(1)
        oz = tt.tanik_ozeti()
        k("uymuyor: tanık 'zayif', kalite.uyari 'kalibrasyon ortama uymuyor olabilir'",
          oz["tanik"] == "zayif" and oz["kalite"]["uyari"] == tanik.UYUMSUZ_UYARI
          and oz["kalibrasyon"]["uyumsuz"] is True)
        time.sleep(config.TANIK_PENCERE_SN + config.TANIK_GECIKME_SN)
        sahte = [o for o in tt.yeni_olaylar(onceki)
                 if o["sensor"] in ("rf_uyusmazligi", "pir_uyusmazligi", "sensor_korleme",
                                    "hayalet_hareket")]
        k(f"uyumsuz kalibrasyonla 10 sn yüksek RF + PIR 0 → uyuşmazlık olayı yok ({len(sahte)})",
          not sahte)
        for _ in range(12):
            tt.rf_yayinla(client, 0.12, 0, **KAYITLI, kal_uyum="uygun")
            time.sleep(1)
        oz = tt.tanik_ozeti()
        k("uygun olunca: kalite 'iyi', uyarı kalkar, kaynak 'kayitli' kalır",
          oz["kalite"]["durum"] == "iyi" and oz["kalite"]["uyari"] is None
          and oz["kalibrasyon"]["kaynak"] == "kayitli" and oz["kalibrasyon"]["uyum"] == "uygun")
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


# ---------------- T37 ----------------

def _oku(yol):
    with open(os.path.join(KOK, yol), encoding="utf-8") as f:
        return f.read()


def test_firmware_kaynak():
    k = Kontrol("T37", "Firmware 1.5.1 kaynak denetimi (NVS alanı, rf alanları, tampon)")
    try:
        main = _oku("firmware/src/main.cpp")
        rf = _oku("firmware/src/rf_tanik.cpp")
        pin = _oku("firmware/include/pinler.h")
        k("FIRMWARE_SURUM 1.5.1", '#define FIRMWARE_SURUM "1.5.1"' in main)
        acilan = re.findall(r"\.begin\(\s*([^,)]+)", rf)
        k(f"kalibrasyon NVS'de ayrı 'rfkal' alanında; rf_tanik.cpp yalnız onu açıyor ({acilan}), "
          "imza sayacına ('sinir') dokunmuyor",
          '#define NVS_ALAN "rfkal"' in rf and acilan and set(acilan) == {"NVS_ALAN"}
          and '"sinir"' not in rf)
        k("imza sayacı alanı main.cpp'de değişmedi (nvs.begin(\"imza\") ve \"sinir\")",
          'nvs.begin("imza", false)' in main and main.count('"sinir"') == 2)
        k("açılışta kayıt okunur (rfKayitliYukle), yoksa rfBaslat kalibrasyon başlatır",
          "rfKayitliYukle();" in main and "if (durum.kal == RF_KAL_YOK) rfKalibrasyonBaslat();" in rf)
        k("kalibrasyon bitince kaydedilir (kayitYaz kalibrasyonBitir içinde)",
          re.search(r"static void kalibrasyonBitir\(\)\s*\{[^}]*?kayitYaz\(\);", rf, re.S) is not None)
        k(".../rf: kal_kaynak, kal_zaman, kal_uyum imzalı yüke ekleniyor",
          all(f'doc["{a}"]' in main for a in ("kal_kaynak", "kal_zaman", "kal_uyum")))
        sabit = {m[0]: m[1] for m in re.findall(r"#define (RF_\w+)\s+([\d.]+)", pin)}
        k("uyum ayarları: ısınma 10, sakin 10, pencere 60, oran 0,75",
          sabit.get("RF_ISINMA_SN") == "10" and sabit.get("RF_UYUM_SAKIN") == "10"
          and sabit.get("RF_UYUM_SN") == "60" and sabit.get("RF_UYUM_UST_ORAN") == "0.75")
        # En uzun rf yükü (alan sırası firmware ile aynı) + imza tampona sığmalı
        yuk = {"dugum": "dugum1", "skor": 0.999, "esik": 0.999, "hareket": 1,
               "kalibrasyon": "gecersiz", "kal_kalan": 30, "kalibrasyon_id": "ffffffff",
               "kal_kaynak": "kayitli", "kal_zaman": 4294967295, "kal_uyum": "denetleniyor",
               "yontem": "csi", "paket": 64, "gecerli_ornek": 64, "beklenen_ornek": 50,
               "rssi_medyan": -100, "pencere_ms": 4294967295, "hesap_us": 4294967295,
               "zaman": 4102444800, "zaman_ms": 4102444800000, "sayac": 18446744073709551615}
        n = len(json.dumps(yuk, separators=(",", ":"))) + len(',"imza":"') + 64 + 2
        konu = len("kampus/guvenlik/dugum1/rf")
        tampon = int(re.search(r"char yuk\[(\d+)\];\s*if \(!imzaliYuk\(KONU_RF", main).group(1))
        mqtt_tampon = int(re.search(r"MQTTClient mqtt\((\d+)\)", main).group(1))
        k(f"en uzun rf yükü {n} B < yük tamponu {tampon} B ve MQTT tamponu {mqtt_tampon} B "
          f"(konu {konu} B + başlık)", n < tampon and n + konu + 8 < mqtt_tampon)
    except Exception as e:
        k(f"hata: {e!r}", False)
    return k.bitir()


def testleri_calistir(client):
    return [("T34", "Kalıcı kalibrasyon alanları", test_alanlar()),
            ("T35", "Uyumsuz kal. → sahte yok", test_sahte_uyusmazlik_yok()),
            ("T36", "Canlı kalibrasyon durumu", test_canli(client)),
            ("T37", "Firmware 1.5.1 kaynak", test_firmware_kaynak())]


if __name__ == "__main__":
    baslangic = ts.son_kayit_idleri()
    with ts.gecici_kullanicilar("admin", "operator") as oturum:
        ts.TOKEN = oturum["admin"]["token"]
        c = ts.mqtt_baglan()
        try:
            sonuc = testleri_calistir(c)
        finally:
            c.loop_stop()
            c.disconnect()
            ts.test_verisini_temizle(baslangic)
    print(f"\nT34–T37: {sum(s for _, _, s in sonuc)}/{len(sonuc)}")
    sys.exit(0 if all(s for _, _, s in sonuc) else 1)
