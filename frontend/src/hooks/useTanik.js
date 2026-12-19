import { useState, useEffect, useCallback } from "react";
import { apiJson } from "../api";

// Ağ Tanıklığı (firmware 1.5.0): /api/tanik düğüm başına tanık durumu + son 60 sn RF/PIR serisi.
// RF her 1 sn gelir; WebSocket "tanik" yalnızca son örneği taşır, seri burada uzatılır.
// PIR serisi ölçüm turunda (3 sn) değiştiği için yoklamayla tazelenir.
const YENILEME_MS = 15000;
const SERI_SN = 60;

export function tanikRozeti(d) {
  if (!d || !d.rf_var || d.tanik === "yok") return "yok";
  if (d.karar) return d.karar;
  if (d.tanik === "kalibrasyon") return "kalibrasyon";
  if (d.tanik === "zayif") return "tanik_zayif";
  return "izleniyor";
}

export default function useTanik() {
  const [liste, setListe] = useState([]);

  const yenile = useCallback(async () => {
    const veri = await apiJson("/api/tanik");
    if (Array.isArray(veri)) setListe(veri);
  }, []);

  useEffect(() => {
    yenile();
    const zaman = setInterval(yenile, YENILEME_MS);
    return () => clearInterval(zaman);
  }, [yenile]);

  const uygula = useCallback((veri) => {
    if (!veri?.dugum) return;
    setListe((l) => {
      const eski = l.find((d) => d.dugum === veri.dugum);
      const seri = [...(eski?.rf_seri ?? [])];
      if (veri.son && (!seri.length || seri[seri.length - 1][0] < veri.son.zaman)) {
        seri.push([veri.son.zaman, veri.son.skor, veri.son.hareket, veri.son.gecerli ? 1 : 0]);
      }
      const pirSeri = [...(eski?.pir_seri ?? [])];
      if (!pirSeri.length || pirSeri[pirSeri.length - 1][1] !== veri.pir) {
        pirSeri.push([veri.zaman, veri.pir]);
      }
      const yeni = {
        ...eski, ...veri,
        rf_seri: seri.filter((o) => veri.zaman - o[0] <= SERI_SN),
        pir_seri: pirSeri.filter((o) => veri.zaman - o[0] <= SERI_SN),
      };
      return eski ? l.map((d) => (d.dugum === veri.dugum ? yeni : d)) : [...l, yeni];
    });
  }, []);

  return { liste, yenile, uygula };
}
