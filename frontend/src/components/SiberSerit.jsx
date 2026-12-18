import { SENSOR_AD, SIBER_KATEGORI } from "../sabitler";
import { sureBicim, calismaSuresi } from "../hesaplar";

// "Siber-Fiziksel Durum" şeridi: son fiziksel sızma, son imza reddi, ağ nöbetçisi.
// Her hücre Siber-Fiziksel sayfasına götürür. Olay yoksa hücre "temiz" görünür.

const once = (simdiSn, zaman) => `${sureBicim(Math.max(0, simdiSn - zaman))} önce`;

function Hucre({ baslik, durum, metin, alt, ton }) {
  return (
    <a href="#siber" className={`serit-hucre ton-${ton}`}>
      <span className="serit-baslik">{baslik}</span>
      <span className="serit-durum">
        <span className="serit-nokta" aria-hidden="true" />
        {durum}
      </span>
      <span className="serit-metin">{metin}</span>
      {alt && <span className="serit-alt">{alt}</span>}
    </a>
  );
}

// olaylar: siber-fiziksel olayları da içeren birleşik liste (yeni → eski)
export default function SiberSerit({ olaylar, konumlar, ag, simdiSn }) {
  const sizma = olaylar.find((o) => o.sensor === "fiziksel_sizma");
  const ret = olaylar.find((o) => SIBER_KATEGORI[o.sensor] === "butunluk");
  const sensor = ag?.sensor;
  const dinliyor = Boolean(sensor?.cevrimici);
  const bilinmeyen = ag?.bilinmeyen ?? 0;
  const yakin = (o) => o && simdiSn - o.zaman < 3600;

  return (
    <section className="serit" aria-label="Siber-fiziksel durum">
      <div className="serit-ad">
        <span className="bolum-baslik">Siber-Fiziksel Durum</span>
        <span className="bolum-alt">Ağ + fiziksel ilişkilendirme</span>
      </div>
      <Hucre
        baslik="Son fiziksel sızma"
        ton={yakin(sizma) ? "kritik" : sizma ? "sessiz" : "temiz"}
        durum={sizma ? once(simdiSn, sizma.zaman) : "Kayıt yok"}
        metin={sizma ? `${sizma.dugum}${konumlar[sizma.dugum] ? ` · ${konumlar[sizma.dugum]}` : ""}`
          : "Hareket + yeni cihaz eşleşmesi görülmedi"}
        alt={sizma?.kural === "korelasyon_mesai_disi" ? "MESAİ DIŞI" : null}
      />
      <Hucre
        baslik="Son imza reddi"
        ton={yakin(ret) ? "kritik" : ret ? "sessiz" : "temiz"}
        durum={ret ? once(simdiSn, ret.zaman) : "Kayıt yok"}
        metin={ret ? `${ret.dugum} · ${SENSOR_AD[ret.sensor] ?? ret.sensor}`
          : "Tüm mesajlar imza ve sayaç denetiminden geçti"}
        alt={ret?.attack ? `ATT&CK ${ret.attack}` : null}
      />
      <Hucre
        baslik="Ağ nöbetçisi"
        ton={!dinliyor ? "sessiz" : bilinmeyen > 0 ? "kritik" : "temiz"}
        durum={!sensor?.son_gorulme ? "Veri yok" : dinliyor ? "Dinliyor" : "Çevrimdışı"}
        metin={sensor?.son_gorulme
          ? `${ag?.bilinen ?? 0} bilinen · ${bilinmeyen} bilinmeyen cihaz`
          : "Nöbetçi henüz bağlanmadı"}
        alt={sensor?.son_gorulme ? `son mesaj ${calismaSuresi(Math.max(0, simdiSn - sensor.son_gorulme))} önce` : null}
      />
    </section>
  );
}
