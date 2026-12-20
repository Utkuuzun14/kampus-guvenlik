// Bölge Detayı'nın saf yardımcıları: kısa olay başlıkları, durum cümlesi (karar) ve önerilen
// adım, kat planı simgeleri. Bileşenden ayrı tutulur ki kurallar tek yerde okunabilsin.
import { seviyeAnahtari } from "../hesaplar";

export const GUN_SN = 24 * 3600;
export const RENK = {
  vurgu: "var(--vurgu)", ok: "var(--basarili)", orta: "var(--orta)", yuksek: "var(--yuksek)",
  kritik: "var(--kritik)", sessiz: "var(--cevrimdisi-nokta)", tanik: "var(--sf-tanik)",
};

export const TANIK_TURLERI = ["pir_uyusmazligi", "rf_uyusmazligi", "hayalet_hareket", "sensor_korleme"];
export const kopmaMi = (o) => o.sensor === "durum" && Number(o.deger) === 0;
export const alarmMi = (o) => ["yuksek", "kritik"].includes(seviyeAnahtari(o.seviye));
export const geceMi = (sn) => { const s = new Date(sn * 1000).getHours(); return s >= 22 || s < 7; };

const TANIK_EK = { dogrulandi: "tanık ✓", uyusmazlik: "tanık uyuşmazlığı", dogrulanmamis: "tanık uyuşmazlığı", zayif: "tanık zayıf", yok: "tanık görmedi" };
const BASLIK = {
  alev: "Alev algılandı", yangin_teyit: "Yangın teyidi", pir_uyusmazligi: "PIR–RF uyuşmazlığı",
  rf_uyusmazligi: "RF–PIR uyuşmazlığı", hayalet_hareket: "Hayalet hareket şüphesi", sensor_korleme: "PIR körleme şüphesi",
  imza_yok: "İmzasız mesaj reddi", imza_gecersiz: "Geçersiz imza reddi", tekrar_oynatma: "Tekrar oynatma reddi",
  fiziksel_sizma: "Fiziksel sızma", sizma_supheli: "Sızma şüphesi", supheli_veri: "Şüpheli veri",
  yeni_cihaz: "Yeni cihaz", arp_zehirleme: "ARP zehirleme", ag_taramasi: "Ağ taraması", sinyal: "Zayıf sinyal",
};

// Uzun mesaj yerine tek satırlık başlık + küçük ek
export function kisaBaslik(o) {
  if (o.sensor === "hareket") {
    const kural = o.kural === "gece_modu" ? "Gece hareketi" : o.kural === "mesai_disi" ? "Mesai dışı hareket" : "Hareket";
    return { baslik: kural, ek: TANIK_EK[o.tanik] ?? "" };
  }
  if (o.sensor === "duman") {
    const normal = /normal/i.test(o.mesaj ?? "");
    return { baslik: normal ? "Duman normale döndü" : "Duman eşik üstü", ek: o.deger != null ? String(o.deger) : "" };
  }
  if (o.sensor === "durum") return { baslik: Number(o.deger) === 0 ? "Bağlantı koptu" : "Bağlantı geri geldi", ek: "" };
  return { baslik: BASLIK[o.sensor] ?? o.sensor, ek: "" };
}

// Bekleyen işte "neden önemli" satırı
export function isNedeni(o) {
  if (o.sensor === "hareket") {
    const t = o.tanik === "dogrulandi" ? "tanık doğruladı" : o.tanik === "zayif" ? "tanık zayıf, karar yok" : "tanık görmedi";
    return o.kural ? `Mesai dışı hareket; ${t}.` : `Hareket; ${t}.`;
  }
  if (o.sensor === "hayalet_hareket") return "PIR tekrar tekrar gördü, Wi-Fi tanığı görmedi.";
  if (o.sensor === "sensor_korleme") return "Wi-Fi tanığı hareket gördü, PIR görmedi.";
  if (o.sensor === "duman" || o.sensor === "alev" || o.sensor === "yangin_teyit") return "Yangın belirtisi; bölge kontrol edilmeli.";
  if (o.sensor === "durum") return "Düğümden haber alınamıyor.";
  if (["imza_yok", "imza_gecersiz", "tekrar_oynatma"].includes(o.sensor)) return "Sahte ya da tekrar edilen mesaj reddedildi.";
  return String(o.mesaj ?? "").replace(/\s*\([^)]*\)\s*$/, "");
}

