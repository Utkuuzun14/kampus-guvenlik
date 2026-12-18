"""
Arayüz v2 tarayıcı testleri (Playwright, kurulu Edge). Broker + backend açık olmalı.

A1 giriş ekranı metinleri · A2 sunum modu P tuşu + localStorage kalıcılığı · A3 sunum
düğmesi · A4 yazı alanında P sunumu açmaz · A5 sunumda Çöz butonu görünür (alarm varsa)
· A6 WebSocket kopunca şerit görünür, geri gelince kaybolur · A7 klavye odak halkası
· A8 azaltılmış harekette alarm nabzı yok · A9 1920 ve 1366'da 12 px altı yazı yok
· A10 her sayfa konsol ve sayfa hatası olmadan, boş kalmadan açılır.

Giriş: test_senaryolari.gecici_kullanicilar ile geçici admin (sonda silinir, parola yazılmaz).
Çalıştırma (backend venv, proje kökü): python scripts/test_arayuz.py
"""
import os
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arayuz_goruntu as ag  # noqa: E402
import test_senaryolari as ts  # noqa: E402

SONUC = []


def kontrol(ad, kosul, ayrinti=""):
    SONUC.append(bool(kosul))
    print(f"  [{'GEÇTİ' if kosul else 'KALDI'}] {ad}{f' — {ayrinti}' if ayrinti else ''}")


