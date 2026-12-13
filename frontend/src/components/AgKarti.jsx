import { calismaSuresi, saatBicim } from "../hesaplar";

const GOSTERILEN = 12;

// Ağ nöbetçisi kartı: bilinen/bilinmeyen cihazlar. MAC'in son yarısı backend'de maskelenir
// (aa:bb:cc:xx:xx:xx); tam adres panele hiç gelmez.
export default function AgKarti({ ag, simdiSn }) {
  const sensor = ag?.sensor;
  const cihazlar = ag?.cihazlar ?? [];
  const cevrimici = Boolean(sensor?.cevrimici);
  const durumAd = !sensor?.son_gorulme ? "Veri yok" : cevrimici ? "Dinliyor" : "Çevrimdışı";
  const gecen = sensor?.son_gorulme ? Math.max(0, simdiSn - sensor.son_gorulme) : null;
  // Bilinmeyenler önce, sonra en son görülen
  const sirali = [...cihazlar].sort((a, b) =>
    (a.bilinen - b.bilinen) || (b.son_gorulme ?? 0) - (a.son_gorulme ?? 0));

  return (
    <section id="ag" className="saglik-bolum" aria-label="Ağ nöbetçisi">
      <div className="baslik-grup">
        <span className="bolum-baslik">Ağ</span>
        <span className="bolum-alt">
          Pasif ARP/DHCP dinleme · yeni cihaz T1200 · ARP zehirleme T1557.002 · tarama T1018
        </span>
      </div>
      <article className={cevrimici ? "kart saglik-kart" : "kart saglik-kart kopuk"}>
        <div className="saglik-ust">
          <div className="baslik-grup">
            <span className="bolum-baslik">Ağ nöbetçisi</span>
            <span className="bolum-alt">
              {sensor?.arayuz ? `${sensor.arayuz} · ${sensor.alt_ag ?? "alt ağ ?"}` : "Henüz bağlanmadı"}
              {sensor?.ogrenme ? " · öğrenme modu" : ""}
            </span>
          </div>
          <span className={cevrimici ? "saglik-durum acik" : "saglik-durum"}>{durumAd}</span>
        </div>

        <dl className="saglik-degerler ag-sayilar">
          <div className="saglik-deger">
            <dt>Bilinen</dt>
            <dd className="mono">{ag?.bilinen ?? 0}</dd>
          </div>
          <div className="saglik-deger">
            <dt>Bilinmeyen</dt>
            <dd className={ag?.bilinmeyen ? "mono vurgulu" : "mono"}>{ag?.bilinmeyen ?? 0}</dd>
          </div>
        </dl>

        {sirali.length === 0 ? (
          <div className="sinyal-grafik bos">Görülen cihaz yok</div>
        ) : (
          <ul className="ag-liste" aria-label="Görülen cihazlar">
            {sirali.slice(0, GOSTERILEN).map((c) => (
              <li key={`${c.mac}-${c.ip}-${c.ilk_gorulme}`}
                className={c.bilinen ? "ag-cihaz" : "ag-cihaz bilinmeyen"}>
                <span className={c.bilinen ? "ag-etiket" : "ag-etiket uyari"}>
                  {c.bilinen ? "Bilinen" : "Bilinmeyen"}
                </span>
                <span className="mono">{c.mac}</span>
                <span className="mono soluk">{c.ip ?? "—"}</span>
                <span className="kucuk-mono" title={`İlk görülme ${saatBicim(c.ilk_gorulme)}`}>
                  {c.son_gorulme ? saatBicim(c.son_gorulme) : "—"}
                </span>
              </li>
            ))}
          </ul>
        )}
        {sirali.length > GOSTERILEN && (
          <span className="saglik-alt">+{sirali.length - GOSTERILEN} cihaz daha</span>
        )}
        {gecen != null && (
          <span className="saglik-alt">Son mesaj {calismaSuresi(gecen)} önce</span>
        )}
      </article>
    </section>
  );
}
