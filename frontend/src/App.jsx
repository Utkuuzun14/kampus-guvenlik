import { useState, useEffect, useRef } from "react";
import "./App.css";
import "./styles/kabuk.css";
import "./styles/genel.css";
import "./styles/sayfalar.css";
import Ray from "./components/Ray";
import UstBar from "./components/UstBar";
import AlarmBandi from "./components/AlarmBandi";
import OzetKartlari from "./components/OzetKartlari";
import KpiKartlari from "./components/KpiKartlari";
import DagilimKarti from "./components/DagilimKarti";
import { KpiSeridi } from "./components/KpiKart";
import { kampusKartlari, siberKartlari, olayKartlari, cihazKartlari } from "./components/SayfaKpi";
import CanliAkis from "./components/CanliAkis";
import SiberSerit from "./components/SiberSerit";
import BaglantiSeridi from "./components/BaglantiSeridi";
import { Iskelet } from "./components/Iskelet";
import KampusIkizi from "./components/KampusIkizi";
import VeriHatti from "./components/VeriHatti";
import KampusHaritasi from "./components/KampusHaritasi";
import DumanGostergesi from "./components/DumanGostergesi";
import OlayAkisi from "./components/OlayAkisi";
import IsiHaritasi from "./components/IsiHaritasi";
import SeviyeDagilimi from "./components/SeviyeDagilimi";
import OlayTablosu from "./components/OlayTablosu";
import OlayDetay from "./components/OlayDetay";
import GirisEkrani from "./components/GirisEkrani";
import Kullanicilar from "./components/Kullanicilar";
import CihazSagligi from "./components/CihazSagligi";
import AgKarti from "./components/AgKarti";
import SiberFiziksel from "./components/SiberFiziksel";
import TanikKarti from "./components/TanikKarti";
import useDugumler, { useDumanSerisi } from "./hooks/useDugumler";
import { useMudahaleIstatistigi, olayGetir } from "./hooks/useOlayDurumu";
import useCihazSagligi from "./hooks/useCihazSagligi";
import useAg from "./hooks/useAg";
import useButunluk from "./hooks/useButunluk";
import useTanik, { tanikRozeti } from "./hooks/useTanik";
import useGuvenlikModu from "./hooks/useGuvenlikModu";
import useOturum from "./hooks/useOturum";
import useSayfa from "./hooks/useSayfa";
import useSunum from "./hooks/useSunum";
import { apiFetch, oturumDusur, wsAdresi, WS_YETKISIZ } from "./api";
import {
  ESIK_DUMAN_VARSAYILAN, TEHDIT_PENCERE_SN, SIBER_KATEGORI, FIZIKSEL_SIZMA, SENSOR_AD, haritadaMi,
} from "./sabitler";
import {
  seviyeAnahtari, tehditHesapla, pencereIcinde, acikMi, bantOlayi, olayGuncelle, tehditteMi,
} from "./hesaplar";

const ANALITIK_LIMIT = 1000;
const ACIK_LIMIT = 200;

// Oturum yoksa giriş ekranı, varsa panel. Kullanıcı değişince panel sıfırdan kurulur.
function App() {
  const { oturum, giris, cikis } = useOturum();
  const [sunum, sunumDegistir] = useSunum(); // giriş ekranında da geçerli (P tuşu)
  if (oturum === undefined) return <div className="oturum-bekle">Sunucuya bağlanılıyor…</div>;
  if (!oturum) return <GirisEkrani onGiris={giris} />;
  return <Panel key={oturum.kullanici.kullanici_adi} kullanici={oturum.kullanici} onCikis={cikis}
    sunum={sunum} onSunum={sunumDegistir} />;
}

