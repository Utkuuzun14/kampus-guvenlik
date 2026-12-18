"""
FastAPI ana uygulaması.
- Açılışta veritabanını kurar ve MQTT dinleyiciyi arka planda başlatır.
- REST uçları: /api/cihaz-sagligi, /api/cihaz-sagligi/{dugum}/gecmis, /api/olaylar, /api/olaylar/{id}, PATCH /api/olaylar/{id}/durum,
  /api/istatistik/mudahale, /api/durum, /api/dugumler, /api/gecmis, /api/saglik,
  GET/PUT /api/ayarlar/mod (güvenlik modu), POST /api/giris, GET /api/ben,
  /api/kullanicilar (admin)
- /api/saglik, /api/giris ve /api/cikis dışındaki tüm uçlar oturum ister: panelde HttpOnly
  çerez, betiklerde Bearer (app/kimlik.py). Derlenmiş panel (frontend/dist) / adresindedir.
- WebSocket /ws: yeni olayları, durum güncellemelerini, cihaz sağlığını ve güvenlik modu
  değişikliklerini bağlı istemcilere canlı iletir; oturum geçersizse 4401 ile kapanır.
"""
import asyncio
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import (APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response, WebSocket,
                     WebSocketDisconnect)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field, StringConstraints

from app import (ag, butunluk, config, guvenlik, kimlik, kurallar, saglik as cihaz_sagligi,
                 tanik, veritabani, mqtt_dinleyici)
from app.kimlik import admin_gerekli, aktif_kullanici

# Otomatik modda etkin mod (mesai/gece) saat ilerledikçe değişir; bu aralıkla
# kontrol edilip değişince WS "mod" mesajı yayınlanır.
MOD_KONTROL_SN = 30
# Modu en son kimin, ne zaman değiştirdiği (ayarlar tablosu)
MOD_DEGISTIREN_ANAHTAR = "guvenlik_modu_degistiren"
MOD_ZAMAN_ANAHTAR = "guvenlik_modu_zaman"
# Geçersiz token'la açılan WebSocket bu kodla kapatılır (HTTP 401'in karşılığı)
WS_YETKISIZ = 4401


class _TokenMaskesi(logging.Filter):
    """uvicorn loglarında ?token=... değerini gizler (WS adresi erişim loguna düşer)."""
    _desen = re.compile(r"(token=)[^&\s\"']+")

    def filter(self, record):
        mesaj = record.getMessage()
        if "token=" in mesaj:
            record.msg, record.args = self._desen.sub(r"\1***", mesaj), ()
        return True


for _ad in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(_ad).addFilter(_TokenMaskesi())


class BaglantiYoneticisi:
    def __init__(self):
        self.aktif = []

    async def baglan(self, ws: WebSocket):
        await ws.accept()
        self.aktif.append(ws)

    def ayril(self, ws: WebSocket):
        if ws in self.aktif:
            self.aktif.remove(ws)

    async def yayinla(self, mesaj: dict):
        olu = []
        for ws in self.aktif:
            try:
                await ws.send_text(json.dumps(mesaj, ensure_ascii=False))
            except Exception:
                olu.append(ws)
        for ws in olu:
            self.ayril(ws)


yonetici = BaglantiYoneticisi()
_ana_dongu = None


def _olay_geldi(olay: dict):
    if _ana_dongu is None:
        return
    mesaj = {"tip": "olay", "veri": olay}
    asyncio.run_coroutine_threadsafe(yonetici.yayinla(mesaj), _ana_dongu)


def _saglik_geldi(ozet: dict):
    if _ana_dongu is None:
        return
    mesaj = {"tip": "saglik", "veri": ozet}
    asyncio.run_coroutine_threadsafe(yonetici.yayinla(mesaj), _ana_dongu)


def _ag_geldi(ozet: dict):
    if _ana_dongu is None:
        return
    asyncio.run_coroutine_threadsafe(yonetici.yayinla({"tip": "ag", "veri": ozet}), _ana_dongu)


def _tanik_geldi(ozet: dict):
    if _ana_dongu is None:
        return
    asyncio.run_coroutine_threadsafe(yonetici.yayinla({"tip": "tanik", "veri": ozet}), _ana_dongu)


def _olay_guncellendi(olay: dict):
    """Tanık kararı var olan olayı güncelledi (durum geçişiyle aynı WS mesajı)."""
    if _ana_dongu is None:
        return
    asyncio.run_coroutine_threadsafe(
        yonetici.yayinla({"tip": "olay_guncelleme", "veri": olay}), _ana_dongu)


