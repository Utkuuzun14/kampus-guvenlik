import { useMemo } from "react";
import "../styles/ikiz.css";
import { sahneKur, DUGUM_IKIZ, GENISLIK, YUKSEKLIK } from "../kampusSahnesi";
import { TANIK_KARAR_AD } from "../sabitler";

// Kampüsün izometrik dijital ikizi + canlı katman (düğümler, MQTT hatları, saldırı izi).
// Geometri kampusSahnesi.js'te; açı ve alarmdaki bina değişmedikçe yeniden hesaplanmaz.
// dugumler: useDugumler() listesi; alarmdakiler: Set(dugum id); esik: MQ-2 eşiği
// yabanci: { mac } | null — ağa katılan bilinmeyen cihaz; saldiriHedefi: dugum id | null

const f = (n) => n.toFixed(1);

function durumBilgisi(d, alarmda) {
  if (alarmda) return { metin: "ALARM", sinif: "alarm" };
  if (d.veriYok) return { metin: "Veri yok", sinif: "bekliyor" };
  return d.cevrimici ? { metin: "Çevrimiçi", sinif: "ok" } : { metin: "Çevrimdışı", sinif: "kapali" };
}

function sensorler(d, esik) {
  const duman = d.duman?.deger ?? null;
  return [
    { kisa: "H", ad: "PIR hareket", deger: d.hareket?.deger ? "var" : d.hareket ? "yok" : "—", aktif: Boolean(d.hareket?.deger) },
    { kisa: "D", ad: `MQ-2 duman (eşik ${esik})`, deger: duman ?? "—", aktif: duman != null && duman > esik },
    { kisa: "A", ad: "Alev", deger: d.alev?.deger ? "var" : d.alev ? "yok" : "—", aktif: Boolean(d.alev?.deger) },
  ];
}

