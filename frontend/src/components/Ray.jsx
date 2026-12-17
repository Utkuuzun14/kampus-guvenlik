// Sol ikon rayı: sayfalar arası geçiş (hash). Rozet: o sayfadaki açık alarm sayısı.
// Admin için en altta "Kullanıcılar" (pencere açar); operatöre gösterilmez.
const IKON = {
  genel: <><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></>,
  kampus: <><path d="M3 7l6-3 6 3 6-3v13l-6 3-6-3-6 3z" /><path d="M9 4v13M15 7v13" /></>,
  siber: <><circle cx="12" cy="12" r="3" /><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.5 2.5M16.5 16.5L19 19M19 5l-2.5 2.5M7.5 16.5L5 19" /></>,
  olaylar: <><path d="M4 6h16M4 12h16M4 18h10" /></>,
  cihazlar: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>,
  analitik: <><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></>,
  kullanicilar: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0113 0" /><path d="M16 4.5a3.5 3.5 0 010 7M18.5 20a6.5 6.5 0 00-2.5-5.1" /></>,
};

const OGELER = [
  ["genel", "Genel Bakış"],
  ["kampus", "Kampüs haritası"],
  ["siber", "Siber-Fiziksel"],
  ["olaylar", "Olaylar"],
  ["cihazlar", "Cihaz sağlığı"],
  ["analitik", "Analitik"],
];

function Ikon({ ad }) {
  return (
    <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {IKON[ad]}
    </svg>
  );
}

// rozetler: { sayfa: sayı }
export default function Ray({ sayfa, rozetler = {}, admin, onKullanicilar }) {
  return (
    <nav className="ray" aria-label="Bölümler">
      <a href="#genel" className="ray-logo" aria-label="Komuta Merkezi">
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="M9 12l2 2 4-4" />
        </svg>
      </a>
      {OGELER.map(([id, ad]) => (
        <a key={id} href={`#${id}`} className={sayfa === id ? "ray-oge aktif" : "ray-oge"}
          aria-current={sayfa === id ? "page" : undefined} title={ad} aria-label={
            rozetler[id] ? `${ad}, ${rozetler[id]} açık alarm` : ad}>
          <Ikon ad={id} />
          {rozetler[id] > 0 && <span className="ray-rozet" aria-hidden="true">{rozetler[id] > 99 ? "99+" : rozetler[id]}</span>}
          <span className="ray-ipucu" aria-hidden="true">{ad}</span>
        </a>
      ))}
      {admin && (
        <button type="button" className="ray-oge ray-alt" title="Kullanıcılar (admin)"
          aria-label="Kullanıcılar" onClick={onKullanicilar}>
          <Ikon ad="kullanicilar" />
          <span className="ray-ipucu" aria-hidden="true">Kullanıcılar</span>
        </button>
      )}
    </nav>
  );
}
