import { SEVIYE_RENK, SENSOR_AD, YANGIN_TEYIT, FIZIKSEL_SIZMA, BILESIK_ETIKET } from "../sabitler";
import { akistaMi, cumleDuzeni, saatBicim, seviyeAnahtari } from "../hesaplar";
import DurumRozeti from "./DurumRozeti";
import DurumIlerlet from "./DurumIlerlet";
import KuralRozeti from "./KuralRozeti";
import AttackRozeti from "./AttackRozeti";
import OlayTanikRozeti from "./OlayTanikRozeti";
import BilesikEtiket from "./BilesikEtiket";
import BosDurum from "./BosDurum";

// "Duman/gaz eşiği aşıldı (deger=2140)" → "Duman/gaz eşiği aşıldı"
const baslikYap = (mesaj) => cumleDuzeni(String(mesaj ?? "").replace(/\s*\([^)]*\)\s*$/, ""));

const detayYap = (o, konumlar) => {
  if (o.sensor === "duman") return `${o.dugum} · ${o.deger}`;
  if (o.sensor === YANGIN_TEYIT) return `${o.dugum} · duman ${o.deger ?? "?"} + alev`;
  if (o.sensor === FIZIKSEL_SIZMA) return `${o.dugum} · hareket + yeni cihaz`;
  if (o.sensor === "sizma_supheli") return `${o.dugum} · tanık uyuşmazlığı + yeni cihaz`;
  const konum = konumlar[o.dugum];
  return `${o.dugum} · ${konum ?? SENSOR_AD[o.sensor] ?? o.sensor}`;
};

const GOSTERILEN = 20;

// Son olaylar, zaman çizelgesi biçiminde (olaylar yeni → eski).
// Liste kartın içinde dikey kayar. konumlar: { dugum: konum adı } (/api/dugumler)
// Orta+ olaylarda durum rozeti ve sıradaki adımın butonu; başlık detayı açar.
export default function OlayAkisi({ olaylar, konumlar, onGuncellendi, onDetay }) {
  const son = olaylar.slice(0, GOSTERILEN);

  return (
    <div className="kart panel-kart akis-kart">
      <span className="bolum-baslik">Son olaylar</span>
      <div className="akis-liste">
        {son.length === 0 && <BosDurum baslik="Henüz olay yok" alt="Yeni olaylar burada görünür." kucuk />}
        {son.map((o, i) => {
          const renk = SEVIYE_RENK[seviyeAnahtari(o.seviye)] ?? "var(--bilinmeyen)";
          const teyit = Boolean(BILESIK_ETIKET[o.sensor]);
          return (
            <div key={o.id ?? i} className={teyit ? "akis-satir akis-teyit" : "akis-satir"}>
              <div className="akis-ray">
                <span className="akis-nokta" style={{ "--renk": renk }} />
                {i < son.length - 1 && <span className="akis-cizgi" />}
              </div>
              <div className="akis-icerik">
                <div className="akis-ust">
                  <button type="button" className="akis-ad metin-btn" onClick={() => onDetay(o)}>
                    {baslikYap(o.mesaj)}
                  </button>
                  <span className="kucuk-mono">{saatBicim(o.zaman)}</span>
                </div>
                <div className="akis-alt">
                  <BilesikEtiket olay={o} />
                  <span className="bolum-alt">{detayYap(o, konumlar)}</span>
                  <KuralRozeti kural={o.kural} />
                  <AttackRozeti olay={o} />
                  <OlayTanikRozeti olay={o} />
                </div>
                {akistaMi(o) && (
                  <div className="akis-durum">
                    <DurumRozeti olay={o} />
                    <DurumIlerlet olay={o} onGuncellendi={onGuncellendi} />
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
