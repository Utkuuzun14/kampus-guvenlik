import { useState } from "react";
import "../styles/bolge.css";
import DurumIlerlet from "./DurumIlerlet";
import { tanikRozeti } from "../hooks/useTanik";
import { TANIK_KARAR_AD, DURUM_AD, YENIDEN_BASLATMA_AD } from "../sabitler";
import { akistaMi, calismaSuresi, durumu, saatBicim, sinyalSeviyesi, sureBicim } from "../hesaplar";
import {
  GUN_SN, RENK, TANIK_TURLERI, kopmaMi, alarmMi, geceMi, kisaBaslik, isNedeni, karar, PLANLAR,
  PLAN_VARSAYILAN, yolYap,
} from "./bolgeYardim";

// Bölge Detayı: bir düğümün "odası". Yukarıdan aşağı: düğüm seçici → Şu an (tek cümlelik
// karar, 4 canlı sensör, önerilen adım) + Bekleyen işler → Son 24 saat → Olay günlüğü + Cihaz.
// Tüm veri panelde zaten olan kaynaklardan gelir (backend değişikliği yok).

const SERI_SN = 60;
const GPIO = [
  ["PIR hareket", "HC-SR501", "GPIO 7"], ["Duman / gaz", "MQ-2", "GPIO 3 · ADC"],
  ["Alev", "IR alev sensörü", "GPIO 5"], ["Ağ tanığı", "Wi-Fi CSI hareket skoru", "dahili anten"],
];

// PIR değişim noktalarından son 60 sn'lik 0/1 dizisi
function pirDizisi(seri, simdi, simdiDeger) {
  if (!seri?.length) return Array(SERI_SN).fill(simdiDeger ? 1 : 0);
  return Array.from({ length: SERI_SN }, (_, i) => {
    const t = simdi - SERI_SN + 1 + i;
    let v = seri[0][1] ? 0 : 1; // ilk değişimden önce: tersi
    for (const [z, p] of seri) { if (z <= t) v = p; else break; }
    return v;
  });
}

