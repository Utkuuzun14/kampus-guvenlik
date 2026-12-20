import { TANIK_KARAR_AD } from "../sabitler";
import { tanikRozeti } from "../hooks/useTanik";

// Ağ Tanıklığı kartı: her düğüm için PIR (0/1) ve Wi-Fi CSI hareket skoru (RF) son 60 sn,
// eşik çizgisiyle; karar rozeti Doğrulandı / PIR–RF uyuşmazlığı / Tanık zayıf / Kanıt yok.
const G = 240;   // grafik genişliği (viewBox)
const Y = 64;    // RF alanı yüksekliği
const P = 10;    // PIR şeridi
const SERI_SN = 60;

function MiniGrafik({ d, simdi }) {
  const x = (t) => (G * (1 - (simdi - t) / SERI_SN)).toFixed(1);
  const y = (v) => (Y - v * (Y - 4) - 2).toFixed(1);
  // Geçersiz (kalitesiz) RF örnekleri çizgiye girmez, altta gri işaretle gösterilir
  const tum = (d.rf_seri ?? []).filter((o) => simdi - o[0] <= SERI_SN);
  const rf = tum.filter((o) => o[3] !== 0);
  const gecersiz = tum.filter((o) => o[3] === 0);
  const esik = d.son?.kalibrasyon === "tamam" ? d.son.esik : null;
  // PIR: değişim noktalarından basamak; son değer şimdiye uzar
  const pir = (d.pir_seri ?? []).filter((o) => simdi - o[0] <= SERI_SN);
  const pirBloklar = [];
  pir.forEach((o, i) => {
    if (o[1] !== 1) return;
    const bit = pir[i + 1]?.[0] ?? simdi;
    pirBloklar.push([o[0], bit]);
  });
  return (
    <svg className="tanik-grafik" viewBox={`0 0 ${G} ${Y + P + 6}`} preserveAspectRatio="none"
      role="img" aria-label={`${d.dugum}: son 60 sn RF skoru ve PIR`}>
      <rect x="0" y="0" width={G} height={Y} className="tanik-zemin" />
      {esik != null && (
        <line x1="0" x2={G} y1={y(esik)} y2={y(esik)} className="tanik-esik" />
      )}
      {rf.length > 1 && (
        <polyline className="tanik-rf" points={rf.map((o) => `${x(o[0])},${y(o[1])}`).join(" ")} />
      )}
      {rf.filter((o) => o[2] === 1).map((o) => (
        <circle key={o[0]} cx={x(o[0])} cy={y(o[1])} r="1.8" className="tanik-rf-nokta" />
      ))}
      {gecersiz.map((o) => (
        <rect key={`g${o[0]}`} x={x(o[0])} y={Y - 3} width="2" height="3" className="tanik-gecersiz" />
      ))}
      <rect x="0" y={Y + 4} width={G} height={P} className="tanik-pir-zemin" />
      {pirBloklar.map(([b, s]) => (
        <rect key={b} x={x(Math.max(b, simdi - SERI_SN))} y={Y + 4}
          width={Math.max(2, (G * (s - Math.max(b, simdi - SERI_SN))) / SERI_SN).toFixed(1)}
          height={P} className="tanik-pir" />
      ))}
    </svg>
  );
}

function aciklama(d, rozet) {
  if (rozet === "yok") {
    return d.rf_var ? "RF mesajı kesildi: tanık kararı verilmiyor"
      : "Bu düğüm RF yayınlamıyor (firmware 1.5.0 öncesi): tanık kuralları kapalı";
  }
  if (rozet === "kalibrasyon") return "Oda kalibrasyonu sürüyor (30 sn hareketsiz)";
  if ((rozet === "tanik_zayif" || rozet === "zayif") && d.kalite?.uyari) {
    return "Karar verilmiyor: kayıtlı eşik bu ortamda doğrulanamadı, \"hareket yok\" sonucu da çıkarılmaz";
  }
  if ((rozet === "tanik_zayif" || rozet === "zayif") && d.kalibrasyon?.uyum === "denetleniyor") {
    return "Kayıtlı kalibrasyon bu ortamda denetleniyor (hatta ~10 sn hareketsizlik yeter): o zamana kadar karar verilmiyor";
  }
  if (rozet === "tanik_zayif" || rozet === "zayif") {
    return `RF ölçüm kalitesi yetersiz${d.kalite?.neden ? ` (${d.kalite.neden})` : ""}: karar verilmiyor, "hareket yok" sonucu çıkarılmaz`;
  }
  if (rozet === "kanit_yok") return "Pencerede RF örneği yoktu: tanık ne doğruladı ne yalanladı";
  if (rozet === "dogrulandi") return "PIR hareketi ikinci tanıkla (Wi-Fi CSI) doğrulandı";
  if (rozet === "pir_uyusmazligi") return "PIR hareket dedi, RF görmedi: tek başına teşhis değil (kapsama farkı, arıza ya da sahte PIR girdisi)";
  if (rozet === "rf_uyusmazligi") return "RF sürekli hareket gördü, PIR görmedi: tek başına teşhis değil (PIR kapsaması dışı ya da körleme)";
  return "PIR ve RF izleniyor";
}

