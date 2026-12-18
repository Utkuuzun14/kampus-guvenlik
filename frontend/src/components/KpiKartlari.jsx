import { SIBER_KATEGORI } from "../sabitler";
import { KpiSeridi } from "./KpiKart";
import { seviyeAnahtari, bugunBaslangicSn, kovalaraBol, sparkNoktalari, durumu } from "../hesaplar";

// Genel Bakış'ın büyük KPI kartları: aktif alarm, kritik, düğüm sağlığı, ağ durumu,
// imza bütünlüğü. Her kartta son 1 saatin küçük trend çizgisi (9 kova).

// olaylar: geniş liste (yeni → eski); acikAlarmlar: çözülmemiş olaylar; istatistik:
// /api/istatistik/mudahale; dugumOzet: { toplam, cevrimici, cevrimdisi[], veriYok[] };
// ag: /api/ag; butunluk: /api/butunluk listesi
export default function KpiKartlari({
  olaylar, simdiSn, acikAlarmlar, istatistik, dugumOzet, cevrimiciGecmis, ag, butunluk, yukleniyor,
}) {
  if (yukleniyor) return <KpiSeridi kartlar={[]} adet={5} yukleniyor />;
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

  return <KpiSeridi kartlar={kartlar} />;
}