function Panel({ kullanici, onCikis, sunum, onSunum }) {
  const admin = kullanici.rol === "admin";
  const sayfa = useSayfa();
  const [kullanicilarAcik, setKullanicilarAcik] = useState(false);
  const [olaylar, setOlaylar] = useState([]);
  const [analitik, setAnalitik] = useState([]); // ısı haritası, özet kartları vb. için geniş liste
  const [hata, setHata] = useState(null);
  const [baglanti, setBaglanti] = useState("baglaniyor"); // canli | kopuk | baglaniyor
  const [durum, setDurum] = useState(null);
  const [apiDurum, setApiDurum] = useState("bekliyor"); // ok | hata | bekliyor
  const [mqttDurum, setMqttDurum] = useState("bekliyor"); // backend ↔ broker: ok | hata | bekliyor
  const [dbDurum, setDbDurum] = useState("bekliyor"); // ok | hata | bekliyor
  const [filtre, setFiltre] = useState("hepsi");
  const [acikAlarmlar, setAcikAlarmlar] = useState([]); // çözülmemiş olaylar, zaman penceresiz
  const [seciliOlay, setSeciliOlay] = useState(null); // detay penceresindeki olay
  const [seciliDugum, setSeciliDugum] = useState(null);
  const [ikizAci, setIkizAci] = useState("gd"); // dijital ikiz kamera açısı: gd | dogu
  const [simdi, setSimdi] = useState(() => new Date());
  const wsRef = useRef(null);
  const yenidenBaglanRef = useRef(null);
  const [istatistik, istatistikYenile] = useMudahaleIstatistigi();
  const mod = useGuvenlikModu();
  const saglik = useCihazSagligi();
  const agDurumu = useAg();
  const butunluk = useButunluk();
  const tanik = useTanik();

  // Detaydaki ilişkili olay bağlantısı: listede varsa oradan, yoksa API'den
  const iliskiliAc = async (id) => {
    const kayit = await olayGetir(id);
    if (kayit) setSeciliOlay(kayit);
  };

  // Durum güncellemesi (PATCH yanıtı veya WS "olay_guncelleme"): tüm listelerde yerinde
  const guncellemeUygula = (yeni) => {
    setOlaylar((l) => olayGuncelle(l, yeni));
    setAnalitik((l) => olayGuncelle(l, yeni));
    setAcikAlarmlar((l) => {
      if (!acikMi(yeni)) return l.filter((o) => o.id !== yeni.id);
      return l.some((o) => o.id === yeni.id) ? olayGuncelle(l, yeni) : [yeni, ...l];
    });
    setSeciliOlay((s) => (s && s.id === yeni.id ? { ...s, ...yeni } : s));
    istatistikYenile();
  };

  // Başlangıçta geçmiş olayları REST ile çek
  const olaylariGetir = async () => {
    try {
      const cevap = await apiFetch(`/api/olaylar?limit=50`);
      if (!cevap.ok) throw new Error("Sunucu hatası: " + cevap.status);
      const veri = await cevap.json();
      setOlaylar(veri);
      setHata(null);
      setDbDurum("ok");
    } catch (e) {
      setHata(e.message);
      setDbDurum("hata");
    }
  };

  // Analitik için daha geniş olay listesi (dakikada bir yenilenir)
  const analitikGetir = async () => {
    try {
      const cevap = await apiFetch(`/api/olaylar?limit=${ANALITIK_LIMIT}`);
      if (!cevap.ok) throw new Error("Sunucu hatası: " + cevap.status);
      setAnalitik(await cevap.json());
      setDbDurum("ok");
    } catch {
      setDbDurum("hata");
    }
  };

  // Açık alarmlar: alarm bandı ve "Açık alarm" kartı (eski açık alarmlar da dahil)
  const acikGetir = async () => {
    try {
      const cevap = await apiFetch(`/api/olaylar?durum=acik&limit=${ACIK_LIMIT}`);
      if (cevap.ok) setAcikAlarmlar(await cevap.json());
    } catch {
      // sessiz geç
    }
  };

  const durumGetir = async () => {
    try {
      const cevap = await apiFetch(`/api/durum`);
      if (cevap.ok) setDurum(await cevap.json());
    } catch {
      // sessiz geç
    }
  };

  const saglikGetir = async () => {
    try {
      const cevap = await apiFetch(`/api/saglik`);
      setApiDurum(cevap.ok ? "ok" : "hata");
      const saglik = cevap.ok ? await cevap.json() : null;
      setMqttDurum(saglik?.mqtt === "bagli" ? "ok" : saglik?.mqtt === "kopuk" ? "hata" : "bekliyor");
    } catch {
      setApiDurum("hata");
      setMqttDurum("bekliyor"); // backend yoksa broker durumu bilinmiyor
    }
  };

  // WebSocket bağlantısı kur (canlı olaylar)
  const wsBaglan = (kapatildiRef) => {
    try {
      const ws = new WebSocket(wsAdresi());
      wsRef.current = ws;

      ws.onopen = () => {
        setBaglanti("canli");
        saglik.yenile();
        agDurumu.yenile();
        tanik.yenile();
        mod.yenile(); // kopukken kaçan mod değişikliği
      };

      ws.onmessage = (olay) => {
        try {
          const mesaj = JSON.parse(olay.data);
          if (mesaj.tip === "olay" && mesaj.veri) {
            setOlaylar((oncekiler) => [mesaj.veri, ...oncekiler].slice(0, 50));
            setAnalitik((oncekiler) => [mesaj.veri, ...oncekiler].slice(0, ANALITIK_LIMIT));
            if (acikMi(mesaj.veri)) {
              setAcikAlarmlar((oncekiler) => [mesaj.veri, ...oncekiler].slice(0, ACIK_LIMIT));
              istatistikYenile();
            }
          } else if (mesaj.tip === "olay_guncelleme" && mesaj.veri) {
            guncellemeUygula(mesaj.veri);
          } else if (mesaj.tip === "saglik" && mesaj.veri) {
            saglik.uygula(mesaj.veri);
          } else if (mesaj.tip === "ag" && mesaj.veri) {
            agDurumu.uygula(mesaj.veri);
          } else if (mesaj.tip === "tanik" && mesaj.veri) {
            tanik.uygula(mesaj.veri);
          } else if (mesaj.tip === "mod" && mesaj.veri) {
            mod.uygula(mesaj.veri);
          }
        } catch (e) {
          console.error("WS mesaj çözme hatası:", e);
        }
      };

      ws.onclose = (kapanis) => {
        setBaglanti("kopuk");
        // Token geçersiz/süresi dolmuş: yeniden denemek yerine giriş ekranına dön
        if (kapanis.code === WS_YETKISIZ) {
          oturumDusur();
          return;
        }
        if (!kapatildiRef.value) {
          yenidenBaglanRef.current = setTimeout(
            () => wsBaglan(kapatildiRef),
            3000
          );
        }
      };

      ws.onerror = () => {
        setBaglanti("kopuk");
        ws.close();
      };
    } catch {
      setBaglanti("kopuk");
    }
  };

  useEffect(() => {
    olaylariGetir();
    analitikGetir();
    acikGetir();
    durumGetir();
    saglikGetir();
    const durumZaman = setInterval(() => {
      durumGetir();
      saglikGetir();
    }, 5000);
    const analitikZaman = setInterval(() => {
      analitikGetir();
      acikGetir();
    }, 60000);
    const kapatildiRef = { value: false };
    wsBaglan(kapatildiRef);
    return () => {
      kapatildiRef.value = true;
      clearInterval(durumZaman);
      clearInterval(analitikZaman);
      if (yenidenBaglanRef.current) clearTimeout(yenidenBaglanRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  // Canlı saat (yalnızca görünüm; 5 dk'lık pencereler de buna göre kayar)
  useEffect(() => {
    const saatZaman = setInterval(() => setSimdi(new Date()), 1000);
    return () => clearInterval(saatZaman);
  }, []);

  // ---- Türetilmiş görünüm verileri ----
  const simdiSn = Math.floor(simdi.getTime() / 1000);
  const kaynak = analitik.length >= olaylar.length ? analitik : olaylar;
  const esik = durum?.esik_duman ?? ESIK_DUMAN_VARSAYILAN;

  // Düğüm listesi /api/dugumler'den (alarm üretmemiş ve hiç veri göndermemiş düğümler dahil)
  const { dugumler: dugumListesi, cevrimiciGecmis } = useDugumler(simdiSn);
  const dugumOzet = {
    toplam: dugumListesi.length,
    cevrimici: dugumListesi.filter((d) => d.cevrimici).length,
    cevrimdisi: dugumListesi.filter((d) => !d.cevrimici && !d.veriYok).map((d) => d.id),
    veriYok: dugumListesi.filter((d) => d.veriYok).map((d) => d.id),
  };
  const konumlar = Object.fromEntries(dugumListesi.map((d) => [d.id, d.konum]));

  // Son 5 dk'da çözülmemiş kritik olayı olan düğümler haritada alarm gösterir
  const alarmdakiler = new Set(
    pencereIcinde(kaynak, simdiSn, TEHDIT_PENCERE_SN)
      .filter((o) => seviyeAnahtari(o.seviye) === "kritik" && tehditteMi(o))
      .map((o) => o.dugum)
  );
  // Gösterge ve harita detayı yalnızca haritadaki (konumu tanımlı) düğümler için.
  // Seçim yoksa: önce alarmdaki düğüm, yoksa ilk düğüm
  const haritadakiler = dugumListesi.map((d) => d.id).filter(haritadaMi);
  const gosterilenDugum =
    (seciliDugum && haritadakiler.includes(seciliDugum) && seciliDugum) ||
    haritadakiler.find((id) => alarmdakiler.has(id)) ||
    haritadakiler[0] ||
    null;
  // Gösterge ve küçük grafik haritada seçili düğümü gösterir. Gösterge değeri,
  // detay kartıyla aynı son ölçüm (/api/dugumler); grafik onun geçmişi.
  const sonDuman = dugumListesi.find((d) => d.id === gosterilenDugum)?.duman ?? null;
  const dumanSeri = useDumanSerisi(gosterilenDugum, sonDuman);
  const dumanSon60 = dumanSeri.filter((o) => simdiSn - o.zaman <= 60);

  const tehdit = tehditHesapla(kaynak, simdiSn);
  const yukleniyor = dbDurum === "bekliyor"; // ilk olay listesi henüz gelmedi
  // Siber-fiziksel çizelge: canlı liste (WS) + geniş liste birleşik, yeni → eski
  const siberOlaylar = [...new Map([...analitik, ...olaylar].map((o) => [o.id, o])).values()]
    .sort((a, b) => b.zaman - a.zaman || b.id - a.id);
  const bant = bantOlayi(acikAlarmlar);

  // Dijital ikizde saldırı izi: son 5 dk'da çözülmemiş fiziksel sızma (ya da şüphesi) → hedef düğüm ve
  // ilişkili "yeni cihaz" olayındaki maskeli MAC (backend aa:bb:cc:xx:xx:xx biçiminde yazar)
  const sizmaAktif = pencereIcinde(kaynak, simdiSn, TEHDIT_PENCERE_SN)
    .find((o) => (o.sensor === FIZIKSEL_SIZMA || o.sensor === "sizma_supheli") && tehditteMi(o));
  const macBul = (o) => String(o?.mesaj ?? "").match(/MAC ([0-9a-fx?]{2}(?::[0-9a-fx?]{2}){5})/i)?.[1];
  const yabanci = sizmaAktif
    ? { mac: macBul(sizmaAktif) ?? macBul(siberOlaylar.find((o) => o.sensor === "yeni_cihaz"
        && sizmaAktif.iliskili?.includes(o.id))) ?? "bilinmiyor" }
    : null;

  // Broker ışığı: backend'in MQTT bağlantısı (/api/saglik); tek düğümün kopması etkilemez
  const brokerDurum = mqttDurum;
  const isiklar = [
    {
      ad: "Broker",
      durum: brokerDurum,
      not: brokerDurum === "hata" ? "bağlantı yok" : null,
      ipucu: "Backend'in Mosquitto bağlantısı (/api/saglik → mqtt)",
    },
    { ad: "API", durum: apiDurum, ipucu: "/api/saglik" },
    { ad: "Veritabanı", durum: dbDurum, ipucu: "/api/olaylar" },
  ];

  const hatDurumlari = {
    esp: dugumOzet.toplam === 0 ? "bekliyor" : dugumOzet.cevrimici > 0 ? "ok" : "uyari",
    mqtt: brokerDurum,
    api: apiDurum,
    db: dbDurum,
    panel: baglanti === "canli" ? "ok" : baglanti === "kopuk" ? "hata" : "uyari",
  };

  const rozetler = {
    genel: acikAlarmlar.length,
    siber: acikAlarmlar.filter((o) => SIBER_KATEGORI[o.sensor]).length,
  };
  const BASLIK = {
    genel: "Komuta Merkezi", kampus: "Bölge Detayı", siber: "Siber-Fiziksel",
    olaylar: "Olaylar", cihazlar: "Cihaz Sağlığı", analitik: "Analitik",
  };

  const tanikRozetleri = Object.fromEntries(tanik.liste.map((d) => [d.dugum, tanikRozeti(d)]));

  const haritaSatiri = (
    <section id="harita" className="harita-satiri">
      <KampusHaritasi
        dugumler={dugumListesi}
        alarmdakiler={alarmdakiler}
        secili={gosterilenDugum}
        onSec={setSeciliDugum}
        simdiSn={simdiSn}
        ikizAci={ikizAci}
        onIkizAci={setIkizAci}
        ikiz={<KampusIkizi aci={ikizAci} dugumler={dugumListesi} alarmdakiler={alarmdakiler}
          esik={esik} yabanci={yabanci} saldiriHedefi={sizmaAktif?.dugum ?? null}
          taniklar={tanikRozetleri} secili={gosterilenDugum} onSec={setSeciliDugum} />}
      />
      <div className="sag-sutun">
        <DumanGostergesi son={sonDuman?.deger ?? null} veri={dumanSon60} esik={esik} dugum={gosterilenDugum} />
        <OlayAkisi olaylar={olaylar} konumlar={konumlar}
          onGuncellendi={guncellemeUygula} onDetay={setSeciliOlay} />
      </div>
    </section>
  );

  return (
    <div className="kabuk">
      <Ray sayfa={sayfa} rozetler={rozetler} admin={admin} onKullanicilar={() => setKullanicilarAcik(true)} />

      <div className="icerik">
        <UstBar simdi={simdi} tehdit={tehdit} isiklar={isiklar} baglanti={baglanti} mod={mod}
          kullanici={kullanici} onCikis={onCikis} baslik={BASLIK[sayfa]}
          sunum={sunum} onSunum={onSunum} />

        {baglanti === "kopuk" && <BaglantiSeridi simdi={simdi} />}

        {bant.olay && (
          <AlarmBandi
            olay={bant.olay}
            adet={bant.adet}
            konumlar={konumlar}
            onGuncellendi={guncellemeUygula}
            onDetay={setSeciliOlay}
          />
        )}

        {hata && (
          <div className="hata">
            Backend'e bağlanılamadı ({hata}). Broker ve backend çalışıyor mu?
          </div>
        )}

        <main className="sayfa" aria-label={BASLIK[sayfa]}>
          {sayfa === "genel" && (
            <>
              <KpiKartlari olaylar={kaynak} simdiSn={simdiSn} acikAlarmlar={acikAlarmlar}
                istatistik={istatistik} dugumOzet={dugumOzet} cevrimiciGecmis={cevrimiciGecmis}
                ag={agDurumu.ag} butunluk={butunluk.liste} yukleniyor={yukleniyor} />
              <section className="genel-izgara">
                <article className="kart ikiz-kart" aria-label="Kampüs dijital ikizi">
                  <div className="ikiz-ust">
                    <div className="baslik-grup">
                      <span className="bolum-baslik">Kampüs dijital ikizi</span>
                      <span className="bolum-alt">Düğümler, MQTT hatları ve saldırı izi canlı</span>
                    </div>
                    <div className="aci-sec" role="group" aria-label="Kamera açısı">
                      {[["gd", "Güneydoğu"], ["dogu", "Doğu"]].map(([id, ad]) => (
                        <button key={id} type="button" aria-pressed={ikizAci === id}
                          className={ikizAci === id ? "aci-btn secili" : "aci-btn"}
                          onClick={() => setIkizAci(id)}>{ad}</button>
                      ))}
                    </div>
                  </div>
                  <div className="ikiz-alan">
                    {yukleniyor && dugumListesi.length === 0 ? (
                      <Iskelet className="ikiz-iskelet" genislik="100%" yukseklik="auto" />
                    ) : <KampusIkizi aci={ikizAci} dugumler={dugumListesi} alarmdakiler={alarmdakiler}
                      esik={esik} yabanci={yabanci} saldiriHedefi={sizmaAktif?.dugum ?? null}
                      taniklar={tanikRozetleri}
                      onSec={(id) => { setSeciliDugum(id); window.location.hash = "kampus"; }} />}
                  </div>
                </article>
                <CanliAkis olaylar={olaylar} konumlar={konumlar} onDetay={setSeciliOlay} yukleniyor={yukleniyor} />
              </section>
              <SiberSerit olaylar={siberOlaylar} konumlar={konumlar} ag={agDurumu.ag} simdiSn={simdiSn} />
              <TanikKarti liste={tanik.liste} konumlar={konumlar} simdiSn={simdiSn} kompakt />
              <div className="sunum-gizle">
                <VeriHatti durumlar={hatDurumlari} />
              </div>
            </>
          )}

          {sayfa === "kampus" && (
            <>
              <KpiSeridi etiket="Kampüs göstergeleri" yukleniyor={yukleniyor} adet={4}
                kartlar={kampusKartlari({ dugumOzet, alarmdakiler, gosterilenDugum, sonDuman, esik,
                  olaylar: kaynak, simdiSn, cevrimiciGecmis })} />
              {haritaSatiri}
            </>
          )}

          {sayfa === "siber" && (
            <>
              <KpiSeridi etiket="Siber-fiziksel göstergeler" yukleniyor={yukleniyor} adet={4}
                kartlar={siberKartlari({ olaylar: siberOlaylar, butunluk: butunluk.liste,
                  ag: agDurumu.ag, simdiSn })} />
              <SiberFiziksel olaylar={siberOlaylar} butunluk={butunluk.liste} konumlar={konumlar}
                admin={admin} simdi={simdi} onDetay={setSeciliOlay}
                onButunlukYenile={butunluk.yenile} />
              <TanikKarti liste={tanik.liste} konumlar={konumlar} simdiSn={simdiSn} />
              <AgKarti ag={agDurumu.ag} simdiSn={simdiSn} />
            </>
          )}

          {sayfa === "olaylar" && (
            <>
            <KpiSeridi etiket="Olay göstergeleri" yukleniyor={yukleniyor} adet={4}
              kartlar={olayKartlari({ olaylar: kaynak, acikAlarmlar, simdiSn })} />
            <OlayTablosu olaylar={olaylar} filtre={filtre} onFiltre={setFiltre} simdi={simdi}
              yukleniyor={yukleniyor}
              onGuncellendi={guncellemeUygula} onDetay={setSeciliOlay} />
            </>
          )}

          {sayfa === "cihazlar" && (
            <>
              <KpiSeridi etiket="Cihaz göstergeleri" yukleniyor={yukleniyor && saglik.liste.length === 0} adet={4}
                kartlar={cihazKartlari({ saglik: saglik.liste, dugumOzet, cevrimiciGecmis })} />
              <CihazSagligi saglik={saglik.liste} gecmis={saglik.gecmis} dugumler={dugumListesi}
                simdiSn={simdiSn} />
            </>
          )}

          {sayfa === "analitik" && (
            <>
            <OzetKartlari
              olaylar={kaynak}
              simdi={simdi}
              esik={esik}
              dugumOzet={dugumOzet}
              cevrimiciGecmis={cevrimiciGecmis}
              acikAlarmlar={acikAlarmlar}
              istatistik={istatistik}
            />
            <section id="analitik" className="satir-2">
              <IsiHaritasi olaylar={analitik} simdiSn={simdiSn} limit={ANALITIK_LIMIT} />
              <SeviyeDagilimi olaylar={analitik} simdiSn={simdiSn} />
            </section>
            <section className="satir-2 esit">
              <DagilimKarti baslik="Düğüme göre" alt="Son 7 gün · en çok olay üreten düğümler"
                olaylar={analitik} simdiSn={simdiSn} anahtar={(o) => o.dugum}
                ad={(k) => (konumlar[k] ? `${k} · ${konumlar[k]}` : k)} />
              <DagilimKarti baslik="Sensöre göre" alt="Son 7 gün · olay türleri"
                olaylar={analitik} simdiSn={simdiSn} anahtar={(o) => o.sensor}
                ad={(k) => SENSOR_AD[k] ?? k} renk="var(--bilgi)" />
            </section>
            </>
          )}
        </main>

        {seciliOlay && (
          <OlayDetay
            key={seciliOlay.id}
            olay={seciliOlay}
            konumlar={konumlar}
            onKapat={() => setSeciliOlay(null)}
            onGuncellendi={guncellemeUygula}
            onIliskili={iliskiliAc}
          />
        )}

        {admin && kullanicilarAcik && (
          <Kullanicilar ben={kullanici} onKapat={() => setKullanicilarAcik(false)} />
        )}

        <footer className="altbilgi sunum-gizle">
          <span>ESP32-S2 → MQTT/TLS → Mosquitto → FastAPI → SQLite → React</span>
          <span className="mono">kampus/guvenlik/#</span>
        </footer>
      </div>
    </div>
  );
}

export default App;