// İmzalı tanık kalitesi (rf mesajının gecerli_ornek / beklenen_ornek / rssi_medyan / kalibrasyon_id
// alanları, HMAC kapsamında; backend denetler): iyi / zayıf + neden
function KaliteSatiri({ k }) {
  if (!k || k.durum === "yok") return null;
  const ornek = k.beklenen_ornek ? `${k.gecerli_ornek}/${k.beklenen_ornek} örnek` : "örnek bilgisi yok";
  return (
    <div className={`tanik-kalite kalite-${k.durum}`}
      title="Ölçüm kalitesi: pencerede geçerli CSI paketi, sinyal gücü ve kalibrasyon kimliği (imzalı)">
      <span className="tanik-kalite-durum">Kalite: {k.durum === "iyi" ? "iyi" : "zayıf"}</span>
      <span className="mono">{ornek}</span>
      {k.rssi != null && <span className="mono">{k.rssi} dBm</span>}
      {k.kalibrasyon_id && <span className="mono soluk">kal {k.kalibrasyon_id}</span>}
      {k.yontem && <span className="mono soluk">{k.yontem}</span>}
      {k.neden && k.neden !== k.uyari && <span className="tanik-kalite-neden">{k.neden}</span>}
    </div>
  );
}

// Kalıcı kalibrasyon (firmware 1.5.1): kaynak (kayıtlı / yeni), kalibrasyon tarihi, ortama uyum.
// Kayıtlı kalibrasyon "uygun" bulunana kadar backend tanığı zayıf sayar.
const UYUM_AD = { denetleniyor: "uyum denetleniyor", uygun: "ortama uygun", uymuyor: "ortama uymuyor" };

function kalTarih(z) {
  if (!z) return "tarih yok";
  return new Date(z * 1000).toLocaleString("tr-TR", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function KalibrasyonSatiri({ kal }) {
  if (!kal || kal.durum !== "tamam") return null;
  if (!kal.kaynak) {
    return <div className="tanik-kalibrasyon soluk">Kalibrasyon: açılışta yapıldı (firmware 1.5.0, kaydedilmez)</div>;
  }
  return (
    <div className={`tanik-kalibrasyon uyum-${kal.uyum ?? "yok"}`}
      title="Kalibrasyon kaynağı: kayıtlı = kartın hafızasından (NVS) okundu, yeni = bu açılışta ölçüldü">
      <span className="tanik-kalibrasyon-baslik">Kalibrasyon: {kal.kaynak === "kayitli" ? "kayıtlı" : "yeni"}</span>
      <span className="mono">{kalTarih(kal.zaman)}</span>
      {kal.uyum && <span className="tanik-kalibrasyon-uyum">{UYUM_AD[kal.uyum] ?? kal.uyum}</span>}
    </div>
  );
}

// liste: /api/tanik; kompakt: Genel Bakış'ta yalnızca grafik + rozet
export default function TanikKarti({ liste, konumlar, simdiSn, kompakt = false }) {
  const dugumler = (liste ?? []).filter((d) => !kompakt || d.rf_var);
  return (
    <article className={kompakt ? "kart tanik-kart kompakt" : "kart tanik-kart"}
      aria-label="Ağ Tanıklığı">
      <div className="baslik-grup">
        <span className="bolum-baslik">Tanıklar</span>
        <span className="bolum-alt">PIR ve Wi-Fi CSI hareket skoru (RF) · son 60 sn · kesikli çizgi eşik</span>
      </div>
      {dugumler.length === 0 ? (
        <div className="sinyal-grafik bos">
          {kompakt ? "Ağ tanığı yayınlayan düğüm yok (firmware 1.5.0 gerekir)" : "Düğüm yok"}
        </div>
      ) : (
        <ul className="tanik-liste">
          {dugumler.map((d) => {
            const rozet = tanikRozeti(d);
            const son = d.son;
            return (
              <li key={d.dugum} className={`tanik-dugum karar-${rozet}`}>
                <div className="tanik-ust">
                  <span className="mono tanik-ad">{d.dugum}</span>
                  {!kompakt && konumlar[d.dugum] && <span className="soluk">{konumlar[d.dugum]}</span>}
                  <span className={`tanik-rozet karar-${rozet}`}>{TANIK_KARAR_AD[rozet]}</span>
                </div>
                <MiniGrafik d={d} simdi={simdiSn} />
                <div className="tanik-alt mono">
                  <span>PIR {d.pir ? "1" : "0"}</span>
                  <span>RF {son ? son.skor.toFixed(2) : "–"}</span>
                  <span>eşik {son?.kalibrasyon === "tamam" ? son.esik.toFixed(2) : "–"}</span>
                  {kompakt && d.kalite?.durum === "zayif" && !d.kalite?.uyari && <span className="tanik-kalite-zayif">kalite zayıf</span>}
                  {kompakt && rozet !== "yok" && d.kalibrasyon?.kaynak && <span className="soluk">kal {d.kalibrasyon.kaynak}</span>}
                </div>
                {d.kalite?.uyari && (
                  <div className="tanik-uyari" role="alert">
                    ⚠ {d.kalite.uyari.charAt(0).toLocaleUpperCase("tr-TR") + d.kalite.uyari.slice(1)}
                    {!kompakt && <span>: tanık zayıf sayılıyor, uyuşmazlık üretilmez. Kartın "0" butonuna 3 sn basarak yeniden kalibre edin.</span>}
                  </div>
                )}
                {!kompakt && rozet !== "yok" && <KalibrasyonSatiri kal={d.kalibrasyon} />}
                {!kompakt && <KaliteSatiri k={d.kalite} />}
                {!kompakt && <span className="tanik-aciklama">{aciklama(d, rozet)}</span>}
              </li>
            );
          })}
        </ul>
      )}
    </article>
  );
}
