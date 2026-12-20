"""
Ağ Tanıklığı (firmware 1.5.0, docs/SOZLESMELER.md §4.4).

Kart, Wi-Fi bağlantısının CSI'sinden PIR'dan farklı fiziksel prensiple çalışan ikinci bir hareket
tanığı yayınlar (.../rf, 1 sn). Bu modül PIR ile RF'yi karşılaştırır. **Kesin teşhis koymaz:**
uyuşmazlık saldırı da olabilir, kapsama farkı ya da arıza da. Saldırı şüphesi yalnızca tekrar
ve bağlamla (ağda yeni cihaz + mesai dışı) yükselir.

Kararlar (her PIR 0 → 1 kenarı için pencere kapanınca):
  dogrulandi       pencerede geçerli bir RF örneği hareket=1
  pir_uyusmazligi  RF ölçüm kalitesi yeterli ve pencere boyunca hareket=0
  tanik_zayif      RF var ama ölçüm kalitesi yetersiz (geçerli örnek az, kalibrasyon yok/geçersiz,
                   bağlantı yeni kuruldu) → hiçbir şey söylenmez ("hareket yok" DENMEZ)
  kanit_yok        pencerede hiç RF örneği yok (RF kesildi)
Sürekli durum:
  rf_uyusmazligi   RF en az KORLEME_SURE_SN ardışık geçerli saniye belirgin hareket, PIR o süre
                   (bir tur önceden itibaren) hep 0
Düğüm son SAKLA_SN (120 sn) içinde hiç RF yayınlamadıysa (eski firmware) kurallar sessizce kapalı.

Kalıcı kalibrasyon (firmware 1.5.1): rf mesajı kal_kaynak ("kayitli" | "yeni"), kal_zaman ve
kal_uyum ("denetleniyor" | "uygun" | "uymuyor") taşır. Kayıtlı (NVS'den okunmuş) kalibrasyon bu
ortamda "uygun" bulunana kadar örnekler geçersizdir (tanık zayıf): eşik doğrulanmadan ne hareket
doğrulanır ne "hareket yok" denir, yani sahte uyuşmazlık çıkmaz. "uymuyor" iken panel
"kalibrasyon ortama uymuyor olabilir" uyarısı gösterir. 1.5.0 bu alanları göndermez (eskisi gibi).

Tırmanma (tirmanma): tek uyuşmazlık → bilgi kaydı; aynı türden TEKRAR_PENCERE içinde
TEKRAR_ESIK ve fazlası → uyarı (hayalet_hareket / sensor_korleme); uyuşmazlık + ağda yeni cihaz
+ mesai dışı/gece → kritik sizma_supheli (kurallar.suphe_bildir, mqtt_dinleyici).

Pencere: PIR mesajı 3 sn'lik turun herhangi bir anındaki hareketi bildirir, bu yüzden aranan
aralık [t - TANIK_TUR_SN - TANIK_PENCERE_SN, t + TANIK_PENCERE_SN] (t = PIR mesajının varışı).
Zamanlar sunucuya varış anıdır. Saf fonksiyonlar durum sözlüğü ve `ayar` alır; testler ve
scripts/tanik_deneme.py doğrudan çağırır. Durum bellektedir; backend yeniden başlarsa sıfırlanır.
"""
import math
import threading
import time
from collections import deque

from app import config

KALIBRASYON = ("suruyor", "tamam", "yok", "gecersiz")
YONTEMLER = ("csi",)    # bilinen ölçüm yöntemleri; başka yöntem geçersiz örnek
KAYNAKLAR = ("kayitli", "yeni")                    # kal_kaynak (1.5.1)
UYUMLAR = ("denetleniyor", "uygun", "uymuyor")     # kal_uyum (1.5.1)
UYUMSUZ_UYARI = "kalibrasyon ortama uymuyor olabilir"
SAKLA_SN = 120          # bellekte tutulan RF/PIR geçmişi
SERI_SN = 60            # panele dönen seri
KARAR_GOSTER_SN = 60    # son karar panelde bu kadar "güncel" sayılır
BOSLUK_SN = 2.0         # körleme koşusunda izin verilen en uzun boşluk (bir zayıf/eksik saniye)