def main():
    with ts.gecici_kullanicilar("admin") as o, sync_playwright() as p:
        admin = o["admin"]
        b = p.chromium.launch(channel="msedge")
        try:
            ctx = b.new_context(ignore_https_errors=True, viewport={"width": 1366, "height": 768})
            s = ctx.new_page()
            hatalar = []
            s.on("console", lambda m: hatalar.append(m.text) if m.type == "error" else None)
            s.goto(ag.PANEL + "/")
            s.evaluate("localStorage.setItem('kg-sunum', '0')")
            s.reload()
            s.wait_for_selector(".giris-kart")
            metin = s.inner_text(".giris-kart")
            kontrol("A1 giriş ekranı: proje adı, üniversite, slogan",
                    all(m in metin for m in ("IoT Tabanlı Kampüs Güvenlik Sistemi",
                                             "SAMSUN ÜNİVERSİTESİ", "Siber-Fiziksel Güvenlik Nöbetçisi"))
                    or all(m in metin for m in ("IoT Tabanlı Kampüs Güvenlik Sistemi",
                                                "Samsun Üniversitesi", "Siber-Fiziksel Güvenlik Nöbetçisi")))

            ag.giris_yap(s, admin["kullanici_adi"], admin["parola"])
            s.reload()
            s.wait_for_selector(".kpi:not(.iskelet-kpi)")
            durum = lambda: s.evaluate(  # noqa: E731
                "[document.documentElement.classList.contains('sunum'), localStorage.getItem('kg-sunum')]")
            s.keyboard.press("p")
            kontrol("A2 P tuşu sunum modunu açar", durum() == [True, "1"], str(durum()))
            s.reload()
            s.wait_for_selector(".kpi:not(.iskelet-kpi)")
            kontrol("A2 sunum modu yenilemeden sonra kalır", durum() == [True, "1"])
            s.click(".sunum-btn")
            kontrol("A3 üst bar düğmesi sunumu kapatır", durum() == [False, "0"])

            s.focus(".mod-secim")
            s.keyboard.press("p")
            kontrol("A4 form alanındayken P sunumu açmaz", durum()[0] is False)
            s.locator("body").click(position={"x": 5, "y": 700})

            if s.locator(".alarm-bandi").count():
                s.keyboard.press("p")
                kontrol("A5 sunumda alarm bandı Çöz butonu görünür",
                        s.locator(".alarm-bandi .durum-btn.ikincil").is_visible())
                s.keyboard.press("p")
            else:
                print("  [ATLANDI] A5 açık alarm yok")

            # A6: WebSocket'i test yönlendirmesiyle sunucu tarafından kapatılmış gibi düşür
            ctx2 = b.new_context(ignore_https_errors=True, viewport={"width": 1366, "height": 768})
            baglar = []
            ws_kes = {"aktif": False}

            def ws_yonlendir(ws):
                if ws_kes["aktif"]:
                    ws.close(code=1011, reason="test")
                    return
                ws.connect_to_server()
                baglar.append(ws)

            s2 = ctx2.new_page()
            s2.route_web_socket("**/ws*", ws_yonlendir)
            s2.goto(ag.PANEL + "/")
            ag.giris_yap(s2, admin["kullanici_adi"], admin["parola"])
            s2.reload()
            s2.wait_for_selector(".kpi:not(.iskelet-kpi)")
            s2.wait_for_timeout(1000)
            ws_kes["aktif"] = True
            for w in baglar:
                w.close(code=1011, reason="test")
            gorundu = False
            try:
                s2.wait_for_selector(".baglanti-seridi", timeout=8000)
                gorundu = True
            except Exception:  # noqa: BLE001
                pass
            kontrol("A6 WebSocket kopunca şerit görünür", gorundu)
            ws_kes["aktif"] = False
            kayboldu = False
            try:
                s2.wait_for_selector(".baglanti-seridi", state="detached", timeout=15000)
                kayboldu = True
            except Exception:  # noqa: BLE001
                pass
            kontrol("A6 bağlantı gelince şerit kaybolur", kayboldu)
            ctx2.close()

            s.keyboard.press("Tab")
            s.keyboard.press("Tab")
            halka = s.evaluate("(() => { const st = getComputedStyle(document.activeElement);"
                               " return [st.outlineStyle, parseFloat(st.outlineWidth)]; })()")
            kontrol("A7 klavye odağında görünür halka", halka[0] != "none" and halka[1] >= 2, str(halka))

            ctx.close()

            ctx = b.new_context(ignore_https_errors=True, reduced_motion="reduce",
                                viewport={"width": 1366, "height": 768})
            s = ctx.new_page()
            s.goto(ag.PANEL + "/")
            ag.giris_yap(s, admin["kullanici_adi"], admin["parola"])
            s.reload()
            s.wait_for_selector(".kpi:not(.iskelet-kpi)")
            if s.locator(".alarm-bandi.onem-kritik").count():
                anim = s.evaluate("getComputedStyle(document.querySelector('.alarm-bandi')).animationName")
                kontrol("A8 azaltılmış harekette kritik nabız kapalı", anim == "none", anim)
            else:
                print("  [ATLANDI] A8 açık kritik alarm yok")
            ctx.close()

            for gen, yuk in ((1920, 1080), (1366, 768)):
                ctx = b.new_context(ignore_https_errors=True, viewport={"width": gen, "height": yuk})
                s = ctx.new_page()
                konsol = []
                s.on("console", lambda m, k=konsol: k.append(m.text) if m.type == "error" else None)
                # Yakalanmamış hata (ör. React çökmesi) konsola düşmeyebilir; ayrıca dinlenir
                s.on("pageerror", lambda e, k=konsol: k.append(f"sayfa hatası: {e}"))
                s.goto(ag.PANEL + "/")
                ag.giris_yap(s, admin["kullanici_adi"], admin["parola"])
                konsol.clear()  # girişten önceki 401 (/api/ben) beklenen yanıttır
                kucuk = []
                for sayfa in ag.SAYFALAR:
                    s.goto(f"{ag.PANEL}/#{sayfa}")
                    s.reload()
                    s.wait_for_timeout(1500)
                    if not s.inner_html("#root").strip():
                        konsol.append(f"{sayfa}: sayfa boş kaldı")
                    kucuk += [f"{sayfa}: {k['metin']} ({k['px']} px)" for k in s.evaluate(ag.KUCUK_YAZI_JS)]
                kontrol(f"A9 {gen}x{yuk}: 12 px altı yazı yok", not kucuk, "; ".join(kucuk[:3]))
                kontrol(f"A10 {gen}x{yuk}: sayfalarda konsol/sayfa hatası yok", not konsol, "; ".join(konsol[:2]))
                ctx.close()
        finally:
            b.close()

    print(f"\nSonuç: {sum(SONUC)}/{len(SONUC)} geçti")
    return 0 if all(SONUC) else 1


if __name__ == "__main__":
    sys.exit(main())
