"""
Panelin ekran görüntüleri ve küçük yazı denetimi (arayüz v2).

Her boyutta (varsayılan 1920x1080 ve 1366x768) giriş ekranını ve her sayfayı normal ve
sunum modunda çeker: results/arayuz/<boyut>/<sayfa>[-sunum].png. Ayrıca ekranda 12 px'ten
küçük çizilen görünür yazıları (SVG ölçeği dahil) arar ve listeler.

Giriş için test_senaryolari.gecici_kullanicilar ile rastgele adlı ve parolalı geçici bir
admin oluşturulur, sonda (hata olsa da) silinir. Parola yazdırılmaz.

Gerekenler: broker + backend çalışıyor (scripts\\baslat.bat), Playwright
(pip install -r scripts/requirements-arayuz.txt). Tarayıcı olarak kurulu Edge kullanılır
(ayrı Chromium indirmek gerekmez); --tarayici chromium ile Playwright'ın kendi tarayıcısı.

Çalıştırma (backend venv aktifken, proje kökünden):
    python scripts/arayuz_goruntu.py
    python scripts/arayuz_goruntu.py --boyutlar 1920x1080 --sayfalar genel
"""
import argparse
import json
import os
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_senaryolari as ts  # noqa: E402

PANEL = "https://localhost:8000"
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAYFALAR = ["genel", "kampus", "siber", "olaylar", "cihazlar", "analitik"]
SUNUM_ANAHTARI = "kg-sunum"  # App.jsx ile aynı

# Görünür yazı düğümlerinin ekrandaki boyutu (SVG'de ölçek çarpanıyla). 12 px altını döndürür.
KUCUK_YAZI_JS = """
() => {
  const sonuc = [];
  const yuru = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const gorulen = new Set();
  while (yuru.nextNode()) {
    const dugum = yuru.currentNode;
    if (!dugum.textContent.trim()) continue;
    const el = dugum.parentElement;
    if (!el || gorulen.has(el)) continue;
    gorulen.add(el);
    const st = getComputedStyle(el);
    if (st.visibility === "hidden" || st.display === "none" || Number(st.opacity) === 0) continue;
    const kutu = el.getBoundingClientRect();
    if (kutu.width === 0 || kutu.height === 0) continue;
    let px = parseFloat(st.fontSize);
    if (el instanceof SVGElement && el.getScreenCTM) {
      const m = el.getScreenCTM();
      if (m) px *= Math.sqrt(m.a * m.a + m.b * m.b);
    }
    if (px < 11.95) sonuc.push({ px: Math.round(px * 10) / 10, metin: dugum.textContent.trim().slice(0, 40),
      etiket: el.tagName.toLowerCase() + (el.className && typeof el.className === "string" ? "." + el.className.split(" ")[0] : "") });
  }
  return sonuc;
}
"""


def giris_yap(sayfa, kullanici, parola):
    sayfa.goto(PANEL + "/", wait_until="load")
    durum = sayfa.evaluate(
        """async ([k, p]) => (await fetch('/api/giris', { method: 'POST',
             headers: { 'Content-Type': 'application/json' },
             body: JSON.stringify({ kullanici_adi: k, parola: p }) })).status""",
        [kullanici, parola])
    if durum != 200:
        raise RuntimeError(f"giriş başarısız (HTTP {durum})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boyutlar", default="1920x1080,1366x768")
    ap.add_argument("--sayfalar", default=",".join(SAYFALAR))
    ap.add_argument("--cikti", default=os.path.join(KOK, "results", "arayuz"))
    ap.add_argument("--tarayici", default="msedge", help="msedge | chromium")
    ap.add_argument("--bekle", type=int, default=2500, help="sayfa başına bekleme (ms)")
    arg = ap.parse_args()

    boyutlar = [tuple(int(x) for x in b.split("x")) for b in arg.boyutlar.split(",")]
    sayfalar = arg.sayfalar.split(",")
    kucukler = {}
    dosyalar = []

    with ts.gecici_kullanicilar("admin") as oturumlar, sync_playwright() as p:
        admin = oturumlar["admin"]
        tarayici = p.chromium.launch(channel=None if arg.tarayici == "chromium" else arg.tarayici)
        try:
            for gen, yuk in boyutlar:
                klasor = os.path.join(arg.cikti, f"{gen}x{yuk}")
                os.makedirs(klasor, exist_ok=True)
                for sunum in (False, True):
                    ek = "-sunum" if sunum else ""
                    ctx = tarayici.new_context(viewport={"width": gen, "height": yuk},
                                               ignore_https_errors=True, locale="tr-TR",
                                               timezone_id="Europe/Istanbul")
                    sayfa = ctx.new_page()
                    sayfa.goto(PANEL + "/", wait_until="load")
                    sayfa.evaluate(f"(s) => localStorage.setItem('{SUNUM_ANAHTARI}', s)", "1" if sunum else "0")
                    sayfa.reload(wait_until="load")
                    sayfa.wait_for_timeout(800)
                    yol = os.path.join(klasor, f"giris{ek}.png")
                    sayfa.screenshot(path=yol)
                    dosyalar.append(yol)
                    kucukler[f"{gen}x{yuk}/giris{ek}"] = sayfa.evaluate(KUCUK_YAZI_JS)

                    giris_yap(sayfa, admin["kullanici_adi"], admin["parola"])
                    for ad in sayfalar:
                        sayfa.goto(f"{PANEL}/#{ad}", wait_until="load")
                        sayfa.reload(wait_until="load")
                        sayfa.wait_for_timeout(arg.bekle)
                        yol = os.path.join(klasor, f"{ad}{ek}.png")
                        sayfa.screenshot(path=yol, full_page=True)
                        dosyalar.append(yol)
                        kucukler[f"{gen}x{yuk}/{ad}{ek}"] = sayfa.evaluate(KUCUK_YAZI_JS)
                    ctx.close()
        finally:
            tarayici.close()

    print(f"{len(dosyalar)} ekran görüntüsü: {os.path.relpath(arg.cikti, KOK)}")
    toplam = sum(len(v) for v in kucukler.values())
    print(f"12 px altı görünür yazı: {toplam}")
    for anahtar, liste in kucukler.items():
        for k in liste[:10]:
            print(f"  {anahtar}: {k['px']} px · {k['etiket']} · {json.dumps(k['metin'], ensure_ascii=False)}")
    return 1 if toplam else 0


if __name__ == "__main__":
    sys.exit(main())
