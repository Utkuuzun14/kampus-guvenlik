import { useState, useEffect, useCallback } from "react";
import { apiJson } from "../api";

// Cihaz sağlığı: /api/cihaz-sagligi (özet) ve /{dugum}/gecmis (sinyal grafiği).
// Sağlık mesajı 30 sn'de bir gelir ve WebSocket "saglik" ile anında uygulanır; özet
// ayrıca yoklanır, çünkü mesaj hızı ve kopma sayısı düğüm susunca da değişir.
const YENILEME_MS = 10000;
const GECMIS_LIMIT = 120; // 30 sn aralıkla ~1 saat

export default function useCihazSagligi() {
  const [liste, setListe] = useState([]);
  const [gecmis, setGecmis] = useState({}); // dugum → [{ zaman, rssi }] (eski → yeni)

  const ozetGetir = useCallback(async () => {
    const veri = await apiJson("/api/cihaz-sagligi");
    if (Array.isArray(veri)) setListe(veri);
    return veri;
  }, []);

  const yenile = useCallback(async () => {
    const veri = await ozetGetir();
    if (!Array.isArray(veri)) return;
    await Promise.all(veri.filter((d) => d.son).map(async ({ dugum }) => {
      const g = await apiJson(
        `/api/cihaz-sagligi/${encodeURIComponent(dugum)}/gecmis?limit=${GECMIS_LIMIT}`);
      if (Array.isArray(g)) setGecmis((o) => ({ ...o, [dugum]: g }));
    }));
  }, [ozetGetir]);

  useEffect(() => {
    yenile();
    const zaman = setInterval(ozetGetir, YENILEME_MS);
    return () => clearInterval(zaman);
  }, [yenile, ozetGetir]);

  // WebSocket "saglik" mesajı
  const uygula = useCallback((veri) => {
    setListe((l) => (l.some((d) => d.dugum === veri.dugum)
      ? l.map((d) => (d.dugum === veri.dugum ? { ...d, ...veri } : d))
      : [...l, veri]));
    setGecmis((o) => ({
      ...o,
      [veri.dugum]: [...(o[veri.dugum] ?? []), veri.son].slice(-GECMIS_LIMIT),
    }));
  }, []);

  return { liste, gecmis, yenile, uygula };
}