// taniklar: { dugum: Ağ Tanıklığı rozeti } (useTanik → tanikRozeti); "yok" gösterilmez
// secili: Bölge Detayı'nda seçili düğüm id'si (vurgulanır); Komuta Merkezi'nde verilmez
export default function KampusIkizi({ aci = "gd", dugumler, alarmdakiler, esik, yabanci, saldiriHedefi, onSec, taniklar, secili }) {
  // Alarmdaki binalar ("A", "AB" ...): Set her render'da yeni olduğundan metin anahtar kullanılır
  const binaAnahtari = [...new Set([...alarmdakiler].map((id) => DUGUM_IKIZ[id]?.bina).filter(Boolean))]
    .sort().join("");
  const sahne = useMemo(() => sahneKur(aci, new Set(binaAnahtari)), [aci, binaAnahtari]);

  const yerlesik = dugumler
    .map((d) => ({ d, yer: sahne.dugumYeri(d.id), alarmda: alarmdakiler.has(d.id) }))
    .filter((x) => x.yer);
  const { hub } = sahne;
  const hedef = yerlesik.find((x) => x.d.id === saldiriHedefi);
  const saldiri = yabanci && hedef
    ? `M${f(sahne.yabanci.x)} ${f(sahne.yabanci.y)}Q${f((sahne.yabanci.x + hedef.yer.x) / 2)} ${f(Math.min(sahne.yabanci.y, hedef.yer.y) - 90)} ${f(hedef.yer.x)} ${f(hedef.yer.y)}`
    : null;

  return (
    <div className="ikiz" style={{ aspectRatio: `${GENISLIK} / ${YUKSEKLIK}` }}>
      <svg className="ikiz-svg" viewBox={`0 0 ${GENISLIK} ${YUKSEKLIK}`} role="img"
        aria-label="Kampüsün izometrik dijital ikizi: ortada rotunda, iki yanda düz geçişle bağlı yonca biçimli A ve B kanatları, halı sahalar, spor kompleksi, otopark; yurt ve sanayi kampüs dışında">
        <defs>
          <radialGradient id="ikiz-hale"><stop offset="0" stopColor="var(--kritik)" stopOpacity=".5" /><stop offset="1" stopColor="var(--kritik)" stopOpacity="0" /></radialGradient>
          <radialGradient id="ikiz-agac" cx=".35" cy=".3"><stop offset="0" stopColor="#2f6b4c" /><stop offset="1" stopColor="#123524" /></radialGradient>
          <linearGradient id="ikiz-tarama" x1="0" x2="1"><stop offset="0" stopColor="var(--vurgu)" stopOpacity="0" /><stop offset="1" stopColor="var(--vurgu)" stopOpacity=".3" /></linearGradient>
        </defs>

        {sahne.zemin.map((z, i) => <polygon key={i} points={z.p} fill={z.dolgu} stroke={z.kenar} strokeWidth="1" />)}
        <path d={sahne.cizgiler} fill="none" stroke="rgba(232,238,248,.38)" strokeWidth="1.2" />
        <path d={sahne.sinir} fill="none" stroke="rgba(34,211,238,.45)" strokeWidth="2" strokeDasharray="6 10" />

        <g transform={`translate(${f(hub.x)} ${f(hub.yz)}) scale(1 ${hub.bas.toFixed(3)})`}>
          <g className="ikiz-radar"><path d="M0 0 L300 0 A300 300 0 0 0 212 -212 Z" fill="url(#ikiz-tarama)" /></g>
          <circle r="300" fill="none" stroke="rgba(34,211,238,.2)" strokeDasharray="2 8" />
          <circle r="180" fill="none" stroke="rgba(34,211,238,.14)" strokeDasharray="2 8" />
        </g>

        {sahne.nesneler.map((n, i) => n.agac ? (
          <g key={i}>
            <ellipse cx={n.x} cy={n.y} rx={n.gr} ry={n.gry} fill="rgba(0,0,0,.35)" />
            <circle cx={n.x} cy={n.ty} r={n.r} fill="url(#ikiz-agac)" />
          </g>
        ) : (
          <g key={i}>
            {n.yuzler.map((y, j) => <polygon key={j} points={y.p} fill={y.renk} stroke={y.renk} strokeWidth=".6" />)}
            {n.pencere && <path d={n.pencere} fill="none" stroke={n.pencereRenk} strokeWidth={n.pencereKalin} strokeDasharray={n.pencereDash} />}
            <polygon points={n.ust} fill={n.ustRenk} stroke={n.kenar} strokeWidth="1" />
            {n.cati && <path d={n.cati} fill="none" stroke="rgba(232,238,248,.22)" strokeWidth="1" />}
          </g>
        ))}

        {yerlesik.map(({ d, yer }) => (
          <path key={`h-${d.id}`} className={d.cevrimici ? "ikiz-akis" : "ikiz-akis sonuk"} fill="none"
            stroke="var(--vurgu)" strokeOpacity=".75" strokeWidth="2"
            d={`M${f(yer.x)} ${f(yer.y)}Q${f((yer.x + hub.x) / 2)} ${f(Math.min(yer.y, hub.y) - 50)} ${f(hub.x)} ${f(hub.y)}`} />
        ))}
        {saldiri && (
          <g>
            <path className="ikiz-saldiri" d={saldiri} fill="none" stroke="var(--kritik)" strokeWidth="2.5" />
            <circle cx={f(sahne.yabanci.x)} cy={f(sahne.yabanci.y)} r="10" fill="var(--zemin-0)" stroke="var(--kritik)" strokeWidth="2.5" />
            <path d={`M${f(sahne.yabanci.x)} ${f(sahne.yabanci.y)}m-4 -4l8 8m0 -8l-8 8`} stroke="var(--kritik)" strokeWidth="2" />
          </g>
        )}
        <circle cx={f(hub.x)} cy={f(hub.y)} r="13" fill="var(--zemin-0)" stroke="var(--vurgu)" strokeWidth="3" />
        <circle cx={f(hub.x)} cy={f(hub.y)} r="5" fill="var(--vurgu)" />
        {yerlesik.map(({ d, yer, alarmda }) => {
          const renk = alarmda ? "var(--kritik)" : d.cevrimici ? "var(--basarili)" : "var(--cevrimdisi-nokta)";
          return (
            <g key={`d-${d.id}`}>
              {alarmda && (
                <>
                  <circle cx={f(yer.x)} cy={f(yer.y)} r="48" fill="url(#ikiz-hale)" />
                  <circle className="ikiz-nabiz" cx={f(yer.x)} cy={f(yer.y)} r="8" fill="none" stroke="var(--kritik)" strokeWidth="2" />
                </>
              )}
              <line x1={f(yer.x)} y1={f(yer.y)} x2={f(yer.x)} y2={f(yer.yAlt)} stroke={renk} strokeOpacity=".6" strokeWidth="1.5" />
              <circle cx={f(yer.x)} cy={f(yer.y)} r="8" fill={renk} stroke="var(--zemin-0)" strokeWidth="3" />
            </g>
          );
        })}
      </svg>

      {sahne.etiketler.map((e) => (
        <span key={e.ad} className={`ikiz-etiket ton-${e.ton}`} style={{ left: e.sol, top: e.ust, transform: e.kay }}>
          {e.ad}
        </span>
      ))}

      {yerlesik.map(({ d, yer, alarmda }) => {
        const durum = durumBilgisi(d, alarmda);
        const sens = sensorler(d, esik);
        return (
          <button type="button" key={`k-${d.id}`}
            className={`ikiz-dugum ${durum.sinif}${secili === d.id ? " secili" : ""}`}
            aria-pressed={secili === undefined ? undefined : secili === d.id}
            style={{ left: yer.sol, top: yer.ust, transform: yer.kay }}
            onClick={() => onSec?.(d.id)}
            aria-label={`${d.id}, ${d.konum ?? ""}, ${durum.metin}. ${sens.map((s) => `${s.ad}: ${s.deger}`).join(", ")}`}>
            <span className="ikiz-dugum-ad">{d.id}</span>
            <span className="ikiz-dugum-durum">{durum.metin}</span>
            {taniklar?.[d.id] && taniklar[d.id] !== "yok" && (
              <span className={`ikiz-tanik karar-${taniklar[d.id]}`} title="Ağ tanığı">
                Tanık · {TANIK_KARAR_AD[taniklar[d.id]]}
              </span>
            )}
            <span className="ikiz-sensorler" aria-hidden="true">
              {sens.map((s) => (
                <span key={s.kisa} className={s.aktif ? "ikiz-sensor aktif" : "ikiz-sensor"} title={`${s.ad}: ${s.deger}`}>{s.kisa}</span>
              ))}
            </span>
          </button>
        );
      })}

      {saldiri && (
        <span className="ikiz-yabanci" style={{ left: sahne.yabanci.sol, top: sahne.yabanci.ust, transform: sahne.yabanci.kay }}>
          Bilinmeyen cihaz · {yabanci.mac}
        </span>
      )}
    </div>
  );
}