const IKON = {
  hareket: "M13 4a1.5 1.5 0 1 0 0 .1M10 21l2-6 3 3v3M9 12l3-3 3 3 3 1M8 9l2-2",
  sakin: "M5 12.5l4.5 4.5L19 7.5",
  dikkat: "M12 8v5M12 16.5v.5M10.3 3.9 2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  ates: "M12 3c1 3 4 5 4 9a4 4 0 0 1-8 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 0-8z",
  kopuk: "M3 3l18 18M8.5 16.5a5 5 0 0 1 7 0M5 13a10 10 0 0 1 5-2.7M19 13a10 10 0 0 0-2.4-1.7M12 20h.01",
};
const TON = {
  vurgu: ["var(--vurgu)", "rgba(34,211,238,.12)", "rgba(34,211,238,.3)"],
  ok: ["var(--basarili)", "rgba(52,211,153,.12)", "rgba(52,211,153,.28)"],
  orta: ["var(--orta)", "rgba(250,204,21,.12)", "rgba(250,204,21,.3)"],
  kritik: ["var(--kritik)", "rgba(251,113,133,.13)", "rgba(251,113,133,.32)"],
  sessiz: ["var(--cevrimdisi)", "rgba(138,151,173,.12)", "rgba(138,151,173,.2)"],
};

