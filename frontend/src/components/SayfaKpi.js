import { SIBER_KATEGORI, SINYAL_ZAYIF_DBM } from "../sabitler";
import { seviyeAnahtari, bugunBaslangicSn, kovalaraBol, sparkNoktalari, durumu, acikMi,
  sinyalSeviyesi } from "../hesaplar";

// Kampüs, Siber-Fiziksel, Olaylar ve Cihazlar sayfalarının üst KPI şeritleri.
// Hepsi panelde zaten olan veriden hesaplanır; yeni istek yapılmaz.

const spark = (olaylar, simdiSn, filtre) => sparkNoktalari(kovalaraBol(olaylar, simdiSn, { filtre }));

// sonDuman: seçili düğümün son ölçümü ({ deger, zaman }) ya da null
export function kampusKartlari({ dugumOzet, alarmdakiler, gosterilenDugum, sonDuman: sonOlcum, esik,
  olaylar, simdiSn, cevrimiciGecmis }) {
  const sonDuman = sonOlcum?.deger ?? null;
  const cevrimdisi = [...dugumOzet.cevrimdisi, ...dugumOzet.veriYok];
  const aktifSeri = [...Array(Math.max(0, 9 - cevrimiciGecmis.length)).fill(cevrimiciGecmis[0] ?? 0),
    ...cevrimiciGecmis];
  const sonSaat = olaylar.filter((o) => simdiSn - o.zaman < 3600);
  const hareket = sonSaat.filter((o) => o.sensor === "hareket").length;
  const asti = sonDuman != null && sonDuman >= esik;
  return [
    {
      etiket: "Düğümler",
      deger: dugumOzet.cevrimici,
      birim: `/${dugumOzet.toplam}`,
      alt: cevrimdisi.length ? `${cevrimdisi.join(", ")} erişilemiyor` : "Tümü çevrimiçi",
      ton: dugumOzet.toplam > 0 && cevrimdisi.length === 0 ? "basarili" : "yuksek",
      noktalar: sparkNoktalari(aktifSeri, { max: dugumOzet.toplam }),
      trendEtiket: "çevrimiçi",
    },
    {
      etiket: "Alarmdaki bölge",
      deger: alarmdakiler.size,
      alt: alarmdakiler.size ? [...alarmdakiler].join(", ") : "Son 5 dk'da kritik alarm yok",
      ton: alarmdakiler.size ? "kritik" : "basarili",
      vurgulu: alarmdakiler.size > 0,
    },
    {
      etiket: "Duman",
      deger: sonDuman ?? "—",
      alt: gosterilenDugum ? `${gosterilenDugum} · eşik ${esik}${asti ? " aşıldı" : ""}` : "Düğüm seçilmedi",
      ton: sonDuman == null ? "cevrimdisi" : asti ? "yuksek" : "vurgu",
      vurgulu: asti,
      noktalar: spark(olaylar, simdiSn, (o) => o.sensor === "duman"),
      trendEtiket: "duman olayı",
    },
    {
      etiket: "Hareket",
      deger: hareket,
      alt: `Son 1 saat · toplam ${sonSaat.length} olay`,
      ton: "bilgi",
      noktalar: spark(olaylar, simdiSn, (o) => o.sensor === "hareket"),
      trendEtiket: "son 1 sa",
    },
  ];
}

export function siberKartlari({ olaylar, butunluk, ag, simdiSn }) {
  const ilgili = olaylar.filter((o) => SIBER_KATEGORI[o.sensor]);
  const kategori = (k) => (o) => SIBER_KATEGORI[o.sensor] === k;
  const liste = butunluk ?? [];
  const ret = liste.reduce((t, d) => t + d.imza_yok + d.imza_gecersiz + d.tekrar_oynatma, 0);
  const imzali = liste.reduce((t, d) => t + d.imzali, 0);
  const acik = ilgili.filter(acikMi).length;
  const bilinmeyen = ag?.bilinmeyen ?? 0;
  const dinliyor = Boolean(ag?.sensor?.cevrimici);
  const sizma = ilgili.filter(kategori("sizma"));
  return [
    {
      etiket: "İmzalı mesaj",
      deger: imzali,
      alt: liste.length ? `${liste.length} düğüm · HMAC-SHA256 + sayaç` : "Henüz mesaj yok",
      ton: "sf-imza",
    },
    {
      etiket: "Reddedilen",
      deger: ret,
      alt: ret ? "İmzasız, yanlış imzalı ya da tekrar" : "Tüm mesajlar denetimden geçti",
      ton: ret ? "kritik" : "basarili",
      vurgulu: ret > 0,
      noktalar: spark(olaylar, simdiSn, kategori("butunluk")),
      trendEtiket: "ret olayı",
    },
    {
      etiket: "Fiziksel sızma",
      deger: sizma.length,
      alt: sizma.length ? `Açık siber alarm: ${acik}` : "Hareket + yeni cihaz eşleşmesi yok",
      ton: sizma.length ? "sf-sizma" : "basarili",
      vurgulu: sizma.some(acikMi),
      noktalar: spark(olaylar, simdiSn, kategori("sizma")),
      trendEtiket: "son 1 sa",
    },
    {
      etiket: "Bilinmeyen cihaz",
      deger: !ag?.sensor?.son_gorulme ? "Veri yok" : bilinmeyen,
      alt: `${ag?.bilinen ?? 0} bilinen · nöbetçi ${dinliyor ? "dinliyor" : "kapalı"}`,
      ton: !dinliyor ? "cevrimdisi" : bilinmeyen ? "kritik" : "sf-ag",
      vurgulu: dinliyor && bilinmeyen > 0,
      noktalar: spark(olaylar, simdiSn, kategori("ag")),
      trendEtiket: "ağ olayı",
    },
  ];
}

