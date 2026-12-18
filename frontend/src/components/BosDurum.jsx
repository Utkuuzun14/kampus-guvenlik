// Boş durum: liste/tablo boşken simge + kısa başlık + ne olacağını anlatan bir satır.
// ton: "iyi" (yeşil kalkan, ör. alarm yok) | "notr" (gri)
const IKON = {
  iyi: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="M9 12l2 2 4-4" /></>,
  notr: <><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></>,
};

export default function BosDurum({ baslik, alt, ton = "iyi", kucuk = false }) {
  return (
    <div className={`bos-durum ton-${ton}${kucuk ? " kucuk" : ""}`}>
      <svg aria-hidden="true" width="28" height="28" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {IKON[ton]}
      </svg>
      <span className="bos-baslik">{baslik}</span>
      {alt && <span className="bos-alt">{alt}</span>}
    </div>
  );
}
