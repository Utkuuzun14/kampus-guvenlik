import { WS_URL, ESKI_DEPO_ANAHTARLARI } from "./sabitler";

// Oturum ve backend erişimi. Token panele hiç gelmez: backend onu HttpOnly, Secure,
// SameSite=Strict çerezde tutar, tarayıcı her isteğe kendisi ekler. Böylece sayfaya
// betik enjekte edilse bile token okunup dışarı gönderilemez. Burada yalnızca
// kullanıcı bilgisi (ad, rol) bellekte tutulur. Herhangi bir istek 401 alırsa
// OTURUM_DUSTU olayı yayılır; useOturum bunu dinleyip giriş ekranına döner.

export const OTURUM_DUSTU = "kg-oturum-dustu";

for (const anahtar of ESKI_DEPO_ANAHTARLARI) {
  try {
    window.sessionStorage.removeItem(anahtar);
    window.localStorage.removeItem(anahtar);
  } catch {
    // depolama erişimi yok (gizli pencere): silinecek bir şey de yok
  }
}

let aktif = null; // { kullanici: { kullanici_adi, ad_soyad, rol } }

// Açılışta: çerez geçerliyse oturum, değilse null. Ağ hatasında hata fırlatır.
export async function oturumGetir() {
  const cevap = await fetch("/api/ben");
  if (cevap.status === 401) return null;
  if (!cevap.ok) throw new Error(`HTTP ${cevap.status}`);
  aktif = { kullanici: await cevap.json() };
  return aktif;
}

export function oturumDusur() {
  const vardi = Boolean(aktif);
  aktif = null;
  if (vardi) window.dispatchEvent(new Event(OTURUM_DUSTU));
}

export async function cikisYap() {
  aktif = null;
  await fetch("/api/cikis", { method: "POST" });
}

// Hata: { durum: HTTP kodu (0: sunucuya ulaşılamadı), mesaj, kalan: 429'da saniye }
export async function girisYap(kullaniciAdi, parola, hatirla) {
  let cevap;
  try {
    cevap = await fetch("/api/giris", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kullanici_adi: kullaniciAdi, parola, hatirla: Boolean(hatirla) }),
    });
  } catch {
    throw { durum: 0 };
  }
  const veri = await cevap.json().catch(() => null);
  if (!cevap.ok) {
    const kalan = Number(cevap.headers.get("Retry-After") ?? veri?.kalan_sn) || null;
    throw { durum: cevap.status, mesaj: veri?.detail, kalan };
  }
  aktif = { kullanici: veri.kullanici };
  return aktif;
}

// fetch ile aynı imza; yol "/api/..." biçiminde. Gövde varsa JSON başlığı eklenir.
export async function apiFetch(yol, secenek = {}) {
  const basliklar = { ...secenek.headers };
  if (secenek.body != null) basliklar["Content-Type"] = "application/json";
  const oturum = aktif;
  const cevap = await fetch(yol, { ...secenek, headers: basliklar });
  // Yanıt gelene kadar başka biri (çıkış, yeni giriş) oturumu değiştirmiş olabilir
  if (cevap.status === 401 && oturum && aktif === oturum) oturumDusur();
  return cevap;
}

// JSON gövde ya da null (ağ hatası / başarısız yanıt)
export async function apiJson(yol, secenek) {
  try {
    const cevap = await apiFetch(yol, secenek);
    return cevap.ok ? await cevap.json() : null;
  } catch {
    return null;
  }
}

// WebSocket adresi; kimlik çerezle gider. Backend geçersiz oturumda 4401 ile kapatır.
export const WS_YETKISIZ = 4401;
export const wsAdresi = () => WS_URL;
