"""
Mesaj bütünlüğü denetimi (docs/GUVENLIK.md §4.4, docs/SOZLESMELER.md §3.1).

Sensör düğümlerinden gelen her mesaj kural motoruna girmeden önce buradan geçer:
  1. İmza: HMAC-SHA256(düğüm anahtarı, konu + "\\n" + gövde), sabit zamanlı karşılaştırma.
  2. Zaman: gövdedeki zaman 0 değilse sunucu saatinden IMZA_ZAMAN_TOLERANS_SN'den uzak olamaz.
  3. Sayaç: düğümün kabul edilen son sayacından büyük olmalı; değilse tekrar oynatma.
     İstisna: LWT. Broker onu kart koptuğunda iletir, sayacı sonraki mesajlardan küçüktür;
     kartın "online" mesajı LWT sayacını ("lwt" alanı) bildirir, LWT yalnızca o sayaçla ve
     bir kez kabul edilir.
Reddedilen mesaj kural motoruna ve geçmişe girmez; dinleyici yerine bir güvenlik olayı yazar.

Sonuç durumları:
  imzali         geçerli, kabul
  imzasiz        imza yok ama bu düğümde zorunlu değil (geçiş dönemi), kabul
  kopya          broker'ın yeniden iletimi (MQTT DUP) ile aynı mesaj: sessizce atılır
  bozuk          JSON değil: eskisi gibi yok sayılır (olay yok)
  imza_yok       imza zorunluyken imzasız  → red + olay (T1692.002)
  imza_gecersiz  imza tutmuyor / anahtar yok / sayaç alanı yok → red + olay (T1692.002)
  tekrar_oynatma sayaç son görülenden büyük değil ya da zaman damgası eski → red + olay (T1692.002)

Kabul edilen son sayaç ve bekleyen LWT sayacı imza_sayaclari tablosunda saklanır (en çok
1 sn gecikmeyle), backend yeniden başlayınca tekrar oynatma penceresi açılmaz.
"""
import json
import threading
import time
from dataclasses import dataclass, field

from app import config, imza, veritabani

RED_TURLERI = ("imza_yok", "imza_gecersiz", "tekrar_oynatma")
KALICI_YAZ_SN = 1.0

_kilit = threading.Lock()
_son_sayac = {}       # dugum -> kabul edilen en büyük sayaç
_lwt = {}             # dugum -> bekleyen LWT sayacı (online mesajından)
_son_govde = {}       # dugum -> son kabul edilen gövde (DUP kopyası tanımak için)
_kirli = set()        # kalıcı yazılmayı bekleyen düğümler
_istatistik = {}      # dugum -> sayaçlar (API)
_son_olay = {}        # (dugum, tur) -> son güvenlik olayının zamanı
_bastirilan = {}      # (dugum, tur) -> son olaydan beri olay üretmeden reddedilen
_anahtarlar = {}      # dugum -> bytes (önbellek)
_yukluyor = False
_yazici = None
_saat = time.time     # testlerde değiştirilebilir


@dataclass
class Sonuc:
    durum: str
    veri: dict | None = None
    sayac: int | None = None
    neden: str = ""
    kabul: bool = field(init=False)

    def __post_init__(self):
        self.kabul = self.durum in ("imzali", "imzasiz")


def anahtar(dugum):
    """Düğüm anahtarı: .env'de IMZA_ANAHTAR_<DUGUM> varsa o, yoksa ana anahtardan türetilir."""
    if dugum in _anahtarlar:
        return _anahtarlar[dugum]
    deger = None
    try:
        ozel = config.imza_anahtari_hex(dugum)
        if ozel:
            deger = bytes.fromhex(ozel)
        elif config.IMZA_ANA_ANAHTAR:
            deger = imza.dugum_anahtari(bytes.fromhex(config.IMZA_ANA_ANAHTAR), dugum)
    except ValueError:
        deger = None
    if deger is not None and len(deger) != 32:
        deger = None
    _anahtarlar[dugum] = deger
    return deger