KARARLAR = ("dogrulandi", "pir_uyusmazligi", "rf_uyusmazligi", "tanik_zayif", "kanit_yok")
# pencere kararı -> olaylar.tanik (hareket ve fiziksel_sizma olayında)
OLAY_TANIK = {"dogrulandi": "dogrulandi", "pir_uyusmazligi": "uyusmazlik",
              "tanik_zayif": "zayif", "kanit_yok": "yok"}
# uyuşmazlık türü -> (bilgi olayı, tekrar olayı)
UYUSMAZLIK_OLAY = {"pir_uyusmazligi": ("pir_uyusmazligi", "hayalet_hareket"),
                   "rf_uyusmazligi": ("rf_uyusmazligi", "sensor_korleme")}

_kilit = threading.Lock()
_durumlar = {}            # dugum -> durum sözlüğü
_hareket_olaylari = {}    # hareket olay id -> karar (None: bekliyor)
_sizma_bagi = {}          # hareket olay id -> fiziksel_sizma olay id
_saat = time.time         # testlerde değiştirilebilir


def ayar():
    """config'teki eşikler (testler ve ölçüm aracı kendi sözlüğünü verebilir)."""
    return {
        "pencere": config.TANIK_PENCERE_SN,
        "tur": config.TANIK_TUR_SN,
        "gecikme": config.TANIK_GECIKME_SN,
        "zaman_asimi": config.TANIK_RF_ZAMAN_ASIMI_SN,
        "kapsama": config.TANIK_KAPSAMA_ORAN,
        "isinma": config.TANIK_ISINMA_SN,
        "ornek_oran": config.TANIK_ORNEK_ORAN,
        "rssi_en_az": config.TANIK_RSSI_EN_AZ,
        "korleme_sure": config.KORLEME_SURE_SN,
        "korleme_pay": config.KORLEME_SKOR_PAY,
        "tekrar_pencere": config.TANIK_TEKRAR_PENCERE_SN,
        "tekrar_esik": config.TANIK_TEKRAR_ESIK,
    }


def yeni_durum():
    return {"rf": deque(), "pir": deque(), "pir_son": 0, "bekleyen": [], "kosu": None,
            "son_karar": None, "baglanti_bas": None, "isinma_neden": None, "kal_id": None,
            "uyusmazlik": {"pir_uyusmazligi": deque(), "rf_uyusmazligi": deque()}}


# ---------------- Doğrulama ----------------

def _oran(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            and 0 <= v <= 1)


def _tam(v, alt, ust):
    return isinstance(v, int) and not isinstance(v, bool) and alt <= v <= ust


