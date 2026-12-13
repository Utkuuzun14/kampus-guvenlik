import { useState, useEffect, useCallback } from "react";
import { apiJson } from "../api";

// Ağ nöbetçisi: /api/ag (durum + görülen cihazlar, MAC maskeli). Envanter 30 sn'de bir
// gelir ve WebSocket "ag" ile anında uygulanır; çevrimdışı düşmeyi görmek için ayrıca yoklanır.
const YENILEME_MS = 15000;

export default function useAg() {
  const [ag, setAg] = useState(null);

  const yenile = useCallback(async () => {
    const veri = await apiJson("/api/ag");
    if (veri && Array.isArray(veri.cihazlar)) setAg(veri);
  }, []);

  useEffect(() => {
    yenile();
    const zaman = setInterval(yenile, YENILEME_MS);
    return () => clearInterval(zaman);
  }, [yenile]);

  const uygula = useCallback((veri) => {
    if (veri && Array.isArray(veri.cihazlar)) setAg(veri);
  }, []);

  return { ag, yenile, uygula };
}