def _ist(dugum):
    return _istatistik.setdefault(dugum, {
        "imzali": 0, "imzasiz": 0, "kopya": 0,
        **{t: 0 for t in RED_TURLERI}, "son_red": None, "son_red_tur": None,
    })


def yukle():
    """Açılışta: kalıcı sayaçları belleğe al, yazıcıyı başlat."""
    global _yazici
    with _kilit:
        for dugum, (sayac, lwt) in veritabani.imza_sayaclari().items():
            _son_sayac[dugum] = sayac
            if lwt is not None:
                _lwt[dugum] = lwt
        if _yazici is None:
            _yazici = threading.Thread(target=_yazici_dongu, daemon=True)
            _yazici.start()
    if not config.IMZA_ANA_ANAHTAR:
        print("[IMZA] UYARI: IMZA_ANA_ANAHTAR .env'de yok: imzalı mesajlar doğrulanamaz "
              "(python scripts/guvenlik_kur.py)")


def _yazici_dongu():
    while True:
        time.sleep(KALICI_YAZ_SN)
        kalici_yaz()


def kalici_yaz():
    with _kilit:
        bekleyen = [(d, _son_sayac.get(d), _lwt.get(d)) for d in _kirli]
        _kirli.clear()
    for dugum, sayac, lwt in bekleyen:
        try:
            veritabani.imza_sayaci_yaz(dugum, sayac, lwt)
        except Exception as e:
            print(f"[IMZA] sayaç kaydedilemedi ({dugum}): {e}")
            with _kilit:
                _kirli.add(dugum)


def _sayi(deger):
    return deger if isinstance(deger, int) and not isinstance(deger, bool) and deger >= 0 else None


