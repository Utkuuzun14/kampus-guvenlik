import { tanikRozeti } from "../hooks/useTanik";
import { TANIK_KARAR_AD } from "../sabitler";
import { seviyeAnahtari, sureBicim } from "../hesaplar";

// Düğüm karnesinin parçaları: üstte 3 düğümün canlı kartları, son 24 saat (özet + zaman şeridi)
// ve donanım kartı. Hepsi panelde zaten olan veriden türetilir (backend değişikliği yok).

const GUN_SN = 24 * 3600;

// Zaman şeridinin satırları: olay türü → satır
const SERIT = [
  { id: "hareket", ad: "Hareket", renk: "var(--vurgu)", turler: ["hareket"] },
  { id: "yangin", ad: "Duman / alev", renk: "var(--kritik)", turler: ["duman", "alev", "yangin_teyit"] },
  { id: "tanik", ad: "Ağ tanığı", renk: "var(--orta)",
    turler: ["pir_uyusmazligi", "rf_uyusmazligi", "hayalet_hareket", "sensor_korleme"] },
  { id: "baglanti", ad: "Bağlantı", renk: "var(--metin-3)", turler: ["durum", "sinyal"] },
  { id: "guvenlik", ad: "Güvenlik", renk: "var(--yuksek)",
    turler: ["imza_yok", "imza_gecersiz", "tekrar_oynatma", "fiziksel_sizma", "sizma_supheli",
      "supheli_veri", "yeni_cihaz", "arp_zehirleme", "ag_taramasi"] },
];
const SERIT_BUL = Object.fromEntries(SERIT.flatMap((s) => s.turler.map((t) => [t, s])));

const kopmaMi = (o) => o.sensor === "durum" && Number(o.deger) === 0;
// Gece modunda her hareket "orta" olduğu için alarm sayımı yüksek ve kritikle sınırlı
const alarmMi = (o) => ["yuksek", "kritik"].includes(seviyeAnahtari(o.seviye));
const saat = (sn) => new Date(sn * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });

// ---- Üst: 3 düğümün canlı kartları (seçici) ----
export function DugumSecici({ dugumler, secili, onSec, durumBul, taniklar, olaylar, esik, simdiSn }) {
  return (
    <div className="karne-secici" role="tablist" aria-label="Düğüm seç">
      {dugumler.map((x) => {
        const durum = durumBul(x);
        const tanik = tanikRozeti(taniklar.find((t) => t.dugum === x.id));
        const son = olaylar.find((o) => o.dugum === x.id);
        const alarm24 = olaylar.filter((o) => o.dugum === x.id && simdiSn - o.zaman <= GUN_SN
          && alarmMi(o)).length;
        const duman = x.duman?.deger ?? null;
        const isaret = [
          { ad: "PIR", acik: Boolean(x.hareket?.deger), tur: "vurgu" },
          { ad: duman == null ? "MQ-2" : `MQ-2 ${duman}`, acik: duman != null && duman > esik, tur: "tehlike" },
          { ad: "Alev", acik: Boolean(x.alev?.deger), tur: "tehlike" },
        ];
        return (
          <button key={x.id} type="button" role="tab" aria-selected={x.id === secili}
            className={x.id === secili ? "kart karne-dk secili" : "kart karne-dk"}
            style={{ "--renk": durum.renk }} onClick={() => onSec(x.id)}>
            <span className="karne-dk-ust">
              <i className="karne-dk-isik" aria-hidden="true" />
              <b className="mono">{x.id}</b>
              <span className="karne-dk-durum">{durum.ad}</span>
              {alarm24 > 0 && <span className="karne-dk-sayi" title="Son 24 saatte yüksek / kritik olay">{alarm24}</span>}
            </span>
            <span className="karne-dk-konum">{x.konum ?? "Konum tanımsız"}</span>
            <span className="karne-dk-isaretler">
              {isaret.map((s) => (
                <span key={s.ad} className={s.acik ? `karne-dk-isaret acik ${s.tur}` : "karne-dk-isaret"}>{s.ad}</span>
              ))}
              <span className={`karne-dk-isaret tanik t-${tanik}`}>{TANIK_KARAR_AD[tanik] ?? "Tanık yok"}</span>
            </span>
            <span className="karne-dk-son">
              {son ? <>
                <span className="karne-dk-son-metin">{son.mesaj}</span>
                <span className="mono">{sureBicim(Math.max(0, simdiSn - son.zaman))} önce</span>
              </> : "Henüz olay yok"}
            </span>
          </button>
        );
      })}
    </div>
  );
}