def ayikla(veri, a=None):
    """
    rf mesajı -> kayıt sözlüğü; biçimi geçersizse None (yok sayılır). İmza backend'de
    (butunluk) doğrulandıktan sonra çağrılır: kalite alanları da HMAC kapsamındadır.
    Kayıt "gecerli" değilse "neden" ölçüm kalitesinin neden yetersiz olduğunu söyler; geçersiz
    örnek ne hareketi doğrular ne de "hareket yok" kanıtı sayılır (§4.4).
    """
    if not isinstance(veri, dict):
        return None
    a = a or ayar()
    skor, esik, hareket, kal = (veri.get("skor"), veri.get("esik"), veri.get("hareket"),
                                veri.get("kalibrasyon"))
    if not (_oran(skor) and _oran(esik) and hareket in (0, 1) and not isinstance(hareket, bool)
            and kal in KALIBRASYON):
        return None
    yontem = veri.get("yontem") if isinstance(veri.get("yontem"), str) else None
    paket = veri.get("paket") if _tam(veri.get("paket"), 0, 1000) else None
    gecerli_n, beklenen = veri.get("gecerli_ornek"), veri.get("beklenen_ornek")
    rssi, kal_id = veri.get("rssi_medyan"), veri.get("kalibrasyon_id")
    kalite_var = (_tam(beklenen, 1, 1000) and _tam(gecerli_n, 0, 1000)
                  and (rssi is None or _tam(rssi, -127, 0)))
    if not kalite_var:
        gecerli_n = beklenen = rssi = None
    if not (isinstance(kal_id, str) and 0 < len(kal_id) <= 24):
        kal_id = None
    kaynak = veri.get("kal_kaynak") if veri.get("kal_kaynak") in KAYNAKLAR else None
    uyum = veri.get("kal_uyum") if veri.get("kal_uyum") in UYUMLAR else None
    kal_zaman = veri.get("kal_zaman") if _tam(veri.get("kal_zaman"), 1, 2 ** 32 - 1) else None
    neden = None
    if kal != "tamam":
        neden = f"kalibrasyon {kal}"
    elif kaynak == "kayitli" and uyum != "uygun":
        # Kayıtlı eşik bu ortamda doğrulanmadı: örnek ne hareket ne "hareket yok" kanıtı
        neden = UYUMSUZ_UYARI if uyum == "uymuyor" else "kayıtlı kalibrasyon denetleniyor"
    elif yontem not in YONTEMLER:
        neden = f"bilinmeyen yöntem ({str(yontem)[:12]})"
    elif not kalite_var:
        neden = "kalite alanları yok/geçersiz"
    elif kal_id is None:
        neden = "kalibrasyon kimliği yok"
    elif gecerli_n < a["ornek_oran"] * beklenen:
        neden = f"CSI örneği az ({gecerli_n}/{beklenen})"
    elif rssi is not None and rssi < a["rssi_en_az"]:
        neden = f"sinyal zayıf ({rssi} dBm)"
    gecerli = neden is None
    return {"skor": float(skor), "esik": float(esik),
            "hareket": 1 if (hareket == 1 and gecerli) else 0,
            "kal": kal, "yontem": (yontem or "?")[:12], "paket": paket,
            "gecerli_ornek": gecerli_n, "beklenen_ornek": beklenen, "rssi": rssi,
            "kal_id": kal_id, "kal_kaynak": kaynak, "kal_zaman": kal_zaman, "kal_uyum": uyum,
            "gecerli": gecerli, "neden": neden}


# ---------------- Saf adımlar ----------------

def _budama(durum, simdi):
    for anahtar in ("rf", "pir"):
        q = durum[anahtar]
        while q and simdi - q[0][0] > SAKLA_SN:
            q.popleft()


def tanik_durumu(durum, simdi, a):
    """"var" | "zayif" | "kalibrasyon" | "yok" (hiç RF yok ya da zaman aşımı)."""
    if not durum["rf"]:
        return "yok"
    t, k = durum["rf"][-1]
    if simdi - t > a["zaman_asimi"]:
        return "yok"
    if k["kal"] == "suruyor":
        return "kalibrasyon"
    if not k["gecerli"] or (durum["baglanti_bas"] is not None
                            and simdi - durum["baglanti_bas"] < a["isinma"]):
        return "zayif"
    return "var"


def zayiflik_nedeni(durum, ornek, bas, bit, a):
    """Penceredeki RF ölçüm kalitesi yetersizse nedeni (metin), yeterliyse None."""
    gecerli = [k for k in ornek if k["gecerli"]]
    beklenen = bit - bas
    if durum["baglanti_bas"] is not None and bas < durum["baglanti_bas"] + a["isinma"]:
        return durum["isinma_neden"] or "bağlantı yeni kuruldu"
    gecersiz = [k for k in ornek if not k["gecerli"]]
    if gecersiz and len(gecerli) < a["kapsama"] * beklenen:
        return gecersiz[-1]["neden"] or "geçersiz örnek"
    if len(gecerli) < a["kapsama"] * beklenen:
        return f"geçerli örnek az ({len(gecerli)}/{beklenen:.0f})"
    return None


