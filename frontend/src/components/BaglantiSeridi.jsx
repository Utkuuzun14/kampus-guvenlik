import { useState } from "react";
import { sureBicim } from "../hesaplar";

// WebSocket koptuğunda üst barın altında görünen şerit. Bileşen kopunca mount edilir,
// bu yüzden ilk render zamanı kopma anıdır. App bağlantıyı 3 sn'de bir yeniden dener.
export default function BaglantiSeridi({ simdi }) {
  const [kopma] = useState(() => Date.now());
  const gecen = Math.max(0, Math.round((simdi.getTime() - kopma) / 1000));
  return (
    <div className="baglanti-seridi" role="status">
      <span className="baglanti-ikon" aria-hidden="true">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M2 2l20 20M8.5 16.4a5 5 0 0 1 7 0M5 12.9a10 10 0 0 1 5.2-2.8M19 12.9a10 10 0 0 0-2-1.5M2 9.3a15 15 0 0 1 4.2-2.6M22 9.3A15 15 0 0 0 11 5.1M12 20h.01" />
        </svg>
      </span>
      <span className="baglanti-metin">
        <strong>Canlı bağlantı koptu.</strong> Yeni olaylar şu an gelmiyor; gösterilen veriler
        {gecen > 0 ? ` ${sureBicim(gecen)}` : ""} eski olabilir.
      </span>
      <span className="baglanti-deneme"><span className="baglanti-donen" aria-hidden="true" />Yeniden bağlanılıyor…</span>
    </div>
  );
}
