import { useState, useEffect, useCallback } from "react";
import { OTURUM_DUSTU, oturumGetir, cikisYap, girisYap } from "../api";

const TEKRAR_MS = 3000;

// Oturum durumu: undefined (çerez denetleniyor) | null (giriş gerekli) | { kullanici }.
// Açılışta GET /api/ben çerezi doğrular; sunucuya ulaşılamazsa tekrar denenir. Herhangi
// bir istekteki 401 de OTURUM_DUSTU olayıyla buraya ulaşır.
export default function useOturum() {
  const [oturum, setOturum] = useState(undefined);

  useEffect(() => {
    const dustu = () => setOturum(null);
    window.addEventListener(OTURUM_DUSTU, dustu);
    return () => window.removeEventListener(OTURUM_DUSTU, dustu);
  }, []);

  useEffect(() => {
    let iptal = false;
    let zaman = null;
    const denetle = () => {
      oturumGetir()
        .then((o) => {
          if (!iptal) setOturum(o);
        })
        .catch(() => {
          if (!iptal) zaman = setTimeout(denetle, TEKRAR_MS);
        });
    };
    denetle();
    return () => {
      iptal = true;
      clearTimeout(zaman);
    };
  }, []);

  const giris = useCallback(async (kullaniciAdi, parola, hatirla) => {
    setOturum(await girisYap(kullaniciAdi, parola, hatirla));
  }, []);

  // Çerez sunucuda silinir; silinemezse oturum açık kalır ve panel bunu gizlemez
  const cikis = useCallback(async () => {
    try {
      await cikisYap();
      setOturum(null);
    } catch {
      window.alert("Çıkış yapılamadı: sunucuya ulaşılamadı. Oturum hâlâ açık.");
    }
  }, []);

  return { oturum, giris, cikis };
}