def pencere_karari(durum, t_pir, a):
    """PIR 0 → 1 (varış t_pir) için karar sözlüğü: karar, en_cok, n (geçerli örnek), neden."""
    bas, bit = t_pir - a["tur"] - a["pencere"], t_pir + a["pencere"]
    ornek = [k for t, k in durum["rf"] if bas <= t <= bit]
    gecerli = [k for k in ornek if k["gecerli"]]
    en_cok = max((k["skor"] for k in gecerli), default=None)
    sonuc = {"karar": None, "en_cok": en_cok, "n": len(gecerli), "neden": None,
             "esik": gecerli[-1]["esik"] if gecerli else None}
    if any(k["hareket"] for k in gecerli):
        sonuc["karar"] = "dogrulandi"
    elif not ornek:
        sonuc["karar"], sonuc["neden"] = "kanit_yok", "pencerede RF örneği yok"
    else:
        neden = zayiflik_nedeni(durum, ornek, bas, bit, a)
        sonuc["karar"] = "tanik_zayif" if neden else "pir_uyusmazligi"
        sonuc["neden"] = neden
    return sonuc


def kararlari_coz(durum, simdi, a):
    """Penceresi kapanmış bekleyen PIR kenarları: [karar sözlüğü + t, olay_id]."""
    sonuc, kalan = [], []
    for b in durum["bekleyen"]:
        if simdi >= b["t"] + a["pencere"] + a["gecikme"]:
            k = pencere_karari(durum, b["t"], a)
            k.update(t=b["t"], olay_id=b["olay_id"])
            sonuc.append(k)
            durum["son_karar"] = (k["karar"], simdi)
        else:
            kalan.append(b)
    durum["bekleyen"] = kalan
    return sonuc


def pir_ekle(durum, deger, simdi, olay_id, a):
    """
    PIR ölçümü. 0 → 1 kenarında (düğüm son SAKLA_SN içinde RF yayınladıysa) karar
    bekleyenlere eklenir. Dönüş: karar için beklenecek süre (sn) ya da None.
    """
    deger = 1 if deger == 1 else 0
    onceki, durum["pir_son"] = durum["pir_son"], deger
    durum["pir"].append((simdi, deger))
    _budama(durum, simdi)
    if deger == 1 and durum["kosu"] is not None:
        durum["kosu"]["pir"] = True       # koşu sırasında PIR gördü: uyuşmazlık değil
    if not (deger == 1 and onceki == 0 and durum["rf"]):   # _budama: rf yalnızca son 120 sn
        return None
    durum["bekleyen"].append({"t": simdi, "olay_id": olay_id})
    return a["pencere"] + a["gecikme"]


def belirgin_esik(esik, a):
    """RF uyuşmazlığı için "belirgin" hareket sınırı: eşiğin üstündeki aralığın `korleme_pay` kesri."""
    return esik + a["korleme_pay"] * (1.0 - esik)


def korleme_denetle(durum, t, kayit, a):
    """
    RF uyuşmazlığı (RF hareket, PIR 0) koşusunu geçerli örnekle ilerletir. Yeni tespit varsa
    {"sure", "ort_skor", "esik", "pir_ornek"} döner, yoksa None. Koşu başına bir kez.
    Geçersiz (kalitesiz) örnek koşuyu ilerletmez; BOSLUK_SN'den uzun boşluk koşuyu bitirir.
    """
    belirgin = (kayit["gecerli"] and kayit["hareket"] == 1
                and kayit["skor"] >= belirgin_esik(kayit["esik"], a))
    kosu = durum["kosu"]
    if belirgin:
        if kosu is None or t - kosu["son"] > BOSLUK_SN:
            kosu = durum["kosu"] = {"bas": t, "son": t, "say": 0, "toplam": 0.0,
                                    "bildirildi": False, "pir": False}
        kosu["son"] = t
        kosu["say"] += 1
        kosu["toplam"] += kayit["skor"]
    elif kosu is not None and t - kosu["son"] > BOSLUK_SN:
        durum["kosu"] = None
        return None
    kosu = durum["kosu"]
    if kosu is None or kosu["bildirildi"] or kosu["say"] < a["korleme_sure"]:
        return None
    pir = [d for tp, d in durum["pir"] if kosu["bas"] - a["tur"] <= tp <= t]
    if kosu["pir"] or not pir or any(pir):
        return None   # PIR gördü (gerçek hareket) ya da PIR verisi yok (karar verilemez)
    kosu["bildirildi"] = True
    return {"sure": round(t - kosu["bas"]) + 1, "ort_skor": kosu["toplam"] / kosu["say"],
            "esik": kayit["esik"], "pir_ornek": len(pir)}