def dogrula(konu, dugum, yuk, dup=False):
    """Ham yükü (bytes) denetler. Dönüş: Sonuc. veri: kabul edildiyse çözülmüş JSON."""
    govde, imza_hex = imza.ayir(yuk)
    with _kilit:
        ist = _ist(dugum)
        if imza_hex is None:
            if config.imza_zorunlu(dugum):
                return _red(ist, "imza_yok", "mesajda imza yok")
            try:
                veri = json.loads(yuk.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return Sonuc("bozuk", neden="JSON değil")
            ist["imzasiz"] += 1
            return Sonuc("imzasiz", veri if isinstance(veri, dict) else {"deger": veri})

        k = anahtar(dugum)
        if k is None:
            return _red(ist, "imza_gecersiz", "bu düğüm için anahtar tanımlı değil")
        if not imza.imza_dogru(k, konu, govde, imza_hex):
            return _red(ist, "imza_gecersiz", "imza tutmuyor (yanlış anahtar ya da değiştirilmiş mesaj)")
        try:
            veri = json.loads(govde.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return Sonuc("bozuk", neden="imzalı gövde JSON değil")
        if not isinstance(veri, dict):
            return Sonuc("bozuk", neden="imzalı gövde nesne değil")
        sayac = _sayi(veri.get("sayac"))
        if sayac is None:
            return _red(ist, "imza_gecersiz", "sayaç alanı yok ya da geçersiz")

        zaman = veri.get("zaman")
        if isinstance(zaman, (int, float)) and zaman > 0 and \
                abs(_saat() - zaman) > config.IMZA_ZAMAN_TOLERANS_SN:
            return _red(ist, "tekrar_oynatma",
                        f"zaman damgası sunucu saatinden {abs(_saat() - zaman):.0f} sn farklı",
                        sayac)

        son = _son_sayac.get(dugum)
        if (veri.get("durum") == "offline" and _lwt.get(dugum) == sayac
                and konu.endswith("/durum")):
            _lwt.pop(dugum)  # LWT bir kez kabul edilir
            _kirli.add(dugum)
            ist["imzali"] += 1
            return Sonuc("imzali", veri, sayac, "LWT")
        if son is not None and sayac <= son:
            if dup and sayac == son and _son_govde.get(dugum) == govde:
                ist["kopya"] += 1
                return Sonuc("kopya", sayac=sayac, neden="broker yeniden iletimi")
            return _red(ist, "tekrar_oynatma", f"sayaç {sayac} ≤ son kabul edilen {son}", sayac)

        _son_sayac[dugum] = sayac
        _son_govde[dugum] = govde
        lwt = _sayi(veri.get("lwt"))
        if veri.get("durum") == "online" and lwt is not None and lwt < sayac:
            _lwt[dugum] = lwt
        _kirli.add(dugum)
        ist["imzali"] += 1
        return Sonuc("imzali", veri, sayac)


def _red(ist, tur, neden, sayac=None):
    ist[tur] += 1
    ist["son_red"] = _saat()
    ist["son_red_tur"] = tur
    return Sonuc(tur, sayac=sayac, neden=neden)


def olay_izni(dugum, tur, simdi=None, bekleme=None):
    """
    Bu red/şüphe için yeni güvenlik olayı yazılsın mı? (izin, bastırılan): aynı düğüm + tür
    için BUTUNLUK_OLAY_BEKLEME_SN içinde ikinci olay yazılmaz, yalnızca sayılır.
    bastırılan: izin verildiğinde, önceki olaydan beri olay üretmeden geçen ret sayısı.
    bekleme: varsayılandan farklı süre (Ağ Tanıklığı olayları TANIK_OLAY_BEKLEME_SN).
    """
    simdi = _saat() if simdi is None else simdi
    bekleme = config.BUTUNLUK_OLAY_BEKLEME_SN if bekleme is None else bekleme
    anahtar_ = (dugum, tur)
    with _kilit:
        son = _son_olay.get(anahtar_)
        if son is not None and simdi - son < bekleme:
            _bastirilan[anahtar_] = _bastirilan.get(anahtar_, 0) + 1
            return False, 0
        _son_olay[anahtar_] = simdi
        return True, _bastirilan.pop(anahtar_, 0)


def sayac_sifirla(dugum):
    """
    Düğümün kabul edilen son sayacını unutur (bellek + veritabanı). Kartın NVS'i silindiyse
    ya da betik o düğüm adına saat tabanlı büyük sayaçla yayınladıysa kart sürekli "tekrar
    oynatma" ile reddedilir; yönetici bu uçla sıfırlar. Sıfırlamadan sonraki ilk mesaj
    yeni başlangıç olur (o an için tekrar oynatma koruması yoktur).
    """
    with _kilit:
        onceki = _son_sayac.pop(dugum, None)
        _lwt.pop(dugum, None)
        _son_govde.pop(dugum, None)
        _kirli.discard(dugum)
        veritabani.imza_sayaci_sil(dugum)
    return onceki is not None


def ozet():
    """
    GET /api/butunluk: düğüm başına sayaçlar (anahtarlar ve sayaç değerleri dönmez).
    son_olay: tür -> o türdeki son güvenlik olayının zamanı (sel koruması bellekte tutulur;
    olay veritabanından silinse de BUTUNLUK_OLAY_BEKLEME_SN dolana kadar yenisi yazılmaz).
    supheli_veri alt türleri (supheli_veri:hiz, :aralik, :donma) tek anahtarda, en yenisiyle.
    """
    with _kilit:
        dugumler = sorted(set(_istatistik) | set(_son_sayac) | {d for d, _ in _son_olay})
        son_olay = {}
        for (d, tur), zaman in _son_olay.items():
            olaylar = son_olay.setdefault(d, {})
            tur = tur.split(":", 1)[0]
            olaylar[tur] = max(olaylar.get(tur, 0), zaman)
        return [{"dugum": d, "imza_zorunlu": config.imza_zorunlu(d),
                 "anahtar_var": anahtar(d) is not None, **_ist(d),
                 "son_olay": son_olay.get(d, {})} for d in dugumler]
