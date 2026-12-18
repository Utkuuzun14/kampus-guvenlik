import BosDurum from "./BosDurum";

const HAFTA_SN = 7 * 86400;

// Son 7 günün olaylarını bir anahtara göre (düğüm, sensör) sayan yatay çubuk listesi.
// Seviye dağılımıyla aynı görünüm; en çok olan üstte, en fazla `en` satır.
export default function DagilimKarti({ baslik, alt, olaylar, simdiSn, anahtar, ad = (k) => k,
  renk = "var(--vurgu)", en = 6 }) {
  const sayilar = {};
  for (const o of olaylar) {
    if (simdiSn - o.zaman > HAFTA_SN) continue;
    const k = anahtar(o);
    if (k != null) sayilar[k] = (sayilar[k] ?? 0) + 1;
  }
  const satirlar = Object.entries(sayilar).sort((a, b) => b[1] - a[1]).slice(0, en);
  const enCok = Math.max(1, ...satirlar.map(([, n]) => n));

  return (
    <div className="kart panel-kart" aria-label={baslik}>
      <div className="baslik-grup">
        <span className="bolum-baslik">{baslik}</span>
        <span className="bolum-alt">{alt}</span>
      </div>
      {satirlar.length === 0 ? (
        <BosDurum ton="notr" baslik="Son 7 günde olay yok" kucuk />
      ) : satirlar.map(([k, n]) => (
        <div key={k} className="dagilim-satir">
          <div className="dagilim-ust">
            <span>{ad(k)}</span>
            <span className="mono">{n}</span>
          </div>
          <div className="dagilim-ray">
            <div className="dagilim-bar"
              style={{ background: renk, width: `${Math.max(3, Math.round((n / enCok) * 100))}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}