def rf_ekle(durum, kayit, simdi, a):
    """RF örneği: kaydet, penceresi kapanan PIR kararlarını ve RF uyuşmazlığını döndür."""
    if not durum["rf"] or simdi - durum["rf"][-1][0] > a["zaman_asimi"]:
        durum["baglanti_bas"] = simdi        # ilk örnek ya da kesintiden sonra: ısınma başlar
        durum["isinma_neden"] = "bağlantı yeni kuruldu"
    elif (kayit["kal"] == "tamam" and kayit["kal_id"] and durum["kal_id"]
          and kayit["kal_id"] != durum["kal_id"]):
        durum["baglanti_bas"] = simdi        # kart yeniden kalibre edildi: yeni referans
        durum["isinma_neden"] = "kalibrasyon yenilendi"
    if kayit["kal"] == "tamam" and kayit["kal_id"]:
        durum["kal_id"] = kayit["kal_id"]
    durum["rf"].append((simdi, kayit))
    _budama(durum, simdi)
    kararlar = kararlari_coz(durum, simdi, a)
    korleme = korleme_denetle(durum, simdi, kayit, a)
    if korleme:
        durum["son_karar"] = ("rf_uyusmazligi", simdi)
    return kararlar, korleme


def tirmanma(durum, tur, simdi, a):
    """
    Uyuşmazlığı kaydeder; (seviye_adimi, sayi) döner. seviye_adimi: "bilgi" (tek ya da seyrek)
    | "uyari" (aynı tür son tekrar_pencere içinde en az tekrar_esik kez).
    """
    q = durum["uyusmazlik"][tur]
    q.append(simdi)
    while q and simdi - q[0] > a["tekrar_pencere"]:
        q.popleft()
    return ("uyari" if len(q) >= a["tekrar_esik"] else "bilgi"), len(q)


# ---------------- Dinleyiciden çağrılanlar (kilitli) ----------------

def _d(dugum):
    return _durumlar.setdefault(dugum, yeni_durum())


def rf_geldi(dugum, kayit):
    with _kilit:
        kararlar, korleme = rf_ekle(_d(dugum), kayit, _saat(), ayar())
        _kararlari_kaydet(kararlar)
        return kararlar, korleme


def pir_geldi(dugum, deger, olay_id=None):
    """Dönüş: karar için beklenecek süre (zamanlayıcı kurulsun) ya da None."""
    with _kilit:
        if olay_id is not None:
            _hareket_olaylari[olay_id] = None
            while len(_hareket_olaylari) > 500:
                _hareket_olaylari.pop(next(iter(_hareket_olaylari)))
        return pir_ekle(_d(dugum), deger, _saat(), olay_id, ayar())


def zaman_asimi(dugum):
    """Zamanlayıcıdan: RF gelmese de penceresi kapanan kararlar."""
    with _kilit:
        if dugum not in _durumlar:
            return []
        kararlar = kararlari_coz(_durumlar[dugum], _saat(), ayar())
        _kararlari_kaydet(kararlar)
        return kararlar


def uyusmazlik_kaydet(dugum, tur):
    """Tırmanma adımı (kilitli): ("bilgi" | "uyari", son pencerede sayı)."""
    with _kilit:
        return tirmanma(_d(dugum), tur, _saat(), ayar())


def _kararlari_kaydet(kararlar):
    for k in kararlar:
        if k["olay_id"] is not None and k["olay_id"] in _hareket_olaylari:
            _hareket_olaylari[k["olay_id"]] = k["karar"]


def hareket_karari(olay_id):
    """(hareket olayı mı, karar | None). Karar None: henüz bekliyor."""
    with _kilit:
        return olay_id in _hareket_olaylari, _hareket_olaylari.get(olay_id)


def sizma_bagla(hareket_olay_id, sizma_olay_id):
    with _kilit:
        _sizma_bagi[hareket_olay_id] = sizma_olay_id


def sizma_olayi(hareket_olay_id):
    with _kilit:
        return _sizma_bagi.pop(hareket_olay_id, None)