// Şu anki durumdan tek cümlelik karar, açıklama ve önerilen adım
export function karar({ d, esik, tanik, tanikKarar, acikIsler, saglik, gece, simdiSn }) {
  const sonu = (ton, ikon, baslik, aciklama, oneri) => ({ ton: TON[ton], ikon: IKON[ikon], baslik, aciklama, oneri });
  const duman = d.duman?.deger ?? null;
  if (d.veriYok) return sonu("sessiz", "kopuk", "Veri yok", "Bu düğümden henüz hiç ölçüm gelmedi.",
    "Kartın takılı ve doğru Wi-Fi ağına bağlı olduğunu kontrol et.");
  if (!d.cevrimici) {
    const gecen = d.sonZaman ? Math.max(0, simdiSn - d.sonZaman) : null;
    return sonu("kritik", "kopuk", "Bağlantı yok",
      `Son veri ${gecen == null ? "bilinmiyor" : `${Math.round(gecen / 60)} dk önce`} geldi; düğüm şu an susuyor.`,
      "Kartın gücünü ve Wi-Fi sinyalini kontrol et. Biri kartı sökmüş olabilir: bölgeye bakılmalı.");
  }
  if (d.alev?.deger || (duman != null && duman > esik)) {
    return sonu("kritik", "ates", d.alev?.deger ? "Alev algılandı" : "Duman eşik üstü",
      `MQ-2 ${duman ?? "?"} (eşik ${esik})${d.alev?.deger ? ", alev sensörü aktif" : ""}. Yangın belirtisi.`,
      "Bölgeye hemen görevli gönder. Duman ve alev birlikte sürerse acil durum prosedürünü başlat.");
  }
  // Yalnız son 15 dakikadaki tekrarlayan uyuşmazlık "şu an"ı belirler; eskisi bekleyen işte kalır
  const tanikAcik = acikIsler.find((o) => (o.sensor === "hayalet_hareket" || o.sensor === "sensor_korleme")
    && simdiSn - o.zaman <= 15 * 60);
  if (tanikAcik || tanikKarar === "pir_uyusmazligi" || tanikKarar === "rf_uyusmazligi") {
    const korleme = tanikAcik?.sensor === "sensor_korleme" || tanikKarar === "rf_uyusmazligi";
    return sonu("orta", "dikkat", tanikAcik ? "Dikkat: tekrarlayan uyuşmazlık" : "Tanıklar anlaşamıyor",
      korleme ? "Wi-Fi tanığı hareket gördü ama PIR görmedi. PIR kapatılmış ya da örtülmüş olabilir."
        : "PIR hareket dedi ama Wi-Fi tanığı görmedi. Sensör hatası ya da sahte sinyal olabilir.",
      korleme ? "PIR sensörünün önünün açık olduğunu kontrol et; sürerse bölgeye bakılmalı."
        : "PIR sensörünü ve önündeki ısı kaynaklarını kontrol et. Sürerse Wi-Fi tanığını yeniden kalibre et (karttaki 0 düğmesi, 3 sn).");
  }
  if (d.hareket?.deger) {
    const dogru = tanikKarar === "dogrulandi";
    const aciklama = dogru ? "PIR ve Wi-Fi tanığı aynı anda gördü, hareket doğrulandı."
      : tanik?.rf_var ? "PIR hareket bildirdi; Wi-Fi tanığı henüz karar vermedi." : "PIR hareket bildirdi (bu düğümde Wi-Fi tanığı yok).";
    return sonu("vurgu", "hareket", "Hareket var", aciklama + (gece ? " Mesai dışı koruma açık, olay kaydedildi." : ""),
      gece ? "Mesai dışı hareket: görevliyi bölgeye yönlendir, sonra olayı çöz."
        : "Mesai saatinde olağan olabilir. Bekleyen iş yoksa bir şey yapmana gerek yok.");
  }
  const kopma = saglik?.kopma_24s ?? 0;
  return sonu("ok", "sakin", "Sakin",
    `Şu an hareket yok, duman normal (${duman ?? "—"} / eşik ${esik}).${tanik?.rf_var ? " Wi-Fi tanığı izliyor." : ""}`,
    acikIsler.length ? `Ortam sakin ama ${acikIsler.length} bekleyen iş var; onları gözden geçir.`
      : kopma > 0 ? `Şu an bir şey yapmana gerek yok. Bugün ${kopma} bağlantı kopması oldu; artarsa Wi-Fi sinyalini kontrol et.`
        : "Şu an bir şey yapmana gerek yok.");
}

// Kat planı simgeleri (viewBox 150×96): düğümün binadaki yeri. Harita değil, ipucu.
export const PLANLAR = {
  dugum1: { yol: "M10 14 H140 V54 H62 V86 H10 Z", ic: "M10 34 H140 M36 34 V86", x: 36, y: 78, ad: "A kanadı girişi" },
  dugum2: { yol: "M8 12 H142 V84 H8 Z", ic: "M30 26 H120 V70 H30 Z M75 26 V70", x: 75, y: 84, ad: "ana kapı" },
  dugum3: { yol: "M45 6 H105 V90 H45 Z", ic: "M75 6 V90 M45 30 H105 M45 54 H105", x: 75, y: 78, ad: "zemin koridor" },
};
export const PLAN_VARSAYILAN = { yol: "M20 14 H130 V82 H20 Z", ic: "M20 48 H130", x: 75, y: 48, ad: "konum" };

// Sıralı değerlerden SVG yolu (en eski → en yeni)
export function yolYap(degerler, enCok, g, y) {
  if (!degerler.length) return "";
  const n = Math.max(degerler.length - 1, 1);
  return degerler.map((v, i) => `${i ? "L" : "M"}${((i * g) / n).toFixed(1)} ${(y - 2 - (Math.min(v, enCok) / enCok) * (y - 4)).toFixed(1)}`).join(" ");
}
