"""
Fiziksel tutarlılık (docs/SOZLESMELER.md §4.3): imzası doğru ama fiziksel olarak olanaksız
ölçümler için "şüpheli veri" olayı. Alarmı BASTIRMAZ: ölçüm kural motoruna yine girer,
şüphe ayrı bir olay olarak yazılır (ele geçirilmiş düğüm de, arızalı sensör de olabilir).

Kurallar ve eşiklerin gerçek veriden türetilmesi: results/tutarlilik_esikleri.md
(scripts/tutarlilik_esik.py).
  aralik  duman 0–4095 dışında ya da sayı değil; hareket/alev 0/1 değil
  hiz     duman bir örnekte (≤ ARDISIK_EN_COK_SN) TUTARLILIK_DUSUS_ESIK'ten fazla düştü.
          Artış sınırı yok: gerçek gaz tek örnekte +2845 yaptı. Düşüş eşiği 3000
          (gerçek çakmak testlerinde −1986 ve −2336 görüldü; önceki 1650 yanlış pozitif
          verdi. En hızlı gerçek oransal düşüş %68 → tavandan bile ≈ 2800).
  donma   duman aynı değerde art arda TUTARLILIK_DONMA_ORNEK örnek (4095 doyma hariç);
          seri başına bir kez, değer değişince yeniden kurulur.
Saf fonksiyon: degerlendir (durum sözlüğü + parametreler). Durum bellektedir.
"""
import math
import threading
import time

from app import config

ADC_EN_COK = 4095
IKILI = ("hareket", "alev")
ARDISIK_EN_COK_SN = 6.5   # firmware 3 sn'de bir ölçer; daha uzun ara "ardışık" sayılmaz

_kilit = threading.Lock()
_durum = {}          # dugum -> {"onceki": (deger, zaman), "seri": n, "donma_bildirildi": bool}
_saat = time.time    # testlerde değiştirilebilir


def sayi_mi(deger):
    """Sonlu sayı mı (bool, NaN ve sonsuz değil; JSON NaN/Infinity'yi kabul eder)."""
    return (isinstance(deger, (int, float)) and not isinstance(deger, bool)
            and math.isfinite(deger))


def degerlendir(durum, sensor, deger, simdi, dusus_esik, donma_ornek):
    """
    Bir ölçümün tutarlılığı; `durum` (düğümün duman durumu) yerinde güncellenir.
    Dönüş: [(tür, açıklama), ...] — boş liste = tutarlı. tür: aralik | hiz | donma.
    """
    if sensor in IKILI:
        if deger not in (0, 1) or isinstance(deger, bool):
            return [("aralik", f"{sensor}={deger!r}: yalnızca 0 ya da 1 olabilir")]
        return []
    if sensor != "duman":
        return []
    if not sayi_mi(deger):
        return [("aralik", f"duman={deger!r}: sayı değil")]
    if not 0 <= deger <= ADC_EN_COK:
        # Olanaksız değer seriyi ve hız referansını bozmasın: durum güncellenmez
        return [("aralik", f"duman={deger}: 12 bit ADC aralığı (0–{ADC_EN_COK}) dışında")]

    bulgular = []
    onceki = durum.get("onceki")
    if onceki is not None and 0 < simdi - onceki[1] <= ARDISIK_EN_COK_SN:
        dusus = onceki[0] - deger
        if dusus > dusus_esik:
            bulgular.append(("hiz", f"duman bir örnekte {onceki[0]} → {deger} ({-dusus:+d}); "
                                    f"MQ-2 en çok ~{dusus_esik} düşebilir"))
    if onceki is not None and onceki[0] == deger:
        durum["seri"] = durum.get("seri", 1) + 1
    else:
        durum["seri"] = 1
        durum["donma_bildirildi"] = False
    durum["onceki"] = (deger, simdi)
    if (durum["seri"] >= donma_ornek and deger < ADC_EN_COK
            and not durum.get("donma_bildirildi")):
        durum["donma_bildirildi"] = True
        bulgular.append(("donma", f"duman art arda {durum['seri']} örnek {deger}'de sabit "
                                  "(sensör donmuş ya da veri tekrar ediliyor)"))
    return bulgular


def denetle(dugum, sensor, deger):
    """Dinleyiciden çağrılır (sunucuya varış zamanıyla)."""
    with _kilit:
        durum = _durum.setdefault(dugum, {})
        return degerlendir(durum, sensor, deger, _saat(), config.TUTARLILIK_DUSUS_ESIK,
                           config.TUTARLILIK_DONMA_ORNEK)