def _kalite(durum, simdi, a):
    """Panel kalite göstergesi: son SERI_SN içindeki örneklerden."""
    son = [k for t, k in durum["rf"] if simdi - t <= 10]
    if not son:
        return {"durum": "yok", "neden": "RF örneği yok", "gecerli_oran": None}
    gecerli = sum(1 for k in son if k["gecerli"])
    td = tanik_durumu(durum, simdi, a)
    neden = None
    if td == "yok":
        neden = "RF kesildi"
    elif td == "kalibrasyon":
        neden = "kalibrasyon sürüyor"
    elif td == "zayif":
        k = durum["rf"][-1][1]
        neden = k["neden"] if not k["gecerli"] else (durum["isinma_neden"] or "bağlantı yeni kuruldu")
    elif gecerli < a["kapsama"] * 10:
        neden = f"son 10 sn'de geçerli örnek az ({gecerli}/10)"
    k = durum["rf"][-1][1]
    return {"durum": "iyi" if neden is None else "zayif", "neden": neden,
            "gecerli_oran": round(gecerli / 10, 2),
            "gecerli_ornek": k["gecerli_ornek"], "beklenen_ornek": k["beklenen_ornek"],
            "rssi": k["rssi"], "kalibrasyon_id": k["kal_id"], "yontem": k["yontem"],
            "uyari": UYUMSUZ_UYARI if td != "yok" and k.get("kal_uyum") == "uymuyor" else None}


def _kalibrasyon(son):
    """Panel: son örneğin kalibrasyon bilgisi (kaynak, tarih, uyum). 1.5.0'da kaynak None."""
    if son is None:
        return None
    k = son[1]
    return {"durum": k["kal"], "id": k["kal_id"], "kaynak": k.get("kal_kaynak"),
            "zaman": k.get("kal_zaman"), "uyum": k.get("kal_uyum"),
            "uyumsuz": k.get("kal_uyum") == "uymuyor"}


def ozet(dugum, seri=True):
    """GET /api/tanik ve WS "tanik": düğümün tanık durumu, kalite, son karar ve kısa seri."""
    simdi = _saat()
    a = ayar()
    with _kilit:
        durum = _durumlar.get(dugum) or yeni_durum()
        son = durum["rf"][-1] if durum["rf"] else None
        karar = durum["son_karar"]
        sonuc = {
            "dugum": dugum,
            "tanik": tanik_durumu(durum, simdi, a),
            "rf_var": son is not None and simdi - son[0] <= SAKLA_SN,
            "karar": karar[0] if karar and simdi - karar[1] <= KARAR_GOSTER_SN else None,
            "karar_zaman": karar[1] if karar else None,
            "kalite": _kalite(durum, simdi, a),
            "kalibrasyon": _kalibrasyon(son),
            "uyusmazlik_10dk": {t: sum(1 for x in q if simdi - x <= a["tekrar_pencere"])
                                for t, q in durum["uyusmazlik"].items()},
            "son": None if son is None else {
                "zaman": son[0], "skor": son[1]["skor"], "esik": son[1]["esik"],
                "hareket": son[1]["hareket"], "kalibrasyon": son[1]["kal"],
                "yontem": son[1]["yontem"], "paket": son[1]["paket"],
                "gecerli": son[1]["gecerli"], "neden": son[1]["neden"],
                "gecerli_ornek": son[1]["gecerli_ornek"],
                "beklenen_ornek": son[1]["beklenen_ornek"], "rssi": son[1]["rssi"],
                "kalibrasyon_id": son[1]["kal_id"]},
            "pir": durum["pir_son"],
            "zaman": simdi,
        }
        if seri:
            sonuc["rf_seri"] = [[round(t, 1), k["skor"], k["hareket"], 1 if k["gecerli"] else 0]
                                for t, k in durum["rf"] if simdi - t <= SERI_SN]
            sonuc["pir_seri"] = [[round(t, 1), d] for t, d in durum["pir"] if simdi - t <= SERI_SN]
        return sonuc


def dugumler():
    with _kilit:
        return list(_durumlar)


def sifirla(dugum):
    """Testler: düğümün tanık durumunu siler."""
    with _kilit:
        _durumlar.pop(dugum, None)
