import { SIBER_KATEGORI } from "../sabitler";
import SayiGecis from "./SayiGecis";
import { Iskelet } from "./Iskelet";
import { seviyeAnahtari, bugunBaslangicSn, kovalaraBol, sparkNoktalari, durumu } from "../hesaplar";

// Genel Bakış'ın büyük KPI kartları: aktif alarm, kritik, düğüm sağlığı, ağ durumu,
// imza bütünlüğü. Her kartta son 1 saatin küçük trend çizgisi (9 kova).
// ton: kartın anlam rengi (CSS değişkeni adı, "--" olmadan); vurgulu: ışımalı kenar.

function Kart({ etiket, deger, birim, alt, ton, noktalar, vurgulu, trendEtiket }) {
  return (
    <article className={vurgulu ? "kart kpi vurgulu" : "kart kpi"} style={{ "--renk": `var(--${ton})` }}
      aria-label={`${etiket}: ${deger}${birim ? ` ${birim}` : ""}. ${alt}`}>
      <span className="kpi-etiket">{etiket}</span>
      <div className="kpi-orta">
        <span className={typeof deger === "string" ? "kpi-deger metin" : "kpi-deger"} aria-hidden="true">
          <SayiGecis deger={deger} />{birim && <span className="kpi-birim">{birim}</span>}
        </span>
        <svg aria-hidden="true" className="kpi-trend" viewBox="0 0 96 34" preserveAspectRatio="none">
          <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"
            strokeLinecap="round" vectorEffect="non-scaling-stroke" points={noktalar} />
        </svg>
      </div>
      <span className="kpi-alt" aria-hidden="true">{alt}</span>
      <span className="kpi-trend-etiket" aria-hidden="true">{trendEtiket}</span>
    </article>
  );
}

// olaylar: geniş liste (yeni → eski); acikAlarmlar: çözülmemiş olaylar; istatistik:
// /api/istatistik/mudahale; dugumOzet: { toplam, cevrimici, cevrimdisi[], veriYok[] };
// ag: /api/ag; butunluk: /api/butunluk listesi
export default function KpiKartlari({
  olaylar, simdiSn, acikAlarmlar, istatistik, dugumOzet, cevrimiciGecmis, ag, butunluk, yukleniyor,
}) {
  if (yukleniyor) {
    return (
      <section className="kpi-izgara" role="status" aria-label="Göstergeler yükleniyor">
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="kart kpi iskelet-kpi" aria-hidden="true">
            <Iskelet genislik="45%" yukseklik={13} />
            <Iskelet genislik="38%" yukseklik={40} />
            <Iskelet genislik="70%" yukseklik={13} />
          </div>
        ))}
      </section>
    );
  }
  const seviyeli = (s) => (o) => seviyeAnahtari(o.seviye) === s;
  const kategorili = (k) => (o) => SIBER_KATEGORI[o.sensor] === k;
  const spark = (filtre, kaynak = olaylar) => sparkNoktalari(kovalaraBol(kaynak, simdiSn, { filtre }));
  const bugun = bugunBaslangicSn(new Date(simdiSn * 1000));

  const acik = istatistik?.acik_sayisi ?? acikAlarmlar.length;
  const gorulmemis = acikAlarmlar.filter((o) => durumu(o) === "yeni").length;
  const kritikAcik = acikAlarmlar.filter(seviyeli("kritik")).length;
  const kritikBugun = olaylar.filter((o) => o.zaman >= bugun && seviyeli("kritik")(o)).length;

  const cevrimdisi = [...dugumOzet.cevrimdisi, ...dugumOzet.veriYok];
  const aktifSeri = [...Array(Math.max(0, 9 - cevrimiciGecmis.length)).fill(cevrimiciGecmis[0] ?? 0),
    ...cevrimiciGecmis];

  const sensor = ag?.sensor;
  const agDinliyor = Boolean(sensor?.cevrimici);
  const bilinmeyen = ag?.bilinmeyen ?? 0;

  const liste = butunluk ?? [];
  const ret = liste.reduce((t, d) => t + d.imza_yok + d.imza_gecersiz + d.tekrar_oynatma, 0);
  const imzali = liste.reduce((t, d) => t + d.imzali, 0);
  const zorunlu = liste.filter((d) => d.imza_zorunlu).length;

  const kartlar = [
    {
      etiket: "Aktif alarm",
      deger: acik,
      alt: acik === 0 ? "Çözülmemiş alarm yok" : `${gorulmemis} görülmeyi bekliyor`,
      ton: acik > 0 ? "durum-uyari" : "basarili",
      noktalar: spark(() => true, acikAlarmlar),
      trendEtiket: "son 1 sa",
    },
    {
      etiket: "Kritik",
      deger: kritikAcik,
      alt: kritikAcik ? `Açık kritik alarm · bugün ${kritikBugun} yeni` : `Bugün ${kritikBugun} kritik olay`,
      ton: kritikAcik > 0 ? "kritik" : "basarili",
      noktalar: spark(seviyeli("kritik")),
      vurgulu: kritikAcik > 0,
      trendEtiket: "son 1 sa",
    },
    {
      etiket: "Düğüm sağlığı",
      deger: dugumOzet.cevrimici,
      birim: `/${dugumOzet.toplam}`,
      alt: dugumOzet.toplam === 0 ? "Düğüm bilgisi yok"
        : cevrimdisi.length ? `${cevrimdisi.join(", ")} erişilemiyor` : "Tümü çevrimiçi",
      ton: dugumOzet.toplam > 0 && cevrimdisi.length === 0 ? "basarili" : "yuksek",
      noktalar: sparkNoktalari(aktifSeri, { max: dugumOzet.toplam }),
      trendEtiket: "çevrimiçi",
    },
    {
      etiket: "Ağ durumu",
      deger: !sensor?.son_gorulme ? "Veri yok" : agDinliyor ? "Dinliyor" : "Kapalı",
      alt: `${ag?.bilinen ?? 0} bilinen · ${bilinmeyen} bilinmeyen cihaz`,
      ton: !agDinliyor ? "cevrimdisi" : bilinmeyen > 0 ? "kritik" : "sf-ag",
      noktalar: spark(kategorili("ag")),
      vurgulu: agDinliyor && bilinmeyen > 0,
      trendEtiket: "ağ olayı",
    },
    {
      etiket: "İmza bütünlüğü",
      deger: liste.length === 0 ? "—" : ret === 0 ? "Temiz" : ret,
      birim: ret > 0 ? "ret" : null,
      alt: liste.length === 0 ? "Henüz mesaj yok"
        : `${imzali.toLocaleString("tr-TR")} imzalı · ${zorunlu}/${liste.length} düğümde zorunlu`,
      ton: ret > 0 ? "kritik" : "sf-imza",
      noktalar: spark(kategorili("butunluk")),
      vurgulu: ret > 0,
      trendEtiket: "ret",
    },
  ];

  return (
    <section className="kpi-izgara" aria-label="Temel göstergeler">
      {kartlar.map((k) => <Kart key={k.etiket} {...k} />)}
    </section>
  );
}
