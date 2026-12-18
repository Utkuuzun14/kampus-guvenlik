import { useState } from "react";
import BosDurum from "./BosDurum";
import { IskeletSatirlar } from "./Iskelet";
import { SEVIYE_AD, SENSOR_KISA, BILESIK_ETIKET } from "../sabitler";
import { seviyeAnahtari, tarihSaatBicim, akistaMi } from "../hesaplar";
import DurumRozeti from "./DurumRozeti";
import DurumIlerlet from "./DurumIlerlet";
import KuralRozeti from "./KuralRozeti";
import AttackRozeti from "./AttackRozeti";
import OlayTanikRozeti from "./OlayTanikRozeti";
import BilesikEtiket from "./BilesikEtiket";

const FILTRELER = [
  ["hepsi", "Tümü"],
  ["kritik", "Kritik"],
  ["yuksek", "Yüksek"],
  ["orta", "Orta"],
  ["uyari", "Uyarı"],
  ["bilgi", "Bilgi"],
];

// Bugünkü olaylar yalnızca saatle, eskiler gün.ay ile gösterilir (tarihSaatBicim).
// Orta+ olaylarda Durum kolonunda rozet ve sıradaki adımın butonu; açıklama detayı açar.
export default function OlayTablosu({ olaylar, filtre, onFiltre, simdi, onGuncellendi, onDetay, yukleniyor }) {
  const [arama, setArama] = useState("");
  // Filtre mantığı öncekiyle aynı: seviye birebir eşleşmeli. Arama yalnızca görünümü
  // süzer (düğüm, konum değil sensör adı ya da açıklama içinde geçen metin).
  const aranan = arama.trim().toLocaleLowerCase("tr-TR");
  const satirlar = olaylar
    .filter((o) => filtre === "hepsi" || o.seviye === filtre)
    .filter((o) => !aranan || [o.dugum, o.mesaj, SENSOR_KISA[o.sensor] ?? o.sensor]
      .some((v) => String(v ?? "").toLocaleLowerCase("tr-TR").includes(aranan)));

  return (
    <section id="olaylar" className="kart panel-kart">
      <div className="tablo-ust">
        <div className="tablo-baslik">
          <span className="bolum-baslik">Olay kayıtları</span>
          <span className="kucuk-mono">{satirlar.length} kayıt</span>
        </div>
        <input type="search" className="tablo-arama" value={arama}
          onChange={(e) => setArama(e.target.value)}
          placeholder="Düğüm, sensör ya da açıklama ara" aria-label="Olaylarda ara" />
        <div className="filtreler" role="group" aria-label="Seviye filtresi">
          {FILTRELER.map(([anahtar, ad]) => (
            <button
              key={anahtar}
              type="button"
              className={filtre === anahtar ? "filtre-btn aktif" : "filtre-btn"}
              aria-pressed={filtre === anahtar}
              onClick={() => onFiltre(anahtar)}
            >
              {ad}
            </button>
          ))}
        </div>
      </div>

      <div className="tablo-sarmal">
        <table className="olay-tablo">
          <thead>
            <tr>
              <th>Zaman</th>
              <th>Düğüm</th>
              <th>Sensör</th>
              <th>Değer</th>
              <th>Seviye</th>
              <th>Durum</th>
              <th>Açıklama</th>
            </tr>
          </thead>
          <tbody>
            {satirlar.length === 0 && (
              <tr>
                <td colSpan="7" className="bos">
                  {yukleniyor ? <IskeletSatirlar adet={6} etiket="Olaylar yükleniyor" />
                    : olaylar.length === 0
                      ? <BosDurum baslik="Henüz olay yok" alt="Düğümlerden olay geldikçe burada listelenir." />
                      : aranan
                        ? <BosDurum ton="notr" baslik="Eşleşen olay yok" alt="Aramayı ya da seviye filtresini değiştirin." kucuk />
                        : <BosDurum ton="notr" baslik="Bu seviyede olay yok" alt="Başka bir seviye filtresi seçin." kucuk />}
                </td>
              </tr>
            )}
            {satirlar.map((o, i) => {
              const s = seviyeAnahtari(o.seviye);
              return (
                <tr key={o.id ?? i}
                  className={[`sv-${s ?? "bilinmeyen"}`, BILESIK_ETIKET[o.sensor] && "satir-teyit"].filter(Boolean).join(" ")}>
                  <td className="mono soluk" title={new Date(o.zaman * 1000).toLocaleString("tr-TR")}>
                    {tarihSaatBicim(o.zaman, simdi)}
                  </td>
                  <td className="mono">{o.dugum}</td>
                  <td>{SENSOR_KISA[o.sensor] ?? o.sensor}</td>
                  <td className="mono">{o.deger ?? "—"}</td>
                  <td>
                    <span className={s ? `rozet rozet-${s}` : "rozet rozet-bilinmeyen"}>
                      {s ? SEVIYE_AD[s] : o.seviye}
                    </span>
                  </td>
                  <td>
                    {akistaMi(o) ? (
                      <div className="tablo-durum">
                        <DurumRozeti olay={o} />
                        <DurumIlerlet olay={o} onGuncellendi={onGuncellendi} />
                      </div>
                    ) : (
                      <span className="kucuk-mono" title="Bu seviye operatör akışına girmez">otomatik</span>
                    )}
                  </td>
                  <td className="aciklama">
                    <div className="aciklama-ic">
                      <BilesikEtiket olay={o} />
                      <KuralRozeti kural={o.kural} />
                      <AttackRozeti olay={o} />
                      <OlayTanikRozeti olay={o} />
                      <button type="button" className="metin-btn" onClick={() => onDetay(o)}>
                        {o.mesaj}
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
