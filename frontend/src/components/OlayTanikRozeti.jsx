import { OLAY_TANIK_AD } from "../sabitler";

// Hareket ve fiziksel sızma olayında Ağ Tanıklığı kararı (olaylar.tanik)
const SINIF = { dogrulandi: "karar-dogrulandi", dogrulanmamis: "karar-hayalet", yok: "karar-yok" };

export default function OlayTanikRozeti({ olay }) {
  if (!olay?.tanik || !OLAY_TANIK_AD[olay.tanik]) return null;
  return (
    <span className={`olay-tanik ${SINIF[olay.tanik]}`}
      title="Ağ Tanıklığı: PIR hareketi Wi-Fi CSI hareket skoruyla karşılaştırıldı">
      {OLAY_TANIK_AD[olay.tanik]}
    </span>
  );
}
