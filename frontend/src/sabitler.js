// Panelin ortak sabitleri

// Panel ve API aynı adrestedir (backend frontend/dist'i sunar; geliştirmede vite proxy).
export const WS_URL = `wss://${window.location.host}/ws`;

export const KURUM = "Samsun Üniversitesi · IoT Güvenlik";

// backend/app/config.py varsayılanları (durum.esik_duman gelirse o kullanılır)
export const ESIK_DUMAN_VARSAYILAN = 1800;
export const CEVRIMDISI_SANIYE = 30;

// Tehdit seviyesi ve alarm bandı için bakılan pencere
export const TEHDIT_PENCERE_SN = 5 * 60;

// docs/SOZLESMELER.md: bilgi < uyari < orta < yuksek < kritik
export const SEVIYELER = ["bilgi", "uyari", "orta", "yuksek", "kritik"];

export const SEVIYE_RENK = {
  bilgi: "var(--bilgi)",
  uyari: "var(--uyari)",
  orta: "var(--orta)",
  yuksek: "var(--yuksek)",
  kritik: "var(--kritik)",
};

export const SEVIYE_AD = {
  bilgi: "Bilgi",
  uyari: "Uyarı",
  orta: "Orta",
  yuksek: "Yüksek",
  kritik: "Kritik",
};

export const SENSOR_AD = {
  hareket: "PIR hareket sensörü",
  duman: "MQ-2 duman sensörü",
  alev: "Alev sensörü",
  durum: "Durum",
  sinyal: "Wi-Fi sinyali",
  yangin_teyit: "Yangın teyidi (duman + alev)",
  yeni_cihaz: "Ağ nöbetçisi · yeni cihaz",
  arp_zehirleme: "Ağ nöbetçisi · ARP zehirleme",
  ag_taramasi: "Ağ nöbetçisi · ağ taraması",
  fiziksel_sizma: "Fiziksel sızma (hareket + yeni cihaz)",
  imza_yok: "İmzasız mesaj reddedildi",
  imza_gecersiz: "Geçersiz imza reddedildi",
  tekrar_oynatma: "Tekrar oynatma reddedildi",
  supheli_veri: "Şüpheli veri (fiziksel tutarsızlık)",
  pir_uyusmazligi: "Ağ tanığı · PIR–RF uyuşmazlığı",
  rf_uyusmazligi: "Ağ tanığı · RF–PIR uyuşmazlığı",
  hayalet_hareket: "Ağ tanığı · tekrarlayan uyuşmazlık (olası hayalet hareket)",
  sensor_korleme: "Ağ tanığı · tekrarlayan uyuşmazlık (olası PIR körleme)",
  sizma_supheli: "Fiziksel sızma şüphesi (uyuşmazlık + yeni cihaz)",
};

// Tablodaki kısa sensör adları
export const SENSOR_KISA = {
  hareket: "PIR",
  duman: "MQ-2",
  alev: "Alev",
  durum: "Sistem",
  sinyal: "Sinyal",
  yangin_teyit: "Teyit",
  yeni_cihaz: "Ağ",
  arp_zehirleme: "Ağ",
  ag_taramasi: "Ağ",
  fiziksel_sizma: "Sızma",
  imza_yok: "İmza",
  imza_gecersiz: "İmza",
  tekrar_oynatma: "Tekrar",
  supheli_veri: "Şüpheli",
  pir_uyusmazligi: "Tanık",
  rf_uyusmazligi: "Tanık",
  hayalet_hareket: "Tanık",
  sensor_korleme: "Tanık",
  sizma_supheli: "Sızma?",
};

// Siber-Fiziksel bölümünün olay türleri ve kategorileri
export const SIBER_KATEGORI = {
  yeni_cihaz: "ag",
  arp_zehirleme: "ag",
  ag_taramasi: "ag",
  fiziksel_sizma: "sizma",
  imza_yok: "butunluk",
  imza_gecersiz: "butunluk",
  tekrar_oynatma: "butunluk",
  supheli_veri: "supheli",
  pir_uyusmazligi: "tanik",
  rf_uyusmazligi: "tanik",
  hayalet_hareket: "tanik",
  sensor_korleme: "tanik",
  sizma_supheli: "sizma",
};
export const SIBER_KATEGORI_AD = {
  hepsi: "Hepsi",
  ag: "Ağ",
  sizma: "Fiziksel sızma",
  butunluk: "İmza / tekrar",
  supheli: "Şüpheli veri",
  tanik: "Ağ tanığı",
};

// Ağ Tanıklığı (firmware 1.5.0, /api/tanik ve WS "tanik"): düğüm kararı rozetleri
// Karar modeli (SOZLESMELER §4.4): tanık kesin teşhis koymaz; zayıf tanıkta "hareket yok" denmez.
export const TANIK_KARAR_AD = {
  dogrulandi: "Doğrulandı",
  pir_uyusmazligi: "PIR uyuşmazlığı",
  rf_uyusmazligi: "RF uyuşmazlığı",
  tanik_zayif: "Tanık zayıf",
  kanit_yok: "Kanıt yok",
  zayif: "Tanık zayıf",
  yok: "Tanık yok",
  kalibrasyon: "Kalibrasyon",
  izleniyor: "İzleniyor",
};
// olaylar.tanik → hareket / sızma olayında gösterilen tanık bilgisi (dogrulanmamis: eski kayıtlar)
export const OLAY_TANIK_AD = {
  dogrulandi: "Tanık: doğrulandı",
  uyusmazlik: "Tanık: uyuşmazlık",
  dogrulanmamis: "Tanık: uyuşmazlık",
  zayif: "Tanık zayıf (karar yok)",
  yok: "Tanık: kanıt yok",
};

