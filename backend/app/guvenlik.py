"""
HTTP güvenlik katmanı (docs/GUVENLIK.md): güvenlik başlıkları ve kaynak (Origin) denetimi.
Panel, API ile aynı adresten sunulur; başka kaynaktan gelen tarayıcı isteği reddedilir.
"""
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app import config

# 'unsafe-inline' yok: enjekte edilen betik ya da stil çalışmaz. React'in style={{}}
# değerleri DOM üzerinden atandığı için style-src'ye takılmaz.
CSP = "; ".join((
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "font-src 'self'",  # yazı tipleri panelle birlikte yerel sunulur (Google'a istek yok)
    "img-src 'self' data:",
    "connect-src 'self'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))
BASLIKLAR = {
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
GUVENLI_YONTEMLER = ("GET", "HEAD", "OPTIONS")


def kaynak_uygun(basliklar, cerezli):
    """
    Origin başlığı varsa panel adreslerinden biri olmalı. Yoksa (betikler) yalnızca çerezle
    gelmeyen isteğe izin verilir: tarayıcılar durum değiştiren isteklerde Origin gönderir.
    """
    kaynak = basliklar.get("origin")
    if kaynak is None:
        return not cerezli
    return kaynak in config.PANEL_KAYNAKLAR


class GuvenlikKatmani:
    """ASGI ara katmanı: başlıkları ekler, yabancı kaynaktan yazma isteğini 403 ile keser."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def gonder(mesaj):
            if mesaj["type"] == "http.response.start":
                h = MutableHeaders(scope=mesaj)
                for ad, deger in BASLIKLAR.items():
                    h[ad] = deger
                if config.HSTS_AKTIF:
                    h["Strict-Transport-Security"] = "max-age=31536000"
                if scope["path"].startswith("/api/"):
                    h["Cache-Control"] = "no-store"
            await send(mesaj)

        basliklar = Headers(scope=scope)
        cerezli = config.CEREZ_ADI in basliklar.get("cookie", "")
        if scope["method"] not in GUVENLI_YONTEMLER and not kaynak_uygun(basliklar, cerezli):
            await JSONResponse({"detail": "İstek kaynağına izin verilmiyor"}, 403)(
                scope, receive, gonder)
            return
        await self.app(scope, receive, gonder)
