import SayiGecis from "./SayiGecis";
import { Iskelet } from "./Iskelet";

// Büyük KPI kartı ve kart şeridi; Genel Bakış ile diğer sayfaların üst şeridi aynı görünür.
// ton: kartın anlam rengi (CSS değişkeni adı, "--" olmadan); vurgulu: ışımalı kenar;
// noktalar: sparkNoktalari() çıktısı (yoksa trend çizgisi çizilmez).
export function KpiKart({ etiket, deger, birim, alt, ton = "vurgu", noktalar, vurgulu, trendEtiket }) {
  return (
    <article className={vurgulu ? "kart kpi vurgulu" : "kart kpi"} style={{ "--renk": `var(--${ton})` }}
      aria-label={`${etiket}: ${deger}${birim ? ` ${birim}` : ""}. ${alt}`}>
      <span className="kpi-etiket">{etiket}</span>
      <div className="kpi-orta">
        <span className={typeof deger === "string" ? "kpi-deger metin" : "kpi-deger"} aria-hidden="true">
          <SayiGecis deger={deger} />{birim && <span className="kpi-birim">{birim}</span>}
        </span>
        {noktalar && (
          <svg aria-hidden="true" className="kpi-trend" viewBox="0 0 96 34" preserveAspectRatio="none">
            <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"
              strokeLinecap="round" vectorEffect="non-scaling-stroke" points={noktalar} />
          </svg>
        )}
      </div>
      <span className="kpi-alt" aria-hidden="true">{alt}</span>
      {trendEtiket && <span className="kpi-trend-etiket" aria-hidden="true">{trendEtiket}</span>}
    </article>
  );
}

// kartlar: KpiKart özellikleri dizisi; yükleniyorken aynı sayıda iskelet gösterilir
export function KpiSeridi({ kartlar, yukleniyor, etiket = "Temel göstergeler", adet }) {
  const sutun = adet ?? kartlar.length;
  if (yukleniyor) {
    return (
      <section className="kpi-izgara" style={{ "--sutun": sutun }} role="status"
        aria-label={`${etiket} yükleniyor`}>
        {Array.from({ length: sutun }, (_, i) => (
          <div key={i} className="kart kpi iskelet-kpi" aria-hidden="true">
            <Iskelet genislik="45%" yukseklik={13} />
            <Iskelet genislik="38%" yukseklik={40} />
            <Iskelet genislik="70%" yukseklik={13} />
          </div>
        ))}
      </section>
    );
  }
  return (
    <section className="kpi-izgara" style={{ "--sutun": sutun }} aria-label={etiket}>
      {kartlar.map((k) => <KpiKart key={k.etiket} {...k} />)}
    </section>
  );
}