// ---- Son 24 saat: özet sayıları ve zaman şeridi ----
export function SonYirmiDort({ dugum, olaylar, simdiSn, limitDolu }) {
  const bas = simdiSn - GUN_SN;
  // Geniş liste kayıt sınırına ulaştıysa en eski kayıttan öncesi bilinmez
  const enEski = olaylar.length ? olaylar[olaylar.length - 1].zaman : bas;
  const kapsam = limitDolu && enEski > bas ? enEski : bas;
  const gun = olaylar.filter((o) => o.dugum === dugum && o.zaman >= bas);
  const sayilar = [
    { ad: "Hareket", sayi: gun.filter((o) => o.sensor === "hareket").length },
    { ad: "Alarm (yüksek / kritik)", sayi: gun.filter(alarmMi).length, kotu: true },
    { ad: "Tanık uyuşmazlığı", sayi: gun.filter((o) => SERIT_BUL[o.sensor]?.id === "tanik").length, kotu: true },
    { ad: "Bağlantı kopması", sayi: gun.filter(kopmaMi).length, kotu: true },
  ];
  // 6 saatte bir saat etiketi
  const etiketler = [];
  const ilkSaat = Math.ceil(bas / 3600) * 3600;
  for (let t = ilkSaat; t <= simdiSn; t += 3600) {
    // sağ uçtaki "şimdi" yazısıyla çakışmasın
    if (new Date(t * 1000).getHours() % 6 === 0 && simdiSn - t > 1.5 * 3600) etiketler.push(t);
  }
  const yuzde = (t) => `${((t - bas) / GUN_SN) * 100}%`;

  return (
    <section className="kart karne-gun" aria-label="Son 24 saat">
      <div className="karne-kart-ust">
        <div className="baslik-grup">
          <span className="bolum-baslik">Son 24 saat</span>
          <span className="bolum-alt">Bu düğümde ne oldu · noktanın üzerine gelince ayrıntı</span>
        </div>
      </div>
      <div className="karne-gun-sayilar">
        {sayilar.map((s) => (
          <div key={s.ad} className={s.kotu && s.sayi > 0 ? "karne-gun-sayi kotu" : "karne-gun-sayi"}>
            <b className="mono">{s.sayi}</b>
            <span>{s.ad}</span>
          </div>
        ))}
      </div>
      <div className="karne-serit">
        {SERIT.map((s) => {
          const noktalar = gun.filter((o) => SERIT_BUL[o.sensor]?.id === s.id);
          return (
            <div key={s.id} className="karne-serit-satir">
              <span className="karne-serit-ad">{s.ad}</span>
              <div className="karne-serit-hat" style={{ "--renk": s.renk }}>
                {kapsam > bas && <span className="karne-serit-bilinmez" style={{ width: yuzde(kapsam) }} />}
                {noktalar.map((o) => (
                  <span key={o.id}
                    className={kopmaMi(o) ? "karne-serit-nokta kopma" : alarmMi(o) ? "karne-serit-nokta buyuk" : "karne-serit-nokta"}
                    style={{ left: yuzde(o.zaman) }}
                    title={`${saat(o.zaman)} · ${o.mesaj}`} />
                ))}
              </div>
            </div>
          );
        })}
        <div className="karne-serit-satir eksen">
          <span />
          <div className="karne-serit-eksen">
            {etiketler.map((t) => (
              <span key={t} className="mono" style={{ left: yuzde(t) }}>{saat(t)}</span>
            ))}
            <span className="mono sag">şimdi</span>
          </div>
        </div>
      </div>
      {kapsam > bas && (
        <span className="karne-gun-not">
          Taralı bölge: panel son kayıtları tutar, {saat(kapsam)} öncesi bu görünümde yok
        </span>
      )}
    </section>
  );
}

// ---- Donanım kartı ----
// Pinler firmware/include/pinler.h ile aynı; dugum2/dugum3 sahte_veri.py benzetimidir.
const SENSORLER = [
  { ad: "PIR hareket", model: "HC-SR501", pin: "GPIO 7" },
  { ad: "Duman / gaz", model: "MQ-2", pin: "GPIO 3 (ADC)" },
  { ad: "Alev", model: "IR alev sensörü", pin: "GPIO 5" },
  { ad: "Ağ tanığı", model: "Wi-Fi CSI hareket skoru", pin: "dahili anten" },
];

export function DonanimKarti({ saglik, tanik }) {
  const surum = saglik?.son?.surum ?? null;
  const benzetim = surum?.startsWith("sahte");
  return (
    <article className="kart karne-donanim" aria-label="Donanım">
      <div className="karne-kart-ust">
        <div className="baslik-grup">
          <span className="bolum-baslik">Donanım</span>
          <span className="bolum-alt">
            {benzetim ? "Benzetim düğümü (sahte_veri.py) · gerçek kartla aynı mesaj biçimi"
              : "LOLIN S2 Mini · ESP32-S2"}
          </span>
        </div>
        <span className={benzetim ? "karne-rozet uyari" : "karne-rozet iyi"}>
          {benzetim ? "Benzetim" : "Gerçek kart"}
        </span>
      </div>
      <ul className="karne-donanim-liste">
        {SENSORLER.map((s) => {
          const yok = s.ad === "Ağ tanığı" && !tanik?.rf_var;
          return (
            <li key={s.ad} className={yok ? "pasif" : ""}>
              <span className="karne-donanim-ad">{s.ad}</span>
              <span>{s.model}</span>
              <span className="mono">{benzetim ? "—" : s.pin}</span>
            </li>
          );
        })}
      </ul>
      <dl className="karne-donanim-alt">
        <div><dt>Firmware</dt><dd className="mono">{surum ?? "—"}</dd></div>
        <div><dt>IP</dt><dd className="mono">{saglik?.son?.ip ?? "—"}</dd></div>
        <div><dt>İletişim</dt><dd>MQTT · TLS · HMAC-SHA256 imza</dd></div>
      </dl>
    </article>
  );
}