def _mod_yaniti(bilgi):
    """kurallar.mod_bilgisi() + modu en son kimin, ne zaman değiştirdiği."""
    zaman = veritabani.ayar_getir(MOD_ZAMAN_ANAHTAR)
    return {
        **bilgi,
        "degistiren": veritabani.ayar_getir(MOD_DEGISTIREN_ANAHTAR),
        "degistirme_zaman": float(zaman) if zaman else None,
    }


async def _mod_izle():
    """Etkin mod değişince (ör. 23:00'te gece başlar) tüm sekmelere bildirir."""
    onceki = None
    while True:
        try:
            bilgi = _mod_yaniti(kurallar.mod_bilgisi())
            if onceki is not None and bilgi["etkin_mod"] != onceki:
                await yonetici.yayinla({"tip": "mod", "veri": bilgi})
            onceki = bilgi["etkin_mod"]
        except Exception as e:
            print(f"[MOD] izleme hatası: {e}")
        await asyncio.sleep(MOD_KONTROL_SN)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ana_dongu
    _ana_dongu = asyncio.get_event_loop()
    veritabani.kur()
    butunluk.yukle()
    mqtt_dinleyici.olay_geri_cagirma = _olay_geldi
    mqtt_dinleyici.saglik_geri_cagirma = _saglik_geldi
    mqtt_dinleyici.ag_geri_cagirma = _ag_geldi
    mqtt_dinleyici.tanik_geri_cagirma = _tanik_geldi
    mqtt_dinleyici.olay_guncelleme_geri_cagirma = _olay_guncellendi
    client = mqtt_dinleyici.baslat_arka_planda()
    izleyici = asyncio.create_task(_mod_izle())
    if veritabani.kullanici_sayisi() == 0:
        print("[APP] UYARI: Henüz kullanıcı yok: python scripts/kullanici_ekle.py")
    print("[APP] Backend hazir: MQTT dinleyici + API calisiyor.")
    yield
    izleyici.cancel()
    butunluk.kalici_yaz()
    try:
        client.disconnect()
    except Exception:
        pass


