import { useState, useEffect, useRef } from "react";

// Sayı değişince eski değerden yenisine kısa bir sayaç geçişi (~400 ms, yavaşlayarak).
// Sayı olmayan değer (ör. "Temiz") ve azaltılmış hareket tercihinde doğrudan gösterilir.
const SURE_MS = 400;
const azaltilmis = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export default function SayiGecis({ deger }) {
  const [ara, setAra] = useState(null); // geçiş sürerken gösterilen ara değer
  const onceki = useRef(deger);

  useEffect(() => {
    const bas = onceki.current;
    onceki.current = deger;
    if (typeof deger !== "number" || typeof bas !== "number" || bas === deger || azaltilmis()) return;
    let kare = 0;
    const t0 = performance.now();
    const adim = (t) => {
      const p = Math.min(1, (t - t0) / SURE_MS);
      const e = 1 - (1 - p) ** 3;
      setAra(p < 1 ? Math.round(bas + (deger - bas) * e) : null);
      if (p < 1) kare = requestAnimationFrame(adim);
    };
    kare = requestAnimationFrame(adim);
    return () => cancelAnimationFrame(kare);
  }, [deger]);

  const goster = ara ?? deger;
  return typeof goster === "number" ? goster.toLocaleString("tr-TR") : goster;
}
