import { SENSOR_AD, YANGIN_TEYIT, FIZIKSEL_SIZMA, SIZMA_SUPHELI, BILESIK_ETIKET } from "../sabitler";
import { cumleDuzeni, durumu, saatBicim, seviyeAnahtari } from "../hesaplar";
import DurumRozeti from "./DurumRozeti";
import DurumIlerlet from "./DurumIlerlet";

// Çözülmemiş en ağır kritik/yüksek olay için alarm bandı; olay çözülünce kaybolur.
// Renk önem derecesinden gelir (onem-kritik / onem-yuksek); kritikte bant nabız atar
// (azaltılmış harekette kapalı). Görüldü/Çöz butonları büyük dokunma hedefidir.
// adet: bant kapsamındaki açık alarm sayısı. konumlar: { dugum: konum adı } (/api/dugumler)
export default function AlarmBandi({ olay, adet, konumlar, onGuncellendi, onDetay }) {
  const konum = konumlar[olay.dugum];
  const kritik = seviyeAnahtari(olay.seviye) === "kritik";
  // Bileşik (korelasyon) olaylar: yangın teyidi ve fiziksel sızma
  const teyit = Boolean(BILESIK_ETIKET[olay.sensor]);
  const mesaiDisi = olay.kural === "korelasyon_mesai_disi" ? " · MESAİ DIŞI" : "";
  const etiket = teyit ? `${BILESIK_ETIKET[olay.sensor]}${mesaiDisi}`
    : `${kritik ? "KRİTİK" : "YÜKSEK"} ALARM`;
  const deger = olay.sensor === YANGIN_TEYIT ? `duman ${olay.deger ?? "?"} + alev`
    : olay.sensor === FIZIKSEL_SIZMA ? "hareket + ağda yeni cihaz"
    : olay.sensor === SIZMA_SUPHELI ? "PIR–RF uyuşmazlığı + ağda yeni cihaz (kesin teşhis değil)"
    : `değer ${olay.deger}`;

  return (
    <div role="alert" className={`alarm-bandi onem-${kritik ? "kritik" : "yuksek"}${teyit ? " alarm-teyit" : ""}`}>
      <div className="tarama" />
      <div className="alarm-ikon">
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
          stroke="var(--metin-ters)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.07-2.14 0-5.5 3-7 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.15.43-2.29 1-3a2.5 2.5 0 0 0 2.5 2.5z" />
        </svg>
      </div>
      <div className="alarm-metin">
        <div className="alarm-ust">
          <span className={durumu(olay) === "yeni" ? "alarm-etiket yanip" : "alarm-etiket"}>
            ● {etiket}
          </span>
          <span className="alarm-saat">{saatBicim(olay.zaman)}</span>
          {durumu(olay) !== "yeni" && <DurumRozeti olay={olay} />}
          {adet > 1 && <span className="alarm-saat">+{adet - 1} açık alarm</span>}
        </div>
        <button type="button" className="alarm-baslik metin-btn" onClick={() => onDetay(olay)}>
          {cumleDuzeni(olay.mesaj)}
          {konum && ` — ${konum}`}
        </button>
        <div className="alarm-detay">
          {olay.dugum} · {SENSOR_AD[olay.sensor] ?? olay.sensor} · {deger}
          {teyit && olay.iliskili?.length > 0 && ` · ${olay.iliskili.map((i) => `#${i}`).join(" + ")}`}
          {olay.attack && ` · ATT&CK ${olay.attack}`}
        </div>
      </div>
      <DurumIlerlet olay={olay} onGuncellendi={onGuncellendi} anaSinif="alarm-onay" />
    </div>
  );
}
