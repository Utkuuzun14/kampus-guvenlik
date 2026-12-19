import { useState } from "react";
import AttackRozeti from "./AttackRozeti";
import BosDurum from "./BosDurum";
import { apiFetch } from "../api";
import { saatBicim, tarihSaatBicim, seviyeAnahtari } from "../hesaplar";
import { SENSOR_AD, SEVIYE_AD, SIBER_KATEGORI, SIBER_KATEGORI_AD } from "../sabitler";

const GOSTERILEN = 40;
const FILTRELER = ["hepsi", "ag", "sizma", "butunluk", "supheli", "tanik"];

// Siber-fiziksel zaman çizelgesi: ağ olayları, fiziksel sızmalar, imza/tekrar retleri ve
// şüpheli veri tek listede, ATT&CK etiketleriyle. Üstte düğüm başına bütünlük sayaçları
// (/api/butunluk). Admin, NVS'i silinen kartın imza sayacını sıfırlayabilir.
export default function SiberFiziksel({ olaylar, butunluk, konumlar, admin, simdi, onDetay,
  onButunlukYenile }) {
  const [filtre, setFiltre] = useState("hepsi");
  const [mesaj, setMesaj] = useState(null);

  const ilgili = olaylar.filter((o) => SIBER_KATEGORI[o.sensor]);
  const sayilar = Object.fromEntries(FILTRELER.map((f) => [
    f, f === "hepsi" ? ilgili.length : ilgili.filter((o) => SIBER_KATEGORI[o.sensor] === f).length,
  ]));
  const gorunen = ilgili
    .filter((o) => filtre === "hepsi" || SIBER_KATEGORI[o.sensor] === filtre)
    .slice(0, GOSTERILEN);
  // ATT&CK kapsamı: listede görülen teknikler ve adetleri
  const teknikler = Object.entries(ilgili.reduce((acc, o) => {
    if (o.attack) acc[o.attack] = { ad: o.attack_ad, n: (acc[o.attack]?.n ?? 0) + 1 };
    return acc;
  }, {})).sort((a, b) => b[1].n - a[1].n);

  const sifirla = async (dugum) => {
    if (!window.confirm(`${dugum} için imza sayacı sıfırlansın mı? Yalnızca kartın NVS'i ` +
      "silindiyse ya da sayaç bir betik yüzünden ileri atıldıysa gerekir. Sıfırlamadan " +
      "sonraki ilk mesaj yeni başlangıç kabul edilir.")) return;
    const cevap = await apiFetch(`/api/butunluk/${encodeURIComponent(dugum)}/sayac`,
      { method: "DELETE" }).catch(() => null);
    setMesaj(cevap?.ok ? `${dugum} imza sayacı sıfırlandı.` : `Sıfırlanamadı (${cevap?.status ?? "ağ hatası"}).`);
    onButunlukYenile?.();
  };

  return (
    <section id="siber-fiziksel" className="saglik-bolum" aria-label="Siber-fiziksel olaylar">
      <div className="sf-izgara">
        <article className="kart sf-imza-kart" aria-label="Mesaj bütünlüğü">
          <div className="baslik-grup">
            <span className="bolum-baslik">Mesaj bütünlüğü</span>
            <span className="bolum-alt">HMAC-SHA256 + sayaç · backend açıldığından beri</span>
          </div>
          {(butunluk ?? []).length === 0 ? (
            <div className="sinyal-grafik bos">Henüz mesaj yok</div>
          ) : (
            <div className="sf-tablo-sar">
            <table className="sf-tablo">
              <thead>
                <tr>
                  <th scope="col">Düğüm</th>
                  <th scope="col" title="İmzası doğrulanıp kabul edilen">İmzalı</th>
                  <th scope="col" title="İmzasız ama düğümde imza zorunlu değil">İmzasız</th>
                  <th scope="col" title="imza_yok + imza_gecersiz">İmza reddi</th>
                  <th scope="col">Tekrar</th>
                  {admin && <th scope="col">İşlem</th>}
                </tr>
              </thead>
              <tbody>
                {butunluk.map((d) => {
                  const imzaRed = d.imza_yok + d.imza_gecersiz;
                  return (
                    <tr key={d.dugum}>
                      <th scope="row">
                        <span className="mono">{d.dugum}</span>
                        <span className={d.imza_zorunlu ? "sf-zorunlu" : "sf-zorunlu kapali"}
                          title={d.imza_zorunlu ? "İmzasız mesaj reddedilir"
                            : "Geçiş dönemi: imzasız mesaj kabul ediliyor"}>
                          {d.imza_zorunlu ? "zorunlu" : "isteğe bağlı"}
                        </span>
                      </th>
                      <td className="mono">{d.imzali}</td>
                      <td className={d.imzasiz ? "mono vurgulu" : "mono"}>{d.imzasiz}</td>
                      <td className={imzaRed ? "mono tehlike" : "mono"}>{imzaRed}</td>
                      <td className={d.tekrar_oynatma ? "mono tehlike" : "mono"}>{d.tekrar_oynatma}</td>
                      {admin && (
                        <td>
                          <button type="button" className="sf-sifirla"
                            title="Kartın NVS'i silindiyse imza sayacını sıfırla"
                            onClick={() => sifirla(d.dugum)}>Sayacı sıfırla</button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            </div>
          )}
          {mesaj && <span className="saglik-alt" role="status">{mesaj}</span>}
        </article>

        <article className="kart sf-kapsam" aria-label="ATT&CK kapsamı">
          <div className="baslik-grup">
            <span className="bolum-baslik">ATT&amp;CK</span>
            <span className="bolum-alt">Son {ilgili.length} olayda görülen teknikler</span>
          </div>
          {teknikler.length === 0 ? (
            <div className="sinyal-grafik bos">Teknik yok</div>
          ) : (
            <ul className="sf-teknikler">
              {teknikler.map(([kimlik, t]) => (
                <li key={kimlik}>
                  <AttackRozeti olay={{ attack: kimlik, attack_ad: t.ad }} />
                  <span className="sf-teknik-ad">{t.ad ?? ""}</span>
                  <span className="mono soluk">{t.n}</span>
                </li>
              ))}
            </ul>
          )}
        </article>
      </div>

      <article className="kart sf-cizelge" aria-label="Siber-fiziksel zaman çizelgesi">
        <div className="sf-cizelge-ust">
        <div className="baslik-grup">
          <span className="bolum-baslik">Zaman çizelgesi</span>
          <span className="bolum-alt">Ağ, fiziksel sızma, imza/tekrar retleri, şüpheli veri ve ağ tanığı tek akışta</span>
        </div>
        <div className="sf-filtreler" role="group" aria-label="Olay türü">
          {FILTRELER.map((f) => (
            <button key={f} type="button" aria-pressed={filtre === f}
              className={filtre === f ? "sf-filtre secili" : "sf-filtre"}
              onClick={() => setFiltre(f)}>
              {SIBER_KATEGORI_AD[f]} <span className="mono">{sayilar[f]}</span>
            </button>
          ))}
        </div>
        </div>
        {gorunen.length === 0 ? (
          <BosDurum baslik={filtre === "hepsi" ? "Siber-fiziksel olay yok" : "Bu türde olay yok"}
            alt="Ağ, sızma, imza ve şüpheli veri olayları burada zaman sırasıyla görünür." />
        ) : (
          <ol className="sf-liste">
            {gorunen.map((o) => {
              const kategori = SIBER_KATEGORI[o.sensor];
              return (
                <li key={o.id} className={`sf-olay sf-${kategori}`}>
                  <time className="mono sf-zaman" dateTime={new Date(o.zaman * 1000).toISOString()}
                    title={saatBicim(o.zaman)}>
                    {tarihSaatBicim(o.zaman, simdi)}
                  </time>
                  <span className="sf-nokta" aria-hidden="true" />
                  <button type="button" className="sf-govde" onClick={() => onDetay(o)}
                    aria-label={`${SENSOR_AD[o.sensor] ?? o.sensor}, ayrıntı`}>
                    <span className="sf-ust">
                      <span className="sf-tur">{SIBER_KATEGORI_AD[kategori]}</span>
                      <span className="sf-baslik">{SENSOR_AD[o.sensor] ?? o.sensor}</span>
                      <span className={`rozet rozet-${seviyeAnahtari(o.seviye)}`}>
                        {SEVIYE_AD[seviyeAnahtari(o.seviye)] ?? o.seviye}
                      </span>
                    </span>
                    <span className="sf-mesaj">{o.mesaj}</span>
                    <span className="sf-alt mono">
                      {o.dugum}{konumlar[o.dugum] ? ` · ${konumlar[o.dugum]}` : ""}
                    </span>
                  </button>
                  <span className="sf-attack"><AttackRozeti olay={o} /></span>
                </li>
              );
            })}
          </ol>
        )}
        {ilgili.length > GOSTERILEN && filtre === "hepsi" && (
          <span className="saglik-alt">Son {GOSTERILEN} olay gösteriliyor</span>
        )}
      </article>
    </section>
  );
}
