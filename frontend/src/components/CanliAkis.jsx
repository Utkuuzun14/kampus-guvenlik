import { SENSOR_AD, SEVIYE_AD, SIBER_KATEGORI, BILESIK_ETIKET } from "../sabitler";
import { cumleDuzeni, saatBicim, seviyeAnahtari, acikMi } from "../hesaplar";
import AttackRozeti from "./AttackRozeti";
import OlayTanikRozeti from "./OlayTanikRozeti";
import DurumRozeti from "./DurumRozeti";
import BosDurum from "./BosDurum";
import { IskeletSatirlar } from "./Iskelet";

// Genel Bakış'ın canlı olay akışı: tür simgesi, önem rengi, ATT&CK rozeti.
// Yeni gelen satır yukarıdan kayarak girer (CSS; key=id olduğundan yalnızca yeni satır
// mount edilir). Başlık olay detayını açar.

const GOSTERILEN = 30;

const IKON = {
  alev: <path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1-2.1 0-5.5 3-7 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3a2.5 2.5 0 0 0 2.5 2.5z" />,
  duman: <><path d="M4 15h11a3 3 0 1 0-3-3" /><path d="M3 10h8a3 3 0 1 0-3-3" /><path d="M5 20h9a3 3 0 1 0-3-3" /></>,
  hareket: <><circle cx="13" cy="4" r="2" /><path d="M7 21l3-6 3 2v5M10 15l1-5 4 3 3-1M11 10L7 12v3" /></>,
  ag: <><rect x="9" y="2" width="6" height="6" rx="1" /><rect x="2" y="16" width="6" height="6" rx="1" /><rect x="16" y="16" width="6" height="6" rx="1" /><path d="M12 8v4M5 16v-4h14v4" /></>,
  sizma: <><path d="M3 21V5l9-3 9 3v16" /><path d="M9 21v-6h6v6" /><path d="M12 8v3" /></>,
  butunluk: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /><path d="M12 15v2" /></>,
  supheli: <><path d="M12 3l10 18H2z" /><path d="M12 10v5M12 18h.01" /></>,
  tanik: <><path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0" /><circle cx="12" cy="19" r="1.5" /><path d="M3 4l18 18" /></>,
  baglanti: <><path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0" /><path d="M12 20h.01" /></>,
  diger: <circle cx="12" cy="12" r="4" />,
};

function turu(o) {
  if (SIBER_KATEGORI[o.sensor]) return SIBER_KATEGORI[o.sensor];
  if (o.sensor === "alev" || o.sensor === "yangin_teyit") return "alev";
  if (o.sensor === "duman") return "duman";
  if (o.sensor === "hareket") return "hareket";
  if (o.sensor === "durum" || o.sensor === "sinyal") return "baglanti";
  return "diger";
}

const baslikYap = (mesaj) => cumleDuzeni(String(mesaj ?? "").replace(/\s*\([^)]*\)\s*$/, ""));

// olaylar: canlı liste (yeni → eski); konumlar: { dugum: konum adı }
export default function CanliAkis({ olaylar, konumlar, onDetay, yukleniyor }) {
  const son = olaylar.slice(0, GOSTERILEN);
  return (
    <section className="kart canli-akis" aria-label="Canlı olay akışı">
      <div className="canli-baslik">
        <span className="bolum-baslik">Canlı olay akışı</span>
        <span className="canli-isaret" aria-hidden="true"><span className="canli-nokta" />CANLI</span>
      </div>
      {yukleniyor ? (
        <IskeletSatirlar adet={7} etiket="Olaylar yükleniyor" />
      ) : son.length === 0 ? (
        <BosDurum baslik="Henüz olay yok" alt="Düğümlerden gelen olaylar burada anında görünür." />
      ) : (
        <ol className="canli-liste" aria-live="polite" aria-relevant="additions">
          {son.map((o) => {
            const seviye = seviyeAnahtari(o.seviye) ?? "bilinmeyen";
            const tur = turu(o);
            const konum = konumlar[o.dugum];
            return (
              <li key={o.id} className={`canli-satir sv-${seviye}`}>
                <span className={`canli-ikon tur-${tur}`} aria-hidden="true">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                    strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">{IKON[tur]}</svg>
                </span>
                <div className="canli-govde">
                  <div className="canli-ust">
                    <button type="button" className="canli-ad metin-btn" onClick={() => onDetay(o)}>
                      {BILESIK_ETIKET[o.sensor] ?? baslikYap(o.mesaj)}
                    </button>
                    <time className="kucuk-mono" dateTime={new Date(o.zaman * 1000).toISOString()}>
                      {saatBicim(o.zaman)}
                    </time>
                  </div>
                  <div className="canli-alt">
                    <span className={`rozet rozet-${seviye}`}>{SEVIYE_AD[seviye] ?? o.seviye}</span>
                    <span className="canli-yer">
                      {o.dugum}{konum ? ` · ${konum}` : ` · ${SENSOR_AD[o.sensor] ?? o.sensor}`}
                    </span>
                    <AttackRozeti olay={o} />
                    <OlayTanikRozeti olay={o} />
                    {acikMi(o) && <DurumRozeti olay={o} />}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
