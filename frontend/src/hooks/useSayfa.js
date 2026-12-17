import { useState, useEffect } from "react";

// Hash ile sayfa yönlendirme (#genel, #kampus, ...). Sunucu tarafı yönlendirme
// gerekmez; geri/ileri tuşları ve yer imleri çalışır. Bilinmeyen hash → ilk sayfa.
export const SAYFALAR = ["genel", "kampus", "siber", "olaylar", "cihazlar", "analitik"];

const oku = () => {
  const h = window.location.hash.replace(/^#/, "");
  return SAYFALAR.includes(h) ? h : SAYFALAR[0];
};

export default function useSayfa() {
  const [sayfa, setSayfa] = useState(oku);

  useEffect(() => {
    const degisti = () => {
      setSayfa(oku());
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", degisti);
    return () => window.removeEventListener("hashchange", degisti);
  }, []);

  return sayfa;
}
