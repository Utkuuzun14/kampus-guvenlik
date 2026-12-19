import { SINYAL_ZAYIF_DBM, YENIDEN_BASLATMA_AD } from "../sabitler";
import { calismaSuresi, saatBicim, sinyalSeviyesi, sureBicim } from "../hesaplar";

const GENISLIK = 240;
const YUKSEKLIK = 56;
const UST_DBM = -30;
const ALT_DBM = -100;
// Sağlık mesajı 30 sn'de bir gelir; bundan uzun boşlukta düğüm kopuktu, çizgi bölünür
const BOSLUK_SN = 90;

const yKonum = (dbm) => {
  const oran = (UST_DBM - Math.min(UST_DBM, Math.max(ALT_DBM, dbm))) / (UST_DBM - ALT_DBM);
  return 4 + oran * (YUKSEKLIK - 8);
};

function SinyalCubuklari({ rssi, soluk }) {
  const { cubuk, ad } = sinyalSeviyesi(rssi);
  const zayif = rssi != null && rssi < SINYAL_ZAYIF_DBM;
  const renk = soluk ? "var(--cevrimdisi-nokta)"
    : zayif ? "var(--kritik)" : cubuk <= 2 ? "var(--durum-uyari)" : "var(--basarili)";
  return (
    <svg className="sinyal-cubuk" role="img" width="26" height="20" viewBox="0 0 26 20"
      aria-label={`Sinyal: ${ad}${rssi != null ? `, ${rssi} dBm` : ""}`}>
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} x={i * 7} y={14 - i * 4.5} width="5" height={6 + i * 4.5} rx="1.5"
          fill={i < cubuk ? renk : "var(--kenar-3)"} />
      ))}
    </svg>
  );
}

// Son 1 saatin sinyal geçmişi (daha eskisi çizilmez, yoksa grafik uzun boşluğa ezilir);
// kesik çizgi zayıf sinyal eşiği
const GRAFIK_SN = 3600;

