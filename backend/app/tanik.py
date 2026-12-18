"""
Ağ Tanıklığı (firmware 1.5.0, docs/SOZLESMELER.md §4.4).

Kart Wi-Fi CSI'sinden PIR'dan bağımsız bir hareket skoru yayınlar (.../rf, 1 sn). Bu modül
PIR ile RF'yi karşılaştırır:

- Doğrulandı: PIR 0 → 1 ve pencere içinde RF hareket=1 → hareket olayına tanik="dogrulandi".
- Hayalet:    PIR 0 → 1 ama pencere boyunca RF kalibre ve sessiz → "hayalet_hareket" olayı
              (PIR'a sahte hareket enjeksiyonu şüphesi, ör. PhantomMotion, NDSS 2026);
              hareket olayı tanik="dogrulanmamis". Alarm bastırılmaz.
- Körleme:    RF en az KORLEME_SURE_SN ardışık saniye belirgin hareket, PIR o süre (bir tur
              önceden itibaren) hep 0 → "sensor_korleme" olayı (PIR önüne cam/plastik).
- Tanık yok:  düğüm son SAKLA_SN (120 sn) içinde hiç RF yayınlamadıysa (eski firmware)
              kurallar sessizce devre dışı, olaya tanık yazılmaz; RF birkaç saniyedir kesikse
              ya da kalibrasyon sürüyorsa karar "yok".

Pencere: PIR mesajı 3 sn'lik turun herhangi bir anındaki hareketi bildirir, bu yüzden aranan
aralık [t - TANIK_TUR_SN - TANIK_PENCERE_SN, t + TANIK_PENCERE_SN] (t = PIR mesajının varışı).
Zamanlar sunucuya varış anıdır (diğer korelasyonlar gibi). Saf fonksiyonlar (rf_ekle, pir_ekle,
kararlari_coz, pencere_karari, korleme_denetle) durum sözlüğü ve `ayar` alır; testler doğrudan
çağırır. Durum bellektedir; backend yeniden başlarsa sıfırlanır.
"""
import math
import threading
import time
from collections import deque

from app import config

KALIBRASYON = ("suruyor", "tamam", "yok")
SAKLA_SN = 120          # bellekte tutulan RF/PIR geçmişi
SERI_SN = 60            # panele dönen seri
KARAR_GOSTER_SN = 60    # son karar panelde bu kadar "güncel" sayılır
BOSLUK_SN = 2.0         # körleme koşusunda izin verilen en uzun boşluk (bir zayıf/eksik saniye)

# karar -> olaylar.tanik
OLAY_TANIK = {"dogrulandi": "dogrulandi", "hayalet": "dogrulanmamis", "yok": "yok"}

_kilit = threading.Lock()
_durumlar = {}            # dugum -> durum sözlüğü
_hareket_olaylari = {}    # hareket olay id -> karar (None: bekliyor)
_sizma_bagi = {}          # hareket olay id -> fiziksel_sizma olay id
_saat = time.time         # testlerde değiştirilebilir


def ayar():
    """config'teki eşikler (testler kendi sözlüğünü verebilir)."""
    return {
        "pencere": config.TANIK_PENCERE_SN,
        "tur": config.TANIK_TUR_SN,
        "gecikme": config.TANIK_GECIKME_SN,
        "zaman_asimi": config.TANIK_RF_ZAMAN_ASIMI_SN,
        "kapsama": config.TANIK_KAPSAMA_ORAN,
        "korleme_sure": config.KORLEME_SURE_SN,
        "korleme_kat": config.KORLEME_SKOR_KAT,
    }


def yeni_durum():
    return {"rf": deque(), "pir": deque(), "pir_son": 0,
            "bekleyen": [], "kosu": None, "son_karar": None}


# ---------------- Doğrulama ----------------

def _oran(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            and 0 <= v <= 1)


def ayikla(veri):
    """rf mesajı -> kayıt sözlüğü; geçersizse None (yok sayılır)."""
    if not isinstance(veri, dict):
        return None
    skor, esik, hareket, kal = (veri.get("skor"), veri.get("esik"), veri.get("hareket"),
                                veri.get("kalibrasyon"))
    if not (_oran(skor) and _oran(esik) and hareket in (0, 1) and not isinstance(hareket, bool)
            and kal in KALIBRASYON):
        return None
    yontem = veri.get("yontem") if isinstance(veri.get("yontem"), str) else "?"
    paket = veri.get("paket") if isinstance(veri.get("paket"), int) else None
    return {"skor": float(skor), "esik": float(esik),
            "hareket": 1 if (hareket == 1 and kal == "tamam") else 0,
            "kal": kal, "yontem": yontem[:12], "paket": paket}


# ---------------- Saf adımlar ----------------

def _budama(durum, simdi):
    for anahtar in ("rf", "pir"):
        q = durum[anahtar]
        while q and simdi - q[0][0] > SAKLA_SN:
            q.popleft()