export function olayKartlari({ olaylar, acikAlarmlar, simdiSn }) {
  const bugun = bugunBaslangicSn(new Date(simdiSn * 1000));
  const bugunku = olaylar.filter((o) => o.zaman >= bugun);
  const ciddi = (o) => ["kritik", "yuksek"].includes(seviyeAnahtari(o.seviye));
  const gorulmemis = acikAlarmlar.filter((o) => durumu(o) === "yeni").length;
  const ciddiBugun = bugunku.filter(ciddi).length;
  return [
    {
      etiket: "Bugün",
      deger: bugunku.length,
      alt: "Gece yarısından beri · tüm düğümler",
      ton: "vurgu",
      noktalar: spark(olaylar, simdiSn, () => true),
      trendEtiket: "son 1 sa",
    },
    {
      etiket: "Açık alarm",
      deger: acikAlarmlar.length,
      alt: acikAlarmlar.length ? "Henüz çözülmedi" : "Çözülmemiş alarm yok",
      ton: acikAlarmlar.length ? "durum-uyari" : "basarili",
    },
    {
      etiket: "Görülmedi",
      deger: gorulmemis,
      alt: gorulmemis ? "Operatör yanıtı bekliyor" : "Bekleyen alarm yok",
      ton: gorulmemis ? "kritik" : "basarili",
      vurgulu: gorulmemis > 0,
    },
    {
      etiket: "Kritik + yüksek",
      deger: ciddiBugun,
      alt: "Bugün",
      ton: ciddiBugun ? "yuksek" : "basarili",
      noktalar: spark(olaylar, simdiSn, ciddi),
      trendEtiket: "son 1 sa",
    },
  ];
}

export function cihazKartlari({ saglik, dugumOzet, cevrimiciGecmis }) {
  const rssiler = saglik.map((v) => v.son?.rssi).filter((r) => r != null);
  const ort = rssiler.length ? Math.round(rssiler.reduce((t, r) => t + r, 0) / rssiler.length) : null;
  const enZayif = saglik.filter((v) => v.son?.rssi != null)
    .sort((a, b) => a.son.rssi - b.son.rssi)[0];
  const kopma = saglik.reduce((t, v) => t + (v.kopma_24s ?? 0), 0);
  const hiz = saglik.reduce((t, v) => t + (v.dakikadaki_mesaj ?? 0), 0);
  const aktifSeri = [...Array(Math.max(0, 9 - cevrimiciGecmis.length)).fill(cevrimiciGecmis[0] ?? 0),
    ...cevrimiciGecmis];
  const cevrimdisi = [...dugumOzet.cevrimdisi, ...dugumOzet.veriYok];
  return [
    {
      etiket: "Çevrimiçi",
      deger: dugumOzet.cevrimici,
      birim: `/${dugumOzet.toplam}`,
      alt: cevrimdisi.length ? `${cevrimdisi.join(", ")} erişilemiyor` : "Tümü çevrimiçi",
      ton: dugumOzet.toplam > 0 && cevrimdisi.length === 0 ? "basarili" : "yuksek",
      noktalar: sparkNoktalari(aktifSeri, { max: dugumOzet.toplam }),
      trendEtiket: "çevrimiçi",
    },
    {
      etiket: "Ortalama sinyal",
      deger: ort ?? "—",
      birim: ort != null ? "dBm" : null,
      alt: enZayif ? `En zayıf: ${enZayif.dugum} (${enZayif.son.rssi} dBm)` : "Sinyal bilgisi yok",
      ton: ort == null ? "cevrimdisi" : ort < SINYAL_ZAYIF_DBM ? "kritik"
        : sinyalSeviyesi(ort).cubuk <= 2 ? "durum-uyari" : "basarili",
    },
    {
      etiket: "Kopma (24 sa)",
      deger: kopma,
      alt: kopma ? saglik.filter((v) => v.kopma_24s > 0).map((v) => `${v.dugum}: ${v.kopma_24s}`).join(" · ")
        : "Bağlantı kopması yok",
      ton: kopma ? "durum-uyari" : "basarili",
    },
    {
      etiket: "Mesaj hızı",
      deger: hiz,
      birim: "/dk",
      alt: `${saglik.length} düğüm toplamı`,
      ton: "vurgu",
    },
  ];
}
