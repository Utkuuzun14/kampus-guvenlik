import { useState, useEffect, useCallback } from "react";

// Sunum modu: yazılar ~%25 büyür (tokens.css :root.sunum → --olcek 1.25), ikincil paneller
// gizlenir (.sunum-gizle). Seçim tarayıcıda kalır; depolama kapalıysa (gizli pencere) yalnızca
// bu oturum için geçerlidir. P tuşu açar/kapatır (yazı alanındayken değil).
export const SUNUM_ANAHTARI = "kg-sunum";

const oku = () => {
  try {
    return window.localStorage.getItem(SUNUM_ANAHTARI) === "1";
  } catch {
    return false;
  }
};

const yaziAlaniMi = (el) =>
  el instanceof HTMLElement &&
  (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));

export default function useSunum() {
  const [sunum, setSunum] = useState(oku);

  useEffect(() => {
    document.documentElement.classList.toggle("sunum", sunum);
    try {
      window.localStorage.setItem(SUNUM_ANAHTARI, sunum ? "1" : "0");
    } catch {
      // depolama yok: mod yine çalışır, yalnızca hatırlanmaz
    }
  }, [sunum]);

  const degistir = useCallback(() => setSunum((s) => !s), []);

  useEffect(() => {
    const tus = (e) => {
      if (e.key !== "p" && e.key !== "P") return;
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
      if (yaziAlaniMi(e.target) || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      degistir();
    };
    window.addEventListener("keydown", tus);
    return () => window.removeEventListener("keydown", tus);
  }, [degistir]);

  return [sunum, degistir];
}