def tanik_durumu(durum, simdi, a):
    """"var" | "kalibrasyon" | "yok" (hiç RF yok ya da zaman aşımı)."""
    if not durum["rf"]:
        return "yok"
    t, k = durum["rf"][-1][0], durum["rf"][-1][1]
    if simdi - t > a["zaman_asimi"]:
        return "yok"
    return "var" if k["kal"] == "tamam" else "kalibrasyon"


def pencere_karari(durum, t_pir, a):
    """PIR 0 → 1 (varış t_pir) için karar: (karar, en_buyuk_skor, örnek_sayısı)."""
    bas, bit = t_pir - a["tur"] - a["pencere"], t_pir + a["pencere"]
    ornek = [k for t, k in durum["rf"] if bas <= t <= bit and k["kal"] == "tamam"]
    en_cok = max((k["skor"] for k in ornek), default=None)
    if any(k["hareket"] for k in ornek):
        return "dogrulandi", en_cok, len(ornek)
    if len(ornek) >= a["kapsama"] * (bit - bas):
        return "hayalet", en_cok, len(ornek)
    return "yok", en_cok, len(ornek)


def kararlari_coz(durum, simdi, a):
    """Penceresi kapanmış bekleyen PIR kenarları: [(t_pir, olay_id, karar, en_cok_skor, n)]."""
    sonuc, kalan = [], []
    for b in durum["bekleyen"]:
        if simdi >= b["t"] + a["pencere"] + a["gecikme"]:
            karar, en_cok, n = pencere_karari(durum, b["t"], a)
            sonuc.append((b["t"], b["olay_id"], karar, en_cok, n))
            durum["son_karar"] = (karar, simdi)
        else:
            kalan.append(b)
    durum["bekleyen"] = kalan
    return sonuc


def pir_ekle(durum, deger, simdi, olay_id, a):
    """
    PIR ölçümü. 0 → 1 kenarında (düğüm son SAKLA_SN içinde RF yayınladıysa) karar
    bekleyenlere eklenir.
    Dönüş: karar için beklenecek süre (sn) ya da None.
    """
    deger = 1 if deger == 1 else 0
    onceki, durum["pir_son"] = durum["pir_son"], deger
    durum["pir"].append((simdi, deger))
    _budama(durum, simdi)
    if deger == 1 and durum["kosu"] is not None:
        durum["kosu"]["pir"] = True       # koşu sırasında PIR gördü: körleme değil
    if not (deger == 1 and onceki == 0 and durum["rf"]):   # _budama: rf yalnızca son 120 sn
        return None
    durum["bekleyen"].append({"t": simdi, "olay_id": olay_id})
    return a["pencere"] + a["gecikme"]


def korleme_denetle(durum, t, kayit, a):
    """
    RF örneğiyle körleme koşusunu ilerletir. Yeni körleme tespit edildiyse
    {"sure", "ort_skor", "esik", "pir_ornek"} döner, yoksa None. Koşu başına bir kez.
    """
    belirgin = kayit["hareket"] == 1 and kayit["skor"] >= a["korleme_kat"] * kayit["esik"]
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
    """RF örneği: kaydet, penceresi kapanan PIR kararlarını ve körlemeyi döndür."""
    durum["rf"].append((simdi, kayit))
    _budama(durum, simdi)
    kararlar = kararlari_coz(durum, simdi, a)
    korleme = korleme_denetle(durum, simdi, kayit, a) if kayit["kal"] == "tamam" else None
    if korleme:
        durum["son_karar"] = ("korleme", simdi)
    return kararlar, korleme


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
    """Zamanlayıcıdan: RF gelmese de penceresi kapanan kararlar ("yok" ya da eldekiyle)."""
    with _kilit:
        if dugum not in _durumlar:
            return []
        kararlar = kararlari_coz(_durumlar[dugum], _saat(), ayar())
        _kararlari_kaydet(kararlar)
        return kararlar


def _kararlari_kaydet(kararlar):
    for _, olay_id, karar, _, _ in kararlar:
        if olay_id is not None and olay_id in _hareket_olaylari:
            _hareket_olaylari[olay_id] = karar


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


def ozet(dugum, seri=True):
    """GET /api/tanik ve WS "tanik": düğümün tanık durumu, son karar ve kısa seri."""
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
            "son": None if son is None else {
                "zaman": son[0], "skor": son[1]["skor"], "esik": son[1]["esik"],
                "hareket": son[1]["hareket"], "kalibrasyon": son[1]["kal"],
                "yontem": son[1]["yontem"], "paket": son[1]["paket"]},
            "pir": durum["pir_son"],
            "zaman": simdi,
        }
        if seri:
            sonuc["rf_seri"] = [[round(t, 1), k["skor"], k["hareket"]]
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