// Bileşik (korelasyon) olayların sensör adları
export const YANGIN_TEYIT = "yangin_teyit";
export const FIZIKSEL_SIZMA = "fiziksel_sizma";
export const SIZMA_SUPHELI = "sizma_supheli";
export const BILESIK_ETIKET = { yangin_teyit: "YANGIN TEYİTLİ", fiziksel_sizma: "FİZİKSEL SIZMA",
  sizma_supheli: "FİZİKSEL SIZMA ŞÜPHESİ" };

// MITRE ATT&CK teknik sayfası (backend app/attack.py ile aynı biçim)
export const attackAdresi = (kimlik) =>
  `https://attack.mitre.org/techniques/${kimlik.replace(".", "/")}/`;

// Güvenlik modu (GET/PUT /api/ayarlar/mod). Hareket seviyesi moda göre değişir.
export const MODLAR = ["otomatik", "mesai", "mesai_disi", "gece"];
export const MOD_AD = {
  otomatik: "Otomatik",
  mesai: "Mesai",
  mesai_disi: "Mesai dışı",
  gece: "Gece",
};

// Olayı üreten kural (olaylar.kural). Bilinmeyen etiket olduğu gibi gösterilir.
export const KURAL_AD = {
  histerezis: "Histerezis",
  gece_modu: "Gece kuralı",
  mesai_disi: "Mesai dışı",
  mesai: "Mesai",
  korelasyon: "Korelasyon",
  baglanti: "Bağlantı",
  sinyal: "Zayıf sinyal",
  korelasyon_mesai_disi: "Korelasyon · mesai dışı",
  ag_yeni_cihaz: "Yeni cihaz",
  ag_arp: "ARP zehirleme",
  ag_tarama: "Ağ taraması",
  butunluk: "Mesaj bütünlüğü",
  tutarlilik_aralik: "Tutarlılık · aralık dışı",
  tutarlilik_hiz: "Tutarlılık · olanaksız hız",
  tutarlilik_donma: "Tutarlılık · donmuş sensör",
  tanik_pir_uyusmazligi: "Ağ tanığı · tek uyuşmazlık",
  tanik_rf_uyusmazligi: "Ağ tanığı · tek uyuşmazlık",
  tanik_hayalet: "Ağ tanığı · tekrar (PIR)",
  tanik_korleme: "Ağ tanığı · tekrar (RF)",
  korelasyon_tanik: "Korelasyon · tanık + yeni cihaz",
};

// Düğüm → harita konumu, açıya göre iki set. Koordinatlar o açının viewBox biriminde
// (fotoğraf pikseli): kusbakisi "15 0 1985 1230", perspektif "0 60 2000 1239".
// Konum adı (ör. "Spor Kompleksi") backend'den gelir: /api/dugumler → config.DUGUM_KONUMLARI.
// Burada olmayan düğümler haritaya çizilmez, yalnızca "Aktif düğüm" sayısına girer.
export const DUGUM_KONUMLARI = {
  kusbakisi: {
    dugum1: { x: 690, y: 400 }, // Ana Bina · A Kanadı
    dugum2: { x: 1297, y: 430 }, // Spor Kompleksi
    dugum3: { x: 1245, y: 62 }, // Yurt Binası
  },
  perspektif: {
    dugum1: { x: 850, y: 450 },
    dugum2: { x: 630, y: 825 },
    dugum3: { x: 1930, y: 880 }, // Yurt kadraj dışında; düğüm sağ kenarda
  },
};

// Her iki açıda da konumu tanımlı mı (gösterge/detay için seçilebilir düğümler)
export const haritadaMi = (id) =>
  Boolean(DUGUM_KONUMLARI.kusbakisi[id] && DUGUM_KONUMLARI.perspektif[id]);


// Cihaz sağlığı: zayıf sinyal eşiği (backend config.SINYAL_ZAYIF_DBM) ve firmware'in
// bildirdiği yeniden başlatma nedenleri
export const SINYAL_ZAYIF_DBM = -80;
export const YENIDEN_BASLATMA_AD = {
  guc: "Güç verildi",
  harici: "Harici reset",
  yazilim: "Yazılım",
  panik: "Yazılım çökmesi",
  watchdog: "Watchdog",
  uyku: "Uykudan uyanma",
  gerilim: "Gerilim düşüşü",
  bilinmiyor: "Bilinmiyor",
};

// Olay yaşam döngüsü (docs/SOZLESMELER.md §6): yalnızca ileri gidilir
export const DURUMLAR = ["yeni", "goruldu", "mudahale", "cozuldu"];

// Yalnızca bu seviyeler operatör akışına girer; bilgi/uyari oluşurken çözülür
export const AKIS_SEVIYELERI = ["orta", "yuksek", "kritik"];

export const DURUM_AD = {
  yeni: "Yeni",
  goruldu: "Görüldü",
  mudahale: "Müdahalede",
  cozuldu: "Çözüldü",
};

// Durum butonlarının etiketi (hedef duruma göre)
export const DURUM_EYLEM = {
  goruldu: "Görüldü",
  mudahale: "Müdahale",
  cozuldu: "Çöz",
};

// Eski panelin tarayıcı deposundaki kayıtları (token dahil); açılışta silinir.
// Oturum artık JavaScript'in okuyamadığı HttpOnly çerezdedir.
export const ESKI_DEPO_ANAHTARLARI = ["kg_oturum", "kg_operator"];

// Roller (docs/SOZLESMELER.md §9)
export const ROLLER = ["admin", "operator"];
export const ROL_AD = {
  admin: "Admin",
  operator: "Operatör",
};
