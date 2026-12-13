import { BILESIK_ETIKET } from "../sabitler";

// Korelasyon olaylarının etiketi: "YANGIN TEYİTLİ", "FİZİKSEL SIZMA".
// Fiziksel sızma gece/mesai dışında oluştuysa (kural korelasyon_mesai_disi) ayrıca vurgulanır.
export default function BilesikEtiket({ olay }) {
  const ad = BILESIK_ETIKET[olay.sensor];
  if (!ad) return null;
  return (
    <>
      <span className="teyit-etiket">{ad}</span>
      {olay.kural === "korelasyon_mesai_disi" && (
        <span className="teyit-etiket mesai-disi-etiket">MESAİ DIŞI</span>
      )}
    </>
  );
}
