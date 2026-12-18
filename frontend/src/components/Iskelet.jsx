// Yükleniyor iskeletleri: içerik gelene kadar yerini tutan, hafifçe parlayan bloklar.
// Ekran okuyucuya tek bir "yükleniyor" durumu bildirilir.
export function Iskelet({ genislik = "100%", yukseklik = 14, yuvarlak = false, className = "" }) {
  return (
    <span aria-hidden="true" className={`iskelet ${yuvarlak ? "yuvarlak" : ""} ${className}`}
      style={{ width: genislik, height: yukseklik }} />
  );
}

export function IskeletSatirlar({ adet = 5, etiket = "Yükleniyor" }) {
  return (
    <div className="iskelet-satirlar" role="status" aria-label={etiket}>
      {Array.from({ length: adet }, (_, i) => (
        <div key={i} className="iskelet-satir">
          <Iskelet genislik={36} yukseklik={36} />
          <div className="iskelet-metin">
            <Iskelet genislik={`${70 - (i % 3) * 12}%`} yukseklik={14} />
            <Iskelet genislik={`${45 - (i % 2) * 10}%`} yukseklik={12} />
          </div>
        </div>
      ))}
    </div>
  );
}