function Mini({ yol, renk, esikY, etiket }) {
  return (
    <svg className="bd-mini" viewBox="0 0 200 36" preserveAspectRatio="none" role="img" aria-label={etiket}>
      {esikY != null && <line x1="0" x2="200" y1={esikY} y2={esikY} className="bd-mini-esik" />}
      <path d={yol} fill="none" stroke={renk} strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function Secici({ dugumler, secili, onSec, durumBul, acik, olaylar, simdiSn }) {
  return (
    <div className="bd-secici" role="tablist" aria-label="Düğüm seç">
      {dugumler.map((x) => {
        const durum = durumBul(x);
        const is = acik.filter((o) => o.dugum === x.id).length;
        // son 24 saatin hareket izi (2 saatlik 12 dilim)
        const dilim = Array(12).fill(0);
        olaylar.forEach((o) => {
          if (o.dugum !== x.id || o.sensor !== "hareket") return;
          const k = Math.floor((o.zaman - (simdiSn - GUN_SN)) / 7200);
          if (k >= 0 && k < 12) dilim[k] += 1;
        });
        const iz = yolYap(dilim, Math.max(...dilim, 1), 64, 22);
        return (
          <button key={x.id} type="button" role="tab" aria-selected={x.id === secili}
            className={x.id === secili ? "bd-dk secili" : "bd-dk"} style={{ "--renk": durum.renk }}
            onClick={() => onSec(x.id)} title={`${x.id}: ${durum.ad}`}>
            <i className="bd-dk-isik" aria-hidden="true" />
            <span className="bd-dk-ad">
              <b className="mono">{x.id}</b>
              <span>{x.konum ?? "—"}</span>
            </span>
            <svg className="bd-dk-iz" viewBox="0 0 64 22" preserveAspectRatio="none" role="img"
              aria-label={`${x.id} son 24 saat hareket`}>
              <path d={`${iz} L64 22 L0 22 Z`} className="bd-dk-iz-alan" />
              <path d={iz} className="bd-dk-iz-cizgi" vectorEffect="non-scaling-stroke" />
            </svg>
            {is > 0 && <span className="bd-dk-sayi" title="Bekleyen iş">{is}</span>}
          </button>
        );
      })}
    </div>
  );
}

function SuAn({ d, esik, dumanSon60, tn, sg, acikIsler, gece, simdiSn }) {
  const tanikKarar = tanikRozeti(tn);
  const k = karar({ d, esik, tanik: tn, tanikKarar, acikIsler, saglik: sg, gece, simdiSn });
  const plan = PLANLAR[d.id] ?? PLAN_VARSAYILAN;
  const surum = sg?.son?.surum ?? null;
  const benzetim = surum?.startsWith("sahte");
  const sonVeri = d.sonZaman == null ? "—" : `${sureBicim(Math.max(0, simdiSn - d.sonZaman))} önce`;

  const pir = pirDizisi(tn?.pir_seri?.filter((o) => simdiSn - o[0] <= SERI_SN * 3), simdiSn, d.hareket?.deger);
  const pirKez = pir.reduce((t, v, i) => t + (v && !pir[i - 1] ? 1 : 0), 0);
  const duman = d.duman?.deger ?? null;
  const dumanUst = Math.max(esik * 1.15, ...dumanSon60.map((o) => o.deger), 1);
  const rfSeri = (tn?.rf_seri ?? []).filter((o) => simdiSn - o[0] <= SERI_SN && o[3] !== 0).map((o) => o[1]);
  const rfEsik = tn?.son?.kalibrasyon === "tamam" ? tn.son.esik : null;
  const esikY = (v, ust) => (36 - 2 - (Math.min(v, ust) / ust) * 32).toFixed(1);
  const tanikUyari = ["pir_uyusmazligi", "rf_uyusmazligi"].includes(tanikKarar);

  const sensorler = [
    { ad: "PIR hareket", deger: d.hareket == null ? "—" : d.hareket.deger ? "Aktif" : "Pasif",
      alt: pirKez ? `son 60 sn: ${pirKez} kez` : "son 60 sn: yok", renk: d.hareket?.deger ? RENK.vurgu : RENK.sessiz,
      yol: yolYap(pir, 1, 200, 36) },
    { ad: "MQ-2 duman", deger: duman ?? "—", alt: `eşik ${esik}`, renk: duman > esik ? RENK.kritik : RENK.ok,
      tehlike: duman > esik, yol: yolYap(dumanSon60.map((o) => o.deger), dumanUst, 200, 36), esikY: esikY(esik, dumanUst) },
    { ad: "Alev", deger: d.alev == null ? "—" : d.alev.deger ? "VAR" : "Yok", alt: "IR sensör",
      renk: d.alev?.deger ? RENK.kritik : RENK.sessiz, tehlike: Boolean(d.alev?.deger),
      yol: yolYap(Array(SERI_SN).fill(d.alev?.deger ? 1 : 0), 1, 200, 36) },
    { ad: "Ağ tanığı (RF)", deger: tn?.rf_var ? TANIK_KARAR_AD[tanikKarar] ?? "—" : "Yok",
      alt: tn?.son?.skor != null ? `skor ${tn.son.skor.toFixed(2)}${rfEsik != null ? ` · eşik ${rfEsik.toFixed(2)}` : ""}` : "firmware 1.5.0 gerekir",
      renk: tanikUyari ? RENK.orta : RENK.tanik, uyari: tanikUyari, iyi: tanikKarar === "dogrulandi",
      yol: yolYap(rfSeri, 1, 200, 36), esikY: rfEsik != null ? esikY(rfEsik, 1) : null },
  ];

  return (
    <section className="bd-kart bd-suan" aria-label="Şu an">
      <div className="bd-suan-ust">
        <span className="bd-konum">
          {d.konum ?? "Konum tanımsız"}
          {d.cevrimici
            ? <span className="bd-canli"><i aria-hidden="true" />CANLI</span>
            : <span className="bd-canli kapali">ÇEVRİMDIŞI</span>}
        </span>
        <span className="mono bd-meta">
          {d.id} · {benzetim ? "benzetim" : surum ? "gerçek kart" : "—"}{surum ? ` · fw ${surum}` : ""} · son veri {sonVeri}
        </span>
      </div>
      <div className="bd-karar">
        <div className="bd-karar-ikon" style={{ "--ton": k.ton[0], "--ton-zemin": k.ton[1], "--ton-halka": k.ton[2] }}>
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" aria-hidden="true"><path d={k.ikon} /></svg>
        </div>
        <div className="bd-karar-metin">
          <h2 style={{ color: k.ton[0] }}>{k.baslik}</h2>
          <p>{k.aciklama}</p>
        </div>
        <figure className="bd-plan">
          <svg viewBox="0 0 150 96" role="img" aria-label={`${d.konum ?? d.id} · ${plan.ad}`}>
            <path d={plan.yol} className="bd-plan-bina" />
            <path d={plan.ic} className="bd-plan-ic" />
            <circle cx={plan.x} cy={plan.y} r="11" fill={k.ton[2]} className="bd-plan-halka" />
            <circle cx={plan.x} cy={plan.y} r="5" fill={k.ton[0]} />
          </svg>
          <figcaption>{plan.ad}</figcaption>
        </figure>
      </div>
      <div className="bd-sensorler">
        {sensorler.map((s) => (
          <div key={s.ad} className={`bd-sensor${s.tehlike ? " tehlike" : ""}${s.uyari ? " uyari" : ""}${s.iyi ? " iyi" : ""}`}
            style={{ "--renk": s.renk }}>
            <span className="bd-sensor-ad">{s.ad}</span>
            <b className="bd-sensor-deger">{s.deger}</b>
            <span className="bd-sensor-alt mono">{s.alt}</span>
            <Mini yol={s.yol} renk={s.renk} esikY={s.esikY} etiket={`${s.ad} son 60 saniye`} />
          </div>
        ))}
      </div>
      <div className="bd-oneri">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinecap="round" aria-hidden="true"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z" /></svg>
        <div>
          <span className="bd-oneri-etiket">Önerilen adım</span>
          <span className="bd-oneri-metin">{k.oneri}</span>
        </div>
      </div>
    </section>
  );
}

function Bekleyen({ isler, onGuncellendi, onDetay }) {
  const gosterilen = isler.slice(0, 3);
  return (
    <section className="bd-kart bd-isler" aria-label="Bekleyen işler">
      <div className="bd-baslik">
        <h3>Bekleyen işler</h3>
        <span>{isler.length ? `${isler.length} açık` : "temiz"}</span>
      </div>
      {isler.length === 0 ? (
        <div className="bd-isler-bos">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="var(--basarili)" strokeWidth="2" aria-hidden="true">
            <circle cx="12" cy="12" r="9" /><path d="M8 12.5l2.5 2.5L16 9.5" /></svg>
          Bu düğümde bekleyen iş yok
        </div>
      ) : gosterilen.map((o) => {
        const { baslik } = kisaBaslik(o);
        return (
          <article key={o.id} className="bd-is" style={{ "--renk": alarmMi(o) ? RENK.yuksek : RENK.orta }}>
            <div className="bd-is-ust">
              <i aria-hidden="true" />
              <button type="button" className="metin-btn bd-is-ad" onClick={() => onDetay(o)}>{baslik}</button>
              <span className="mono">{saatBicim(o.zaman)}</span>
            </div>
            <span className="bd-is-neden">{isNedeni(o)}</span>
            <div className="bd-is-eylem">
              <span className="bd-is-durum">{DURUM_AD[durumu(o)] ?? durumu(o)}</span>
              <DurumIlerlet olay={o} onGuncellendi={onGuncellendi} />
            </div>
          </article>
        );
      })}
      {isler.length > 3 && <a className="bd-daha" href="#olaylar">+{isler.length - 3} iş daha · Olaylar'da gör →</a>}
    </section>
  );
}

function SonYirmiDort({ dugum, olaylar, simdiSn, limitDolu }) {
  const bas = simdiSn - GUN_SN;
  const enEski = olaylar.length ? olaylar[olaylar.length - 1].zaman : bas;
  const kapsam = limitDolu && enEski > bas ? enEski : bas;
  const gun = olaylar.filter((o) => o.dugum === dugum && o.zaman >= bas);
  const yuzde = (t) => `${((t - bas) / GUN_SN) * 100}%`;

  const kutu = Array(96).fill(0);
  gun.forEach((o) => { if (o.sensor === "hareket") kutu[Math.min(95, Math.floor((o.zaman - bas) / 900))] += 1; });
  const enCok = Math.max(...kutu, 1);
  // gece (22:00–07:00) dilimleri
  const geceler = [];
  for (let i = 0; i < 96; i++) {
    if (!geceMi(bas + i * 900 + 450)) continue;
    const son = geceler[geceler.length - 1];
    if (son && son[1] === i) son[1] = i + 1; else geceler.push([i, i + 1]);
  }
  const geceKatmani = () => geceler.map(([a, b]) => (
    <span key={a} className="bd-gece" style={{ left: `${(a / 96) * 100}%`, width: `${((b - a) / 96) * 100}%` }} />
  ));
  const etiketler = [];
  for (let t = Math.ceil(bas / 3600) * 3600; t <= simdiSn; t += 3600) {
    if (new Date(t * 1000).getHours() % 6 === 0 && simdiSn - t > 1.5 * 3600 && t - bas > 1.2 * 3600) etiketler.push(t);
  }
  const seritler = [
    { ad: "Alarm", renk: RENK.yuksek, olay: gun.filter(alarmMi), buyuk: true },
    { ad: "Ağ tanığı", renk: RENK.tanik, olay: gun.filter((o) => TANIK_TURLERI.includes(o.sensor)) },
    { ad: "Bağlantı", renk: RENK.kritik, olay: gun.filter(kopmaMi) },
  ];
  const sayilar = [
    { ad: "hareket", sayi: gun.filter((o) => o.sensor === "hareket").length },
    { ad: "alarm", sayi: seritler[0].olay.length, renk: RENK.yuksek },
    { ad: "uyuşmazlık", sayi: seritler[1].olay.length, renk: RENK.orta },
    { ad: "kopma", sayi: seritler[2].olay.length, renk: RENK.kritik },
  ];

  return (
    <section className="bd-kart bd-gun" aria-label="Son 24 saat">
      <div className="bd-baslik">
        <h3>Son 24 saat</h3>
        <div className="bd-gun-sayilar">
          {sayilar.map((s) => (
            <span key={s.ad}><b style={{ color: s.sayi ? s.renk : undefined }}>{s.sayi}</b>{s.ad}</span>
          ))}
        </div>
      </div>
      <div className="bd-serit">
        <span className="bd-serit-ad">Hareket</span>
        <div className="bd-hist">
          {geceKatmani()}
          {kapsam > bas && <span className="bd-bilinmez" style={{ width: yuzde(kapsam) }} />}
          {kutu.map((v, i) => (
            <span key={i} className={v / enCok > 0.6 ? "bd-hist-cubuk dolu" : "bd-hist-cubuk"}
              style={{ height: `${v ? Math.max(8, (v / enCok) * 100) : 0}%` }}
              title={v ? `${saatBicim(bas + i * 900).slice(0, 5)} · ${v} hareket` : undefined} />
          ))}
        </div>
        {seritler.map((s) => (
          <div key={s.ad} className="bd-serit-satir">
            <span className="bd-serit-ad">{s.ad}</span>
            <div className="bd-hat" style={{ "--renk": s.renk }}>
              {geceKatmani()}
              {kapsam > bas && <span className="bd-bilinmez" style={{ width: yuzde(kapsam) }} />}
              {s.olay.map((o) => (
                <span key={o.id} className={s.buyuk ? "bd-nokta buyuk" : "bd-nokta"}
                  style={{ left: `clamp(6px, ${((o.zaman - bas) / GUN_SN) * 100}%, calc(100% - 6px))` }}
                  title={`${saatBicim(o.zaman).slice(0, 5)} · ${kisaBaslik(o).baslik}`} />
              ))}
            </div>
          </div>
        ))}
        <span />
        <div className="bd-eksen mono">
          {geceler.filter(([a, b]) => b - a >= 8).map(([a, b]) => (
            <span key={`g${a}`} className="bd-eksen-gece" style={{ left: `${((a + b) / 2 / 96) * 100}%` }}>gece</span>
          ))}
          {etiketler.map((t) => <span key={t} style={{ left: yuzde(t) }}>{saatBicim(t).slice(0, 5)}</span>)}
          <span className="sag">şimdi</span>
        </div>
      </div>
      {kapsam > bas && <span className="bd-not">Taralı bölge: panel son kayıtları tutar, {saatBicim(kapsam).slice(0, 5)} öncesi burada yok.</span>}
    </section>
  );
}

function Gunluk({ olaylar, onDetay }) {
  return (
    <section className="bd-kart bd-gunluk" aria-label="Olay günlüğü">
      <div className="bd-baslik">
        <h3>Olay günlüğü</h3>
        <a href="#olaylar">Tümü Olaylar'da →</a>
      </div>
      {olaylar.length === 0 ? <div className="bd-bos">Bu düğümde kayıtlı olay yok</div> : (
        <ul>
          {olaylar.slice(0, 8).map((o) => {
            const { baslik, ek } = kisaBaslik(o);
            const akis = akistaMi(o);
            const dr = akis ? durumu(o) : "bilgi";
            const renk = kopmaMi(o) ? RENK.kritik : alarmMi(o) ? RENK.yuksek : TANIK_TURLERI.includes(o.sensor) ? RENK.tanik
              : o.sensor === "hareket" ? RENK.vurgu : akis ? RENK.orta : RENK.sessiz;
            return (
              <li key={o.id}>
                <button type="button" className="bd-satir" onClick={() => onDetay(o)}>
                  <span className="mono">{saatBicim(o.zaman).slice(0, 5)}</span>
                  <i style={{ background: renk }} aria-hidden="true" />
                  <span className="bd-satir-ad">{baslik}{ek && <span> · {ek}</span>}</span>
                  <span className={`bd-pill d-${dr}`}>{dr === "bilgi" ? "Bilgi" : DURUM_AD[dr] ?? dr}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function Cihaz({ sg, gecmis, bt, tn }) {
  const [sekme, setSekme] = useState("saglik");
  const son = sg?.son;
  const surum = son?.surum ?? null;
  const benzetim = surum?.startsWith("sahte");
  const rssiler = (gecmis ?? []).map((g) => g.rssi).filter((v) => v != null);
  const sinyalYol = yolYap(rssiler.map((v) => v + 100), 70, 300, 40);
  const seviye = son?.rssi != null ? sinyalSeviyesi(son.rssi) : null;
  const cubuk = son?.rssi == null ? 0 : son.rssi >= -55 ? 4 : son.rssi >= -67 ? 3 : son.rssi >= -75 ? 2 : 1;
  const degerler = [
    ["Çalışma süresi", calismaSuresi(son?.uptime)],
    ["Kopma (24 sa)", sg?.kopma_24s ?? "—", sg?.kopma_24s > 0],
    ["Mesaj hızı", sg ? `${sg.dakikadaki_mesaj} / dk` : "—"],
    ["Boş bellek", son?.bos_bellek == null ? "—" : `${Math.round(son.bos_bellek / 1024)} KB`],
    ["IP adresi", son?.ip ?? "—"],
    ["Son başlatma", son?.yeniden_baslatma ? YENIDEN_BASLATMA_AD[son.yeniden_baslatma] ?? son.yeniden_baslatma : "—"],
  ];
  const imzaRed = bt ? bt.imza_yok + bt.imza_gecersiz : null;
  const SEKMELER = [["saglik", "Sağlık"], ["donanim", "Donanım"], ["guvenlik", "Güvenlik"]];

  return (
    <section className="bd-kart bd-cihaz" aria-label="Cihaz">
      <div className="bd-baslik">
        <h3>Cihaz</h3>
        <div className="bd-sekmeler" role="tablist" aria-label="Cihaz bilgisi">
          {SEKMELER.map(([id, ad]) => (
            <button key={id} type="button" role="tab" aria-selected={sekme === id}
              className={sekme === id ? "secili" : ""} onClick={() => setSekme(id)}>{ad}</button>
          ))}
        </div>
      </div>

      {sekme === "saglik" && (sg ? (
        <div className="bd-saglik">
          <div className="bd-sinyal">
            <span className="bd-cubuklar" aria-hidden="true">
              {[1, 2, 3, 4].map((i) => <i key={i} className={i <= cubuk ? "dolu" : ""} style={{ height: `${i * 25}%` }} />)}
            </span>
            <b>{son?.rssi ?? "—"}</b>
            <span>dBm · {seviye?.ad?.toLocaleLowerCase("tr-TR") ?? "sinyal yok"}</span>
          </div>
          {rssiler.length > 1 && (
            <svg className="bd-sinyal-grafik" viewBox="0 0 300 40" preserveAspectRatio="none" role="img" aria-label="Son 1 saat sinyal">
              <path d={sinyalYol} vectorEffect="non-scaling-stroke" />
            </svg>
          )}
          <dl>
            {degerler.map(([ad, v, kotu]) => (
              <div key={ad}><dt>{ad}</dt><dd className={kotu ? "mono kotu" : "mono"}>{v}</dd></div>
            ))}
          </dl>
        </div>
      ) : <div className="bd-bos">Cihaz sağlığı bilgisi yok</div>)}

      {sekme === "donanim" && (
        <div className="bd-donanim">
          <span className="bd-donanim-kart">
            {benzetim ? "Benzetim düğümü (sahte_veri.py) · gerçek kartla aynı mesaj biçimi" : "LOLIN S2 Mini · ESP32-S2 · gerçek kart"}
          </span>
          <ul>
            {GPIO.map(([ad, model, pin]) => (
              <li key={ad} className={ad === "Ağ tanığı" && !tn?.rf_var ? "pasif" : ""}>
                <span>{ad}</span><span>{model}</span><span className="mono">{benzetim ? "—" : pin}</span>
              </li>
            ))}
          </ul>
          <span className="bd-donanim-alt mono">fw {surum ?? "—"} · {son?.ip ?? "IP yok"}</span>
        </div>
      )}

      {sekme === "guvenlik" && (
        <div className="bd-guvenlik">
          <span className="bd-guvenlik-not">
            Her mesaj HMAC-SHA256 ile imzalı, sayaç geri gidemez; TLS üzerinden gelir.
            {bt && <b className={bt.imza_zorunlu ? "iyi" : "uyari"}>{bt.imza_zorunlu ? " İmza zorunlu." : " İmza isteğe bağlı (geçiş dönemi)."}</b>}
          </span>
          <div className="bd-guvenlik-sayilar">
            {[["imzalı kabul", bt?.imzali, false], ["imza reddi", imzaRed, imzaRed > 0], ["tekrar oynatma", bt?.tekrar_oynatma, bt?.tekrar_oynatma > 0]]
              .map(([ad, v, kotu]) => (
                <div key={ad}><b className={kotu ? "kotu" : ""}>{v ?? "—"}</b><span>{ad}</span></div>
              ))}
          </div>
        </div>
      )}
    </section>
  );
}

const DURUM = {
  alarm: { ad: "Alarm", renk: "var(--kritik)" },
  ok: { ad: "Çevrimiçi", renk: "var(--basarili)" },
  off: { ad: "Çevrimdışı", renk: "var(--cevrimdisi-nokta)" },
  yok: { ad: "Veri yok", renk: "var(--cevrimdisi-nokta)" },
};

export default function BolgeDetayi({
  dugumler, secili, onSec, alarmdakiler, esik, dumanSon60, saglik, butunluk, taniklar,
  olaylar, acikAlarmlar, limitDolu, gece, simdiSn, onGuncellendi, onDetay,
}) {
  const d = dugumler.find((x) => x.id === secili);
  if (!d) return <div className="bd-kart bd-bos">Gösterilecek düğüm yok</div>;
  const durumBul = (x) => DURUM[alarmdakiler.has(x.id) ? "alarm" : x.veriYok ? "yok" : x.cevrimici ? "ok" : "off"];
  const sg = saglik.liste.find((x) => x.dugum === d.id);
  const bt = butunluk.find((x) => x.dugum === d.id);
  const tn = taniklar.find((x) => x.dugum === d.id);
  const acikIsler = acikAlarmlar.filter((o) => o.dugum === d.id).sort((a, b) => b.zaman - a.zaman);
  const dugumOlaylari = olaylar.filter((o) => o.dugum === d.id);

  return (
    <div className="bd">
      <Secici dugumler={dugumler} secili={d.id} onSec={onSec} durumBul={durumBul}
        acik={acikAlarmlar} olaylar={olaylar} simdiSn={simdiSn} />
      <div className="bd-ust-satir">
        <SuAn d={d} esik={esik} dumanSon60={dumanSon60} tn={tn} sg={sg} acikIsler={acikIsler}
          gece={gece} simdiSn={simdiSn} />
        <Bekleyen isler={acikIsler} onGuncellendi={onGuncellendi} onDetay={onDetay} />
      </div>
      <SonYirmiDort dugum={d.id} olaylar={olaylar} simdiSn={simdiSn} limitDolu={limitDolu} />
      <div className="bd-alt-satir">
        <Gunluk olaylar={dugumOlaylari} onDetay={onDetay} />
        <Cihaz key={d.id} sg={sg} gecmis={saglik.gecmis[d.id]} bt={bt} tn={tn} />
      </div>
    </div>
  );
}
