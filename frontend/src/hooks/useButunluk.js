import { useState, useEffect, useCallback } from "react";
import { apiJson } from "../api";

// Mesaj bütünlüğü sayaçları: /api/butunluk (düğüm başına imzalı/imzasız kabul ve retler).
// Ret olayları WebSocket'le gelir; sayaçlar için yoklama yeterli.
const YENILEME_MS = 10000;

export default function useButunluk() {
  const [liste, setListe] = useState(null);

  const yenile = useCallback(async () => {
    const veri = await apiJson("/api/butunluk");
    if (Array.isArray(veri)) setListe(veri);
  }, []);

  useEffect(() => {
    yenile();
    const zaman = setInterval(yenile, YENILEME_MS);
    return () => clearInterval(zaman);
  }, [yenile]);

  return { liste, yenile };
}