function SinyalGrafigi({ veri, dugum, simdiSn }) {
  const noktalar = veri.filter((o) => o.rssi != null && simdiSn - o.zaman <= GRAFIK_SN);
  if (noktalar.length < 2) {
    return (
      <div className="sinyal-grafik bos">
        {noktalar.length ? "Sinyal geçmişi birikiyor" : "Sinyal geçmişi yok"}
      </div>
    );
  }
  const ilk = noktalar[0].zaman;
  const sure = Math.max(1, noktalar[noktalar.length - 1].zaman - ilk);
  const parcalar = [];
  noktalar.forEach((o, i) => {
    if (i === 0 || o.zaman - noktalar[i - 1].zaman > BOSLUK_SN) parcalar.push([]);
    const x = 2 + ((o.zaman - ilk) / sure) * (GENISLIK - 4);
    parcalar[parcalar.length - 1].push(`${x.toFixed(1)},${yKonum(o.rssi).toFixed(1)}`);
  });
  const degerler = noktalar.map((o) => o.rssi);
  const esikY = yKonum(SINYAL_ZAYIF_DBM);
  return (
    <div className="sinyal-grafik">
      <svg role="img" viewBox={`0 0 ${GENISLIK} ${YUKSEKLIK}`} preserveAspectRatio="none"
        aria-label={`${dugum} sinyal geçmişi: en düşük ${Math.min(...degerler)}, en yüksek ${Math.max(...degerler)} dBm`}>
        <line x1="0" x2={GENISLIK} y1={esikY} y2={esikY} stroke="var(--kritik)"
          strokeOpacity="0.5" strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />
        {parcalar.map((p) => (
          <polyline key={p[0]} points={p.length > 1 ? p.join(" ") : `${p[0]} ${p[0]}`} fill="none"
            stroke="var(--vurgu)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
            vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      <div className="sinyal-olcek mono">
        <span>{saatBicim(ilk)}</span>
        <span>{Math.min(...degerler)} / {Math.max(...degerler)} dBm</span>
        <span>{saatBicim(noktalar[noktalar.length - 1].zaman)}</span>
      </div>
    </div>
  );
}

function Deger({ etiket, children, vurgu }) {
  return (
    <div className="saglik-deger">
      <dt>{etiket}</dt>
      <dd className={vurgu ? "mono vurgulu" : "mono"}>{children}</dd>
    </div>
  );
}

export function SaglikKarti({ veri, gecmis, cevrimici, konum, simdiSn }) {
  const { dugum, son } = veri;
  const gecen = veri.son_gorulme == null ? null : Math.max(0, simdiSn - veri.son_gorulme);
  const durumAd = veri.son_gorulme == null ? "Veri yok" : cevrimici ? "Çevrimiçi" : "Çevrimdışı";
  return (
    <article className={cevrimici ? "kart saglik-kart" : "kart saglik-kart kopuk"}
      aria-label={`${dugum} cihaz sağlığı`}>
      <div className="saglik-ust">
        <div className="baslik-grup">
          <span className="bolum-baslik">{dugum}</span>
          <span className="bolum-alt">{konum ?? "Konum tanımsız"}</span>
        </div>
        <span className={cevrimici ? "saglik-durum acik" : "saglik-durum"}>{durumAd}</span>
      </div>

      <div className="saglik-sinyal">
        <SinyalCubuklari rssi={son?.rssi} soluk={!cevrimici} />
        <span className="saglik-dbm mono">{son?.rssi ?? "—"}<small> dBm</small></span>
        <span className="saglik-sinyal-ad">
          {son?.rssi == null ? "Sinyal bilgisi yok"
            : `${sinyalSeviyesi(son.rssi).ad}${cevrimici ? "" : " (son bilinen)"}`}
        </span>
      </div>
      <SinyalGrafigi veri={gecmis} dugum={dugum} simdiSn={simdiSn} />

      <dl className="saglik-degerler">
        <Deger etiket="Çalışma süresi">{calismaSuresi(son?.uptime)}</Deger>
        <Deger etiket="Son görülme">{gecen == null ? "—" : `${calismaSuresi(gecen)} önce`}</Deger>
        <Deger etiket="Kopma (24 sa)" vurgu={veri.kopma_24s > 0}>{veri.kopma_24s}</Deger>
        <Deger etiket="Mesaj hızı">{veri.dakikadaki_mesaj} / dk</Deger>
        <Deger etiket="Boş bellek">
          {son?.bos_bellek == null ? "—" : `${Math.round(son.bos_bellek / 1024)} KB`}
        </Deger>
        <Deger etiket="Firmware">{son?.surum ?? "—"}</Deger>
        <Deger etiket="IP adresi">{son?.ip ?? "—"}</Deger>
        <Deger etiket="Son başlatma">
          {son?.yeniden_baslatma
            ? YENIDEN_BASLATMA_AD[son.yeniden_baslatma] ?? son.yeniden_baslatma : "—"}
        </Deger>
      </dl>
      {son?.zaman != null && (
        <span className="saglik-alt">
          Sağlık mesajı {sureBicim(Math.max(0, simdiSn - son.zaman))} önce
        </span>
      )}
    </article>
  );
}

// saglik: /api/cihaz-sagligi; çevrimiçi bilgisi panelin kalanıyla aynı kaynaktan (dugumler)
export default function CihazSagligi({ saglik, gecmis, dugumler, simdiSn }) {
  const bilinen = Object.fromEntries(dugumler.map((d) => [d.id, d]));
  return (
    <section id="cihaz-sagligi" className="saglik-bolum" aria-label="Cihaz sağlığı">
      <div className="baslik-grup">
        <span className="bolum-baslik">Düğümler</span>
        <span className="bolum-alt">
          30 sn'de bir gelen sağlık mesajı · grafik son 1 saat, kesik çizgi {SINYAL_ZAYIF_DBM} dBm
        </span>
      </div>
      {saglik.length === 0 ? (
        <div className="kart saglik-bos">Henüz cihaz bilgisi yok</div>
      ) : (
        <div className="saglik-izgara">
          {saglik.map((v) => (
            <SaglikKarti key={v.dugum} veri={v} gecmis={gecmis[v.dugum] ?? []}
              cevrimici={bilinen[v.dugum]?.cevrimici ?? false}
              konum={bilinen[v.dugum]?.konum ?? v.konum} simdiSn={simdiSn} />
          ))}
        </div>
      )}
    </section>
  );
}
