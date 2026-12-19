import "../styles/karne.css";
import DumanGostergesi from "./DumanGostergesi";
import OlayAkisi from "./OlayAkisi";
import TanikKarti from "./TanikKarti";
import { SaglikKarti } from "./CihazSagligi";
import { tanikRozeti } from "../hooks/useTanik";
import { TANIK_KARAR_AD } from "../sabitler";
import { sureBicim } from "../hesaplar";

// Bölge Detayı: tek düğümün karnesi (harita yok; kampüse kuşbakışı Komuta Merkezi'ndeki dijital
// ikizde). Panelin başka yerlerindeki veriler burada seçili düğüme süzülür: canlı sensörler, ağ
// tanığı, duman, yalnız bu düğümün olayları, mesaj bütünlüğü ve cihaz sağlığı.

const DURUM = {
  alarm: { ad: "Alarm", renk: "var(--kritik)" },
  ok: { ad: "Çevrimiçi", renk: "var(--basarili)" },
  off: { ad: "Çevrimdışı", renk: "var(--cevrimdisi-nokta)" },
  yok: { ad: "Veri yok", renk: "var(--cevrimdisi-nokta)" },
};

function durumAnahtari(d, alarmda) {
  if (alarmda) return "alarm";
  if (d.veriYok) return "yok";
  return d.cevrimici ? "ok" : "off";
}

function SensorKarti({ etiket, deger, alt, durum }) {
  return (
    <div className={`kart karne-sensor ${durum ?? ""}`}>
      <span className="karne-sensor-etiket">{etiket}</span>
      <b className="karne-sensor-deger">{deger}</b>
      {alt && <span className="karne-sensor-alt">{alt}</span>}
    </div>
  );
}