# Etkileşimli API dokümanı kapalı: uçları dışarıya listelemesin
app = FastAPI(title="Kampus Guvenlik API", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.PANEL_KAYNAKLAR,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Retry-After"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.IZINLI_HOSTLAR)
app.add_middleware(guvenlik.GuvenlikKatmani)  # en dışta: her yanıta başlık eklenir

# /api/saglik ve /api/giris dışındaki her uç bu router'da: token tek yerde zorunlu
korumali = APIRouter(dependencies=[Depends(aktif_kullanici)])


@app.get("/api/saglik")
def saglik():
    """Servis ayakta mı + backend'in MQTT broker bağlantısı. Token istemez."""
    return {"durum": "calisiyor", "mqtt": "bagli" if mqtt_dinleyici.bagli else "kopuk"}


# ---------------- Kimlik doğrulama ----------------

GIRIS_HATA_MESAJI = "Kullanıcı adı veya parola hatalı"


class GirisIstegi(BaseModel):
    kullanici_adi: Annotated[str, StringConstraints(max_length=64)]
    parola: Annotated[str, StringConstraints(max_length=256)]
    hatirla: bool = False     # çerez tarayıcı kapanınca silinmesin (en çok token süresi)
    token_iste: bool = False  # betikler: token gövdede dönsün, çerez yazılmasın


def _kullanici_ozeti(k):
    return {"kullanici_adi": k["kullanici_adi"], "ad_soyad": k["ad_soyad"], "rol": k["rol"]}


@app.post("/api/giris")
def giris(istek: GirisIstegi, http: Request, yanit: Response):
    """
    {kullanici} ve HttpOnly oturum çerezi (token_iste: {token, kullanici}). 401: hatalı/pasif (hangisi olduğu söylenmez).
    429: aynı kullanıcı adı + IP için çok fazla hatalı deneme (Retry-After).
    """
    sonuc, veri = kimlik.giris_yap(istek.kullanici_adi, istek.parola, kimlik.istemci_ip(http))
    if sonuc == "kilitli":
        return JSONResponse(status_code=429, headers={"Retry-After": str(veri)}, content={
            "detail": f"Çok fazla hatalı deneme. {veri} sn sonra tekrar deneyin.",
            "kalan_sn": veri,
        })
    if sonuc == "hatali":
        raise HTTPException(401, GIRIS_HATA_MESAJI)
    token, kullanici = veri
    if istek.token_iste:
        return {"token": token, "kullanici": _kullanici_ozeti(kullanici)}
    yanit.set_cookie(config.CEREZ_ADI, token, httponly=True, secure=True, samesite="strict",
                     path="/", max_age=int(config.TOKEN_SURE_SAAT * 3600) if istek.hatirla else None)
    return {"kullanici": _kullanici_ozeti(kullanici)}


@app.post("/api/cikis", status_code=204)
def cikis(yanit: Response):
    """Oturum çerezini siler (JavaScript HttpOnly çerezi silemez)."""
    yanit.delete_cookie(config.CEREZ_ADI, httponly=True, secure=True, samesite="strict", path="/")


@korumali.get("/api/ben")
def ben(kullanici=Depends(aktif_kullanici)):
    """Token sahibinin bilgisi (rol veritabanından)."""
    return _kullanici_ozeti(kullanici)


class KullaniciIstegi(BaseModel):
    kullanici_adi: Annotated[str, StringConstraints(max_length=64)]
    ad_soyad: Annotated[str, StringConstraints(max_length=200)] | None = None
    rol: Literal["admin", "operator"]
    parola: Annotated[str, StringConstraints(max_length=256)]


class KullaniciGuncelleme(BaseModel):
    rol: Literal["admin", "operator"] | None = None
    ad_soyad: Annotated[str, StringConstraints(max_length=200)] | None = None
    aktif: bool | None = None
    yeni_parola: Annotated[str, StringConstraints(max_length=256)] | None = None


@korumali.get("/api/kullanicilar", dependencies=[Depends(admin_gerekli)])
def kullanicilar():
    """Tüm kullanıcılar (parola özeti ve tuz dönmez)."""
    return veritabani.kullanicilari_listele()


@korumali.post("/api/kullanicilar", status_code=201, dependencies=[Depends(admin_gerekli)])
def kullanici_olustur(istek: KullaniciIstegi):
    """422: geçersiz ad/parola (parola en az 8) · 409: kullanıcı adı alınmış."""
    try:
        return veritabani.kullanici_ekle(istek.kullanici_adi, istek.ad_soyad, istek.rol,
                                         istek.parola)
    except veritabani.KullaniciHatasi as e:
        raise HTTPException(422, str(e)) from None
    except veritabani.KullaniciVar:
        raise HTTPException(409, "Bu kullanıcı adı zaten kayıtlı") from None


@korumali.patch("/api/kullanicilar/{ad}")
def kullanici_degistir(ad: str, istek: KullaniciGuncelleme, admin=Depends(admin_gerekli)):
    """
    rol, ad_soyad, aktif, yeni_parola. 404: yok · 422: geçersiz değer ·
    409: admin kendini pasif yapamaz; son aktif admin pasif yapılamaz / operatöre düşürülemez.
    """
    if ad.strip().lower() == admin["kullanici_adi"] and istek.aktif is False:
        raise HTTPException(409, "Kendi hesabınızı pasif yapamazsınız")
    try:
        sonuc, veri = veritabani.kullanici_guncelle(
            ad, rol=istek.rol, ad_soyad=istek.ad_soyad, aktif=istek.aktif,
            yeni_parola=istek.yeni_parola)
    except veritabani.KullaniciHatasi as e:
        raise HTTPException(422, str(e)) from None
    if sonuc == "yok":
        raise HTTPException(404, "Kullanıcı bulunamadı")
    if sonuc == "son_admin":
        raise HTTPException(409, "Son aktif admin pasif yapılamaz veya operatöre düşürülemez")
    return veri


# ---------------- Olaylar ----------------

@korumali.get("/api/olaylar")
def olaylar(limit: int = 50, durum: Literal["acik"] | None = None):
    """durum=acik: yalnızca çözülmemiş olaylar (durum != cozuldu)."""
    return veritabani.son_olaylar(limit, sadece_acik=durum == "acik")


@korumali.get("/api/olaylar/{olay_id}")
def olay(olay_id: int):
    """Tek olay ve durum adımları (zaman çizelgesi için)."""
    kayit = veritabani.olay_getir(olay_id)
    if kayit is None:
        raise HTTPException(404, "Olay bulunamadı")
    return kayit


class DurumIstegi(BaseModel):
    durum: Literal["goruldu", "mudahale", "cozuldu"]
    # Eski istemcilerle uyum için kabul edilir ama YOK SAYILIR: onaylayan token'dan gelir
    onaylayan: str | None = Field(None)
    not_: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = Field(
        None, alias="not")


@korumali.patch("/api/olaylar/{olay_id}/durum")
async def olay_durum(olay_id: int, istek: DurumIstegi, kullanici=Depends(aktif_kullanici)):
    """
    Olayı ileri bir duruma geçirir (yeni → goruldu → mudahale → cozuldu, adım atlanabilir).
    Onaylayan (olaylar.onaylayan, olay_adimlari.kim) token sahibidir.
    404: olay yok · 409: geri/aynı duruma geçiş · 422: geçersiz gövde.
    """
    sonuc, veri = veritabani.olay_durum_guncelle(
        olay_id, istek.durum, kimlik.gorunen_ad(kullanici), istek.not_ or None)
    if sonuc == "yok":
        raise HTTPException(404, "Olay bulunamadı")
    if sonuc == "geri":
        return JSONResponse(status_code=409, content={
            "detail": f"Geri veya aynı duruma geçilemez ({veri} → {istek.durum})",
            "mevcut": veri,
        })
    await yonetici.yayinla({"tip": "olay_guncelleme", "veri": veri})
    return veri


class ModIstegi(BaseModel):
    mod: Literal["otomatik", "mesai", "mesai_disi", "gece"]


@korumali.get("/api/ayarlar/mod")
def mod_getir():
    """
    {mod, etkin_mod, aciklama, degistiren, degistirme_zaman}; etkin_mod otomatikte
    o an geçerli olan mod.
    """
    return _mod_yaniti(kurallar.mod_bilgisi())


@korumali.put("/api/ayarlar/mod")
async def mod_ayarla(istek: ModIstegi, admin=Depends(admin_gerekli)):
    """Güvenlik modunu kalıcı olarak değiştirir. Yalnızca admin (403). 422: geçersiz mod."""
    onceki = kurallar.mod_getir()
    veritabani.ayar_yaz(kurallar.MOD_ANAHTAR, istek.mod)
    if istek.mod != onceki:
        veritabani.ayar_yaz(MOD_DEGISTIREN_ANAHTAR, kimlik.gorunen_ad(admin))
        veritabani.ayar_yaz(MOD_ZAMAN_ANAHTAR, str(time.time()))
    bilgi = _mod_yaniti(kurallar.mod_bilgisi(istek.mod))
    if istek.mod != onceki:
        print(f"[MOD] Güvenlik modu: {onceki} -> {istek.mod} ({bilgi['aciklama']}, "
              f"değiştiren: {admin['kullanici_adi']})")
        await yonetici.yayinla({"tip": "mod", "veri": bilgi})
    return bilgi


@korumali.get("/api/istatistik/mudahale")
def mudahale_istatistigi():
    """acik_sayisi tüm zamanlar; ortalamalar ve cozulen_sayisi son 24 saat."""
    return veritabani.mudahale_istatistigi()


@korumali.get("/api/durum")
def durum():
    """Düğüm durumu: son olay, çevrimiçi mi, son görülme."""
    son = veritabani.son_olaylar(1)
    son_olay = son[0] if son else None
    # Son veri zamanı (sensor_gecmis'ten en güncel kayıt)
    son_veri = veritabani.sensor_gecmis_getir("duman", "dugum1", 1)
    son_zaman = son_veri[-1]["zaman"] if son_veri else None
    simdi = int(time.time())
    cevrimici = False
    gecen_sn = None
    if son_zaman:
        gecen_sn = simdi - son_zaman
        cevrimici = gecen_sn <= config.CEVRIMDISI_SANIYE
    return {
        "son_olay": son_olay,
        "esik_duman": config.ESIK_DUMAN,
        "cevrimici": cevrimici,
        "son_gorulme": son_zaman,
        "gecen_saniye": gecen_sn,
    }


@korumali.get("/api/dugumler")
def dugumler():
    """
    Bilinen tüm düğümler: config.DUGUM_KONUMLARI + sensor_gecmis'te görülenler.
    Çevrimdışı: en son kayıt durum=0 (LWT veya kapanış) ya da
    CEVRIMDISI_SANIYE içinde veri yok. Hiç veri yoksa veri_yok=True.
    """
    simdi = int(time.time())
    son = {}  # dugum -> {sensor: satir}
    for satir in veritabani.son_okumalar():
        son.setdefault(satir["dugum"], {})[satir["sensor"]] = satir

    idler = list(config.DUGUM_KONUMLARI) + sorted(set(son) - set(config.DUGUM_KONUMLARI))
    sonuc = []
    for dugum in idler:
        okumalar = son.get(dugum, {})
        durum = okumalar.get("durum")
        # "offline" satırı düğümün kendisinden gelen veri sayılmaz
        veri = [o for sensor, o in okumalar.items() if not (sensor == "durum" and o["deger"] == 0)]
        son_veri = max((o["zaman"] for o in veri), default=None)
        son_id = max((o["id"] for o in okumalar.values()), default=None)
        offline_son = durum is not None and durum["deger"] == 0 and durum["id"] == son_id
        cevrimici = (not offline_son and son_veri is not None
                     and simdi - son_veri <= config.CEVRIMDISI_SANIYE)
        sonuc.append({
            "id": dugum,
            "konum": config.DUGUM_KONUMLARI.get(dugum),
            "cevrimici": cevrimici,
            "veri_yok": not okumalar,
            "son_veri_zamani": son_veri,
            "son_durum": None if durum is None else ("online" if durum["deger"] else "offline"),
            "son": {
                sensor: ({"deger": okumalar[sensor]["deger"], "zaman": okumalar[sensor]["zaman"]}
                         if sensor in okumalar else None)
                for sensor in ("duman", "hareket", "alev")
            },
        })
    return sonuc


@korumali.get("/api/cihaz-sagligi")
def cihaz_sagligi_listesi():
    """Her düğümün sağlık özeti (/api/dugumler listesi + sağlık mesajı gönderenler)."""
    bilinen = {d["id"]: d for d in dugumler()}
    idler = list(bilinen) + sorted(set(veritabani.saglik_dugumleri()) - set(bilinen))
    return [{**cihaz_sagligi.ozet(i),
             "konum": config.DUGUM_KONUMLARI.get(i),
             "cevrimici": i in bilinen and bilinen[i]["cevrimici"]}
            for i in idler]


@korumali.get("/api/cihaz-sagligi/{dugum}/gecmis")
def cihaz_sagligi_gecmisi(dugum: str, limit: Annotated[int, Query(ge=1, le=2880)]
                          = cihaz_sagligi.GECMIS_LIMIT):
    """Düğümün son sağlık kayıtları (eski → yeni)."""
    return veritabani.saglik_gecmis(dugum, limit)


@korumali.get("/api/ag")
def ag_durumu():
    """Ağ nöbetçisi durumu ve görülen cihazlar (MAC'in son yarısı maskeli)."""
    return ag.ozet()


@korumali.get("/api/tanik")
def tanik_durumu():
    """Ağ Tanıklığı: düğüm başına tanık durumu, son karar, son 60 sn RF skoru ve PIR."""
    idler = list(config.DUGUM_KONUMLARI) + sorted(set(tanik.dugumler()) - set(config.DUGUM_KONUMLARI))
    return [tanik.ozet(d) for d in idler]


@korumali.get("/api/butunluk")
def butunluk_durumu():
    """Mesaj bütünlüğü: düğüm başına imzalı/imzasız kabul ve ret sayaçları (anahtar dönmez)."""
    return butunluk.ozet()


@korumali.delete("/api/butunluk/{dugum}/sayac")
def butunluk_sayac_sifirla(dugum: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,32}$")],
                           admin=Depends(admin_gerekli)):
    """Kartın NVS'i silindiyse imza sayacını sıfırlar (yalnızca admin)."""
    vardi = butunluk.sayac_sifirla(dugum)
    print(f"[IMZA] {dugum} sayacı {admin['kullanici_adi']} tarafından sıfırlandı")
    return {"dugum": dugum, "sifirlandi": vardi}


@korumali.get("/api/gecmis")
def gecmis(sensor: str = "duman", dugum: str = "dugum1", limit: int = 50):
    return veritabani.sensor_gecmis_getir(sensor, dugum, limit)


app.include_router(korumali)


@app.websocket("/ws")
async def ws_ucu(ws: WebSocket):
    # Önce kabul edilir: kabulsüz kapatma istemciye 4401 değil HTTP 403 olarak gider
    if kimlik.ws_kullanicisi(ws) is None:
        await ws.accept()
        await ws.close(code=WS_YETKISIZ, reason="Oturum geçersiz")
        return
    await yonetici.baglan(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        yonetici.ayril(ws)


# En sonda: API yollarıyla eşleşmeyen istekler panel dosyalarına gider
if os.path.isdir(config.PANEL_DIZINI):
    app.mount("/", StaticFiles(directory=config.PANEL_DIZINI, html=True), name="panel")
else:
    print("[APP] UYARI: panel derlenmemiş (frontend/dist yok): cd frontend && npm run build")