function ButunlukKarti({ veri }) {
  if (!veri) {
    return (
      <article className="kart karne-butunluk" aria-label="Mesaj bütünlüğü">
        <span className="bolum-baslik">Mesaj bütünlüğü</span>
        <span className="bolum-alt">Bu düğümden henüz mesaj sayılmadı</span>
      </article>
    );
  }
  const imzaRed = veri.imza_yok + veri.imza_gecersiz;
  const satirlar = [
    ["İmzalı kabul", veri.imzali, false],
    ["İmzasız kabul", veri.imzasiz, veri.imzasiz > 0],
    ["İmza reddi", imzaRed, imzaRed > 0],
    ["Tekrar oynatma", veri.tekrar_oynatma, veri.tekrar_oynatma > 0],
  ];
  return (
    <article className="kart karne-butunluk" aria-label="Mesaj bütünlüğü">
      <div className="karne-kart-ust">
        <div className="baslik-grup">
          <span className="bolum-baslik">Mesaj bütünlüğü</span>
          <span className="bolum-alt">HMAC-SHA256 imza + geri gitmeyen sayaç</span>
        </div>
        <span className={veri.imza_zorunlu ? "karne-rozet iyi" : "karne-rozet uyari"}>
          {veri.imza_zorunlu ? "İmza zorunlu" : "İmza isteğe bağlı"}
        </span>
      </div>
      <dl className="karne-sayaclar">
        {satirlar.map(([ad, sayi, kotu]) => (
          <div key={ad}>
            <dt>{ad}</dt>
            <dd className={kotu ? "mono tehlike" : "mono"}>{sayi}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export default function DugumKarnesi({
  dugumler, secili, onSec, alarmdakiler, esik, dumanSon60, saglik, butunluk, taniklar,
  olaylar, konumlar, simdiSn, onGuncellendi, onDetay,
}) {
  const d = dugumler.find((x) => x.id === secili);
  if (!d) return <div className="kart karne-bos">Gösterilecek düğüm yok</div>;

  const durum = DURUM[durumAnahtari(d, alarmdakiler.has(d.id))];
  const sg = saglik.liste.find((x) => x.dugum === d.id);
  const bt = butunluk.find((x) => x.dugum === d.id);
  const tn = taniklar.find((x) => x.dugum === d.id);
  const tanik = tanikRozeti(tn);
  const duman = d.duman?.deger ?? null;
  const dugumOlaylari = olaylar.filter((o) => o.dugum === d.id);
  const sonVeri = d.sonZaman == null ? null : Math.max(0, simdiSn - d.sonZaman);

  return (
    <div className="karne">
      <div className="karne-sekmeler" role="tablist" aria-label="Düğüm seç">
        {dugumler.map((x) => {
          const xd = DURUM[durumAnahtari(x, alarmdakiler.has(x.id))];
          return (
            <button key={x.id} type="button" role="tab" aria-selected={x.id === d.id}
              className={x.id === d.id ? "karne-sekme secili" : "karne-sekme"}
              style={{ "--renk": xd.renk }} onClick={() => onSec(x.id)}>
              <i aria-hidden="true" />
              <span className="mono">{x.id}</span>
              <span className="karne-sekme-konum">{x.konum ?? "—"}</span>
            </button>
          );
        })}
      </div>

      <section className="kart karne-kimlik" aria-label={`${d.id} kimlik`}>
        <div className="baslik-grup">
          <span className="karne-ad mono">{d.id}</span>
          <span className="bolum-alt">{d.konum ?? "Konum tanımsız"}</span>
        </div>
        <span className="durum-hap" style={{ "--renk": durum.renk }}>{durum.ad}</span>
        <dl className="karne-kimlik-degerler">
          <div><dt>Firmware</dt><dd className="mono">{sg?.son?.surum ?? "—"}</dd></div>
          <div><dt>Sinyal</dt><dd className="mono">{sg?.son?.rssi != null ? `${sg.son.rssi} dBm` : "—"}</dd></div>
          <div><dt>Son veri</dt><dd className="mono">{sonVeri == null ? "—" : `${sureBicim(sonVeri)} önce`}</dd></div>
          <div><dt>İmza</dt><dd className="mono">{bt ? (bt.imza_zorunlu ? "zorunlu" : "isteğe bağlı") : "—"}</dd></div>
        </dl>
      </section>

      <div className="karne-sensorler">
        <SensorKarti etiket="PIR hareket"
          deger={d.hareket == null ? "—" : d.hareket.deger ? "Aktif" : "Pasif"}
          durum={d.hareket?.deger ? "aktif" : ""} alt="HC-SR501" />
        <SensorKarti etiket="MQ-2 duman"
          deger={duman ?? "—"} durum={duman != null && duman > esik ? "tehlike" : ""}
          alt={`eşik ${esik}`} />
        <SensorKarti etiket="Alev"
          deger={d.alev == null ? "—" : d.alev.deger ? "VAR" : "Yok"}
          durum={d.alev?.deger ? "tehlike" : ""} alt="IR alev sensörü" />
        <SensorKarti etiket="Ağ tanığı (Wi-Fi CSI)"
          deger={TANIK_KARAR_AD[tanik] ?? "—"}
          durum={tanik === "dogrulandi" ? "iyi" : ["pir_uyusmazligi", "rf_uyusmazligi"].includes(tanik) ? "uyari" : ""}
          alt={tn?.son?.skor != null ? `RF ${tn.son.skor.toFixed(2)} · eşik ${(tn.son.esik ?? 0).toFixed(2)}` : "firmware 1.5.0 gerekir"} />
      </div>

      <div className="karne-orta">
        <div className="karne-sol">
          <DumanGostergesi son={duman} veri={dumanSon60} esik={esik} dugum={d.id} />
          {tn?.rf_var && <TanikKarti liste={[tn]} konumlar={konumlar} simdiSn={simdiSn} />}
        </div>
        <div className="karne-sag">
          {dugumOlaylari.length === 0 ? (
            <div className="kart karne-bos">Bu düğümde kayıtlı olay yok</div>
          ) : (
            <OlayAkisi olaylar={dugumOlaylari} konumlar={konumlar}
              onGuncellendi={onGuncellendi} onDetay={onDetay} />
          )}
        </div>
      </div>

      <div className="karne-alt">
        <ButunlukKarti veri={bt} />
        {sg ? (
          <SaglikKarti veri={sg} gecmis={saglik.gecmis[d.id] ?? []} cevrimici={d.cevrimici}
            konum={d.konum} simdiSn={simdiSn} />
        ) : <div className="kart karne-bos">Cihaz sağlığı bilgisi yok</div>}
      </div>
    </div>
  );
}
